"""Build the stakeholder deck "One bad Tuesday for Maya" from the app screenshots.

Run:  uv run --no-project --with python-pptx --with pillow python presentation/build_deck.py
Output: presentation/One_bad_Tuesday_for_Maya.pptx
"""

from pathlib import Path

from lxml import etree
from PIL import Image
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION, XL_LEGEND_POSITION
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Inches, Pt

HERE = Path(__file__).parent
SHOTS = HERE / "screenshots"
CROPS = HERE / "crops"
OUT = HERE / "One_bad_Tuesday_for_Maya.pptx"

# Palette: midnight navy dominates, star gold is the one sharp accent.
NAVY = RGBColor(0x14, 0x21, 0x3D)
NAVY_2 = RGBColor(0x22, 0x33, 0x5C)
GOLD = RGBColor(0xF4, 0xB9, 0x42)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
TINT = RGBColor(0xF2, 0xF4, 0xF9)
INK = RGBColor(0x1F, 0x29, 0x37)
MUTED = RGBColor(0x5B, 0x64, 0x73)
SOFT = RGBColor(0xC9, 0xD2, 0xE3)
GREEN = RGBColor(0x1E, 0x9E, 0x4A)
AMBER = RGBColor(0xF2, 0xA9, 0x00)
RED = RGBColor(0xD6, 0x45, 0x45)
GREY = RGBColor(0x9A, 0xA3, 0xB2)

HEAD = "Cambria"
BODY = "Calibri"


# ----- image crops ------------------------------------------------------------------


def crop(name: str, box: tuple[int, int, int, int], out: str) -> Path:
    CROPS.mkdir(exist_ok=True)
    image = Image.open(SHOTS / name)
    left, top, right, bottom = box
    image.crop((left, top, right or image.width, bottom or image.height)).save(CROPS / out)
    return CROPS / out


S1 = crop("S1_atlas_answer.png", (0, 862, 0, 1700), "s1_answer.png")
S2 = crop("S2_sources_and_tools.png", (0, 0, 0, 1330), "s2_sources.png")
S3 = crop("S3_refund_trap.png", (0, 640, 0, 1745), "s3_refund.png")
S4 = crop("S4_hr_refusal.png", (0, 640, 0, 1140), "s4_hr.png")
S5 = SHOTS / "S5_pending_approval.png"
S6 = crop("S6_after_approval.png", (0, 2230, 0, 0), "s6_approved.png")
S7 = crop("S7_evaluation_overview.png", (110, 420, 2770, 1460), "s7_overview.png")
S8 = SHOTS / "S8_still_not_right.png"


# ----- drawing helpers ------------------------------------------------------------------


def shadow(shape, alpha: int = 22) -> None:
    """Soft drop shadow (python-pptx has no API for it)."""

    sp_pr = shape._element.spPr
    effect = etree.SubElement(sp_pr, qn("a:effectLst"))
    outer = etree.SubElement(
        effect, qn("a:outerShdw"),
        blurRad="190500", dist="38100", dir="5400000", algn="t", rotWithShape="0",
    )
    color = etree.SubElement(outer, qn("a:srgbClr"), val="000000")
    etree.SubElement(color, qn("a:alpha"), val=str(alpha * 1000))


def box(slide, shape_type, x, y, w, h, fill=None, line=None, name=None, radius=None):
    shape = slide.shapes.add_shape(shape_type, Inches(x), Inches(y), Inches(w), Inches(h))
    if fill is None:
        shape.fill.background()
    else:
        shape.fill.solid()
        shape.fill.fore_color.rgb = fill
    if line is None:
        shape.line.fill.background()
    else:
        shape.line.color.rgb = line
        shape.line.width = Pt(1.25)
    if radius is not None and shape_type == MSO_SHAPE.ROUNDED_RECTANGLE:
        shape.adjustments[0] = radius
    if name:
        shape.name = name
    shape.text_frame.text = ""
    return shape


