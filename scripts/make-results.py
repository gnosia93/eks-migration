"""results/timings.csv 와 프로버 로그로 결과 요약 표(results/summary.json)를 생성합니다.

각 측정 구간(label)에 대해 관련 프로버 로그의 가용성을 계산합니다.
사용법: python3 scripts/make-results.py
"""
import csv
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
P = ROOT / "results" / "probe"

# label 접두사 -> 해당 구간에 같이 볼 프로버 로그
PROBES = {
    "cp-upgrade-inplace": ["inplace-api.log", "inplace-web.log", "inplace-web-kp.log", "inplace-web-b.log"],
    "cp-rollback-inplace": ["inplace-api.log", "inplace-web.log", "inplace-web-kp.log", "inplace-web-b.log"],
    "addon-inplace": ["inplace-web.log"],
    "addon-rollback": ["inplace-web.log"],
    "a-mng": ["inplace-web.log"],
    "f1-": ["inplace-web.log"],
    "rb-": ["inplace-web.log", "inplace-web-kp.log", "inplace-web-b.log"],
    "b-cordon": ["inplace-web-b.log"],
    "c-karpenter": ["inplace-web-kp.log"],
    "cp-upgrade-auto": ["auto-api.log", "auto-web.log"],
    "d-auto": ["auto-web.log"],
    "cp-rollback-auto": ["auto-api.log", "auto-web.log"],
    "e-traffic": ["bg-client.log"],
}


def ts(s):
    return int(datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).timestamp())


def summarize(log, s, e):
    f = P / log
    if not f.exists():
        return None
    out = subprocess.check_output(["python3", str(ROOT / "scripts" / "summarize-probe.py"),
                                   str(f), str(s), str(e)]).decode().strip()
    d = {}
    for kv in out.split():
        if "=" in kv:
            k, v = kv.split("=", 1)
            d[k] = v
    return d


rows = []
for r in csv.DictReader(open(ROOT / "results" / "timings.csv")):
    s, e = ts(r["start_utc"]), ts(r["end_utc"])
    probes = {}
    for prefix, logs in PROBES.items():
        if r["label"].startswith(prefix):
            for lg in logs:
                d = summarize(lg, s, e)
                if d and d.get("requests", "0") != "0":
                    probes[lg] = d
    rows.append({**r, "probes": probes})

(ROOT / "results" / "summary.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2))
for r in rows:
    pr = "; ".join(f"{k}: {v['availability']} (fail {v['fail']}/{v['requests']}, outage {v['longest_outage_sec']}s)"
                   for k, v in r["probes"].items())
    print(f"{r['label']:<45} {r['duration_hms']}  rc={r['exit_code']}  {pr}")
