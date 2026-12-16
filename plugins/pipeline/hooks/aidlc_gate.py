#!/usr/bin/env python3
"""aidlc_gate — AI-DLC のステージ成果物が書かれたら、承認ゲートを gate-summary の形で出すよう Claude に伝える。

標準ライブラリだけで動く。フックとして次の2つから呼ばれる（イベントは入力 JSON の hook_event_name で見分ける）:

  PostToolUse（Write / Edit / MultiEdit）
      書いたファイルが AI-DLC のステージ成果物なら、Claude の文脈に短い指示（additionalContext）を足す。
      同じステージのフォルダについては、ユーザーが返事をするまで1回だけ。
  PostToolUse（AskUserQuestion）と UserPromptSubmit
      ユーザーが返事をした合図。「もう伝えた」の記録を消し、次のステージ（や差し戻し後の作り直し）で再び伝える。

対象にするのは次の2つの置き場だけ。ほかのファイルでは何もしない。
  AI-DLC v2: aidlc/spaces/<space>/intents/<record>/<phase>/<stage>/... と aidlc/spaces/<space>/codekb/<repo>/...
  AI-DLC v1: aidlc-docs/<phase>/...
状態・監査ログ・質問ファイル・日記（aidlc-state.md・audit・*-questions.md・memory.md など）は承認の対象ではないので除く。

フックの入出力は公式 https://code.claude.com/docs/en/hooks に従う（2026-12-16 取得）。
失敗しても作業を止めないよう、例外はすべて握りつぶして exit 0 で抜ける。
"""

import json
import os
import re
import sys
import time
from pathlib import Path

STATE_TTL_SECONDS = 7 * 24 * 3600
FILE_TOOLS = {"Write", "Edit", "MultiEdit"}
REPLY_TOOLS = {"AskUserQuestion"}

# v2 の intent 直下で、承認ゲートの対象にならないもの
V2_SKIP_TOP = {"audit", "verification", ".aidlc-engine", "initialization", "archive"}
SKIP_NAMES = {"aidlc-state.md", "audit.md", "memory.md", "reverse-engineering-timestamp.md"}


# ---------------------------------------------------------------- 判定

def stage_key(path: str):
    """ステージ成果物ならステージのフォルダを表すキー、それ以外は None。"""
    parts = [p for p in re.split(r"[\\/]+", path or "") if p not in ("", ".")]
    if not parts:
        return None
    name = parts[-1]
    if not name.lower().endswith(".md") or name in SKIP_NAMES or name.endswith("-questions.md"):
        return None

    for i in range(len(parts) - 3):
        if parts[i] == "aidlc" and parts[i + 1] == "spaces":
            area = parts[i + 3]
            if area == "intents":
                rest = parts[i + 5:]  # intent の記録フォルダより下
                if len(rest) < 2 or rest[0] in V2_SKIP_TOP:
                    return None
                return "/".join(parts[i:i + 5] + rest[:-1])
            if area == "codekb" and len(parts) - i >= 6:
                return "/".join(parts[i:-1])
            return None

    if "aidlc-docs" in parts:
        i = len(parts) - 1 - parts[::-1].index("aidlc-docs")
        rest = parts[i + 1:]
        if len(rest) < 2:  # aidlc-docs 直下は状態と監査ログ
            return None
        return "/".join(parts[i:-1])
    return None


def display_path(path: str, payload: dict) -> str:
    root = os.environ.get("CLAUDE_PROJECT_DIR") or payload.get("cwd") or ""
    try:
        if root:
            return str(Path(path).resolve().relative_to(Path(root).resolve())).replace("\\", "/")
    except Exception:
        pass
    return path


# ---------------------------------------------------------------- 状態

def store_dir() -> Path:
    data = os.environ.get("CLAUDE_PLUGIN_DATA")
    if data:
        return Path(data) / "aidlc-gate"
    base = os.environ.get("CLAUDE_CONFIG_DIR") or str(Path.home() / ".claude")
    return Path(base) / "pipeline" / "aidlc-gate"


def state_path(session_id: str) -> Path:
    safe = re.sub(r"[^A-Za-z0-9_.-]", "_", session_id or "unknown")
    return store_dir() / f"{safe}.json"


def load_state(p: Path) -> dict:
    try:
        st = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        st = None
    nudged = st.get("nudged") if isinstance(st, dict) else None
    if not isinstance(nudged, list):
        nudged = []
    return {"nudged": [k for k in nudged if isinstance(k, str)]}


def save_state(p: Path, st: dict) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(f"{p.stem}.{os.getpid()}.tmp")  # 同時に走るフック同士で一時ファイルを取り合わない
    tmp.write_text(json.dumps(st, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, p)


def prune() -> None:
    d = store_dir()
    if not d.is_dir():
        return
    now = time.time()
    for p in list(d.glob("*.json")) + list(d.glob("*.tmp")):
        try:
            if now - p.stat().st_mtime > STATE_TTL_SECONDS:
                p.unlink()
        except Exception:
            pass


# ---------------------------------------------------------------- フック

def context_text(shown: str) -> str:
    return (
        f"AI-DLC のステージ成果物を書いた: {shown}\n"
        "このステージの承認を聞くときは、次の順にする。\n"
        "1. gate-summary スキル（/pipeline:gate-summary）の手順2の形で、このステージで書いた成果物の要約を"
        "10行ほどでチャットに出す。成果物の全文は貼らない。最後の行に全文のパスを書く\n"
        "2. 承認は AskUserQuestion で1回だけ聞く。AI-DLC が自分の承認ゲート（Approve / Request Changes）を出すなら"
        "それを使い、gate-summary の選択肢は重ねない。出さないなら gate-summary の選択肢で聞く\n"
        "まだ承認を聞かない（ステージの途中、頼まれた単発の修正など）なら、何もしない。"
    )


def on_event(payload: dict) -> None:
    event = payload.get("hook_event_name", "")
    tool = payload.get("tool_name", "")
    sp = state_path(payload.get("session_id", ""))

    if event == "UserPromptSubmit" or (event == "PostToolUse" and tool in REPLY_TOOLS):
        if sp.exists() and load_state(sp).get("nudged"):
            save_state(sp, {"nudged": []})
        return

    if event != "PostToolUse" or tool not in FILE_TOOLS:
        return
    path = (payload.get("tool_input") or {}).get("file_path", "")
    key = stage_key(path)
    if key is None:
        return

    nudged = load_state(sp)["nudged"]
    if key in nudged:
        return
    nudged.append(key)
    save_state(sp, {"nudged": nudged})
    prune()

    sys.stdout.write(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PostToolUse",
        "additionalContext": context_text(display_path(path, payload)),
    }}, ensure_ascii=False))


def main() -> int:
    try:
        try:
            payload = json.loads(sys.stdin.read() or "{}")
        except Exception:
            payload = {}
        if isinstance(payload, dict):
            on_event(payload)
    except Exception:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