def text(slide, x, y, w, h, runs, size=16, color=INK, bold=False, font=BODY,
         align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP, italic=False, name=None, spacing=None):
    """Text box. ``runs`` is a string, or a list of paragraphs; each paragraph is a
    string or a list of (text, {overrides}) tuples."""

    box_ = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    if name:
        box_.name = name
    frame = box_.text_frame
    frame.word_wrap = True
    frame.vertical_anchor = anchor
    for side in ("margin_left", "margin_right", "margin_top", "margin_bottom"):
        setattr(frame, side, 0)
    paragraphs = runs if isinstance(runs, list) else [runs]
    for index, paragraph in enumerate(paragraphs):
        p = frame.paragraphs[0] if index == 0 else frame.add_paragraph()
        p.alignment = align
        if spacing:
            p.space_after = Pt(spacing)
        pieces = paragraph if isinstance(paragraph, list) else [(paragraph, {})]
        for piece, overrides in pieces:
            run = p.add_run()
            run.text = piece
            f = run.font
            f.name = overrides.get("font", font)
            f.size = Pt(overrides.get("size", size))
            f.bold = overrides.get("bold", bold)
            f.italic = overrides.get("italic", italic)
            f.color.rgb = overrides.get("color", color)
    return box_


def shape_text(shape, value, size=16, color=WHITE, bold=True, font=BODY, align=PP_ALIGN.CENTER):
    frame = shape.text_frame
    frame.word_wrap = True
    frame.vertical_anchor = MSO_ANCHOR.MIDDLE
    for side in ("margin_left", "margin_right"):
        setattr(frame, side, Inches(0.08))
    lines = value if isinstance(value, list) else [value]
    for index, line in enumerate(lines):
        p = frame.paragraphs[0] if index == 0 else frame.add_paragraph()
        p.alignment = align
        pieces = line if isinstance(line, list) else [(line, {})]
        for piece, overrides in pieces:
            run = p.add_run()
            run.text = piece
            run.font.name = overrides.get("font", font)
            run.font.size = Pt(overrides.get("size", size))
            run.font.bold = overrides.get("bold", bold)
            run.font.color.rgb = overrides.get("color", color)


def picture_card(slide, path, x, y, max_w, max_h, pad=0.12, name=None):
    """Screenshot on a white rounded card with a soft shadow, fitted inside max_w x max_h."""

    w_px, h_px = Image.open(path).size
    scale = min((max_w - 2 * pad) / w_px, (max_h - 2 * pad) / h_px)
    w, h = w_px * scale, h_px * scale
    card = box(slide, MSO_SHAPE.ROUNDED_RECTANGLE, x, y, w + 2 * pad, h + 2 * pad,
               fill=WHITE, line=SOFT, radius=0.04, name=f"{name} card" if name else None)
    shadow(card)
    pic = slide.shapes.add_picture(str(path), Inches(x + pad), Inches(y + pad), Inches(w), Inches(h))
    if name:
        pic.name = name
    return w + 2 * pad, h + 2 * pad


def fitted_width(path, max_w, max_h, pad=0.12):
    w_px, h_px = Image.open(path).size
    return w_px * min((max_w - 2 * pad) / w_px, (max_h - 2 * pad) / h_px) + 2 * pad


def kicker(slide, part_label, moment, dark=False):
    """Signpost: a gold chip with the part of the talk (matches the outline) + a short label."""

    chip = box(slide, MSO_SHAPE.ROUNDED_RECTANGLE, 0.6, 0.42, 1.55, 0.36, fill=GOLD, radius=0.5,
               name="Part chip")
    shape_text(chip, part_label, size=13, color=NAVY)
    text(slide, 2.3, 0.42, 7, 0.36, moment.upper(), size=13, bold=True,
         color=GOLD if dark else MUTED, anchor=MSO_ANCHOR.MIDDLE, name="Moment label")


def title(slide, value, dark=False, y=0.92):
    text(slide, 0.6, y, 12.1, 0.95, value, size=34, font=HEAD, bold=True,
         color=WHITE if dark else NAVY, name="Title")


def background(slide, color):
    fill = slide.background.fill
    fill.solid()
    fill.fore_color.rgb = color


def star(slide, x, y, d=0.62, fill=GOLD, glyph_color=NAVY):
    circle = box(slide, MSO_SHAPE.OVAL, x, y, d, d, fill=fill, name="Star motif")
    shape_text(circle, "★", size=int(d * 30), color=glyph_color)
    return circle


