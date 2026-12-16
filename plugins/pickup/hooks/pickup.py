#!/usr/bin/env python3
"""pickup — 中断したところから5分で再開するための3行メモ（標準ライブラリだけで動く）。

モード:
  session-start  SessionStart フック。前回のメモを人に1〜3行で見せ、Claude には文脈として渡す
  stop           Stop フック。作業が進んだのにメモが古いままなら、間隔をあけて1回だけ更新を促す
  list           /pickup:pickup all 用。全プロジェクトのメモを新しい順に出す
  forget PATH    一覧から1件外す（メモのファイル自体は消さない）

メモ: <プロジェクト>/.claude/pickup.md（git 管理下なら .git/info/exclude に足してコミットに混ざらないようにする）
一覧: <設定ディレクトリ>/pickup/index.json（設定ディレクトリは CLAUDE_CONFIG_DIR、無ければ ~/.claude）

フックの出力形式は公式 https://code.claude.com/docs/en/hooks に従う（2026-12-16 取得）。
失敗しても作業を止めないよう、例外はすべて握りつぶして exit 0 で抜ける。
"""

import hashlib
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

NOTE_REL = Path(".claude") / "pickup.md"
NOTE_GIT_PATH = ".claude/pickup.md"
DEFAULT_NUDGE_MINUTES = 20
STATE_TTL_SECONDS = 7 * 24 * 3600

LINE_RE = re.compile(r"^\s*[-*]\s*(いまどこ|次の一歩|詰まり)[^:：]*[:：]\s*(.*?)\s*$")
NONE_WORDS = {"", "なし", "無し", "ない", "-", "—", "特になし"}


# ---------------------------------------------------------------- 置き場所

def store_dir() -> Path:
    base = os.environ.get("CLAUDE_CONFIG_DIR") or str(Path.home() / ".claude")
    return Path(base) / "pickup"


def project_dir(payload: dict) -> Path:
    raw = os.environ.get("CLAUDE_PROJECT_DIR") or payload.get("cwd") or os.getcwd()
    return Path(raw).resolve()


def note_path(proj: Path) -> Path:
    return proj / NOTE_REL


def load_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def save_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


# ---------------------------------------------------------------- メモ

def parse_note(text: str) -> dict:
    found = {}
    for line in text.splitlines():
        m = LINE_RE.match(line)
        if m and m.group(1) not in found:
            found[m.group(1)] = m.group(2)
    return {
        "where": found.get("いまどこ", ""),
        "next": found.get("次の一歩", ""),
        "stuck": "" if found.get("詰まり", "").strip() in NONE_WORDS else found.get("詰まり", ""),
    }


def read_note(proj: Path):
    p = note_path(proj)
    try:
        text = p.read_text(encoding="utf-8")
    except Exception:
        return None
    note = parse_note(text)
    if not (note["where"] or note["next"]):
        return None
    note["mtime"] = p.stat().st_mtime
    return note


def age_text(seconds: float) -> str:
    if seconds < 3600:
        return f"{max(1, int(seconds // 60))}分前"
    if seconds < 86400:
        return f"{int(seconds // 3600)}時間前"
    return f"{int(seconds // 86400)}日前"


# ---------------------------------------------------------------- 一覧

def sync_index(proj: Path, note) -> dict:
    idx_path = store_dir() / "index.json"
    idx = load_json(idx_path, {"projects": {}})
    projects = idx.setdefault("projects", {})
    key = str(proj)
    if note:
        entry = {"name": proj.name, "where": note["where"], "next": note["next"],
                 "stuck": note["stuck"], "updated": note["mtime"]}
        if projects.get(key) != entry:
            projects[key] = entry
            save_json(idx_path, idx)
    elif key in projects:
        projects.pop(key)
        save_json(idx_path, idx)
    return idx


