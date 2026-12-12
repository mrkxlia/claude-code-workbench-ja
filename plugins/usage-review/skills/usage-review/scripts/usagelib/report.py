"""集計済みの Session から、出力の形（JSON とテキスト）を作る。"""
import collections

from . import rules
from .aggregate import script_summary

# 前後比較で並べる値（summarize のキー）
COMPARE_KEYS = ("sessions", "tokens_total", "tokens_per_prompt", "cache_hit", "cache_misses",
                "tool_error_rate", "compactions", "subagent_token_share")
COMPARE_NOTE = "期間の長さ・作業内容が違えば値は動く。tokens_per_prompt（発話あたり）と率で比べ、合計値だけで効果を言わない"


def cache_hit(t):
    denom = t["input_uncached"] + t["cache_write"] + t["cache_read"]
    return round(t["cache_read"] / denom, 3) if denom else None


def _repeated(counter):
    return [(k, v) for k, v in counter.most_common(5) if v >= rules.REPEAT_MIN]


def session_view(s):
    dur = (s.end - s.start).total_seconds() / 60 if s.start and s.end else None
    return {
        "agent": s.agent,
        "session_id": s.session_id,
        "project": s.project,
        "branch": s.branch,
        "subagent": s.subagent,
        "start": s.start.isoformat() if s.start else None,
        "duration_min": round(dur, 1) if dur is not None else None,
        "tokens": dict(s.tokens),
        "tokens_total": s.tokens_total,
        "cache_hit": cache_hit(s.tokens),
        "requests": s.requests,
        "user_prompts": s.user_prompts,
        "tool_calls": sum(s.tool_calls.values()),
        "top_tools": s.tool_calls.most_common(5),
        "tool_errors": sum(s.tool_errors.values()),
        "tool_errors_by_tool": s.tool_errors.most_common(5),
        "tool_rejected": s.tool_rejected,
        "large_outputs": s.large_outputs,
        "compactions": s.compactions,
        "cache_misses": s.cache_misses,
        "cache_misses_after_idle": s.cache_misses_after_idle,
        "cache_ttl": dict(s.cache_ttl),
        "cache_miss_reasons": dict(s.cache_miss_reasons),
        "peak_context": s.peak_context,
        "peak_context_ratio": round(s.peak_context_ratio, 3) if s.peak_context_ratio else None,
        "models": dict(s.models),
        "efforts": dict(s.efforts),
        "repeated_reads": _repeated(s.reads),
        "repeated_commands": _repeated(s.commands),
        "habits": dict(s.habits),
        "repeated_inline_scripts": sum(1 for n in s.script_hashes.values() if n >= 2),
        "file": s.file,
    }


def _sum(counters):
    out = collections.Counter()
    for c in counters:
        out.update(c)
    return out


