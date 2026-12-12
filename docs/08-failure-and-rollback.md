# 8. 업그레이드 실패 시 운영 영향과 롤백

> 핵심: EKS는 이제 **인플레이스 업그레이드 후 7일 이내에 컨트롤 플레인을 N-1로 롤백**할 수 있습니다.
> 다만 롤백되는 것은 컨트롤 플레인(그리고 Auto Mode 노드)뿐이고, **애드온·MNG·자체 관리 노드는 사용자가 먼저 되돌려야** 합니다.
> 7일이 지났거나 두 단계 이상 되돌려야 한다면, 남은 선택지는 "앞으로 고치기(roll-forward)"와 "이전 클러스터로 트래픽 되돌리기(클러스터 B/G)"입니다.

## 8.1 실습에서 재현한 실패 시나리오 (실측)

| # | 시나리오 | 실제 동작 | 서비스 영향 | 화면 |
|---|---|---|---|---|
| F1 | PDB `minAvailable=4` / replicas 4 (허용 중단 0)인 상태로 **MNG 업그레이드** | 새 1.36 노드 3대를 추가하고 기존 노드를 cordon → **약 22분 동안 축출 재시도** → **기존 노드 uncordon, 새 노드 제거(자동 원복)** → 32분 7초 만에 `Failed` (`PodEvictionFailure: Reached max retries while trying to evict pods`). 노드 그룹은 **1.35 상태 그대로 ACTIVE** | **없음** (가용성 100%, 실패 0 / 요청 7,720) | `results/screenshots/22-f1-pdb-blocked.png` |
| F2 | 1.35 클러스터에 1.37용 kube-proxy 지정 | `InvalidParameterException: Addon version specified is not supported`로 **API 단계에서 거부** | 없음 | `21-fail-addon-incompatible.png` |
| F3 | 처음부터 1.35로 만든 클러스터를 1.34로 다운그레이드 시도 | `Cluster is not eligible for rollback ... Only single rollback from N to N-1 is allowed`로 거부 | 없음 | `20-fail-downgrade.png` |
| F4 | 마이그레이션 중 hostPath PV 백업 | Velero 백업은 `Completed`, **경고 1건만 남기고 PV 데이터는 건너뜀** → 복원된 PV가 비어 있음 | **데이터 누락** (조용한 실패) | `74-migration-hostpath-warning.png` |

> F1에서 알 수 있는 점: MNG 업그레이드가 PDB 때문에 실패해도 **노드 그룹이 원래 상태로 돌아가서** 서비스는 안전합니다.
> 하지만 업그레이드가 **30분 넘게 지연**되고, 그동안 서지 노드 비용이 듭니다. 사전 점검에서 `ALLOWED DISRUPTIONS = 0`인 PDB를 반드시 찾아내세요.

## 8.2 단계별 실패 시나리오와 운영 영향

