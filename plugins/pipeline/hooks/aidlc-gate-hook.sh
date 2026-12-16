#!/usr/bin/env bash
# aidlc-gate-hook.sh — aidlc_gate.py を呼ぶだけの薄いシム
#
# python3 が無い・動かない環境（Windows のストア版の呼び出し口、Python 2 など）でも、エラーを出さずに exit 0 で抜ける。
# 要約の促しが出ないだけで、作業の邪魔はしない。
# フックとして呼ばれ、標準入力にフックの JSON がそのまま渡る。
set -u

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ENGINE="$DIR/aidlc_gate.py"
[ -f "$ENGINE" ] || exit 0

PY=""
for candidate in python3 python; do
  if command -v "$candidate" >/dev/null 2>&1; then
    PY="$candidate"
    break
  fi
done
[ -n "$PY" ] || exit 0

"$PY" "$ENGINE" 2>/dev/null
exit 0
