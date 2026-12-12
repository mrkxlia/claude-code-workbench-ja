"""ログを読むための小さな道具（型に寛容な取り出し・時刻・JSON Lines・秘密の伏せ字）。"""
import datetime as dt
import json
import re

CMD_HEAD = 80   # コマンドは先頭だけ出す
SECRET_RE = re.compile(r"(?i)((?:authorization|bearer|token|password|passwd|secret|api[_-]?key)\s*[:=]?\s*)\S+"
                       r"|\b(?:sk|ghp|gho|github_pat|xox[bp])[-_][A-Za-z0-9_-]{8,}")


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


def in_window(ts, since, until):
    """時刻の無い行は期間内として扱う（捨てると数え漏れる）。"""
    if ts is None:
        return True
    return not ((since is not None and ts < since) or (until is not None and ts >= until))


def json_lines(lines):
    """壊れた行・dict でない行は読み飛ばす。"""
    for line in lines:
        line = line.strip()
        if not line:
            continue
        try:
            d = json.loads(line)
        except ValueError:
            continue
        if isinstance(d, dict):
            yield d


def iter_jsonl(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        yield from json_lines(f)


def parse_json_maybe(v):
    if isinstance(v, str):
        try:
            v = json.loads(v)
        except ValueError:
            return None
    return v if isinstance(v, dict) else None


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


def mask_secrets(cmd):
    return SECRET_RE.sub(lambda m: (m.group(1) or "") + "***", cmd.strip())


def clean_cmd(cmd):
    return mask_secrets(cmd)[:CMD_HEAD]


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
