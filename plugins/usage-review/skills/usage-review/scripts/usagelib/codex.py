"""Codex CLI の rollout（~/.codex/sessions/YYYY/MM/DD/rollout-*.jsonl[.zst]・archived_sessions）を読む。

形の出典: openai/codex の codex-rs/protocol/src/protocol.rs（TokenUsage）・codex-rs/history/src/rollout_payload.rs
（RolloutItemWire）。2026-12-10 取得。
"""
import collections
import json
import os
import pathlib
import re

from .common import D, in_window, iter_jsonl, json_lines, num, parse_json_maybe, parse_ts, recent_files, text_len
from .model import Session, ToolCall, Usage
from .rules import LARGE_OUTPUT_CHARS

# RolloutItemWire のタグ。これ以外の type は形式が変わった兆候として件数を出す
KNOWN_TYPES = {"session_meta", "dynamic_tools_updated", "response_item", "inter_agent_communication",
               "inter_agent_communication_metadata", "compacted", "turn_context", "token_usage_record",
               "world_state", "retained_context", "security_risk_score", "event_msg", "realtime_item"}
SHELL_TOOLS = ("shell", "exec_command", "container.exec", "shell_command")
CALL_TYPES = ("function_call", "custom_tool_call", "local_shell_call")
OUTPUT_TYPES = ("function_call_output", "custom_tool_call_output")
READ_CMD_RE = re.compile(r"^(?:cat|sed -n \S+|head(?: -n ?\d+)?|tail(?: -n ?\d+)?|nl -ba)\s+(\S+)$")
EXIT_RE = re.compile(r"(?:Process exited with code|Exit code:?)\s*(-?\d+)")
USAGE_KEYS = ("input_tokens", "cached_input_tokens", "cache_write_input_tokens",
              "output_tokens", "reasoning_output_tokens")


def root(override):
    return pathlib.Path(override or os.environ.get("CODEX_HOME") or "~/.codex").expanduser()


def load(home, scan):
    files = {}
    for sub in ("sessions", "archived_sessions"):
        d = home / sub
        if not d.is_dir():
            continue
        cands = recent_files(list(d.glob("**/rollout-*.jsonl")) + list(d.glob("**/rollout-*.jsonl.zst")), scan.since)
        for p in sorted(cands):
            # active と archived、plain と圧縮の同一セッションは、plain の新しいほうを残す
            key = p.name[:-4] if p.name.endswith(".zst") else p.name
            cur = files.get(key)
            if cur is None or (cur.suffix == ".zst" and p.suffix != ".zst") or \
                    (cur.suffix == p.suffix and p.stat().st_mtime > cur.stat().st_mtime):
                files[key] = p
    by_id = {}
    # 古いファイル（親）を先に読み、後から作られた fork・サブエージェントの再生分を重複として落とす
    for p in sorted(files.values(), key=lambda x: x.stat().st_mtime):
        try:
            s = parse_file(p, scan)
        except Exception as e:  # 1ファイルの破損で全体を止めない
            scan.unreadable.append(f"{p}: {type(e).__name__}")
            continue
        # ファイル名が違っても session_meta の id が同じなら同じセッション。記録の多いほうを残す
        if s and (s.session_id not in by_id or len(s.usages) > len(by_id[s.session_id].usages)):
            by_id[s.session_id] = s
    return list(by_id.values())


def iter_lines(path, scan):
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
        scan.compressed_skipped.append(str(path))
        return
    yield from json_lines(data.decode("utf-8", errors="replace").splitlines())


def usage_of(model, u):
    """TokenUsage を正規化する。input_tokens は cached_input_tokens を含み（non_cached_input = input - cached）、
    output_tokens は reasoning_output_tokens を含む（blended_total = non_cached_input + output）。"""
    inp = max(num(u.get("input_tokens")), 0)
    cached = max(num(u.get("cached_input_tokens")), 0)
    cw = max(num(u.get("cache_write_input_tokens")), 0)
    return Usage(ts=None, model=model, input_uncached=max(inp - cached - cw, 0), cache_write=cw, cache_read=cached,
                 output=max(num(u.get("output_tokens")), 0), reasoning=max(num(u.get("reasoning_output_tokens")), 0))


def output_failed(out):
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


