"""MiroFish 프로젝트 소개 PPT 생성 스크립트"""
from pptx import Presentation
from pptx.util import Inches, Pt, Emu
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.enum.shapes import MSO_SHAPE

# Colors
BG_DARK = RGBColor(0x0A, 0x0E, 0x17)
BG_CARD = RGBColor(0x11, 0x18, 0x27)
CYAN = RGBColor(0x06, 0xB6, 0xD4)
GREEN = RGBColor(0x10, 0xB9, 0x81)
RED = RGBColor(0xEF, 0x44, 0x44)
PURPLE = RGBColor(0x8B, 0x5C, 0xF6)
YELLOW = RGBColor(0xF5, 0x9E, 0x0B)
BLUE = RGBColor(0x3B, 0x82, 0xF6)
WHITE = RGBColor(0xE5, 0xE7, 0xEB)
GRAY = RGBColor(0x9C, 0xA3, 0xAF)
MUTED = RGBColor(0x6B, 0x72, 0x80)
ORANGE = RGBColor(0xF9, 0x73, 0x16)
PINK = RGBColor(0xEC, 0x48, 0x99)
TEAL = RGBColor(0x14, 0xB8, 0xA6)

prs = Presentation()
prs.slide_width = Inches(13.333)
prs.slide_height = Inches(7.5)


def set_bg(slide, color=BG_DARK):
    bg = slide.background
    fill = bg.fill
    fill.solid()
    fill.fore_color.rgb = color


def add_shape(slide, left, top, width, height, fill_color=BG_CARD, border_color=None):
    shape = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, left, top, width, height)
    shape.fill.solid()
    shape.fill.fore_color.rgb = fill_color
    if border_color:
        shape.line.color.rgb = border_color
        shape.line.width = Pt(1)
    else:
        shape.line.fill.background()
    return shape


def add_text(slide, left, top, width, height, text, size=18, color=WHITE, bold=False, align=PP_ALIGN.LEFT, font_name="맑은 고딕"):
    txBox = slide.shapes.add_textbox(left, top, width, height)
    tf = txBox.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.text = text
    p.font.size = Pt(size)
    p.font.color.rgb = color
    p.font.bold = bold
    p.font.name = font_name
    p.alignment = align
    return txBox


def add_bullet_list(slide, left, top, width, height, items, size=16, color=WHITE, spacing=Pt(8)):
    txBox = slide.shapes.add_textbox(left, top, width, height)
    tf = txBox.text_frame
    tf.word_wrap = True
    for i, item in enumerate(items):
        if i == 0:
            p = tf.paragraphs[0]
        else:
            p = tf.add_paragraph()
        p.text = item
        p.font.size = Pt(size)
        p.font.color.rgb = color
        p.font.name = "맑은 고딕"
        p.space_after = spacing
    return txBox


# ============================================================
# SLIDE 1: 타이틀
# ============================================================
slide = prs.slides.add_slide(prs.slide_layouts[6])  # blank
set_bg(slide)

# Accent line top
add_shape(slide, Inches(0), Inches(0), Inches(13.333), Inches(0.06), CYAN)

add_text(slide, Inches(1.5), Inches(1.8), Inches(10), Inches(1),
         "MIROFISH", size=60, color=CYAN, bold=True, align=PP_ALIGN.CENTER)
add_text(slide, Inches(1.5), Inches(2.9), Inches(10), Inches(0.8),
         "AI Multi-Agent Prediction Market Trading System", size=24, color=GRAY, align=PP_ALIGN.CENTER)

# Divider
add_shape(slide, Inches(5.5), Inches(4.0), Inches(2.3), Inches(0.03), PURPLE)

add_text(slide, Inches(1.5), Inches(4.4), Inches(10), Inches(0.6),
         "Claude AI 멀티에이전트 디베이트 기반 Polymarket 자동 트레이딩", size=20, color=WHITE, align=PP_ALIGN.CENTER)
add_text(slide, Inches(1.5), Inches(5.2), Inches(10), Inches(0.5),
         "Powered by Claude API  |  Polymarket CLOB  |  Real-time Dashboard", size=14, color=MUTED, align=PP_ALIGN.CENTER)

add_text(slide, Inches(1.5), Inches(6.2), Inches(10), Inches(0.4),
         "2026", size=14, color=MUTED, align=PP_ALIGN.CENTER)

