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
| `alias: al2023@v20261201` | 특정 AMI 버전으로 고정. 값을 바꿀 때만 Drift 발생 | **운영 (권장)** |
| `id: ami-xxxx` / `tags:` | 직접 빌드한 AMI 등 | 커스텀 AMI |

> `@vYYYYMMDD` 형식으로 고정하면 Karpenter는 **현재 컨트롤 플레인 버전**에 해당하는 그 날짜의 AMI를 고릅니다.
> 따라서 컨트롤 플레인을 1.36으로 올린 뒤에는, 1.36용 AMI가 존재하는 날짜로 값을 바꿔야 노드가 교체됩니다.

## 5.3 업그레이드 절차

```bash
# 1) 컨트롤 플레인 업그레이드 (03 문서)
# 2) NodeClass AMI 값을 1.36용 버전으로 변경 → Drift 발생
export AMI_VERSION=<1.36용 버전>
envsubst < manifests/karpenter/nodepool.yaml | kubectl apply -f -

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

AMI 값을 이전 버전으로 되돌리면 Drift가 다시 발생해 이전 AMI 노드로 교체됩니다.
단, 노드 버전이 컨트롤 플레인보다 높아지면 안 되고, 컨트롤 플레인 자체는 되돌릴 수 없습니다.
