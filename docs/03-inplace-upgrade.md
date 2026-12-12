# 3. [방식 A] 인플레이스 업그레이드 (컨트롤 플레인 → 애드온 → Managed Node Group)

가장 일반적인 방식입니다. 기존 클러스터를 그대로 두고 구성 요소를 차례로 올립니다.

- 실습 클러스터: `upgws-inplace` (1.35 → 1.36)
- 실습 환경: `cluster/inplace-cluster.yaml` (MNG `mng-1-35`, m6i.large × 3)

## 3.0 환경 준비

```bash
eksctl create cluster -f cluster/inplace-cluster.yaml --kubeconfig results/kc-inplace
export KUBECONFIG=$PWD/results/kc-inplace

kubectl apply -f manifests/sample-app/app.yaml
kubectl apply -f manifests/sample-app/prober.yaml

# 가용성 측정 시작 (터미널 별도)
scripts/collect-prober.sh app=prober results/probe-inplace.log &
scripts/api-probe.sh results/api-probe-inplace.log &
```

## 3.1 사전 점검

```bash
scripts/pre-upgrade-check.sh upgws-inplace 1.36
```

## 3.2 컨트롤 플레인 업그레이드

```bash
# AWS CLI
aws eks update-cluster-version --name upgws-inplace --kubernetes-version 1.36
aws eks describe-update --name upgws-inplace --update-id <id>   # 진행 상태
aws eks wait cluster-active --name upgws-inplace

# 또는 eksctl
eksctl upgrade cluster --name upgws-inplace --version 1.36 --approve
```

Terraform (`terraform-aws-modules/eks`)을 쓴다면 `kubernetes_version`(v21 이상, 이전 버전은 `cluster_version`) 값을 바꾸고 `terraform apply`를 실행합니다.

**동작 방식**

- EKS가 새 버전의 API 서버와 etcd 구성을 준비하고, 상태 점검을 통과하면 엔드포인트를 전환합니다.
- 상태 점검에 실패하면 **EKS가 자동으로 이전 상태로 되돌리고** 업데이트를 `Failed`로 표시합니다. 클러스터는 기존 버전 그대로 계속 동작합니다.
- 성공한 뒤에도 **7일 이내에는 N-1로 롤백할 수 있습니다** ([08 문서](08-failure-and-rollback.md)).

## 3.3 애드온 업그레이드

```bash
for a in vpc-cni kube-proxy coredns eks-pod-identity-agent; do
  V=$(aws eks describe-addon-versions --addon-name $a --kubernetes-version 1.36 \
       --query 'addons[0].addonVersions[?compatibilities[?defaultVersion==`true`]].addonVersion | [0]' --output text)
  aws eks update-addon --cluster-name upgws-inplace --addon-name $a --addon-version $V \
       --resolve-conflicts PRESERVE
done
```

- `--resolve-conflicts PRESERVE`: 사용자가 직접 바꾼 설정(예: CoreDNS ConfigMap)을 유지합니다. `OVERWRITE`를 쓰면 기본값으로 덮어씁니다.
- VPC CNI는 **한 번에 마이너 버전 1단계씩** 올리는 것을 권장합니다.
- kube-proxy는 kube-apiserver보다 높으면 안 되고, kubelet과는 ±3 마이너 버전까지 허용됩니다. EKS는 kube-proxy를 **클러스터 버전과 같게** 맞추라고 권장합니다.
- 실측: 1.35 클러스터에 1.37용 kube-proxy를 지정하면 `InvalidParameterException: Addon version specified is not supported`로 **API 단계에서 거부**됩니다. 클러스터에는 아무 영향이 없습니다.

## 3.4 Managed Node Group 롤링 업그레이드

```bash
aws eks update-nodegroup-version --cluster-name upgws-inplace --nodegroup-name mng-1-35
# 또는
eksctl upgrade nodegroup --cluster upgws-inplace --name mng-1-35 --kubernetes-version 1.36
```

MNG 업그레이드는 다음 4단계로 진행됩니다.

| 단계 | 동작 |
|---|---|
| Setup | 새 Launch Template 버전 생성, ASG가 새 버전을 쓰도록 변경 |
| Scale up | `maxUnavailable` 만큼 새 노드를 먼저 추가 (최대 AZ 수 × 2) |
| Upgrade | 기존 노드를 cordon → drain (**PDB 준수**, 노드당 15분 기준으로 재시도) → 종료 |
| Scale down | 원래 desired 크기로 축소 |

- `updateConfig.maxUnavailable` / `maxUnavailablePercentage`: 동시에 교체할 노드 수 (최대 100)
- `updateConfig.updateStrategy`: `DEFAULT`(새 노드 먼저 추가) / `MINIMAL`(추가 없이 교체, 용량·IP가 부족한 환경용)
- PDB 때문에 drain이 끝나지 않으면 **`PodEvictionFailure`로 업그레이드가 실패**합니다. `--force`를 쓰면 PDB를 무시하고 강제로 축출합니다.
- **실측(F1)**: 약 22분 동안 재시도한 뒤 기존 노드를 uncordon하고 새 노드를 제거해 **원래 상태로 자동 원복**했습니다. 업데이트는 32분 7초 만에 `Failed`가 되었고, 서비스 가용성은 100%였습니다 ([08 문서](08-failure-and-rollback.md)).

## 3.5 그 밖의 데이터 플레인

| 유형 | 업그레이드 방법 |
|---|---|
| 자체 관리 노드 (ASG) | Launch Template의 AMI를 바꾼 뒤 `aws autoscaling start-instance-refresh` 실행 |
| Fargate | Pod를 다시 시작(`kubectl rollout restart`)하면 새 버전 노드에서 실행됨 |
| Bottlerocket | AMI 교체, 또는 Bottlerocket Update Operator(brupop) 사용 |

## 3.6 실습 측정 결과

| 단계 | 소요 시간 | 서비스 가용성 |
|---|---|---|
| 컨트롤 플레인 1.35 → 1.36 | 5분 46초 | API 100%, 앱 100% |
| kube-proxy v1.35.3 → v1.36.0 (나머지 애드온은 이미 호환) | 32초 | 100% |
| MNG 롤링 (3대, maxUnavailable 1) | 15분 42초 | 100% |

![console](../results/screenshots/30-console-cp-upgrading.png)

자세한 내용은 [`results/RESULTS.md`](../results/RESULTS.md)를 참고하세요.
