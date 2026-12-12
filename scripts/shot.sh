#!/usr/bin/env bash
# 명령을 실행하고 출력을 results/raw/<name>.txt 로 저장한 뒤 터미널 캡처 PNG 생성
# 사용법: scripts/shot.sh <name> <title> <command string>
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
NAME="$1"; TITLE="$2"; CMD="$3"
bash -c "$CMD" > "$ROOT/results/raw/$NAME.txt" 2>&1
RC=$?
"${PY:-/Users/automake/.venvs/upgws/bin/python}" "$ROOT/scripts/term-shot.py" \
  "$ROOT/results/screenshots/$NAME.png" "$TITLE" "$(echo "$CMD" | sed "s#$ROOT/##g")" "$ROOT/results/raw/$NAME.txt" >/dev/null
cat "$ROOT/results/raw/$NAME.txt"
exit $RC