# ============================================================
# SLIDE 2: 프로젝트 개요
# ============================================================
slide = prs.slides.add_slide(prs.slide_layouts[6])
set_bg(slide)
add_shape(slide, Inches(0), Inches(0), Inches(13.333), Inches(0.06), CYAN)

add_text(slide, Inches(0.8), Inches(0.3), Inches(5), Inches(0.6),
         "01  프로젝트 개요", size=28, color=CYAN, bold=True)
add_shape(slide, Inches(0.8), Inches(1.0), Inches(11.7), Inches(0.02), RGBColor(0x1F, 0x29, 0x37))

# Problem
add_shape(slide, Inches(0.8), Inches(1.3), Inches(5.5), Inches(2.5), BG_CARD, RGBColor(0x1F, 0x29, 0x37))
add_text(slide, Inches(1.1), Inches(1.5), Inches(5), Inches(0.4),
         "PROBLEM", size=12, color=YELLOW, bold=True)
add_bullet_list(slide, Inches(1.1), Inches(1.9), Inches(5), Inches(1.8), [
    "Polymarket에는 수천 개의 예측 시장이 존재",
    "시장 가격이 항상 정확하지 않음 (mispricing)",
    "단일 AI 모델은 편향과 환각(hallucination)에 취약",
    "수동 분석으로는 대규모 시장 커버 불가능",
], size=14, color=GRAY)

# Solution
add_shape(slide, Inches(7.0), Inches(1.3), Inches(5.5), Inches(2.5), BG_CARD, RGBColor(0x1F, 0x29, 0x37))
add_text(slide, Inches(7.3), Inches(1.5), Inches(5), Inches(0.4),
         "SOLUTION", size=12, color=GREEN, bold=True)
add_bullet_list(slide, Inches(7.3), Inches(1.9), Inches(5), Inches(1.8), [
    "다수 AI 에이전트가 실제 데이터 기반으로 토론",
    "5라운드 구조화된 디베이트로 편향 제거",
    "실시간 날씨/크립토/스포츠 데이터와 융합",
    "Kelly Criterion 기반 최적 포지션 사이징",
], size=14, color=GRAY)

# Key metrics
add_shape(slide, Inches(0.8), Inches(4.2), Inches(2.7), Inches(2.8), BG_CARD, RGBColor(0x1F, 0x29, 0x37))
add_text(slide, Inches(0.8), Inches(4.4), Inches(2.7), Inches(0.5),
         "5", size=48, color=CYAN, bold=True, align=PP_ALIGN.CENTER)
add_text(slide, Inches(0.8), Inches(5.2), Inches(2.7), Inches(0.4),
         "AI 에이전트", size=16, color=GRAY, align=PP_ALIGN.CENTER)
add_text(slide, Inches(0.8), Inches(5.6), Inches(2.7), Inches(0.5),
         "각각 다른 전문성과 분석 관점", size=12, color=MUTED, align=PP_ALIGN.CENTER)

add_shape(slide, Inches(3.9), Inches(4.2), Inches(2.7), Inches(2.8), BG_CARD, RGBColor(0x1F, 0x29, 0x37))
add_text(slide, Inches(3.9), Inches(4.4), Inches(2.7), Inches(0.5),
         "3", size=48, color=PURPLE, bold=True, align=PP_ALIGN.CENTER)
add_text(slide, Inches(3.9), Inches(5.2), Inches(2.7), Inches(0.4),
         "디베이트 라운드", size=16, color=GRAY, align=PP_ALIGN.CENTER)
add_text(slide, Inches(3.9), Inches(5.6), Inches(2.7), Inches(0.5),
         "독립 분석 > 증거 교환 > 합의", size=12, color=MUTED, align=PP_ALIGN.CENTER)

add_shape(slide, Inches(7.0), Inches(4.2), Inches(2.7), Inches(2.8), BG_CARD, RGBColor(0x1F, 0x29, 0x37))
add_text(slide, Inches(7.0), Inches(4.4), Inches(2.7), Inches(0.5),
         "76.8%", size=42, color=GREEN, bold=True, align=PP_ALIGN.CENTER)
add_text(slide, Inches(7.0), Inches(5.2), Inches(2.7), Inches(0.4),
         "승률", size=16, color=GRAY, align=PP_ALIGN.CENTER)
