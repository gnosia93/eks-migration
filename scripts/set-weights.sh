#!/usr/bin/env bash
# Route 53 가중치 레코드로 Blue/Green 트래픽 비율 설정
# 사용법: scripts/set-weights.sh <zone-id> <record> <blue-nlb-dns> <green-nlb-dns> <blue-weight> <green-weight>
set -euo pipefail
Z="$1"; R="$2"; B="$3"; G="$4"; WB="$5"; WG="$6"
LBZ=Z26RNL4JYFTOTI   # us-east-1 NLB 의 canonical hosted zone id
mk() { cat <<J
{"Action":"UPSERT","ResourceRecordSet":{"Name":"$R","Type":"A","SetIdentifier":"$1","Weight":$2,
 "AliasTarget":{"HostedZoneId":"$LBZ","DNSName":"$3","EvaluateTargetHealth":true}}}
J
}
CH="{\"Changes\":[$(mk blue $WB $B),$(mk green $WG $G)]}"
echo "$(date -u +%H:%M:%S) submit blue=$WB green=$WG"
ID=$(aws route53 change-resource-record-sets --hosted-zone-id "$Z" --change-batch "$CH" --query ChangeInfo.Id --output text)
aws route53 wait resource-record-sets-changed --id "$ID"
echo "$(date -u +%H:%M:%S) weights blue=$WB green=$WG (change $ID INSYNC)"