| # | 실패 지점 | 운영 환경에서 일어나는 일 | 서비스 영향 | 복구 / 롤백 |
|---|---|---|---|---|
| 1 | 컨트롤 플레인 업그레이드 **진행 중** 실패 (상태 점검 실패, 서브넷 IP 부족, IAM 역할·보안그룹 문제) | EKS가 인프라 배포를 되돌리고 업데이트를 `Failed`로 표시. **기존 버전으로 계속 동작** | 실행 중인 Pod 영향 없음 | `describe-update`의 `errors` 확인 → 원인 해결 → 재시도 |
| 2 | 컨트롤 플레인 업그레이드 **후** 사용 중단 API로 인한 오류 | `kubectl apply`, Helm, GitOps 동기화가 `no matches for kind`로 실패. **이미 실행 중인 리소스는 계속 동작** | 신규 배포·변경 불가 | 매니페스트 수정(roll-forward), 또는 **7일 이내 N-1 롤백** |
| 3 | 웹훅·컨트롤러 비호환 (cert-manager, Kyverno, OPA 등) | `failurePolicy: Fail`인 웹훅이 실패하면 Pod 생성이 거부됨 | 스케일 아웃·재시작 불가 → **장애로 번질 수 있음** | 컨트롤러 업그레이드. 급하면 webhook `failurePolicy: Ignore` 또는 임시 제거. 필요하면 롤백 |
| 4 | 컨트롤 플레인 전환 직후 watch 끊김 | 컨트롤러들의 watch가 일제히 끊겼다가 재연결됨 (실측: Karpenter 로그의 `very short watch`) | 재시도 로직이 없는 자체 컨트롤러는 이벤트를 놓칠 수 있음 | client-go 기반 표준 재연결 사용 |
| 5 | 애드온 업그레이드 실패 (`DEGRADED`) | 새 DaemonSet Pod가 CrashLoop. 롤링 중이라 일부 노드만 영향 | VPC CNI: **새 Pod IP 할당 실패**. CoreDNS: 이름 해석 지연 | `update-addon --addon-version <이전 버전>` |
| 6 | MNG drain이 PDB로 막힘 | **실측 F1**: 재시도 후 자동 원복, `PodEvictionFailure` | 없음 | PDB/replicas 조정 후 재시도. 또는 `--force` (PDB 무시, **서비스 영향 감수**) |
| 7 | 새 AMI·커널 문제로 노드 `NotReady`, 앱 오류 | MNG: 새 노드가 Ready가 되지 않으면 업데이트 실패, 기존 노드 유지 | 새 노드에 올라간 Pod만 오류 | MNG `update-nodegroup-version --kubernetes-version 1.35` (또는 `--release-version` 이전 AMI). Karpenter: AMI ID 되돌림 |
| 8 | Karpenter / Auto Mode Drift 중 용량 부족 | 새 노드를 못 띄우면 기존 노드는 **drain되지 않고 유지** (새 노드를 먼저 띄우는 방식) | 없음 (교체가 멈출 뿐) | 인스턴스 유형 범위 확대, 할당량 증설 |
| 9 | Auto Mode 노드 교체 중 PDB 차단 | `terminationGracePeriod`(기본 24시간)까지 대기한 뒤 남은 Pod 삭제 | 대기 중에는 없음. 시간이 끝나면 강제 종료 | PDB 조정, budget으로 시간대 제어 |
| 10 | 클러스터 B/G 전환 후 Green에서 문제 | 가중치만큼 트래픽이 오류를 받음 | 일부 | **Route 53 가중치를 Blue 100으로 되돌림** (실측: 변경 반영 약 30초) |

## 8.3 롤백 기능 정리 (EKS 버전 롤백)

| 항목 | 내용 |
|---|---|
| 명령 | `aws eks update-cluster-version --name <c> --kubernetes-version <N-1>` (업데이트 유형 `VersionRollback`) |
| 가능 조건 | 인플레이스 업그레이드 후 **7일 이내**, **1단계만**, 클러스터 `ACTIVE`, 다른 업데이트가 진행 중이지 않을 것 |
| 불가 조건 | 처음 만들 때부터 그 버전인 클러스터, 7일 경과, 이미 더 올린 경우, 연장 지원 종료로 자동 업그레이드된 경우 |
| 되돌려지는 것 | API 서버·컨트롤 플레인 구성 요소, 플랫폼 버전, **Auto Mode 노드** |
| 되돌려지지 않는 것 | etcd 데이터, 워크로드, PV, **EKS 애드온, MNG, 자체 관리·하이브리드 노드, Fargate** |
| 사전 점검 | `ROLLBACK_READINESS` 인사이트. `ERROR`/`UNKNOWN`이면 차단되고, `--force`로 우회 가능 (7일·1단계 조건은 우회 불가) |
| Auto Mode | 노드를 먼저 자동 롤백 → 컨트롤 플레인 롤백. 노드 롤백 중에는 `cancel-update`로 취소 가능, `--rollback-config timeoutMinutes=`(120~10080, 기본 720) |
| 연장 지원 | 연장 지원 버전으로 롤백하려면 업그레이드 정책이 `EXTENDED`여야 함 (비용 재발생) |

### 롤백 순서 (일반 클러스터)

