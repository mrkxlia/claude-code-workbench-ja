#!/usr/bin/env python3
"""Claude Code と Codex CLI のローカルセッションログを読み、トークン消費とセッション傾向を JSON で出す。

- 読み取り専用・ネットワーク不使用・標準ライブラリのみ（Python 3.9+）
- プロンプト本文・応答本文・ツール出力の中身は出力しない（件数・サイズ・ツール名・ファイルパス・
  コマンド先頭だけ。コマンド中の秘密らしい値は伏せる）
- 金額は出さない。単価は変わるので、金額が要るときは ccusage 等の価格表を持つツールに任せる
- 「signals」は改善候補の手がかりであり、判定ではない。閾値は経験則で、公式値ではない
  （解釈は references/improvement-catalog.md が持つ）
- 壊れた行・想定外の型は読み飛ばす。ファイル単位で読めなかったものは unreadable に件数で出す

使い方:
  python3 analyze_sessions.py                     # 直近30日・両方
  python3 analyze_sessions.py --days 7 --agent codex
  python3 analyze_sessions.py --project myrepo --format text
  python3 analyze_sessions.py --compare-at 2026-12-01 --days 7   # 変更日の前後7日を比べる
"""
from __future__ import annotations

import argparse
import collections
import datetime as dt
import hashlib
import json
import os
import pathlib
import re
import sys

# ---- 経験則の閾値（公式値ではない。変えるときはここだけ直す） ----
REPEAT_MIN = 3              # 同一ファイルの読み取り・同一コマンドを「繰り返し」とみなす回数
LARGE_OUTPUT_CHARS = 20000  # ツール出力1件がこれを超えたら「大きい」（約5千トークン）
LONG_SESSION_PROMPTS = 30   # 1セッションのユーザー発話数がこれ以上なら「長い」
CONTEXT_PEAK_TOKENS = 150000  # Claude: 1リクエストの入力（キャッシュ込み）がこれを超えたら「膨張」（--context-peak で変更）
CONTEXT_PEAK_RATIO = 0.8    # Codex: 入力 / model_context_window がこれを超えたら「膨張」
CACHE_MISS_MIN_CONTEXT = 10000  # Claude: 直前の文脈がこれ以上あるときだけキャッシュミスを判定する
CACHE_MISS_COUNT = 3        # Claude: 1セッションのキャッシュミスがこれ以上なら signal
IDLE_SECONDS = 300          # キャッシュミス直前の間隔がこれを超えたら「離席後の再開」として別に数える
ERROR_RATE = 0.15           # ツール失敗率（ユーザーによる拒否は含めない）
ERROR_RATE_MIN_CALLS = 10
TOP_SESSIONS = 10
CMD_HEAD = 80               # コマンドは先頭だけ出す

READ_TOOLS = {"Read", "NotebookRead"}
# Claude Code の tool_result で is_error でも「失敗」ではなく利用者の拒否・フックによる阻止とみなす文言
REJECT_RE = re.compile(r"doesn't want to proceed|tool use was rejected|was blocked by|denied by|permission to use .* (?:was|has been) denied",
                       re.I)
SECRET_RE = re.compile(r"(?i)((?:authorization|bearer|token|password|passwd|secret|api[_-]?key)\s*[:=]?\s*)\S+"
                       r"|\b(?:sk|ghp|gho|github_pat|xox[bp])[-_][A-Za-z0-9_-]{8,}")

# ---- ツールの使い方（経験則。改善の候補を出すだけで、無駄と判定するものではない） ----
INLINE_SCRIPT_MIN = 5       # 1セッションでその場で書いて実行したスクリプト（python -c・heredoc・使い捨てファイル）の数
SHELL_FOR_TOOL_MIN = 10     # Claude: 専用ツール（Read・Grep・Glob）で済む読み取り・検索をシェルでした回数
SERIAL_RUN_MIN = 3          # Claude: 読み取り専用ツール1つだけの応答がこれ以上続いたら「同時に呼べた候補」
SERIAL_CALLS_MIN = 6        # その候補の呼び出しが1セッションでこれ以上なら signal
RETRY_MIN = 2               # 失敗した呼び出しを、同じ入力のまま直後に繰り返した回数
READ_AFTER_EDIT_MIN = 3     # Claude: 編集・書き込みの直後に同じファイルを読み直した回数
FULL_REWRITE_MIN = 2        # Claude: 既に読んだ・書いたファイルを Write で丸ごと書き直した回数
INTERRUPT_MIN = 3           # 利用者が応答を途中で止めた回数
POLL_MIN = 3                # sleep を含むコマンドの回数
SETUP_SESSIONS_MIN = 3      # 同じ準備コマンド（install 等）がこれ以上のセッションに出たら「毎回の準備」
SMALL_SUBAGENT_CALLS = 2    # ツール呼び出しがこれ以下のサブエージェントを「小さな委任」として数える

READONLY_TOOLS = {"Read", "NotebookRead", "Grep", "Glob", "LS", "WebFetch", "WebSearch"}
EDIT_TOOLS = {"Edit", "MultiEdit", "Write", "NotebookEdit"}
SCRIPT_EXT = (".py", ".js", ".mjs", ".ts", ".sh", ".rb", ".pl")
INLINE_RE = re.compile(r"\b(?:python[0-9.]*|node|deno|bun|ruby|perl|php)(?:\s+-[A-Za-z]+)*\s+(?:-[ce]\b|-(?=\s|$)|<<)")
HEREDOC_RE = re.compile(r"<<-?\s*(['\"]?)(\w+)\1([^\n]*)\n.*?^[ \t]*\2[ \t]*$", re.S | re.M)
SEG_RE = re.compile(r"&&|\|\||;|\n")
SLEEP_RE = re.compile(r"(?:^|[\s;&|(])sleep\s+(\d+(?:\.\d+)?)")
SETUP_RE = re.compile(r"^(?:sudo\s+)?(?:pip3?|uv(?: pip)?|npm|pnpm|yarn|bun|apt-get|apt|brew|poetry|bundle|gem|composer|conda|mamba)"
                      r"\s+(?:install|i|ci|sync|add)\b")


def D(v):
    return v if isinstance(v, dict) else {}


