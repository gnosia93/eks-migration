# 0. 사전 준비

## 도구

```bash
brew install awscli eksctl kubectl helm
aws sts get-caller-identity      # 관리자 권한 계정
export AWS_REGION=us-east-1
```

## 클러스터 생성 (병렬 실행 가능, 각 15~20분)

```bash
scripts/timeit.sh create-inplace eksctl create cluster -f cluster/inplace-cluster.yaml   --kubeconfig results/kc-inplace
scripts/timeit.sh create-auto    eksctl create cluster -f cluster/auto-mode-cluster.yaml --kubeconfig results/kc-auto
scripts/timeit.sh create-green   eksctl create cluster -f cluster/green-cluster.yaml     --kubeconfig results/kc-green
```

`scripts/timeit.sh <label> <command>`는 실행 시간을 `results/timings.csv`에, 출력은 `results/logs/<label>.log`에 기록합니다.

## 가용성 측정 방법

| 도구 | 측정 대상 | 방식 |
|---|---|---|
| `manifests/sample-app/prober.yaml` | 클러스터 내부 서비스 (Pod 재배치 영향) | 0.5초마다 HTTP 호출, `OK`/`FAIL` 기록 (2개 replica) |
| `scripts/api-probe.sh` | 컨트롤 플레인 API | 2초마다 `/readyz` 호출 |
| `scripts/collect-prober.sh` | 프로버 로그 수집 | 20초마다 로그를 로컬에 누적 (Pod 교체 대비) |
| `scripts/summarize-probe.py` | 요약 | 요청 수, 실패 수, 가용성 %, 최장 장애 시간(초) |

## 예상 비용

실습 전체(약 4시간 기준): EKS 컨트롤 플레인 3개 × $0.10/h, m6i.large 노드 약 10~15대, NAT Gateway 3개, NLB 2개를 합쳐 **약 $15~30**.
실습이 끝나면 반드시 [10. 리소스 정리](10-cleanup.md)를 진행하세요.