add_text(slide, Inches(7.0), Inches(5.6), Inches(2.7), Inches(0.5),
         "실전 거래 기준 (109W / 33L)", size=12, color=MUTED, align=PP_ALIGN.CENTER)

add_shape(slide, Inches(10.1), Inches(4.2), Inches(2.7), Inches(2.8), BG_CARD, RGBColor(0x1F, 0x29, 0x37))
add_text(slide, Inches(10.1), Inches(4.4), Inches(2.7), Inches(0.5),
         "+10.7%", size=42, color=GREEN, bold=True, align=PP_ALIGN.CENTER)
add_text(slide, Inches(10.1), Inches(5.2), Inches(2.7), Inches(0.4),
         "ROI", size=16, color=GRAY, align=PP_ALIGN.CENTER)
add_text(slide, Inches(10.1), Inches(5.6), Inches(2.7), Inches(0.5),
         "실현 수익 기준", size=12, color=MUTED, align=PP_ALIGN.CENTER)

# ============================================================
# SLIDE 3: 시스템 아키텍처
# ============================================================
slide = prs.slides.add_slide(prs.slide_layouts[6])
set_bg(slide)
add_shape(slide, Inches(0), Inches(0), Inches(13.333), Inches(0.06), CYAN)

add_text(slide, Inches(0.8), Inches(0.3), Inches(5), Inches(0.6),
         "02  시스템 아키텍처", size=28, color=CYAN, bold=True)
add_shape(slide, Inches(0.8), Inches(1.0), Inches(11.7), Inches(0.02), RGBColor(0x1F, 0x29, 0x37))

# Pipeline steps - vertical flow
steps = [
    ("STEP 0", "포지션 관리", "가격 업데이트, 정산, 손절/익절 평가", BLUE),
    ("STEP 1", "데이터 수집", "Polymarket 시장 + 날씨/크립토/뉴스", CYAN),
    ("STEP 2", "멀티에이전트 디베이트", "5 에이전트 x 3 라운드 구조화 토론", PURPLE),
    ("STEP 3", "엣지 감지", "컨센서스 확률 vs 시장 가격 괴리 탐지", YELLOW),
    ("STEP 4", "주문 실행", "Kelly 사이징 + Claude Judge + CLOB 주문", GREEN),
]

for i, (step, title, desc, color) in enumerate(steps):
    y = Inches(1.3) + Inches(i * 1.15)
    # Step number box
    add_shape(slide, Inches(1.0), y, Inches(1.2), Inches(0.9), BG_CARD, color)
    add_text(slide, Inches(1.0), y + Inches(0.05), Inches(1.2), Inches(0.35),
             step, size=11, color=color, bold=True, align=PP_ALIGN.CENTER)
    add_text(slide, Inches(1.0), y + Inches(0.35), Inches(1.2), Inches(0.35),
             title, size=10, color=WHITE, bold=True, align=PP_ALIGN.CENTER)

    # Description bar
    add_shape(slide, Inches(2.5), y + Inches(0.1), Inches(4.5), Inches(0.7), BG_CARD, RGBColor(0x1F, 0x29, 0x37))
    add_text(slide, Inches(2.8), y + Inches(0.2), Inches(4), Inches(0.5),
             desc, size=13, color=GRAY)

    # Arrow
    if i < 4:
        add_text(slide, Inches(1.35), y + Inches(0.9), Inches(0.5), Inches(0.3),
                 "|", size=14, color=MUTED, align=PP_ALIGN.CENTER)

# Right side: Tech stack
add_shape(slide, Inches(7.8), Inches(1.3), Inches(4.8), Inches(5.65), BG_CARD, RGBColor(0x1F, 0x29, 0x37))
add_text(slide, Inches(8.1), Inches(1.5), Inches(4), Inches(0.4),
         "TECH STACK", size=12, color=CYAN, bold=True)

stack_items = [
    ("AI Engine", "Claude API (Haiku + Sonnet)", PURPLE),
    ("Trading", "Polymarket CLOB (py-clob-client)", GREEN),
    ("Data", "OpenWeather, Coingecko, ESPN, RSS", BLUE),
    ("Backend", "FastAPI + WebSocket + uvicorn", CYAN),
    ("Frontend", "실시간 대시보드 (Canvas + WebSocket)", YELLOW),
    ("Blockchain", "Polygon (MATIC) / USDC", ORANGE),
    ("Risk", "Kelly Criterion + API Budget Tracker", RED),
]

