# 11. 다른 클라우드·온프레미스에서 EKS로 마이그레이션

GKE·AKS 같은 다른 클라우드의 쿠버네티스, 또는 온프레미스 쿠버네티스(kubeadm, Rancher/RKE2, OpenShift, Tanzu 등)를
Amazon EKS로 옮기는 절차와 방법을 정리합니다.
쿠버네티스 API는 같지만, **클러스터 "밖"의 연동(로드밸런서, 스토리지, IAM, 레지스트리, DNS, 모니터링)은 모두 다르기 때문에** 그 부분이 마이그레이션 작업의 대부분을 차지합니다.

> 업그레이드 워크샵의 **클러스터 Blue/Green(방식 E)**과 같은 원리입니다. 소스 클러스터를 Blue, EKS를 Green으로 두고 트래픽을 전환합니다.

## 11.0 목표 아키텍처

### 전체 구성 (온프레미스 / 타 클라우드 → AWS)

```mermaid
flowchart LR
  user([사용자]) --> r53

  subgraph SRC["소스 환경 (온프레미스 DC / GKE / AKS)"]
    direction TB
    slb["L4/L7 LB<br/>(F5, MetalLB, GCLB, Azure LB)"]
    sk8s["Kubernetes 클러스터<br/>(kubeadm, RKE2, OpenShift, GKE, AKS)"]
    sdb[("DB<br/>(Oracle, MySQL, PostgreSQL)")]
    sreg["레지스트리<br/>(Harbor, GAR, ACR)"]
    sobj[("오브젝트/파일<br/>(NFS, GCS, Blob)")]
    slb --> sk8s --> sdb
  end

  subgraph AWS["AWS (us-east-1)"]
    direction TB
    r53{{"Route 53<br/>가중치 레코드"}}
    subgraph VPC["VPC (소스와 겹치지 않는 CIDR)"]
      alb["ALB / NLB"]
      eks["Amazon EKS<br/>(Auto Mode / Karpenter)"]
      rds[("Amazon RDS / Aurora")]
      alb --> eks --> rds
    end
    ecr["Amazon ECR"]
    s3[("Amazon S3<br/>(Velero 백업 저장소)")]
    sm["Secrets Manager"]
    eks -. Pod Identity .-> sm
    eks -. pull .-> ecr
  end

  r53 -- "weight 100→0" --> slb
  r53 -- "weight 0→100" --> alb
  SRC <== "Site-to-Site VPN / Direct Connect<br/>(Interconnect, ExpressRoute)" ==> VPC
  sreg -- "crane / skopeo / pull-through cache" --> ecr
  sdb -- "AWS DMS (Full load + CDC)" --> rds
  sobj -- "AWS DataSync" --> s3
  sk8s -- "Velero backup (리소스 + PV/Kopia)" --> s3
  s3 -- "Velero restore" --> eks
```

### 워크로드 이전 흐름 (Velero)

```mermaid
sequenceDiagram
  autonumber
  participant OP as 소스 클러스터<br/>(kind = 온프레미스 역할)
  participant VS as Velero (소스)<br/>정적 IAM 키, 버킷 한정
  participant S3 as Amazon S3<br/>upgws-velero-*
  participant VT as Velero (EKS)<br/>Pod Identity
  participant EKS as Amazon EKS<br/>(upgws-green, 1.37)

  OP->>VS: velero backup create --default-volumes-to-fs-backup
  VS->>S3: 쿠버네티스 리소스(JSON) + PV 데이터(Kopia 저장소)
  Note over VS,S3: hostPath PV 는 건너뜀(경고) → local/CSI PV 필요
  VT->>S3: BackupStorageLocation 동기화 (백업 목록 자동 인식)
  EKS->>VT: velero restore create --from-backup
  VT->>EKS: 리소스 복원 (StorageClass standard → gp3 변환)
  VT->>EKS: PodVolumeRestore (restore-wait init 컨테이너가 데이터 복원 후 앱 시작)
  EKS-->>EKS: 앱이 복원된 데이터에 이어서 기록
```

### 전환 단계별 트래픽

```mermaid
flowchart LR
  A["① 병행 구축<br/>소스 100 / EKS 0"] --> B["② 카나리<br/>소스 90 / EKS 10"] --> C["③ 확대<br/>소스 50 / EKS 50"] --> D["④ 전환<br/>소스 0 / EKS 100"] --> E["⑤ 관찰 후<br/>소스 정리"]
  D -. "문제 발생 시 롤백<br/>(가중치 되돌림 + 역방향 데이터 복제)" .-> A
```

