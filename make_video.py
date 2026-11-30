"""Turn a JSON video spec into a vertical YouTube Short (1080x1920 mp4).

Spec (env SPEC or spec.json):
{
  "theme": "space", "colors": {"bg1": "#0b0c2a", "bg2": "#3a1c71", "text": "#ffffff", "accent": "#ffd166"},
  "font_style": "sans|serif|rounded|mono", "voice": "en-US-GuyNeural",
  "scenes": ["Hook line", "Fact 1", "...", "Follow for more!"]
}
The look (background pattern, font, colours, voice) changes with the topic's niche.
"""
import asyncio, glob, json, math, os, random, re, shutil, subprocess, sys, textwrap
from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H, PAN_H, FPS = 1080, 1920, 2300, 30
THREADS = str(min(os.cpu_count() or 2, 4))
OUT_DIR = os.environ.get("OUT_DIR", "out")
FFMPEG = shutil.which("ffmpeg")
if not FFMPEG:
    try:
        import imageio_ffmpeg
        FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        sys.exit("ffmpeg not found")

# ---------- niche presets ----------
PRESETS = {
    "space":      dict(bg1="#05061a", bg2="#2b1055", text="#ffffff", accent="#ffd166", pattern="stars",   font="sans",    voice="en-US-GuyNeural"),
    "ocean":      dict(bg1="#023047", bg2="#219ebc", text="#ffffff", accent="#ffb703", pattern="bubbles", font="rounded", voice="en-US-JennyNeural"),
    "nature":     dict(bg1="#1b4332", bg2="#74c69d", text="#ffffff", accent="#ffe66d", pattern="leaves",  font="rounded", voice="en-US-AriaNeural"),
    "animals":    dict(bg1="#3d2c1e", bg2="#d4a373", text="#ffffff", accent="#fefae0", pattern="dots",    font="rounded", voice="en-US-AriaNeural"),
    "history":    dict(bg1="#2b1d0e", bg2="#8b5e34", text="#fff8e7", accent="#f4d58d", pattern="vignette",font="serif",   voice="en-GB-RyanNeural"),
    "science":    dict(bg1="#0d1b2a", bg2="#1b998b", text="#ffffff", accent="#e9ff70", pattern="atoms",   font="sans",    voice="en-US-GuyNeural"),
    "tech":       dict(bg1="#0a0a0a", bg2="#1f4068", text="#e0fbfc", accent="#00f5d4", pattern="grid",    font="mono",    voice="en-US-ChristopherNeural"),
    "mystery":    dict(bg1="#000000", bg2="#3c1642", text="#f1f1f1", accent="#ff4d6d", pattern="fog",     font="serif",   voice="en-US-ChristopherNeural"),
    "food":       dict(bg1="#6a040f", bg2="#f48c06", text="#ffffff", accent="#ffe8d6", pattern="dots",    font="rounded", voice="en-US-JennyNeural"),
    "sports":     dict(bg1="#03045e", bg2="#e63946", text="#ffffff", accent="#ffd60a", pattern="stripes", font="sans",    voice="en-US-GuyNeural"),
    "motivation": dict(bg1="#240046", bg2="#ff6d00", text="#ffffff", accent="#ffea00", pattern="rays",    font="sans",    voice="en-US-ChristopherNeural"),
    "money":      dict(bg1="#081c15", bg2="#2d6a4f", text="#ffffff", accent="#ffd60a", pattern="grid",    font="sans",    voice="en-US-GuyNeural"),
    "health":     dict(bg1="#003049", bg2="#52b788", text="#ffffff", accent="#fcbf49", pattern="bubbles", font="rounded", voice="en-US-JennyNeural"),
}
DEFAULT = "science"

FONT_CANDIDATES = {
    "sans":    ["DejaVuSans-Bold.ttf", "LiberationSans-Bold.ttf"],
    "serif":   ["DejaVuSerif-Bold.ttf", "LiberationSerif-Bold.ttf"],
    "rounded": ["Quicksand-Bold.ttf", "Quicksand*Bold*.ttf", "DejaVuSans-Bold.ttf"],
    "mono":    ["DejaVuSansMono-Bold.ttf", "LiberationMono-Bold.ttf"],
}