for i, (label, value, color) in enumerate(stack_items):
    y = Inches(2.1) + Inches(i * 0.65)
    add_text(slide, Inches(8.1), y, Inches(1.5), Inches(0.3),
             label, size=11, color=color, bold=True)
    add_text(slide, Inches(9.6), y, Inches(3), Inches(0.3),
             value, size=11, color=GRAY)

# ============================================================
# SLIDE 4: 멀티에이전트 디베이트
# ============================================================
slide = prs.slides.add_slide(prs.slide_layouts[6])
set_bg(slide)
add_shape(slide, Inches(0), Inches(0), Inches(13.333), Inches(0.06), CYAN)

add_text(slide, Inches(0.8), Inches(0.3), Inches(8), Inches(0.6),
         "03  핵심 로직: 멀티에이전트 디베이트", size=28, color=CYAN, bold=True)
add_shape(slide, Inches(0.8), Inches(1.0), Inches(11.7), Inches(0.02), RGBColor(0x1F, 0x29, 0x37))

# Agent cards
agents = [
    ("DataAnalyst", "데이터 분석가", "제공된 데이터에 엄격히 기반한 확률 산출", BLUE),
    ("CalibrationExpert", "보정 전문가", "과신 방지, 불확실성 명시적 반영", PURPLE),
    ("RiskAssessor", "리스크 평가자", "데이터 오류, 정산 함정, 해석 위험 감지", RED),
    ("EdgeHunter", "엣지 헌터", "시장 미스프라이싱 탐지, 데이터 > 내러티브", GREEN),
    ("Contrarian", "반대론자", "합의에 도전, 블라인드 스팟 발견", YELLOW),
]

for i, (name, kr_name, desc, color) in enumerate(agents):
    x = Inches(0.8) + Inches(i * 2.5)
    add_shape(slide, x, Inches(1.3), Inches(2.2), Inches(2.0), BG_CARD, color)
    add_text(slide, x + Inches(0.15), Inches(1.5), Inches(1.9), Inches(0.35),
             name, size=11, color=color, bold=True)
    add_text(slide, x + Inches(0.15), Inches(1.85), Inches(1.9), Inches(0.3),
             kr_name, size=13, color=WHITE, bold=True)
    add_text(slide, x + Inches(0.15), Inches(2.2), Inches(1.9), Inches(0.8),
             desc, size=10, color=GRAY)

# Debate rounds
add_text(slide, Inches(0.8), Inches(3.6), Inches(5), Inches(0.4),
         "5라운드 디베이트 구조", size=18, color=WHITE, bold=True)

rounds_data = [
    ("R1", "독립 분석", "각 에이전트가 실제 데이터 기반으로 독립적 확률 산출", BLUE),
    ("R2", "증거 교환", "다른 에이전트의 의견을 검토, 추가 증거 제시", CYAN),
    ("R3", "합의 도출", "전체 토론 내용을 고려하여 확률 수정", PURPLE),
    ("R4", "반박", "이탈자(outlier)가 자신의 견해를 정당화", YELLOW),
    ("R5", "최종 확정", "최종 확률 제출 + 이탈자 리포트", GREEN),
]

for i, (rnd, title, desc, color) in enumerate(rounds_data):
    y = Inches(4.1) + Inches(i * 0.6)
    # Round badge
    add_shape(slide, Inches(0.8), y, Inches(0.6), Inches(0.45), color)
    add_text(slide, Inches(0.8), y + Inches(0.05), Inches(0.6), Inches(0.35),
             rnd, size=12, color=BG_DARK, bold=True, align=PP_ALIGN.CENTER)
    add_text(slide, Inches(1.6), y + Inches(0.02), Inches(1.8), Inches(0.4),
             title, size=13, color=WHITE, bold=True)
    add_text(slide, Inches(3.5), y + Inches(0.05), Inches(5), Inches(0.4),
             desc, size=12, color=GRAY)

