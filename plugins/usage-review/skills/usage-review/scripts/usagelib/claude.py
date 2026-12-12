"""Claude Code の transcript（~/.claude/projects/<proj>/<session>.jsonl、サブエージェントは <session>/subagents/）を読む。"""
import datetime as dt
import os
import pathlib
import re

from .common import D, in_window, iter_jsonl, num, parse_ts, recent_files, text_len, text_of
from .model import Session, ToolCall, Usage
from .rules import LARGE_OUTPUT_CHARS

READ_TOOLS = {"Read", "NotebookRead"}
# tool_result が is_error でも「失敗」ではなく利用者の拒否・フックによる阻止とみなす文言
REJECT_RE = re.compile(r"doesn't want to proceed|tool use was rejected|was blocked by|denied by"
                       r"|permission to use .* (?:was|has been) denied", re.I)
INTERRUPTED = "[Request interrupted"
_EPOCH = dt.datetime.min.replace(tzinfo=dt.timezone.utc)


def roots(override):
    if override:
        return [pathlib.Path(override).expanduser()]
    out = []
    env = os.environ.get("CLAUDE_CONFIG_DIR")
    for base in ([env] if env else []) + ["~/.claude", "~/.config/claude"]:
        p = pathlib.Path(base).expanduser() / "projects"
        if p.is_dir() and p.resolve() not in [r.resolve() for r in out]:
            out.append(p)
    return out


def load(root_dirs, scan):
    files = []
    for root in root_dirs:
        files += root.glob("**/*.jsonl")
    files = recent_files(files, scan.since)
    files.sort(key=lambda p: p.stat().st_mtime)  # 古いファイルを先に読み、コピー元の側で数える
    out = []
    for p in files:
        try:
            s = parse_file(p, scan)
        except Exception as e:  # 1ファイルの破損で全体を止めない
            scan.unreadable.append(f"{p}: {type(e).__name__}")
            continue
        if s:
            out.append(s)
    return out


class _Reader:
    """1セッション分の読みかけの状態。ストリーミングで1応答が複数行に分かれるので、応答の key ごとにまとめる。"""

    def __init__(self, session):
        self.s = session
        self.msgs = {}      # key -> [ts, model, usage（各値の最大）, キャッシュミスの原因]
        self.order = []     # 応答の key の並び。None は利用者の発話・中断（逐次呼び出しの区切り）
        self.calls = []     # (key, tool_use_id, ToolCall)
        self.results = {}   # tool_use_id -> (失敗, 拒否, 大きい)

    def assistant(self, d, msg, scan):
        model = msg.get("model") if isinstance(msg.get("model"), str) else "unknown"
        if model == "<synthetic>":
            return
        key = msg.get("id") or d.get("uuid")
        u = D(msg.get("usage"))
        if not u:
            scan.fmt.claude_assistant_without_usage += 1
        if key not in self.msgs:
            self.msgs[key] = [parse_ts(d.get("timestamp")), model, {}, None]
            self.order.append(key)
        m = self.msgs[key]
        reason = D(msg.get("diagnostics")).get("cache_miss_reason")
        if isinstance(reason, str):
            m[3] = reason
        best = m[2]
        for k, v in u.items():
            if isinstance(v, (int, float)):
                best[k] = max(best.get(k, 0), v)
            elif k == "cache_creation" and isinstance(v, dict):
                cc = best.setdefault("cache_creation", {})
                for kk, vv in v.items():
                    cc[kk] = max(cc.get(kk, 0), num(vv))
        content = msg.get("content")
        for c in content if isinstance(content, list) else []:
            if isinstance(c, dict) and c.get("type") == "tool_use":
                self.calls.append((key, c.get("id"), _tool_call(c)))

    def user(self, d, content):
        if isinstance(content, str):
            if not d.get("isMeta") and not content.startswith("<"):
                self.prompt()
            return
        is_prompt = False
        for c in content if isinstance(content, list) else []:
            if not isinstance(c, dict):
                continue
            if c.get("type") == "tool_result":
                err = bool(c.get("is_error"))
                self.results[c.get("tool_use_id")] = (
                    err, err and bool(REJECT_RE.search(text_of(c.get("content")))),
                    text_len(c.get("content")) > LARGE_OUTPUT_CHARS)
            elif c.get("type") == "text" and not d.get("isMeta"):
                if str(c.get("text", "")).startswith(INTERRUPTED):
                    self.order.append(None)   # 中断は発話ではないが、逐次呼び出しの区切りにはなる
                else:
                    is_prompt = True
        if is_prompt:
            self.prompt()

    def prompt(self):
        self.s.user_prompts += 1
        self.order.append(None)

    def finish(self, scan):
        """ファイルをまたいだ重複（再開でコピーされた履歴）を落として、共通の形に直す。"""
        s = self.s
        new = {k for k in self.msgs if k not in scan.claude_seen}
        scan.claude_seen.update(k for k in self.msgs if k is not None)
        rows = sorted((m for k, m in self.msgs.items() if k in new), key=lambda m: m[0] or _EPOCH)
        s.usages = [_usage(*row) for row in rows]
        for key, tid, call in self.calls:
            if key in new:
                call.error, call.rejected, big = self.results.get(tid, (False, False, False))
                call.large_outputs = int(big)
                s.calls.append(call)
        names = {}
        for key, _, call in self.calls:
            names.setdefault(key, []).append(call.name)
        s.responses = [names.get(k, []) if k in new else None for k in self.order]
        return s if (s.usages or s.user_prompts) else None


