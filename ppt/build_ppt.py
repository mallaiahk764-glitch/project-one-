"""Assemble the Doraemon AI Companion Robot diploma presentation (16:9)."""
import os
from pptx import Presentation
from pptx.util import Inches, Pt, Emu
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.enum.shapes import MSO_SHAPE
from PIL import Image as PILImage

HERE = os.path.dirname(os.path.abspath(__file__))
A = os.path.join(HERE, "assets")

# ------------------------------------------------------------------ theme --
BG0    = RGBColor(0x0A, 0x17, 0x30)
PANEL  = RGBColor(0x0F, 0x24, 0x47)
PANEL2 = RGBColor(0x12, 0x2B, 0x54)
CYAN   = RGBColor(0x3F, 0xE0, 0xFF)
BLUE   = RGBColor(0x29, 0xAB, 0xE2)
YELLOW = RGBColor(0xFF, 0xD1, 0x66)
RED    = RGBColor(0xFF, 0x40, 0x57)
GREEN  = RGBColor(0x3D, 0xDC, 0x84)
WHITE  = RGBColor(0xFF, 0xFF, 0xFF)
MUTED  = RGBColor(0x8F, 0xB3, 0xD9)
DIM    = RGBColor(0x6F, 0x92, 0xBB)
FONT   = "Segoe UI"

W, H = 13.333, 7.5
prs = Presentation()
prs.slide_width = Inches(W)
prs.slide_height = Inches(H)
BLANK = prs.slide_layouts[6]
PAGE = [0]

# ---------------------------------------------------------------- helpers --
def add_slide(notes=""):
    s = prs.slides.add_slide(BLANK)
    r = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, prs.slide_width, prs.slide_height)
    r.fill.solid(); r.fill.fore_color.rgb = BG0
    r.line.fill.background(); r.shadow.inherit = False
    PAGE[0] += 1
    if notes:
        s.notes_slide.notes_text_frame.text = notes
    return s

def rect(s, x, y, w, h, fill=PANEL, line=None, round=False, radius=0.10, lw=1.5):
    shp = s.shapes.add_shape(
        MSO_SHAPE.ROUNDED_RECTANGLE if round else MSO_SHAPE.RECTANGLE,
        Inches(x), Inches(y), Inches(w), Inches(h))
    if fill is None:
        shp.fill.background()
    else:
        shp.fill.solid(); shp.fill.fore_color.rgb = fill
    if line is None:
        shp.line.fill.background()
    else:
        shp.line.color.rgb = line; shp.line.width = Pt(lw)
    shp.shadow.inherit = False
    if round:
        try: shp.adjustments[0] = radius
        except Exception: pass
    return shp

def txt(s, x, y, w, h, runs, size=14, color=WHITE, bold=False, align=PP_ALIGN.LEFT,
        anchor=MSO_ANCHOR.TOP, italic=False, spacing=1.0, wrap=True):
    """runs: str, or list of paragraphs; each paragraph = str or list of (text, overrides)"""
    tb = s.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = wrap
    tf.vertical_anchor = anchor
    tf.margin_left = tf.margin_right = Emu(0)
    tf.margin_top = tf.margin_bottom = Emu(0)
    paras = runs if isinstance(runs, list) else [runs]
    for i, para in enumerate(paras):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        p.line_spacing = spacing
        chunks = para if isinstance(para, list) else [(para, {})]
        for text, ov in chunks:
            r = p.add_run(); r.text = text
            f = r.font
            f.name = FONT
            f.size = Pt(ov.get("size", size))
            f.bold = ov.get("bold", bold)
            f.italic = ov.get("italic", italic)
            f.color.rgb = ov.get("color", color)
    return tb

def header(s, title, kicker=None):
    rect(s, 0.55, 0.42, 0.13, 0.46, fill=CYAN, round=True, radius=0.5)
    txt(s, 0.85, 0.36, 10.5, 0.6, title, size=26, bold=True, anchor=MSO_ANCHOR.MIDDLE)
    if kicker:
        txt(s, 0.87, 0.95, 11.5, 0.35, kicker, size=12.5, color=MUTED)
    # page number
    txt(s, W - 1.4, H - 0.45, 1.0, 0.3, f"{PAGE[0]} / 11", size=10, color=DIM,
        align=PP_ALIGN.RIGHT)
    txt(s, 0.55, H - 0.45, 6.0, 0.3, "Doraemon AI Companion Robot", size=10, color=DIM)

