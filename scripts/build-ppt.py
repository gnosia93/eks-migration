"""EKS 업그레이드 & 마이그레이션 워크샵 발표 자료 생성.

입력: results/summary.json, results/bg-phases.json, results/screenshots/*.png
출력: presentation/eks-upgrade-workshop.pptx
사용법: ~/.venvs/upgws/bin/python scripts/build-ppt.py
"""
import json
from pathlib import Path

from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION, XL_LABEL_POSITION
from pptx.enum.shapes import MSO_SHAPE, MSO_CONNECTOR
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.oxml.ns import qn
from pptx.util import Inches, Pt, Emu
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
SHOT = ROOT / "results" / "screenshots"
OUT = ROOT / "presentation" / "eks-upgrade-workshop.pptx"

FONT = "Apple SD Gothic Neo"
NAVY = RGBColor(0x0F, 0x1B, 0x2D)
ORANGE = RGBColor(0xFF, 0x99, 0x00)
INK = RGBColor(0x19, 0x19, 0x19)
INK2 = RGBColor(0x66, 0x66, 0x66)
LINE = RGBColor(0xD9, 0xDC, 0xE1)
PALE = RGBColor(0xF3, 0xF5, 0xF8)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
BLUE = RGBColor(0x25, 0x7D, 0xE0)    # 데이터 시리즈 1 (Blue 클러스터)
GREEN = RGBColor(0x00, 0x8A, 0x17)   # 데이터 시리즈 2 (Green 클러스터)
GOOD = RGBColor(0x0A, 0x7D, 0x32)
WARN = RGBColor(0xB2, 0x5E, 0x00)
BAD = RGBColor(0xC6, 0x28, 0x28)

summary = {r["label"]: r for r in json.loads((ROOT / "results/summary.json").read_text())}
bg = json.loads((ROOT / "results/bg-phases.json").read_text())

prs = Presentation()
prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
BLANK = prs.slide_layouts[6]
W, H = prs.slide_width, prs.slide_height


# ---------- helpers ----------
def font(run, size=16, bold=False, color=INK, name=FONT):
    f = run.font
    f.size, f.bold, f.color.rgb, f.name = Pt(size), bold, color, name
    rpr = run._r.get_or_add_rPr()
    for tag in ("a:ea", "a:cs"):
        el = rpr.find(qn(tag))
        if el is None:
            el = rpr.makeelement(qn(tag), {})
            rpr.append(el)
        el.set("typeface", name)


def text(slide, x, y, w, h, content, size=16, color=INK, bold=False, align=PP_ALIGN.LEFT,
         anchor=MSO_ANCHOR.TOP, spacing=1.15):
    """content: str 또는 [(text, level, {opts})...]"""
    tb = slide.shapes.add_textbox(x, y, w, h)
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    tf.margin_left = tf.margin_right = Inches(0.05)
    items = content if isinstance(content, list) else [(content, 0, {})]
    for i, it in enumerate(items):
        if isinstance(it, str):
            it = (it, 0, {})
        t, lvl, o = (it + ({},))[:3] if len(it) == 2 else it
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        p.line_spacing = spacing
        p.space_after = Pt(o.get("after", 6))
        bullet = o.get("bullet", lvl > 0 or isinstance(content, list))
        prefix = ("•  " if lvl <= 1 else "–  ") if bullet and not o.get("nobullet") else ""
        if lvl > 1:
            p.level = 1
        r = p.add_run()
        r.text = ("    " * max(lvl - 1, 0)) + prefix + t
        font(r, o.get("size", size - (2 if lvl > 1 else 0)), o.get("bold", bold), o.get("color", color))
    return tb


def rect(slide, x, y, w, h, fill=PALE, line=None, shape=MSO_SHAPE.RECTANGLE, radius=None):
    s = slide.shapes.add_shape(shape, x, y, w, h)
    s.fill.solid()
    s.fill.fore_color.rgb = fill
    if line is None:
        s.line.fill.background()
    else:
        s.line.color.rgb = line
        s.line.width = Pt(1)
    s.shadow.inherit = False
    if radius is not None and shape == MSO_SHAPE.ROUNDED_RECTANGLE:
        s.adjustments[0] = radius
    return s


def box(slide, x, y, w, h, title, body, fill=PALE, title_color=NAVY, size=13, line=None):
    rect(slide, x, y, w, h, fill=fill, line=line, shape=MSO_SHAPE.ROUNDED_RECTANGLE, radius=0.06)
    text(slide, x + Inches(0.15), y + Inches(0.1), w - Inches(0.3), Inches(0.45), title, 15, title_color, True)
    text(slide, x + Inches(0.15), y + Inches(0.55), w - Inches(0.3), h - Inches(0.6), body, size)


def header(slide, title, section=None, num=None):
    rect(slide, 0, 0, W, Inches(0.95), fill=NAVY)
    rect(slide, 0, Inches(0.95), W, Inches(0.05), fill=ORANGE)
    text(slide, Inches(0.5), Inches(0.15), Inches(11), Inches(0.7), title, 26, WHITE, True, anchor=MSO_ANCHOR.MIDDLE)
    if section:
        text(slide, Inches(9.3), Inches(0.15), Inches(3.6), Inches(0.7), section, 12,
             RGBColor(0xB8, 0xC4, 0xD6), align=PP_ALIGN.RIGHT, anchor=MSO_ANCHOR.MIDDLE)
    n = len(prs.slides)
    text(slide, Inches(12.3), Inches(7.05), Inches(0.9), Inches(0.35), str(n), 10, INK2, align=PP_ALIGN.RIGHT)


def table(slide, x, y, w, rows, col_w=None, size=12, row_h=0.38, header_fill=NAVY, first_col_bold=True,
          cell_colors=None):
    nr, nc = len(rows), len(rows[0])
    gt = slide.shapes.add_table(nr, nc, x, y, w, Inches(row_h * nr))
    t = gt.table
    if col_w:
        tot = sum(col_w)
        for i, cw in enumerate(col_w):
            t.columns[i].width = Emu(int(w * cw / tot))
    for r in range(nr):
        t.rows[r].height = Inches(min(row_h, 0.45) if r == 0 else row_h)
        for c in range(nc):
            cell = t.cell(r, c)
            cell.margin_left = cell.margin_right = Inches(0.06)
            cell.margin_top = cell.margin_bottom = Inches(0.03)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            val = rows[r][c]
            tf = cell.text_frame
            tf.word_wrap = True
            lines = str(val).split("\n")
            for i, ln in enumerate(lines):
                p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
                run = p.add_run()
                run.text = ln
                if r == 0:
                    font(run, size, True, WHITE)
                else:
                    clr = INK
                    if cell_colors and (r, c) in cell_colors:
                        clr = cell_colors[(r, c)]
                    font(run, size, c == 0 and first_col_bold, clr)
            cell.fill.solid()
            cell.fill.fore_color.rgb = header_fill if r == 0 else (WHITE if r % 2 else PALE)
    return t