def num(v):
    return int(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else 0


def parse_ts(s):
    if not s or not isinstance(s, str):
        return None
    try:
        t = dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return None
    return t if t.tzinfo else t.replace(tzinfo=dt.timezone.utc)


def json_lines(text_iter):
    for line in text_iter:
        line = line.strip()
        if not line:
            continue
        try:
            d = json.loads(line)
        except (json.JSONDecodeError, ValueError):
            continue
        if isinstance(d, dict):
            yield d


def iter_jsonl(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        yield from json_lines(f)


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


def text_of(content):
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return " ".join(text_of(c.get("text") if isinstance(c, dict) else c) for c in content)
    return ""


def clean_cmd(cmd):
    return SECRET_RE.sub(lambda m: (m.group(1) or "") + "***", cmd.strip())[:CMD_HEAD]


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
        "tool_errors": collections.Counter(),  # tool name -> 失敗数
        "tool_rejected": 0,
        "large_outputs": 0,
        "compactions": 0,
        "cache_misses": 0,
        "cache_misses_after_idle": 0,
        "cache_ttl": collections.Counter(),
        "cache_miss_reasons": collections.Counter(),
        "peak_context": 0,
        "peak_context_ratio": None,
        "reads": collections.Counter(),
        "commands": collections.Counter(),
        "efforts": collections.Counter(),
        "habits": collections.Counter(),       # ツールの使い方の手がかり（command_habits 等が数える）
        "script_hashes": collections.Counter(),  # その場のスクリプト本文のハッシュ（本文は持たない）
        "setup_cmds": set(),
    }


def strip_heredocs(cmd):
    return HEREDOC_RE.sub(lambda m: "<<" + m.group(2) + m.group(3), cmd)


def command_habits(s, cmd, shell_kinds):
    """シェルコマンド1件から使い方の手がかりを数える。本文は出さず、同じスクリプトかの判定にハッシュだけ持つ。

    shell_kinds: シェルでの読み取り・検索を数えるか（専用ツールがある Claude Code だけ True）。
    """
    h = s["habits"]
    if INLINE_RE.search(cmd):
        h["inline_script"] += 1
        h["inline_script_lines"] += cmd.count("\n") + 1
        s["script_hashes"][hashlib.sha1(re.sub(r"\s+", " ", cmd.strip()).encode()).hexdigest()[:10]] += 1
    secs = SLEEP_RE.findall(cmd)
    if secs:
        h["sleep_calls"] += 1
        h["sleep_seconds"] += int(sum(float(x) for x in secs))
    kinds = set()
    for seg in SEG_RE.split(strip_heredocs(cmd)):
        head = seg.split("|")[0].strip()   # パイプの後ろ（grep でのしぼり込み等）は数えない
        w = head.split()
        if not w:
            continue
        if SETUP_RE.match(head):
            s["setup_cmds"].add(clean_cmd(head))
        if not shell_kinds:
            continue
        if w[0] in ("cat", "head", "tail", "less", "more", "nl") and not re.search(r"[<>]", head):
            kinds.add("shell_read")
        elif w[0] == "sed" and "-n" in w and not any(x.startswith("-i") for x in w):
            kinds.add("shell_read")
        elif w[0] in ("grep", "rg", "egrep", "ag"):
            kinds.add("shell_search")
        elif w[0] == "find" and not re.search(r"-exec|-delete", head):
            kinds.add("shell_find")
    for k in kinds:
        h[k] += 1


def finish_claude_calls(s, stt, new_keys):
    """ツール呼び出しを、重複除去で残った応答の分だけ数える（再開で別ファイルにコピーされた履歴を二重に数えない）。"""
    calls = [c for c in stt["calls"] if c[0] in new_keys]
    res, h = stt["results"], s["habits"]
    touched, script_files = set(), set()
    for i, (key, tid, name, inp) in enumerate(calls):
        s["tool_calls"][name] += 1
        err, rej, large = res.get(tid, (False, False, False))
        if rej:
            s["tool_rejected"] += 1
        elif err:
            s["tool_errors"][name] += 1
        if large:
            s["large_outputs"] += 1
        fp = inp.get("file_path") if isinstance(inp.get("file_path"), str) else None
        if name in READ_TOOLS and fp:
            s["reads"][fp] += 1
        if name == "Bash" and isinstance(inp.get("command"), str):
            cmd = inp["command"]
            s["commands"][clean_cmd(cmd)] += 1
            command_habits(s, cmd, shell_kinds=True)
            for b in [b for b in script_files if b in cmd]:
                h["throwaway_script_files"] += 1   # プロジェクト外に書いたスクリプトを実行した
                script_files.discard(b)
        nxt = calls[i + 1] if i + 1 < len(calls) else None
        if err and not rej and nxt and nxt[2] == name and nxt[3] == inp:
            h["retry_after_error"] += 1
        if name in EDIT_TOOLS and fp and not err:
            if name == "Write" and fp in touched:
                h["full_rewrite"] += 1
                h["full_rewrite_chars"] += len(inp["content"]) if isinstance(inp.get("content"), str) else 0
            if nxt and nxt[2] in READ_TOOLS and nxt[3].get("file_path") == fp:
                h["read_after_edit"] += 1
            if name == "Write" and fp.endswith(SCRIPT_EXT) and not (s["project"] and fp.startswith(s["project"])):
                script_files.add(os.path.basename(fp))
        if fp:
            touched.add(fp)
    # 読み取り専用ツール1つだけの応答が続いた区間 = 1回の応答で同時に呼べた候補（前の結果に依存する読み取りも含む）
    names = collections.defaultdict(list)
    for key, _, name, _ in calls:
        names[key].append(name)
    run = 0
    for k in stt["order"] + [None]:
        n = names.get(k) if k in new_keys else None
        if n is not None and len(n) == 1 and n[0] in READONLY_TOOLS:
            run += 1
            continue
        if run >= SERIAL_RUN_MIN:
            h["serial_read_calls"] += run
        run = 0


def touch_time(s, ts):
    if ts is None:
        return
    if s["start"] is None or ts < s["start"]:
        s["start"] = ts
    if s["end"] is None or ts > s["end"]:
        s["end"] = ts


def recent_files(paths, since):
    """最終更新が期間より前のファイルは、期間内の行を含みえないので読まない。"""
    if since is None:
        return list(paths)
    cut = since.timestamp()
    out = []
    for p in paths:
        try:
            if p.stat().st_mtime >= cut:
                out.append(p)
        except OSError:
            continue
    return out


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


def in_window(ts, since, until):
    if ts is None:
        return True
    return not ((since is not None and ts < since) or (until is not None and ts >= until))


def parse_claude_file(path, since, seen, fmt, until=None):
    """1ファイルを読む。返り値は session のリスト（親と、旧形式で混ざったサイドチェーン）。

    seen は全ファイル共通の message.id の集合。再開で履歴が別ファイルへコピーされても二重に数えない
    （ストリーミングで1応答が同じファイルの複数行に分かれるものは、ファイル内で各値の最大を取ってまとめる）。
    requestId は鍵に含めない。requestId の無い行で行ごとに別の鍵になり、2〜3倍に数える不具合が
    他ツールで報告されている（ccusage#1837）。message.id が無い行だけ uuid で代用する。
    """
    is_sub_file = path.parent.name == "subagents"
    sid = path.stem if not is_sub_file else f"{path.parent.parent.name}/{path.stem}"
    main = new_session("claude", sid, path)
    main["subagent"] = is_sub_file
    side = None
    # id(session) -> msgs: {key: [ts, model, usage]}、calls: [(key, tool_use_id, name, input)]、
    # order: 応答の key の並び（利用者の発話は None で区切る）、results: {tool_use_id: (失敗, 拒否, 大きい)}
    state = {}

    def st(s):
        return state.setdefault(id(s), {"msgs": {}, "calls": [], "order": [], "results": {}})

    for d in iter_jsonl(path):
        ts = parse_ts(d.get("timestamp"))
        if isinstance(d.get("version"), str):
            fmt["claude_versions"][d["version"]] += 1
        if not in_window(ts, since, until):
            continue
        s = main
        if d.get("isSidechain") is True and not is_sub_file:
            # 旧形式: 親ファイルにサブエージェントの行が混ざる。行単位で別セッションに振り分ける
            if side is None:
                side = new_session("claude", f"{sid}/sidechain", path)
                side["subagent"] = True
            s = side
        typ = d.get("type")
        if typ == "system" and d.get("subtype") == "compact_boundary":
            s["compactions"] += 1
            continue
        if typ not in ("user", "assistant"):
            continue
        if isinstance(d.get("cwd"), str):
            s["project"] = s["project"] or d["cwd"]
        if isinstance(d.get("gitBranch"), str):
            s["branch"] = s["branch"] or d["gitBranch"]
        touch_time(s, ts)
        msg = D(d.get("message"))
        content = msg.get("content")
        if typ == "assistant":
            model = msg.get("model") if isinstance(msg.get("model"), str) else "unknown"
            if model == "<synthetic>":
                continue
            key = msg.get("id") or d.get("uuid")
            u = D(msg.get("usage"))
            if not u:
                fmt["claude_assistant_without_usage"] += 1
            reason = D(msg.get("diagnostics")).get("cache_miss_reason")
            if isinstance(reason, str) and key not in st(s)["msgs"]:
                s["cache_miss_reasons"][reason] += 1
            msgs = st(s)["msgs"]
            if key not in msgs:
                msgs[key] = [ts, model, {}]
                st(s)["order"].append(key)
            pu = msgs[key][2]
            for k, v in u.items():
                if isinstance(v, (int, float)):
                    pu[k] = max(pu.get(k, 0), v)
                elif k == "cache_creation" and isinstance(v, dict):
                    cc = pu.setdefault("cache_creation", {})
                    for kk, vv in v.items():
                        cc[kk] = max(cc.get(kk, 0), num(vv))
            for c in content if isinstance(content, list) else []:
                if not isinstance(c, dict) or c.get("type") != "tool_use":
                    continue
                name = c.get("name") if isinstance(c.get("name"), str) else "?"
                st(s)["calls"].append((key, c.get("id"), name, D(c.get("input"))))
        else:  # user
            if d.get("isCompactSummary"):
                continue
            if isinstance(content, str):
                if not d.get("isMeta") and not content.startswith("<"):
                    s["user_prompts"] += 1
                    st(s)["order"].append(None)
                continue
            is_prompt = False
            for c in content if isinstance(content, list) else []:
                if not isinstance(c, dict):
                    continue
                if c.get("type") == "tool_result":
                    err = bool(c.get("is_error"))
                    st(s)["results"][c.get("tool_use_id")] = (
                        err, err and bool(REJECT_RE.search(text_of(c.get("content")))),
                        text_len(c.get("content")) > LARGE_OUTPUT_CHARS)
                elif c.get("type") == "text" and not d.get("isMeta"):
                    if str(c.get("text", "")).startswith("[Request interrupted"):
                        if d.get("uuid") not in seen:   # 再開でコピーされた行は数えない
                            s["habits"]["interrupts"] += 1
                            seen.add(d.get("uuid"))
                        st(s)["order"].append(None)
                    else:
                        is_prompt = True
            if is_prompt:
                s["user_prompts"] += 1
                st(s)["order"].append(None)

    out = []
    for s in (main, side):
        if s is None:
            continue
        rows = sorted(((ts, m, u) for key, (ts, m, u) in st(s)["msgs"].items() if key not in seen),
                      key=lambda r: r[0] or dt.datetime.min.replace(tzinfo=dt.timezone.utc))
        finish_claude_calls(s, st(s), {k for k in st(s)["msgs"] if k not in seen})
        seen.update(k for k in st(s)["msgs"] if k is not None)
        prev_ctx, prev_ts = 0, None
        for ts, model, u in rows:
            inp, cw = num(u.get("input_tokens")), num(u.get("cache_creation_input_tokens"))
            cr, out_t = num(u.get("cache_read_input_tokens")), num(u.get("output_tokens"))
            s["tokens"]["input_uncached"] += inp
            s["tokens"]["cache_write"] += cw
            s["tokens"]["cache_read"] += cr
            s["tokens"]["output"] += out_t
            s["models"][model] += out_t
            s["requests"] += 1
            ctx = inp + cw + cr
            s["peak_context"] = max(s["peak_context"], ctx)
            cc = D(u.get("cache_creation"))
            if num(cc.get("ephemeral_1h_input_tokens")):
                s["cache_ttl"]["1h"] += 1
            elif num(cc.get("ephemeral_5m_input_tokens")):
                s["cache_ttl"]["5m"] += 1
            # 直前の文脈の大半を読めず、書き直している = キャッシュミス（圧縮直後は文脈が縮むので該当しない）。
            # 本体が記録した diagnostics.cache_miss_reason があるセッションでは、そちらを正とする（下で置き換える）
            if prev_ctx >= CACHE_MISS_MIN_CONTEXT and cr < prev_ctx * 0.5 and cw >= prev_ctx * 0.5:
                s["cache_misses"] += 1
                if ts and prev_ts and (ts - prev_ts).total_seconds() > IDLE_SECONDS:
                    s["cache_misses_after_idle"] += 1
            prev_ctx, prev_ts = ctx, ts or prev_ts
        if s["cache_miss_reasons"]:
            s["cache_misses"] = sum(s["cache_miss_reasons"].values())
            s["cache_miss_source"] = "diagnostics"
        if s["requests"] or s["user_prompts"]:
            out.append(s)
    return out


def load_claude(roots, since, unreadable, fmt, until=None):
    out = []
    seen = set()
    files = []
    for root in roots:
        files += root.glob("**/*.jsonl")
    files = recent_files(files, since)
    files.sort(key=lambda p: p.stat().st_mtime)  # 古いファイルを先に読み、コピー元の側で数える
    for p in files:
        try:
            out += parse_claude_file(p, since, seen, fmt, until)
        except Exception as e:  # 1ファイルの破損で全体を止めない
            unreadable.append(f"{p}: {type(e).__name__}")
    return out


# ---------------------------------------------------------------- Codex CLI
def codex_root(override):
    base = override or os.environ.get("CODEX_HOME") or "~/.codex"
    return pathlib.Path(base).expanduser()


def parse_json_maybe(v):
    if isinstance(v, str):
        try:
            v = json.loads(v)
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
    if obj is not None:
        code = D(obj.get("metadata")).get("exit_code")
        if isinstance(code, int):
            return code != 0
    m = EXIT_RE.search(out) if isinstance(out, str) else None
    return bool(m and m.group(1) != "0")


def shell_command(args):
    a = parse_json_maybe(args) or {}
    cmd = a.get("command") or a.get("cmd")
    if isinstance(cmd, list):
        # ["bash", "-lc", "..."] 形式は最後の要素が本体
        cmd = cmd[-1] if len(cmd) >= 3 and str(cmd[0]).endswith("sh") else " ".join(map(str, cmd))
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
    yield from json_lines(data.decode("utf-8", errors="replace").splitlines())


USAGE_KEYS = ("input_tokens", "cached_input_tokens", "cache_write_input_tokens",
              "output_tokens", "reasoning_output_tokens")


def add_codex_usage(s, model, u):
    """TokenUsage を正規化して足す。

    Codex の TokenUsage は input_tokens が cached_input_tokens を含み（non_cached_input = input - cached）、
    output_tokens が reasoning_output_tokens を含む（blended_total = non_cached_input + output）。
    出典: openai/codex codex-rs/protocol/src/protocol.rs の impl TokenUsage（2026-12-10 取得）
    """
    inp = max(num(u.get("input_tokens")), 0)
    cached = max(num(u.get("cached_input_tokens")), 0)
    cw = max(num(u.get("cache_write_input_tokens")), 0)
    out = max(num(u.get("output_tokens")), 0)
    s["tokens"]["input_uncached"] += max(inp - cached - cw, 0)
    s["tokens"]["cache_read"] += cached
    s["tokens"]["cache_write"] += cw
    s["tokens"]["output"] += out
    s["tokens"]["reasoning"] += max(num(u.get("reasoning_output_tokens")), 0)
    s["models"][model] += out
    s["requests"] += 1
    s["peak_context"] = max(s["peak_context"], inp)


# RolloutItemWire のタグ（openai/codex codex-rs/history/src/rollout_payload.rs、2026-12-10 取得）。
# これ以外の type は形式が変わった兆候として件数を出す
CODEX_KNOWN_TYPES = {"session_meta", "dynamic_tools_updated", "response_item", "inter_agent_communication",
                     "inter_agent_communication_metadata", "compacted", "turn_context", "token_usage_record",
                     "world_state", "retained_context", "security_risk_score", "event_msg", "realtime_item"}
SHELL_TOOLS = ("shell", "exec_command", "container.exec", "shell_command")
READ_CMD_RE = re.compile(r"^(?:cat|sed -n \S+|head(?: -n ?\d+)?|tail(?: -n ?\d+)?|nl -ba)\s+(\S+)$")


def parse_codex_file(path, since, skipped, seen_responses, fmt, until=None):
    s = new_session("codex", path.name.split(".")[0], path)
    model = "unknown"
    prev_total = collections.Counter()
    pre_deltas = []        # 旧形式: event_msg/token_count の累積値から出した差分（最初の token_usage_record より前）
    records = []           # 新形式: token_usage_record（応答ごと・モデルつき）
    first_thread = None    # 最初の record の thread_token_usage（それ以前の累積を知るため）
    count_out_of_range = False
    call_names = {}        # call_id -> tool name
    failed = {}            # call_id -> bool（exec_command_end があればそれを優先）
    exec_seen = set()
    loose_failures = collections.Counter()  # call_id の無い出力の失敗
    compact = collections.Counter()
    calls = []             # [(call_id, name, arguments)]（失敗の直後の同じ呼び出しを数えるため）
    replayed = set()       # fork・サブエージェントに再生された親の呼び出し
    for d in iter_codex_lines(path, skipped):
        ts = parse_ts(d.get("timestamp"))
        typ = d.get("type")
        p = D(d.get("payload"))
        in_range = in_window(ts, since, until)
        ptype = p.get("type")
        if typ not in CODEX_KNOWN_TYPES:
            fmt["codex_unknown_types"][str(typ)] += 1
        if typ == "session_meta":
            s["session_id"] = p.get("id") or p.get("session_id") or s["session_id"]
            if isinstance(p.get("cwd"), str):
                s["project"] = p["cwd"]
            if isinstance(p.get("cli_version"), str):
                fmt["codex_cli_versions"][p["cli_version"]] += 1
            s["branch"] = D(p.get("git")).get("branch") or s["branch"]
            src = p.get("source")
            # SessionSource は lowercase の外部タグ: サブエージェントは {"subagent": ...}
            if (isinstance(src, dict) and "subagent" in src) or src == "subagent" or p.get("thread_source") == "subagent":
                s["subagent"] = True
            continue
        if typ == "turn_context":
            model = p.get("model") if isinstance(p.get("model"), str) else model
            if isinstance(p.get("cwd"), str):
                s["project"] = s["project"] or p["cwd"]
            if isinstance(p.get("effort"), str) and in_range:
                s["efforts"][p["effort"]] += 1
            continue
        if typ == "token_usage_record":
            rid = p.get("response_id")
            if isinstance(rid, str) and rid in seen_responses:
                # fork・サブエージェントの rollout に親の記録が再生されたもの。全ファイルで1回だけ数える
                fmt["codex_replayed_records"] += 1
                continue
            if isinstance(rid, str):
                seen_responses.add(rid)
            if in_range and isinstance(p.get("usage"), dict):
                if not records and isinstance(p.get("thread_token_usage"), dict):
                    first_thread = (p["thread_token_usage"], p["usage"])
                records.append((p.get("model") if isinstance(p.get("model"), str) else model, p["usage"]))
                touch_time(s, ts)
            continue
        if typ == "event_msg" and ptype == "token_count":
            info = D(p.get("info"))
            total = D(info.get("total_token_usage"))
            if not total:
                continue
            cur = {k: num(total.get(k)) for k in USAGE_KEYS}
            if any(cur[k] < prev_total[k] for k in USAGE_KEYS):  # 累積が減った = 数え直し。今回の値を差分とする
                prev_total = collections.Counter()
            delta = {k: cur[k] - prev_total[k] for k in USAGE_KEYS}
            prev_total = collections.Counter(cur)
            if not in_range:
                count_out_of_range = True
                continue
            last = D(info.get("last_token_usage"))
            win = num(info.get("model_context_window"))
            if win and num(last.get("input_tokens")):
                s["peak_context_ratio"] = max(s["peak_context_ratio"] or 0, num(last["input_tokens"]) / win)
            if not any(delta.values()):  # 同じ累積値の繰り返し
                continue
            touch_time(s, ts)
            if not records:
                pre_deltas.append((model, delta))
            continue
        if not in_range:
            continue
        touch_time(s, ts)
        if typ == "compacted":
            compact["compacted"] += 1
            continue
        if typ == "event_msg":
            if ptype == "user_message":
                s["user_prompts"] += 1
            elif ptype == "context_compacted":
                compact["event"] += 1
            elif ptype == "turn_aborted" and p.get("reason") in (None, "interrupted"):
                s["habits"]["interrupts"] += 1
            elif ptype == "exec_command_end":
                cid = p.get("call_id")
                code = p.get("exit_code")
                if cid is not None and isinstance(code, int):
                    failed[cid] = code != 0
                    exec_seen.add(cid)
            continue
        if typ != "response_item":
            continue
        if ptype in ("function_call", "custom_tool_call", "local_shell_call"):
            name = p.get("name") if isinstance(p.get("name"), str) else ptype
            cid = p.get("call_id")
            if isinstance(cid, str):
                if "call:" + cid in seen_responses:
                    fmt["codex_replayed_calls"] += 1
                    replayed.add(cid)
                    continue
                seen_responses.add("call:" + cid)
            s["tool_calls"][name] += 1
            if cid is not None:
                call_names[cid] = name
            calls.append((cid, name, p.get("arguments") if "arguments" in p else p.get("action")))
            cmd = None
            if ptype == "local_shell_call":
                cmd = shell_command({"command": D(p.get("action")).get("command")})
            elif ptype == "function_call" and name in SHELL_TOOLS:
                cmd = shell_command(p.get("arguments"))
            if cmd:
                s["commands"][clean_cmd(cmd)] += 1
                command_habits(s, cmd, shell_kinds=False)   # Codex はシェルが読み取りの正規の手段
                m = READ_CMD_RE.match(cmd)
                if m:
                    s["reads"][m.group(1)] += 1
        elif ptype in ("function_call_output", "custom_tool_call_output"):
            out = p.get("output")
            cid = p.get("call_id")
            if cid in replayed:
                continue
            bad = codex_output_failed(out)
            if cid is None:
                if bad:
                    loose_failures["?"] += 1
            elif cid not in exec_seen:
                failed[cid] = failed.get(cid, False) or bad
            if text_len(out) > LARGE_OUTPUT_CHARS:
                s["large_outputs"] += 1
        elif ptype == "compaction":
            compact["item"] += 1

    # トークン: 新形式（record）があれば record を数え、それより前の旧形式の分だけ token_count から足す（二重計上しない）
    if records:
        if first_thread and not count_out_of_range:
            thread, usage = first_thread
            before = {k: max(num(thread.get(k)) - num(usage.get(k)), 0) for k in USAGE_KEYS}
            if any(before.values()):
                add_codex_usage(s, pre_deltas[-1][0] if pre_deltas else "unknown", before)
        else:
            for m, u in pre_deltas:
                add_codex_usage(s, m, u)
        for m, u in records:
            add_codex_usage(s, m, u)
    else:
        for m, u in pre_deltas:
            add_codex_usage(s, m, u)
    for cid, bad in failed.items():
        if bad:
            s["tool_errors"][call_names.get(cid, "?")] += 1
    for (cid, name, args), nxt in zip(calls, calls[1:]):
        if cid is not None and failed.get(cid) and nxt[1:] == (name, args):
            s["habits"]["retry_after_error"] += 1
    s["tool_errors"].update(loose_failures)
    # 1回の圧縮が複数の形で書かれることがあるので、最も確かな compacted 行を優先し、無ければ他の最大を使う
    s["compactions"] = compact["compacted"] or max(compact["event"], compact["item"])
    return s if (s["requests"] or s["user_prompts"]) else None


def load_codex(root, since, skipped, unreadable, fmt, until=None):
    files = {}
    for sub in ("sessions", "archived_sessions"):
        d = root / sub
        if not d.is_dir():
            continue
        cands = recent_files(list(d.glob("**/rollout-*.jsonl")) + list(d.glob("**/rollout-*.jsonl.zst")), since)
        for p in sorted(cands):
            # active と archived、plain と圧縮の同一セッションは、plain の新しいほうを残す
            key = p.name[:-4] if p.name.endswith(".zst") else p.name
            cur = files.get(key)
            if cur is None or (cur.suffix == ".zst" and p.suffix != ".zst") or \
                    (cur.suffix == p.suffix and p.stat().st_mtime > cur.stat().st_mtime):
                files[key] = p
    by_id = {}
    seen_responses = set()
    # 古いファイル（親）を先に読み、後から作られた fork・サブエージェントの再生分を重複として落とす
    for p in sorted(files.values(), key=lambda x: x.stat().st_mtime):
        try:
            s = parse_codex_file(p, since, skipped, seen_responses, fmt, until)
        except Exception as e:  # 1ファイルの破損で全体を止めない
            unreadable.append(f"{p}: {type(e).__name__}")
            continue
        # ファイル名が違っても session_meta の id が同じなら同じセッション。記録の多いほうを残す
        if s and (s["session_id"] not in by_id or s["requests"] > by_id[s["session_id"]]["requests"]):
            by_id[s["session_id"]] = s
    return list(by_id.values())


# ---------------------------------------------------------------- 設定の静的な手がかり
def count_lines(p):
    try:
        with open(p, encoding="utf-8", errors="replace") as f:
            return sum(1 for _ in f)
    except OSError:
        return None


def read_json(p):
    try:
        return parse_json_maybe(p.read_text(encoding="utf-8", errors="replace")) or {}
    except OSError:
        return {}


def config_snapshot(cwd, codex_dir):
    snap = {"instruction_files": [], "mcp_servers": {}}
    cfg = pathlib.Path(os.environ.get("CLAUDE_CONFIG_DIR") or "~/.claude").expanduser()
    cands = [cwd / "CLAUDE.md", cwd / ".claude" / "CLAUDE.md", cwd / "CLAUDE.local.md", cwd / "AGENTS.md",
             cfg / "CLAUDE.md", codex_dir / "AGENTS.md"]
    for p in cands:
        if p.is_file():
            snap["instruction_files"].append({"path": str(p), "lines": count_lines(p), "bytes": p.stat().st_size})
    names = set(D(read_json(cwd / ".mcp.json").get("mcpServers")))
    for cj in {cfg / ".claude.json", pathlib.Path("~/.claude.json").expanduser()}:
        if cj.is_file():
            obj = read_json(cj)
            names |= set(D(obj.get("mcpServers")))
            names |= set(D(D(D(obj.get("projects")).get(str(cwd))).get("mcpServers")))
    snap["mcp_servers"]["claude"] = sorted(names)
    toml = codex_dir / "config.toml"
    if toml.is_file():
        txt = toml.read_text(encoding="utf-8", errors="replace")
        snap["mcp_servers"]["codex"] = sorted(set(re.findall(r"^\[mcp_servers\.([^\].]+)\]", txt, re.M)))
        # 改善策の差分を作るため、トークンに効くキーは値まで読む（トップレベルの単純な代入だけ）
        snap["codex_config"] = dict(re.findall(
            r"^(model|model_reasoning_effort|model_auto_compact_token_limit|tool_output_token_limit|"
            r"project_doc_max_bytes)\s*=\s*\"?([^\"\n#]+?)\"?\s*(?:#.*)?$", txt, re.M))
    return snap


# ---------------------------------------------------------------- 集計
def cache_hit(t):
    denom = t["input_uncached"] + t["cache_write"] + t["cache_read"]
    return round(t["cache_read"] / denom, 3) if denom else None


def session_view(s):
    t = s["tokens"]
    dur = (s["end"] - s["start"]).total_seconds() / 60 if s["start"] and s["end"] else None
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
        "tool_calls": sum(s["tool_calls"].values()),
        "top_tools": s["tool_calls"].most_common(5),
        "tool_errors": sum(s["tool_errors"].values()),
        "tool_errors_by_tool": s["tool_errors"].most_common(5),
        "tool_rejected": s["tool_rejected"],
        "large_outputs": s["large_outputs"],
        "compactions": s["compactions"],
        "cache_misses": s["cache_misses"],
        "cache_misses_after_idle": s["cache_misses_after_idle"],
        "cache_ttl": dict(s["cache_ttl"]),
        "cache_miss_reasons": dict(s["cache_miss_reasons"]),
        "peak_context": s["peak_context"],
        "peak_context_ratio": round(s["peak_context_ratio"], 3) if s["peak_context_ratio"] else None,
        "models": dict(s["models"]),
        "efforts": dict(s["efforts"]),
        "repeated_reads": [(k, v) for k, v in s["reads"].most_common(5) if v >= REPEAT_MIN],
        "repeated_commands": [(k, v) for k, v in s["commands"].most_common(5) if v >= REPEAT_MIN],
        "habits": dict(s["habits"]),
        "repeated_inline_scripts": sum(1 for n in s["script_hashes"].values() if n >= 2),
        "file": s["file"],
    }


