#!/usr/bin/env bash
# Velero 설치 (소스: 정적 자격 증명 / 타깃 EKS: Pod Identity)
# 사용법: scripts/migration/install-velero.sh <source|target> <kube-context> <bucket>
set -euo pipefail
ROLE="$1"; CTX="$2"; B="$3"; R="${AWS_REGION:-us-east-1}"
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
COMMON=(--kubecontext "$CTX" --provider aws --image velero/velero:v1.19.0 --plugins velero/velero-plugin-for-aws:v1.15.0
        --bucket "$B" --prefix migration --backup-location-config "region=$R"
        --use-node-agent --uploader-type kopia --use-volume-snapshots=false --wait)
if [ "$ROLE" = source ]; then
  velero install "${COMMON[@]}" --secret-file "$ROOT/results/migration/velero-source-credentials"
else
  # Pod Identity 사용: 자격 증명 파일 없이 설치
  velero install "${COMMON[@]}" --no-secret
fi
velero --kubecontext "$CTX" backup-location get