# Right side: Key insight
add_shape(slide, Inches(8.8), Inches(3.6), Inches(4.0), Inches(3.5), BG_CARD, PURPLE)
add_text(slide, Inches(9.1), Inches(3.8), Inches(3.5), Inches(0.4),
         "WHY DEBATE?", size=14, color=PURPLE, bold=True)
add_bullet_list(slide, Inches(9.1), Inches(4.3), Inches(3.5), Inches(2.5), [
    "단일 AI는 편향에 취약",
    "다수 관점이 극단값을 보정",
    "실제 데이터가 환각을 차단",
    "라운드 진행으로 수렴 유도",
    "이탈자 분석이 불확실성 표면화",
], size=12, color=GRAY, spacing=Pt(6))

# ============================================================
# SLIDE 5: 데이터 수집 & 확률 블렌딩
# ============================================================
slide = prs.slides.add_slide(prs.slide_layouts[6])
set_bg(slide)
add_shape(slide, Inches(0), Inches(0), Inches(13.333), Inches(0.06), CYAN)

add_text(slide, Inches(0.8), Inches(0.3), Inches(8), Inches(0.6),
         "04  데이터 수집 & 확률 블렌딩", size=28, color=CYAN, bold=True)
add_shape(slide, Inches(0.8), Inches(1.0), Inches(11.7), Inches(0.02), RGBColor(0x1F, 0x29, 0x37))

# Data sources
sources = [
    ("OpenWeather API", "날씨 시장", "온도/습도 예보 기반\n확률 추정", "data_confidence = 0.8", CYAN, "80%"),
    ("Coingecko API", "크립토 시장", "가격/변동성/추세\n기반 확률 추정", "data_confidence = 0.5", ORANGE, "50%"),
    ("Sports API", "스포츠 시장", "팀 전적/ELO 레이팅\n기반 확률 추정", "data_confidence = 0.3~0.7", GREEN, "50%"),
    ("RSS Feeds", "일반 시장", "BBC/NYT 뉴스로\n컨텍스트 제공", "debate only (no blend)", BLUE, "0%"),
]

for i, (api, market, desc, conf, color, pct) in enumerate(sources):
    x = Inches(0.8) + Inches(i * 3.1)
    add_shape(slide, x, Inches(1.3), Inches(2.8), Inches(2.2), BG_CARD, color)
    add_text(slide, x + Inches(0.15), Inches(1.45), Inches(2.5), Inches(0.3),
             api, size=13, color=color, bold=True)
    add_text(slide, x + Inches(0.15), Inches(1.8), Inches(2.5), Inches(0.3),
             market, size=11, color=WHITE, bold=True)
    add_text(slide, x + Inches(0.15), Inches(2.1), Inches(2.5), Inches(0.7),
             desc, size=10, color=GRAY)
    add_text(slide, x + Inches(0.15), Inches(2.9), Inches(2.5), Inches(0.3),
             conf, size=9, color=MUTED)

# Blending formula
add_shape(slide, Inches(0.8), Inches(3.9), Inches(11.7), Inches(1.5), BG_CARD, PURPLE)
add_text(slide, Inches(1.1), Inches(4.0), Inches(5), Inches(0.4),
         "DATA BLENDING FORMULA", size=14, color=PURPLE, bold=True)
add_text(slide, Inches(1.1), Inches(4.5), Inches(10), Inches(0.4),
         "P_final  =  (data_confidence  x  P_data)  +  ((1 - data_confidence)  x  P_debate)",
         size=18, color=WHITE, bold=True, font_name="Consolas")
add_text(slide, Inches(1.1), Inches(5.0), Inches(10), Inches(0.3),
         "실제 데이터 모델과 AI 디베이트 결과를 신뢰도에 따라 가중 평균하여 최종 확률 산출",
         size=12, color=GRAY)

# Bottom: Why this matters
add_shape(slide, Inches(0.8), Inches(5.7), Inches(5.5), Inches(1.3), BG_CARD, RGBColor(0x1F, 0x29, 0x37))
add_text(slide, Inches(1.1), Inches(5.85), Inches(5), Inches(0.3),
         "DATA = Ground Truth", size=13, color=CYAN, bold=True)
add_text(slide, Inches(1.1), Inches(6.2), Inches(5), Inches(0.6),
         "날씨 예보, 실시간 가격 데이터 등 객관적 사실에 기반\nLLM 환각(hallucination)을 방지하는 앵커 역할",
         size=11, color=GRAY)

