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
    creds = None
    if CACHE.exists():
        c = json.loads(CACHE.read_text())
        if c["exp"] - time.time() > 600:
            creds = c
    if creds is None:
        out = subprocess.check_output([
            "aws", "sts", "get-federation-token", "--name", "upgws-shot",
            "--duration-seconds", "43200", "--policy", json.dumps(POLICY),
            "--output", "json"])
        cr = json.loads(out)["Credentials"]
        session = json.dumps({"sessionId": cr["AccessKeyId"],
                              "sessionKey": cr["SecretAccessKey"],
                              "sessionToken": cr["SessionToken"]})
        q = urllib.parse.urlencode({"Action": "getSigninToken", "Session": session})
        tok = json.loads(urllib.request.urlopen(
            "https://signin.aws.amazon.com/federation?" + q).read())["SigninToken"]
        creds = {"token": tok, "exp": time.time() + 43200}
        CACHE.write_text(json.dumps(creds))
        CACHE.chmod(0o600)
    q = urllib.parse.urlencode({
        "Action": "login", "Issuer": "eks-upgrade-workshop",
        "Destination": "https://us-east-1.console.aws.amazon.com" + destination,
        "SigninToken": creds["token"]})
    return "https://signin.aws.amazon.com/federation?" + q


def main():
    out, dest = sys.argv[1], sys.argv[2]
    wait = int(sys.argv[3]) if len(sys.argv) > 3 and sys.argv[3].isdigit() else 15
    full = "--full" in sys.argv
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
                    'button:has-text("다음")', 'button:has-text("닫기")',
                    'button[aria-label="Close"]', 'button[aria-label="닫기"]']:
            try:
                for _ in range(4):
                    pg.locator(sel).first.click(timeout=800)
            except Exception:
                pass
        pg.wait_for_timeout(1500)
        pg.screenshot(path=out, full_page=full)
        b.close()
    print(out)


if __name__ == "__main__":
    main()
