# 6. [방식 D] EKS Auto Mode 업그레이드

## 6.1 EKS Auto Mode란?

EKS Auto Mode는 **컴퓨팅(노드), 네트워킹, 스토리지, 로드밸런싱까지 AWS가 관리**하는 EKS 운영 방식입니다.
내부적으로 Karpenter 기반 오토스케일러가 동작하며, 아래 구성 요소가 **클러스터에 Pod/애드온으로 설치되지 않고 서비스 기능으로 제공**됩니다.

| 기존 클러스터에서 사용자가 관리하던 것 | Auto Mode |
|---|---|
| Karpenter / Cluster Autoscaler | 내장 (NodePool, NodeClass `eks.amazonaws.com/v1`) |
| VPC CNI, kube-proxy, CoreDNS | 내장 (노드 위 시스템 프로세스) |
| EBS CSI Driver | 내장 (`ebs.csi.eks.amazonaws.com` 프로비저너) |
| AWS Load Balancer Controller | 내장 (`eks.amazonaws.com/alb` IngressClass, NLB 서비스) |
| 노드 AMI 선택·패치 | AWS 관리 (Bottlerocket 기반, SSH/SSM 접속 불가) |
| Pod Identity Agent, 노드 모니터링 에이전트 | 내장 |

## 6.2 Auto Mode 업그레이드 동작 방식

```
사용자: aws eks update-cluster-version --kubernetes-version 1.36
        │
        ▼
① 컨트롤 플레인 업그레이드 (일반 클러스터와 동일, 한 단계씩)
        │  완료 즉시
        ▼
② Auto Mode가 기존 노드를 "Drifted"로 표시
        │
        ▼
③ NodePool disruption budget + PDB 범위 안에서 노드를 점진적으로 교체
   (새 노드를 먼저 띄우고 → 기존 노드 drain → 종료)
        │
        ▼
④ 내장 컴포넌트(CNI, kube-proxy, CoreDNS, CSI, LB)는 새 노드 AMI에 포함되어 함께 업그레이드
```

**사용자가 할 일**

- 컨트롤 플레인 업그레이드 실행 (자동으로 시작되지 않음)
- 사용 중단 API 점검 (Upgrade Insights)
- 직접 설치한 애드온·컨트롤러 (예: ArgoCD, cert-manager, metrics-server 등 EKS 애드온) 업그레이드
- 워크로드의 PDB, replicas, `terminationGracePeriod` 설계

**AWS가 하는 일**

- 노드 AMI 선택과 교체 (Drift)
- 핵심 애드온 버전 관리
- 노드 최대 수명(21일) 강제 → 보안 패치 자동 적용

## 6.3 교체 속도와 시간대 제어

| 제어 수단 | 효과 | 주의 |
|---|---|---|
| NodePool `disruption.budgets` | 동시에 교체할 노드 수, 시간대 제한 | 기본 제공 NodePool(`general-purpose`, `system`)은 **10% 고정, 변경 불가** → 직접 만든 NodePool에서만 설정 가능 |
| PDB | Pod 축출을 지연 | 최대 `terminationGracePeriod`까지만 (기본 **24시간**). 그 후에는 남은 Pod를 삭제 |
| `expireAfter` | 노드 교체 주기 | 만료로 인한 교체에는 budget이 적용되지 않음 |
| 최대 노드 수명 21일 | 무조건 교체 | budget과 PDB를 기다리지 않음 |
| `karpenter.sh/do-not-disrupt` (Pod) | 노드 교체 지연 | `terminationGracePeriod`까지만 |

```yaml
# manifests/auto-mode/nodepool.yaml (발췌)
spec:
  template:
    spec:
      expireAfter: 336h
      terminationGracePeriod: 1h
  disruption:
    budgets:
      - nodes: "1"
        reasons: [Drifted]
      - nodes: "0"                    # 업무시간(KST 09~18시) 교체 금지
        schedule: "0 0 * * mon-fri"   # UTC 기준
        duration: 9h
```

## 6.4 실습

```bash
# 클러스터 생성 (Auto Mode)
eksctl create cluster -f cluster/auto-mode-cluster.yaml --kubeconfig results/kc-auto
export KUBECONFIG=$PWD/results/kc-auto

# 사용자 정의 NodePool / NodeClass
export NODE_ROLE_NAME=$(aws eks describe-cluster --name upgws-auto \
  --query cluster.computeConfig.nodeRoleArn --output text | cut -d/ -f2)
export CLUSTER_SG=$(aws eks describe-cluster --name upgws-auto \
  --query cluster.resourcesVpcConfig.clusterSecurityGroupId --output text)
envsubst < manifests/auto-mode/nodepool.yaml | kubectl apply -f -

# 샘플 앱 + 프로버
kubectl apply -f manifests/sample-app/app-auto.yaml -f manifests/sample-app/prober.yaml
scripts/collect-prober.sh app=prober results/probe/auto-web.log &
scripts/watch-nodes.sh karpenter.sh/nodepool results/probe/auto-nodes.log &

# 업그레이드: 컨트롤 플레인만 올리면 됨
scripts/timeit.sh cp-upgrade-auto-1.36 scripts/upgrade-cp.sh upgws-auto 1.36

# 노드 교체 관찰
kubectl get nodeclaims -w
kubectl get events -A --field-selector involvedObject.kind=NodeClaim --sort-by=.firstTimestamp
```