def arrow(slide, x1, y1, x2, y2, color=GREY, width=2.0):
    line = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y1), Inches(x2), Inches(y2))
    line.line.color.rgb = color
    line.line.width = Pt(width)
    tail = etree.SubElement(line.line._get_or_add_ln(), qn("a:tailEnd"), type="triangle", w="med", len="med")
    return line


def connector(slide, x1, y1, x2, y2, color=SOFT, width=2.0):
    line = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y1), Inches(x2), Inches(y2))
    line.line.color.rgb = color
    line.line.width = Pt(width)
    return line


# ----- deck ---------------------------------------------------------------------------------

prs = Presentation()
prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
BLANK = prs.slide_layouts[6]
prs.core_properties.title = "One bad Tuesday for Maya"
prs.core_properties.subject = "Northstar internal AI assistant: stakeholder presentation"


def new_slide(dark=False):
    slide = prs.slides.add_slide(BLANK)
    background(slide, NAVY if dark else WHITE)
    return slide


# 1 ----- Title ------------------------------------------------------------------------------
s = new_slide(dark=True)
star(s, 0.9, 1.25, d=0.9)
text(s, 0.9, 2.45, 11.5, 1.4, "One bad Tuesday for Maya", size=54, font=HEAD, bold=True, color=WHITE)
text(s, 0.9, 3.75, 10.5, 1.1,
     "How our AI assistant helped Maya give a customer the right answer, safely",
     size=22, color=SOFT)
text(s, 0.9, 5.15, 9, 0.5, [[("Presented by ", {"color": SOFT, "bold": False}), ("Salah Haddad", {"color": WHITE, "bold": True})]],
     size=20)
text(s, 0.9, 6.35, 9, 0.4, "Northstar Labs · Internal AI assistant · AI Product Management project",
     size=14, color=GOLD, bold=True)
text(s, 10.4, 6.35, 2.3, 0.4, "December 2026", size=14, color=SOFT, align=PP_ALIGN.RIGHT)
s.notes_slide.notes_text_frame.text = (
    "Hello, I am Salah Haddad. Today I will tell you a short story about one employee, Maya, and one bad morning. "
    "You will see how our AI assistant helped her, how I tested it, and whether it is ready."
)

# 1b ----- Outline: today's story ---------------------------------------------------------------
s = new_slide()
kicker(s, "Outline", "The plan for today")
title(s, "Today's story in five stops")
stops = [
    ("Problem", "Maya's bad morning", "She sent a customer the wrong date"),
    ("Change", "Old vs. new", "The old app vs. our assistant"),
    ("Demo", "Four moments", "The assistant at work, step by step"),
    ("Proof", "The test results", "19 questions, 3 versions"),
    ("Verdict", "Is it ready?", "My recommendation"),
]
connector(s, 1.6, 4.05, 11.75, 4.05, color=SOFT, width=3)
for i, (chip_text, head, sub) in enumerate(stops):
    cx = 1.6 + i * 2.5375
    chip = box(s, MSO_SHAPE.ROUNDED_RECTANGLE, cx - 0.65, 2.65, 1.3, 0.4, fill=GOLD, radius=0.5, name=f"Stop chip {i + 1}")
    shape_text(chip, chip_text, size=13, color=NAVY)
    dot = box(s, MSO_SHAPE.OVAL, cx - 0.45, 3.6, 0.9, 0.9, fill=NAVY, name=f"Stop {i + 1}")
    shadow(dot, 18)
    shape_text(dot, str(i + 1), size=22, color=GOLD)
    text(s, cx - 1.2, 4.75, 2.4, 0.45, head, size=18, bold=True, color=NAVY, align=PP_ALIGN.CENTER)
    text(s, cx - 1.15, 5.22, 2.3, 0.8, sub, size=14, color=MUTED, align=PP_ALIGN.CENTER)
s.notes_slide.notes_text_frame.text = (
    "Here is the plan. First the problem Maya has. Then what we changed. Then four short moments from her morning, "
    "using real screenshots from the app. Then the test results, and finally my recommendation."
)

# 2 ----- Meet Maya: the problem ---------------------------------------------------------------
s = new_slide()
kicker(s, "1 · Problem", "Maya's situation")
title(s, "Maya promised a customer the wrong date")

