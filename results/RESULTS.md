# 실측 결과 (2026-12-13, us-east-1)

- 시간: `results/timings.csv` (`scripts/timeit.sh`로 기록, `(observed)`는 이벤트·노드 타임라인에서 계산)
- 가용성: 프로버 로그에서 계산한 값. 형식은 `대상: 가용성 (실패 수/요청 수)`. api = 컨트롤 플레인 `/readyz`, web* = 클러스터 내부 서비스 HTTP
- 로그: `results/logs/`, 프로버: `results/probe/`, 화면: `results/screenshots/`

## 환경 준비

| 단계 | 소요 시간 | 가용성 |
|---|---|---|
| 클러스터 생성 (MNG 3대, 1.35) | 00:17:22 | - |
| 클러스터 생성 (Auto Mode, 1.35) | 00:14:22 | - |
| 클러스터 생성 (MNG 2대, 1.37) | 00:19:44 | - |
| Karpenter 1.15.4 설치 (CFN + Pod Identity + Helm) | 00:03:05 | - |
| 노드 그룹 ng-blue-1-35 생성 (2대) | 00:03:06 | - |

## 방식 A. 인플레이스 (upgws-inplace)

| 단계 | 소요 시간 | 가용성 |
|---|---|---|
| 컨트롤 플레인 1.35 → 1.36 | 00:05:46 | inplace-api: **100.000%** (0/118)<br>inplace-web: **100.000%** (0/1373)<br>inplace-web-kp: **100.000%** (0/1372)<br>inplace-web-b: **100.000%** (0/1372) |
| vpc-cni (이미 호환, 변경 없음) | 00:00:02 | inplace-web: **100.000%** (0/12) |
| kube-proxy v1.35.3 → v1.36.0 | 00:00:32 | inplace-web: **100.000%** (0/130) |
| coredns (변경 없음) | 00:00:02 | inplace-web: **100.000%** (0/12) |
| eks-pod-identity-agent (변경 없음) | 00:00:03 | inplace-web: **100.000%** (0/16) |
| metrics-server (변경 없음) | 00:00:02 | inplace-web: **100.000%** (0/12) |
| MNG 롤링 업그레이드 (3대, maxUnavailable 1) | 00:15:42 | inplace-web: **100.000%** (0/3809) |

## 방식 B. 노드 그룹 Blue/Green

| 단계 | 소요 시간 | 가용성 |
|---|---|---|
| Green 노드 그룹 생성 (1.36, 2대) | 00:02:53 | - |
| Blue cordon + drain (2대) | 00:00:43 | inplace-web-b: **100.000%** (0/174) |
| Blue 노드 그룹 삭제 | 00:04:36 | - |

## 방식 C. Karpenter Drift

| 단계 | 소요 시간 | 가용성 |
|---|---|---|
| CP 완료 → 첫 Drift 교체 시작 (alias 버전 고정 상태) | 00:03:44 | inplace-web-kp: **100.000%** (0/890) |
| Karpenter 노드 4대 교체 (budget nodes: 1) | 00:03:40 | inplace-web-kp: **100.000%** (0/930) |

## 방식 D. EKS Auto Mode (upgws-auto)

| 단계 | 소요 시간 | 가용성 |
|---|---|---|
| 컨트롤 플레인 1.35 → 1.36 | 00:11:46 | auto-api: **99.580%** (1/238)<br>auto-web: **100.000%** (0/2827) |
| CP 완료 → 첫 Drift 교체 시작 | 00:00:28 | auto-web: **100.000%** (0/114) |
| 노드 자동 교체 (app 4 + system 1) | 00:05:12 | auto-web: **100.000%** (0/1227) |
| 전체 (CP 요청 → 모든 노드 1.36) | 00:17:26 | auto-web: **100.000%** (0/4160) |

## 방식 E. 클러스터 Blue/Green

| 단계 | 소요 시간 | 가용성 |
|---|---|---|
| 가중치 100/0 → 50/50 → 0/100 → 롤백 100/0 (구간당 2분+) | 00:11:10 | bg-client: **100.000%** (0/634) |

| 가중치 (Blue/Green) | Blue 응답 | Green 응답 | 실패 |
|---|---|---|---|
| Blue 100 / Green 0 | 120 (100.0%) | 0 (0.0%) | 0 |
| Blue 50 / Green 50 | 94 (51.6%) | 88 (48.4%) | 0 |
| Blue 0 / Green 100 | 5 (2.7%) | 179 (97.3%) | 0 |
| Blue 100 / Green 0 | 139 (93.9%) | 9 (6.1%) | 0 |

> 가중치 변경 직후에는 DNS 반영 지연으로 이전 대상 응답이 일부 섞입니다 (새 대상 첫 응답: 변경 제출 후 0~9초).

## 실패 시나리오

| 단계 | 소요 시간 | 가용성 |
|---|---|---|
| PDB 허용 중단 0 상태로 MNG 업그레이드 → 자동 원복 후 Failed | 00:32:07 | inplace-web: **100.000%** (0/7720) |

## 롤백: Auto Mode (1.36 → 1.35)