## 6.5 Auto Mode 롤백

Auto Mode 클러스터도 업그레이드 후 **7일 이내 N-1 롤백**이 가능하며, **노드 롤백을 EKS가 자동으로 먼저 수행**합니다.

```bash
aws eks update-cluster-version --name upgws-auto --kubernetes-version 1.35 \
  --rollback-config timeoutMinutes=180
```

| 단계 | 클러스터 상태 | 내용 |
|---|---|---|
| 노드 롤백 | `ACTIVE` | 노드를 1.35 AMI로 Drift 교체 (budget, PDB 준수). 컨트롤 플레인은 1.36으로 정상 서비스 |
| 컨트롤 플레인 롤백 | `UPDATING` | API 서버를 1.35로 되돌림 |
| 완료 | `ACTIVE` | 전체 1.35 |

- 노드 롤백 단계에서는 `aws eks cancel-update`로 **취소할 수 있습니다**. 취소하면 노드는 다시 현재 버전으로 Drift됩니다.
- `rollbackConfig.timeoutMinutes`의 기본값은 720분이고, 120분~10080분 사이로 정할 수 있습니다. 시간이 초과되면 노드는 현재 버전으로 돌아가고 업데이트는 `Failed`가 됩니다. 컨트롤 플레인은 그대로입니다.
- `--force`를 써도 NodePool budget, PDB, do-not-disrupt는 **우회되지 않습니다**.
- 드리프트 budget이 `nodes: "0"`이거나 노드에 do-not-disrupt가 붙어 있으면 `ERROR` 인사이트로 롤백이 차단됩니다.

## 6.6 기존 클러스터를 Auto Mode로 전환

```bash
aws eks update-cluster-config --name <cluster> \
  --compute-config enabled=true,nodeRoleArn=<node-role-arn>,nodePools=general-purpose,system \
  --kubernetes-network-config '{"elasticLoadBalancing":{"enabled":true}}' \
  --storage-config '{"blockStorage":{"enabled":true}}'
```

- 클러스터 IAM 역할에 `AmazonEKSComputePolicy`, `AmazonEKSBlockStoragePolicy`, `AmazonEKSLoadBalancingPolicy`, `AmazonEKSNetworkingPolicy`를 추가하고, 신뢰 정책에 `sts:TagSession`을 허용해야 합니다.
- 노드 역할에는 `AmazonEKSWorkerNodeMinimalPolicy`, `AmazonEC2ContainerRegistryPullOnly`가 필요합니다.
- 기존 MNG/Karpenter 노드를 cordon하고 drain하면 워크로드가 Auto Mode 노드로 옮겨갑니다. 특정 워크로드만 옮기려면 `nodeSelector: eks.amazonaws.com/compute-type: auto`를 지정합니다.
- EBS 볼륨: 기존 `ebs.csi.aws.com`으로 만든 PV는 Auto Mode 노드에 붙지 않습니다. 새 StorageClass(`ebs.csi.eks.amazonaws.com`)로 마이그레이션해야 합니다.
- Auto Mode 노드에만 남게 되면 기존 VPC CNI, kube-proxy, CoreDNS 애드온은 필요 없습니다. 단, 다른 노드 유형이 섞여 있는 동안에는 유지해야 합니다.

## 6.7 실습 측정 결과

**업그레이드 (1.35 → 1.36)**

| 단계 | 소요 시간 | 가용성 |
|---|---|---|
| 컨트롤 플레인 업그레이드 | 11분 46초 | 앱 100%, API 99.58% (1초 실패 1건) |
| CP 완료 → 첫 노드 Drift | 28초 | - |
| 노드 자동 교체 (app 4대 + system 1대) | 5분 12초 | 100% |
| **전체 (사용자 명령 1개)** | **17분 26초** | 100% |

**롤백 (1.36 → 1.35)**

| 단계 | 소요 시간 | 클러스터 상태 |
|---|---|---|
| 롤백 준비 인사이트 점검 | 3분 21초 | ACTIVE |
| 노드 자동 롤백 (4대) | 3분 17초 | ACTIVE |
| 컨트롤 플레인 롤백 | 6분 32초 | UPDATING |
| **전체 (사용자 명령 1개)** | **14분 34초** | 앱·API 가용성 100% |

- 롤백 준비 인사이트: 9개 항목 중 WARNING 2개(NodePool disruption budget, kubelet 버전)이고 차단 항목은 없었습니다. kubelet 항목에는 "Auto Mode 노드는 EKS가 자동으로 롤백한다"는 안내가 나옵니다.

![events](../results/screenshots/50-auto-drift-events.png)
![rollback](../results/screenshots/61-console-auto-rollback.png)