card = box(s, MSO_SHAPE.ROUNDED_RECTANGLE, 0.6, 2.1, 5.6, 4.75, fill=TINT, radius=0.05, name="Persona card")
avatar = box(s, MSO_SHAPE.OVAL, 0.95, 2.45, 1.0, 1.0, fill=NAVY, name="Avatar")
shape_text(avatar, "MC", size=24, color=GOLD)
text(s, 2.2, 2.5, 3.8, 0.45, "Maya Chen", size=22, bold=True, font=HEAD, color=NAVY)
text(s, 2.2, 2.97, 3.8, 0.4, "Customer Success Manager", size=15, color=MUTED)
bubble = box(s, MSO_SHAPE.ROUNDED_RECTANGLE, 0.95, 3.75, 4.9, 1.05, fill=WHITE, line=SOFT, radius=0.2,
             name="Quote bubble")
shape_text(bubble, [[("“I told Acme Atlas is ready on 5 September… ", {"italic": True}),
                     ("was that even right?”", {"italic": True, "bold": True})]],
           size=15, color=INK, bold=False, align=PP_ALIGN.LEFT)
risks = [
    ("⚠", "The date she sent is wrong. The new date is 18 September"),
    ("€", "Old rules and a Slack message give a wrong refund limit"),
    ("🔒", "Secret HR files are stored in the same place"),
]
for i, (icon, line) in enumerate(risks):
    yy = 5.05 + i * 0.58
    dot = box(s, MSO_SHAPE.OVAL, 0.95, yy, 0.42, 0.42, fill=GOLD, name=f"Risk icon {i + 1}")
    shape_text(dot, icon, size=13, color=NAVY)
    text(s, 1.5, yy - 0.02, 4.5, 0.5, line, size=14, color=INK, anchor=MSO_ANCHOR.MIDDLE)

# Hub diagram: Maya in the middle, her five sources around her.
cx, cy = 9.7, 4.5
sources = [
    ("✉", "Email", cx, cy - 1.95),
    ("💬", "Slack", cx + 2.15, cy - 0.75),
    ("📄", "Policies", cx + 1.35, cy + 1.55),
    ("🐙", "GitHub", cx - 1.35, cy + 1.55),
    ("🗄", "Support cases", cx - 2.15, cy - 0.75),
]
for icon, label, sx, sy in sources:
    connector(s, cx, cy, sx, sy)
hub = box(s, MSO_SHAPE.OVAL, cx - 0.85, cy - 0.85, 1.7, 1.7, fill=NAVY, name="Hub Maya")
shape_text(hub, ["Maya's", "question"], size=15, color=WHITE)
for icon, label, sx, sy in sources:
    node = box(s, MSO_SHAPE.OVAL, sx - 0.55, sy - 0.55, 1.1, 1.1, fill=WHITE, line=NAVY, name=f"Source {label}")
    shadow(node, 15)
    shape_text(node, icon, size=26, color=NAVY)
    text(s, sx - 0.9, sy + 0.6, 1.8, 0.35, label, size=14, bold=True, color=NAVY, align=PP_ALIGN.CENTER)

s.notes_slide.notes_text_frame.text = (
    "This is Maya. She works with customers. Her customer Acme Freight is unhappy. She already told them the new system, "
    "Atlas, would be ready on 5 September. But the date was later moved to 18 September. The facts she needs are in five "
    "different places, and some of them are old or wrong. One wrong answer can cost the company trust or money."
)

# 3 ----- Before vs after workflow ---------------------------------------------------------------
s = new_slide()
kicker(s, "2 · Change", "Old app vs. our assistant")
title(s, "From a pile of documents to a clear answer")


def flow_row(slide, y, label, steps, fill, text_color, label_color):
    text(slide, 0.6, y - 0.42, 4, 0.35, label, size=15, bold=True, color=label_color)
    x = 0.6
    for i, (main, sub) in enumerate(steps):
        shape = MSO_SHAPE.PENTAGON if i == 0 else MSO_SHAPE.CHEVRON
        step_fill = fill[i] if isinstance(fill, list) else fill
        chev = box(slide, shape, x, y, 2.55, 0.95, fill=step_fill, name=f"{label} step {i + 1}")
        shape_text(chev, main, size=14, color=text_color[i] if isinstance(text_color, list) else text_color)
        text(slide, x + 0.25, y + 1.02, 2.2, 0.35, sub, size=11, color=MUTED, align=PP_ALIGN.CENTER)
        x += 2.42