| 단계 | 소요 시간 | 가용성 |
|---|---|---|
| 롤백 전체 (명령 1개) | 00:14:34 | auto-api: **100.000%** (0/297)<br>auto-web: **100.000%** (0/3560) |
| 롤백 인사이트 점검 단계 | 00:03:21 | auto-web: **100.000%** (0/796) |
| 노드 자동 롤백 (4대, 클러스터 ACTIVE) | 00:03:17 | auto-web: **100.000%** (0/886) |
| 컨트롤 플레인 롤백 (UPDATING) | 00:06:32 | auto-web: **100.000%** (0/1555) |

## 롤백: 일반 클러스터 (1.36 → 1.35)

| 단계 | 소요 시간 | 가용성 |
|---|---|---|
| MNG mng-1-35 → 1.35 (3대) | 00:13:21 | inplace-web: **100.000%** (0/3260)<br>inplace-web-kp: **100.000%** (0/3260)<br>inplace-web-b: **100.000%** (0/3251) |
| MNG ng-green-1-36 → 1.35 (2대) | 00:09:47 | inplace-web: **100.000%** (0/2382)<br>inplace-web-kp: **100.000%** (0/2382)<br>inplace-web-b: **100.000%** (0/2378) |
| Karpenter 노드 → 1.35 AMI ID (4대) | 00:05:11 | inplace-web: **100.000%** (0/1290)<br>inplace-web-kp: **100.000%** (0/1290)<br>inplace-web-b: **100.000%** (0/1286) |
| kube-proxy v1.36.0 → v1.35.3 | 00:00:42 | inplace-web: **100.000%** (0/170) |
| 컨트롤 플레인 롤백 1.36 → 1.35 | 00:06:55 | inplace-api: **100.000%** (0/141)<br>inplace-web: **100.000%** (0/1646)<br>inplace-web-kp: **100.000%** (0/1645)<br>inplace-web-b: **100.000%** (0/1645) |
| 롤백 작업 시간 합계 (노드 롤백 13분 21초 + CP 롤백 6분 55초, 대기 제외) | 00:20:16 | inplace-web: **100.000%** (0/4905)<br>inplace-web-kp: **100.000%** (0/4904)<br>inplace-web-b: **100.000%** (0/4895) |

## 마이그레이션: kind(온프레미스) → EKS

| 단계 | 소요 시간 | 가용성 |
|---|---|---|
| kind 클러스터 생성 (control-plane 1 + worker 1) | 00:00:20 | - |
| S3 버킷 + IAM 사용자 + Pod Identity | 00:00:46 | - |
| EKS: EBS CSI 애드온 + Pod Identity | 00:01:19 | - |
| Velero 설치 (kind) | 00:00:32 | - |
| Velero 설치 (EKS, Pod Identity) | 00:00:30 | - |
| 백업 (리소스 19개 + PV, Kopia) | 00:00:20 | - |
| 복원 + 앱 기동 (StorageClass → gp3) | 00:00:14 | - |

## 실패 시나리오 결과

| # | 시나리오 | 결과 |
|---|---|---|
| F1 | PDB minAvailable=4 / replicas 4 상태로 MNG 업그레이드 | 22분간 축출 재시도 → 기존 노드 uncordon·새 노드 제거(자동 원복) → `PodEvictionFailure`로 Failed. 노드 그룹 1.35 유지, 서비스 100% |
| F2 | 1.35 클러스터에 kube-proxy v1.37 지정 | `InvalidParameterException: Addon version specified is not supported` |
| F3 | 처음부터 1.35인 클러스터를 1.34로 | `Cluster is not eligible for rollback ... Only single rollback from N to N-1 is allowed` |
| F4 | Velero로 hostPath PV 백업 | 백업 Completed + 경고 1건, PV 데이터 누락 → `volumeType: local`로 해결 |

## 주요 발견

1. **EKS 컨트롤 플레인 롤백(N→N-1, 7일 이내)**이 지원됩니다. Auto Mode는 노드까지 자동으로 롤백하고, 일반 클러스터는 MNG·Karpenter 노드와 kube-proxy를 먼저 되돌려야 합니다.
2. Karpenter `alias: al2023@vYYYYMMDD` 고정도 **컨트롤 플레인 버전이 바뀌면 Drift**가 일어납니다. 교체 시점을 제어하려면 `id:`로 고정하세요. `id:`를 쓸 때는 `amiFamily`가 필수입니다.
3. MNG 업그레이드가 PDB 때문에 실패하면 **노드 그룹이 자동으로 원복**됩니다. 대신 30분 넘게 지연됩니다.
4. Auto Mode 컨트롤 플레인 업그레이드는 일반 클러스터보다 오래 걸렸지만(11분 46초 vs 5분 46초), 노드 교체까지 포함한 사용자 작업은 명령 1개였습니다.
5. Velero 파일 시스템 백업은 **hostPath PV를 경고만 남기고 건너뜁니다**. 온프레미스 마이그레이션에서 데이터가 누락될 수 있습니다.
6. brew로 설치한 Velero CLI의 기본 이미지 태그(`1.19.0`)는 존재하지 않으므로 `--image velero/velero:v1.19.0`을 지정해야 합니다.