def image(slide, path, x, y, w, h, border=True):
    path = Path(path)
    if not path.exists():
        rect(slide, x, y, w, h, fill=PALE, line=LINE)
        text(slide, x, y, w, h, f"(이미지 없음: {path.name})", 12, INK2, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
        return
    iw, ih = Image.open(path).size
    scale = min(w / iw, h / ih)
    pw, ph = int(iw * scale), int(ih * scale)
    pic = slide.shapes.add_picture(str(path), x + (w - pw) // 2, y + (h - ph) // 2, pw, ph)
    if border:
        pic.line.color.rgb = LINE
        pic.line.width = Pt(0.75)
    return pic


def notes(slide, s):
    slide.notes_slide.notes_text_frame.text = s


def dur(label):
    r = summary.get(label)
    if not r:
        return "-"
    s = int(r["duration_sec"])
    return f"{s // 60}분 {s % 60:02d}초" if s >= 60 else f"{s}초"


def avail(label, probe=None):
    r = summary.get(label)
    if not r or not r["probes"]:
        return "-"
    ps = r["probes"]
    if probe:
        p = ps.get(probe)
        return f'{float(p["availability"].rstrip("%")):.2f}%' if p else "-"
    vals = [float(p["availability"].rstrip("%")) for k, p in ps.items() if "api" not in k]
    return f"{min(vals):.2f}%" if vals else "-"


def minutes(label):
    r = summary.get(label)
    return round(int(r["duration_sec"]) / 60, 1) if r else 0


def slide(title, section=None):
    s = prs.slides.add_slide(BLANK)
    header(s, title, section)
    return s


L, T = Inches(0.5), Inches(1.25)
CW = W - Inches(1.0)

# ---------- 1. 표지 ----------
s = prs.slides.add_slide(BLANK)
rect(s, 0, 0, W, H, fill=NAVY)
rect(s, Inches(0.8), Inches(3.55), Inches(1.4), Inches(0.08), fill=ORANGE)
text(s, Inches(0.8), Inches(1.7), Inches(11.5), Inches(1.0), "Amazon EKS 버전 업그레이드 & 마이그레이션", 40, WHITE, True)
text(s, Inches(0.8), Inches(2.65), Inches(11.5), Inches(0.8),
     "5가지 업그레이드 방식 · EKS Auto Mode · 실패와 롤백 · 타 환경에서 EKS로", 22, RGBColor(0xD0, 0xD8, 0xE4))
text(s, Inches(0.8), Inches(3.9), Inches(11.5), Inches(1.4), [
    ("실제 AWS 계정(us-east-1)에서 실행하고 소요 시간·가용성을 측정한 핸즈온 워크샵", 0, {"nobullet": True, "color": WHITE}),
    ("EKS 1.35 → 1.36 (인플레이스 / Auto Mode) · 1.35 → 1.37 (클러스터 Blue/Green) · kind → EKS (Velero)", 0,
     {"nobullet": True, "color": RGBColor(0xB8, 0xC4, 0xD6), "size": 15}),
], 18)
text(s, Inches(0.8), Inches(6.6), Inches(8), Inches(0.4), "2026-12 · github.com/gnosia93/eks-migration", 13,
     RGBColor(0x8A, 0x9B, 0xB3))

# ---------- 2. 목차 ----------
s = slide("목차")
items = [
    ("01", "업그레이드 기본 개념", "지원 정책 · 순서 · 버전 차이 · 영향"),
    ("02", "사전 점검", "Upgrade Insights · 애드온 · PDB · IP"),
    ("03", "업그레이드 방식 A~E (실측)", "인플레이스 · 노드 그룹 B/G · Karpenter · Auto Mode · 클러스터 B/G"),
    ("04", "실패 시 운영 영향", "실제로 재현한 실패 시나리오 4가지"),
    ("05", "롤백", "EKS 버전 롤백 (N→N-1) · Auto Mode 롤백 실측"),
    ("06", "방식별 비교와 선택 가이드", "시간 · 영향 · 롤백 · 비용"),
    ("07", "타 클라우드·온프레미스 → EKS", "절차 · 매핑 · 아키텍처 · Velero 실습"),
]
for i, (n, t, d) in enumerate(items):
    y = T + Inches(0.08 + i * 0.8)
    text(s, L + Inches(0.3), y, Inches(1.0), Inches(0.6), n, 26, ORANGE, True)
    text(s, L + Inches(1.3), y, Inches(5), Inches(0.4), t, 20, INK, True)
    text(s, L + Inches(1.3), y + Inches(0.38), Inches(10), Inches(0.35), d, 13, INK2)

# ---------- 3. 지원 정책 ----------
s = slide("왜 정기적으로 업그레이드해야 하나", "01 기본 개념")
table(s, L, T + Inches(0.1), Inches(6.3), [
    ["구분", "기간", "컨트롤 플레인 비용"],
    ["표준 지원", "출시 후 14개월", "$0.10 / 시간"],
    ["연장 지원", "+12개월", "$0.60 / 시간 (6배)"],
    ["연장 지원 종료", "—", "EKS가 강제 자동 업그레이드"],
], [1.3, 1.4, 2], size=13, row_h=0.5)
text(s, Inches(7.1), T + Inches(0.1), Inches(5.75), Inches(2.4), [
    "쿠버네티스는 1년에 3번 마이너 버전을 냅니다 → 분기마다 한 번꼴로 업그레이드",
    "연장 지원 종료 시 컨트롤 플레인만 강제 업그레이드되고 노드·애드온은 그대로라 skew 장애 위험",
    "upgradePolicy.supportType=STANDARD 로 두면 연장 지원 비용 없이 표준 지원 종료 시 자동 업그레이드",
], 14)
image(s, SHOT / "00-eks-versions.png", L, T + Inches(2.55), CW, Inches(3.2))
text(s, L, T + Inches(5.8), CW, Inches(0.4), "실습 시점(2026-12) us-east-1 지원 버전: 1.32~1.37 (1.32~1.34는 연장 지원)", 11, INK2)

# ---------- 4. 순서와 skew ----------
s = slide("업그레이드 순서와 버전 차이(skew) 규칙", "01 기본 개념")
steps = [("① 사전 점검", "Insights · 사용 중단 API\n애드온 · PDB · IP"), ("② 컨트롤 플레인", "한 번에 1단계\n1.35 → 1.36"),
         ("③ 애드온", "VPC CNI · kube-proxy\nCoreDNS · CSI"), ("④ 데이터 플레인", "MNG · Karpenter\nAuto Mode · Fargate"),
         ("⑤ 검증", "컨트롤러 · 앱\n모니터링")]
bw, gap = Inches(2.2), Inches(0.28)
for i, (t, d) in enumerate(steps):
    x = L + i * (bw + gap)
    rect(s, x, T + Inches(0.2), bw, Inches(1.6), fill=PALE if i != 1 else RGBColor(0xFF, 0xF4, 0xE0),
         shape=MSO_SHAPE.ROUNDED_RECTANGLE, radius=0.08)
    text(s, x, T + Inches(0.3), bw, Inches(0.5), t, 17, NAVY, True, align=PP_ALIGN.CENTER)
    text(s, x, T + Inches(0.85), bw, Inches(0.9), d, 12, INK2, align=PP_ALIGN.CENTER)
    if i < len(steps) - 1:
        a = s.shapes.add_shape(MSO_SHAPE.RIGHT_ARROW, x + bw + Inches(0.03), T + Inches(0.85), Inches(0.22), Inches(0.3))
        a.fill.solid(); a.fill.fore_color.rgb = ORANGE; a.line.fill.background()
box(s, L, T + Inches(2.2), Inches(6.0), Inches(3.6), "버전 차이(skew) 규칙", [
    "kubelet은 kube-apiserver보다 최대 3단계 낮아도 됨 (1.28+)",
    "노드가 컨트롤 플레인보다 높으면 안 됨 → 항상 CP 먼저",
    "kube-proxy는 apiserver보다 높으면 안 됨",
    "컨트롤 플레인은 1단계씩만: 1.33→1.36이면 3번 수행",
    "여러 단계를 건너뛰려면 → 클러스터 Blue/Green",
], size=14)
box(s, L + Inches(6.3), T + Inches(2.2), Inches(6.0), Inches(3.6), "업그레이드가 미치는 영향", [
    "컨트롤 플레인: API 서버 롤링 교체 → watch 재연결. 실행 중인 Pod는 영향 없음",
    "애드온: DaemonSet 롤링. 기존 Pod 네트워크 유지",
    "노드 교체: 모든 Pod 재시작 → PDB · replicas ≥ 2 · readinessProbe · preStop 이 무중단을 좌우",
    "실측: 모든 단계에서 서비스 가용성 100% (PDB + preStop 설정 시)",
], size=14)

# ---------- 5. 방식 개요 ----------
s = slide("EKS 업그레이드 5가지 방식", "03 업그레이드 방식")
methods = [
    ("A", "인플레이스", "CP → 애드온 → MNG 롤링", "가장 일반적"),
    ("B", "노드 그룹 Blue/Green", "새 노드 그룹 생성 → cordon/drain", "노드 롤백이 즉시"),
    ("C", "Karpenter Drift", "AMI 변경 감지 → 자동 교체", "budget으로 속도 제어"),
    ("D", "EKS Auto Mode", "CP만 올리면 노드·애드온 자동", "운영 부담 최소"),
    ("E", "클러스터 Blue/Green", "새 클러스터 + DNS 가중치 전환", "버전 건너뛰기 · 즉시 롤백"),
]
cw = (CW - Inches(0.2) * 4) / 5
for i, (k, t, d, p) in enumerate(methods):
    x = L + i * (cw + Inches(0.2))
    y = T + Inches(0.3)
    rect(s, x, y, cw, Inches(4.9), fill=PALE, shape=MSO_SHAPE.ROUNDED_RECTANGLE, radius=0.05)
    rect(s, x, y, cw, Inches(0.08), fill=ORANGE if k == "D" else NAVY)
    text(s, x, y + Inches(0.3), cw, Inches(0.9), k, 44, ORANGE if k == "D" else NAVY, True, align=PP_ALIGN.CENTER)
    text(s, x + Inches(0.1), y + Inches(1.35), cw - Inches(0.2), Inches(0.8), t, 18, INK, True, align=PP_ALIGN.CENTER)
    text(s, x + Inches(0.15), y + Inches(2.3), cw - Inches(0.3), Inches(1.2), d, 13, INK2, align=PP_ALIGN.CENTER)
    text(s, x + Inches(0.15), y + Inches(3.7), cw - Inches(0.3), Inches(0.9), p, 13, NAVY, True, align=PP_ALIGN.CENTER)

# ---------- 6. 실습 환경 ----------
s = slide("실습 환경과 측정 방법", "03 업그레이드 방식")
table(s, L, T + Inches(0.1), Inches(7.2), [
    ["클러스터", "구성", "시나리오", "생성 시간"],
    ["upgws-inplace", "MNG 3대 + 노드 그룹 B/G 2대\n+ Karpenter 4대", "A · B · C · 롤백 · F1~F3", dur("create-inplace")],
    ["upgws-auto", "EKS Auto Mode\n(사용자 NodePool app)", "D · Auto Mode 롤백", dur("create-auto")],
    ["upgws-green", "MNG 2대 (1.37)", "E · 마이그레이션 타깃", dur("create-green")],
], [1.4, 2.2, 1.9, 1.1], size=12, row_h=0.62)
box(s, Inches(8.0), T + Inches(0.1), Inches(4.85), Inches(5.6), "가용성 측정", [
    "서비스 프로버 (클러스터 내부): 0.5초마다 HTTP 호출, 2개 replica + anti-affinity",
    "API 프로버: 2초마다 /readyz",
    "노드 버전 타임라인: 15초마다 버전 분포 기록",
    "B/G 클라이언트: 권한 네임서버에 직접 질의 → 응답 클러스터 기록",
    "모든 단계 시간: scripts/timeit.sh → results/timings.csv",
], size=13)
text(s, L, T + Inches(3.0), Inches(7.2), Inches(2.6), [
    "샘플 앱: nginx replicas 4, PDB minAvailable 3, readinessProbe, preStop sleep 10",
    "앱 3종을 노드 유형별로 배치: MNG(web) · 노드 그룹 B/G(web-b) · Karpenter(web-kp)",
    "리전 us-east-1 · AL2023 AMI · m6i/c6a.large",
], 14)

# ---------- 7. 사전 점검 ----------
s = slide("사전 점검 — 실패의 대부분은 여기서 잡힌다", "02 사전 점검")
image(s, SHOT / "10-inplace-precheck.png", L, T, Inches(7.4), Inches(5.9))
box(s, Inches(8.1), T, Inches(4.75), Inches(5.9), "체크리스트", [
    "Upgrade Insights: ERROR/WARNING 없음",
    "사용 중단 API (Insights, kubent, pluto)",
    "애드온 목표 버전 호환성",
    "서드파티 컨트롤러 호환성",
    "서브넷 가용 IP ≥ 5",
    "kubelet skew 범위",
    "PDB ALLOWED DISRUPTIONS ≥ 1 ← F1 장애 원인",
    "백업 · GitOps 태그 · 롤백 기준 합의",
    ("scripts/pre-upgrade-check.sh <cluster> <version>", 0, {"nobullet": True, "color": INK2, "size": 12}),
], size=13)

# ---------- 8. 방식 A ----------
s = slide("A. 인플레이스 업그레이드 — 실측", "03 방식 A")
table(s, L, T + Inches(0.1), Inches(7.0), [
    ["단계", "명령", "소요 시간", "서비스 가용성"],
    ["컨트롤 플레인 1.35→1.36", "update-cluster-version", dur("cp-upgrade-inplace-1.36"), avail("cp-upgrade-inplace-1.36")],
    ["애드온 kube-proxy", "update-addon", dur("addon-inplace-kube-proxy"), avail("addon-inplace-kube-proxy")],
    ["애드온 vpc-cni/coredns 등", "(이미 호환 버전)", "변경 없음", "-"],
    ["MNG 롤링 (3대)", "update-nodegroup-version", dur("a-mng-rolling-upgrade-1.36"), avail("a-mng-rolling-upgrade-1.36")],
], [2.0, 2.0, 1.2, 1.3], size=13, row_h=0.55)
text(s, L, T + Inches(3.1), Inches(7.0), Inches(2.8), [
    f'컨트롤 플레인 업그레이드 중 API 가용성 {avail("cp-upgrade-inplace-1.36", "inplace-api.log")}',
    "MNG: 새 노드 먼저 추가(Scale up) → 기존 노드 cordon → drain (PDB 준수) → 종료 → 축소",
    "updateConfig.maxUnavailable 로 동시 교체 수 조절 (실습: 1)",
    "updateStrategy: DEFAULT(서지) / MINIMAL(IP·용량 부족 환경)",
], 14)
image(s, SHOT / "30-console-cp-upgrading.png", Inches(7.8), T + Inches(0.1), Inches(5.05), Inches(3.3))
text(s, Inches(7.8), T + Inches(3.45), Inches(5.05), Inches(0.4), "콘솔: 컨트롤 플레인 업데이트 중 (상태 '업데이트 중')", 11, INK2)

# ---------- 9. 방식 B ----------
s = slide("B. 노드 그룹 Blue/Green — 실측", "03 방식 B")
table(s, L, T + Inches(0.1), Inches(6.2), [
    ["단계", "소요 시간", "가용성"],
    ["Green 노드 그룹 생성 (1.36, 2대)", dur("b-create-ng-green"), "-"],
    ["Blue cordon + drain (2대)", dur("b-cordon-drain-blue"), avail("b-cordon-drain-blue")],
    ["Blue 노드 그룹 삭제", dur("b-delete-ng-blue"), "-"],
], [2.6, 1.1, 1.0], size=13, row_h=0.55)
box(s, L, T + Inches(2.6), Inches(6.2), Inches(3.2), "포인트", [
    "drain 순서·속도를 직접 제어, MNG 15분 drain 제한 없음",
    "Blue를 지우기 전까지는 uncordon 한 번으로 즉시 롤백",
    "eksctl MNG에는 --version 플래그 불가 (자체 관리 전용) → 기본으로 CP 버전 AMI 사용",
    "일시적으로 노드 비용 2배, 서브넷 IP 여유 필요",
], size=13)
box(s, Inches(7.0), T + Inches(0.1), Inches(5.85), Inches(5.7), "절차", [
    ("eksctl create nodegroup --name ng-green-1-36 ...", 0, {"nobullet": True, "size": 12}),
    ("kubectl cordon -l eks.amazonaws.com/nodegroup=ng-blue-1-35", 0, {"nobullet": True, "size": 12}),
    ("kubectl drain <node> --ignore-daemonsets --delete-emptydir-data", 0, {"nobullet": True, "size": 12}),
    ("eksctl delete nodegroup --name ng-blue-1-35", 0, {"nobullet": True, "size": 12}),
    ("", 0, {"nobullet": True}),
    ("롤백", 0, {"nobullet": True, "bold": True, "color": NAVY}),
    ("kubectl uncordon -l ...=ng-blue-1-35", 0, {"nobullet": True, "size": 12}),
    ("kubectl cordon/drain -l ...=ng-green-1-36", 0, {"nobullet": True, "size": 12}),
], size=13)

# ---------- 10. 방식 C ----------
s = slide("C. Karpenter Drift — AMI를 고정해도 CP 업그레이드 시 교체된다", "03 방식 C")
image(s, SHOT / "40-karpenter-drift-events.png", L, T, Inches(7.6), Inches(4.2))
box(s, Inches(8.3), T, Inches(4.55), Inches(4.2), "실측", [
    f'CP 완료 → Drift 감지: {dur("c-karpenter-drift-detect(observed)")}',
    f'노드 4대 교체: {dur("c-karpenter-drift-replace-4nodes(observed)")}',
    f'가용성: {avail("c-karpenter-drift-replace-4nodes(observed)")}',
    "새 노드 먼저 기동 → 기존 노드 drain (budget nodes: 1)",
    "PDB가 막으면 DisruptionBlocked 이벤트 후 대기",
], size=13)
table(s, L, T + Inches(4.4), CW, [
    ["amiSelectorTerms", "CP 업그레이드 시", "새 AMI 출시 시", "권장"],
    ["alias: al2023@latest", "Drift", "Drift", "개발/테스트"],
    ["alias: al2023@v20261210 (버전 고정)", "Drift (실측 확인)", "없음", "CP와 노드를 함께 올려도 될 때"],
    ["id: ami-xxxx (AMI ID 고정)", "없음", "없음", "교체 시점 완전 제어 · 롤백 시 필수"],
], [3, 1.6, 1.4, 3], size=12, row_h=0.36, cell_colors={(2, 1): BAD})

# ---------- 11. Auto Mode 개념 ----------
s = slide("D. EKS Auto Mode — 무엇을 AWS가 관리하나", "03 방식 D")
table(s, L, T + Inches(0.1), Inches(6.4), [
    ["구성 요소", "일반 EKS", "Auto Mode"],
    ["노드 오토스케일링", "Karpenter/CA 직접 운영", "내장 (NodePool)"],
    ["VPC CNI · kube-proxy · CoreDNS", "EKS 애드온 업그레이드", "내장 (노드 AMI)"],
    ["EBS CSI · LB Controller", "직접 설치·업그레이드", "내장"],
    ["노드 AMI · 패치", "사용자", "AWS (Bottlerocket 기반)"],
    ["노드 최대 수명", "제한 없음", "21일 (자동 교체)"],
], [2.3, 2.0, 1.9], size=13, row_h=0.55)
box(s, Inches(7.2), T + Inches(0.1), Inches(5.65), Inches(2.7), "업그레이드 시 사용자가 할 일", [
    "컨트롤 플레인 업그레이드 실행 (자동 시작 아님)",
    "사용 중단 API 점검",
    "직접 설치한 애드온·컨트롤러 업그레이드",
    "PDB · disruption budget · terminationGracePeriod 설계",
], size=13)
box(s, Inches(7.2), T + Inches(3.0), Inches(5.65), Inches(2.85), "교체 속도 제어", [
    "기본 NodePool(general-purpose/system): budget 10% 고정",
    "사용자 NodePool: budgets (nodes, schedule, reasons)",
    "PDB는 terminationGracePeriod(기본 24h)까지만 지연",
    "expireAfter · 21일 최대 수명은 budget 무시",
], size=13)
text(s, L, T + Inches(3.6), Inches(6.4), Inches(2.2), [
    "업그레이드 흐름: CP 업그레이드 → 기존 노드 Drifted 표시 → budget·PDB 범위 안에서 새 노드 먼저 기동 → 기존 노드 drain",
    "기존 클러스터도 update-cluster-config --compute-config enabled=true 로 전환 가능",
], 13)

# ---------- 12. Auto Mode 실측 ----------
s = slide("D. EKS Auto Mode 업그레이드 — 실측", "03 방식 D")
table(s, L, T + Inches(0.1), Inches(6.0), [
    ["단계", "소요 시간", "가용성"],
    ["컨트롤 플레인 1.35→1.36", dur("cp-upgrade-auto-1.36"), avail("cp-upgrade-auto-1.36", "auto-web.log")],
    ["CP 완료 → Drift 감지", dur("d-auto-drift-detect(observed)"), "-"],
    ["노드 자동 교체 (5대)", dur("d-auto-drift-replace-all(observed)"), "100.00%"],
    ["전체 (CP + 노드)", dur("d-auto-total-cp+nodes(observed)"), "100.00%"],
], [2.6, 1.3, 1.1], size=13, row_h=0.46)
text(s, Inches(6.8), T + Inches(0.1), Inches(6.05), Inches(2.4), [
    "사용자 명령은 update-cluster-version 하나뿐",
    "애드온 업그레이드 작업 없음 (CNI, kube-proxy, CoreDNS 내장)",
    f'API 가용성 {avail("cp-upgrade-auto-1.36", "auto-api.log")} (1초 실패 1건)',
    "CP 업그레이드는 일반 클러스터(5분 46초)보다 오래 걸림",
], 14)
image(s, SHOT / "50-auto-drift-events.png", L, T + Inches(2.55), CW, Inches(3.35))

# ---------- 13. 방식 E ----------
s = slide("E. 클러스터 Blue/Green — DNS 가중치로 트래픽 전환 (실측)", "03 방식 E")
cd = CategoryChartData()
cd.categories = [f"{i + 1}. {p['label']}" + (" (롤백)" if i == 3 else "") for i, p in enumerate(bg)]
tot = [max(p["blue"] + p["green"], 1) for p in bg]
cd.add_series("Blue (1.36 클러스터)", [p["blue"] / t for p, t in zip(bg, tot)])
cd.add_series("Green (1.37 클러스터)", [p["green"] / t for p, t in zip(bg, tot)])
gf = s.shapes.add_chart(XL_CHART_TYPE.BAR_STACKED_100, L, T + Inches(0.1), Inches(7.6), Inches(4.3), cd)
ch = gf.chart
ch.has_legend = True
ch.legend.position = XL_LEGEND_POSITION.TOP
ch.legend.include_in_layout = False
ch.legend.font.size = Pt(12)
ch.legend.font.name = FONT
pl = ch.plots[0]
pl.gap_width = 60
pl.overlap = 100
pl.has_data_labels = True
pl.data_labels.number_format = '0%'
pl.data_labels.number_format_is_linked = False
pl.data_labels.font.size = Pt(12)
pl.data_labels.font.color.rgb = WHITE
for ser, clr in zip(pl.series, (BLUE, GREEN)):
    ser.format.fill.solid()
    ser.format.fill.fore_color.rgb = clr
    ser.format.line.color.rgb = WHITE
    ser.format.line.width = Pt(1.5)
ca = ch.category_axis
ca.tick_labels.font.size = Pt(12)
ca.tick_labels.font.name = FONT
ca.reverse_order = True
ca.format.line.color.rgb = LINE
va = ch.value_axis
va.has_major_gridlines = False
va.tick_labels.font.size = Pt(10)
va.tick_labels.font.color.rgb = INK2
va.tick_labels.number_format = '0%'
va.tick_labels.number_format_is_linked = False
va.format.line.fill.background()
text(s, L, T + Inches(4.6), Inches(7.6), Inches(0.4), "그래프: 가중치 구간별 실제 응답 비율 (응답 본문의 클러스터 이름 집계)", 11, INK2)
box(s, Inches(8.4), T + Inches(0.1), Inches(4.45), Inches(5.7), "실측", [
    f'Green 클러스터 생성: {dur("create-green")}',
    f'전체 전환 시나리오: {dur("e-traffic-shift")}',
    f'실패 0 / 요청 {sum(p["blue"] + p["green"] + p["fail"] for p in bg)}',
    "가중치 변경 → 새 대상 첫 응답 0~9초",
    "롤백 = 가중치를 Blue 100으로 (약 30초 내 수렴)",
    "1.35→1.37 처럼 버전 건너뛰기 가능",
    "상태 저장 데이터·IAM(IRSA)·외부 IP 변경은 별도 계획",
], size=13)

# ---------- 14. 실패 시나리오 ----------
s = slide("업그레이드가 실패하면 운영 환경에서는? — 실제로 재현", "04 실패 시 영향")
table(s, L, T + Inches(0.1), CW, [
    ["#", "시나리오", "실제 동작", "서비스 영향"],
    ["F1", "PDB 허용 중단 0 상태로\nMNG 업그레이드",
     "새 노드 추가 → 기존 노드 cordon → 약 22분 축출 재시도\n→ 기존 노드 uncordon, 새 노드 제거 (자동 원복)\n→ 32분 7초 후 Failed (PodEvictionFailure)", "없음 (100%)\n단, 30분+ 지연"],
    ["F2", "호환되지 않는 애드온 버전\n(1.35에 kube-proxy 1.37)", "API 단계에서 즉시 거부\nInvalidParameterException", "없음"],
    ["F3", "처음부터 1.35인 클러스터를\n1.34로 다운그레이드", "거부: Only single rollback from N to N-1 is allowed", "없음"],
    ["F4", "hostPath PV를 Velero로 백업\n(마이그레이션)", "백업은 Completed, 경고 1건만 남기고\nPV 데이터를 건너뜀", "데이터 누락\n(조용한 실패)"],
], [0.4, 2.6, 5.2, 1.6], size=12, row_h=0.95,
    cell_colors={(1, 3): GOOD, (2, 3): GOOD, (3, 3): GOOD, (4, 3): BAD})
text(s, L, T + Inches(5.05), CW, Inches(0.8), [
    "교훈: EKS 관리형 작업은 실패하면 대부분 '이전 상태 유지 + Failed'로 끝납니다. 진짜 위험은 업그레이드 후의 API 제거·웹훅 비호환·데이터 누락입니다.",
], 14, NAVY, True)

# ---------- 15. F1 화면 ----------
s = slide("F1 상세 — PDB가 drain을 막을 때 MNG는 스스로 원복한다", "04 실패 시 영향")
image(s, SHOT / "22-f1-pdb-blocked.png", L, T, CW, Inches(4.4))
text(s, L, T + Inches(4.55), CW, Inches(1.4), [
    "16:48 기존 노드 3대 cordon → 17:10 uncordon(원복 시작) → 새 노드 순차 제거 → 17:18 Failed. 노드 그룹 버전 1.35, Launch Template 버전 1로 원래대로",
    "대응: 사전 점검에서 ALLOWED DISRUPTIONS=0 인 PDB 확인 → 조정 후 재시도. --force 는 PDB를 무시하므로 서비스 영향 감수",
], 13)

# ---------- 16. 실패 영향 표 ----------
s = slide("단계별 실패 지점과 운영 영향", "04 실패 시 영향")
table(s, L, T + Inches(0.05), CW, [
    ["실패 지점", "운영 환경에서 일어나는 일", "복구 / 롤백"],
    ["CP 업그레이드 진행 중", "EKS가 자동으로 되돌리고 Failed. 기존 버전 계속 동작, Pod 영향 없음", "원인(IP·IAM·SG) 해결 후 재시도"],
    ["CP 업그레이드 후 API 제거", "apply/Helm/GitOps 실패. 실행 중인 리소스는 동작", "매니페스트 수정 또는 7일 내 N-1 롤백"],
    ["웹훅·컨트롤러 비호환", "failurePolicy: Fail 이면 Pod 생성 거부 → 장애로 확산 가능", "컨트롤러 업그레이드, 임시로 Ignore"],
    ["애드온 DEGRADED", "VPC CNI: 새 Pod IP 할당 실패 / CoreDNS: 이름 해석 지연", "update-addon 이전 버전"],
    ["MNG drain 차단", "자동 원복 후 Failed (실측 F1)", "PDB 조정 후 재시도 / --force"],
    ["새 AMI 문제", "새 노드 NotReady → 업데이트 실패, 기존 노드 유지", "MNG --kubernetes-version 이전 / AMI ID 되돌림"],
    ["Drift 중 용량 부족", "새 노드를 못 띄우면 기존 노드 유지 (교체만 멈춤)", "인스턴스 유형 범위 확대"],
    ["클러스터 B/G 전환 후 문제", "가중치만큼 오류", "가중치 Blue 100 (실측 수십 초)"],
], [2.2, 5.2, 3.3], size=12, row_h=0.6)

# ---------- 17. 롤백 기능 ----------
s = slide("롤백 — 이제 EKS 컨트롤 플레인도 N-1로 되돌릴 수 있다", "05 롤백")
box(s, L, T + Inches(0.1), Inches(6.1), Inches(2.6), "조건", [
    "인플레이스 업그레이드 후 7일 이내, 1단계만",
    "처음부터 그 버전으로 만든 클러스터는 불가 (실측 F3)",
    "ROLLBACK_READINESS 인사이트 ERROR/UNKNOWN 이면 차단 (--force로 우회)",
    "명령: update-cluster-version --kubernetes-version <N-1>",
], size=13)
table(s, L, T + Inches(2.9), Inches(6.1), [
    ["되돌려짐", "그대로 남음 (사용자가 먼저 처리)"],
    ["API 서버·CP 구성 요소\n플랫폼 버전\nAuto Mode 노드 (자동)", "etcd 데이터·워크로드·PV\nEKS 애드온 · MNG\n자체 관리 노드 · Fargate"],
], [1, 1.2], size=13, row_h=1.2)
box(s, Inches(6.9), T + Inches(0.1), Inches(5.95), Inches(5.65), "일반 클러스터 롤백 순서", [
    ("① ROLLBACK_READINESS 인사이트 확인", 0, {"nobullet": True}),
    ("② 노드를 먼저 N-1로", 0, {"nobullet": True, "bold": True}),
    ("MNG: update-nodegroup-version --kubernetes-version 1.35", 2, {}),
    ("Karpenter: EC2NodeClass 를 1.35 AMI ID로 (alias 불가)", 2, {}),
    ("③ 비호환 애드온 다운그레이드 (kube-proxy)", 0, {"nobullet": True}),
    ("④ update-cluster-version --kubernetes-version 1.35", 0, {"nobullet": True}),
    ("⑤ 검증", 0, {"nobullet": True}),
    ("", 0, {"nobullet": True}),
    ("Auto Mode: ④만 실행하면 노드 롤백 → CP 롤백 자동", 0, {"nobullet": True, "bold": True, "color": ORANGE}),
    ("노드 롤백 중 cancel-update 가능, timeoutMinutes 120~10080", 0, {"nobullet": True, "size": 12, "color": INK2}),
], size=13)

# ---------- 18. 롤백 실측 ----------
s = slide("롤백 실측 — Auto Mode vs 일반 클러스터", "05 롤백")
rb_rows = [["단계", "Auto Mode", "일반 클러스터 (MNG+Karpenter)"],
           ["인사이트 점검", dur("d-auto-rollback-insight-phase(observed)") + " (자동)", "사용자 확인: 되돌리기 전 ERROR 3 → 후 PASSING"],
           ["노드 롤백", dur("d-auto-rollback-nodes(observed)") + " (자동, 4대)",
            f'MNG {dur("rb-mng-1-35-to-1.35")} · B/G 그룹 {dur("rb-ng-green-to-1.35")}\nKarpenter {dur("rb-karpenter-drift(observed)")}'],
           ["애드온", "작업 없음", f'kube-proxy {dur("addon-rollback-kube-proxy")}'],
           ["컨트롤 플레인 롤백", dur("d-auto-rollback-controlplane(observed)"), dur("cp-rollback-inplace-1.35")],
           ["전체", dur("cp-rollback-auto-1.35") + " (명령 1개)", dur("rb-total-inplace(observed)") + " (명령 5개+, 대기 제외)"],
           ["서비스 가용성", avail("cp-rollback-auto-1.35", "auto-web.log"), avail("cp-rollback-inplace-1.35")]]
table(s, L, T + Inches(0.1), Inches(7.2), rb_rows, [1.6, 2.2, 3.0], size=13, row_h=0.62)
image(s, SHOT / "61-console-auto-rollback.png", Inches(7.95), T + Inches(0.1), Inches(4.9), Inches(3.4))
text(s, Inches(7.95), T + Inches(3.55), Inches(4.9), Inches(1.0),
     "콘솔 업데이트 기록: VersionUpdate(성공) → VersionRollback(진행 중). 노드 롤백 단계 동안 클러스터 상태는 '활성'", 11, INK2)

# ---------- 18b. 일반 클러스터 롤백 화면 ----------
s = slide("일반 클러스터 롤백 — 노드·애드온 먼저, 그다음 컨트롤 플레인", "05 롤백")
image(s, SHOT / "66-console-inplace-rollback.png", L, T, Inches(6.3), Inches(4.4))
image(s, SHOT / "64-inplace-rollback-insights-after.png", Inches(7.0), T, Inches(5.85), Inches(2.1))
image(s, SHOT / "65-inplace-rollback.png", Inches(7.0), T + Inches(2.3), Inches(5.85), Inches(2.1))
text(s, L, T + Inches(4.6), CW, Inches(1.3), [
    "노드를 되돌리기 전 ROLLBACK_READINESS: Kubelet·kube-proxy·애드온 버전 ERROR → 노드(MNG 2개 그룹, Karpenter)와 kube-proxy를 1.35로 되돌린 뒤 모두 PASSING",
    f'컨트롤 플레인 롤백 {dur("cp-rollback-inplace-1.35")} · 롤백 중 API·서비스 가용성 {avail("cp-rollback-inplace-1.35", "inplace-api.log")} · 롤백 후 1.35 / eks.29 (플랫폼 버전도 원래대로)',
], 13)

# ---------- 19. 시간 비교 차트 ----------
s = slide("방식별 소요 시간 (실측, 분)", "06 비교")
cats = [("A. CP 업그레이드 (일반)", "cp-upgrade-inplace-1.36"), ("A. MNG 롤링 (3대)", "a-mng-rolling-upgrade-1.36"),
        ("B. 노드 그룹 생성+drain", None), ("C. Karpenter Drift (4대)", "c-karpenter-drift-replace-4nodes(observed)"),
        ("D. Auto Mode CP 업그레이드", "cp-upgrade-auto-1.36"), ("D. Auto Mode 노드 자동 교체", "d-auto-drift-replace-all(observed)"),
        ("E. 새 클러스터 생성 (1.37)", "create-green"), ("롤백: Auto Mode 전체", "cp-rollback-auto-1.35"),
        ("롤백: 일반 CP", "cp-rollback-inplace-1.35")]
vals = []
for name, lb in cats:
    vals.append(round(minutes("b-create-ng-green") + minutes("b-cordon-drain-blue"), 1) if lb is None else minutes(lb))
cd = CategoryChartData()
cd.categories = [c[0] for c in cats]
cd.add_series("소요 시간(분)", vals)
gf = s.shapes.add_chart(XL_CHART_TYPE.BAR_CLUSTERED, L, T + Inches(0.05), Inches(8.3), Inches(5.8), cd)
ch = gf.chart
ch.has_legend = False
pl = ch.plots[0]
pl.gap_width = 55
pl.has_data_labels = True
pl.data_labels.number_format = '0.0"분"'
pl.data_labels.number_format_is_linked = False
pl.data_labels.position = XL_LABEL_POSITION.OUTSIDE_END
pl.data_labels.font.size = Pt(12)
pl.data_labels.font.color.rgb = INK
ser = pl.series[0]
ser.format.fill.solid()
ser.format.fill.fore_color.rgb = BLUE
ch.category_axis.tick_labels.font.size = Pt(12)
ch.category_axis.tick_labels.font.name = FONT
ch.category_axis.reverse_order = True
ch.category_axis.format.line.color.rgb = LINE
ch.value_axis.has_major_gridlines = False
ch.value_axis.tick_labels.font.size = Pt(10)
ch.value_axis.tick_labels.font.color.rgb = INK2
ch.value_axis.format.line.fill.background()
box(s, Inches(9.1), T + Inches(0.05), Inches(3.75), Inches(5.8), "읽는 법", [
    "노드 교체 시간은 노드 수 × (기동 + drain)에 비례",
    "MNG 롤링이 가장 김: 서지 → 순차 drain",
    "Karpenter/Auto Mode: 새 노드를 먼저 띄워 빠름",
    "B/G 클러스터는 생성이 길지만 전환·롤백은 초 단위",
    "모든 방식에서 서비스 가용성 100% (PDB + preStop)",
], size=13)

# ---------- 20. 종합 비교표 ----------
s = slide("방식별 종합 비교", "06 비교")
table(s, L, T + Inches(0.05), CW, [
    ["항목", "A. 인플레이스", "B. 노드 그룹 B/G", "C. Karpenter", "D. Auto Mode", "E. 클러스터 B/G"],
    ["컨트롤 플레인", "1단계씩", "1단계씩", "1단계씩", "1단계씩", "건너뛰기 가능"],
    ["애드온", "직접", "직접", "직접", "AWS 관리", "새로 설치"],
    ["노드 교체", "MNG 롤링", "수동 drain", "자동 Drift", "완전 자동", "새로 생성"],
    ["운영자 작업량", "중", "상", "하~중", "최하", "최상"],
    ["노드 교체 실측", dur("a-mng-rolling-upgrade-1.36") + " (3대)", dur("b-cordon-drain-blue") + " (drain)",
     dur("c-karpenter-drift-replace-4nodes(observed)") + " (4대)", dur("d-auto-drift-replace-all(observed)") + " (5대)",
     dur("e-traffic-shift") + " (전환)"],
    ["서비스 영향", "Pod 재시작", "Pod 재시작", "Pod 재시작", "Pod 재시작", "트래픽 전환만"],
    ["롤백", "7일 내 N-1\n(노드·애드온 수동)", "Blue 보존 시 즉시", "AMI ID 되돌림", "7일 내 N-1\n(노드 자동)", "DNS 즉시"],
    ["추가 비용", "서지 노드", "노드 2배(일시)", "서지 노드", "서지 + 관리 요금", "클러스터 2배(일시)"],
    ["적합", "일반 운영", "고위험 노드 변경", "동적 스케일링", "운영 부담 최소화", "미션 크리티컬\n버전 지연"],
], [1.5, 1.7, 1.7, 1.6, 1.7, 1.7], size=12, row_h=0.56)

# ---------- 21. 선택 가이드 ----------
s = slide("어떤 방식을 선택할까", "06 비교")
q = [("2단계 이상 밀려 있거나, 즉시 롤백이 필수인가?", "E. 클러스터 Blue/Green"),
     ("노드 운영을 AWS에 맡기고 싶은가?", "D. EKS Auto Mode"),
     ("이미 Karpenter를 쓰고 있는가?", "C. Karpenter Drift (AMI ID 고정 + budget)"),
     ("노드 변경 위험이 큰가? (커널, CNI 모드, 인스턴스 패밀리)", "B. 노드 그룹 Blue/Green"),
     ("그 외 일반적인 MNG 클러스터", "A. 인플레이스 (MNG 롤링)")]
for i, (qq, a) in enumerate(q):
    y = T + Inches(0.15 + i * 1.08)
    rect(s, L, y, Inches(7.2), Inches(0.85), fill=PALE, shape=MSO_SHAPE.ROUNDED_RECTANGLE, radius=0.1)
    text(s, L + Inches(0.2), y, Inches(6.9), Inches(0.85), qq, 15, INK, anchor=MSO_ANCHOR.MIDDLE)
    a_ = s.shapes.add_shape(MSO_SHAPE.RIGHT_ARROW, L + Inches(7.35), y + Inches(0.27), Inches(0.5), Inches(0.32))
    a_.fill.solid(); a_.fill.fore_color.rgb = ORANGE; a_.line.fill.background()
    rect(s, L + Inches(8.0), y, Inches(4.3), Inches(0.85), fill=NAVY, shape=MSO_SHAPE.ROUNDED_RECTANGLE, radius=0.1)
    text(s, L + Inches(8.15), y, Inches(4.0), Inches(0.85), a, 15, WHITE, True, anchor=MSO_ANCHOR.MIDDLE)
text(s, L, T + Inches(5.6), CW, Inches(0.4), "위에서부터 차례로 질문 → 처음 'YES'가 나온 방식을 선택", 13, INK2)

# ---------- 22. 권장 사항 ----------
s = slide("공통 권장 사항", "06 비교")
box(s, L, T + Inches(0.1), Inches(6.0), Inches(5.6), "워크로드", [
    "PDB + replicas ≥ 2 (ALLOWED DISRUPTIONS ≥ 1 유지)",
    "readinessProbe + preStop sleep (엔드포인트 제거 전파 대기)",
    "topologySpreadConstraints 로 노드·AZ 분산",
    "컨트롤러는 watch 재연결·재시도 필수",
    "상태 저장 워크로드는 관리형 서비스로 분리",
], size=15)
box(s, Inches(6.8), T + Inches(0.1), Inches(6.05), Inches(5.6), "프로세스", [
    "표준 지원 기간 안에 정기 업그레이드 (분기 1회)",
    "개발 → 스테이징 → 운영, 같은 런북 재사용",
    "사용 중단 API는 CI에서 차단 (kubent/pluto)",
    "업그레이드 후 7일은 롤백 관찰 기간 (다음 업그레이드 금지)",
    "IaC/GitOps로 클러스터 재생성 가능 상태 유지 (B/G 전제)",
    "Karpenter는 운영에서 AMI ID로 고정해 교체 시점 제어",
], size=15)

# ---------- 23. 마이그레이션 단계 ----------
s = slide("타 클라우드·온프레미스 → EKS 마이그레이션 절차", "07 마이그레이션")
ph = [("① 평가", "인벤토리\n클라우드 종속성\n웨이브 계획"), ("② 설계", "랜딩존·VPC CIDR\nVPN/DX\nIAM·스토리지 매핑"),
      ("③ 구축", "EKS (Auto Mode)\n플랫폼 애드온\nGitOps"), ("④ 이전", "이미지→ECR\n매니페스트 변환\n데이터 이전"),
      ("⑤ 전환", "TTL 단축\n가중치 0→100%\n쓰기 지점 전환"), ("⑥ 최적화", "소스 정리\nGraviton·Spot\n비용·보안")]
bw = (CW - Inches(0.25) * 5) / 6
for i, (t, d) in enumerate(ph):
    x = L + i * (bw + Inches(0.25))
    rect(s, x, T + Inches(0.2), bw, Inches(2.2), fill=PALE, shape=MSO_SHAPE.ROUNDED_RECTANGLE, radius=0.08)
    text(s, x, T + Inches(0.3), bw, Inches(0.5), t, 17, NAVY, True, align=PP_ALIGN.CENTER)
    text(s, x, T + Inches(0.85), bw, Inches(1.5), d, 12, INK2, align=PP_ALIGN.CENTER)
table(s, L, T + Inches(2.7), CW, [
    ["이전 방식", "내용", "적합", "도구"],
    ["재배포", "Git의 매니페스트를 EKS로 다시 배포", "GitOps/CI 보유 (권장)", "ArgoCD, Flux, Helm"],
    ["백업/복원", "리소스 + PV 데이터를 백업해 복원", "Git에 없음, PV 이전 필요", "Velero + Kopia"],
    ["점진 이전", "온프레미스 서버를 EKS 노드로 연결·병행", "하드웨어·데이터 이동 어려움", "EKS Hybrid Nodes"],
    ["재설계", "DB·큐를 관리형 서비스로", "클러스터 내 상태 저장", "RDS, MSK + AWS DMS"],
], [1.2, 3.2, 2.5, 2.0], size=12, row_h=0.55)

# ---------- 24. 아키텍처 ----------
s = slide("목표 아키텍처 — 소스 환경에서 AWS로", "07 마이그레이션")


def node(x, y, w, h, t, fill=WHITE, line=LINE, size=11, bold=False, color=INK):
    r = rect(s, x, y, w, h, fill=fill, line=line, shape=MSO_SHAPE.ROUNDED_RECTANGLE, radius=0.12)
    text(s, x, y, w, h, t, size, color, bold, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE, spacing=1.0)
    return r


def conn(a, b, label=None, color=INK2, dash=False, lx=None, ly=None):
    c = s.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, 0, 0, 0, 0)
    c.begin_connect(a, 3)
    c.end_connect(b, 1)
    c.line.color.rgb = color
    c.line.width = Pt(1.5)
    if dash:
        c.line.dash_style = 4
    ln = c.line._get_or_add_ln()
    tail = ln.makeelement(qn("a:tailEnd"), {"type": "triangle", "w": "med", "len": "med"})
    ln.append(tail)
    if label:
        text(s, lx, ly, Inches(2.6), Inches(0.5), label, 10, INK2, align=PP_ALIGN.CENTER, spacing=1.0)
    return c


# 소스 영역
rect(s, Inches(0.4), Inches(1.35), Inches(3.6), Inches(5.6), fill=RGBColor(0xF6, 0xF6, 0xF6), line=LINE,
     shape=MSO_SHAPE.ROUNDED_RECTANGLE, radius=0.03)
text(s, Inches(0.5), Inches(1.4), Inches(3.4), Inches(0.5), "소스 (온프레미스 / GKE / AKS)", 13, INK, True)
s_lb = node(Inches(0.7), Inches(1.95), Inches(3.0), Inches(0.6), "L4/L7 LB (F5, MetalLB, GCLB)")
s_k8s = node(Inches(0.7), Inches(2.8), Inches(3.0), Inches(0.75), "Kubernetes\n(kubeadm, RKE2, OpenShift, GKE, AKS)", bold=True)
s_reg = node(Inches(0.7), Inches(3.8), Inches(3.0), Inches(0.6), "레지스트리 (Harbor, GAR, ACR)")
s_db = node(Inches(0.7), Inches(4.65), Inches(3.0), Inches(0.6), "DB (Oracle, MySQL, PostgreSQL)")
s_obj = node(Inches(0.7), Inches(5.5), Inches(3.0), Inches(0.6), "오브젝트/파일 (NFS, GCS, Blob)")
# AWS 영역
rect(s, Inches(7.0), Inches(1.35), Inches(5.95), Inches(5.6), fill=RGBColor(0xFF, 0xF8, 0xEC), line=ORANGE,
     shape=MSO_SHAPE.ROUNDED_RECTANGLE, radius=0.03)
text(s, Inches(7.1), Inches(1.4), Inches(5.7), Inches(0.5), "AWS (VPC: 소스와 겹치지 않는 CIDR)", 13, INK, True)
a_alb = node(Inches(9.3), Inches(1.95), Inches(3.3), Inches(0.6), "ALB / NLB")
a_eks = node(Inches(9.3), Inches(2.8), Inches(3.3), Inches(0.75), "Amazon EKS (Auto Mode / Karpenter)\nPod Identity → Secrets Manager", fill=NAVY,
             line=NAVY, bold=True, color=WHITE)
a_ecr = node(Inches(9.3), Inches(3.8), Inches(3.3), Inches(0.6), "Amazon ECR")
a_rds = node(Inches(9.3), Inches(4.65), Inches(3.3), Inches(0.6), "Amazon RDS / Aurora")
a_s3 = node(Inches(9.3), Inches(5.5), Inches(3.3), Inches(0.6), "Amazon S3 (Velero 백업 · DataSync)")
r53 = node(Inches(7.25), Inches(1.95), Inches(1.8), Inches(0.6), "Route 53\n가중치", fill=PALE)
# 흐름
conn(s_k8s, a_eks, None, BLUE)
text(s, Inches(4.1), Inches(2.72), Inches(2.8), Inches(0.5), "재배포 (GitOps) / Velero 복원", 10, BLUE, True, align=PP_ALIGN.CENTER)
conn(s_reg, a_ecr, None)
text(s, Inches(4.1), Inches(3.72), Inches(2.8), Inches(0.5), "crane · skopeo · pull-through", 10, INK2, align=PP_ALIGN.CENTER)
conn(s_db, a_rds, None)
text(s, Inches(4.1), Inches(4.57), Inches(2.8), Inches(0.5), "AWS DMS (전체 적재 + CDC)", 10, INK2, align=PP_ALIGN.CENTER)
conn(s_obj, a_s3, None)
text(s, Inches(4.1), Inches(5.42), Inches(2.8), Inches(0.5), "AWS DataSync · Velero 백업", 10, INK2, align=PP_ALIGN.CENTER)
rect(s, Inches(4.15), Inches(6.35), Inches(2.75), Inches(0.5), fill=NAVY, shape=MSO_SHAPE.ROUNDED_RECTANGLE, radius=0.3)
text(s, Inches(4.15), Inches(6.35), Inches(2.75), Inches(0.5), "Site-to-Site VPN / Direct Connect", 11, WHITE, True,
     align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
text(s, Inches(4.1), Inches(1.75), Inches(2.8), Inches(0.9), "사용자 → Route 53\n소스 100→0 / EKS 0→100", 10, INK2, align=PP_ALIGN.CENTER)

# ---------- 25. 매핑 ----------
s = slide("소스별 서비스 매핑", "07 마이그레이션")
table(s, L, T + Inches(0.05), CW, [
    ["영역", "GKE", "AKS", "온프레미스", "EKS"],
    ["노드 오토스케일링", "CA, Autopilot", "CA, NAP", "수동, Cluster API", "Karpenter / Auto Mode"],
    ["L4 / L7", "Cloud LB, GKE Ingress", "Azure LB, AGIC", "MetalLB, F5, NGINX, Route", "NLB / ALB (LBC, Auto Mode)"],
    ["블록 / 파일 스토리지", "PD CSI / Filestore", "Disk CSI / Files", "Ceph, vSphere, NFS", "EBS gp3 / EFS, FSx"],
    ["워크로드 IAM", "Workload Identity", "Entra Workload ID", "Vault, 정적 키", "EKS Pod Identity"],
    ["레지스트리", "Artifact Registry", "ACR", "Harbor, Nexus", "ECR"],
    ["시크릿", "Secret Manager", "Key Vault", "Vault", "Secrets Manager + ESO/CSI"],
    ["DNS", "Cloud DNS", "Azure DNS", "BIND, Infoblox", "Route 53 + external-dns"],
    ["모니터링", "Cloud Monitoring", "Azure Monitor", "Prometheus, ELK", "Container Insights, AMP/AMG"],
    ["사람 인증", "Google IAM", "Entra ID", "LDAP, OIDC", "IAM Identity Center + Access Entry"],
], [1.6, 1.8, 1.7, 2.0, 2.4], size=12, row_h=0.52)
text(s, L, T + Inches(5.35), CW, Inches(0.6),
     "OpenShift: Route→Ingress, DeploymentConfig→Deployment, SCC→Pod Security Admission, ImageStream→ECR+CI", 13, NAVY, True)

# ---------- 26. 마이그레이션 실습 ----------
s = slide("실습: 온프레미스(kind) → EKS, Velero로 PV 데이터까지 이전", "07 마이그레이션")
table(s, L, T + Inches(0.05), Inches(5.0), [
    ["단계", "소요 시간"],
    ["kind 클러스터 생성", dur("m-kind-create")],
    ["S3 + IAM + Pod Identity", dur("m-setup-velero-aws")],
    ["EBS CSI (타깃)", dur("m-green-ebs-csi")],
    ["Velero 설치 (소스/타깃)", dur("m-velero-install-source") + " / " + dur("m-velero-install-target")],
    ["백업 (리소스 + PV)", dur("m-velero-backup")],
    ["복원 + 앱 기동", dur("m-velero-restore")],
], [2.4, 1.4], size=13, row_h=0.5)
text(s, L, T + Inches(3.75), Inches(5.0), Inches(2.2), [
    "StorageClass standard → gp3 자동 변환 (ConfigMap)",
    "소스: 버킷 한정 IAM 키 / EKS: Pod Identity",
    ("함정: hostPath PV는 백업에서 조용히 제외 → volumeType: local 또는 CSI 사용, 백업 후 Warnings 반드시 확인", 0,
     {"color": BAD, "bold": True}),
], 13)
image(s, SHOT / "76-migration-restore.png", Inches(5.8), T + Inches(0.05), Inches(7.05), Inches(3.0))
image(s, SHOT / "74-migration-hostpath-warning.png", Inches(5.8), T + Inches(3.25), Inches(7.05), Inches(2.6))

# ---------- 27. kind ----------
s = slide("부록: kind 설치와 사용법 (온프레미스 대역)", "07 마이그레이션")
table(s, L, T + Inches(0.05), Inches(6.2), [
    ["OS", "설치"],
    ["macOS", "brew install kind (+ Docker Desktop 등)"],
    ["Linux", "curl -Lo kind https://kind.sigs.k8s.io/dl/latest/kind-linux-amd64"],
    ["Windows", "winget install Kubernetes.kind (+ WSL2)"],
], [1, 4], size=12, row_h=0.5)
box(s, L, T + Inches(2.3), Inches(6.2), Inches(3.5), "주요 명령", [
    ("kind create cluster --config scripts/migration/kind-onprem.yaml", 0, {"nobullet": True, "size": 12}),
    ("kind get clusters / kind export kubeconfig --name onprem", 0, {"nobullet": True, "size": 12}),
    ("kind load docker-image myapp:1.0 --name onprem", 0, {"nobullet": True, "size": 12}),
    ("kind create cluster --image kindest/node:v1.33.x  # 버전 지정", 0, {"nobullet": True, "size": 12}),
    ("kind delete cluster --name onprem", 0, {"nobullet": True, "size": 12}),
], size=13)
table(s, Inches(7.0), T + Inches(0.05), Inches(5.85), [
    ["항목", "kind", "실제 온프레미스"],
    ["스토리지", "local-path (hostPath!)", "Ceph, vSphere CSI, NFS"],
    ["LoadBalancer", "없음 (cloud-provider-kind)", "F5, MetalLB"],
    ["AWS 자격 증명", "버킷 한정 IAM 키", "IAM 키 / Roles Anywhere"],
    ["네트워크", "인터넷 → S3", "VPN/DX + S3 엔드포인트"],
], [1.3, 2.0, 2.0], size=12, row_h=0.6)

# ---------- 28. 마무리 ----------
s = prs.slides.add_slide(BLANK)
rect(s, 0, 0, W, H, fill=NAVY)
text(s, Inches(0.8), Inches(1.2), Inches(11.5), Inches(0.9), "핵심 정리", 34, WHITE, True)
rect(s, Inches(0.8), Inches(2.05), Inches(1.2), Inches(0.07), fill=ORANGE)
text(s, Inches(0.8), Inches(2.4), Inches(11.8), Inches(4.2), [
    ("PDB · replicas · preStop만 제대로 설정하면 모든 방식에서 무중단 (실측 가용성 100%)", 0, {"color": WHITE}),
    ("EKS 관리형 작업은 실패해도 대부분 '이전 상태 유지 + Failed' — 진짜 위험은 업그레이드 후의 호환성", 0, {"color": WHITE}),
    ("컨트롤 플레인도 7일 이내 N-1 롤백 가능 — 단 애드온·MNG는 먼저 직접 되돌려야 함", 0, {"color": WHITE}),
    ("Auto Mode: 업그레이드·롤백 모두 명령 1개, 노드·핵심 애드온은 AWS가 처리", 0, {"color": WHITE}),
    ("Karpenter는 alias 버전 고정으로도 CP 업그레이드 시 교체됨 → 운영은 AMI ID 고정", 0, {"color": WHITE}),
    ("마이그레이션은 클러스터 Blue/Green과 같은 원리 — 데이터와 클라우드 종속 연동이 핵심", 0, {"color": WHITE}),
], 18)
text(s, Inches(0.8), Inches(6.7), Inches(11), Inches(0.4), "Q & A  ·  github.com/gnosia93/eks-migration", 15, RGBColor(0xB8, 0xC4, 0xD6))

OUT.parent.mkdir(exist_ok=True)
prs.save(OUT)
print(OUT, len(prs.slides), "slides")
