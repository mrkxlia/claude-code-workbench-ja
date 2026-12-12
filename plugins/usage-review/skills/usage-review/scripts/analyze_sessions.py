#!/usr/bin/env python3
"""Claude Code と Codex CLI のローカルセッションログを読み、トークン消費とセッション傾向を JSON で出す。

- 読み取り専用・ネットワーク不使用・標準ライブラリのみ（Python 3.9+）
- プロンプト本文・応答本文・ツール出力の中身は出力しない（件数・サイズ・ツール名・ファイルパス・
  コマンド先頭だけ。コマンド中の秘密らしい値は伏せる。その場のスクリプトは本文の代わりにハッシュを出す）
- 金額は出さない。単価は変わるので、金額が要るときは ccusage 等の価格表を持つツールに任せる
- 「signals」は改善候補の手がかりであり、判定ではない。閾値は usagelib/rules.py にあり、経験則で公式値ではない
  （解釈は references/improvement-catalog.md が持つ）
- 壊れた行・想定外の型は読み飛ばす。ファイル単位で読めなかったものは unreadable に件数で出す

使い方:
  python3 analyze_sessions.py                     # 直近30日・両方
  python3 analyze_sessions.py --days 7 --agent codex
  python3 analyze_sessions.py --project myrepo --format text
  python3 analyze_sessions.py --compare-at 2026-12-01 --days 7   # 変更日の前後7日を比べる
"""
import argparse
import datetime as dt
import json
import pathlib
import sys

# python3 -I（スクリプトのディレクトリを sys.path に足さない）で実行されても usagelib を読めるようにする
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from usagelib import claude, codex, config, report, rules  # noqa: E402
from usagelib.aggregate import finalize  # noqa: E402
from usagelib.common import parse_ts  # noqa: E402
from usagelib.model import Scan  # noqa: E402

TOP_SESSIONS = 10


def parse_args(argv):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--days", type=int, default=30, help="直近 N 日（0 で全期間）。--compare-at では前後それぞれの日数")
    ap.add_argument("--agent", choices=["all", "claude", "codex"], default="all")
    ap.add_argument("--project", help="cwd にこの文字列を含むセッションだけ")
    ap.add_argument("--claude-dir", help="Claude Code の projects ディレクトリ（既定: 自動検出）")
    ap.add_argument("--codex-dir", help="Codex のホーム（既定: $CODEX_HOME か ~/.codex）")
    ap.add_argument("--context-peak", type=int, default=rules.CONTEXT_PEAK_TOKENS,
                    help="Claude の context_bloat の閾値（1M 文脈のモデルを主に使うなら上げる）")
    ap.add_argument("--compare-at", help="変更した日（YYYY-MM-DD, UTC）。その前後 --days 日ずつを比べる")
    ap.add_argument("--top", type=int, default=TOP_SESSIONS, help="トークン上位セッションの件数")
    ap.add_argument("--format", choices=["json", "text"], default="json")
    a = ap.parse_args(argv)
    a.claude_roots = claude.roots(a.claude_dir)
    a.codex_root = codex.root(a.codex_dir)
    if a.compare_at:
        a.at = parse_ts(a.compare_at + "T00:00:00+00:00") if len(a.compare_at) == 10 else parse_ts(a.compare_at)
        if a.at is None or a.days <= 0:
            ap.error("--compare-at は YYYY-MM-DD、--days は1以上で指定する")
    return a


def collect(a, since, until):
    scan = Scan(since=since, until=until)
    sessions = []
    if a.agent in ("all", "claude"):
        sessions += claude.load(a.claude_roots, scan)
    if a.agent in ("all", "codex"):
        sessions += codex.load(a.codex_root, scan)
    if a.project:
        sessions = [s for s in sessions if a.project in (s.project or "")]
    return [finalize(s) for s in sessions], scan


def comparison_report(a, now):
    span = dt.timedelta(days=a.days)
    end = min(a.at + span, now)
    before, sb = collect(a, a.at - span, a.at)
    after, sa = collect(a, a.at, end)
    out = {
        "generated_at": now.isoformat(timespec="seconds"),
        "compare_at": a.at.date().isoformat(),
        "window_days": a.days,
        "after_days_available": round((end - a.at).total_seconds() / 86400, 1),
        "comparison": report.compare(report.summarize(before), report.summarize(after)),
        "note": report.COMPARE_NOTE,
    }
    unread = sb.unreadable + sa.unreadable
    compressed = sb.compressed_skipped + sa.compressed_skipped
    if unread or compressed:
        out["unreadable"] = {"count": len(unread), "compressed": len(compressed)}
    return out


def period_report(a, now):
    since = now - dt.timedelta(days=a.days) if a.days > 0 else None
    sessions, scan = collect(a, since, None)
    top, signal_counts = report.session_report(sessions, a.context_peak, a.top)
    try:
        cfg = config.snapshot(pathlib.Path.cwd(), a.codex_root)
    except Exception as e:  # 設定の手がかりは補助なので、読めなくても集計は出す
        cfg = {"error": type(e).__name__}
    out = {
        "generated_at": now.isoformat(timespec="seconds"),
        "period_days": a.days or None,
        "sources": {"claude": [str(r) for r in a.claude_roots],
                    "codex": str(a.codex_root) if a.codex_root.is_dir() else None},
        "thresholds": rules.thresholds(context_peak_tokens=a.context_peak),
        "summary": report.summarize(sessions),
        "signal_counts": signal_counts,
        "top_sessions": top,
        "config": cfg,
        "format_health": scan.fmt.view(),
    }
    if scan.compressed_skipped:
        out["unreadable_compressed"] = {"count": len(scan.compressed_skipped),
                                        "hint": "zstd コマンドか Python 3.14+ があれば読める",
                                        "examples": scan.compressed_skipped[:3]}
    if scan.unreadable:
        out["unreadable"] = {"count": len(scan.unreadable), "examples": scan.unreadable[:3]}
    if not sessions:
        out["note"] = "対象期間にセッションが見つからなかった。--days 0 や --claude-dir/--codex-dir を確認する"
    return out


def main(argv=None):
    a = parse_args(argv)
    now = dt.datetime.now(dt.timezone.utc)
    out = comparison_report(a, now) if a.compare_at else period_report(a, now)
    if a.format == "json":
        json.dump(out, sys.stdout, ensure_ascii=False, indent=1, default=str)
        print()
    else:
        print(report.render_compare_text(out) if a.compare_at else report.render_text(out, a.days))
    return 0


if __name__ == "__main__":
    sys.exit(main())
