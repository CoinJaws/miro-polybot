"""Kelly Criterion 로직 설명 슬라이드 추가"""
from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN
from pptx.enum.shapes import MSO_SHAPE

# Colors (MiroFish theme)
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
BORDER = RGBColor(0x1F, 0x29, 0x37)

prs = Presentation(r"C:\Users\desti\OneDrive\문서\miro\MiroFish_프로젝트소개.pptx")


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


def add_bullet_list(slide, left, top, width, height, items, size=14, color=GRAY, spacing=Pt(6)):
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


# Find the Thank You slide (last slide) - we'll insert before it
thank_you_idx = len(prs.slides) - 1

# ============================================================
# SLIDE A: Kelly Criterion - 왜 필요한가?
# ============================================================
slide = prs.slides.add_slide(prs.slide_layouts[6])
set_bg(slide)
add_shape(slide, Inches(0), Inches(0), Inches(13.333), Inches(0.06), CYAN)

add_text(slide, Inches(0.8), Inches(0.3), Inches(8), Inches(0.6),
         "KELLY CRITERION - 왜 필요한가?", size=28, color=CYAN, bold=True)
add_shape(slide, Inches(0.8), Inches(1.0), Inches(11.7), Inches(0.02), BORDER)

# Problem scenario - 3 cards
# Card 1: Too much
add_shape(slide, Inches(0.8), Inches(1.3), Inches(3.6), Inches(2.8), BG_CARD, RED)
add_text(slide, Inches(1.1), Inches(1.45), Inches(3), Inches(0.4),
         "TOO AGGRESSIVE", size=13, color=RED, bold=True)
add_text(slide, Inches(1.1), Inches(1.9), Inches(3.2), Inches(0.5),
         "자금의 50% 베팅", size=22, color=WHITE, bold=True)
add_text(slide, Inches(1.1), Inches(2.5), Inches(3.2), Inches(0.4),
         "승률 76%여도", size=14, color=GRAY)
add_text(slide, Inches(1.1), Inches(2.9), Inches(3.2), Inches(0.4),
         "연속 2패 = 자금 75% 증발", size=14, color=RED, bold=True)
add_text(slide, Inches(1.1), Inches(3.4), Inches(3.2), Inches(0.4),
         "$200 -> $50", size=18, color=RED, bold=True)

# Card 2: Too little
add_shape(slide, Inches(4.8), Inches(1.3), Inches(3.6), Inches(2.8), BG_CARD, YELLOW)
add_text(slide, Inches(5.1), Inches(1.45), Inches(3), Inches(0.4),
         "TOO CONSERVATIVE", size=13, color=YELLOW, bold=True)
add_text(slide, Inches(5.1), Inches(1.9), Inches(3.2), Inches(0.5),
         "자금의 0.1% 베팅", size=22, color=WHITE, bold=True)
add_text(slide, Inches(5.1), Inches(2.5), Inches(3.2), Inches(0.4),
         "안전하지만", size=14, color=GRAY)
add_text(slide, Inches(5.1), Inches(2.9), Inches(3.2), Inches(0.4),
         "100번 이겨도 수익 미미", size=14, color=YELLOW, bold=True)
add_text(slide, Inches(5.1), Inches(3.4), Inches(3.2), Inches(0.4),
         "$200 -> $203", size=18, color=YELLOW, bold=True)

# Card 3: Kelly optimal
add_shape(slide, Inches(8.8), Inches(1.3), Inches(3.6), Inches(2.8), BG_CARD, GREEN)
add_text(slide, Inches(9.1), Inches(1.45), Inches(3), Inches(0.4),
         "KELLY OPTIMAL", size=13, color=GREEN, bold=True)
add_text(slide, Inches(9.1), Inches(1.9), Inches(3.2), Inches(0.5),
         "수학적 최적 비율", size=22, color=WHITE, bold=True)
add_text(slide, Inches(9.1), Inches(2.5), Inches(3.2), Inches(0.4),
         "장기 자금 성장 극대화", size=14, color=GRAY)
