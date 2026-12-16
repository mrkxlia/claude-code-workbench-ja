#!/usr/bin/env bash
# aidlc-gate-hook.sh — aidlc_gate.py を呼ぶだけの薄いシム
#
# python3 が無い環境では黙って素通りする（exit 0）。要約の促しが出ないだけで、作業の邪魔はしない。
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

exec "$PY" "$ENGINE"