add_shape(slide, Inches(7.0), Inches(5.7), Inches(5.5), Inches(1.3), BG_CARD, RGBColor(0x1F, 0x29, 0x37))
add_text(slide, Inches(7.3), Inches(5.85), Inches(5), Inches(0.3),
         "DEBATE = Nuance", size=13, color=PURPLE, bold=True)
add_text(slide, Inches(7.3), Inches(6.2), Inches(5), Inches(0.6),
         "데이터로 포착하기 어려운 맥락 (정산 조건, 시장 심리 등)\n다수 관점의 토론으로 보완",
         size=11, color=GRAY)

# ============================================================
# SLIDE 6: 리스크 관리
# ============================================================
slide = prs.slides.add_slide(prs.slide_layouts[6])
set_bg(slide)
add_shape(slide, Inches(0), Inches(0), Inches(13.333), Inches(0.06), CYAN)

add_text(slide, Inches(0.8), Inches(0.3), Inches(5), Inches(0.6),
         "05  리스크 관리", size=28, color=CYAN, bold=True)
add_shape(slide, Inches(0.8), Inches(1.0), Inches(11.7), Inches(0.02), RGBColor(0x1F, 0x29, 0x37))

# Kelly
add_shape(slide, Inches(0.8), Inches(1.3), Inches(5.8), Inches(2.8), BG_CARD, GREEN)
add_text(slide, Inches(1.1), Inches(1.45), Inches(5), Inches(0.4),
         "KELLY CRITERION", size=14, color=GREEN, bold=True)
add_text(slide, Inches(1.1), Inches(1.9), Inches(5), Inches(0.4),
         "f* = (b x p - q) / b", size=20, color=WHITE, bold=True, font_name="Consolas")
add_text(slide, Inches(1.1), Inches(2.4), Inches(5.2), Inches(0.3),
         "position = bankroll x f* x kelly_fraction x confidence", size=12, color=GRAY, font_name="Consolas")
add_bullet_list(slide, Inches(1.1), Inches(2.9), Inches(5), Inches(1.0), [
    "수학적 최적 베팅 크기의 일부분만 사용 (0.08x)",
    "신뢰도 낮으면 포지션 축소 (최대 80% 감소)",
    "데이터 기반 시장은 2x Kelly (높은 확신)",
], size=11, color=GRAY, spacing=Pt(4))

# Guards
add_shape(slide, Inches(7.0), Inches(1.3), Inches(5.8), Inches(2.8), BG_CARD, RED)
add_text(slide, Inches(7.3), Inches(1.45), Inches(5), Inches(0.4),
         "POSITION GUARDS", size=14, color=RED, bold=True)
add_bullet_list(slide, Inches(7.3), Inches(1.9), Inches(5.2), Inches(2.0), [
    "최대 노출: 뱅크롤의 60%",
    "최대 15개 시장 동시 보유 (분산)",
    "중복 시장 차단 (ID, condition, token 체크)",
    "유사 질문 쌍 차단 (상관 노출 방지)",
    "최소 주문: $1 (Polymarket 최소)",
    "USDC 잔고 < 주문금액 시 스킵",
], size=11, color=GRAY, spacing=Pt(4))

# Exit management
add_shape(slide, Inches(0.8), Inches(4.4), Inches(5.8), Inches(2.7), BG_CARD, YELLOW)
add_text(slide, Inches(1.1), Inches(4.55), Inches(5), Inches(0.4),
         "EXIT MANAGEMENT", size=14, color=YELLOW, bold=True)

exit_items = [
    ("P1", "익절", "ROI >= 50%", GREEN),
    ("P2", "엣지 반전", "시장이 3%+ 반대로 이동", ORANGE),
    ("P3", "손절", "ROI <= -60%", RED),
    ("P4", "스테일", "7일+ 보유, |ROI| < 15%", MUTED),
]
for i, (pri, name, cond, color) in enumerate(exit_items):
    y = Inches(5.1) + Inches(i * 0.45)
    add_text(slide, Inches(1.3), y, Inches(0.5), Inches(0.3),
             pri, size=11, color=color, bold=True)
    add_text(slide, Inches(1.9), y, Inches(1.2), Inches(0.3),
             name, size=12, color=WHITE, bold=True)
    add_text(slide, Inches(3.3), y, Inches(3), Inches(0.3),
             cond, size=11, color=GRAY)