class _Tokens:
    """トークンの記録は新旧2形式ある。新形式（token_usage_record: 応答ごと・モデルつき）があればそれを数え、
    それより前の旧形式（event_msg/token_count の累積値）の分だけ足す。二重には数えない。"""

    def __init__(self):
        self.prev_total = collections.Counter()
        self.pre_deltas = []         # 旧形式の累積値から出した差分（最初の record より前）
        self.records = []            # 新形式
        self.first_thread = None     # 最初の record の thread_token_usage（それ以前の累積を知るため）
        self.count_out_of_range = False

    def record(self, model, p):
        if not self.records and isinstance(p.get("thread_token_usage"), dict):
            self.first_thread = (p["thread_token_usage"], p["usage"])
        self.records.append((model, p["usage"]))

    def cumulative(self, model, total, in_range):
        """累積値を差分にして返す（変化が無い・期間外なら None）。"""
        cur = {k: num(total.get(k)) for k in USAGE_KEYS}
        if any(cur[k] < self.prev_total[k] for k in USAGE_KEYS):  # 累積が減った = 数え直し。今回の値を差分とする
            self.prev_total = collections.Counter()
        delta = {k: cur[k] - self.prev_total[k] for k in USAGE_KEYS}
        self.prev_total = collections.Counter(cur)
        if not in_range:
            self.count_out_of_range = True
            return None
        if not any(delta.values()):  # 同じ累積値の繰り返し
            return None
        if not self.records:
            self.pre_deltas.append((model, delta))
        return delta

    def usages(self):
        if not self.records:
            return [usage_of(m, u) for m, u in self.pre_deltas]
        out = []
        if self.first_thread and not self.count_out_of_range:
            thread, usage = self.first_thread
            before = {k: max(num(thread.get(k)) - num(usage.get(k)), 0) for k in USAGE_KEYS}
            if any(before.values()):
                out.append(usage_of(self.pre_deltas[-1][0] if self.pre_deltas else "unknown", before))
        else:
            out += [usage_of(m, u) for m, u in self.pre_deltas]
        return out + [usage_of(m, u) for m, u in self.records]


class _Calls:
    """ツール呼び出しと、その結果（失敗・大きな出力）を call_id で結びつける。"""

    def __init__(self):
        self.calls = []            # (call_id, ToolCall)
        self.by_id = {}
        self.failed = {}           # call_id -> bool（exec_command_end があればそれを優先）
        self.exec_seen = set()
        self.large = collections.Counter()  # call_id -> 大きな出力の数
        self.replayed = set()      # fork・サブエージェントに再生された親の呼び出し
        self.loose_failures = 0    # call_id の無い出力の失敗
        self.loose_large = 0

    def call(self, p, scan):
        ptype = p.get("type")
        name = p.get("name") if isinstance(p.get("name"), str) else ptype
        cid = p.get("call_id")
        if isinstance(cid, str):
            if "call:" + cid in scan.codex_seen:
                scan.fmt.codex_replayed_calls += 1
                self.replayed.add(cid)
                return
            scan.codex_seen.add("call:" + cid)
        call = ToolCall(name=name, input=p.get("arguments") if "arguments" in p else p.get("action"))
        if ptype == "local_shell_call":
            call.command = shell_command({"command": D(p.get("action")).get("command")})
        elif ptype == "function_call" and name in SHELL_TOOLS:
            call.command = shell_command(p.get("arguments"))
        if call.command:
            m = READ_CMD_RE.match(call.command)
            call.read_path = m.group(1) if m else None
        else:
            call.command = None
        self.calls.append((cid, call))
        if cid is not None:
            self.by_id[cid] = call

    def output(self, p):
        cid = p.get("call_id")
        if cid in self.replayed:
            return
        out = p.get("output")
        bad = output_failed(out)
        big = text_len(out) > LARGE_OUTPUT_CHARS
        if cid is None:
            self.loose_failures += bad
            self.loose_large += big
            return
        if cid not in self.exec_seen:
            self.failed[cid] = self.failed.get(cid, False) or bad
        self.large[cid] += big

    def exec_end(self, p):
        cid, code = p.get("call_id"), p.get("exit_code")
        if cid is not None and isinstance(code, int):
            self.failed[cid] = code != 0
            self.exec_seen.add(cid)

    def finish(self, s):
        for cid, call in self.calls:
            call.error = bool(self.failed.get(cid)) if cid is not None else False
            call.large_outputs = self.large.get(cid, 0) if cid is not None else 0
            s.calls.append(call)
        # 呼び出しが期間外などで見つからない結果は、名前の分からない失敗・大きな出力として数える
        orphan_fail = sum(1 for cid, bad in self.failed.items() if bad and cid not in self.by_id)
        if orphan_fail + self.loose_failures:
            s.orphan_errors["?"] += orphan_fail + self.loose_failures
        s.orphan_large_outputs = self.loose_large + sum(n for cid, n in self.large.items() if cid not in self.by_id)


