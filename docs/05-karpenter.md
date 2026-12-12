# 5. [방식 C] Karpenter Drift 기반 노드 업그레이드

Karpenter는 `EC2NodeClass`에 지정된 AMI와 실제 노드의 AMI가 다르면 **Drift**로 판단하고,
NodePool의 **disruption budget**에 따라 노드를 차례로 교체합니다.

## 5.1 설치

```bash
export KUBECONFIG=$PWD/results/kc-inplace
scripts/install-karpenter.sh upgws-inplace 1.15.4

# AMI를 현재 버전(1.35용)으로 고정
export AMI_VERSION=$(aws ssm get-parameter \
  --name /aws/service/eks/optimized-ami/1.35/amazon-linux-2023/x86_64/standard/recommended/image_id \
  --query Parameter.Value --output text | xargs -I{} aws ec2 describe-images --image-ids {} \
  --query 'Images[0].Name' --output text | sed -E 's/.*-(v[0-9]+)$/\1/')
envsubst < manifests/karpenter/nodepool.yaml | kubectl apply -f -
kubectl apply -f manifests/sample-app/app-karpenter.yaml
```

## 5.2 AMI 선택 전략

| `amiSelectorTerms` | 동작 | 권장 환경 |
|---|---|---|
| `alias: al2023@latest` | 컨트롤 플레인 버전에 맞는 최신 AMI를 자동 선택. **컨트롤 플레인 업그레이드 직후, 그리고 새 AMI가 나올 때마다 자동으로 Drift 발생** | 개발/테스트 |
| `alias: al2023@v20261210` | 날짜 버전 고정. 새 AMI가 나와도 Drift가 없지만, **컨트롤 플레인 업그레이드 시에는 Drift 발생** | 운영 (CP 업그레이드와 노드 교체를 함께 진행해도 될 때) |
| `id: ami-xxxx` | AMI ID 고정. **값을 바꿀 때만** Drift 발생 | **운영 (교체 시점을 완전히 제어할 때)** |
| `tags:` / `name:` | 직접 빌드한 AMI 등 | 커스텀 AMI |

> **실측 결과 (중요)**: `al2023@v20261210`처럼 버전을 고정해도, alias는 **현재 컨트롤 플레인 버전**의 AMI(`...-1.36-v20261210`)로 해석됩니다.
> 그래서 **컨트롤 플레인을 업그레이드하면 Drift가 자동으로 발생합니다**. 이번 실습에서는 컨트롤 플레인 업그레이드가 끝나고 약 3분 44초 뒤에 노드 교체가 시작됐습니다.
> 컨트롤 플레인 업그레이드와 노드 교체 시점을 **분리**하려면 `amiSelectorTerms`에 `id: ami-xxxx`(1.35 AMI)처럼 **AMI ID로 고정**하고, 원하는 시점에 1.36 AMI ID로 바꾸세요.

## 5.3 업그레이드 절차

```bash
# (alias 버전 고정인 경우) 컨트롤 플레인만 업그레이드하면 자동으로 Drift
scripts/upgrade-cp.sh upgws-inplace 1.36

# (AMI ID 고정인 경우) 컨트롤 플레인 업그레이드 후, 원하는 시점에 1.36 AMI ID로 변경 → Drift
aws ssm get-parameter --name /aws/service/eks/optimized-ami/1.36/amazon-linux-2023/x86_64/standard/recommended/image_id \
  --query Parameter.Value --output text
kubectl edit ec2nodeclass default      # amiSelectorTerms[0].id 변경

# 3) 진행 관찰
kubectl get nodeclaims -w
kubectl get nodes -l role=karpenter -L karpenter.sh/nodepool \
  -o custom-columns=NAME:.metadata.name,VER:.status.nodeInfo.kubeletVersion
```

Drift로 교체할 때 Karpenter는 **새 노드를 먼저 띄우고(pre-spin)**, 그 노드에 Pod를 옮길 수 있게 된 다음에 기존 노드를 drain합니다.

## 5.4 Disruption 제어

```yaml
disruption:
  budgets:
    - nodes: "1"            # Drift는 한 번에 1대씩
      reasons: [Drifted]
    - nodes: "0"            # 평일 업무시간(KST 09~18시)에는 중단 금지
      schedule: "0 0 * * mon-fri"
      duration: 9h
template:
  spec:
    terminationGracePeriod: 1h   # PDB 때문에 drain이 막혀도 1시간 뒤에는 강제 종료
```

## 5.5 롤백

- 노드만 되돌릴 때: `amiSelectorTerms`를 이전 AMI(**1.35 AMI ID**)로 바꾸면 Drift로 이전 AMI 노드로 교체됩니다.
  alias를 쓰면 컨트롤 플레인 버전(1.36)으로 해석되므로, 1.35 노드로 되돌리려면 **반드시 `id:`로 지정**해야 합니다.
- 컨트롤 플레인까지 되돌릴 때: 노드를 먼저 1.35로 되돌린 다음(skew 정책상 노드가 CP보다 높으면 안 됨) `update-cluster-version --kubernetes-version 1.35`를 실행합니다.

## 5.6 실습 측정 결과

| 단계 | 소요 시간 | 가용성 |
|---|---|---|
| CP 업그레이드 완료 → 첫 Drift 교체 시작 (alias 버전 고정) | 3분 44초 | - |
| Drift 교체 (4대, budget `nodes: 1`) | 3분 40초 | 100% |
| 롤백: EC2NodeClass를 1.35 AMI ID로 → 4대 교체 | 5분 11초 | 100% |

- `id:`로 지정하면 `amiFamily`가 필수입니다. 빠뜨리면 `must specify amiFamily if amiSelectorTerms does not contain an alias` 오류가 납니다 (`manifests/karpenter/nodeclass-rollback-1.35.yaml` 참고).

![drift](../results/screenshots/40-karpenter-drift-events.png)
