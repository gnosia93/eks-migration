#!/usr/bin/env bash
# MNG 버전 변경(업그레이드/롤백)을 요청하고 노드 상태 변화를 기록
# 사용법: KUBECONFIG=... scripts/upgrade-mng.sh <cluster> <nodegroup> [--kubernetes-version X] [--force]
set -uo pipefail
C="$1"; NG="$2"; shift 2
ID=$(aws eks update-nodegroup-version --cluster-name "$C" --nodegroup-name "$NG" "$@" --query update.id --output text) || exit 1
echo "update-id=$ID"; P=""
while true; do
  S=$(aws eks describe-update --name "$C" --nodegroup-name "$NG" --update-id "$ID" --query update.status --output text)
  N=$(kubectl get nodes -l eks.amazonaws.com/nodegroup="$NG" --no-headers \
      -o custom-columns=V:.status.nodeInfo.kubeletVersion,S:.spec.unschedulable | sed -E 's/-eks-[a-z0-9]+//' | sort | uniq -c | tr -s " " | tr "\n" ";")
  [ "$S $N" != "$P" ] && echo "$(date -u +%H:%M:%S) $S | $N"; P="$S $N"
  case $S in Successful) exit 0;; Failed|Cancelled)
    aws eks describe-update --name "$C" --nodegroup-name "$NG" --update-id "$ID" --query update.errors; exit 2;; esac
  sleep 15
done
