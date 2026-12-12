#!/usr/bin/env bash
# EKS 업그레이드 사전 점검
# 사용법: scripts/pre-upgrade-check.sh <cluster> <target-version>
set -uo pipefail
C="$1"; T="$2"
echo "== 클러스터 정보"
aws eks describe-cluster --name "$C" \
  --query 'cluster.{version:version,status:status,platform:platformVersion,upgradePolicy:upgradePolicy.supportType}' --output table

echo "== [1] Upgrade Insights"
aws eks list-insights --cluster-name "$C" \
  --query 'insights[].[insightStatus.status,category,name]' --output text | sort | uniq

echo "== [3] 설치된 애드온 vs 목표 버전($T) 기본 버전"
for a in $(aws eks list-addons --cluster-name "$C" --query 'addons[]' --output text); do
  cur=$(aws eks describe-addon --cluster-name "$C" --addon-name "$a" --query addon.addonVersion --output text)
  tgt=$(aws eks describe-addon-versions --addon-name "$a" --kubernetes-version "$T" \
        --query 'addons[0].addonVersions[?compatibilities[?defaultVersion==`true`]].addonVersion | [0]' --output text)
  printf "  %-28s current=%-22s target-default=%s\n" "$a" "$cur" "$tgt"
done

echo "== [5] 클러스터 서브넷 가용 IP"
for s in $(aws eks describe-cluster --name "$C" --query 'cluster.resourcesVpcConfig.subnetIds[]' --output text); do
  aws ec2 describe-subnets --subnet-ids "$s" --query 'Subnets[0].[SubnetId,AvailabilityZone,AvailableIpAddressCount]' --output text
done

echo "== [6] 노드 kubelet 버전"
kubectl get nodes -o custom-columns=NAME:.metadata.name,KUBELET:.status.nodeInfo.kubeletVersion,OS:.status.nodeInfo.osImage --no-headers 2>/dev/null

echo "== [7] PDB (ALLOWED DISRUPTIONS=0 이면 drain 이 막힘)"
kubectl get pdb -A 2>/dev/null
