"""設定の静的な手がかり（指示ファイルの大きさ・MCP サーバー・接続先・Codex の config.toml のトークンに効く値）。

接続先（Anthropic 直・Microsoft Foundry・Bedrock・Vertex、Codex の model_provider）は旗の有無だけを見る。
API キー・トークン・リソース名・デプロイ名などの値は読まない・出さない。
"""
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


# Claude Code の接続先を決める環境変数（値が真なら有効）。先に一致したものを採る
CLAUDE_PROVIDERS = (("CLAUDE_CODE_USE_FOUNDRY", "foundry"), ("CLAUDE_CODE_USE_BEDROCK", "bedrock"),
                    ("CLAUDE_CODE_USE_VERTEX", "vertex"))
# 値は出さず、設定されているかだけ出す
CLAUDE_FLAGS = ("ENABLE_PROMPT_CACHING_1H", "ANTHROPIC_DEFAULT_OPUS_MODEL", "ANTHROPIC_DEFAULT_SONNET_MODEL",
                "ANTHROPIC_DEFAULT_HAIKU_MODEL", "CLAUDE_CODE_DISABLE_1M_CONTEXT")


def truthy(v):
    return str(v).strip().lower() not in ("", "0", "false", "no", "off")


def claude_provider(cwd, cfg):
    """環境変数と settings.json（ユーザー・プロジェクト・ローカル。後に読むほど優先）から接続先と旗を見る。"""
    env, overrides = {}, False
    for p in (cfg / "settings.json", cwd / ".claude" / "settings.json", cwd / ".claude" / "settings.local.json"):
        obj = read_json(p) if p.is_file() else {}
        env.update({k: v for k, v in D(obj.get("env")).items() if isinstance(k, str)})
        overrides = overrides or bool(D(obj.get("modelOverrides")))
    env.update({k: v for k, v in os.environ.items() if k.startswith(("CLAUDE_CODE_", "ANTHROPIC_", "ENABLE_"))})
    provider = next((name for key, name in CLAUDE_PROVIDERS if truthy(env.get(key, ""))), "anthropic")
    return {"provider": provider, "flags_set": [k for k in CLAUDE_FLAGS if truthy(env.get(k, ""))],
            "model_overrides": overrides}


TOML_STR = r"\s*=\s*[\"']([^\"'\n]+)[\"']"


def codex_provider(txt):
    """トップレベルの model_provider の ID と、その接続先が Azure か（base_url のホスト末尾だけで判定。URL は出さない）。"""
    top = txt.split("\n[", 1)[0]
    m = re.search(r"^model_provider" + TOML_STR, top, re.M)
    pid = m.group(1) if m else "openai"
    sec = re.search(r"^\[model_providers\." + re.escape(pid) + r"\]\s*$(.*?)(?=^\[|\Z)", txt, re.M | re.S)
    url = re.search(r"^base_url" + TOML_STR, sec.group(1), re.M) if sec else None
    azure = bool(url and re.search(r"\.(openai|services\.ai|cognitiveservices)\.azure\.com(?=[/:]|$)", url.group(1)))
    return {"provider": pid, "azure": azure}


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
    snap["providers"] = {"claude": claude_provider(cwd, cfg)}
    toml = codex_dir / "config.toml"
    if toml.is_file():
        txt = toml.read_text(encoding="utf-8", errors="replace")
        snap["mcp_servers"]["codex"] = sorted(set(re.findall(r"^\[mcp_servers\.([^\].]+)\]", txt, re.M)))
        snap["providers"]["codex"] = codex_provider(txt)
        snap["codex_config"] = dict(re.findall(
            r"^(" + "|".join(CODEX_KEYS) + r")\s*=\s*\"?([^\"\n#]+?)\"?\s*(?:#.*)?$", txt, re.M))
    return snap
