#!/usr/bin/env bash
# pickup-hook.sh — pickup.py を呼ぶだけの薄いシム
#
# python3 が無い環境では黙って素通りする（exit 0）。再開メモが出ないだけで、作業の邪魔はしない。
#
#   使い方: bash pickup-hook.sh {session-start|stop|list|forget PATH}
#   フックとして呼ばれるときは標準入力にフックの JSON がそのまま渡る。
set -u

MODE="${1:-}"
[ -n "$MODE" ] || exit 0

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ENGINE="$DIR/pickup.py"
[ -f "$ENGINE" ] || exit 0

PY=""
for candidate in python3 python; do
  if command -v "$candidate" >/dev/null 2>&1; then
    PY="$candidate"
    break
  fi
done
[ -n "$PY" ] || exit 0

exec "$PY" "$ENGINE" "$@"
