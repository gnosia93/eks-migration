#!/usr/bin/env bash
# EKS 애드온을 목표 K8s 버전과 호환되는 최신 버전으로 업그레이드하고 ACTIVE 까지 대기
# 사용법: scripts/upgrade-addon.sh <cluster> <addon> <k8s-version> [addon-version]
set -uo pipefail
C="$1"; A="$2"; K="$3"; V="${4:-}"
CUR=$(aws eks describe-addon --cluster-name "$C" --addon-name "$A" --query addon.addonVersion --output text)
if [ -z "$V" ]; then
  V=$(aws eks describe-addon-versions --addon-name "$A" --kubernetes-version "$K" \
      --query 'addons[0].addonVersions[0].addonVersion' --output text)
fi
echo "$A: $CUR -> $V"
if [ "$CUR" = "$V" ]; then echo "already at $V"; exit 0; fi
aws eks update-addon --cluster-name "$C" --addon-name "$A" --addon-version "$V" \
  --resolve-conflicts PRESERVE --query 'update.[id,status]' --output text || exit 1
sleep 5
while true; do
  S=$(aws eks describe-addon --cluster-name "$C" --addon-name "$A" --query addon.status --output text)
  echo "$(date -u +%H:%M:%S) $S"
  case "$S" in ACTIVE) break;; DEGRADED|CREATE_FAILED|UPDATE_FAILED)
    aws eks describe-addon --cluster-name "$C" --addon-name "$A" --query addon.health; exit 2;; esac
  sleep 10
done
