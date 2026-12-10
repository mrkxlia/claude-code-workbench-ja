#!/usr/bin/env python3
"""Claude Code と Codex CLI のローカルセッションログを読み、トークン消費とセッション傾向を JSON で出す。

- 読み取り専用・ネットワーク不使用・標準ライブラリのみ（Python 3.9+）
- プロンプト本文・応答本文・ツール出力の中身は出力しない（件数・サイズ・ツール名・ファイルパス・
  コマンド先頭だけ）
- 金額は出さない。単価は変わるので、金額が要るときは ccusage 等の価格表を持つツールに任せる
- 「signals」は改善候補の手がかりであり、判定ではない。閾値は経験則で、公式値ではない
  （解釈は references/improvement-catalog.md が持つ）

使い方:
  python3 analyze_sessions.py                     # 直近30日・両方
  python3 analyze_sessions.py --days 7 --agent codex
  python3 analyze_sessions.py --project myrepo --format text
"""
from __future__ import annotations

import argparse
import collections
import datetime as dt
import json
import os
import pathlib
import re
import sys

# ---- 経験則の閾値（公式値ではない。変えるときはここだけ直す） ----
REPEAT_MIN = 3              # 同一ファイルの読み取り・同一コマンドを「繰り返し」とみなす回数
LARGE_OUTPUT_CHARS = 20000  # ツール出力1件がこれを超えたら「大きい」（約5千トークン）
LONG_SESSION_PROMPTS = 30   # 1セッションのユーザー発話数がこれ以上なら「長い」
CONTEXT_PEAK_TOKENS = 150000  # Claude: 1リクエストの入力（キャッシュ込み）がこれを超えたら「膨張」
CONTEXT_PEAK_RATIO = 0.8    # Codex: 入力 / model_context_window がこれを超えたら「膨張」
IDLE_GAP_SECONDS = 300      # Claude のプロンプトキャッシュ既定 TTL（5分）を超える間隔
ERROR_RATE = 0.15           # ツール失敗率
ERROR_RATE_MIN_CALLS = 10
TOP_SESSIONS = 10
CMD_HEAD = 80               # コマンドは先頭だけ出す（秘密が混ざる可能性を減らす）

READ_TOOLS = {"Read", "NotebookRead"}


def parse_ts(s):
    if not s or not isinstance(s, str):
        return None
    try:
        return dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return None