## 11.1 마이그레이션 단계

```
① 평가(Assess)   → ② 설계(Design)     → ③ 플랫폼 구축(Build) → ④ 워크로드 이전(Migrate) → ⑤ 전환(Cutover) → ⑥ 최적화(Optimize)
 인벤토리·의존성     랜딩존·네트워크·IAM     EKS·애드온·GitOps        웨이브 단위 이전           DNS 가중치 전환      비용·Auto Mode·Graviton
```

| 단계 | 주요 작업 | 산출물 |
|---|---|---|
| ① 평가 | 클러스터·네임스페이스·워크로드 인벤토리, 클라우드 종속 리소스 식별(LB, PV, IAM, Secret), 상태 저장 여부, 외부 의존성(DB, 큐, 방화벽 IP) | 인벤토리 시트, 웨이브 계획 |
| ② 설계 | AWS 계정 구조, VPC CIDR(**소스 대역과 겹치지 않게**), 하이브리드 연결(VPN/Direct Connect), IAM 모델(Pod Identity), 스토리지 매핑 | 아키텍처 문서, 매핑 표 |
| ③ 구축 | IaC로 EKS 생성(Auto Mode 권장), 플랫폼 애드온(Ingress, external-dns, cert-manager, 모니터링, 정책), GitOps 연결 | 재현 가능한 EKS 플랫폼 |
| ④ 이전 | 이미지 이전(ECR), 매니페스트 변환(StorageClass, Ingress, ServiceAccount 어노테이션), 데이터 이전, 웨이브별 배포·테스트 | 웨이브별 검증 보고서 |
| ⑤ 전환 | DNS TTL 단축 → 가중치 0→10→50→100%, 데이터 최종 동기화, 소스 쓰기 중지 | 전환 기록, 롤백 판단 |
| ⑥ 최적화 | 소스 정리, Graviton·Spot·Auto Mode 도입, 비용·보안 점검 | 운영 런북 |

## 11.2 이전 방식 선택

| 방식 | 내용 | 적합한 경우 | 도구 |
|---|---|---|---|
| **재배포 (Re-deploy)** | Git의 매니페스트·Helm 차트를 EKS를 대상으로 다시 배포 | **GitOps/CI가 갖춰진 경우 (권장)** | ArgoCD, Flux, Helm, Kustomize overlay |
| **백업/복원 (Backup & Restore)** | 소스 클러스터의 리소스와 PV 데이터를 백업해 EKS에 복원 | 매니페스트가 Git에 없음, PV 데이터를 함께 옮겨야 함 | **Velero**(+ Kopia 파일 시스템 백업) |
| **점진 이전 (Hybrid)** | 온프레미스 서버를 EKS 노드로 붙이거나 두 환경을 병행 운영 | 하드웨어·데이터 이동이 어려운 온프레미스 | **EKS Hybrid Nodes**, 멀티 클러스터 GitOps |
| **재설계 (Refactor)** | 상태 저장 컴포넌트를 관리형 서비스로 교체 | DB·큐·캐시를 클러스터 안에서 운영 중 | RDS, ElastiCache, Amazon MQ, MSK + **AWS DMS** |

## 11.3 소스별 서비스 매핑

