# 2. 업그레이드 사전 점검

업그레이드 실패의 대부분은 **사전 점검에서 미리 찾을 수 있습니다**. 컨트롤 플레인 롤백은 7일 이내 1단계만 가능하고 애드온·노드는 직접 되돌려야 하므로, 이 단계가 가장 중요합니다.

## 2.1 체크리스트

| # | 항목 | 확인 방법 |
|---|---|---|
| 1 | EKS Upgrade Insights에 `ERROR`/`WARNING`이 없는가 | `aws eks list-insights` |
| 2 | 사용 중단(제거)될 API를 쓰고 있지 않은가 | Upgrade Insights, `kubent`, `pluto` |
| 3 | 애드온이 목표 버전과 호환되는가 | `aws eks describe-addon-versions` |
| 4 | 서드파티 컨트롤러(Ingress, cert-manager, Karpenter 등)가 목표 버전을 지원하는가 | 각 프로젝트의 호환성 매트릭스 |
| 5 | 클러스터 서브넷에 **빈 IP가 5개 이상** 있는가 | `aws ec2 describe-subnets` |
| 6 | 노드 kubelet 버전이 skew 정책 범위 안에 있는가 | `kubectl get nodes` |
| 7 | 모든 중요 워크로드에 PDB가 있고, PDB가 drain을 **막지 않는가** (`ALLOWED DISRUPTIONS` ≥ 1) | `kubectl get pdb -A` |
| 8 | 클러스터 IAM 역할이 존재하고 권한이 정상인가 | `aws iam get-role` |
| 9 | 백업 (Velero 등) 및 GitOps 저장소 최신화 | — |
| 10 | 유지보수 창(maintenance window), 롤백 판단 기준, 담당자 공유 | 런북 |

## 2.2 자동 점검 스크립트

```bash
scripts/pre-upgrade-check.sh <cluster-name> <target-version>
```

이 스크립트는 위 1, 3, 5, 6, 7번 항목을 확인하고 결과를 출력합니다.

## 2.3 EKS Upgrade Insights

EKS는 클러스터의 감사 로그(audit log)를 분석해, 다음 버전에서 제거되는 API를 쓰고 있는지, kubelet skew, 애드온 호환성 등을 자동으로 점검합니다.

```bash
aws eks list-insights --cluster-name upgws-inplace \
  --query 'insights[].[category,name,insightStatus.status,kubernetesVersion]' --output table

aws eks describe-insight --cluster-name upgws-inplace --id <insight-id>
```

> Upgrade Insights에서 `ERROR` 상태인 항목이 있으면 `update-cluster-version`이 **거부될 수 있습니다**.
> 원인을 확인하고 해결한 뒤에도 막혀 있으면 `--force` 옵션으로 우회할 수 있습니다. 단, 우회는 위험을 직접 감수하는 것입니다.

## 2.4 애드온 호환 버전 조회

```bash
TARGET=1.36
for a in vpc-cni coredns kube-proxy eks-pod-identity-agent aws-ebs-csi-driver; do
  echo -n "$a: "
  aws eks describe-addon-versions --addon-name $a --kubernetes-version $TARGET \
    --query 'addons[0].addonVersions[?compatibilities[?defaultVersion==`true`]].addonVersion | [0]' --output text
done
```