def iter_jsonl(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    yield json.loads(line)
                except json.JSONDecodeError:
                    continue
    except OSError:
        return


def text_len(content):
    if content is None:
        return 0
    if isinstance(content, str):
        return len(content)
    if isinstance(content, list):
        return sum(text_len(c.get("text") if isinstance(c, dict) else c) for c in content)
    if isinstance(content, dict):
        return text_len(content.get("text") or content.get("output") or "")
    return len(str(content))


def new_session(agent, sid, path):
    return {
        "agent": agent,
        "session_id": sid,
        "file": str(path),
        "project": None,
        "branch": None,
        "subagent": False,
        "start": None,
        "end": None,
        "models": collections.Counter(),       # model -> 出力トークン
        "tokens": collections.Counter(),       # 正規化したトークン種別
        "requests": 0,
        "user_prompts": 0,
        "tool_calls": collections.Counter(),
        "tool_errors": 0,
        "large_outputs": 0,
        "compactions": 0,
        "idle_gaps": 0,
        "peak_context": 0,
        "peak_context_ratio": None,
        "reads": collections.Counter(),
        "commands": collections.Counter(),
        "efforts": collections.Counter(),
    }


def touch_time(s, ts):
    if ts is None:
        return
    if s["start"] is None or ts < s["start"]:
        s["start"] = ts
    if s["end"] is None or ts > s["end"]:
        s["end"] = ts


# ---------------------------------------------------------------- Claude Code
def claude_roots(override):
    if override:
        return [pathlib.Path(override).expanduser()]
    roots = []
    env = os.environ.get("CLAUDE_CONFIG_DIR")
    for base in ([env] if env else []) + ["~/.claude", "~/.config/claude"]:
        p = pathlib.Path(base).expanduser() / "projects"
        if p.is_dir() and p.resolve() not in [r.resolve() for r in roots]:
            roots.append(p)
    return roots


def parse_claude_file(path, since):
    # ファイル名が sessionId、subagents/agent-*.jsonl はサブエージェントの transcript
    sub = path.parent.name == "subagents"
    sid = path.stem if not sub else f"{path.parent.parent.name}/{path.stem}"
    s = new_session("claude", sid, path)
    s["subagent"] = sub
    msgs = {}            # message.id -> (model, usage) 。ストリーミングで1応答が複数行に分かれるため重複除去
    tool_names = {}      # tool_use_id -> name
    last_ts = None
    for d in iter_jsonl(path):
        ts = parse_ts(d.get("timestamp"))
        if ts is not None and since is not None and ts < since:
            continue
        typ = d.get("type")
        if typ == "system" and d.get("subtype") == "compact_boundary":
            s["compactions"] += 1
            continue
        if typ not in ("user", "assistant"):
            continue
        if d.get("isSidechain"):
            s["subagent"] = True
        s["project"] = s["project"] or d.get("cwd")
        s["branch"] = s["branch"] or d.get("gitBranch")
        if ts is not None:
            if last_ts is not None and (ts - last_ts).total_seconds() > IDLE_GAP_SECONDS and typ == "user":
                s["idle_gaps"] += 1
            last_ts = ts
        touch_time(s, ts)
        msg = d.get("message") or {}
        content = msg.get("content")
        if typ == "assistant":
            model = msg.get("model") or "unknown"
            if model == "<synthetic>":
                continue
            mid = msg.get("id") or d.get("requestId") or d.get("uuid")
            u = msg.get("usage") or {}
            prev = msgs.get(mid)
            if prev is None:
                msgs[mid] = (model, dict(u))
            else:  # 同じ応答の後続行。各値の最大を取る
                pu = prev[1]
                for k, v in u.items():
                    if isinstance(v, (int, float)):
                        pu[k] = max(pu.get(k, 0) or 0, v)
            for c in content if isinstance(content, list) else []:
                if not isinstance(c, dict) or c.get("type") != "tool_use":
                    continue
                name = c.get("name") or "?"
                tool_names[c.get("id")] = name
                s["tool_calls"][name] += 1
                inp = c.get("input") or {}
                if name in READ_TOOLS and inp.get("file_path"):
                    s["reads"][inp["file_path"]] += 1
                if name == "Bash" and inp.get("command"):
                    s["commands"][inp["command"].strip()[:CMD_HEAD]] += 1
        else:  # user
            if d.get("isCompactSummary"):
                continue
            if isinstance(content, str):
                if not d.get("isMeta") and not content.startswith("<"):
                    s["user_prompts"] += 1
                continue
            is_prompt = False
            for c in content if isinstance(content, list) else []:
                if not isinstance(c, dict):
                    continue
                if c.get("type") == "tool_result":
                    if c.get("is_error"):
                        s["tool_errors"] += 1
                    if text_len(c.get("content")) > LARGE_OUTPUT_CHARS:
                        s["large_outputs"] += 1
                elif c.get("type") == "text" and not d.get("isMeta"):
                    is_prompt = True
            if is_prompt:
                s["user_prompts"] += 1
    for model, u in msgs.values():
        inp = int(u.get("input_tokens") or 0)
        cw = int(u.get("cache_creation_input_tokens") or 0)
        cr = int(u.get("cache_read_input_tokens") or 0)
        out = int(u.get("output_tokens") or 0)
        s["tokens"]["input_uncached"] += inp
        s["tokens"]["cache_write"] += cw
        s["tokens"]["cache_read"] += cr
        s["tokens"]["output"] += out
        s["models"][model] += out
        s["requests"] += 1
        s["peak_context"] = max(s["peak_context"], inp + cw + cr)
    return s if s["requests"] or s["user_prompts"] else None


def load_claude(roots, since):
    out = []
    for root in roots:
        for p in sorted(root.glob("**/*.jsonl")):
            s = parse_claude_file(p, since)
            if s:
                out.append(s)
    return out


# ---------------------------------------------------------------- Codex CLI
def codex_root(override):
    base = override or os.environ.get("CODEX_HOME") or "~/.codex"
    return pathlib.Path(base).expanduser()


def parse_json_maybe(v):
    if isinstance(v, str):
        try:
            return json.loads(v)
        except (json.JSONDecodeError, ValueError):
            return None
    return v if isinstance(v, dict) else None


EXIT_RE = re.compile(r"(?:Process exited with code|Exit code:?)\s*(-?\d+)")


def codex_output_failed(out):
    """function_call_output の output から失敗を推定する（形式が版で変わるため寛容に読む）。"""
    if isinstance(out, dict):
        if out.get("success") is False:
            return True
        out = out.get("content") if "content" in out else json.dumps(out)
    obj = parse_json_maybe(out)
    if isinstance(obj, dict):
        code = (obj.get("metadata") or {}).get("exit_code")
        if isinstance(code, int):
            return code != 0
    m = EXIT_RE.search(out or "") if isinstance(out, str) else None
    return bool(m and m.group(1) != "0")


def shell_command(args):
    a = parse_json_maybe(args) or {}
    cmd = a.get("command") or a.get("cmd")
    if isinstance(cmd, list):
        # ["bash", "-lc", "..."] 形式は最後の要素が本体
        cmd = cmd[-1] if len(cmd) >= 3 and cmd[0].endswith("sh") else " ".join(map(str, cmd))
    return cmd.strip() if isinstance(cmd, str) else None


def iter_codex_lines(path, skipped):
    """plain .jsonl と、Codex が古いログを圧縮した .jsonl.zst の両方を読む。"""
    if path.suffix != ".zst":
        yield from iter_jsonl(path)
        return
    data = None
    try:  # Python 3.14+ は標準ライブラリに zstd がある
        from compression import zstd  # type: ignore
        data = zstd.decompress(path.read_bytes())
    except ImportError:
        import shutil
        import subprocess
        if shutil.which("zstd"):
            r = subprocess.run(["zstd", "-dc", str(path)], capture_output=True)
            data = r.stdout if r.returncode == 0 else None
    except Exception:  # 壊れた圧縮ファイル（zstd.ZstdError 等）も読めないものとして扱う
        data = None
    if data is None:
        skipped.append(str(path))
        return
    for line in data.decode("utf-8", errors="replace").splitlines():
        try:
            yield json.loads(line)
        except json.JSONDecodeError:
            continue


def add_codex_usage(s, model, u):
    """TokenUsage を正規化して足す。

    Codex の TokenUsage は input_tokens が cached_input_tokens を含み（non_cached_input = input - cached）、
    output_tokens が reasoning_output_tokens を含む（blended_total = non_cached_input + output）。
    出典: openai/codex codex-rs/protocol/src/protocol.rs の impl TokenUsage（2026-12-10 取得）
    """
    inp = max(int(u.get("input_tokens") or 0), 0)
    cached = max(int(u.get("cached_input_tokens") or 0), 0)
    cw = max(int(u.get("cache_write_input_tokens") or 0), 0)
    out = max(int(u.get("output_tokens") or 0), 0)
    s["tokens"]["input_uncached"] += max(inp - cached - cw, 0)
    s["tokens"]["cache_read"] += cached
    s["tokens"]["cache_write"] += cw
    s["tokens"]["output"] += out
    s["tokens"]["reasoning"] += max(int(u.get("reasoning_output_tokens") or 0), 0)
    s["models"][model] += out
    s["requests"] += 1
    s["peak_context"] = max(s["peak_context"], inp)


def parse_codex_file(path, since, skipped):
    s = new_session("codex", path.name.split(".")[0], path)
    model = "unknown"
    prev_total = collections.Counter()
    count_deltas = []      # 旧形式: event_msg/token_count の累積値から出した差分
    records = []           # 新形式: token_usage_record（応答ごと・モデルつき）
    out_errors = 0         # function_call_output から推定した失敗
    exec_errors = None     # exec_command_end の exit_code（あればこちらを使う）
    last_user_ts = None
    for d in iter_codex_lines(path, skipped):
        ts = parse_ts(d.get("timestamp"))
        typ = d.get("type")
        p = d.get("payload") if isinstance(d.get("payload"), dict) else {}
        in_range = not (since and ts and ts < since)
        ptype = p.get("type")
        if typ == "session_meta":
            s["session_id"] = p.get("id") or p.get("session_id") or s["session_id"]
            s["project"] = p.get("cwd") or s["project"]
            s["branch"] = (p.get("git") or {}).get("branch") or s["branch"]
            continue
        if typ == "turn_context":
            model = p.get("model") or model
            s["project"] = s["project"] or p.get("cwd")
            if p.get("effort") and in_range:
                s["efforts"][str(p["effort"])] += 1
            continue
        if typ == "token_usage_record":
            if in_range and isinstance(p.get("usage"), dict):
                records.append((p.get("model") or model, p["usage"]))
                touch_time(s, ts)
            continue
        if typ == "event_msg" and ptype == "token_count":
            info = p.get("info") or {}
            total = info.get("total_token_usage") or {}
            delta = {k: (total.get(k) or 0) - prev_total[k] for k in
                     ("input_tokens", "cached_input_tokens", "cache_write_input_tokens",
                      "output_tokens", "reasoning_output_tokens")}
            for k in delta:
                prev_total[k] = total.get(k) or prev_total[k]
            if not in_range or not total:
                continue
            touch_time(s, ts)
            count_deltas.append((model, delta))
            last = info.get("last_token_usage") or {}
            win = info.get("model_context_window")
            if win and last.get("input_tokens"):
                s["peak_context_ratio"] = max(s["peak_context_ratio"] or 0, last["input_tokens"] / win)
            continue
        if not in_range:
            continue
        if typ == "compacted":
            s["compactions"] += 1
            continue
        touch_time(s, ts)
        if typ == "event_msg":
            if ptype == "user_message":
                s["user_prompts"] += 1
                if ts and last_user_ts and (ts - last_user_ts).total_seconds() > IDLE_GAP_SECONDS:
                    s["idle_gaps"] += 1
                last_user_ts = ts or last_user_ts
            elif ptype == "exec_command_end":
                exec_errors = (exec_errors or 0) + (1 if p.get("exit_code") not in (0, None) else 0)
            continue
        if typ != "response_item":
            continue
        if ptype in ("function_call", "custom_tool_call", "local_shell_call"):
            name = p.get("name") or ptype
            s["tool_calls"][name] += 1
            cmd = None
            if ptype == "local_shell_call":
                cmd = shell_command({"command": (p.get("action") or {}).get("command")})
            elif ptype == "function_call" and name in ("shell", "exec_command", "container.exec", "shell_command"):
                cmd = shell_command(p.get("arguments"))
            if cmd:
                s["commands"][cmd[:CMD_HEAD]] += 1
                m = READ_CMD_RE.match(cmd)
                if m:
                    s["reads"][m.group(1)] += 1
        elif ptype in ("function_call_output", "custom_tool_call_output"):
            out = p.get("output")
            if codex_output_failed(out):
                out_errors += 1
            if text_len(out) > LARGE_OUTPUT_CHARS:
                s["large_outputs"] += 1
        elif ptype == "compaction":
            s["compactions"] += 1
    # 新形式があればそれだけを使う（両方を足すと二重計上になる）
    if records:
        for m, u in records:
            add_codex_usage(s, m, u)
    else:
        for m, u in count_deltas:
            add_codex_usage(s, m, u)
    s["tool_errors"] = exec_errors if exec_errors is not None else out_errors
    return s if (s["requests"] or s["user_prompts"]) else None


READ_CMD_RE = re.compile(r"^(?:cat|sed -n \S+|head(?: -n ?\d+)?|tail(?: -n ?\d+)?|nl -ba)\s+(\S+)$")


def load_codex(root, since, skipped):
    files = {}
    for sub in ("sessions", "archived_sessions"):
        d = root / sub
        if not d.is_dir():
            continue
        for p in sorted(list(d.glob("**/rollout-*.jsonl")) + list(d.glob("**/rollout-*.jsonl.zst"))):
            # active と archived、plain と圧縮の同一セッションは、plain の新しいほうを残す
            key = p.name.removesuffix(".zst")
            cur = files.get(key)
            if cur is None or (cur.suffix == ".zst" and p.suffix != ".zst") or \
                    (cur.suffix == p.suffix and p.stat().st_mtime > cur.stat().st_mtime):
                files[key] = p
    by_id = {}
    for p in files.values():
        s = parse_codex_file(p, since, skipped)
        # ファイル名が違っても session_meta の id が同じなら同じセッション。記録の多いほうを残す
        if s and (s["session_id"] not in by_id or s["requests"] > by_id[s["session_id"]]["requests"]):
            by_id[s["session_id"]] = s
    return list(by_id.values())


# ---------------------------------------------------------------- 設定の静的な手がかり
def count_lines(p):
    try:
        return sum(1 for _ in open(p, encoding="utf-8", errors="replace"))
    except OSError:
        return None


def config_snapshot(cwd, claude_dirs, codex_dir):
    snap = {"instruction_files": [], "mcp_servers": {}}
    cands = [cwd / "CLAUDE.md", cwd / ".claude" / "CLAUDE.md", cwd / "CLAUDE.local.md", cwd / "AGENTS.md",
             pathlib.Path("~/.claude/CLAUDE.md").expanduser(), codex_dir / "AGENTS.md"]
    for p in cands:
        if p.is_file():
            snap["instruction_files"].append({"path": str(p), "lines": count_lines(p),
                                              "bytes": p.stat().st_size})
    names = set()
    for p in (cwd / ".mcp.json",):
        obj = parse_json_maybe(p.read_text(encoding="utf-8")) if p.is_file() else None
        names |= set((obj or {}).get("mcpServers", {}) or {})
    cj = pathlib.Path("~/.claude.json").expanduser()
    if cj.is_file():
        obj = parse_json_maybe(cj.read_text(encoding="utf-8", errors="replace")) or {}
        names |= set(obj.get("mcpServers", {}) or {})
        names |= set(((obj.get("projects") or {}).get(str(cwd)) or {}).get("mcpServers", {}) or {})
    snap["mcp_servers"]["claude"] = sorted(names)
    toml = codex_dir / "config.toml"
    if toml.is_file():
        txt = toml.read_text(encoding="utf-8", errors="replace")
        snap["mcp_servers"]["codex"] = sorted(set(re.findall(r"^\[mcp_servers\.([^\].]+)\]", txt, re.M)))
        snap["codex_config_keys"] = sorted(set(re.findall(r"^(model[a-z_]*|tool_output_token_limit|project_doc_max_bytes)\s*=",
                                                      txt, re.M)))
    return snap


# ---------------------------------------------------------------- 集計
def cache_hit(t):
    denom = t["input_uncached"] + t["cache_write"] + t["cache_read"]
    return round(t["cache_read"] / denom, 3) if denom else None


def session_view(s):
    t = s["tokens"]
    dur = (s["end"] - s["start"]).total_seconds() / 60 if s["start"] and s["end"] else None
    calls = sum(s["tool_calls"].values())
    return {
        "agent": s["agent"],
        "session_id": s["session_id"],
        "project": s["project"],
        "branch": s["branch"],
        "subagent": s["subagent"],
        "start": s["start"].isoformat() if s["start"] else None,
        "duration_min": round(dur, 1) if dur is not None else None,
        "tokens": dict(t),
        "tokens_total": sum(v for k, v in t.items() if k != "reasoning"),
        "cache_hit": cache_hit(t),
        "requests": s["requests"],
        "user_prompts": s["user_prompts"],
        "tool_calls": calls,
        "top_tools": s["tool_calls"].most_common(5),
        "tool_errors": s["tool_errors"],
        "large_outputs": s["large_outputs"],
        "compactions": s["compactions"],
        "idle_gaps": s["idle_gaps"],
        "peak_context": s["peak_context"],
        "peak_context_ratio": round(s["peak_context_ratio"], 3) if s["peak_context_ratio"] else None,
        "models": dict(s["models"]),
        "efforts": dict(s["efforts"]),
        "repeated_reads": [(k, v) for k, v in s["reads"].most_common(5) if v >= REPEAT_MIN],
        "repeated_commands": [(k, v) for k, v in s["commands"].most_common(5) if v >= REPEAT_MIN],
        "file": s["file"],
    }


def signals_for(v):
    sig = []
    if v["agent"] == "claude" and v["peak_context"] > CONTEXT_PEAK_TOKENS:
        sig.append("context_bloat")
    if v["agent"] == "codex" and (v["peak_context_ratio"] or 0) > CONTEXT_PEAK_RATIO:
        sig.append("context_bloat")
    if v["user_prompts"] >= LONG_SESSION_PROMPTS:
        sig.append("long_session")
    if v["compactions"] >= 2:
        sig.append("frequent_compaction")
    if v["repeated_reads"]:
        sig.append("repeated_read")
    if v["repeated_commands"]:
        sig.append("repeated_command")
    if v["large_outputs"]:
        sig.append("large_tool_output")
    if v["tool_calls"] >= ERROR_RATE_MIN_CALLS and v["tool_errors"] / v["tool_calls"] > ERROR_RATE:
        sig.append("tool_errors")
    if v["agent"] == "claude" and v["idle_gaps"] >= 3:
        sig.append("idle_gaps")
    return sig


def summarize(sessions):
    by_agent = {}
    for agent in sorted({s["agent"] for s in sessions}):
        ss = [s for s in sessions if s["agent"] == agent]
        t = collections.Counter()
        models = collections.Counter()
        tools = collections.Counter()
        daily = collections.Counter()
        projects = collections.Counter()
        efforts = collections.Counter()
        sub_tokens = 0
        for s in ss:
            t.update(s["tokens"])
            models.update(s["models"])
            tools.update(s["tool_calls"])
            efforts.update(s["efforts"])
            tot = sum(v for k, v in s["tokens"].items() if k != "reasoning")
            if s["start"]:
                daily[s["start"].date().isoformat()] += tot
            projects[s["project"] or "?"] += tot
            if s["subagent"]:
                sub_tokens += tot
        total = sum(v for k, v in t.items() if k != "reasoning")
        calls = sum(tools.values())
        main = [s for s in ss if not s["subagent"]]
        by_agent[agent] = {
            "sessions": len(main),
            "subagent_transcripts": len(ss) - len(main),
            "tokens": dict(t),
            "tokens_total": total,
            "cache_hit": cache_hit(t),
            "subagent_token_share": round(sub_tokens / total, 3) if total else None,
            "output_tokens_by_model": dict(models.most_common()),
            "efforts": dict(efforts),
            "tool_calls": calls,
            "tool_error_rate": round(sum(s["tool_errors"] for s in ss) / calls, 3) if calls else None,
            "top_tools": tools.most_common(10),
            "compactions": sum(s["compactions"] for s in ss),
            "median_prompts_per_session": sorted(s["user_prompts"] for s in main)[len(main) // 2] if main else None,
            "tokens_by_day": dict(sorted(daily.items())),
            "tokens_by_project": dict(projects.most_common(10)),
        }
    return by_agent


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--days", type=int, default=30, help="直近 N 日（0 で全期間）")
    ap.add_argument("--agent", choices=["all", "claude", "codex"], default="all")
    ap.add_argument("--project", help="cwd にこの文字列を含むセッションだけ")
    ap.add_argument("--claude-dir", help="Claude Code の projects ディレクトリ（既定: 自動検出）")
    ap.add_argument("--codex-dir", help="Codex のホーム（既定: $CODEX_HOME か ~/.codex）")
    ap.add_argument("--top", type=int, default=TOP_SESSIONS, help="トークン上位セッションの件数")
    ap.add_argument("--format", choices=["json", "text"], default="json")
    a = ap.parse_args(argv)

    since = None
    if a.days > 0:
        since = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=a.days)

    croots = claude_roots(a.claude_dir)
    xroot = codex_root(a.codex_dir)
    sessions = []
    skipped = []
    if a.agent in ("all", "claude"):
        sessions += load_claude(croots, since)
    if a.agent in ("all", "codex"):
        sessions += load_codex(xroot, since, skipped)
    if a.project:
        sessions = [s for s in sessions if a.project in (s["project"] or "")]

    views = [session_view(s) for s in sessions]
    sig_count = collections.Counter()
    for v in views:
        v["signals"] = signals_for(v)
        for x in v["signals"]:
            sig_count[(v["agent"], x)] += 1
    views.sort(key=lambda v: v["tokens_total"], reverse=True)

    report = {
        "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "period_days": a.days or None,
        "sources": {"claude": [str(r) for r in croots], "codex": str(xroot) if xroot.is_dir() else None},
        "thresholds": {"repeat_min": REPEAT_MIN, "large_output_chars": LARGE_OUTPUT_CHARS,
                       "long_session_prompts": LONG_SESSION_PROMPTS, "context_peak_tokens": CONTEXT_PEAK_TOKENS,
                       "context_peak_ratio": CONTEXT_PEAK_RATIO, "idle_gap_seconds": IDLE_GAP_SECONDS,
                       "error_rate": ERROR_RATE},
        "summary": summarize(sessions),
        "signal_counts": {f"{k[0]}:{k[1]}": n for k, n in sorted(sig_count.items())},
        "top_sessions": views[: a.top],
        "config": config_snapshot(pathlib.Path.cwd(), croots, xroot),
    }
    if skipped:
        report["unreadable_compressed"] = {"count": len(skipped), "hint": "zstd コマンドか Python 3.14+ があれば読める",
                                           "examples": skipped[:3]}
    if not sessions:
        report["note"] = "対象期間にセッションが見つからなかった。--days 0 や --claude-dir/--codex-dir を確認する"

    if a.format == "json":
        json.dump(report, sys.stdout, ensure_ascii=False, indent=1, default=str)
        print()
        return 0
    print(f"期間: 直近{a.days}日" if a.days else "期間: 全期間")
    for agent, sm in report["summary"].items():
        print(f"\n[{agent}] セッション {sm['sessions']}（サブエージェント {sm['subagent_transcripts']}）"
              f" / トークン計 {sm['tokens_total']:,} / キャッシュ読込率 {sm['cache_hit']}"
              f" / ツール失敗率 {sm['tool_error_rate']} / 圧縮 {sm['compactions']}")
        print("  出力トークン（モデル別）:", ", ".join(f"{m} {n:,}" for m, n in sm["output_tokens_by_model"].items()))
    print("\nシグナル（セッション数）:", ", ".join(f"{k}={n}" for k, n in report["signal_counts"].items()) or "なし")
    print("\nトークン上位セッション:")
    for v in report["top_sessions"]:
        print(f"  {v['agent']:6} {v['tokens_total']:>12,}  {v['start'] or '?':.16}  {v['project'] or '?'}"
              f"  [{', '.join(v['signals'])}]")
    return 0


if __name__ == "__main__":
    sys.exit(main())