# Budget
add_shape(slide, Inches(7.0), Inches(4.4), Inches(5.8), Inches(2.7), BG_CARD, BLUE)
add_text(slide, Inches(7.3), Inches(4.55), Inches(5), Inches(0.4),
         "API BUDGET TRACKING", size=14, color=BLUE, bold=True)
add_bullet_list(slide, Inches(7.3), Inches(5.0), Inches(5.2), Inches(2.0), [
    "일일/월간 API 비용 한도 설정",
    "디베이트 전 예상 비용 사전 계산",
    "예산 부족 시 해당 시장 스킵",
    "예산 소진 시 거래 자동 중단",
    "Claude Judge가 저품질 거래 최종 차단",
], size=11, color=GRAY, spacing=Pt(4))

# ============================================================
# SLIDE 7: 실시간 대시보드
# ============================================================
slide = prs.slides.add_slide(prs.slide_layouts[6])
set_bg(slide)
add_shape(slide, Inches(0), Inches(0), Inches(13.333), Inches(0.06), CYAN)

add_text(slide, Inches(0.8), Inches(0.3), Inches(5), Inches(0.6),
         "06  실시간 대시보드", size=28, color=CYAN, bold=True)
add_shape(slide, Inches(0.8), Inches(1.0), Inches(11.7), Inches(0.02), RGBColor(0x1F, 0x29, 0x37))

# Dashboard features
features = [
    ("디베이트 시각화", "에이전트별 확률 수렴 과정을\n실시간 그래프로 표시", PURPLE),
    ("포트폴리오 추적", "가상 잔고, PNL, ROI,\n승률 실시간 업데이트", GREEN),
    ("거래 히스토리", "모든 거래의 확률 추정,\n신뢰도, 판단 근거 기록", BLUE),
    ("에이전트 리더보드", "시장 유형별 에이전트\n정확도 랭킹", YELLOW),
    ("API 예산 모니터", "일일/월간 API 비용\n소비량 실시간 추적", RED),
    ("디베이트 시뮬레이터", "가상 시나리오로\n에이전트 토론 테스트", CYAN),
]

for i, (title, desc, color) in enumerate(features):
    row = i // 3
    col = i % 3
    x = Inches(0.8) + Inches(col * 4.1)
    y = Inches(1.3) + Inches(row * 2.6)
    add_shape(slide, x, y, Inches(3.8), Inches(2.2), BG_CARD, color)
    add_text(slide, x + Inches(0.2), y + Inches(0.2), Inches(3.4), Inches(0.4),
             title, size=16, color=color, bold=True)
    add_text(slide, x + Inches(0.2), y + Inches(0.7), Inches(3.4), Inches(1.0),
             desc, size=13, color=GRAY)

# Tech note
add_text(slide, Inches(0.8), Inches(6.7), Inches(11), Inches(0.4),
         "FastAPI + WebSocket 기반  |  15초 폴링 fallback  |  Canvas 기반 차트 렌더링  |  localStorage 상태 유지",
         size=11, color=MUTED, align=PP_ALIGN.CENTER)

# ============================================================
# SLIDE 8: 성과 & 향후 계획
# ============================================================
slide = prs.slides.add_slide(prs.slide_layouts[6])
set_bg(slide)
add_shape(slide, Inches(0), Inches(0), Inches(13.333), Inches(0.06), CYAN)

add_text(slide, Inches(0.8), Inches(0.3), Inches(5), Inches(0.6),
         "07  실전 성과 & 향후 계획", size=28, color=CYAN, bold=True)
add_shape(slide, Inches(0.8), Inches(1.0), Inches(11.7), Inches(0.02), RGBColor(0x1F, 0x29, 0x37))

# Performance metrics
metrics = [
    ("109W / 33L", "거래 기록", GREEN),
    ("76.8%", "승률", GREEN),
    ("+$21.46", "실현 수익", GREEN),
    ("+10.7%", "ROI", GREEN),
    ("$200", "뱅크롤", CYAN),
    ("$221.46", "현재 잔고", CYAN),
]