add_text(slide, Inches(9.1), Inches(2.9), Inches(3.2), Inches(0.4),
         "파산 확률 최소화", size=14, color=GREEN, bold=True)
add_text(slide, Inches(9.1), Inches(3.4), Inches(3.2), Inches(0.4),
         "$200 -> $280+", size=18, color=GREEN, bold=True)

# Origin story
add_shape(slide, Inches(0.8), Inches(4.5), Inches(11.7), Inches(1.2), BG_CARD, BORDER)
add_text(slide, Inches(1.1), Inches(4.6), Inches(3), Inches(0.4),
         "ORIGIN", size=12, color=CYAN, bold=True)
add_text(slide, Inches(1.1), Inches(5.0), Inches(11), Inches(0.6),
         "1956년 John L. Kelly Jr. (벨 연구소) - 정보이론 논문에서 최초 발표. 이후 Edward Thorp가 블랙잭/주식에 적용하여 유명해짐.",
         size=13, color=GRAY)

# Where it's used
add_text(slide, Inches(0.8), Inches(6.0), Inches(11), Inches(0.4),
         "현재 사용처", size=14, color=WHITE, bold=True)

uses = [
    ("헤지펀드", "Renaissance, Bridgewater 등 퀀트 펀드", BLUE),
    ("스포츠 베팅", "프로 베터의 표준 사이징 공식", GREEN),
    ("예측 시장", "Polymarket 등 반복 베팅 최적화", PURPLE),
    ("포커", "토너먼트 바이인 최적화", YELLOW),
]
for i, (name, desc, color) in enumerate(uses):
    x = Inches(0.8) + Inches(i * 3.1)
    add_shape(slide, x, Inches(6.4), Inches(2.8), Inches(0.7), BG_CARD, color)
    add_text(slide, x + Inches(0.15), Inches(6.45), Inches(1.2), Inches(0.3),
             name, size=12, color=color, bold=True)
    add_text(slide, x + Inches(1.3), Inches(6.47), Inches(1.4), Inches(0.5),
             desc, size=9, color=GRAY)


# ============================================================
# SLIDE B: Kelly 공식 분해
# ============================================================
slide = prs.slides.add_slide(prs.slide_layouts[6])
set_bg(slide)
add_shape(slide, Inches(0), Inches(0), Inches(13.333), Inches(0.06), CYAN)

add_text(slide, Inches(0.8), Inches(0.3), Inches(8), Inches(0.6),
         "KELLY CRITERION - 공식 분해", size=28, color=CYAN, bold=True)
add_shape(slide, Inches(0.8), Inches(1.0), Inches(11.7), Inches(0.02), BORDER)

# Main formula
add_shape(slide, Inches(0.8), Inches(1.3), Inches(11.7), Inches(1.6), BG_CARD, GREEN)
add_text(slide, Inches(1.1), Inches(1.4), Inches(3), Inches(0.3),
         "KELLY FORMULA", size=12, color=GREEN, bold=True)
add_text(slide, Inches(1.1), Inches(1.8), Inches(11), Inches(0.6),
         "f*  =  ( b  x  p  -  q )  /  b", size=36, color=WHITE, bold=True, font_name="Consolas")

# Variable explanation boxes
vars_data = [
    ("f*", "최적 베팅 비율", "전체 자금 중 걸어야 할 %", GREEN),
    ("b", "배당률 (odds)", "(1 / 가격) - 1", CYAN),
    ("p", "이길 확률", "MiroFish 디베이트 결과", PURPLE),
    ("q", "질 확률", "1 - p", RED),
]