def pic(s, name, x, y, w=None, h=None):
    path = os.path.join(A, name)
    iw, ih = PILImage.open(path).size
    ar = iw / ih
    if w and not h: h = w / ar
    elif h and not w: w = h * ar
    return s.shapes.add_picture(path, Inches(x), Inches(y), Inches(w), Inches(h)), w, h

def card(s, x, y, w, h, fill=PANEL, line=RGBColor(0x2A, 0x4A, 0x7A)):
    return rect(s, x, y, w, h, fill=fill, line=line, round=True, radius=0.09, lw=1.2)

# ================================================================ SLIDE 1 ==
s = add_slide(
    "Welcome. Our final-year project is the Doraemon AI Companion Robot — a friendly "
    "desktop robot that talks, learns, assists and moves. Today I'll walk you through "
    "the concept, design, 3D model, hardware and future scope.")
rect(s, 0, 0, 0.22, H, fill=CYAN)
_, iw, ih = pic(s, "hero_iso.png", 8.15, 0.85, h=5.9)
rect(s, 0.9, 1.0, 5.0, 0.46, fill=PANEL2, line=CYAN, round=True, radius=0.5, lw=1.2)
txt(s, 0.9, 1.0, 5.0, 0.46, "🎓  DIPLOMA FINAL YEAR PROJECT · 2026", size=13,
    color=CYAN, bold=True, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
txt(s, 0.9, 1.8, 7.2, 2.3,
    [[("DORAEMON AI", {"color": WHITE})],
     [("COMPANION ROBOT", {"color": CYAN})]],
    size=44, bold=True, spacing=1.1)
txt(s, 0.9, 4.25, 7.0, 0.5, "Talk  ·  Learn  ·  Assist  ·  Move", size=22,
    color=YELLOW, bold=True)
txt(s, 0.9, 4.85, 7.0, 0.4, "Your Smart Friend for a Smarter Tomorrow!", size=16,
    color=MUTED, italic=True)
rect(s, 0.9, 5.5, 6.4, 0.025, fill=RGBColor(0x2A, 0x4A, 0x7A))
txt(s, 0.9, 5.7, 7.0, 1.0,
    [[("Team: ", {"color": MUTED}), ("‹your names here›", {"color": WHITE, "bold": True})],
     [("Guide: ‹faculty name›  ·  Dept. of Computer Science & Engineering", {"color": DIM, "size": 12.5})]],
    size=14, spacing=1.4)

# ================================================================ SLIDE 2 ==
s = add_slide("Quick outline of the presentation — six short sections.")
header(s, "Agenda")
items = [
    ("1", "Introduction & Objectives", "Why we built it"),
    ("2", "Design Overview", "Dimensions + multi-view 3D renders"),
    ("3", "Full 3D View", "360° turntable & interactive model"),
    ("4", "Key Components", "The 9 hardware blocks"),
    ("5", "How It Works & Build Guide", "Pipeline + 5-step assembly"),
    ("6", "Features & Future Scope", "What it does today & next"),
]
for i, (n, t, sub) in enumerate(items):
    col, row = i % 2, i // 2
    x = 0.7 + col * 6.3
    y = 1.6 + row * 1.75
    card(s, x, y, 5.9, 1.45)
    o = s.shapes.add_shape(MSO_SHAPE.OVAL, Inches(x + 0.28), Inches(y + 0.38),
                           Inches(0.68), Inches(0.68))
    o.fill.solid(); o.fill.fore_color.rgb = CYAN
    o.line.fill.background(); o.shadow.inherit = False
    txt(s, x + 0.28, y + 0.38, 0.68, 0.68, n, size=22, color=BG0, bold=True,
        align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
    txt(s, x + 1.2, y + 0.3, 4.5, 0.5, t, size=17, bold=True)
    txt(s, x + 1.2, y + 0.8, 4.5, 0.4, sub, size=12, color=MUTED)

# ================================================================ SLIDE 3 ==
s = add_slide(
    "Our goal: an affordable, safe and cheerful companion for students. "
    "It combines cloud AI conversation with a physical robot that can see, "
    "express emotions and move around a desk without falling or bumping into things.")
header(s, "Introduction & Objectives")
txt(s, 0.6, 1.35, 5.9, 1.1,
    "The Doraemon AI Companion Robot is a 30 cm friendly desktop robot built around an "
    "ESP32-S3. It holds natural conversations, shows emotions on a full-colour LED face, "
    "and glides safely on a self-balancing hoverboard base.",
    size=14, color=RGBColor(0xC9, 0xE2, 0xFF), spacing=1.25)
objs = [
    "Voice conversation with cloud AI (OpenAI / Gemini)",
    "Expressive LED face with 8 emotions",
    "Safe self-balancing mobility + obstacle detection",
    "Programming & study assistance for students",
    "Emotion recognition and real companionship",
]
y = 2.75
for o in objs:
    txt(s, 0.6, y, 0.4, 0.42, "▸", size=15, color=CYAN, bold=True)
    txt(s, 1.0, y, 5.5, 0.42, o, size=14, anchor=MSO_ANCHOR.TOP)
    y += 0.62
pic(s, "concept_poster.png", 7.0, 1.5, w=5.9)
txt(s, 7.0, 5.6, 5.9, 0.35, "Original concept poster that inspired this project",
    size=11.5, color=DIM, italic=True, align=PP_ALIGN.CENTER)

# ================================================================ SLIDE 4 ==
s = add_slide(
    "Design overview. The robot stands 30 cm tall with a 22 by 18 cm footprint. "
    "The micro camera sits in a mount on top so only the lens is visible. "
    "These four renders come straight from our 3D model.")
header(s, "Design Overview", "Dimensions & multi-view renders from the 3D model")
chips = [("📐  Height · 30 cm",), ("📏  Width · 22 cm",), ("📐  Depth · 18 cm",),
         ("🎥  Micro camera (lens only)",)]
for i, (c,) in enumerate(chips):
    x = 0.6 + i * 3.12
    rect(s, x, 1.42, 2.95, 0.5, fill=PANEL2, line=RGBColor(0x2A, 0x4A, 0x7A),
         round=True, radius=0.5, lw=1.2)
    txt(s, x, 1.42, 2.95, 0.5, c, size=12.5, color=CYAN, bold=True,
        align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
labels = ["Front · 22 cm wide", "Side · 18 cm deep", "Back view", "3/4 isometric"]
names = ["view_front.png", "view_side.png", "view_back.png", "view_iso.png"]
total = 4 * 2.867 + 3 * 0.3
x0 = (W - total) / 2
for i, (nm, lb) in enumerate(zip(names, labels)):
    cx = x0 + i * (2.867 + 0.3) - 0.06
    card(s, cx, 2.08, 2.987, 4.62, fill=RGBColor(0x08, 0x12, 0x26))
    iw_, ih_ = 2.767, 4.15            # 560x840 aspect at h=4.15
    pic(s, nm, cx + (2.987 - iw_) / 2, 2.16, h=ih_)
    txt(s, cx, 6.36, 2.987, 0.3, lb, size=12, color=CYAN, bold=True,
        align=PP_ALIGN.CENTER)

# ================================================================ SLIDE 5 ==
s = add_slide(
    "Full 3D view. This turntable rotates a complete 360 degrees around the robot. "
    "The same model ships as robot3d.glb — in PowerPoint use Insert, 3D Models, "
    "and pick the file to place an interactive model you can spin with the mouse "
    "during the live demo.")
header(s, "Full 3D View — 360°", "Real-time renders of the robot's 3D model (~40k triangles)")
card(s, 0.7, 1.5, 4.6, 5.35, fill=RGBColor(0x08, 0x12, 0x26))
pic(s, "turntable.gif", 1.0, 1.72, h=4.55)
txt(s, 0.7, 6.4, 4.6, 0.35, "360° turntable · auto-plays in slideshow mode",
    size=11.5, color=CYAN, align=PP_ALIGN.CENTER)
card(s, 5.7, 1.5, 7.0, 2.6)
txt(s, 6.05, 1.75, 6.4, 0.4, "🎮  Interactive 3D model included", size=17,
    color=CYAN, bold=True)
txt(s, 6.05, 2.3, 6.4, 1.7,
    [[("▸  This slide's animation shows a full 360° rotation.", {})],
     [("▸  To spin it live: ", {}), ("Insert ▸ 3D Models ▸ robot3d.glb", {"color": YELLOW, "bold": True})],
     [("▸  Then drag with the mouse to orbit during the demo.", {})]],
    size=14, color=RGBColor(0xC9, 0xE2, 0xFF), spacing=1.35)
card(s, 5.7, 4.35, 7.0, 2.5)
txt(s, 6.05, 4.6, 6.4, 0.4, "📐  Model specifications", size=17, color=CYAN, bold=True)
specs = [("Size", "30 × 22 × 18 cm"), ("Controller", "ESP32-S3"),
         ("Battery", "7.4 V Li-ion (2S)"), ("Sensors", "VL53L0X + camera")]
for i, (k, v) in enumerate(specs):
    col, row = i % 2, i // 2
    x = 6.05 + col * 3.3
    y = 5.15 + row * 0.75
    txt(s, x, y, 3.1, 0.6,
        [[(k + ":  ", {"color": MUTED, "size": 12.5}), (v, {"color": WHITE, "size": 13.5, "bold": True})]])

# ================================================================ SLIDE 6 ==
s = add_slide(
    "Nine key components. The ESP32-S3 is the brain, the round IPS display is the face, "
    "the camera and microphone feed the AI, and the TB6612FNG driver runs the motors "
    "with encoder feedback for precise movement.")
header(s, "Key Components", "The nine hardware blocks inside the robot")
comps = [
    ("🧠", "ESP32-S3", "Main controller · Wi-Fi + BLE"),
    ("🖥️", "Round IPS Display", "1.8″–2.8″ · full-colour LED face"),
    ("🎥", "Micro Camera", "HD module · only lens visible"),
    ("🎤", "INMP441 Mic", "Digital I²S · voice input"),
    ("🔊", "Speaker 3W + AMP", "Clear voice responses"),
    ("⚙️", "TB6612FNG", "Dual H-bridge motor driver"),
    ("🛞", "DC Motors + Encoders", "Smooth, precise movement"),
    ("📡", "VL53L0X", "Laser distance sensor · 4 m range"),
    ("🔋", "7.4V Li-ion (2S)", "Rechargeable battery pack"),
]
for i, (e, name, spec) in enumerate(comps):
    col, row = i % 3, i // 3
    x = 0.6 + col * 4.14
    y = 1.5 + row * 1.78
    card(s, x, y, 3.94, 1.58)
    txt(s, x + 0.25, y + 0.3, 0.85, 0.9, e, size=30, anchor=MSO_ANCHOR.MIDDLE)
    txt(s, x + 1.15, y + 0.32, 2.65, 0.45, name, size=15, bold=True)
    txt(s, x + 1.15, y + 0.8, 2.65, 0.6, spec, size=11.5, color=MUTED, spacing=1.1)

# ================================================================ SLIDE 7 ==
s = add_slide(
    "How it works — a four-stage pipeline. Voice goes in through the microphone, "
    "the ESP32 sends it to the cloud AI, the reply comes back as speech while the "
    "LED face animates, and finally the robot moves or performs the requested action.")
header(s, "How It Works", "Voice → AI Processing → Response → Action")
steps = [
    ("🎤", "Voice Input", "INMP441 digital microphone captures your speech"),
    ("🧠", "AI Processing", "ESP32-S3 sends audio to cloud AI (OpenAI / Gemini)"),
    ("💬", "Response", "Replies through the 3W speaker + animated LED face"),
    ("🤖", "Action", "Moves or assists on the self-balancing base"),
]
for i, (e, t, d) in enumerate(steps):
    x = 0.6 + i * 3.25
    card(s, x, 1.75, 2.75, 3.5)
    o = s.shapes.add_shape(MSO_SHAPE.OVAL, Inches(x + 0.87), Inches(2.1),
                           Inches(1.0), Inches(1.0))
    o.fill.solid(); o.fill.fore_color.rgb = PANEL2
    o.line.color.rgb = CYAN; o.line.width = Pt(1.5); o.shadow.inherit = False
    txt(s, x + 0.87, 2.1, 1.0, 1.0, e, size=30, align=PP_ALIGN.CENTER,
        anchor=MSO_ANCHOR.MIDDLE)
    txt(s, x + 0.15, 3.35, 2.45, 0.5, t, size=16.5, bold=True, align=PP_ALIGN.CENTER)
    txt(s, x + 0.2, 3.95, 2.35, 1.2, d, size=12, color=MUTED, align=PP_ALIGN.CENTER,
        spacing=1.2)
    if i < 3:
        txt(s, x + 2.75, 2.3, 0.5, 0.7, "➜", size=26, color=CYAN, bold=True,
            align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
rect(s, 0.6, 5.7, 12.15, 0.95, fill=PANEL2, line=CYAN, round=True, radius=0.16, lw=1.2)
txt(s, 0.9, 5.7, 11.6, 0.95,
    [[("Same 4-stage pipeline runs live in the digital prototype demo  ",
       {"color": RGBColor(0xC9, 0xE2, 0xFF)}),
      ("·  end-to-end latency under 1 second", {"color": YELLOW, "bold": True})]],
    size=14, anchor=MSO_ANCHOR.MIDDLE, align=PP_ALIGN.CENTER)

# ================================================================ SLIDE 8 ==
s = add_slide(
    "Five-step build guide, matching our poster. Start with the shell, install the "
    "electronics, add the camera on top, integrate the AI voice and chatbot, then "
    "test and tune every feature.")
header(s, "Build Guide — Step by Step")
bsteps = [
    ("1", "Prepare the Body", "Design a compact Doraemon shell (3D-printed)"),
    ("2", "Install Electronics", "Mount ESP32, display, sensors & speaker"),
    ("3", "Add Camera", "Place the HD camera in the top mount"),
    ("4", "Integrate AI", "Connect voice + chatbot (OpenAI / Gemini)"),
    ("5", "Test & Improve", "Check all features, fine-tune performance"),
]
for i, (n, t, d) in enumerate(bsteps):
    x = 0.55 + i * 2.5
    card(s, x, 1.7, 2.32, 4.4)
    o = s.shapes.add_shape(MSO_SHAPE.OVAL, Inches(x + 0.76), Inches(2.05),
                           Inches(0.8), Inches(0.8))
    o.fill.solid(); o.fill.fore_color.rgb = CYAN
    o.line.fill.background(); o.shadow.inherit = False
    txt(s, x + 0.76, 2.05, 0.8, 0.8, n, size=26, color=BG0, bold=True,
        align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
    txt(s, x + 0.16, 3.1, 2.0, 0.9, t, size=15.5, bold=True, align=PP_ALIGN.CENTER,
        spacing=1.1)
    txt(s, x + 0.18, 4.1, 1.96, 1.7, d, size=12, color=MUTED, align=PP_ALIGN.CENTER,
        spacing=1.25)
txt(s, 0.55, 6.4, 12.2, 0.4,
    "Result: a working companion that talks, learns, assists and moves ✅",
    size=13.5, color=GREEN, bold=True, align=PP_ALIGN.CENTER)

# ================================================================ SLIDE 9 ==
s = add_slide(
    "The full-colour LED face shows eight emotions, and emotion recognition lets the "
    "robot mirror your mood. On the right, the final feature set we deliver in the "
    "prototype.")
header(s, "Facial Expressions & Features")
card(s, 0.6, 1.4, 7.0, 3.6)
txt(s, 0.9, 1.6, 6.4, 0.4, "😊  8 LED Expressions", size=16, color=CYAN, bold=True)
exprs = [("😊", "Happy"), ("😉", "Wink"), ("😄", "Laugh"), ("😮", "Surprised"),
         ("😢", "Sad"), ("😠", "Angry"), ("😍", "Love"), ("😴", "Sleepy")]
for i, (e, lb) in enumerate(exprs):
    col, row = i % 4, i // 4
    x = 0.95 + col * 1.63
    y = 2.2 + row * 1.3
    rect(s, x, y, 1.48, 1.15, fill=PANEL2, line=RGBColor(0x2A, 0x4A, 0x7A),
         round=True, radius=0.16, lw=1.0)
    txt(s, x, y + 0.1, 1.48, 0.6, e, size=26, align=PP_ALIGN.CENTER)
    txt(s, x, y + 0.7, 1.48, 0.35, lb, size=11.5, color=MUTED, align=PP_ALIGN.CENTER,
        bold=True)
card(s, 7.9, 1.4, 4.85, 3.6)
txt(s, 8.2, 1.6, 4.3, 0.4, "✅  Final Features", size=16, color=GREEN, bold=True)
feats = ["Smart conversations", "Programming help", "Emotion recognition",
         "Obstacle detection", "Self-balancing movement", "Interactive & friendly design"]
for i, f in enumerate(feats):
    y = 2.2 + i * 0.47
    txt(s, 8.2, y, 0.4, 0.4, "✓", size=14, color=GREEN, bold=True)
    txt(s, 8.6, y, 3.9, 0.4, f, size=13.5, color=RGBColor(0xC9, 0xE2, 0xFF))
rect(s, 0.6, 5.3, 12.15, 1.1, fill=PANEL2, line=YELLOW, round=True, radius=0.14, lw=1.2)
txt(s, 1.0, 5.3, 11.4, 1.1,
    [[("💡  Emotion recognition mirrors your mood — the robot answers with the matching face.",
       {"color": RGBColor(0xFF, 0xE9, 0xB8)})]],
    size=14.5, anchor=MSO_ANCHOR.MIDDLE, align=PP_ALIGN.CENTER)

# =============================================================== SLIDE 10 ==
s = add_slide(
    "Future scope. Five upgrades we plan after the diploma: a full-HD camera, "
    "hybrid local-plus-cloud AI, gesture and touch sensors, a bigger battery, "
    "and smart-home integration so the robot can control lights and fans.")
header(s, "Future Scope & Recommended Upgrades")
ups = [
    ("⭐", "Better Camera", "Full HD 1080p vision for visual chat"),
    ("⭐", "Advanced AI", "Local + cloud hybrid processing"),
    ("⭐", "More Sensors", "Gesture & touch interaction"),
    ("⭐", "Longer Battery", "High-capacity pack for all-day use"),
    ("⭐", "Smart Home Integration", "Control lights, fans & plugs"),
]
for i, (e, t, d) in enumerate(ups):
    y = 1.55 + i * 1.05
    card(s, 0.6, y, 8.2, 0.9)
    txt(s, 0.9, y, 0.6, 0.9, e, size=20, anchor=MSO_ANCHOR.MIDDLE)
    txt(s, 1.6, y + 0.13, 3.3, 0.65, t, size=15.5, bold=True, anchor=MSO_ANCHOR.MIDDLE)
    txt(s, 5.0, y + 0.13, 3.6, 0.65, d, size=12.5, color=MUTED, anchor=MSO_ANCHOR.MIDDLE)
pic(s, "view_iso.png", 9.5, 1.55, h=5.0)

# =============================================================== SLIDE 11 ==
s = add_slide("Thank you — we're happy to take questions.")
rect(s, 0, 0, 0.22, H, fill=CYAN)
pic(s, "hero_iso.png", 8.4, 1.1, h=5.4)
txt(s, 0.9, 2.1, 7.2, 1.3, "Thank You!", size=60, bold=True, color=CYAN)
txt(s, 0.9, 3.5, 7.2, 0.7, "Questions?", size=30, bold=True)
txt(s, 0.9, 4.5, 7.2, 0.5, "Talk  ·  Learn  ·  Assist  ·  Move", size=19,
    color=YELLOW, bold=True)
txt(s, 0.9, 5.3, 7.2, 1.0,
    [[("Doraemon AI Companion Robot", {"color": WHITE, "bold": True, "size": 15})],
     [("Diploma Final Year Project · 2026", {"color": DIM, "size": 13})]],
    spacing=1.4)

# ------------------------------------------------------------------ save ---
out = os.path.join(HERE, "Doraemon_AI_Companion_Robot_Presentation.pptx")
prs.save(out)

# --------------------------------------------------------------- validate --
chk = Presentation(out)
errs = []
for i, sl in enumerate(chk.slides, 1):
    for shp in sl.shapes:
        try:
            l, t = shp.left / 914400, shp.top / 914400
            w, h = shp.width / 914400, shp.height / 914400
        except TypeError:
            continue
        if l < -0.01 or t < -0.01 or l + w > W + 0.01 or t + h > H + 0.01:
            errs.append(f"slide {i}: {shp.shape_type} '{getattr(shp,'name','')}' "
                        f"out of bounds ({l:.2f},{t:.2f},{w:.2f},{h:.2f})")
print(f"saved {out} ({os.path.getsize(out)//1024} KB, {len(chk.slides)} slides)")
print("bounds check:", "OK" if not errs else "\n".join(errs))
