#!/usr/bin/env bash
# Velero 공용 백업 저장소(S3)와 권한 준비
#  - 소스(온프레미스/타 클라우드): 버킷 한정 IAM 사용자 + 액세스 키  (results/migration/velero-source-credentials, gitignore)
#  - 타깃(EKS): Pod Identity 역할 (velero/velero 서비스 계정)
# 사용법: scripts/migration/setup-velero-aws.sh <bucket> <eks-cluster>
set -euo pipefail
B="$1"; C="$2"; R="${AWS_REGION:-us-east-1}"
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"; mkdir -p "$ROOT/results/migration"
aws s3api head-bucket --bucket "$B" 2>/dev/null || aws s3api create-bucket --bucket "$B" --region "$R" >/dev/null
aws s3api put-public-access-block --bucket "$B" --public-access-block-configuration \
  BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true
cat > /tmp/velero-policy.json <<J
{"Version":"2012-10-17","Statement":[
 {"Effect":"Allow","Action":["ec2:DescribeVolumes","ec2:DescribeSnapshots","ec2:CreateTags","ec2:CreateVolume","ec2:CreateSnapshot","ec2:DeleteSnapshot"],"Resource":"*"},
 {"Effect":"Allow","Action":["s3:GetObject","s3:DeleteObject","s3:PutObject","s3:AbortMultipartUpload","s3:ListMultipartUploadParts"],"Resource":"arn:aws:s3:::$B/*"},
 {"Effect":"Allow","Action":["s3:ListBucket"],"Resource":"arn:aws:s3:::$B"}]}
J
ACCT=$(aws sts get-caller-identity --query Account --output text)
POL="arn:aws:iam::$ACCT:policy/upgws-velero"
aws iam get-policy --policy-arn "$POL" >/dev/null 2>&1 || aws iam create-policy --policy-name upgws-velero --policy-document file:///tmp/velero-policy.json >/dev/null

# 소스용 IAM 사용자 (클러스터 밖이라 Pod Identity 를 쓸 수 없음)
aws iam get-user --user-name upgws-velero-source >/dev/null 2>&1 || aws iam create-user --user-name upgws-velero-source >/dev/null
aws iam attach-user-policy --user-name upgws-velero-source --policy-arn "$POL"
if [ ! -s "$ROOT/results/migration/velero-source-credentials" ]; then
  K=$(aws iam create-access-key --user-name upgws-velero-source --query 'AccessKey.[AccessKeyId,SecretAccessKey]' --output text)
  printf "[default]\naws_access_key_id=%s\naws_secret_access_key=%s\n" $(echo $K) > "$ROOT/results/migration/velero-source-credentials"
  chmod 600 "$ROOT/results/migration/velero-source-credentials"
fi

# 타깃(EKS)용 Pod Identity
eksctl create podidentityassociation --cluster "$C" --namespace velero --service-account-name velero \
  --role-name "upgws-velero-$C" --permission-policy-arns "$POL" 2>&1 | tail -1 || true
echo "bucket=$B ready"
