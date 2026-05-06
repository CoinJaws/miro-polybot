"""에이전트 디베이트 로직 설명 슬라이드 1장 추가"""
from pptx import Presentation
from pptx.util import Inches, Pt, Emu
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
PINK = RGBColor(0xEC, 0x48, 0x99)
TEAL = RGBColor(0x14, 0xB8, 0xA6)
BORDER = RGBColor(0x1F, 0x29, 0x37)

prs = Presentation(r"C:\Users\desti\OneDrive\문서\miro\MiroFish_프로젝트소개.pptx")
SW = prs.slide_width   # 10 inches
SH = prs.slide_height  # 7.5 inches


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


def add_rect(slide, left, top, width, height, fill_color):
    shape = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, left, top, width, height)
    shape.fill.solid()
    shape.fill.fore_color.rgb = fill_color
    shape.line.fill.background()
    return shape


def add_circle(slide, left, top, size, fill_color):
    shape = slide.shapes.add_shape(MSO_SHAPE.OVAL, left, top, size, size)
    shape.fill.solid()
    shape.fill.fore_color.rgb = fill_color
    shape.line.fill.background()
    return shape


def add_text(slide, left, top, width, height, text, size=18, color=WHITE, bold=False, align=PP_ALIGN.LEFT, font_name="맑은 고딕"):
    txBox = slide.shapes.add_textbox(left, top, width, height)
    tf = txBox.text_frame
    tf.word_wrap = True
    tf.margin_left = 0
    tf.margin_right = 0
    tf.margin_top = 0
    tf.margin_bottom = 0
    p = tf.paragraphs[0]
    p.text = text
    p.font.size = Pt(size)
    p.font.color.rgb = color
    p.font.bold = bold
    p.font.name = font_name
    p.alignment = align
    return txBox


def add_arrow_right(slide, left, top, width, height, color=MUTED):
    """Horizontal arrow shape."""
    shape = slide.shapes.add_shape(MSO_SHAPE.RIGHT_ARROW, left, top, width, height)
    shape.fill.solid()
    shape.fill.fore_color.rgb = color
    shape.line.fill.background()
    return shape


def add_chevron(slide, left, top, width, height, color=MUTED):
    shape = slide.shapes.add_shape(MSO_SHAPE.CHEVRON, left, top, width, height)
    shape.fill.solid()
    shape.fill.fore_color.rgb = color
    shape.line.fill.background()
    return shape


# ============================================================
# SLIDE: Agent Debate Logic (간단하게)
# ============================================================
slide_layout = prs.slide_layouts[6]  # blank
slide = prs.slides.add_slide(slide_layout)
set_bg(slide)

# Title
add_text(slide, Inches(0.6), Inches(0.3), Inches(8.8), Inches(0.5),
         "AGENT DEBATE LOGIC", size=28, color=CYAN, bold=True)
add_text(slide, Inches(0.6), Inches(0.72), Inches(8.8), Inches(0.35),
         "5명의 AI 에이전트가 3라운드 토론 후 합의 도출", size=14, color=GRAY)

# ── TOP SECTION: 5 Agents ──
agents = [
    ("DA", "DataAnalyst", "데이터 해석", BLUE),
    ("CE", "Calibration", "확률 보정", GREEN),
    ("RA", "RiskAssessor", "리스크 분석", RED),
    ("EH", "EdgeHunter", "엣지 탐색", PURPLE),
    ("CT", "Contrarian", "반대 의견", YELLOW),
]

agent_y = Inches(1.3)
agent_start_x = Inches(0.6)
agent_w = Inches(1.6)
agent_gap = Inches(0.15)

