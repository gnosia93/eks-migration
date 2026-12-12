# 4. [방식 B] 노드 그룹 Blue/Green (같은 클러스터 안)

새 버전의 노드 그룹(Green)을 만들고 워크로드를 옮긴 뒤, 기존 노드 그룹(Blue)을 삭제합니다.
컨트롤 플레인은 인플레이스로 올리지만, **노드를 언제·어떻게 옮길지 직접 정할 수 있고 롤백이 쉽습니다**.

- 실습: `upgws-inplace` 클러스터, Blue = `ng-blue-1-35` (1.35, 2대), Green = `ng-green-1-36` (1.36, 2대)
- 워크로드: `manifests/sample-app/app-nodegroup-bg.yaml` (`web-b`, `nodeSelector: role=bg`, replicas 4, PDB minAvailable 3)

## 4.1 절차

```bash
export KUBECONFIG=$PWD/results/kc-inplace

# 0) (컨트롤 플레인을 1.36으로 올린 상태)

# 1) Green 노드 그룹 생성. MNG는 버전을 지정하지 않으면 컨트롤 플레인 버전(1.36) AMI를 사용
#    (eksctl의 --version 플래그는 자체 관리 노드 그룹에서만 쓸 수 있음)
eksctl create nodegroup --cluster upgws-inplace --name ng-green-1-36 \
  --node-ami-family AmazonLinux2023 --node-type m6i.large \
  --nodes 2 --nodes-min 2 --nodes-max 4 --node-private-networking \
  --node-labels role=bg

# 2) Blue 노드 cordon (새 Pod가 Blue에 배치되지 않게)
kubectl cordon -l eks.amazonaws.com/nodegroup=ng-blue-1-35

# 3) Blue 노드를 하나씩 drain (PDB 준수)
for n in $(kubectl get nodes -l eks.amazonaws.com/nodegroup=ng-blue-1-35 -o name); do
  kubectl drain $n --ignore-daemonsets --delete-emptydir-data --timeout=10m
done

# 4) 검증 후 Blue 삭제
eksctl delete nodegroup --cluster upgws-inplace --name ng-blue-1-35 --drain=false
```

## 4.2 롤백

Blue 노드 그룹을 삭제하기 전이라면 바로 되돌릴 수 있습니다.

```bash
kubectl uncordon -l eks.amazonaws.com/nodegroup=ng-blue-1-35    # Blue 복귀
kubectl cordon   -l eks.amazonaws.com/nodegroup=ng-green-1-36
for n in $(kubectl get nodes -l eks.amazonaws.com/nodegroup=ng-green-1-36 -o name); do
  kubectl drain $n --ignore-daemonsets --delete-emptydir-data --timeout=10m
done
```

Blue를 이미 삭제했다면, 이전 AMI 릴리스 버전으로 노드 그룹을 다시 만듭니다.

```bash
aws eks create-nodegroup ... --kubernetes-version 1.35 --release-version 1.35.11-20261210
```

## 4.3 장단점

| 장점 | 단점 |
|---|---|
| Blue를 보존하는 동안 롤백이 즉시 가능 | 일시적으로 노드 비용이 2배 |
| drain 순서와 속도를 직접 제어 | 서브넷 IP와 인스턴스 할당량이 여유 있어야 함 |
| MNG의 노드당 15분 drain 제한이 없음 | 수작업 단계가 많아 자동화가 필요 |

## 4.4 실습 측정 결과

[`results/RESULTS.md`](../results/RESULTS.md)의 "방식 B" 항목을 참고하세요.
