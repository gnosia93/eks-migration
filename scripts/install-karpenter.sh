#!/usr/bin/env bash
# Karpenter 설치 (Pod Identity 사용)
# 사용법: KUBECONFIG=... scripts/install-karpenter.sh <cluster> [karpenter-version]
set -euo pipefail
CLUSTER="$1"; KV="${2:-1.15.4}"
REGION="${AWS_REGION:-us-east-1}"
ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
TMP=$(mktemp -d)

# 1) 노드 역할, 컨트롤러 정책, 인터럽션 큐 (Karpenter 공식 CloudFormation)
curl -fsSL -o "$TMP/cfn.yaml" \
  "https://raw.githubusercontent.com/aws/karpenter-provider-aws/v${KV}/website/content/en/preview/getting-started/getting-started-with-karpenter/cloudformation.yaml"
aws cloudformation deploy --stack-name "Karpenter-${CLUSTER}" --template-file "$TMP/cfn.yaml" \
  --capabilities CAPABILITY_NAMED_IAM --parameter-overrides "ClusterName=${CLUSTER}"

# 2) 컨트롤러 Pod Identity 연결 (eksctl 이 IAM 역할 생성)
eksctl create podidentityassociation --cluster "$CLUSTER" --namespace kube-system \
  --service-account-name karpenter --role-name "${CLUSTER}-karpenter" \
  --permission-policy-arns "arn:aws:iam::${ACCOUNT}:policy/KarpenterControllerNodeLifecyclePolicy-${CLUSTER},arn:aws:iam::${ACCOUNT}:policy/KarpenterControllerIAMIntegrationPolicy-${CLUSTER},arn:aws:iam::${ACCOUNT}:policy/KarpenterControllerEKSIntegrationPolicy-${CLUSTER},arn:aws:iam::${ACCOUNT}:policy/KarpenterControllerInterruptionPolicy-${CLUSTER},arn:aws:iam::${ACCOUNT}:policy/KarpenterControllerResourceDiscoveryPolicy-${CLUSTER}" \
  || echo "(pod identity association 이미 존재)"

# 3) Karpenter 가 띄운 노드가 클러스터에 조인하도록 Access Entry 추가
aws eks create-access-entry --cluster-name "$CLUSTER" --type EC2_LINUX \
  --principal-arn "arn:aws:iam::${ACCOUNT}:role/KarpenterNodeRole-${CLUSTER}" 2>/dev/null || echo "(access entry 이미 존재)"

# 4) 서브넷/보안그룹 discovery 태그
for sn in $(aws eks describe-cluster --name "$CLUSTER" --query 'cluster.resourcesVpcConfig.subnetIds[]' --output text); do
  if [ "$(aws ec2 describe-subnets --subnet-ids $sn --query 'Subnets[0].MapPublicIpOnLaunch' --output text)" = "False" ]; then
    aws ec2 create-tags --resources "$sn" --tags "Key=karpenter.sh/discovery,Value=${CLUSTER}"
  fi
done
SG=$(aws eks describe-cluster --name "$CLUSTER" --query cluster.resourcesVpcConfig.clusterSecurityGroupId --output text)
aws ec2 create-tags --resources "$SG" --tags "Key=karpenter.sh/discovery,Value=${CLUSTER}"

# 5) Helm 설치 (컨트롤러는 MNG 노드에서 실행)
helm upgrade --install karpenter oci://public.ecr.aws/karpenter/karpenter --version "$KV" \
  --namespace kube-system \
  --set "settings.clusterName=${CLUSTER}" \
  --set "settings.interruptionQueue=${CLUSTER}" \
  --set controller.resources.requests.cpu=500m --set controller.resources.requests.memory=512Mi \
  --set replicas=2 --wait
