#!/usr/bin/env bash
# 프로버 Pod 로그를 주기적으로 수집해 로컬 파일에 누적 (Pod 가 교체돼도 유실 최소화)
# 사용법: KUBECONFIG=... scripts/collect-prober.sh <label-selector> <출력파일>
SEL="$1"; OUT="$2"
while true; do
  kubectl logs -n demo -l "$SEL" --since=40s --tail=-1 --max-log-requests=10 2>/dev/null >> "$OUT.raw"
  sort -u "$OUT.raw" | sort -n -k1,1 > "$OUT"
  sleep 20
done
