#!/usr/bin/env bash
# 노드 버전 분포를 15초마다 기록 (형식: <epoch> <HH:MM:SS> <label값>:<kubelet 마이너>=<개수> ...)
# 사용법: KUBECONFIG=... scripts/watch-nodes.sh <그룹 라벨 키> <출력파일>
KEY="$1"; OUT="$2"
while true; do
  L=$(kubectl get nodes -o go-template='{{range .items}}{{index .metadata.labels "'"$KEY"'"}}:{{.status.nodeInfo.kubeletVersion}}{{"\n"}}{{end}}' 2>/dev/null \
      | sed -E 's/:v([0-9]+\.[0-9]+)\..*/:\1/' | sort | uniq -c | awk '{printf "%s=%s ", $2, $1}')
  [ -n "$L" ] && echo "$(date +%s) $(date -u +%H:%M:%S) $L" >> "$OUT"
  sleep 15
done
