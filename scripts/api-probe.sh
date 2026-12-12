#!/usr/bin/env bash
# 컨트롤 플레인 가용성 프로버: 2초마다 /readyz 를 호출해 결과를 기록
# 사용법: KUBECONFIG=... scripts/api-probe.sh <출력파일>
OUT="${1:-api-probe.log}"
while true; do
  if kubectl get --raw /readyz --request-timeout=3s >/dev/null 2>&1; then
    echo "$(date +%s) OK"
  else
    echo "$(date +%s) FAIL"
  fi
  sleep 2
done >> "$OUT"
