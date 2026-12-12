#!/usr/bin/env bash
# Blue/Green 클라이언트: 권한 네임서버에 직접 질의(캐시 없음) → 응답 IP 로 HTTP 호출 → 응답 클러스터 기록
# 형식: <epoch> OK|FAIL <응답 본문 또는 오류>
# 사용법: scripts/bg-client.sh <record> <nameserver> <출력파일>
R="$1"; NS="$2"; OUT="$3"
while true; do
  IP=$(dig +short @"$NS" "$R" A | head -1)
  if [ -n "$IP" ] && BODY=$(curl -s -m 2 -H "Host: $R" "http://$IP/"); then
    echo "$(date +%s) OK $BODY"
  else
    echo "$(date +%s) FAIL ip=$IP"
  fi
  sleep 0.5
done >> "$OUT"