for i, (abbr, name, role, color) in enumerate(agents):
    x = agent_start_x + i * (agent_w + agent_gap)
    # Card background
    add_shape(slide, x, agent_y, agent_w, Inches(1.05), fill_color=BG_CARD, border_color=BORDER)
    # Color accent bar at top
    add_rect(slide, x, agent_y, agent_w, Inches(0.06), fill_color=color)
    # Agent abbreviation circle
    circle_size = Inches(0.4)
    cx = x + (agent_w - circle_size) // 2
    add_circle(slide, cx, agent_y + Inches(0.15), circle_size, fill_color=color)
    add_text(slide, cx, agent_y + Inches(0.22), circle_size, Inches(0.3),
             abbr, size=11, color=WHITE, bold=True, align=PP_ALIGN.CENTER)
    # Name
    add_text(slide, x + Inches(0.05), agent_y + Inches(0.6), agent_w - Inches(0.1), Inches(0.22),
             name, size=10, color=WHITE, bold=True, align=PP_ALIGN.CENTER)
    # Role
    add_text(slide, x + Inches(0.05), agent_y + Inches(0.8), agent_w - Inches(0.1), Inches(0.22),
             role, size=9, color=GRAY, align=PP_ALIGN.CENTER)

# ── BIG DOWN ARROW ──
add_text(slide, Inches(4.2), Inches(2.45), Inches(1.6), Inches(0.35),
         "▼  각자 의견 제시", size=11, color=MUTED, align=PP_ALIGN.CENTER)

# ── MIDDLE SECTION: 3 Rounds Flow ──
rounds_y = Inches(2.9)
round_data = [
    ("R1", "독립 분석", "각 에이전트가\n독립적으로 확률 추정", CYAN),
    ("R2", "상호 검토", "다른 에이전트 의견 확인\n반박 & 수정", BLUE),
    ("R3", "최종 합의", "수렴된 확률 도출\n아웃라이어 표시", GREEN),
]

round_w = Inches(2.6)
round_h = Inches(1.5)
round_start_x = Inches(0.6)
arrow_w = Inches(0.6)

for i, (label, title, desc, color) in enumerate(round_data):
    x = round_start_x + i * (round_w + arrow_w + Inches(0.1))

    # Round card
    add_shape(slide, x, rounds_y, round_w, round_h, fill_color=BG_CARD, border_color=BORDER)
    # Color left bar
    add_rect(slide, x, rounds_y, Inches(0.06), round_h, fill_color=color)

    # Round label badge
    add_shape(slide, x + Inches(0.2), rounds_y + Inches(0.15), Inches(0.5), Inches(0.3), fill_color=color)
    add_text(slide, x + Inches(0.2), rounds_y + Inches(0.17), Inches(0.5), Inches(0.28),
             label, size=12, color=WHITE, bold=True, align=PP_ALIGN.CENTER)

    # Round title
    add_text(slide, x + Inches(0.8), rounds_y + Inches(0.17), round_w - Inches(1.0), Inches(0.28),
             title, size=14, color=WHITE, bold=True)

    # Description (multiline)
    txBox = slide.shapes.add_textbox(x + Inches(0.2), rounds_y + Inches(0.6), round_w - Inches(0.4), Inches(0.85))
    tf = txBox.text_frame
    tf.word_wrap = True
    tf.margin_left = 0
    tf.margin_right = 0
    tf.margin_top = 0
    tf.margin_bottom = 0
    for line_i, line in enumerate(desc.split("\n")):
        if line_i == 0:
            p = tf.paragraphs[0]
        else:
            p = tf.add_paragraph()
        p.text = line
        p.font.size = Pt(11)
        p.font.color.rgb = GRAY
        p.font.name = "맑은 고딕"
        p.space_after = Pt(3)

    # Arrow between rounds (not after last)
    if i < 2:
        ax = x + round_w + Inches(0.05)
        ay = rounds_y + (round_h - Inches(0.35)) // 2
        add_arrow_right(slide, ax, ay, arrow_w, Inches(0.35), color=BORDER)

# ── DOWN ARROW to result ──
add_text(slide, Inches(4.2), Inches(4.55), Inches(1.6), Inches(0.3),
         "▼  합의 완료", size=11, color=MUTED, align=PP_ALIGN.CENTER)

# ── BOTTOM SECTION: Result ──
result_y = Inches(4.95)