def _tool_call(c):
    name = c.get("name") if isinstance(c.get("name"), str) else "?"
    inp = D(c.get("input"))
    call = ToolCall(name=name, input=inp)
    if name in READ_TOOLS and isinstance(inp.get("file_path"), str):
        call.read_path = inp["file_path"]
    if name == "Bash" and isinstance(inp.get("command"), str):
        call.command = inp["command"]
    return call


def _usage(ts, model, u, reason):
    cc = D(u.get("cache_creation"))
    ttl = "1h" if num(cc.get("ephemeral_1h_input_tokens")) else "5m" if num(cc.get("ephemeral_5m_input_tokens")) else None
    return Usage(ts=ts, model=model, input_uncached=num(u.get("input_tokens")),
                 cache_write=num(u.get("cache_creation_input_tokens")), cache_read=num(u.get("cache_read_input_tokens")),
                 output=num(u.get("output_tokens")), ttl=ttl, miss_reason=reason)


def parse_file(path, scan):
    """1ファイルを1セッションとして読む（中身が無ければ None）。

    重複除去の鍵は message.id（無い行だけ uuid）で、全ファイル共通。requestId は鍵に含めない。
    requestId の無い行で行ごとに別の鍵になり、2〜3倍に数える不具合が他ツールで報告されている（ccusage#1837）。
    """
    is_sub_file = path.parent.name == "subagents"
    sid = path.stem if not is_sub_file else f"{path.parent.parent.name}/{path.stem}"
    r = _Reader(Session(agent="claude", session_id=sid, file=str(path), subagent=is_sub_file,
                         detect_cache_misses=True, native_file_tools=True))
    for d in iter_jsonl(path):
        ts = parse_ts(d.get("timestamp"))
        if isinstance(d.get("version"), str):
            scan.fmt.claude_versions[d["version"]] += 1
        if not in_window(ts, scan.since, scan.until):
            continue
        typ = d.get("type")
        if typ == "system" and d.get("subtype") == "compact_boundary":
            r.s.compactions += 1
            continue
        if typ not in ("user", "assistant"):
            continue
        if isinstance(d.get("cwd"), str):
            r.s.project = r.s.project or d["cwd"]
        r.s.touch(ts)
        msg = D(d.get("message"))
        if typ == "assistant":
            r.assistant(d, msg, scan)
        elif not d.get("isCompactSummary"):
            r.user(d, msg.get("content"))
    return r.finish(scan)
