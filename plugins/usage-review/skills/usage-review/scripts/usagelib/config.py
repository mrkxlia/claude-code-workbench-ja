"""設定の静的な手がかり（指示ファイルの大きさ・MCP サーバー・Codex の config.toml のトークンに効く値）。"""
import os
import pathlib
import re

from .common import D, parse_json_maybe

# 改善策の差分を作るため、値まで読むキー（トップレベルの単純な代入だけ）
CODEX_KEYS = ("model", "model_reasoning_effort", "model_auto_compact_token_limit", "tool_output_token_limit",
              "project_doc_max_bytes")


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


def snapshot(cwd, codex_dir):
    snap = {"instruction_files": [], "mcp_servers": {}}
    cfg = pathlib.Path(os.environ.get("CLAUDE_CONFIG_DIR") or "~/.claude").expanduser()
    for p in (cwd / "CLAUDE.md", cwd / ".claude" / "CLAUDE.md", cwd / "CLAUDE.local.md", cwd / "AGENTS.md",
              cfg / "CLAUDE.md", codex_dir / "AGENTS.md"):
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
        snap["codex_config"] = dict(re.findall(
            r"^(" + "|".join(CODEX_KEYS) + r")\s*=\s*\"?([^\"\n#]+?)\"?\s*(?:#.*)?$", txt, re.M))
    return snap
