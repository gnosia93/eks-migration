"""프로버 로그 요약.

로그 형식: <epoch> OK|FAIL [...]
출력: 요청 수, 실패 수, 가용성(%), 최장 연속 장애(해당 초에 OK 가 하나도 없는 연속 초), 최대 샘플 공백
사용법: python3 summarize-probe.py <logfile> [start_epoch] [end_epoch]
"""
import sys
from collections import defaultdict

log = sys.argv[1]
s = int(sys.argv[2]) if len(sys.argv) > 2 else 0
e = int(sys.argv[3]) if len(sys.argv) > 3 else 10**10
sec = defaultdict(lambda: [0, 0])  # epoch -> [ok, fail]
for line in open(log, errors="replace"):
    p = line.split()
    if len(p) < 2 or not p[0].isdigit() or p[1] not in ("OK", "FAIL"):
        continue
    t = int(p[0])
    if s <= t <= e:
        sec[t][0 if p[1] == "OK" else 1] += 1
if not sec:
    print("requests=0 (no samples)")
    sys.exit()
n = sum(a + b for a, b in sec.values())
f = sum(b for _, b in sec.values())
ts = sorted(sec)
gap = max((b - a for a, b in zip(ts, ts[1:])), default=0)
bad = sorted(t for t, (o, fl) in sec.items() if fl and not o)
longest = run = 0
prev = None
for t in bad:
    run = run + 1 if prev is not None and t == prev + 1 else 1
    longest = max(longest, run)
    prev = t
print(f"requests={n} fail={f} availability={(n - f) * 100 / n:.3f}% "
      f"longest_outage_sec={longest} max_sample_gap_sec={gap}")