for i, (var, name, desc, color) in enumerate(vars_data):
    x = Inches(0.8) + Inches(i * 3.05)
    add_shape(slide, x, Inches(3.2), Inches(2.8), Inches(1.3), BG_CARD, color)
    add_text(slide, x + Inches(0.15), Inches(3.3), Inches(0.6), Inches(0.5),
             var, size=28, color=color, bold=True, font_name="Consolas")
    add_text(slide, x + Inches(0.8), Inches(3.35), Inches(1.8), Inches(0.3),
             name, size=13, color=WHITE, bold=True)
    add_text(slide, x + Inches(0.8), Inches(3.7), Inches(1.8), Inches(0.5),
             desc, size=11, color=GRAY)

# Example calculation
add_shape(slide, Inches(0.8), Inches(4.8), Inches(5.8), Inches(2.5), BG_CARD, YELLOW)
add_text(slide, Inches(1.1), Inches(4.9), Inches(5), Inches(0.3),
         "EXAMPLE", size=12, color=YELLOW, bold=True)
add_text(slide, Inches(1.1), Inches(5.25), Inches(5.2), Inches(0.3),
         '"서울 최고기온 22도?" YES 가격 = 40센트', size=13, color=WHITE, bold=True)
add_text(slide, Inches(1.1), Inches(5.6), Inches(5.2), Inches(0.3),
         "MiroFish 디베이트 결과: 이길 확률 65%", size=13, color=WHITE, bold=True)

calc_lines = [
    ("b = (1 / 0.4) - 1 = 1.5", CYAN),
    ("p = 0.65,  q = 0.35", PURPLE),
    ("f* = (1.5 x 0.65 - 0.35) / 1.5", WHITE),
    ("f* = 0.417  (41.7%)", GREEN),
]
for i, (line, color) in enumerate(calc_lines):
    add_text(slide, Inches(1.1), Inches(6.0) + Inches(i * 0.3), Inches(5.2), Inches(0.3),
             line, size=12, color=color, font_name="Consolas")

# Insight box
add_shape(slide, Inches(7.0), Inches(4.8), Inches(5.5), Inches(2.5), BG_CARD, PURPLE)
add_text(slide, Inches(7.3), Inches(4.9), Inches(5), Inches(0.3),
         "INSIGHT", size=12, color=PURPLE, bold=True)
add_text(slide, Inches(7.3), Inches(5.3), Inches(5), Inches(0.4),
         "Full Kelly = 41.7%", size=24, color=WHITE, bold=True)
add_text(slide, Inches(7.3), Inches(5.8), Inches(5), Inches(0.3),
         "$200의 41.7% = $83.40 베팅?!", size=16, color=RED, bold=True)
add_text(slide, Inches(7.3), Inches(6.2), Inches(5), Inches(0.3),
         "너무 공격적!", size=14, color=RED)
add_text(slide, Inches(7.3), Inches(6.6), Inches(5), Inches(0.5),
         "확률 추정이 틀리면 큰 손실 발생\n-> MiroFish는 Kelly의 8%만 사용", size=12, color=GRAY)


# ============================================================
# SLIDE C: MiroFish 적용 - Fractional Kelly
# ============================================================
slide = prs.slides.add_slide(prs.slide_layouts[6])
set_bg(slide)
add_shape(slide, Inches(0), Inches(0), Inches(13.333), Inches(0.06), CYAN)

add_text(slide, Inches(0.8), Inches(0.3), Inches(8), Inches(0.6),
         "MIROFISH 적용 - FRACTIONAL KELLY", size=28, color=CYAN, bold=True)
add_shape(slide, Inches(0.8), Inches(1.0), Inches(11.7), Inches(0.02), BORDER)

# Full formula
add_shape(slide, Inches(0.8), Inches(1.3), Inches(11.7), Inches(1.2), BG_CARD, GREEN)
add_text(slide, Inches(1.1), Inches(1.4), Inches(3), Inches(0.3),
         "MIROFISH POSITION SIZING", size=12, color=GREEN, bold=True)
add_text(slide, Inches(1.1), Inches(1.75), Inches(11), Inches(0.5),
         "position  =  bankroll  x  f*  x  kelly_fraction  x  confidence",
         size=24, color=WHITE, bold=True, font_name="Consolas")

