# Amazon EKS 버전 업그레이드 워크샵

![](https://github.com/gnosia93/eks-migration/blob/main/images/eks-std-auto-capability.jpg)


Amazon EKS 클러스터를 업그레이드하는 **5가지 방식**을 실제 AWS 계정에서 실행하고,
**소요 시간, 서비스 영향(가용성), 실패 시 동작, 롤백 방법**을 측정·정리한 워크샵입니다.

| 방식 | 요약 | 문서 |
|---|---|---|
| A. 인플레이스 | 컨트롤 플레인 → 애드온 → Managed Node Group 롤링 | [docs/03](docs/03-inplace-upgrade.md) |
| B. 노드 그룹 Blue/Green | 같은 클러스터에서 새 노드 그룹으로 이동 | [docs/04](docs/04-nodegroup-blue-green.md) |
| C. Karpenter Drift | NodeClass AMI 변경 → 노드 자동 교체 | [docs/05](docs/05-karpenter.md) |
| D. **EKS Auto Mode** | 컨트롤 플레인만 올리면 노드·핵심 애드온은 AWS가 자동 처리 | [docs/06](docs/06-auto-mode.md) |
| E. 클러스터 Blue/Green | 새 버전 클러스터를 만들고 DNS 가중치로 트래픽 전환 | [docs/07](docs/07-cluster-blue-green.md) |

## 목차

0. [사전 준비](docs/00-setup.md)
1. [업그레이드 기본 개념 (지원 정책, 순서, skew, 영향)](docs/01-concepts.md)
2. [사전 점검](docs/02-pre-upgrade-checks.md)
3. [방식 A: 인플레이스 업그레이드](docs/03-inplace-upgrade.md)
4. [방식 B: 노드 그룹 Blue/Green](docs/04-nodegroup-blue-green.md)
5. [방식 C: Karpenter Drift](docs/05-karpenter.md)
6. [방식 D: EKS Auto Mode](docs/06-auto-mode.md)
7. [방식 E: 클러스터 Blue/Green](docs/07-cluster-blue-green.md)
8. [실패 시 운영 영향과 롤백](docs/08-failure-and-rollback.md)
9. [방식별 비교와 선택 가이드](docs/09-comparison.md)
10. [리소스 정리](docs/10-cleanup.md)

**실측 결과**: [results/RESULTS.md](results/RESULTS.md) · **화면 캡처**: [results/screenshots/](results/screenshots/) · **발표 자료**: [presentation/eks-upgrade-workshop.pptx](presentation/eks-upgrade-workshop.pptx)

## 저장소 구조

```
cluster/        eksctl 클러스터 정의 (inplace / auto-mode / green)
manifests/      샘플 앱, 가용성 프로버, Karpenter·Auto Mode NodePool
scripts/        사전 점검, 시간 측정, 프로버 수집·요약, Karpenter 설치, 캡처, PPT 생성
docs/           단계별 실습 가이드
results/        실측 시간(timings.csv), 프로버 로그, 화면 캡처, 결과 요약
presentation/   발표 자료(PPTX)
```

## 실습 환경

- 리전: `us-east-1`
- 버전: 1.35 → 1.36 (인플레이스, Auto Mode), 1.35 → 1.37 (클러스터 Blue/Green, 버전 건너뛰기)
- 도구: AWS CLI v2, eksctl, kubectl, helm, Karpenter 1.15.4
