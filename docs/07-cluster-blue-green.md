# 7. [방식 E] 클러스터 Blue/Green 마이그레이션

새 버전 클러스터(Green)를 따로 만들고 워크로드를 배포한 뒤, **트래픽을 단계적으로 옮기는** 방식입니다.
버전을 여러 단계 건너뛸 수 있고(예: 1.35 → 1.37), 롤백은 트래픽을 Blue로 되돌리는 것으로 끝납니다.

- 실습: Blue = `upgws-inplace`, Green = `upgws-green` (1.37)

## 7.1 아키텍처

```
                 Route 53 (가중치 기반 레코드)  app.example.com
                 ┌──────────── weight 100 → 0 ───────────┐
                 ▼                                        ▼
        ┌─────────────────┐                     ┌─────────────────┐
        │ Blue  (1.35/36) │                     │ Green (1.37)    │
        │  ALB/NLB        │                     │  ALB/NLB        │
        │  Workloads      │  ◀── GitOps (ArgoCD/Flux) 같은 매니페스트 ──▶ │
        └─────────────────┘                     └─────────────────┘
                 │      공유 데이터 계층 (RDS, ElastiCache, S3, EFS)     │
                 └───────────────────────┬────────────────────────────┘
```

## 7.2 절차

1. **Green 클러스터 생성**: IaC(eksctl/Terraform)로 Blue와 같은 구성을 만들되, 버전만 목표 버전으로 지정
   ```bash
   eksctl create cluster -f cluster/green-cluster.yaml --kubeconfig results/kc-green
   ```
2. **플랫폼 애드온 배포**: Ingress Controller, external-dns, cert-manager, 모니터링 등
3. **워크로드 배포**: GitOps 저장소에 Green 클러스터를 대상으로 추가 (ArgoCD ApplicationSet의 cluster generator 등)
4. **상태 데이터 이전**: Stateless는 재배포하면 끝. EBS PV는 Velero(스냅샷)로 복제하거나, 데이터를 외부 관리형 서비스로 분리
5. **검증**: Green 엔드포인트로 스모크 테스트와 부하 테스트
6. **트래픽 전환**: Route 53 가중치를 0/100 → 10/90 → 50/50 → 100/0 으로 단계 조정 (external-dns의 `set-identifier`/`aws-weight` 어노테이션)
   ```yaml
   metadata:
     annotations:
       external-dns.alpha.kubernetes.io/hostname: app.example.com
       external-dns.alpha.kubernetes.io/set-identifier: green
       external-dns.alpha.kubernetes.io/aws-weight: "10"
   ```
7. **관찰 기간** 후 Blue 삭제

## 7.3 고려사항

| 항목 | 내용 |
|---|---|
| DNS TTL | 클라이언트 캐시 때문에 전환이 TTL만큼 지연됨. 전환 전에 TTL을 60초 이하로 낮춤 |
| 세션 | 세션을 Pod 메모리에 두지 말고 외부 저장소(ElastiCache)에 둠 |
| 배치/큐 컨슈머 | 양쪽 클러스터가 동시에 소비하지 않도록 Blue를 먼저 중지하거나 리더 선출 사용 |
| IAM | IRSA는 OIDC 공급자가 클러스터마다 다르므로 Trust Policy를 수정해야 함. **Pod Identity**는 클러스터마다 association만 만들면 됨 |
| 비용 | 전환 기간 동안 클러스터 2개 비용 |
| 외부 연동 | 보안그룹, 방화벽 허용 IP(NAT EIP)가 바뀌는지 확인 |

## 7.4 실습 측정 결과

Route 53 테스트 호스팅 영역(`bg.upgws.example.com`)에 Blue NLB와 Green NLB를 가중치 레코드로 등록했습니다.
그리고 노트북에서 권한 네임서버에 직접 질의해 캐시 없이 0.5초마다 호출했습니다 (`scripts/bg-client.sh`).

| 가중치 (Blue/Green) | Blue 응답 | Green 응답 | 실패 |
|---|---|---|---|
| 100 / 0 | 100% | 0% | 0 |
| 50 / 50 | 51.6% | 48.4% | 0 |
| 0 / 100 | 2.7% | 97.3% | 0 |
| 100 / 0 (롤백) | 93.9% | 6.1% | 0 |

- Green 클러스터 생성(1.37, 버전 건너뛰기): 19분 44초
- 가중치를 바꾸면 변경 제출 후 0~9초 안에 새 대상이 응답하기 시작했습니다. Route 53 `INSYNC`는 약 60초 뒤에 보고됩니다.
- 0/100 구간과 롤백 구간에 이전 쪽 응답이 섞인 것은 반영 지연 때문이며, 실제 클라이언트는 여기에 TTL 캐시 시간이 더해집니다.