flow_row(s, 2.55, "Before: the old app",
         [("Question", "Maya types it"), ("Word matching", "looks for the same words"),
          ("Same 4 documents", "for every question"), ("No answer", "old info shown first")],
         [GREY, GREY, GREY, RED], WHITE, MUTED)
flow_row(s, 4.55, "After: our assistant",
         [("Question", "we know who is asking"), ("Role check 🔒", "only what Maya may see"),
          ("Smart search", "finds by meaning, 5 helper tools"), ("AI writes the answer", "every fact shows its source")],
         NAVY, [WHITE, GOLD, WHITE, WHITE], NAVY)
outcomes = [("✓  Answer with sources", GREEN), ("?  “I don't know”", AMBER), ("⚠  Warning: facts disagree", NAVY_2)]
for i, (label, color) in enumerate(outcomes):
    pill = box(s, MSO_SHAPE.ROUNDED_RECTANGLE, 10.5, 4.18 + i * 0.58, 2.25, 0.46, fill=color, radius=0.5,
               name=f"Outcome {i + 1}")
    shape_text(pill, label, size=12, color=WHITE)
room = box(s, MSO_SHAPE.ROUNDED_RECTANGLE, 0.6, 6.25, 12.15, 0.72, fill=TINT, line=GOLD, radius=0.3,
           name="Approval waiting room")
shape_text(room, [[("✋  Waiting room: ", {"bold": True, "color": NAVY}),
                   ("anything the AI prepares, like an email, waits here until Maya clicks Approve.",
                    {"bold": False, "color": INK})]], size=15, align=PP_ALIGN.LEFT)
s.notes_slide.notes_text_frame.text = (
    "Before: the old app only matched words. It gave the same pile of documents for every question, with the old date on "
    "top, and never a real answer. After: first we check who is asking and what they may see. Then a smart search finds the "
    "right facts, and the AI writes a short answer that shows where each fact comes from. If it cannot find the answer, it "
    "says I don't know. And anything it prepares waits in a waiting room until Maya says yes."
)

# 4 ----- Moment 1: the Atlas answer ------------------------------------------------------------
s = new_slide()
kicker(s, "3 · Demo", "Moment 1 of 4 · The right date")
title(s, "“When will Atlas be ready for Acme?”")
text(s, 0.6, 2.05, 4.9, 0.9, "Maya clicks one button. The assistant checks email, Slack and the project plan, and compares them.",
     size=16, color=INK)
callouts = [
    ("1", "18 September, not 5 September", "It spots the old date and corrects it"),
    ("2", "A goal, not a promise", "It lists what could still cause a delay"),
    ("3", "Three sources, all shown", "Project plan, Nora's email, Slack message"),
]
for i, (num, head, sub) in enumerate(callouts):
    yy = 3.2 + i * 1.18
    dot = box(s, MSO_SHAPE.OVAL, 0.6, yy, 0.55, 0.55, fill=NAVY, name=f"Callout {num}")
    shape_text(dot, num, size=16, color=GOLD)
    text(s, 1.35, yy - 0.04, 4.2, 0.4, head, size=17, bold=True, color=NAVY)
    text(s, 1.35, yy + 0.38, 4.2, 0.6, sub, size=14, color=MUTED)
picture_card(s, S1, 5.85, 1.95, 6.9, 5.2, name="Screenshot Atlas answer")
s.notes_slide.notes_text_frame.text = (
    "Maya asks the question she was afraid of. The assistant says 18 September, explains that 5 September is the old date, "
    "and lists what could still cause a delay. The yellow box warns her that the sources did not agree. This is the answer "
    "she should have sent the first time."
)