def live_entries(idx: dict) -> list:
    out = []
    for key, e in idx.get("projects", {}).items():
        if (Path(key) / NOTE_REL).is_file():
            out.append((key, e))
    out.sort(key=lambda kv: kv[1].get("updated", 0), reverse=True)
    return out


# ---------------------------------------------------------------- git

def git(proj: Path, *args) -> str:
    r = subprocess.run(["git", "-C", str(proj), *args], capture_output=True, timeout=5)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.decode("utf-8", "replace"))
    return r.stdout.decode("utf-8", "replace")


def work_fingerprint(proj: Path):
    """作業ツリーの中身の指紋。メモ自体の書き換えは数えない。git 管理外なら None。"""
    try:
        git(proj, "rev-parse", "--is-inside-work-tree")
    except Exception:
        return None
    h = hashlib.sha256()
    try:
        h.update(git(proj, "rev-parse", "HEAD").encode())
        h.update(git(proj, "diff", "HEAD", "--no-ext-diff", "--", ".",
                     f":(exclude){NOTE_GIT_PATH}").encode())
    except Exception:
        try:
            h.update(git(proj, "status", "--porcelain").encode())
        except Exception:
            return None
    try:
        others = [ln for ln in git(proj, "ls-files", "--others", "--exclude-standard").splitlines()
                  if ln != NOTE_GIT_PATH]
        h.update("\n".join(others).encode())
    except Exception:
        pass
    return h.hexdigest()


def ensure_excluded(proj: Path) -> None:
    """メモがコミットに混ざらないよう .git/info/exclude に足す（共有されない、手元だけの除外）。"""
    try:
        if git(proj, "check-ignore", "-q", NOTE_GIT_PATH) is not None:
            return
    except Exception:
        pass
    try:
        exclude = Path(git(proj, "rev-parse", "--git-path", "info/exclude").strip())
        if not exclude.is_absolute():
            exclude = proj / exclude
        line = "/" + NOTE_GIT_PATH
        current = exclude.read_text(encoding="utf-8") if exclude.exists() else ""
        if line not in current.splitlines():
            exclude.parent.mkdir(parents=True, exist_ok=True)
            with exclude.open("a", encoding="utf-8") as f:
                if current and not current.endswith("\n"):
                    f.write("\n")
                f.write(line + "\n")
    except Exception:
        pass


# ---------------------------------------------------------------- セッションの状態

def state_path(session_id: str) -> Path:
    safe = re.sub(r"[^A-Za-z0-9_.-]", "_", session_id or "unknown")
    return store_dir() / "sessions" / f"{safe}.json"


def prune_states() -> None:
    d = store_dir() / "sessions"
    if not d.is_dir():
        return
    now = time.time()
    for p in d.glob("*.json"):
        try:
            if now - p.stat().st_mtime > STATE_TTL_SECONDS:
                p.unlink()
        except Exception:
            pass


# ---------------------------------------------------------------- フック

def emit(obj: dict) -> None:
    sys.stdout.write(json.dumps(obj, ensure_ascii=False))


def on_session_start(payload: dict) -> None:
    proj = project_dir(payload)
    note = read_note(proj)
    idx = sync_index(proj, note)
    now = time.time()

    sp = state_path(payload.get("session_id", ""))
    if payload.get("source") != "compact" or not sp.exists():
        save_json(sp, {"project": str(proj), "base": work_fingerprint(proj),
                       "last": now, "note_mtime": note["mtime"] if note else 0})
    prune_states()

    if payload.get("source") == "compact" or not note:
        return
    ensure_excluded(proj)

    lines = [f"📌 前回（{age_text(now - note['mtime'])}）: {note['where'] or '（未記入）'}"]
    if note["next"]:
        lines.append(f"▶ 次の一歩: {note['next']}")
    if note["stuck"]:
        lines.append(f"⚠ 詰まり: {note['stuck']}")
    others = [kv for kv in live_entries(idx) if kv[0] != str(proj)]
    if others:
        lines.append(f"ほかに止まっている作業 {len(others)} 件（/pickup:pickup all）")

    context = (
        "このプロジェクトには前回の再開メモ（.claude/pickup.md）がある。\n"
        f"- いまどこ: {note['where']}\n- 次の一歩: {note['next']}\n- 詰まり: {note['stuck'] or 'なし'}\n"
        "ユーザーの最初の依頼が続きの作業なら、この次の一歩から始める。別件ならそちらを優先し、メモには触れない。"
    )
    emit({"systemMessage": "\n".join(lines),
          "hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": context}})