| 영역 | GKE | AKS | 온프레미스 | **EKS** |
|---|---|---|---|---|
| 노드 오토스케일링 | Cluster Autoscaler, Autopilot | Cluster Autoscaler, Node Auto Provisioning | 수동, Cluster API | **Karpenter / EKS Auto Mode** |
| L4 로드밸런서 | Cloud Load Balancing | Azure Load Balancer | MetalLB, F5 | **NLB** (AWS LB Controller / Auto Mode) |
| L7 Ingress | GKE Ingress, Gateway | App Gateway (AGIC) | NGINX, HAProxy, OpenShift Route | **ALB** (`IngressClass alb`), Gateway API |
| 블록 스토리지 | `pd.csi.storage.gke.io` | `disk.csi.azure.com` | Ceph RBD, vSphere CSI, Longhorn | **EBS CSI (gp3)** |
| 파일 스토리지 | Filestore | Azure Files | NFS, CephFS | **EFS**, FSx for NetApp ONTAP / Lustre |
| 워크로드 IAM | Workload Identity | Microsoft Entra Workload ID | Vault, 정적 키 | **EKS Pod Identity** / IRSA |
| 이미지 레지스트리 | Artifact Registry | ACR | Harbor, Nexus | **ECR** (+ pull-through cache, 복제) |
| 시크릿 | Secret Manager | Key Vault | Vault | **Secrets Manager / Parameter Store** + External Secrets 또는 Secrets Store CSI |
| DNS | Cloud DNS | Azure DNS | BIND, Infoblox | **Route 53** (+ external-dns) |
| 네트워크 정책 | Dataplane V2 (Cilium) | Azure NPM, Cilium | Calico, Cilium | **VPC CNI Network Policy** (또는 Calico/Cilium) |
| 모니터링 | Cloud Monitoring/Logging | Azure Monitor | Prometheus, ELK | **CloudWatch Container Insights**, Amazon Managed Prometheus/Grafana |
| 인증(사람) | Google IAM | Entra ID | LDAP, OIDC | **IAM Identity Center + EKS Access Entries** |

**OpenShift에서 옮길 때 추가로 바꿔야 하는 것**

| OpenShift | EKS / 표준 쿠버네티스 |
|---|---|
| `Route` | `Ingress` (ALB) 또는 Gateway API |
| `DeploymentConfig` | `Deployment` |
| `ImageStream`, BuildConfig | ECR + CI 파이프라인 (CodeBuild, GitHub Actions) |
| SCC (Security Context Constraints) | Pod Security Admission (`restricted`/`baseline`) + Kyverno/OPA |
| `oc` 템플릿 | Helm / Kustomize |
| 임의 UID 실행 | `runAsUser`/`fsGroup` 명시 필요 여부 확인 |

## 11.4 매니페스트 변환 체크리스트

| 항목 | 변경 내용 |
|---|---|
| `storageClassName` | 소스 클래스 → `gp3`(EBS) / `efs-sc`. Velero는 `change-storage-class-config` ConfigMap으로 복원 시 자동 변경 |
| Service 어노테이션 | `cloud.google.com/*`, `service.beta.kubernetes.io/azure-*` 제거 → `service.beta.kubernetes.io/aws-load-balancer-*` |
| Ingress | `ingressClassName: alb` + `alb.ingress.kubernetes.io/*` 어노테이션 |
| ServiceAccount | `iam.gke.io/gcp-service-account`, `azure.workload.identity/client-id` 제거 → Pod Identity Association 생성 |
| 이미지 경로 | `*.gcr.io`, `*.azurecr.io`, `harbor.local` → `<acct>.dkr.ecr.<region>.amazonaws.com` |
| nodeSelector / affinity | `cloud.google.com/gke-nodepool`, `kubernetes.azure.com/agentpool` → `karpenter.sh/nodepool`, `eks.amazonaws.com/compute-type` |
| 아키텍처 | Graviton(arm64)을 쓸 경우 멀티 아키텍처 이미지 필요 |
| API 버전 | 소스 클러스터가 오래된 버전이면, 제거된 API(`kubent`/`pluto`)를 먼저 수정 |

## 11.5 데이터 이전

| 데이터 | 방법 |
|---|---|
| 쿠버네티스 PV (블록/파일) | Velero 파일 시스템 백업(Kopia) → S3 → EKS에서 복원. 대용량은 애플리케이션 수준 복제(예: DB 레플리카) 권장 |
| 관계형 DB | AWS DMS(전체 적재 + CDC)로 RDS/Aurora에 복제 → 전환 시점에 쓰기 중지 후 최종 동기화 |
| 오브젝트 스토리지 | AWS DataSync (GCS, Azure Blob, NFS/SMB → S3), S3 Batch Replication |
| 컨테이너 이미지 | `crane copy`, `skopeo sync`, ECR pull-through cache |
| 메시지 큐 / Kafka | MirrorMaker 2 → Amazon MSK |

## 11.6 전환과 롤백