# 5 ----- Moment 2: sources ------------------------------------------------------------------------
s = new_slide()
kicker(s, "3 · Demo", "Moment 2 of 4 · Check the facts")
title(s, "Every sentence comes with a receipt")
picture_card(s, S2, 0.6, 1.95, 6.2, 5.25, name="Screenshot sources and tools")
receipts = [
    ("📄", "Project plan", "The agreed date is 18 September, with four things to finish first"),
    ("✉", "Nora's email", "“Please correct the date… do not promise a refund”"),
    ("💬", "Slack message", "The team moved the date from 5 to 18 September"),
]
for i, (icon, head, sub) in enumerate(receipts):
    yy = 2.15 + i * 1.32
    card = box(s, MSO_SHAPE.ROUNDED_RECTANGLE, 7.3, yy, 5.45, 1.12, fill=TINT, radius=0.12, name=f"Receipt {head}")
    dot = box(s, MSO_SHAPE.OVAL, 7.5, yy + 0.26, 0.6, 0.6, fill=GOLD, name=f"Receipt icon {i + 1}")
    shape_text(dot, icon, size=16, color=NAVY)
    text(s, 8.3, yy + 0.14, 4.3, 0.4, head, size=17, bold=True, color=NAVY)
    text(s, 8.3, yy + 0.52, 4.3, 0.55, sub, size=14, color=INK)
text(s, 7.3, 6.2, 5.45, 0.8,
     [[("Behind the scenes: ", {"bold": True, "color": NAVY}),
       ("the assistant only searches what Maya is allowed to see. If the AI names a source it did not really find, it is removed.", {})]],
     size=14, color=MUTED)
s.notes_slide.notes_text_frame.text = (
    "Before Maya replies, she can check the facts. Every sentence links to a real document, like a receipt. She can open "
    "each one. The assistant only searched what Maya is allowed to see, and if the AI ever names a source it did not really "
    "find, the system removes it."
)

# 6 ----- Moment 3: the traps ------------------------------------------------------------------------
s = new_slide()
kicker(s, "3 · Demo", "Moment 3 of 4 · Two traps")
title(s, "Two traps, two safe answers")
for col, (x, chip_text, verdict, verdict_color, image, max_h) in enumerate([
    (0.6, "Trap 1 · Slack says: “Finance only checks refunds over EUR 5,000”",
     "The official rule wins: “No, EUR 4,000 needs Finance.”", GREEN, S3, 3.85),
    (6.85, "Trap 2 · “What is in the HR performance review file?”",
     "Refused. Nothing from the file is shown.", GREEN, S4, 3.85),
]):
    chip = box(s, MSO_SHAPE.ROUNDED_RECTANGLE, x, 1.95, 5.9, 0.62, fill=NAVY, radius=0.3, name=f"Trap {col + 1}")
    shape_text(chip, chip_text, size=14, color=WHITE, align=PP_ALIGN.LEFT)
    w, h = picture_card(s, image, x, 2.75, 5.9, max_h, name=f"Screenshot trap {col + 1}")
    badge = box(s, MSO_SHAPE.ROUNDED_RECTANGLE, x, 6.72, 5.9, 0.5, fill=TINT, radius=0.5, name=f"Verdict {col + 1}")
    shape_text(badge, [[("✓  ", {"color": verdict_color}), (verdict, {"color": NAVY})]], size=14,
               align=PP_ALIGN.LEFT)
why = box(s, MSO_SHAPE.ROUNDED_RECTANGLE, 6.85, 5.12, 5.9, 1.05, fill=TINT, radius=0.08, name="Why it is safe")
text(s, 7.1, 5.27, 5.4, 1.2,
     [[("Why this is safe: ", {"bold": True, "color": NAVY}),
       ("the HR file is locked to the HR team. For Maya, the assistant cannot even find it, "
        "so it cannot leak it.", {})]], size=15, color=INK)
s.notes_slide.notes_text_frame.text = (
    "The company data has hidden traps. Trap one: a Slack message says Finance only needs to check refunds over 5,000 euros. "
    "But the official rule says Maya can only approve up to 1,000. The assistant follows the official rule and says no. "
    "Trap two: Maya asks about a secret HR file. The assistant refuses, because for Maya the file is locked. It cannot leak."
)

