#!/usr/bin/env bash
# 컨트롤 플레인 버전 변경(업그레이드/롤백)을 요청하고 완료될 때까지 상태를 기록
# 사용법: scripts/upgrade-cp.sh <cluster> <version> [추가 옵션...]
set -uo pipefail
C="$1"; V="$2"; shift 2
OUT=$(aws eks update-cluster-version --name "$C" --kubernetes-version "$V" "$@" --output json) || exit 1
echo "$OUT"
ID=$(echo "$OUT" | python3 -c 'import json,sys;print(json.load(sys.stdin)["update"]["id"])')
TYPE=$(echo "$OUT" | python3 -c 'import json,sys;print(json.load(sys.stdin)["update"]["type"])')
echo "update-id=$ID type=$TYPE"
PREV=""
while true; do
  S=$(aws eks describe-update --name "$C" --update-id "$ID" --query update.status --output text)
  CS=$(aws eks describe-cluster --name "$C" --query 'cluster.[status,version,platformVersion]' --output text)
  if [ "$S $CS" != "$PREV" ]; then echo "$(date -u +%H:%M:%S) update=$S cluster=$CS"; PREV="$S $CS"; fi
  case "$S" in Successful) exit 0;; Failed|Cancelled) aws eks describe-update --name "$C" --update-id "$ID" --query update.errors; exit 2;; esac
  sleep 15
done
