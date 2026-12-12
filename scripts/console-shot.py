"""AWS 콘솔 화면 캡처 도구.

STS 페더레이션 토큰(읽기 전용 정책)으로 콘솔 로그인 URL 을 만들고,
Playwright(로컬 Google Chrome)로 지정한 페이지를 캡처합니다.

사용법:
  python console-shot.py <출력.png> <콘솔 URL 경로> [대기초] [--full]
예:
  python console-shot.py out.png "/eks/home?region=us-east-1#/clusters/upgws-inplace" 15
"""
import json
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

CACHE = Path(__file__).resolve().parent.parent / "results" / ".signin-cache.json"
POLICY = {
    "Version": "2012-10-17",
    "Statement": [{
        "Effect": "Allow",
        "Action": [
            "eks:Describe*", "eks:List*", "eks:AccessKubernetesApi",
            "ec2:Describe*", "autoscaling:Describe*",
            "cloudformation:Describe*", "cloudformation:List*", "cloudformation:Get*",
            "iam:Get*", "iam:List*", "cloudwatch:Get*", "cloudwatch:List*",
            "cloudwatch:Describe*", "logs:Describe*", "logs:Get*",
            "elasticloadbalancing:Describe*", "ssm:Get*", "ssm:Describe*",
            "health:Describe*", "servicequotas:Get*", "servicequotas:List*",
        ],
        "Resource": "*",
    }],
}


def signin_url(destination: str) -> str:
    """페더레이션 자격 증명은 캐시하고, 로그인 토큰(1회용)은 매번 새로 발급."""
    creds = None
    if CACHE.exists():
        c = json.loads(CACHE.read_text())
        if c.get("exp", 0) - time.time() > 600 and "session" in c:
            creds = c
    if creds is None:
        out = subprocess.check_output([
            "aws", "sts", "get-federation-token", "--name", "upgws-shot",
            "--duration-seconds", "43200", "--policy", json.dumps(POLICY),
            "--output", "json"])
        cr = json.loads(out)["Credentials"]
        creds = {"session": json.dumps({"sessionId": cr["AccessKeyId"],
                                        "sessionKey": cr["SecretAccessKey"],
                                        "sessionToken": cr["SessionToken"]}),
                 "exp": time.time() + 43200}
        CACHE.write_text(json.dumps(creds))
        CACHE.chmod(0o600)
    q = urllib.parse.urlencode({"Action": "getSigninToken", "Session": creds["session"]})
    tok = json.loads(urllib.request.urlopen(
        "https://signin.aws.amazon.com/federation?" + q).read())["SigninToken"]
    q = urllib.parse.urlencode({
        "Action": "login", "Issuer": "eks-upgrade-workshop",
        "Destination": "https://us-east-1.console.aws.amazon.com" + destination,
        "SigninToken": tok})
    return "https://signin.aws.amazon.com/federation?" + q


def main():
    out, dest = sys.argv[1], sys.argv[2]
    wait = int(sys.argv[3]) if len(sys.argv) > 3 and sys.argv[3].isdigit() else 15
    full = "--full" in sys.argv
    # --click "탭 이름" : 캡처 전에 해당 텍스트를 가진 탭/버튼 클릭 (여러 번 지정 가능)
    clicks = [sys.argv[i + 1] for i, a in enumerate(sys.argv) if a == "--click"]
    with sync_playwright() as p:
        profile = CACHE.parent / ".chrome-profile"
        b = p.chromium.launch_persistent_context(
            str(profile), channel="chrome", headless=True,
            viewport={"width": 1600, "height": 1000}, locale="ko-KR")
        pg = b.new_page()
        pg.goto(signin_url(dest), wait_until="domcontentloaded", timeout=90000)
        pg.wait_for_timeout(wait * 1000)
        # 쿠키/알림 배너 닫기 시도
        pg.keyboard.press("Escape")
        for sel in ['button:has-text("Accept")', 'button:has-text("수락")',
                    'button:has-text("다음")', 'button:has-text("닫기")', 'button:has-text("완료")',
                    'button[aria-label="Close"]', 'button[aria-label="닫기"]']:
            try:
                for _ in range(4):
                    pg.locator(sel).first.click(timeout=800)
            except Exception:
                pass
        pg.wait_for_timeout(1500)
        for c in clicks:
            try:
                pg.get_by_role("tab", name=c).first.click(timeout=5000)
            except Exception:
                pg.get_by_text(c, exact=True).first.click(timeout=5000)
            pg.wait_for_timeout(6000)
        # 계정 ID 마스킹 (공개 저장소용)
        acct = subprocess.check_output(["aws", "sts", "get-caller-identity", "--query", "Account",
                                        "--output", "text"]).decode().strip()
        dashed = f"{acct[:4]}-{acct[4:8]}-{acct[8:]}"
        pg.evaluate("""([a, d]) => {
          const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
          let n; while ((n = w.nextNode())) {
            n.nodeValue = n.nodeValue.split(a).join('111122223333').split(d).join('1111-2222-3333');
          }
          document.querySelectorAll('input,textarea').forEach(e => {
            e.value = e.value.split(a).join('111122223333'); });
        }""", [acct, dashed])
        pg.screenshot(path=out, full_page=full)
        b.close()
    print(out)


if __name__ == "__main__":
    main()