```
① ROLLBACK_READINESS 인사이트 확인
     aws eks list-insights --cluster-name <c> --filter '{"categories":["ROLLBACK_READINESS"]}'
② 노드를 먼저 N-1로 (노드가 컨트롤 플레인보다 높으면 skew 위반)
     MNG       : aws eks update-nodegroup-version --cluster-name <c> --nodegroup-name <ng> --kubernetes-version 1.35
     Karpenter : EC2NodeClass amiSelectorTerms 를 1.35 AMI ID 로 (alias는 CP 버전으로 해석되므로 id 사용)
     자체 관리 : Launch Template 이전 버전 + Instance Refresh
③ N-1과 호환되지 않는 애드온 다운그레이드 (예: kube-proxy v1.36 → v1.35)
④ 컨트롤 플레인 롤백
     aws eks update-cluster-version --name <c> --kubernetes-version 1.35
⑤ 검증 (애드온 상태, 컨트롤러, 앱)
```

### 실측 결과 (1.36 → 1.35)

| 단계 | Auto Mode (`upgws-auto`) | 일반 클러스터 (`upgws-inplace`) |
|---|---|---|
| 롤백 준비 인사이트 | 자동 3분 21초 (WARNING 2, 차단 없음) | 노드를 되돌리기 전 **ERROR 3** (kubelet, kube-proxy, 애드온 버전) → 되돌린 후 모두 PASSING |
| 노드 롤백 | **자동** 3분 17초 (4대) | MNG `mng-1-35` 13분 21초 (3대) · `ng-green-1-36` 9분 47초 (2대) · Karpenter 5분 11초 (4대), 동시 진행 |
| 애드온 | 작업 없음 | kube-proxy v1.36.0 → v1.35.3: 42초 |
| 컨트롤 플레인 롤백 | 6분 32초 | 6분 55초 |
| 전체 | **14분 34초 (명령 1개)** | 작업 시간 합계 20분 16초 (명령 5개 이상) |
| API·서비스 가용성 | 100% | 100% |
| 롤백 후 상태 | 1.35 / eks.29 | 1.35 / eks.29 (플랫폼 버전도 원래대로) |

- 인사이트 결과가 오래된 상태(ERROR)였는데도 롤백 요청은 받아들여졌습니다. EKS가 롤백을 시작하면서 인사이트를 다시 계산했고, 노드와 kube-proxy를 이미 되돌린 상태라 통과한 것으로 보입니다.
- Karpenter 노드를 1.35로 되돌리려면 `alias`가 아니라 **AMI ID**로 지정해야 합니다(alias는 CP 버전으로 해석됨). 이때 `amiFamily`가 필수입니다.

![auto rollback](../results/screenshots/61-console-auto-rollback.png)
![inplace rollback](../results/screenshots/66-console-inplace-rollback.png)

## 8.4 롤백 판단 기준과 런북 (예시)

```
[T-1일]  ① 사전 점검 결과 첨부 (pre-upgrade-check.sh)
         ② Velero 백업, GitOps 저장소 태그
         ③ 롤백 판단 기준 합의 (예: 5xx > 1% 가 5분 지속, p99 지연 2배, 핵심 컨트롤러 오류)
[T 0 ]   ④ 컨트롤 플레인 업그레이드
           └ 진행 중 실패 → 원인 해결 후 재시도 (서비스 영향 없음)
         ⑤ 사용 중단 API·웹훅·컨트롤러 점검 (kubectl, helm, argocd sync)
           └ 문제 → roll-forward 또는 N-1 롤백 (7일 이내)
         ⑥ 애드온 업그레이드 (vpc-cni → kube-proxy → coredns, 하나씩)
           └ 실패 → update-addon 으로 이전 버전
         ⑦ 노드 업그레이드 (카나리 노드 그룹 1개 먼저)
           └ 실패 → 노드를 이전 버전으로 (MNG --kubernetes-version, Karpenter AMI ID)
[T+1~7일] ⑧ 관찰 (롤백 가능 기간). 이 기간에는 다음 업그레이드를 하지 않음
```