def find_font(style):
    for name in FONT_CANDIDATES.get(style, []) + FONT_CANDIDATES["sans"]:
        for root in ("/usr/share/fonts", "/usr/local/share/fonts", os.path.expanduser("~/.fonts"), "fonts"):
            hits = glob.glob(os.path.join(root, "**", name), recursive=True)
            if hits:
                return hits[0]
    return None


def hex_rgb(value, fallback):
    v = str(value or "").strip()
    if re.fullmatch(r"#?[0-9a-fA-F]{6}", v):
        v = v.lstrip("#")
        return tuple(int(v[i:i + 2], 16) for i in (0, 2, 4))
    return hex_rgb(fallback, "#000000") if fallback != value else (0, 0, 0)


def load_spec():
    raw = os.environ.get("SPEC")
    if not raw and os.path.exists("spec.json"):
        raw = open("spec.json", encoding="utf-8").read()
    spec = json.loads(raw) if raw else {}
    if isinstance(spec, str):
        spec = json.loads(spec)
    theme = str(spec.get("theme", DEFAULT)).lower().strip()
    preset = dict(PRESETS.get(theme, PRESETS[DEFAULT]))
    colors = spec.get("colors") or {}
    style = {
        "pattern": preset["pattern"],
        "font": spec.get("font_style") if spec.get("font_style") in FONT_CANDIDATES else preset["font"],
        "voice": spec.get("voice") or preset["voice"],
    }
    for k in ("bg1", "bg2", "text", "accent"):
        style[k] = hex_rgb(colors.get(k), preset[k])
    scenes = [str(s).strip() for s in (spec.get("scenes") or []) if str(s).strip()][:9]
    if not scenes:
        sys.exit("spec has no scenes")
    return style, scenes


# ---------- drawing ----------
def gradient(c1, c2):
    img = Image.new("RGB", (W, PAN_H))
    d = ImageDraw.Draw(img)
    for y in range(PAN_H):
        t = y / (PAN_H - 1)
        d.line([(0, y), (W, y)], fill=tuple(int(c1[i] + (c2[i] - c1[i]) * t) for i in range(3)))
    return img