for i, (val, label, color) in enumerate(metrics):
    col = i % 3
    row = i // 3
    x = Inches(0.8) + Inches(col * 2.1)
    y = Inches(1.3) + Inches(row * 1.6)
    add_shape(slide, x, y, Inches(1.9), Inches(1.3), BG_CARD, RGBColor(0x1F, 0x29, 0x37))
    add_text(slide, x, y + Inches(0.15), Inches(1.9), Inches(0.5),
             val, size=24, color=color, bold=True, align=PP_ALIGN.CENTER)
    add_text(slide, x, y + Inches(0.75), Inches(1.9), Inches(0.3),
             label, size=12, color=GRAY, align=PP_ALIGN.CENTER)

# Strengths
add_shape(slide, Inches(7.2), Inches(1.3), Inches(5.5), Inches(2.9), BG_CARD, GREEN)
add_text(slide, Inches(7.5), Inches(1.45), Inches(5), Inches(0.4),
         "STRENGTHS", size=14, color=GREEN, bold=True)
add_bullet_list(slide, Inches(7.5), Inches(1.9), Inches(5), Inches(2.0), [
    "데이터 기반 디베이트 -> LLM 환각 방지",
    "다중 관점으로 단일 모델 편향 제거",
    "자동 포지션 관리 (진입/퇴출/손절)",
    "비용 제어 가능 (API 예산 시스템)",
    "완전 자율 운영 (24/7 무인 트레이딩)",
], size=12, color=GRAY, spacing=Pt(4))

# Future plans
add_shape(slide, Inches(0.8), Inches(4.7), Inches(5.8), Inches(2.3), BG_CARD, PURPLE)
add_text(slide, Inches(1.1), Inches(4.85), Inches(5), Inches(0.4),
         "NEXT STEPS", size=14, color=PURPLE, bold=True)
add_bullet_list(slide, Inches(1.1), Inches(5.3), Inches(5.2), Inches(1.5), [
    "에이전트 확장 (8명: +CryptoAnalyst, NewsTrader, MarketMaker)",
    "Prompt Caching 적용으로 API 비용 40% 절감",
    "백테스트 프레임워크 구축",
    "멀티체인 지원 (Azuro, Overtime 등)",
], size=12, color=GRAY, spacing=Pt(4))

add_shape(slide, Inches(7.2), Inches(4.7), Inches(5.5), Inches(2.3), BG_CARD, YELLOW)
add_text(slide, Inches(7.5), Inches(4.85), Inches(5), Inches(0.4),
         "CHALLENGES", size=14, color=YELLOW, bold=True)
add_bullet_list(slide, Inches(7.5), Inches(5.3), Inches(5), Inches(1.5), [
    "API 레이트 리밋 관리 (50 req/min)",
    "시장 유동성 부족 시 슬리피지",
    "정산 조건 해석의 모호성",
    "뉴스 기반 급변 시장 대응 속도",
], size=12, color=GRAY, spacing=Pt(4))

# ============================================================
# SLIDE 9: Thank you
# ============================================================
slide = prs.slides.add_slide(prs.slide_layouts[6])
set_bg(slide)
add_shape(slide, Inches(0), Inches(0), Inches(13.333), Inches(0.06), CYAN)

add_text(slide, Inches(1.5), Inches(2.2), Inches(10), Inches(0.8),
         "MIROFISH", size=52, color=CYAN, bold=True, align=PP_ALIGN.CENTER)
add_text(slide, Inches(1.5), Inches(3.2), Inches(10), Inches(0.6),
         "AI-Powered Prediction Market Intelligence", size=22, color=GRAY, align=PP_ALIGN.CENTER)

add_shape(slide, Inches(5.5), Inches(4.2), Inches(2.3), Inches(0.03), PURPLE)

add_text(slide, Inches(1.5), Inches(4.8), Inches(10), Inches(0.5),
         "github.com/CoinJaws/mirofish_polymarket", size=16, color=BLUE, align=PP_ALIGN.CENTER)

add_text(slide, Inches(1.5), Inches(5.8), Inches(10), Inches(0.4),
         "Thank You", size=20, color=WHITE, bold=True, align=PP_ALIGN.CENTER)

# ============================================================
# SAVE
# ============================================================
output_path = r"C:\Users\desti\OneDrive\문서\miro\MiroFish_프로젝트소개.pptx"
prs.save(output_path)
print(f"PPT saved: {output_path}")
