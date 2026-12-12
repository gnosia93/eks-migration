# 4. [방식 B] 노드 그룹 Blue/Green (같은 클러스터 안)

새 버전의 노드 그룹(Green)을 만들고 워크로드를 옮긴 뒤, 기존 노드 그룹(Blue)을 삭제합니다.
컨트롤 플레인은 인플레이스로 올리지만, **노드를 언제·어떻게 옮길지 직접 정할 수 있고 롤백이 쉽습니다**.

## 4.1 절차

```bash
export KUBECONFIG=$PWD/results/kc-inplace

# 1) Green 노드 그룹 생성 (새 버전 AMI)
eksctl create nodegroup --cluster upgws-inplace --name mng-green-1-36 \
  --node-ami-family AmazonLinux2023 --node-type m6i.large \
  --nodes 3 --nodes-min 3 --nodes-max 6 --node-private-networking \
  --node-labels role=app --version 1.36

# 2) Blue 노드 cordon (새 Pod가 Blue에 배치되지 않게)
kubectl cordon -l eks.amazonaws.com/nodegroup=mng-1-35

# 3) Blue 노드를 하나씩 drain (PDB 준수)
for n in $(kubectl get nodes -l eks.amazonaws.com/nodegroup=mng-1-35 -o name); do
  kubectl drain $n --ignore-daemonsets --delete-emptydir-data --timeout=10m
done

# 4) 검증 후 Blue 삭제
eksctl delete nodegroup --cluster upgws-inplace --name mng-1-35 --drain=false
```

## 4.2 롤백

drain을 시작하기 전이나 drain 중에 문제가 생기면 Blue가 아직 남아 있으므로 바로 되돌릴 수 있습니다.

```bash
kubectl uncordon -l eks.amazonaws.com/nodegroup=mng-1-35   # Blue 복귀
kubectl cordon   -l eks.amazonaws.com/nodegroup=mng-green-1-36
kubectl drain    -l eks.amazonaws.com/nodegroup=mng-green-1-36 --ignore-daemonsets --delete-emptydir-data
```

## 4.3 장단점

| 장점 | 단점 |
|---|---|
| 롤백이 즉시 가능 (Blue를 보존하는 동안) | 일시적으로 노드 비용이 2배 |
| drain 순서와 속도를 직접 제어 | 서브넷 IP와 인스턴스 할당량이 여유 있어야 함 |
| 15분 drain 제한이 없음 | 수작업 단계가 많음 (자동화 필요) |