1. 전환 1~2일 전에 DNS **TTL을 60초 이하로** 낮춥니다.
2. Route 53 가중치 레코드로 소스(외부 엔드포인트)와 EKS(NLB/ALB)를 함께 등록합니다. 소스가 다른 클라우드에 있어도 레코드로 등록할 수 있습니다.
3. 가중치를 0 → 10 → 50 → 100%로 올리면서 오류율과 지연을 확인합니다.
4. 상태 저장 서비스는 **쓰기 지점을 하나로** 유지합니다. 쓰기는 소스에서만 하다가, 전환 시점에 EKS로 넘기고 역방향 복제를 설정합니다.
5. **롤백**: 가중치를 소스 100%로 되돌립니다. 데이터는 역방향 복제(DMS CDC 역방향)가 있어야 손실 없이 되돌릴 수 있습니다.
6. 관찰 기간(보통 1~4주)이 지나면 소스를 정리합니다.

## 11.7 실습 준비: kind 설치와 사용법

[kind](https://kind.sigs.k8s.io/)(Kubernetes IN Docker)는 Docker 컨테이너를 노드로 써서 **로컬 PC에 쿠버네티스 클러스터를 만드는 도구**입니다.
이 실습에서는 kind 클러스터를 "온프레미스 데이터센터의 클러스터" 역할로 씁니다.

### 설치

| OS | 설치 |
|---|---|
| macOS | `brew install kind` (Docker Desktop, Rancher Desktop, colima, OrbStack 중 하나가 실행 중이어야 함) |
| Linux | `curl -Lo ./kind https://kind.sigs.k8s.io/dl/latest/kind-linux-amd64 && chmod +x kind && sudo mv kind /usr/local/bin/` (+ Docker 또는 Podman) |
| Windows | `winget install Kubernetes.kind` 또는 `choco install kind` (+ Docker Desktop/WSL2) |

```bash
kind version                # 설치 확인
docker info                 # Docker 데몬 실행 확인 (실행 중이 아니면 Docker Desktop 시작)
```

> 권장 자원: CPU 4코어, 메모리 8GB 이상 (Docker Desktop → Settings → Resources)

### 클러스터 만들기

```bash
# 노드 구성 파일 (control-plane 1 + worker 1)
cat scripts/migration/kind-onprem.yaml
kind create cluster --config scripts/migration/kind-onprem.yaml      # 이름: onprem, 약 20초

kind get clusters                          # onprem
kubectl cluster-info --context kind-onprem # kubeconfig 에 'kind-onprem' 컨텍스트가 자동 추가됨
kubectl --context kind-onprem get nodes
kubectl --context kind-onprem get storageclass   # 'standard' (rancher local-path-provisioner)
```

### 자주 쓰는 명령

| 작업 | 명령 |
|---|---|
| 클러스터 목록 | `kind get clusters` |
| kubeconfig 다시 받기 | `kind export kubeconfig --name onprem` |
| 로컬 이미지를 노드에 넣기 (레지스트리 없이) | `kind load docker-image myapp:1.0 --name onprem` |
| 노드에 접속 | `docker exec -it onprem-control-plane bash` |
| 특정 버전으로 생성 | `kind create cluster --name old --image kindest/node:v1.33.x` |
| 삭제 | `kind delete cluster --name onprem` |

### kind 를 "온프레미스"로 쓸 때 알아둘 점

| 항목 | kind | 실제 온프레미스 |
|---|---|---|
| 스토리지 | local-path-provisioner. 기본값은 **hostPath PV** | Ceph, vSphere CSI, NFS, Longhorn 등 |
| LoadBalancer | 없음 (cloud-provider-kind 또는 MetalLB를 따로 설치) | F5, MetalLB |
| AWS 자격 증명 | IRSA/Pod Identity 사용 불가 → **버킷 한정 IAM 사용자 키** | 같음 (또는 IAM Roles Anywhere) |
| 네트워크 | PC에서 인터넷으로 S3에 직접 접근 | VPN/Direct Connect + S3 VPC 엔드포인트(Interface) 권장 |

## 11.8 실습: 온프레미스(kind) → EKS, Velero로 이전

로컬 PC의 kind 클러스터를 "온프레미스 클러스터"로 보고, **PV 데이터를 포함한 워크로드를 Velero로 EKS에 옮깁니다**.

```bash
# 1) 공용 백업 저장소 (S3) 와 IAM: S3 버킷, 소스용 IAM 사용자(버킷 한정 정책), EKS용 Pod Identity 역할
ACCT=$(aws sts get-caller-identity --query Account --output text)
scripts/migration/setup-velero-aws.sh upgws-velero-$ACCT upgws-green

# (타깃 EKS) EBS CSI 드라이버와 gp3 StorageClass. Auto Mode 클러스터라면 내장되어 있음
aws eks create-addon --cluster-name upgws-green --addon-name aws-ebs-csi-driver   # + Pod Identity (AmazonEBSCSIDriverPolicy)
kubectl apply -f manifests/migration/gp3-storageclass.yaml

# 2) 소스(kind) 클러스터 + 샘플 앱(PVC에 데이터 기록)
kind create cluster --name onprem --config scripts/migration/kind-onprem.yaml
kubectl --context kind-onprem apply -f manifests/migration/legacy-app.yaml

# 3) 양쪽에 Velero 설치 (같은 버킷을 바라봄)
scripts/migration/install-velero.sh source kind-onprem  upgws-velero-$ACCT   # 정적 키
scripts/migration/install-velero.sh target <eks-context> upgws-velero-$ACCT   # Pod Identity (--no-secret)

# 4) 백업 (PV 데이터는 Kopia 파일 시스템 백업)
velero --kubecontext kind-onprem backup create legacy-$(date +%s) \
  --include-namespaces legacy --default-volumes-to-fs-backup --wait

# 5) EKS에서 복원 (StorageClass 자동 변환: standard → gp3)
kubectl --context <eks-context> apply -f manifests/migration/velero-storageclass-map.yaml
velero --kubecontext <eks-context> restore create --from-backup <backup-name> --wait

# 6) 데이터 검증
kubectl --context <eks-context> -n legacy exec deploy/legacy -- cat /data/records.txt | tail
```

### 실측 결과 (2026-12-13, us-east-1)

| 단계 | 소요 시간 |
|---|---|
| kind 클러스터 생성 | 20초 |
| S3 버킷 + IAM + Pod Identity 준비 | 46초 |
| (타깃) EBS CSI 애드온 설치 | 1분 19초 |
| Velero 설치 (소스 / 타깃) | 32초 / 30초 |
| **백업** (리소스 19개 + PV 469 bytes, Kopia) | **20초** |
| **복원 + 앱 기동** (PVC gp3 자동 생성, PodVolumeRestore 3초) | **14초** |

- 소스에서 기록한 레코드가 EKS의 gp3 EBS 볼륨에 **그대로 복원**되었고, 앱은 EKS에서 이어서 기록했습니다.
- StorageClass는 `change-storage-class-config` ConfigMap에 따라 `standard` → `gp3`로 자동 변환되었습니다.

![backup](../results/screenshots/75-migration-backup.png)
![restore](../results/screenshots/76-migration-restore.png)

### 실습에서 겪은 문제와 해결 (실제 마이그레이션에서도 자주 발생)

| 증상 | 원인 | 해결 |
|---|---|---|
| 백업은 `Completed`인데 **복원된 PV가 비어 있음** (경고 1건) | Velero 파일 시스템 백업은 **hostPath PV를 지원하지 않고 경고만 남긴 채 건너뜀**. kind와 많은 온프레미스 환경의 local-path-provisioner가 기본으로 hostPath PV를 만듦 | PVC에 `volumeType: local` 어노테이션을 붙여 `local` 타입 PV로 만듦. 운영에서는 CSI 스냅샷 + 데이터 무버, 또는 애플리케이션 수준 복제 사용. **백업 후에는 반드시 `Warnings`와 `Pod Volume Backups` 항목을 확인** |
| Velero Pod `ImagePullBackOff` | brew로 설치한 Velero CLI가 기본 이미지 태그를 `velero/velero:1.19.0`(`v`가 빠짐)으로 지정함 | `velero install --image velero/velero:v1.19.0`처럼 태그를 직접 지정 |
| (참고) 소스 쪽 자격 증명 | 클러스터 밖이라 Pod Identity를 쓸 수 없음 | 버킷 한정 IAM 사용자 키, 또는 IAM Roles Anywhere(X.509 인증서) 사용. 마이그레이션이 끝나면 키 삭제 |

![hostpath](../results/screenshots/74-migration-hostpath-warning.png)

### 정리

```bash
kind delete cluster --name onprem
velero --kubecontext <eks-context> uninstall --force
aws s3 rb s3://upgws-velero-$ACCT --force
aws iam delete-access-key --user-name upgws-velero-source --access-key-id <key-id>
aws iam detach-user-policy --user-name upgws-velero-source --policy-arn arn:aws:iam::$ACCT:policy/upgws-velero
aws iam delete-user --user-name upgws-velero-source
```