# Judge card
judge_w = Inches(4.0)
judge_x = Inches(0.6)
add_shape(slide, judge_x, result_y, judge_w, Inches(1.8), fill_color=BG_CARD, border_color=BORDER)
add_rect(slide, judge_x, result_y, judge_w, Inches(0.06), fill_color=CYAN)

add_text(slide, judge_x + Inches(0.25), result_y + Inches(0.2), Inches(3.5), Inches(0.3),
         "🧑‍⚖️  CLAUDE JUDGE", size=16, color=CYAN, bold=True)

judge_items = [
    "에이전트 의견 종합 → 최종 확률 결정",
    "시장가와 비교 → 엣지(edge) 계산",
    "신뢰도(confidence) 0~1 부여",
    "BUY / SELL / PASS 판정",
]
txBox = slide.shapes.add_textbox(judge_x + Inches(0.25), result_y + Inches(0.55), judge_w - Inches(0.5), Inches(1.2))
tf = txBox.text_frame
tf.word_wrap = True
tf.margin_left = 0
tf.margin_top = 0
for j, item in enumerate(judge_items):
    if j == 0:
        p = tf.paragraphs[0]
    else:
        p = tf.add_paragraph()
    p.text = "→  " + item
    p.font.size = Pt(11)
    p.font.color.rgb = GRAY
    p.font.name = "맑은 고딕"
    p.space_after = Pt(4)

# Arrow from judge to output
add_arrow_right(slide, judge_x + judge_w + Inches(0.15), result_y + Inches(0.7), Inches(0.5), Inches(0.35), color=BORDER)

# Output card
out_x = Inches(5.4)
out_w = Inches(4.2)
add_shape(slide, out_x, result_y, out_w, Inches(1.8), fill_color=BG_CARD, border_color=BORDER)
add_rect(slide, out_x, result_y, out_w, Inches(0.06), fill_color=GREEN)

add_text(slide, out_x + Inches(0.25), result_y + Inches(0.2), Inches(3.7), Inches(0.3),
         "📊  OUTPUT EXAMPLE", size=16, color=GREEN, bold=True)

# Example output
examples = [
    ("질문:", "내일 서울 최고기온 22°C 이상?", WHITE, GRAY),
    ("에이전트 평균:", "65%  (시장가 40%)", WHITE, YELLOW),
    ("엣지:", "25%p  →  유의미한 차이", WHITE, GREEN),
    ("판정:", "BUY YES @ $0.40", WHITE, CYAN),
    ("포지션:", "$4.34  (Kelly 적용)", WHITE, PURPLE),
]

txBox = slide.shapes.add_textbox(out_x + Inches(0.25), result_y + Inches(0.55), out_w - Inches(0.5), Inches(1.2))
tf = txBox.text_frame
tf.word_wrap = True
tf.margin_left = 0
tf.margin_top = 0
for j, (label, value, lc, vc) in enumerate(examples):
    if j == 0:
        p = tf.paragraphs[0]
    else:
        p = tf.add_paragraph()
    run1 = p.add_run()
    run1.text = label + "  "
    run1.font.size = Pt(10)
    run1.font.color.rgb = MUTED
    run1.font.name = "맑은 고딕"
    run1.font.bold = True
    run2 = p.add_run()
    run2.text = value
    run2.font.size = Pt(10)
    run2.font.color.rgb = vc
    run2.font.name = "맑은 고딕"
    p.space_after = Pt(3)

# ── Footer note ──
add_text(slide, Inches(0.6), Inches(7.0), Inches(8.8), Inches(0.3),
         "단일 AI의 환각(hallucination)을 다수결 토론으로 상쇄  |  데이터 기반 확률 → 시장가 비교 → 엣지 발견 시에만 베팅",
         size=9, color=MUTED, align=PP_ALIGN.CENTER)

# Save
prs.save(r"C:\Users\desti\OneDrive\문서\miro\MiroFish_프로젝트소개.pptx")
print("Debate logic slide added. Total slides:", len(prs.slides))
