"""パーサーが作った Session の材料（Usage・ToolCall）を数える。エージェントに依らない。"""
import hashlib
import os
import re

from .common import clean_cmd
from .rules import CACHE_MISS_MIN_CONTEXT, IDLE_SECONDS, SERIAL_RUN_MIN

READONLY_TOOLS = {"Read", "NotebookRead", "Grep", "Glob", "LS", "WebFetch", "WebSearch"}
READ_TOOLS = {"Read", "NotebookRead"}
EDIT_TOOLS = {"Edit", "MultiEdit", "Write", "NotebookEdit"}
SCRIPT_EXT = (".py", ".js", ".mjs", ".ts", ".sh", ".rb", ".pl")
INLINE_RE = re.compile(r"\b(?:python[0-9.]*|node|deno|bun|ruby|perl|php)(?:\s+-[A-Za-z]+)*\s+(?:-[ce]\b|-(?=\s|$)|<<)")
HEREDOC_RE = re.compile(r"<<-?\s*(['\"]?)(\w+)\1([^\n]*)\n.*?^[ \t]*\2[ \t]*$", re.S | re.M)
SEG_RE = re.compile(r"&&|\|\||;|\n")
SLEEP_RE = re.compile(r"(?:^|[\s;&|(])sleep\s+(\d+(?:\.\d+)?)")
SETUP_RE = re.compile(r"^(?:sudo\s+)?(?:pip3?|uv(?: pip)?|npm|pnpm|yarn|bun|apt-get|apt|brew|poetry|bundle|gem|composer|conda|mamba)"
                      r"\s+(?:install|i|ci|sync|add)\b")


def finalize(s):
    count_usages(s)
    count_calls(s)
    count_serial_reads(s)
    if s.interrupts:
        s.habits["interrupts"] = s.interrupts
    return s


# ---------------------------------------------------------------- トークンとキャッシュ
def count_usages(s):
    prev_ctx, prev_ts = 0, None
    for u in s.usages:
        s.tokens["input_uncached"] += u.input_uncached
        s.tokens["cache_write"] += u.cache_write
        s.tokens["cache_read"] += u.cache_read
        s.tokens["output"] += u.output
        if u.reasoning is not None:
            s.tokens["reasoning"] += u.reasoning
        s.models[u.model] += u.output
        s.requests += 1
        ctx = u.context
        s.peak_context = max(s.peak_context, ctx)
        if u.ttl:
            s.cache_ttl[u.ttl] += 1
        if u.miss_reason:
            s.cache_miss_reasons[u.miss_reason] += 1
        # 直前の文脈の大半を読めず、書き直している = キャッシュミス（圧縮直後は文脈が縮むので該当しない）
        if s.detect_cache_misses and prev_ctx >= CACHE_MISS_MIN_CONTEXT and \
                u.cache_read < prev_ctx * 0.5 and u.cache_write >= prev_ctx * 0.5:
            s.cache_misses += 1
            if u.ts and prev_ts and (u.ts - prev_ts).total_seconds() > IDLE_SECONDS:
                s.cache_misses_after_idle += 1
        prev_ctx, prev_ts = ctx, u.ts or prev_ts
    if s.cache_miss_reasons:  # 本体が記録した原因があれば、推定よりそちらを正とする
        s.cache_misses = sum(s.cache_miss_reasons.values())


# ---------------------------------------------------------------- ツール呼び出し
def count_calls(s):
    h = s.habits
    touched, script_files = set(), set()
    for i, c in enumerate(s.calls):
        nxt = s.calls[i + 1] if i + 1 < len(s.calls) else None
        s.tool_calls[c.name] += 1
        if c.rejected:
            s.tool_rejected += 1
        elif c.error:
            s.tool_errors[c.name] += 1
            if nxt and nxt.name == c.name and nxt.input == c.input:
                h["retry_after_error"] += 1
        s.large_outputs += c.large_outputs
        if c.read_path:
            s.reads[c.read_path] += 1
        if c.command:
            s.commands[clean_cmd(c.command)] += 1
            count_command(s, c.command)
            for b in [b for b in script_files if b in c.command]:
                h["throwaway_script_files"] += 1   # プロジェクト外に書いたスクリプトを実行した
                script_files.discard(b)
        fp = c.file_path
        if c.name in EDIT_TOOLS and fp and not c.error:
            if c.name == "Write" and fp in touched:
                h["full_rewrite"] += 1
                h["full_rewrite_chars"] += len(c.input["content"]) if isinstance(c.input.get("content"), str) else 0
            if nxt and nxt.name in READ_TOOLS and nxt.file_path == fp:
                h["read_after_edit"] += 1
            if c.name == "Write" and fp.endswith(SCRIPT_EXT) and not (s.project and fp.startswith(s.project)):
                script_files.add(os.path.basename(fp))
        if fp:
            touched.add(fp)
    s.tool_errors.update(s.orphan_errors)
    s.large_outputs += s.orphan_large_outputs


def strip_heredocs(cmd):
    return HEREDOC_RE.sub(lambda m: "<<" + m.group(2) + m.group(3), cmd)


def count_command(s, cmd):
    """シェルコマンド1件から使い方の手がかりを数える。本文は出さず、同じスクリプトかの判定にハッシュだけ持つ。"""
    h = s.habits
    if INLINE_RE.search(cmd):
        h["inline_script"] += 1
        h["inline_script_lines"] += cmd.count("\n") + 1
        s.script_hashes[hashlib.sha1(re.sub(r"\s+", " ", cmd.strip()).encode()).hexdigest()[:10]] += 1
    secs = SLEEP_RE.findall(cmd)
    if secs:
        h["sleep_calls"] += 1
        h["sleep_seconds"] += int(sum(float(x) for x in secs))
    kinds = set()
    for seg in SEG_RE.split(strip_heredocs(cmd)):
        head = seg.split("|")[0].strip()   # パイプの後ろ（grep でのしぼり込み等）は数えない
        if not head:
            continue
        if SETUP_RE.match(head):
            s.setup_cmds.add(clean_cmd(head))
        if s.native_file_tools:            # シェルしか無いエージェントでは、シェルでの読み取りは正規の手段
            kind = shell_kind(head)
            if kind:
                kinds.add(kind)
    for k in kinds:
        h[k] += 1


def shell_kind(head):
    """専用ツールで済むシェルの使い方なら、その種類を返す。"""
    w = head.split()
    if w[0] in ("cat", "head", "tail", "less", "more", "nl") and not re.search(r"[<>]", head):
        return "shell_read"
    if w[0] == "sed" and "-n" in w and not any(x.startswith("-i") for x in w):
        return "shell_read"
    if w[0] in ("grep", "rg", "egrep", "ag"):
        return "shell_search"
    if w[0] == "find" and not re.search(r"-exec|-delete", head):
        return "shell_find"
    return None


def count_serial_reads(s):
    """読み取り専用ツール1つだけの応答が続いた区間 = 1回の応答で同時に呼べた候補（前の結果に依存する読み取りも含む）。"""
    run = 0
    for names in s.responses + [None]:
        if names and len(names) == 1 and names[0] in READONLY_TOOLS:
            run += 1
            continue
        if run >= SERIAL_RUN_MIN:
            s.habits["serial_read_calls"] += run
        run = 0


def script_summary(sessions):
    """同じ本文のスクリプトを複数回実行したもの（hash -> 回数・セッション数・例のセッション）。"""
    scripts = {}
    for s in sessions:
        for k, n in s.script_hashes.items():
            e = scripts.setdefault(k, [0, 0, s.session_id])
            e[0] += n
            e[1] += 1
    return scripts