# 4 multiplier explanation cards
multipliers = [
    ("bankroll", "$200", "전체 운용 자금", "Kelly 계산의 기준", CYAN),
    ("f*", "0.417", "Kelly 최적 비율", "공식으로 계산된 수학적 최적값", GREEN),
    ("kelly_fraction", "0.08", "안전 계수 (8%)", "Full Kelly의 8%만 사용\n추정 오차에 대한 보험", YELLOW),
    ("confidence", "0.65", "디베이트 합의도", "에이전트 합의 약하면 축소\n강하면 확대 (최대 1.0)", PURPLE),
]

for i, (name, val, title, desc, color) in enumerate(multipliers):
    x = Inches(0.8) + Inches(i * 3.05)
    add_shape(slide, x, Inches(2.8), Inches(2.8), Inches(2.2), BG_CARD, color)
    add_text(slide, x + Inches(0.15), Inches(2.9), Inches(2.5), Inches(0.3),
             name, size=11, color=color, bold=True, font_name="Consolas")
    add_text(slide, x + Inches(0.15), Inches(3.2), Inches(2.5), Inches(0.5),
             val, size=32, color=WHITE, bold=True, font_name="Consolas")
    add_text(slide, x + Inches(0.15), Inches(3.8), Inches(2.5), Inches(0.3),
             title, size=12, color=WHITE, bold=True)
    add_text(slide, x + Inches(0.15), Inches(4.15), Inches(2.5), Inches(0.6),
             desc, size=10, color=GRAY)

# Calculation walkthrough
add_shape(slide, Inches(0.8), Inches(5.3), Inches(7.5), Inches(2.0), BG_CARD, BORDER)
add_text(slide, Inches(1.1), Inches(5.4), Inches(3), Inches(0.3),
         "CALCULATION", size=12, color=CYAN, bold=True)

steps = [
    ("$200  x  0.417  x  0.08  x  0.65", WHITE),
    ("= $200 x 0.02168", GRAY),
    ("= $4.34", GREEN),
]
for i, (line, color) in enumerate(steps):
    sz = 14 if i < 2 else 24
    b = i == 2
    add_text(slide, Inches(1.1), Inches(5.8) + Inches(i * 0.4), Inches(7), Inches(0.4),
             line, size=sz, color=color, bold=b, font_name="Consolas")

# Result highlight
add_shape(slide, Inches(8.8), Inches(5.3), Inches(3.7), Inches(2.0), GREEN)
add_text(slide, Inches(8.8), Inches(5.5), Inches(3.7), Inches(0.5),
         "$4.34", size=44, color=BG_DARK, bold=True, align=PP_ALIGN.CENTER, font_name="Consolas")
add_text(slide, Inches(8.8), Inches(6.1), Inches(3.7), Inches(0.3),
         "최종 베팅 금액", size=14, color=BG_DARK, bold=True, align=PP_ALIGN.CENTER)
add_text(slide, Inches(8.8), Inches(6.5), Inches(3.7), Inches(0.5),
         "Full Kelly $83 대비 95% 축소\n파산 위험 거의 0%", size=11, color=RGBColor(0x06, 0x5F, 0x46), align=PP_ALIGN.CENTER)


# ============================================================
# SLIDE D: 상황별 Kelly 적용
# ============================================================
slide = prs.slides.add_slide(prs.slide_layouts[6])
set_bg(slide)
add_shape(slide, Inches(0), Inches(0), Inches(13.333), Inches(0.06), CYAN)

add_text(slide, Inches(0.8), Inches(0.3), Inches(8), Inches(0.6),
         "상황별 KELLY 적용 시나리오", size=28, color=CYAN, bold=True)
add_shape(slide, Inches(0.8), Inches(1.0), Inches(11.7), Inches(0.02), BORDER)

