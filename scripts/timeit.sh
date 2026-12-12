#!/usr/bin/env bash
# 사용법: scripts/timeit.sh <label> <command...>
# 명령 실행 시간을 results/timings.csv 에 기록하고, 출력은 results/logs/<label>.log 에 저장합니다.
set -uo pipefail
LABEL="$1"; shift
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
mkdir -p "$ROOT/results/logs"
CSV="$ROOT/results/timings.csv"
[ -f "$CSV" ] || echo "label,start_utc,end_utc,duration_sec,duration_hms,exit_code" > "$CSV"
START=$(date -u +%s); START_ISO=$(date -u +%Y-%m-%dT%H:%M:%SZ)
echo "### [$LABEL] start $START_ISO : $*" | tee "$ROOT/results/logs/$LABEL.log"
"$@" 2>&1 | tee -a "$ROOT/results/logs/$LABEL.log"
RC=${PIPESTATUS[0]}
END=$(date -u +%s); END_ISO=$(date -u +%Y-%m-%dT%H:%M:%SZ)
DUR=$((END-START)); HMS=$(printf "%02d:%02d:%02d" $((DUR/3600)) $((DUR%3600/60)) $((DUR%60)))
echo "$LABEL,$START_ISO,$END_ISO,$DUR,$HMS,$RC" >> "$CSV"
echo "### [$LABEL] end $END_ISO duration=$HMS rc=$RC" | tee -a "$ROOT/results/logs/$LABEL.log"
exit $RC