def summarize_agent(ss):
    main = [s for s in ss if not s.subagent]
    t = _sum(s.tokens for s in ss)
    total = sum(v for k, v in t.items() if k != "reasoning")
    tools, errs = _sum(s.tool_calls for s in ss), _sum(s.tool_errors for s in ss)
    calls = sum(tools.values())
    prompts = sum(s.user_prompts for s in ss)
    daily, projects = collections.Counter(), collections.Counter()
    for s in ss:
        if s.start:
            daily[s.start.date().isoformat()] += s.tokens_total
        projects[s.project or "?"] += s.tokens_total
    subs = [s for s in ss if s.subagent]
    small = [s for s in subs if sum(s.tool_calls.values()) <= rules.SMALL_SUBAGENT_CALLS]
    scripts = script_summary(ss)
    return {
        "sessions": len(main),
        "subagent_transcripts": len(subs),
        "tokens": dict(t),
        "tokens_total": total,
        "cache_hit": cache_hit(t),
        "cache_misses": sum(s.cache_misses for s in ss),
        "cache_misses_after_idle": sum(s.cache_misses_after_idle for s in ss),
        "cache_ttl": dict(_sum(s.cache_ttl for s in ss)),
        "cache_miss_reasons": dict(_sum(s.cache_miss_reasons for s in ss)),
        "subagent_token_share": round(sum(s.tokens_total for s in subs) / total, 3) if total else None,
        "output_tokens_by_model": dict(_sum(s.models for s in ss).most_common()),
        "efforts": dict(_sum(s.efforts for s in ss)),
        "tool_calls": calls,
        "tool_error_rate": round(sum(errs.values()) / calls, 3) if calls else None,
        "tool_errors_by_tool": errs.most_common(10),
        "tool_rejected": sum(s.tool_rejected for s in ss),
        "top_tools": tools.most_common(10),
        "compactions": sum(s.compactions for s in ss),
        "median_prompts_per_session": sorted(s.user_prompts for s in main)[len(main) // 2] if main else None,
        "user_prompts": prompts,
        "tokens_per_prompt": round(total / max(prompts, 1)),
        "tokens_by_day_utc": dict(sorted(daily.items())),
        "tokens_by_project": dict(projects.most_common(10)),
        "habits": dict(_sum(s.habits for s in ss)),
        "repeated_inline_scripts": sorted(
            ({"hash": k, "runs": e[0], "sessions": e[1], "example_session": e[2]} for k, e in scripts.items() if e[0] >= 2),
            key=lambda x: -x["runs"])[:10],
        "recurring_setup": [[c, n] for c, n in _sum(s.setup_cmds for s in ss).most_common(10)
                            if n >= rules.SETUP_SESSIONS_MIN],
        "small_subagents": {"count": len(small), "tokens_total": sum(s.tokens_total for s in small)},
    }


def summarize(sessions):
    return {agent: summarize_agent([s for s in sessions if s.agent == agent])
            for agent in sorted({s.agent for s in sessions})}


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


def session_report(sessions, context_peak, top):
    """シグナルつきのセッション一覧と、シグナルの件数。"""
    views = [session_view(s) for s in sessions]
    counts = collections.Counter()
    for v in views:
        v["signals"] = rules.signals_for(v, context_peak)
        counts.update((v["agent"], x) for x in v["signals"])
    views.sort(key=lambda v: v["tokens_total"], reverse=True)
    return views[:top], {f"{a}:{x}": n for (a, x), n in sorted(counts.items())}


# ---------------------------------------------------------------- テキスト
def render_text(report, days):
    lines = ["期間: 直近%d日" % days if days else "期間: 全期間"]
    for agent, sm in report["summary"].items():
        lines.append(f"\n[{agent}] セッション {sm['sessions']}（サブエージェント {sm['subagent_transcripts']}）"
                     f" / トークン計 {sm['tokens_total']:,}（発話あたり {sm['tokens_per_prompt']:,}） / キャッシュ読込率 {sm['cache_hit']}"
                     f" / キャッシュミス {sm['cache_misses']} / ツール失敗率 {sm['tool_error_rate']} / 圧縮 {sm['compactions']}")
        lines.append("  出力トークン（モデル別）: " + ", ".join(f"{m} {n:,}" for m, n in sm["output_tokens_by_model"].items()))
        if sm["tool_errors_by_tool"]:
            lines.append("  失敗の多いツール: " + ", ".join(f"{n} {c}" for n, c in sm["tool_errors_by_tool"][:5]))
        if sm["habits"]:
            lines.append("  ツールの使い方: " + ", ".join(f"{k} {n:,}" for k, n in sorted(sm["habits"].items())))
        if sm["repeated_inline_scripts"]:
            lines.append("  同じスクリプトを繰り返し実行: "
                         + ", ".join(f"{x['hash']}×{x['runs']}" for x in sm["repeated_inline_scripts"][:5]))
        if sm["recurring_setup"]:
            lines.append("  毎回の準備コマンド: " + ", ".join(f"{c}（{n}セッション）" for c, n in sm["recurring_setup"][:5]))
        small = sm["small_subagents"]
        if small["count"]:
            lines.append(f"  小さな委任（ツール{rules.SMALL_SUBAGENT_CALLS}回以下のサブエージェント）: {small['count']} 件"
                         f" / {small['tokens_total']:,} トークン")
    lines.append("\nシグナル（セッション数）: "
                 + (", ".join(f"{k}={n}" for k, n in report["signal_counts"].items()) or "なし"))
    lines.append("\nトークン上位セッション:")
    for v in report["top_sessions"]:
        lines.append(f"  {v['agent']:6} {v['tokens_total']:>12,}  {(v['start'] or '?')[:16]}  {v['project'] or '?'}"
                     f"  [{', '.join(v['signals'])}]")
    fh = report["format_health"]
    if fh["codex_unknown_types"] or fh["claude_assistant_without_usage"]:
        lines.append(f"\n形式の変化の兆候: Codex の未知の type {fh['codex_unknown_types']}、"
                     f"usage の無い Claude の応答 {fh['claude_assistant_without_usage']} 件")
    for k in ("unreadable", "unreadable_compressed"):
        if k in report:
            lines.append(f"\n読めなかったファイル（{k}）: {report[k]['count']} 件")
    return "\n".join(lines)


def render_compare_text(report):
    lines = [f"変更日 {report['compare_at']} の前後 {report['window_days']} 日（後ろは {report['after_days_available']} 日分）"]
    for agent, row in report["comparison"].items():
        lines.append(f"\n[{agent}]")
        for k, v in row.items():
            lines.append(f"  {k:22} {str(v['before']):>14} → {str(v['after']):>14}  ({v['change']})")
    return "\n".join(lines)
