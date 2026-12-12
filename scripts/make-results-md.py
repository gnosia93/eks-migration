"""results/summary.json + bg-phases.json → results/RESULTS.md (실측 결과 보고서)."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
rows = json.loads((ROOT / "results/summary.json").read_text())
bg = json.loads((ROOT / "results/bg-phases.json").read_text())
by = {r["label"]: r for r in rows}

GROUPS = [
    ("환경 준비", ["create-inplace", "create-auto", "create-green", "install-karpenter", "create-ng-blue"]),
    ("방식 A. 인플레이스 (upgws-inplace)", ["cp-upgrade-inplace-1.36", "addon-inplace-vpc-cni", "addon-inplace-kube-proxy",
                                           "addon-inplace-coredns", "addon-inplace-eks-pod-identity-agent",
                                           "addon-inplace-metrics-server", "a-mng-rolling-upgrade-1.36"]),
    ("방식 B. 노드 그룹 Blue/Green", ["b-create-ng-green", "b-cordon-drain-blue", "b-delete-ng-blue"]),
    ("방식 C. Karpenter Drift", ["c-karpenter-drift-detect(observed)", "c-karpenter-drift-replace-4nodes(observed)"]),
    ("방식 D. EKS Auto Mode (upgws-auto)", ["cp-upgrade-auto-1.36", "d-auto-drift-detect(observed)",
                                           "d-auto-drift-replace-all(observed)", "d-auto-total-cp+nodes(observed)"]),
    ("방식 E. 클러스터 Blue/Green", ["e-traffic-shift"]),
    ("실패 시나리오", ["f1-mng-upgrade-pdb-blocked"]),
    ("롤백: Auto Mode (1.36 → 1.35)", ["cp-rollback-auto-1.35", "d-auto-rollback-insight-phase(observed)",
                                      "d-auto-rollback-nodes(observed)", "d-auto-rollback-controlplane(observed)"]),
    ("롤백: 일반 클러스터 (1.36 → 1.35)", ["rb-mng-1-35-to-1.35", "rb-ng-green-to-1.35", "rb-karpenter-drift(observed)",
                                       "addon-rollback-kube-proxy", "cp-rollback-inplace-1.35", "rb-total-inplace(observed)"]),
    ("마이그레이션: kind(온프레미스) → EKS", ["m-kind-create", "m-setup-velero-aws", "m-green-ebs-csi",
                                        "m-velero-install-source", "m-velero-install-target", "m-velero-backup",
                                        "m-velero-restore"]),
]
DESC = {
    "create-inplace": "클러스터 생성 (MNG 3대, 1.35)", "create-auto": "클러스터 생성 (Auto Mode, 1.35)",
    "create-green": "클러스터 생성 (MNG 2대, 1.37)", "install-karpenter": "Karpenter 1.15.4 설치 (CFN + Pod Identity + Helm)",
    "create-ng-blue": "노드 그룹 ng-blue-1-35 생성 (2대)",
    "cp-upgrade-inplace-1.36": "컨트롤 플레인 1.35 → 1.36", "addon-inplace-vpc-cni": "vpc-cni (이미 호환, 변경 없음)",
    "addon-inplace-kube-proxy": "kube-proxy v1.35.3 → v1.36.0", "addon-inplace-coredns": "coredns (변경 없음)",
    "addon-inplace-eks-pod-identity-agent": "eks-pod-identity-agent (변경 없음)", "addon-inplace-metrics-server": "metrics-server (변경 없음)",
    "a-mng-rolling-upgrade-1.36": "MNG 롤링 업그레이드 (3대, maxUnavailable 1)",
    "b-create-ng-green": "Green 노드 그룹 생성 (1.36, 2대)", "b-cordon-drain-blue": "Blue cordon + drain (2대)",
    "b-delete-ng-blue": "Blue 노드 그룹 삭제",
    "c-karpenter-drift-detect(observed)": "CP 완료 → 첫 Drift 교체 시작 (alias 버전 고정 상태)",
    "c-karpenter-drift-replace-4nodes(observed)": "Karpenter 노드 4대 교체 (budget nodes: 1)",
    "cp-upgrade-auto-1.36": "컨트롤 플레인 1.35 → 1.36", "d-auto-drift-detect(observed)": "CP 완료 → 첫 Drift 교체 시작",
    "d-auto-drift-replace-all(observed)": "노드 자동 교체 (app 4 + system 1)", "d-auto-total-cp+nodes(observed)": "전체 (CP 요청 → 모든 노드 1.36)",
    "e-traffic-shift": "가중치 100/0 → 50/50 → 0/100 → 롤백 100/0 (구간당 2분+)",
    "f1-mng-upgrade-pdb-blocked": "PDB 허용 중단 0 상태로 MNG 업그레이드 → 자동 원복 후 Failed",
    "cp-rollback-auto-1.35": "롤백 전체 (명령 1개)", "d-auto-rollback-insight-phase(observed)": "롤백 인사이트 점검 단계",
    "d-auto-rollback-nodes(observed)": "노드 자동 롤백 (4대, 클러스터 ACTIVE)", "d-auto-rollback-controlplane(observed)": "컨트롤 플레인 롤백 (UPDATING)",
    "rb-mng-1-35-to-1.35": "MNG mng-1-35 → 1.35 (3대)", "rb-ng-green-to-1.35": "MNG ng-green-1-36 → 1.35 (2대)",
    "rb-karpenter-drift(observed)": "Karpenter 노드 → 1.35 AMI ID (4대)", "addon-rollback-kube-proxy": "kube-proxy v1.36.0 → v1.35.3",
    "cp-rollback-inplace-1.35": "컨트롤 플레인 롤백 1.36 → 1.35", "rb-total-inplace(observed)": "롤백 작업 시간 합계 (노드 롤백 13분 21초 + CP 롤백 6분 55초, 대기 제외)",
    "m-kind-create": "kind 클러스터 생성 (control-plane 1 + worker 1)", "m-setup-velero-aws": "S3 버킷 + IAM 사용자 + Pod Identity",
    "m-green-ebs-csi": "EKS: EBS CSI 애드온 + Pod Identity", "m-velero-install-source": "Velero 설치 (kind)",
    "m-velero-install-target": "Velero 설치 (EKS, Pod Identity)", "m-velero-backup": "백업 (리소스 19개 + PV, Kopia)",
    "m-velero-restore": "복원 + 앱 기동 (StorageClass → gp3)",
}


def avail(r):
    if not r["probes"]:
        return "-"
    return "<br>".join(f'{k.replace(".log", "")}: **{v["availability"]}** ({v["fail"]}/{v["requests"]})'
                       for k, v in r["probes"].items())


out = ["# 실측 결과 (2026-12-13, us-east-1)", "",
       "- 시간: `results/timings.csv` (`scripts/timeit.sh`로 기록, `(observed)`는 이벤트·노드 타임라인에서 계산)",
       "- 가용성: 프로버 로그에서 계산한 값. 형식은 `대상: 가용성 (실패 수/요청 수)`. api = 컨트롤 플레인 `/readyz`, web* = 클러스터 내부 서비스 HTTP",
       "- 로그: `results/logs/`, 프로버: `results/probe/`, 화면: `results/screenshots/`", ""]
for g, labels in GROUPS:
    out += [f"## {g}", "", "| 단계 | 소요 시간 | 가용성 |", "|---|---|---|"]
    for lb in labels:
        r = by.get(lb)
        if r:
            out.append(f'| {DESC.get(lb, lb)} | {r["duration_hms"]} | {avail(r)} |')
    out.append("")
    if g.startswith("방식 E"):
        out += ["| 가중치 (Blue/Green) | Blue 응답 | Green 응답 | 실패 |", "|---|---|---|---|"]
        for p in bg:
            t = max(p["blue"] + p["green"], 1)
            out.append(f'| {p["label"]} | {p["blue"]} ({p["blue"] * 100 / t:.1f}%) | {p["green"]} ({p["green"] * 100 / t:.1f}%) | {p["fail"]} |')
        out += ["", "> 가중치 변경 직후에는 DNS 반영 지연으로 이전 대상 응답이 일부 섞입니다 (새 대상 첫 응답: 변경 제출 후 0~9초).", ""]
out += ["## 실패 시나리오 결과", "",
        "| # | 시나리오 | 결과 |", "|---|---|---|",
        "| F1 | PDB minAvailable=4 / replicas 4 상태로 MNG 업그레이드 | 22분간 축출 재시도 → 기존 노드 uncordon·새 노드 제거(자동 원복) → `PodEvictionFailure`로 Failed. 노드 그룹 1.35 유지, 서비스 100% |",
        "| F2 | 1.35 클러스터에 kube-proxy v1.37 지정 | `InvalidParameterException: Addon version specified is not supported` |",
        "| F3 | 처음부터 1.35인 클러스터를 1.34로 | `Cluster is not eligible for rollback ... Only single rollback from N to N-1 is allowed` |",
        "| F4 | Velero로 hostPath PV 백업 | 백업 Completed + 경고 1건, PV 데이터 누락 → `volumeType: local`로 해결 |", "",
        "## 주요 발견", "",
        "1. **EKS 컨트롤 플레인 롤백(N→N-1, 7일 이내)**이 지원됩니다. Auto Mode는 노드까지 자동으로 롤백하고, 일반 클러스터는 MNG·Karpenter 노드와 kube-proxy를 먼저 되돌려야 합니다.",
        "2. Karpenter `alias: al2023@vYYYYMMDD` 고정도 **컨트롤 플레인 버전이 바뀌면 Drift**가 일어납니다. 교체 시점을 제어하려면 `id:`로 고정하세요. `id:`를 쓸 때는 `amiFamily`가 필수입니다.",
        "3. MNG 업그레이드가 PDB 때문에 실패하면 **노드 그룹이 자동으로 원복**됩니다. 대신 30분 넘게 지연됩니다.",
        "4. Auto Mode 컨트롤 플레인 업그레이드는 일반 클러스터보다 오래 걸렸지만(11분 46초 vs 5분 46초), 노드 교체까지 포함한 사용자 작업은 명령 1개였습니다.",
        "5. Velero 파일 시스템 백업은 **hostPath PV를 경고만 남기고 건너뜁니다**. 온프레미스 마이그레이션에서 데이터가 누락될 수 있습니다.",
        "6. brew로 설치한 Velero CLI의 기본 이미지 태그(`1.19.0`)는 존재하지 않으므로 `--image velero/velero:v1.19.0`을 지정해야 합니다.", ""]
(ROOT / "results/RESULTS.md").write_text("\n".join(out))
print("results/RESULTS.md written")
