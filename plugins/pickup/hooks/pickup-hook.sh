#!/usr/bin/env bash
# pickup-hook.sh — pickup.py を呼ぶだけの薄いシム
#
# python3 が無い・動かない環境（Windows のストア版の呼び出し口、Python 2 など）では、フックとして呼ばれたとき
# エラーを出さずに exit 0 で抜ける。再開メモが出ないだけで、作業の邪魔はしない。
# list・forget はスキルから人が呼ぶので、失敗はそのまま見せる。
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

case "$MODE" in
  session-start|stop)
    "$PY" "$ENGINE" "$@" 2>/dev/null
    exit 0
    ;;
  *)
    exec "$PY" "$ENGINE" "$@"
    ;;
esac