def draw_pattern(img, pattern, accent, rnd):
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    a = accent
    if pattern == "stars":
        for _ in range(260):
            x, y, r = rnd.randrange(W), rnd.randrange(PAN_H), rnd.choice([1, 1, 2, 2, 3, 4])
            d.ellipse([x - r, y - r, x + r, y + r], fill=(255, 255, 255, rnd.randrange(120, 255)))
        for _ in range(3):
            x, y, r = rnd.randrange(W), rnd.randrange(PAN_H), rnd.randrange(60, 160)
            d.ellipse([x - r, y - r, x + r, y + r], fill=a + (40,))
    elif pattern == "bubbles":
        for _ in range(45):
            x, y, r = rnd.randrange(W), rnd.randrange(PAN_H), rnd.randrange(10, 70)
            d.ellipse([x - r, y - r, x + r, y + r], outline=(255, 255, 255, 110), width=4)
            d.ellipse([x - r // 3 - 4, y - r // 2, x - r // 3 + 6, y - r // 2 + 10], fill=(255, 255, 255, 150))
    elif pattern == "leaves":
        for _ in range(40):
            x, y, s = rnd.randrange(W), rnd.randrange(PAN_H), rnd.randrange(30, 90)
            leaf = Image.new("RGBA", (s * 2, s), (0, 0, 0, 0))
            ImageDraw.Draw(leaf).ellipse([0, 0, s * 2 - 1, s - 1], fill=a + (70,))
            leaf = leaf.rotate(rnd.randrange(360), expand=True)
            layer.alpha_composite(leaf, (min(x, W - leaf.width), min(y, PAN_H - leaf.height)))
    elif pattern == "dots":
        step = 90
        for y in range(0, PAN_H, step):
            for x in range((y // step % 2) * step // 2, W, step):
                d.ellipse([x - 8, y - 8, x + 8, y + 8], fill=a + (55,))
    elif pattern == "grid":
        for x in range(0, W, 80):
            d.line([(x, 0), (x, PAN_H)], fill=a + (40,), width=2)
        for y in range(0, PAN_H, 80):
            d.line([(0, y), (W, y)], fill=a + (40,), width=2)
        for _ in range(25):
            x, y = rnd.randrange(0, W, 80), rnd.randrange(0, PAN_H, 80)
            d.ellipse([x - 7, y - 7, x + 7, y + 7], fill=a + (180,))
    elif pattern == "atoms":
        for _ in range(7):
            cx, cy, r = rnd.randrange(W), rnd.randrange(PAN_H), rnd.randrange(80, 180)
            for ang in (0, 60, 120):
                orb = Image.new("RGBA", (r * 2, r), (0, 0, 0, 0))
                ImageDraw.Draw(orb).ellipse([0, 0, r * 2 - 1, r - 1], outline=a + (90,), width=4)
                orb = orb.rotate(ang, expand=True)
                layer.alpha_composite(orb, (max(0, min(cx - orb.width // 2, W - orb.width)), max(0, min(cy - orb.height // 2, PAN_H - orb.height))))
            d.ellipse([cx - 14, cy - 14, cx + 14, cy + 14], fill=a + (200,))
    elif pattern == "stripes":
        for x in range(-PAN_H, W, 140):
            d.polygon([(x, PAN_H), (x + 60, PAN_H), (x + 60 + PAN_H, 0), (x + PAN_H, 0)], fill=a + (35,))
    elif pattern == "rays":
        cx, cy = W // 2, PAN_H // 2
        for i in range(0, 360, 15):
            r1, r2 = math.radians(i), math.radians(i + 7)
            d.polygon([(cx, cy), (cx + 3000 * math.cos(r1), cy + 3000 * math.sin(r1)), (cx + 3000 * math.cos(r2), cy + 3000 * math.sin(r2))], fill=a + (30,))
    elif pattern == "fog":
        for _ in range(14):
            x, y, r = rnd.randrange(W), rnd.randrange(PAN_H), rnd.randrange(150, 400)
            d.ellipse([x - r, y - r, x + r, y + r], fill=(255, 255, 255, 18))
        layer = layer.filter(ImageFilter.GaussianBlur(60))
    if pattern in ("vignette", "fog", "history"):
        v = Image.new("L", img.size, 0)
        ImageDraw.Draw(v).ellipse([-W * 0.3, -PAN_H * 0.1, W * 1.3, PAN_H * 1.1], fill=255)
        v = v.filter(ImageFilter.GaussianBlur(160))
        dark = Image.new("RGBA", img.size, (0, 0, 0, 200))
        dark.putalpha(Image.eval(v, lambda p: 200 - int(p * 200 / 255)))
        layer.alpha_composite(dark)
    out = img.convert("RGBA")
    out.alpha_composite(layer)
    return out


def wrap_text(draw, text, font, max_w):
    words, lines, cur = text.split(), [], ""
    for w in words:
        test = (cur + " " + w).strip()
        if draw.textlength(test, font=font) <= max_w:
            cur = test
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def render_scene(style, text, idx, total, rnd, path):
    img = draw_pattern(gradient(style["bg1"], style["bg2"]), style["pattern"], style["accent"], rnd)
    d = ImageDraw.Draw(img)
    font_path = find_font(style["font"])
    is_hook = idx == 0
    size = 96 if is_hook else 80
    while True:
        font = ImageFont.truetype(font_path, size) if font_path else ImageFont.load_default()
        lines = wrap_text(d, text, font, W - 200)
        line_h = int(size * 1.3)
        if len(lines) * line_h < 900 or size <= 50:
            break
        size -= 6
    block_h = len(lines) * line_h
    # text sits in the vertical middle of the visible frame for the whole pan
    top = (PAN_H - block_h) // 2
    box = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(box).rounded_rectangle([60, top - 60, W - 60, top + block_h + 60], radius=48, fill=(0, 0, 0, 120))
    img.alpha_composite(box)
    color = style["accent"] if is_hook else style["text"]
    for i, line in enumerate(lines):
        lw = d.textlength(line, font=font)
        x, y = (W - lw) / 2, top + i * line_h
        d.text((x + 4, y + 4), line, font=font, fill=(0, 0, 0, 160))
        d.text((x, y), line, font=font, fill=color)
    # progress bar (visible frame bottom stays inside both pan ends)
    bar_y = PAN_H - (PAN_H - H) - 140
    d.rounded_rectangle([140, bar_y, W - 140, bar_y + 16], radius=8, fill=(255, 255, 255, 70))
    d.rounded_rectangle([140, bar_y, 140 + int((W - 280) * (idx + 1) / total), bar_y + 16], radius=8, fill=style["accent"] + (255,))
    img.convert("RGB").save(path)


# ---------- voice ----------
async def _edge(text, voice, path):
    import edge_tts
    await edge_tts.Communicate(text, voice, rate="+8%").save(path)


def make_voice(text, voice, path):
    try:
        asyncio.run(_edge(text, voice, path))
        if os.path.getsize(path) > 1000:
            return True
    except Exception as e:
        print("edge-tts failed:", e)
    try:
        from gtts import gTTS
        gTTS(text, lang="en").save(path)
        return True
    except Exception as e:
        print("gTTS failed:", e)
    return False


def media_duration(path):
    r = subprocess.run([FFMPEG, "-i", path], capture_output=True, text=True)
    m = re.search(r"Duration: (\d+):(\d+):([\d.]+)", r.stderr)
    return int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3]) if m else 0


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        print(r.stderr[-2000:])
        raise SystemExit("ffmpeg failed")


def main():
    style, scenes = load_spec()
    os.makedirs(OUT_DIR, exist_ok=True)
    work = os.path.join(OUT_DIR, "work")
    os.makedirs(work, exist_ok=True)
    rnd = random.Random(os.environ.get("JOB_ID", "seed"))
    parts, total_len = [], 0.0
    for i, text in enumerate(scenes):
        png, mp3, mp4 = (os.path.join(work, f"s{i}.{e}") for e in ("png", "mp3", "mp4"))
        render_scene(style, text, i, len(scenes), rnd, png)
        has_voice = make_voice(text, style["voice"], mp3)
        dur = (media_duration(mp3) + 0.35) if has_voice else max(2.5, len(text.split()) * 0.4)
        if total_len + dur > 58:
            break
        total_len += dur
        direction = "(ih-oh)*t/{d}" if i % 2 == 0 else "(ih-oh)*(1-t/{d})"
        vf = (f"crop={W}:{H}:0:'{direction.format(d=dur)}',"
              f"fade=t=in:st=0:d=0.25,fade=t=out:st={max(dur - 0.25, 0):.2f}:d=0.25,format=yuv420p")
        audio_in = ["-i", mp3] if has_voice else ["-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo"]
        run([FFMPEG, "-y", "-loglevel", "error", "-threads", THREADS, "-loop", "1", "-framerate", str(FPS), "-i", png, *audio_in,
             "-filter_complex", f"[0:v]{vf}[v];[1:a]apad,aresample=44100,aformat=channel_layouts=stereo[a]",
             "-map", "[v]", "-map", "[a]", "-t", f"{dur:.2f}", "-r", str(FPS),
             "-c:v", "libx264", "-threads", THREADS, "-preset", "veryfast", "-crf", "23", "-c:a", "aac", "-b:a", "128k", mp4])
        parts.append(mp4)
    with open(os.path.join(work, "list.txt"), "w") as f:
        f.writelines(f"file '{os.path.abspath(p)}'\n" for p in parts)
    out = os.path.join(OUT_DIR, "video.mp4")
    run([FFMPEG, "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", os.path.join(work, "list.txt"), "-c", "copy", "-movflags", "+faststart", out])
    print(f"done: {out} ({total_len:.1f}s, {len(parts)} scenes, theme pattern={style['pattern']})")


if __name__ == "__main__":
    main()
