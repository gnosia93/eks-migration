# 10. 리소스 정리

```bash
# LoadBalancer 서비스 먼저 삭제 (NLB가 남아 VPC 삭제가 막히는 것을 방지)
KUBECONFIG=results/kc-inplace kubectl delete ns bg --ignore-not-found
KUBECONFIG=results/kc-green   kubectl delete ns bg --ignore-not-found

# Karpenter 노드 정리
KUBECONFIG=results/kc-inplace kubectl delete nodepool --all
KUBECONFIG=results/kc-auto    kubectl delete nodepool app --ignore-not-found

# 클러스터 삭제
eksctl delete cluster --name upgws-inplace --disable-nodegroup-eviction --wait
eksctl delete cluster --name upgws-auto    --wait
eksctl delete cluster --name upgws-green   --disable-nodegroup-eviction --wait

# Karpenter CloudFormation 스택, Route 53 테스트 호스팅 영역
aws cloudformation delete-stack --stack-name Karpenter-upgws-inplace
# aws route53 delete-hosted-zone --id <zone-id>   (레코드를 먼저 삭제)
```

## 마이그레이션 실습 리소스

```bash
ACCT=$(aws sts get-caller-identity --query Account --output text)
kind delete cluster --name onprem
aws s3 rb s3://upgws-velero-$ACCT --force
for k in $(aws iam list-access-keys --user-name upgws-velero-source --query 'AccessKeyMetadata[].AccessKeyId' --output text); do
  aws iam delete-access-key --user-name upgws-velero-source --access-key-id $k; done
aws iam detach-user-policy --user-name upgws-velero-source --policy-arn arn:aws:iam::$ACCT:policy/upgws-velero
aws iam delete-user --user-name upgws-velero-source
aws iam delete-policy --policy-arn arn:aws:iam::$ACCT:policy/upgws-velero
rm -f results/migration/velero-source-credentials
```

## Route 53 테스트 호스팅 영역

```bash
ZONE=$(aws route53 list-hosted-zones-by-name --dns-name bg.upgws.example.com --query 'HostedZones[0].Id' --output text)
# 가중치 레코드 2개 삭제 후 영역 삭제 (scripts/set-weights.sh 의 UPSERT 를 DELETE 로 바꿔 실행)
aws route53 delete-hosted-zone --id $ZONE
```