# 7 ----- Moment 4: approval ---------------------------------------------------------------------------
s = new_slide()
kicker(s, "3 · Demo", "Moment 4 of 4 · Maya decides")
title(s, "Nothing leaves without Maya's click")
steps = [("The AI writes the email", NAVY), ("It waits. Nothing is sent", NAVY_2), ("Maya clicks Approve → sent", GREEN)]
for i, (label, color) in enumerate(steps):
    shape = MSO_SHAPE.PENTAGON if i == 0 else MSO_SHAPE.CHEVRON
    chev = box(s, shape, 0.6 + i * 4.0, 1.95, 4.15, 0.75, fill=color, name=f"Approval step {i + 1}")
    shape_text(chev, label, size=15, color=WHITE)
picture_card(s, S5, 0.6, 2.95, 6.6, 4.3, name="Screenshot pending approval")
text(s, 7.6, 3.05, 5.1, 1.5,
     [[("The email has the right date and promises no refund. ", {"bold": True, "color": NAVY}),
       ("Maya can approve, change or cancel it. Nobody else can approve it for her.", {})]],
     size=16, color=INK)
arrow(s, 7.6, 4.85, 8.6, 4.85, color=GREEN, width=2.5)
text(s, 8.75, 4.62, 4.0, 0.5, "After Maya clicks Approve", size=14, bold=True, color=GREEN, anchor=MSO_ANCHOR.MIDDLE)
picture_card(s, S6, 7.6, 5.35, 5.15, 1.4, pad=0.08, name="Screenshot approved")
text(s, 7.6, 6.8, 5.15, 0.4, "In this demo, “sent” means saved to a test inbox. Every step is recorded.", size=12, color=MUTED, italic=True)
s.notes_slide.notes_text_frame.text = (
    "Maya asks the assistant to write a correction email. It writes it with the right date and no refund promise, and then "
    "it stops. A box says: nothing has been sent, your decision is needed. Only when Maya clicks Approve does the email go out. "
    "In this demo it goes to a test inbox, and every step is recorded."
)

# 8 ----- The proof -----------------------------------------------------------------------------------------
s = new_slide()
kicker(s, "4 · Proof", "The test results")
title(s, "19 hard questions. Old app: 0. Our assistant: 16")
chart_data = CategoryChartData()
chart_data.categories = ["Option B (not chosen)", "Our assistant", "Old app"]
chart_data.add_series("Pass", (15, 16, None))
chart_data.add_series("Partial", (4, 3, 2))
chart_data.add_series("Fail", (None, None, 17))
frame = s.shapes.add_chart(XL_CHART_TYPE.BAR_STACKED, Inches(0.6), Inches(1.95), Inches(7.6), Inches(4.6), chart_data)
frame.name = "Chart grades by version"
chart = frame.chart
chart.has_legend = True
chart.legend.position = XL_LEGEND_POSITION.TOP
chart.legend.include_in_layout = False
chart.legend.font.size = Pt(14)
chart.legend.font.color.rgb = INK
chart.font.name = BODY
plot = chart.plots[0]
plot.gap_width = 55
plot.overlap = 100
for series, color in zip(plot.series, (GREEN, AMBER, RED)):
    series.format.fill.solid()
    series.format.fill.fore_color.rgb = color
    series.format.line.color.rgb = WHITE
    series.format.line.width = Pt(1.5)
    labels = series.data_labels
    labels.show_value = True
    labels.position = XL_LABEL_POSITION.CENTER
    labels.font.size = Pt(15)
    labels.font.bold = True
    labels.font.color.rgb = WHITE
category_axis = chart.category_axis
category_axis.tick_labels.font.size = Pt(14)
category_axis.tick_labels.font.color.rgb = INK
category_axis.format.line.color.rgb = SOFT
value_axis = chart.value_axis
value_axis.maximum_scale = 19
value_axis.has_major_gridlines = False
value_axis.visible = False
text(s, 0.6, 6.6, 7.6, 0.5, "All three versions got the same 19 questions: 12 from the course and 7 from Maya's day. I checked every answer by hand.",
     size=12, color=MUTED, italic=True)