def signals_for(v, peak_tokens):
    sig = []
    if v["agent"] == "claude" and v["peak_context"] > peak_tokens:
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
    if v["cache_misses"] >= CACHE_MISS_COUNT:
        sig.append("cache_misses")
    h = v["habits"]
    if h.get("inline_script", 0) + h.get("throwaway_script_files", 0) >= INLINE_SCRIPT_MIN or v["repeated_inline_scripts"]:
        sig.append("inline_scripts")
    if h.get("shell_read", 0) + h.get("shell_search", 0) + h.get("shell_find", 0) >= SHELL_FOR_TOOL_MIN:
        sig.append("shell_for_builtin")
    for key, need, name in (("serial_read_calls", SERIAL_CALLS_MIN, "serial_calls"),
                            ("retry_after_error", RETRY_MIN, "retry_after_error"),
                            ("read_after_edit", READ_AFTER_EDIT_MIN, "read_after_edit"),
                            ("full_rewrite", FULL_REWRITE_MIN, "full_rewrite"),
                            ("interrupts", INTERRUPT_MIN, "interrupts"),
                            ("sleep_calls", POLL_MIN, "polling")):
        if h.get(key, 0) >= need:
            sig.append(name)
    return sig


def summarize(sessions):
    by_agent = {}
    for agent in sorted({s["agent"] for s in sessions}):
        ss = [s for s in sessions if s["agent"] == agent]
        t, models, tools, errs = (collections.Counter() for _ in range(4))
        daily, projects, efforts, ttl = (collections.Counter() for _ in range(4))
        sub_tokens = 0
        habits, setup = collections.Counter(), collections.Counter()
        scripts = {}   # hash -> [回数, セッション数, 例のセッション]
        small = {"count": 0, "tokens_total": 0}
        for s in ss:
            habits.update(s["habits"])
            setup.update(s["setup_cmds"])
            for k, n in s["script_hashes"].items():
                e = scripts.setdefault(k, [0, 0, s["session_id"]])
                e[0] += n
                e[1] += 1
            t.update(s["tokens"])
            models.update(s["models"])
            tools.update(s["tool_calls"])
            errs.update(s["tool_errors"])
            efforts.update(s["efforts"])
            ttl.update(s["cache_ttl"])
            tot = sum(v for k, v in s["tokens"].items() if k != "reasoning")
            if s["start"]:
                daily[s["start"].date().isoformat()] += tot
            projects[s["project"] or "?"] += tot
            if s["subagent"]:
                sub_tokens += tot
                if sum(s["tool_calls"].values()) <= SMALL_SUBAGENT_CALLS:
                    small["count"] += 1
                    small["tokens_total"] += tot
        total = sum(v for k, v in t.items() if k != "reasoning")
        calls = sum(tools.values())
        main = [s for s in ss if not s["subagent"]]
        by_agent[agent] = {
            "sessions": len(main),
            "subagent_transcripts": len(ss) - len(main),
            "tokens": dict(t),
            "tokens_total": total,
            "cache_hit": cache_hit(t),
            "cache_misses": sum(s["cache_misses"] for s in ss),
            "cache_misses_after_idle": sum(s["cache_misses_after_idle"] for s in ss),
            "cache_ttl": dict(ttl),
            "cache_miss_reasons": dict(sum((s["cache_miss_reasons"] for s in ss), collections.Counter())),
            "subagent_token_share": round(sub_tokens / total, 3) if total else None,
            "output_tokens_by_model": dict(models.most_common()),
            "efforts": dict(efforts),
            "tool_calls": calls,
            "tool_error_rate": round(sum(errs.values()) / calls, 3) if calls else None,
            "tool_errors_by_tool": errs.most_common(10),
            "tool_rejected": sum(s["tool_rejected"] for s in ss),
            "top_tools": tools.most_common(10),
            "compactions": sum(s["compactions"] for s in ss),
            "median_prompts_per_session": sorted(s["user_prompts"] for s in main)[len(main) // 2] if main else None,
            "user_prompts": sum(s["user_prompts"] for s in ss),
            "tokens_per_prompt": round(total / max(sum(s["user_prompts"] for s in ss), 1)),
            "tokens_by_day_utc": dict(sorted(daily.items())),
            "tokens_by_project": dict(projects.most_common(10)),
            "habits": dict(habits),
            "repeated_inline_scripts": sorted(
                ({"hash": k, "runs": e[0], "sessions": e[1], "example_session": e[2]} for k, e in scripts.items() if e[0] >= 2),
                key=lambda x: -x["runs"])[:10],
            "recurring_setup": [[c, n] for c, n in setup.most_common(10) if n >= SETUP_SESSIONS_MIN],
            "small_subagents": small,
        }
    return by_agent


def new_fmt():
    return {"claude_versions": collections.Counter(), "claude_assistant_without_usage": 0,
            "codex_cli_versions": collections.Counter(), "codex_unknown_types": collections.Counter(),
            "codex_replayed_records": 0, "codex_replayed_calls": 0}


def collect(a, croots, xroot, since, until):
    sessions, skipped, unreadable, fmt = [], [], [], new_fmt()
    if a.agent in ("all", "claude"):
        sessions += load_claude(croots, since, unreadable, fmt, until)
    if a.agent in ("all", "codex"):
        sessions += load_codex(xroot, since, skipped, unreadable, fmt, until)
    if a.project:
        sessions = [s for s in sessions if a.project in (s["project"] or "")]
    return sessions, skipped, unreadable, fmt


COMPARE_KEYS = ("sessions", "tokens_total", "tokens_per_prompt", "cache_hit", "cache_misses",
                "tool_error_rate", "compactions", "subagent_token_share")


def compare(before, after):
    """変更日の前後で、エージェントごとの主な値と差を並べる。"""
    out = {}
    for agent in sorted(set(before) | set(after)):
        b, f = before.get(agent, {}), after.get(agent, {})
        row = {}
        for k in COMPARE_KEYS:
            bv, fv = b.get(k), f.get(k)
            row[k] = {"before": bv, "after": fv,
                      "change": round(fv - bv, 3) if isinstance(bv, (int, float)) and isinstance(fv, (int, float)) else None}
        out[agent] = row
    return out


def fmt_view(fmt):
    return {"claude_versions": dict(fmt["claude_versions"].most_common(5)),
            "claude_assistant_without_usage": fmt["claude_assistant_without_usage"],
            "codex_cli_versions": dict(fmt["codex_cli_versions"].most_common(5)),
            "codex_unknown_types": dict(fmt["codex_unknown_types"]),
            "codex_replayed_records": fmt["codex_replayed_records"],
            "codex_replayed_calls": fmt["codex_replayed_calls"]}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--days", type=int, default=30, help="直近 N 日（0 で全期間）。--compare-at では前後それぞれの日数")
    ap.add_argument("--agent", choices=["all", "claude", "codex"], default="all")
    ap.add_argument("--project", help="cwd にこの文字列を含むセッションだけ")
    ap.add_argument("--claude-dir", help="Claude Code の projects ディレクトリ（既定: 自動検出）")
    ap.add_argument("--codex-dir", help="Codex のホーム（既定: $CODEX_HOME か ~/.codex）")
    ap.add_argument("--context-peak", type=int, default=CONTEXT_PEAK_TOKENS,
                    help="Claude の context_bloat の閾値（1M 文脈のモデルを主に使うなら上げる）")
    ap.add_argument("--compare-at", help="変更した日（YYYY-MM-DD, UTC）。その前後 --days 日ずつを比べる")
    ap.add_argument("--top", type=int, default=TOP_SESSIONS, help="トークン上位セッションの件数")
    ap.add_argument("--format", choices=["json", "text"], default="json")
    a = ap.parse_args(argv)

    croots = claude_roots(a.claude_dir)
    xroot = codex_root(a.codex_dir)
    now = dt.datetime.now(dt.timezone.utc)

    if a.compare_at:
        at = parse_ts(a.compare_at + "T00:00:00+00:00") if len(a.compare_at) == 10 else parse_ts(a.compare_at)
        if at is None or a.days <= 0:
            ap.error("--compare-at は YYYY-MM-DD、--days は1以上で指定する")
        span = dt.timedelta(days=a.days)
        sb, kb, ub, fb = collect(a, croots, xroot, at - span, at)
        sa, ka, ua, fa = collect(a, croots, xroot, at, min(at + span, now))
        report = {
            "generated_at": now.isoformat(timespec="seconds"),
            "compare_at": at.date().isoformat(),
            "window_days": a.days,
            "after_days_available": round((min(at + span, now) - at).total_seconds() / 86400, 1),
            "comparison": compare(summarize(sb), summarize(sa)),
            "note": "期間の長さ・作業内容が違えば値は動く。tokens_per_prompt（発話あたり）と率で比べ、合計値だけで効果を言わない",
        }
        unread = ub + ua
        if unread or kb or ka:
            report["unreadable"] = {"count": len(unread), "compressed": len(kb) + len(ka)}
        if a.format == "json":
            json.dump(report, sys.stdout, ensure_ascii=False, indent=1, default=str)
            print()
            return 0
        print(f"変更日 {report['compare_at']} の前後 {a.days} 日（後ろは {report['after_days_available']} 日分）")
        for agent, row in report["comparison"].items():
            print(f"\n[{agent}]")
            for k, v in row.items():
                print(f"  {k:22} {str(v['before']):>14} → {str(v['after']):>14}  ({v['change']})")
        return 0

    since = now - dt.timedelta(days=a.days) if a.days > 0 else None
    sessions, skipped, unreadable, fmt = collect(a, croots, xroot, since, None)

    views = [session_view(s) for s in sessions]
    sig_count = collections.Counter()
    for v in views:
        v["signals"] = signals_for(v, a.context_peak)
        for x in v["signals"]:
            sig_count[(v["agent"], x)] += 1
    views.sort(key=lambda v: v["tokens_total"], reverse=True)

    try:
        config = config_snapshot(pathlib.Path.cwd(), xroot)
    except Exception as e:  # 設定の手がかりは補助なので、読めなくても集計は出す
        config = {"error": type(e).__name__}
    report = {
        "generated_at": now.isoformat(timespec="seconds"),
        "period_days": a.days or None,
        "sources": {"claude": [str(r) for r in croots], "codex": str(xroot) if xroot.is_dir() else None},
        "thresholds": {"repeat_min": REPEAT_MIN, "large_output_chars": LARGE_OUTPUT_CHARS,
                       "long_session_prompts": LONG_SESSION_PROMPTS, "context_peak_tokens": a.context_peak,
                       "context_peak_ratio": CONTEXT_PEAK_RATIO, "cache_miss_count": CACHE_MISS_COUNT,
                       "idle_seconds": IDLE_SECONDS, "error_rate": ERROR_RATE,
                       "inline_script_min": INLINE_SCRIPT_MIN, "shell_for_tool_min": SHELL_FOR_TOOL_MIN,
                       "serial_run_min": SERIAL_RUN_MIN, "serial_calls_min": SERIAL_CALLS_MIN, "retry_min": RETRY_MIN,
                       "read_after_edit_min": READ_AFTER_EDIT_MIN, "full_rewrite_min": FULL_REWRITE_MIN,
                       "interrupt_min": INTERRUPT_MIN, "poll_min": POLL_MIN, "setup_sessions_min": SETUP_SESSIONS_MIN},
        "summary": summarize(sessions),
        "signal_counts": {f"{k[0]}:{k[1]}": n for k, n in sorted(sig_count.items())},
        "top_sessions": views[: a.top],
        "config": config,
        "format_health": fmt_view(fmt),
    }
    if skipped:
        report["unreadable_compressed"] = {"count": len(skipped), "hint": "zstd コマンドか Python 3.14+ があれば読める",
                                           "examples": skipped[:3]}
    if unreadable:
        report["unreadable"] = {"count": len(unreadable), "examples": unreadable[:3]}
    if not sessions:
        report["note"] = "対象期間にセッションが見つからなかった。--days 0 や --claude-dir/--codex-dir を確認する"

    if a.format == "json":
        json.dump(report, sys.stdout, ensure_ascii=False, indent=1, default=str)
        print()
        return 0
    print(f"期間: 直近{a.days}日" if a.days else "期間: 全期間")
    for agent, sm in report["summary"].items():
        print(f"\n[{agent}] セッション {sm['sessions']}（サブエージェント {sm['subagent_transcripts']}）"
              f" / トークン計 {sm['tokens_total']:,}（発話あたり {sm['tokens_per_prompt']:,}） / キャッシュ読込率 {sm['cache_hit']}"
              f" / キャッシュミス {sm['cache_misses']} / ツール失敗率 {sm['tool_error_rate']} / 圧縮 {sm['compactions']}")
        print("  出力トークン（モデル別）:", ", ".join(f"{m} {n:,}" for m, n in sm["output_tokens_by_model"].items()))
        if sm["tool_errors_by_tool"]:
            print("  失敗の多いツール:", ", ".join(f"{n} {c}" for n, c in sm["tool_errors_by_tool"][:5]))
        if sm["habits"]:
            print("  ツールの使い方:", ", ".join(f"{k} {n:,}" for k, n in sorted(sm["habits"].items())))
        if sm["repeated_inline_scripts"]:
            print("  同じスクリプトを繰り返し実行:", ", ".join(f"{x['hash']}×{x['runs']}" for x in sm["repeated_inline_scripts"][:5]))
        if sm["recurring_setup"]:
            print("  毎回の準備コマンド:", ", ".join(f"{c}（{n}セッション）" for c, n in sm["recurring_setup"][:5]))
        if sm["small_subagents"]["count"]:
            print(f"  小さな委任（ツール{SMALL_SUBAGENT_CALLS}回以下のサブエージェント）: {sm['small_subagents']['count']} 件"
                  f" / {sm['small_subagents']['tokens_total']:,} トークン")
    print("\nシグナル（セッション数）:", ", ".join(f"{k}={n}" for k, n in report["signal_counts"].items()) or "なし")
    print("\nトークン上位セッション:")
    for v in report["top_sessions"]:
        print(f"  {v['agent']:6} {v['tokens_total']:>12,}  {(v['start'] or '?')[:16]}  {v['project'] or '?'}"
              f"  [{', '.join(v['signals'])}]")
    fh = report["format_health"]
    if fh["codex_unknown_types"] or fh["claude_assistant_without_usage"]:
        print(f"\n形式の変化の兆候: Codex の未知の type {fh['codex_unknown_types']}、"
              f"usage の無い Claude の応答 {fh['claude_assistant_without_usage']} 件")
    for k in ("unreadable", "unreadable_compressed"):
        if k in report:
            print(f"\n読めなかったファイル（{k}）: {report[k]['count']} 件")
    return 0


if __name__ == "__main__":
    sys.exit(main())
