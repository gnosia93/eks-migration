"""터미널 출력 화면 캡처 도구: 명령과 출력을 터미널 스타일 PNG 로 렌더링합니다.

사용법:
  python term-shot.py <출력.png> <제목> <명령문자열> <출력텍스트파일 | ->
"""
import html
import sys
from playwright.sync_api import sync_playwright

out, title, cmd, src = sys.argv[1:5]
text = sys.stdin.read() if src == "-" else open(src, encoding="utf-8", errors="replace").read()
import subprocess
acct = subprocess.check_output(["aws", "sts", "get-caller-identity", "--query", "Account", "--output", "text"]).decode().strip()
text = text.replace(acct, "111122223333")
cmd = cmd.replace(acct, "111122223333")
lines = text.rstrip("\n").splitlines()
if len(lines) > 60:
    lines = lines[:28] + ["   ... (생략) ..."] + lines[-28:]
body = html.escape("\n".join(lines))
page = f"""<html><head><meta charset="utf-8"><style>
body{{margin:0;background:#e8eaed;font-family:-apple-system,'Apple SD Gothic Neo',sans-serif}}
.win{{margin:24px;border-radius:10px;overflow:hidden;box-shadow:0 8px 30px rgba(0,0,0,.25);display:inline-block;min-width:1100px}}
.bar{{background:#3a3d41;padding:10px 14px;color:#cfd2d6;font-size:13px}}
.dot{{display:inline-block;width:12px;height:12px;border-radius:6px;margin-right:6px}}
pre{{margin:0;background:#1e1f22;color:#d4d4d4;padding:16px 20px;font:13px/1.45 'D2Coding','Menlo','Apple SD Gothic Neo',monospace;white-space:pre-wrap;max-width:1500px}}
.cmd{{color:#7ee787}}</style></head><body><div class="win">
<div class="bar"><span class="dot" style="background:#ff5f57"></span><span class="dot" style="background:#febc2e"></span><span class="dot" style="background:#28c840"></span>&nbsp; {html.escape(title)}</div>
<pre><span class="cmd">$ {html.escape(cmd)}</span>
{body}</pre></div></body></html>"""
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=True)
    pg = b.new_page(viewport={"width": 1600, "height": 400}, device_scale_factor=1.5)
    pg.set_content(page)
    pg.locator(".win").screenshot(path=out)
    b.close()
print(out)