def parse_file(path, scan):
    s = Session(agent="codex", session_id=path.name.split(".")[0], file=str(path))
    model = "unknown"
    tokens, calls = _Tokens(), _Calls()
    compact = collections.Counter()
    for d in iter_lines(path, scan):
        ts = parse_ts(d.get("timestamp"))
        typ = d.get("type")
        p = D(d.get("payload"))
        ptype = p.get("type")
        in_range = in_window(ts, scan.since, scan.until)
        if typ not in KNOWN_TYPES:
            scan.fmt.codex_unknown_types[str(typ)] += 1
        if typ == "session_meta":
            _meta(s, p, scan)
            continue
        if typ == "turn_context":
            model = p.get("model") if isinstance(p.get("model"), str) else model
            if isinstance(p.get("cwd"), str):
                s.project = s.project or p["cwd"]
            if isinstance(p.get("effort"), str) and in_range:
                s.efforts[p["effort"]] += 1
            continue
        if typ == "token_usage_record":
            rid = p.get("response_id")
            if isinstance(rid, str) and rid in scan.codex_seen:
                # fork・サブエージェントの rollout に親の記録が再生されたもの。全ファイルで1回だけ数える
                scan.fmt.codex_replayed_records += 1
                continue
            if isinstance(rid, str):
                scan.codex_seen.add(rid)
            if in_range and isinstance(p.get("usage"), dict):
                tokens.record(p.get("model") if isinstance(p.get("model"), str) else model, p)
                s.touch(ts)
            continue
        if typ == "event_msg" and ptype == "token_count":
            info = D(p.get("info"))
            total = D(info.get("total_token_usage"))
            if not total:
                continue
            delta = tokens.cumulative(model, total, in_range)
            if not in_range:
                continue
            last = D(info.get("last_token_usage"))
            win = num(info.get("model_context_window"))
            if win and num(last.get("input_tokens")):
                s.peak_context_ratio = max(s.peak_context_ratio or 0, num(last["input_tokens"]) / win)
            if delta:
                s.touch(ts)
            continue
        if not in_range:
            continue
        s.touch(ts)
        if typ == "compacted":
            compact["compacted"] += 1
        elif typ == "event_msg":
            _event(s, p, ptype, calls, compact)
        elif typ == "response_item":
            if ptype in CALL_TYPES:
                calls.call(p, scan)
            elif ptype in OUTPUT_TYPES:
                calls.output(p)
            elif ptype == "compaction":
                compact["item"] += 1
    s.usages = tokens.usages()
    calls.finish(s)
    # 1回の圧縮が複数の形で書かれることがあるので、最も確かな compacted 行を優先し、無ければ他の最大を使う
    s.compactions = compact["compacted"] or max(compact["event"], compact["item"])
    return s if (s.usages or s.user_prompts) else None


def _meta(s, p, scan):
    s.session_id = p.get("id") or p.get("session_id") or s.session_id
    if isinstance(p.get("cwd"), str):
        s.project = p["cwd"]
    if isinstance(p.get("cli_version"), str):
        scan.fmt.codex_cli_versions[p["cli_version"]] += 1
    s.branch = D(p.get("git")).get("branch") or s.branch
    src = p.get("source")
    # SessionSource は lowercase の外部タグ: サブエージェントは {"subagent": ...}
    if (isinstance(src, dict) and "subagent" in src) or src == "subagent" or p.get("thread_source") == "subagent":
        s.subagent = True


def _event(s, p, ptype, calls, compact):
    if ptype == "user_message":
        s.user_prompts += 1
    elif ptype == "context_compacted":
        compact["event"] += 1
    elif ptype == "exec_command_end":
        calls.exec_end(p)
    elif ptype == "turn_aborted" and p.get("reason") in (None, "interrupted"):
        s.interrupts += 1