# Scenario comparison table
scenarios = [
    ("HIGH CONFIDENCE\n날씨 데이터 기반",
     "서울 최고기온 22도?\n예보: 21도 (내일)",
     "p=0.75, conf=0.92\ndata_confidence=0.8",
     "2x Kelly (데이터 확신)\n$200 x 0.50 x 0.16 x 0.92",
     "$14.72", GREEN),
    ("MEDIUM CONFIDENCE\n크립토 데이터 기반",
     "BTC $70K 도달?\n현재: $65K, 변동성 높음",
     "p=0.60, conf=0.65\ndata_confidence=0.5",
     "2x Kelly (데이터 있음)\n$200 x 0.33 x 0.16 x 0.65",
     "$6.86", YELLOW),
    ("LOW CONFIDENCE\n데이터 없음 (의견만)",
     "MegaETH 에어드랍?\n뉴스/소문 기반",
     "p=0.55, conf=0.45\nno data model",
     "1x Kelly (의견만)\n$200 x 0.18 x 0.08 x 0.45",
     "$1.30", RED),
    ("NO TRADE\n합의 실패",
     "공화당 일리노이 승리?\n에이전트 의견 분산",
     "p=0.52, conf=0.30\nedge 2% < threshold",
     "Kelly 계산 전\n엣지 부족으로 SKIP",
     "PASS", MUTED),
]

for i, (title, market, params, calc, result, color) in enumerate(scenarios):
    y = Inches(1.3) + Inches(i * 1.45)
    # Title card
    add_shape(slide, Inches(0.8), y, Inches(2.5), Inches(1.2), BG_CARD, color)
    add_text(slide, Inches(0.95), y + Inches(0.1), Inches(2.2), Inches(0.8),
             title, size=11, color=color, bold=True)
    # Market
    add_shape(slide, Inches(3.5), y, Inches(2.8), Inches(1.2), BG_CARD, BORDER)
    add_text(slide, Inches(3.65), y + Inches(0.05), Inches(2.5), Inches(0.25),
             "MARKET", size=9, color=MUTED, bold=True)
    add_text(slide, Inches(3.65), y + Inches(0.3), Inches(2.5), Inches(0.8),
             market, size=10, color=GRAY)
    # Params
    add_shape(slide, Inches(6.5), y, Inches(2.3), Inches(1.2), BG_CARD, BORDER)
    add_text(slide, Inches(6.65), y + Inches(0.05), Inches(2), Inches(0.25),
             "PARAMS", size=9, color=MUTED, bold=True)
    add_text(slide, Inches(6.65), y + Inches(0.3), Inches(2), Inches(0.8),
             params, size=10, color=GRAY, font_name="Consolas")
    # Calc
    add_shape(slide, Inches(9.0), y, Inches(2.8), Inches(1.2), BG_CARD, BORDER)
    add_text(slide, Inches(9.15), y + Inches(0.05), Inches(2.5), Inches(0.25),
             "SIZING", size=9, color=MUTED, bold=True)
    add_text(slide, Inches(9.15), y + Inches(0.3), Inches(2.5), Inches(0.8),
             calc, size=9, color=GRAY, font_name="Consolas")
    # Result
    add_shape(slide, Inches(12.0), y, Inches(1.0), Inches(1.2), color if result != "PASS" else BG_CARD, color)
    res_color = BG_DARK if result != "PASS" else MUTED
    add_text(slide, Inches(12.0), y + Inches(0.2), Inches(1.0), Inches(0.6),
             result, size=14 if result != "PASS" else 12, color=res_color, bold=True, align=PP_ALIGN.CENTER, font_name="Consolas")

# Bottom insight
add_shape(slide, Inches(0.8), Inches(7.15), Inches(11.7), Inches(0.01), BORDER)

# Move Thank You slide to the end (reorder)
# python-pptx doesn't support slide reorder easily, so the new slides are already at the end

output_path = r"C:\Users\desti\OneDrive\문서\miro\MiroFish_프로젝트소개.pptx"
prs.save(output_path)
print(f"Kelly slides added. Total slides: {len(prs.slides)}")