def nudge_minutes() -> float:
    raw = os.environ.get("PICKUP_NUDGE_MINUTES", "")
    try:
        return float(raw) if raw else DEFAULT_NUDGE_MINUTES
    except ValueError:
        return DEFAULT_NUDGE_MINUTES


def on_stop(payload: dict) -> None:
    proj = project_dir(payload)
    note = read_note(proj)
    sync_index(proj, note)
    now = time.time()

    sp = state_path(payload.get("session_id", ""))
    st = load_json(sp, None)
    fp = work_fingerprint(proj)
    if st is None:
        # セッションの途中で入れた等。いまを起点にする
        save_json(sp, {"project": str(proj), "base": fp, "last": now,
                       "note_mtime": note["mtime"] if note else 0})
        return

    if note and note["mtime"] > st.get("note_mtime", 0):
        # メモが書き直された。ここを新しい起点にする
        st.update({"base": fp, "last": now, "note_mtime": note["mtime"]})
        save_json(sp, st)
        return

    minutes = nudge_minutes()
    if (payload.get("stop_hook_active") or fp is None or minutes <= 0
            or fp == st.get("base") or now - st.get("last", now) < minutes * 60):
        return

    st.update({"last": now})  # 促すのは間隔ごとに1回。書かれなくても次は minutes 後
    save_json(sp, st)
    ensure_excluded(proj)
    emit({"decision": "block", "reason": (
        "終える前に、再開メモ .claude/pickup.md を次の3行だけで上書きする（/pickup:pause と同じ形式）。\n"
        "- いまどこ: 何をどこまで終えたか（1文）\n"
        "- 次の一歩: 5分でできる具体的な1手。動詞で始め、ファイル名かコマンドを入れる\n"
        "- 詰まり: 迷っていること・待っていること（無ければ「なし」）\n"
        "ユーザーには何も聞かない。書いたら、元の返答のまま終える。"
    )})


def cmd_list() -> None:
    idx = load_json(store_dir() / "index.json", {"projects": {}})
    entries = live_entries(idx)
    if not entries:
        print("再開メモのあるプロジェクトはありません。")
        return
    now = time.time()
    for key, e in entries:
        print(f"■ {e.get('name') or Path(key).name}（{age_text(now - e.get('updated', now))}）  {key}")
        print(f"  いまどこ: {e.get('where', '')}")
        print(f"  次の一歩: {e.get('next', '')}")
        if e.get("stuck"):
            print(f"  詰まり: {e['stuck']}")


def cmd_forget(target: str) -> None:
    idx_path = store_dir() / "index.json"
    idx = load_json(idx_path, {"projects": {}})
    key = str(Path(target).resolve())
    if idx.get("projects", {}).pop(key, None) is None:
        print(f"一覧にありません: {key}")
        return
    save_json(idx_path, idx)
    print(f"一覧から外しました: {key}（メモのファイルは残っています）")


def main(argv) -> int:
    mode = argv[1] if len(argv) > 1 else ""
    try:
        if mode in ("session-start", "stop"):
            try:
                payload = json.loads(sys.stdin.read() or "{}")
            except Exception:
                payload = {}
            (on_session_start if mode == "session-start" else on_stop)(payload)
        elif mode == "list":
            cmd_list()
        elif mode == "forget" and len(argv) > 2:
            cmd_forget(argv[2])
    except Exception:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
