"""Rough pptx -> PNG previewer for layout sanity checks (not pixel-perfect)."""
import os, sys
from pptx import Presentation
from pptx.util import Pt
from pptx.enum.shapes import MSO_SHAPE_TYPE
from pptx.enum.text import PP_ALIGN
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
SCALE = 110  # px per inch
W_IN, H_IN = 13.333, 7.5
FONT_DIR = "/usr/share/fonts/truetype/dejavu"
_cache = {}

def font(size_pt, bold=False):
    key = (round(size_pt), bold)
    if key not in _cache:
        path = os.path.join(FONT_DIR, "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf")
        _cache[key] = ImageFont.truetype(path, max(6, int(size_pt * SCALE / 72)))
    return _cache[key]

def rgb(c, default=(200, 200, 200)):
    try:
        return (c[0], c[1], c[2])
    except Exception:
        return default

def fill_of(shp, default=None):
    try:
        if shp.fill.type is None or int(shp.fill.type) == 5:  # background
            return None
        return rgb(shp.fill.fore_color.rgb)
    except Exception:
        return default

def line_of(shp):
    try:
        return rgb(shp.line.color.rgb)
    except Exception:
        return None

def wrap(draw, text, fnt, max_w):
    lines, cur = [], ""
    for word in text.split(" "):
        t = (cur + " " + word).strip()
        if draw.textlength(t, font=fnt) <= max_w or not cur:
            cur = t
        else:
            lines.append(cur); cur = word
    if cur:
        lines.append(cur)
    return lines

def render(slide, path, warnings):
    img = Image.new("RGB", (int(W_IN*SCALE), int(H_IN*SCALE)), (10, 23, 48))
    d = ImageDraw.Draw(img)
    for shp in slide.shapes:
        try:
            x = shp.left / 914400 * SCALE; y = shp.top / 914400 * SCALE
            w = shp.width / 914400 * SCALE; h = shp.height / 914400 * SCALE
        except TypeError:
            continue
        # background rectangle (full slide) -> skip drawing, base is bg
        if w >= W_IN*SCALE - 2 and h >= H_IN*SCALE - 2 and fill_of(shp):
            continue
        if shp.shape_type == MSO_SHAPE_TYPE.PICTURE:
            try:
                im = Image.open(__import__("io").BytesIO(shp.image.blob)).convert("RGBA")
                im = im.resize((max(1, int(w)), max(1, int(h))))
                img.paste(im, (int(x), int(y)), im)
            except Exception as e:
                warnings.append(f"picture fail: {e}")
            continue
        # shapes with fill
        fc = fill_of(shp); lc = line_of(shp)
        if shp.shape_type == MSO_SHAPE_TYPE.AUTO_SHAPE:
            at = str(getattr(shp, "auto_shape_type", ""))
            if "OVAL" in at:
                d.ellipse([x, y, x+w, y+h], fill=fc, outline=lc, width=2 if lc else 0)
            elif "ROUNDED" in at:
                d.rounded_rectangle([x, y, x+w, y+h], radius=min(w, h)*0.12,
                                    fill=fc, outline=lc, width=2 if lc else 0)
            else:
                d.rectangle([x, y, x+w, y+h], fill=fc, outline=lc, width=2 if lc else 0)
        # text
        if not shp.has_text_frame:
            continue
        tf = shp.text_frame
        cy = y + 2
        total_h = 0
        for p in tf.paragraphs:
            if not p.runs:
                continue
            sizes = [r.font.size.pt if r.font.size else 14 for r in p.runs]
            sz = max(sizes)
            bold = any(r.font.bold for r in p.runs)
            col = (255, 255, 255)
            for r in p.runs:
                try:
                    col = rgb(r.font.color.rgb, col); break
                except Exception:
                    pass
            text = "".join(r.text for r in p.runs)
            fnt = font(sz, bold)
            lines = wrap(d, text, fnt, max(10, w - 6))
            lh = sz * SCALE / 72 * 1.25
            for ln in lines:
                tw = d.textlength(ln, font=fnt)
                tx = x + 3
                if p.alignment == PP_ALIGN.CENTER:
                    tx = x + (w - tw) / 2
                elif p.alignment == PP_ALIGN.RIGHT:
                    tx = x + w - tw - 3
                d.text((tx, cy), ln, font=fnt, fill=col)
                cy += lh
                total_h += lh
        if total_h > h + 6:
            warnings.append(f"text overflow ({total_h:.0f}>{h:.0f}px): "
                            f"{tf.text[:50]!r}")
    img.save(path)

def main():
    src = sys.argv[1] if len(sys.argv) > 1 else os.path.join(
        HERE, "Doraemon_AI_Companion_Robot_Presentation.pptx")
    outdir = os.path.join(HERE, "preview")
    os.makedirs(outdir, exist_ok=True)
    prs = Presentation(src)
    warns = []
    for i, sl in enumerate(prs.slides, 1):
        w = []
        render(sl, os.path.join(outdir, f"slide{i:02d}.png"), w)
        for x in w:
            warns.append(f"slide {i}: {x}")
    print(f"rendered {len(prs.slides)} slides -> {outdir}")
    if warns:
        print("WARNINGS:")
        for x in warns:
            print(" -", x)
    else:
        print("no layout warnings")

if __name__ == "__main__":
    main()
