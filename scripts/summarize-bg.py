"""Blue/Green 클라이언트 로그를 가중치 구간별로 집계 (results/bg-phases.json)."""
import json
import re
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
log = (ROOT / "results/logs/e-traffic-shift.log").read_text()
day = "2026-12-12"
ch = [(int(datetime.strptime(f"{day} {t}", "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc).timestamp()), int(b), int(g))
      for t, b, g in re.findall(r"(\d\d:\d\d:\d\d) weights blue=(\d+) green=(\d+)", log)]
end = int(datetime.strptime(re.search(r"end (\S+)", log).group(1), "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).timestamp())
# 로그 시각은 INSYNC 확인 시각. 실제 변경 제출 시각 = 이전 단계 INSYNC + 120초 (bg-run 시나리오의 sleep)
ch = [ch[0]] + [(ch[i - 1][0] + 120, b, g) for i, (_, b, g) in enumerate(ch) if i > 0]
rows = [l.split() for l in open(ROOT / "results/probe/bg-client.log") if l[:1].isdigit()]
out = []
for i, (t, b, g) in enumerate(ch):
    t2 = ch[i + 1][0] if i + 1 < len(ch) else end
    seg = [r for r in rows if t <= int(r[0]) < t2]
    blue = sum(1 for r in seg if r[1] == "OK" and "blue" in r[2])
    green = sum(1 for r in seg if r[1] == "OK" and "green" in r[2])
    fail = sum(1 for r in seg if r[1] == "FAIL")
    # 가중치 변경 제출 후 새 목표 쪽이 처음 응답한 시각까지 (DNS 반영 지연)
    target = "green" if g > b else "blue"
    first = next((int(r[0]) - t for r in seg if r[1] == "OK" and target in r[2]), None)
    out.append({"label": f"Blue {b} / Green {g}", "start": t, "end": t2, "blue": blue, "green": green,
                "fail": fail, "first_target_response_sec": first})
(ROOT / "results/bg-phases.json").write_text(json.dumps(out, ensure_ascii=False, indent=2))
for o in out:
    tot = o["blue"] + o["green"]
    print(f'{o["label"]:<22} blue={o["blue"]:>4} ({o["blue"]*100/max(tot,1):5.1f}%) green={o["green"]:>4} ({o["green"]*100/max(tot,1):5.1f}%) fail={o["fail"]}')
