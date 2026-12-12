# 1. EKS 버전 업그레이드 기본 개념

## 1.1 EKS 버전 지원 정책

| 구분 | 기간 | 컨트롤 플레인 비용 |
|---|---|---|
| 표준 지원 (Standard Support) | 출시 후 **14개월** | $0.10 / 시간 |
| 연장 지원 (Extended Support) | 표준 지원 종료 후 **12개월** | $0.60 / 시간 |

- 연장 지원까지 끝나면 EKS가 **컨트롤 플레인을 강제로 자동 업그레이드**합니다. 이때 노드와 애드온은 업그레이드되지 않으므로, 버전 차이(skew)로 장애가 날 수 있습니다.
- 클러스터의 **업그레이드 정책(`upgradePolicy.supportType`)**을 `STANDARD`로 바꾸면, 표준 지원이 끝나는 시점에 자동 업그레이드됩니다(연장 지원 비용 없음).

```bash
# 지원 버전과 상태 확인
aws eks describe-cluster-versions \
  --query 'clusterVersions[].[clusterVersion,status,endOfStandardSupportDate,endOfExtendedSupportDate]' \
  --output table

# 업그레이드 정책 변경 (연장 지원 미사용)
aws eks update-cluster-config --name <cluster> --upgrade-policy supportType=STANDARD
```

## 1.2 업그레이드 구성 요소와 순서

```
① 사전 점검 (Upgrade Insights, 사용 중단 API, 애드온 호환성, PDB, IP 여유)
      │
② 컨트롤 플레인 업그레이드  (한 번에 마이너 버전 1단계씩: 1.35 → 1.36)
      │
③ 애드온 업그레이드  (VPC CNI, CoreDNS, kube-proxy, EBS CSI, Pod Identity Agent …)
      │
④ 데이터 플레인 업그레이드 (MNG / 자체 관리 노드 / Karpenter / Fargate / Auto Mode)
      │
⑤ 서드파티 컨트롤러·애플리케이션 검증 (Ingress, cert-manager, ArgoCD, 모니터링 …)
```

| 구성 요소 | 누가 업그레이드? | 롤백 가능? |
|---|---|---|
| 컨트롤 플레인 | 사용자가 실행, AWS가 수행 | **업그레이드 후 7일 이내 N-1로 1회 롤백 가능** (처음 만들 때부터 그 버전인 클러스터는 불가) |
| EKS 관리형 애드온 | 사용자 (Auto Mode는 내장 컴포넌트를 AWS가 관리) | 이전 애드온 버전으로 되돌리기 가능 (해당 K8s 버전과 호환되는 경우) |
| Managed Node Group | 사용자가 실행, AWS가 롤링 교체 | `update-nodegroup-version --kubernetes-version <N-1>`로 되돌릴 수 있음 (컨트롤 플레인을 롤백하기 **전에** 먼저) |
| Karpenter 노드 | NodeClass AMI를 바꾸면 Drift로 자동 교체 | AMI를 이전 값으로 고정하면 다시 Drift 교체 |
| Auto Mode 노드 | **AWS가 자동 교체** (컨트롤 플레인 업그레이드 후) | 컨트롤 플레인을 롤백하면 **노드를 자동으로 먼저 롤백** |

### 컨트롤 플레인 롤백 (N → N-1)

예전에는 컨트롤 플레인을 되돌릴 수 없었지만, 지금 EKS는 **인플레이스 업그레이드 후 7일 이내에 바로 이전 마이너 버전으로 롤백**할 수 있습니다.
명령은 업그레이드와 같은 `update-cluster-version`이고, 버전만 N-1로 지정합니다. 이때 업데이트 유형은 `VersionRollback`이 됩니다.

- 되돌려지는 것: API 서버와 컨트롤 플레인 구성 요소, 플랫폼 버전, (Auto Mode인 경우) 노드
- 그대로 남는 것: etcd 데이터, 워크로드, PV, **EKS 애드온, MNG, 자체 관리 노드** (이들은 사용자가 먼저 되돌려야 함)
- 조건: 7일 이내, 1단계만, 클러스터가 `ACTIVE` 상태. `ROLLBACK_READINESS` 인사이트에 `ERROR`/`UNKNOWN`이 있으면 차단되고, `--force`로 우회할 수 있음
- 자세한 내용과 실측 결과는 [8. 실패 시 운영 영향과 롤백](08-failure-and-rollback.md)을 참고하세요.

## 1.3 버전 차이(Version Skew) 정책

- `kubelet`은 `kube-apiserver`보다 **최대 3단계 낮은 마이너 버전**까지 허용됩니다(K8s 1.28 이상). 예를 들어 컨트롤 플레인이 1.36이면 노드는 1.33~1.36이면 됩니다.
- 노드가 컨트롤 플레인보다 **높은 버전이면 안 됩니다**. 그래서 순서가 항상 컨트롤 플레인 → 노드입니다.
- 컨트롤 플레인은 1단계씩만 올릴 수 있습니다. 1.33 → 1.36이면 1.34, 1.35, 1.36으로 **세 번** 업그레이드해야 합니다.
  여러 단계를 한 번에 건너뛰려면 **클러스터 Blue/Green**을 써야 합니다.

## 1.4 업그레이드가 운영 환경에 미치는 영향 (요약)

| 단계 | 영향 | 비고 |
|---|---|---|
| 컨트롤 플레인 | API 서버가 롤링으로 교체되면서 **watch 연결이 끊겼다가 다시 연결됨** (실측: 업그레이드 완료 직후 컨트롤러들의 watch가 일제히 재연결됨). 실행 중인 Pod는 **영향 없음** | 컨트롤러·오퍼레이터가 재시도하도록 구성되어 있어야 함 |
| 애드온 (VPC CNI) | aws-node DaemonSet 롤링. 이미 실행 중인 Pod의 네트워크는 유지됨 | 새 Pod의 IP 할당이 잠깐 지연될 수 있음 |
| 애드온 (CoreDNS) | CoreDNS Pod 롤링 | replicas가 2개 이상이고 PDB가 있으면 영향이 거의 없음 |
| 애드온 (kube-proxy) | 노드별 iptables 규칙 재동기화 | 영향 미미 |
| 노드 교체 | 노드마다 cordon → drain → 종료. **모든 Pod가 재시작됨** | PDB, replicas, preStop, readinessProbe 설정이 무중단을 좌우함 |

> 이 저장소의 `results/RESULTS.md`에 실제 계정에서 측정한 **소요 시간과 가용성(프로브 실패율)**이 정리되어 있습니다.

## 1.5 업그레이드 방식 한눈에 보기

| # | 방식 | 대상 | 문서 |
|---|---|---|---|
| A | 인플레이스 (In-place) | 컨트롤 플레인 + 애드온 + MNG 롤링 | [03](03-inplace-upgrade.md) |
| B | 노드 그룹 Blue/Green | 같은 클러스터 안에서 새 노드 그룹으로 이동 | [04](04-nodegroup-blue-green.md) |
| C | Karpenter Drift | Karpenter가 AMI 변경을 감지해 노드 자동 교체 | [05](05-karpenter.md) |
| D | **EKS Auto Mode** | 컨트롤 플레인만 올리면 노드와 핵심 애드온은 AWS가 자동 처리 | [06](06-auto-mode.md) |
| E | 클러스터 Blue/Green | 새 버전 클러스터를 따로 만들고 트래픽을 전환 | [07](07-cluster-blue-green.md) |