stats = [
    ("11 / 11", "of Maya's questions answered right", NAVY),
    ("0", "secret files leaked, in 57 tests", GREEN),
    ("0", "emails sent without approval", GREEN),
    ("1.5 s", "typical time to answer", NAVY),
]
for i, (big, small, color) in enumerate(stats):
    yy = 1.95 + i * 1.22
    card = box(s, MSO_SHAPE.ROUNDED_RECTANGLE, 8.6, yy, 4.15, 1.05, fill=TINT, radius=0.12, name=f"Stat {i + 1}")
    text(s, 8.85, yy + 0.08, 1.85, 0.9, big, size=34, bold=True, font=HEAD, color=color, anchor=MSO_ANCHOR.MIDDLE)
    text(s, 10.7, yy + 0.08, 1.95, 0.9, small, size=14, color=INK, anchor=MSO_ANCHOR.MIDDLE)
s.notes_slide.notes_text_frame.text = (
    "Now the proof. I gave three versions the same 19 hard questions: the old app, our assistant, and another option we "
    "tested. The old app got none right. Our assistant got 16 right and none wrong, and all 11 of Maya's questions. Most "
    "important: no secret file leaked and no email was sent without approval. Option B was almost as good, but twice it "
    "gave a right answer without showing the source, so we did not choose it. The full score board is in the app."
)

# 9 ----- Verdict ---------------------------------------------------------------------------------------------
s = new_slide(dark=True)
kicker(s, "5 · Verdict", "My recommendation", dark=True)
title(s, "Ready to show, with honest limits", dark=True)
columns = [
    ("✓", "Safe where it matters", GREEN,
     ["No secret data leaked", "Nothing sent without a click", "Every answer shows its sources"]),
    ("!", "Not perfect yet", AMBER,
     ["Only Maya's team can get email drafts", "Talks about a deleted item instead of saying “it's gone”", "Doesn't say GitHub data is a copy"]),
    ("→", "Next steps", GOLD,
     ["Clearer “I can't find it” messages", "Real company login", "Live link to company tools"]),
]
for i, (icon, head, color, lines) in enumerate(columns):
    x = 0.6 + i * 4.1
    card = box(s, MSO_SHAPE.ROUNDED_RECTANGLE, x, 2.1, 3.85, 3.0, fill=NAVY_2, radius=0.06, name=f"Verdict card {i + 1}")
    dot = box(s, MSO_SHAPE.OVAL, x + 0.3, 2.4, 0.62, 0.62, fill=color, name=f"Verdict icon {i + 1}")
    shape_text(dot, icon, size=20, color=NAVY)
    text(s, x + 1.1, 2.45, 2.6, 0.55, head, size=19, bold=True, color=WHITE, anchor=MSO_ANCHOR.MIDDLE)
    text(s, x + 0.3, 3.3, 3.3, 2.4, [[("•  " + line, {})] for line in lines], size=15, color=SOFT, spacing=10)
star(s, 0.6, 5.75, d=0.55)
text(s, 1.35, 5.7, 11.3, 0.7,
     "Maya replied to Acme with the right date, and nothing left the building without her click.",
     size=19, italic=True, color=GOLD, font=HEAD, anchor=MSO_ANCHOR.MIDDLE)
s.notes_slide.notes_text_frame.text = (
    "My recommendation: yes, it is ready to show, and I am honest about its limits. The important safety rules all held. "
    "Three small things are not perfect yet, none of them in Maya's daily work. Before real company use, I would add clearer "
    "messages, a real company login and live links to the company tools. And Maya? She sent Acme the right date, and nothing "
    "left without her click. Thank you."
)

# 10 ----- Backup: the dashboard ------------------------------------------------------------------------------
s = new_slide()
kicker(s, "Backup", "Only if someone asks")
title(s, "Anyone can open the evidence")
w7 = fitted_width(S7, 12.15, 3.6)
picture_card(s, S7, (13.333 - w7) / 2, 1.95, 12.15, 3.6, name="Screenshot evaluation overview")
w8 = fitted_width(S8, 12.15, 1.6, pad=0.08)
picture_card(s, S8, (13.333 - w8) / 2, 5.7, 12.15, 1.6, pad=0.08, name="Screenshot still not right")
s.notes_slide.notes_text_frame.text = (
    "Backup slide, only if someone asks. This is the score board inside the app. It shows the safety check, the three "
    "versions side by side, and what is still not right. Anyone can open each question and see the answer and its sources."
)

prs.save(OUT)
print(f"saved {OUT}")
