# 8. 업그레이드 실패 시 운영 영향과 롤백

> 핵심: **컨트롤 플레인은 되돌릴 수 없습니다.** 롤백 전략은 "되돌리기"가 아니라
> "**문제 구성 요소만 이전 상태로 고정하고 앞으로 고치기(roll-forward)**" 또는 "**트래픽을 이전 클러스터로 되돌리기**"입니다.

## 8.1 단계별 실패 시나리오와 운영 영향

| # | 실패 지점 | 운영 환경에서 일어나는 일 | 서비스 영향 | 롤백/복구 방법 |
|---|---|---|---|---|
| 1 | 컨트롤 플레인 업그레이드 **진행 중 실패** (상태 점검 실패, IP 부족, IAM 역할 문제) | EKS가 자동으로 이전 버전 상태로 되돌리고 업데이트를 `Failed`로 표시. 클러스터는 **기존 버전으로 계속 동작** | 실행 중인 Pod 영향 없음. API 요청 일부 실패 가능 | `aws eks describe-update`로 `errors` 확인 → 원인(서브넷 IP, 역할, 보안그룹) 해결 → 재시도 |
| 2 | Upgrade Insights 검사 실패로 **업그레이드 거부** | 시작 자체가 안 됨 | 없음 | 사용 중단 API 등 원인 해결. 위험을 감수한다면 `--force` |
| 3 | 컨트롤 플레인 **업그레이드 후** 사용 중단 API 제거로 인한 오류 | `kubectl apply`, Helm, GitOps 동기화가 `no matches for kind` 오류로 실패. **이미 실행 중인 리소스는 계속 동작** | 신규 배포·변경 불가 | 매니페스트를 새 API 버전으로 수정해 재배포 (roll-forward). 다운그레이드 불가 |
| 4 | 웹훅/컨트롤러 비호환 (cert-manager, Kyverno, OPA 등) | Admission Webhook이 실패하면 Pod 생성이 거부될 수 있음 (`failurePolicy: Fail`인 경우) | 스케일 아웃, 재시작 불가 → **장애로 번질 수 있음** | 해당 컨트롤러를 호환 버전으로 업그레이드. 급하면 webhook `failurePolicy`를 `Ignore`로 바꾸거나 webhook을 임시 제거 |
| 5 | 애드온 업그레이드 실패 (`update-addon`이 `DEGRADED`) | 새 DaemonSet Pod가 CrashLoop. 기존 Pod는 롤링 중이라 일부 노드만 영향 | VPC CNI: 해당 노드의 **새 Pod IP 할당 실패**. CoreDNS: 이름 해석 지연 | `aws eks update-addon --addon-version <이전 버전>`으로 되돌림. 설정 충돌이면 `--resolve-conflicts` 조정 |
| 6 | MNG 업그레이드 중 **PDB로 drain 실패** (`PodEvictionFailure`) | 15분 drain 제한을 넘으면 업데이트 `Failed`. 이미 교체된 노드는 새 버전, 나머지는 이전 버전으로 **혼재** (skew 범위 안이라 정상 동작) | 대부분 없음 (PDB가 지켜졌기 때문) | PDB/replicas 조정 후 재시도. 또는 `--force` (PDB 무시) |
| 7 | 새 AMI/커널 문제로 노드가 `NotReady`, 앱 오류 | MNG: 새 노드가 Ready가 안 되면 업데이트 실패, 기존 노드 유지. 앱 레벨 문제면 새 노드에서만 오류 | 일부 Pod 오류 | **이전 버전 AMI로 새 노드 그룹 생성** → 워크로드 이동 (방식 B). Karpenter: AMI 값을 되돌려 Drift |
| 8 | Karpenter/Auto Mode Drift 중 용량 부족 (ICE, 할당량) | 새 노드를 못 띄우면 기존 노드는 **drain되지 않고 유지** (pre-spin 방식) | 없음 (교체가 멈출 뿐) | 인스턴스 유형 범위를 넓히거나 할당량 증설 |
| 9 | Auto Mode 노드 교체 중 PDB 차단 | `terminationGracePeriod`가 있으면 그 시간이 지난 뒤 강제 종료, 없으면 계속 대기 | PDB가 막는 동안은 없음 | PDB 조정, budget으로 시간대 제어 |
| 10 | 클러스터 Blue/Green 전환 후 Green에서 문제 | Green으로 간 트래픽 일부에서 오류 | 가중치만큼 영향 | **Route 53 가중치를 Blue 100으로 되돌림** (TTL 이후 완전 복구) |

## 8.2 롤백 가능성 요약

| 구성 요소 | 되돌리기 | 방법 |
|---|---|---|
| 컨트롤 플레인 | ❌ | 불가. 새 클러스터를 이전 버전으로 만들어 이전(Blue/Green)하는 것만 가능 |
| EKS 애드온 | ✅ (조건부) | `update-addon`으로 이전 버전 지정. 단, **현재 K8s 버전과 호환되는 버전만** 가능 |
| MNG | ✅ (간접) | MNG 자체 다운그레이드는 지원 안 함 → 이전 AMI 버전(`--release-version`)으로 **새 노드 그룹을 만들어** 이동 |
| 자체 관리 노드 | ✅ | Launch Template 이전 버전으로 Instance Refresh (`--preferences` 의 rollback 기능 포함) |
| Karpenter 노드 | ✅ | `amiSelectorTerms`를 이전 값으로 → Drift |
| Auto Mode 노드 | ❌ | AMI를 AWS가 관리. 컨트롤 플레인 버전에 맞춰 교체됨 |
| 클러스터 B/G | ✅ (가장 쉬움) | DNS/LB 가중치 되돌림 |

## 8.3 롤백 런북 (인플레이스 업그레이드)

```
[T-1일]  ① 사전 점검 스크립트 결과 첨부
         ② Velero 백업, GitOps 저장소 태그
         ③ 롤백 판단 기준 합의 (예: 5xx > 1% 가 5분 지속, p99 지연 2배)
[T 0 ]   ④ 컨트롤 플레인 업그레이드
           └ 실패 → describe-update 로 원인 확인 → 해결 후 재시도 (서비스 영향 없음)
         ⑤ 사용 중단 API / 웹훅 / 컨트롤러 점검 (kubectl, helm, argocd sync)
           └ 실패 → 매니페스트/컨트롤러 roll-forward (되돌릴 수 없음)
         ⑥ 애드온 업그레이드 (vpc-cni → kube-proxy → coredns 순서, 하나씩)
           └ 실패 → update-addon 으로 이전 버전 복구
         ⑦ 노드 업그레이드 (카나리 노드 그룹 1개 먼저)
           └ 실패 → 이전 AMI 노드 그룹으로 복귀 (uncordon Blue / 새 노드그룹)
[T+1일]  ⑧ 모니터링, 이전 노드 그룹 정리
```

## 8.4 실습: 실패 재현

`results/RESULTS.md`의 "실패 시나리오" 항목에서 실제 계정으로 재현한 결과를 확인할 수 있습니다.

- **시나리오 F1**: `maxUnavailable: 0`인 PDB가 있는 상태로 MNG 업그레이드 → `PodEvictionFailure`
- **시나리오 F2**: 애드온을 호환되지 않는 버전으로 지정 → API 단계에서 거부되는지 확인
- **시나리오 F3**: 컨트롤 플레인 다운그레이드 시도 → 거부되는지 확인
