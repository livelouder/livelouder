"""Turn today's post into a 9:16 Reel (1080x1920 MP4 with music).

The 7am build writes a storyboard into today.json ("reel": hook, scenes, cta) on photo-led days.
post.py calls make_reel() just before posting. Needs Pillow and ffmpeg.
Moving stock footage (crowds, stages, turntables) comes from Pixabay (or Pexels) via footage.py when the
PIXABAY_API_KEY secret is set; without it the background is the blurred photo, slowly drifting. Record scenes get a vinyl
that slides out of the sleeve and spins; text lands piece by piece on the beat.

    python3 scripts/social/reel.py --sample out.mp4   # a sample Reel (albums turning 30) to look at
    python3 scripts/social/reel.py today.json out.mp4 # the Reel for a given post

Layout keeps text out of the areas Instagram covers (top bar, caption and buttons at the bottom,
icons on the right), and cuts on the beat of the backing track.
"""
import io
import os
import json
import subprocess
import sys
import urllib.parse
import urllib.request
from datetime import date
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

HERE = Path(__file__).parent
FONTS = HERE.parent.parent / "src" / "fonts"
MUSIC = HERE / "music"
W, H, FPS = 1080, 1920, 30
INK, RED, WHITE, PINK, GREY = (16, 16, 16), (226, 57, 31), (255, 255, 255), (255, 179, 166), (200, 200, 200)
X = 72                      # left margin
TEXT_W = W - X - 190        # leave room for Instagram's buttons on the right
SQ = 840                    # album cover / photo size in a scene
SQ_Y = 300


def font(name, size):
    return ImageFont.truetype(str(FONTS / name), size)


def head(n): return font("Anton-Regular.ttf", n)
def bold(n): return font("Inter-Bold.otf", n)


def fetch(url):
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "LiveLouder/1.0 +https://livelouder.com.au"})
        with urllib.request.urlopen(req, timeout=20) as r:
            return Image.open(io.BytesIO(r.read())).convert("RGB")
    except Exception:
        return None


def wrap(d, text, f, width):
    words, lines, cur = text.split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if d.textlength(t, font=f) <= width or not cur:
            cur = t
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def fit_text(d, text, sizes, width, max_lines, fn=head):
    for s in sizes:
        f = fn(s)
        lines = wrap(d, text, f, width)
        if len(lines) <= max_lines and all(d.textlength(l, font=f) <= width for l in lines):
            return f, lines
    f = fn(sizes[-1])
    return f, wrap(d, text, f, width)[:max_lines]


def blurred_bg(im):
    bg = ImageOps.fit(im, (W // 4, H // 4), method=Image.BILINEAR).filter(ImageFilter.GaussianBlur(10))
    bg = bg.resize((W, H), Image.BILINEAR)
    return Image.blend(bg, Image.new("RGB", (W, H), (8, 8, 8)), 0.55)


def logo(d, y=150):
    d.text((X, y), "LIVE", font=head(58), fill=WHITE)
    d.text((X + d.textlength("LIVE ", font=head(58)), y), "LOUDER", font=head(58), fill=RED)


def pill(d, x, y, text, fill=RED, size=30):
    f = bold(size)
    tw = d.textlength(text.upper(), font=f)
    d.rounded_rectangle([x, y, x + tw + 36, y + size + 24], radius=8, fill=fill)
    d.text((x + 18, y + 10), text.upper(), font=f, fill=WHITE)
    return y + size + 24


def fade_mask(start, base=0.0, top=True):
    """A darkening mask: `base` everywhere, a dark band at the top (behind the logo) and a heavy fade from
    `start` down, so the text always reads over moving footage."""
    col = Image.new("L", (1, H))
    for y in range(H):
        v = base + (1 - base) * 0.92 * min(1.0, max(0.0, (y - start) / 420)) ** 1.1
        if top:
            v = max(v, 0.55 * max(0.0, 1 - y / 320))
        col.putpixel((0, y), int(255 * min(1.0, v)))
    return col.resize((W, H))


DARK = Image.new("RGB", (W, H), (6, 6, 6))


def bottom_fade(im, start=1050):
    im.paste(DARK, (0, 0), fade_mask(start, top=False))


def card(pic, size=SQ, radius=18):
    """The cover or photo as a card with rounded corners and a soft drop shadow (returns RGBA, with padding)."""
    pad = 60
    c = ImageOps.fit(pic, (size, size), Image.LANCZOS).convert("RGBA")
    m = Image.new("L", (size, size), 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, size - 1, size - 1], radius=radius, fill=255)
    c.putalpha(m)
    out = Image.new("RGBA", (size + 2 * pad, size + 2 * pad), (0, 0, 0, 0))
    sh = Image.new("L", out.size, 0)
    ImageDraw.Draw(sh).rounded_rectangle([pad + 10, pad + 24, pad + size + 10, pad + size + 24], radius=radius, fill=170)
    sh = sh.filter(ImageFilter.GaussianBlur(22))
    out.paste(Image.new("RGBA", out.size, (0, 0, 0, 255)), (0, 0), sh)
    out.alpha_composite(c, (pad, pad))
    return out


def vinyl(cover, d=780):
    """A black record with grooves and the cover as its centre label (spins); the shine is separate (stays still)."""
    s = 2  # draw big, shrink, for smooth edges
    D = d * s
    rec = Image.new("RGBA", (D, D), (0, 0, 0, 0))
    g = ImageDraw.Draw(rec)
    g.ellipse([0, 0, D - 1, D - 1], fill=(14, 14, 14, 255))
    for r in range(int(D * 0.49), int(D * 0.19), -7 * s):
        shade = 34 + (r // (7 * s)) % 3 * 8
        g.ellipse([D / 2 - r, D / 2 - r, D / 2 + r, D / 2 + r], outline=(shade, shade, shade, 255), width=s)
    lab = int(D * 0.36)
    if cover is not None:
        lc = ImageOps.fit(cover, (lab, lab), Image.LANCZOS).convert("RGBA")
        lm = Image.new("L", (lab, lab), 0)
        ImageDraw.Draw(lm).ellipse([0, 0, lab - 1, lab - 1], fill=255)
        rec.paste(lc, ((D - lab) // 2, (D - lab) // 2), lm)
    else:
        g.ellipse([(D - lab) / 2, (D - lab) / 2, (D + lab) / 2, (D + lab) / 2], fill=RED + (255,))
    # a light rim and a faint outer ring, so a black record still shows up against dark footage
    g.ellipse([0, 0, D - 1, D - 1], outline=(120, 120, 120, 255), width=3 * s)
    g.ellipse([D * 0.03, D * 0.03, D * 0.97, D * 0.97], outline=(70, 70, 70, 255), width=s)
    h = int(D * 0.012)
    g.ellipse([D / 2 - h, D / 2 - h, D / 2 + h, D / 2 + h], fill=(10, 10, 10, 255))
    rec = rec.resize((d, d), Image.LANCZOS)
    # still shine: two soft light wedges
    shine = Image.new("RGBA", (d, d), (0, 0, 0, 0))
    sm = Image.new("L", (d, d), 0)
    sd = ImageDraw.Draw(sm)
    sd.pieslice([0, 0, d - 1, d - 1], 200, 235, fill=60)
    sd.pieslice([0, 0, d - 1, d - 1], 20, 55, fill=48)
    hole = Image.new("L", (d, d), 0)
    ImageDraw.Draw(hole).ellipse([d * 0.31, d * 0.31, d * 0.69, d * 0.69], fill=255)
    sm.paste(0, (0, 0), hole)
    sm = sm.filter(ImageFilter.GaussianBlur(6))
    shine.paste(Image.new("RGBA", (d, d), (255, 255, 255, 255)), (0, 0), sm)
    return rec, shine


class Layers:
    """Text and labels drawn as separate pieces, each sliding up and fading in at its own time (on the beat).
    t0=None: shown from the first frame (the hook is the Reel's cover, so it must be complete at frame 0)."""

    def __init__(self):
        self.items = []

    def add(self, draw_fn, t0=None):
        im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        draw_fn(ImageDraw.Draw(im))
        box = im.getbbox()
        if box:
            self.items.append((im.crop(box), box[0], box[1], t0))

    def text(self, xy, text, font, fill, t0=None):
        self.add(lambda d: d.text(xy, text, font=font, fill=fill), t0)

    def paste_onto(self, frame, t):
        for im, x, y, t0 in self.items:
            if t0 is None:
                frame.paste(im, (x, y), im)
                continue
            if t < t0:
                continue
            a = ease((t - t0) / 0.3)
            if a >= 1:
                frame.paste(im, (x, y), im)
            else:
                layer = im.copy()
                layer.putalpha(layer.getchannel("A").point(lambda v: int(v * a)))
                frame.paste(layer, (x, y + int(50 * (1 - a))), layer)


def static_bg(pic, color=INK):
    return blurred_bg(pic) if pic is not None else Image.new("RGB", (W, H), color)


# ---------- scenes ----------

def hook_scene(hook, pics):
    """Opening (also the Reel's cover): moving footage behind a collage of up to 4 pictures, headline underneath.
    Everything is visible from the first frame; the footage and a slow push-in do the moving."""
    n = len(pics)
    if n >= 4:
        s, g = 410, 20
        comp = Image.new("RGBA", (2 * s + g, 2 * s + g), (0, 0, 0, 0))
        for i, p in enumerate(pics[:4]):
            comp.alpha_composite(card(p, s, 14).crop((60, 60, 60 + s, 60 + s)), ((i % 2) * (s + g), (i // 2) * (s + g)))
    elif n >= 2:
        s, g = 410, 20
        comp = Image.new("RGBA", (2 * s + g, s), (0, 0, 0, 0))
        for i, p in enumerate(pics[:2]):
            comp.alpha_composite(card(p, s, 14).crop((60, 60, 60 + s, 60 + s)), (i * (s + g), 0))
    elif n == 1:
        comp = card(pics[0], 760)
    else:
        comp = None
    L = Layers()
    L.add(logo)
    f, lines = fit_text(ImageDraw.Draw(Image.new("RGB", (1, 1))), hook["big"].upper(), [124, 110, 98, 88, 78], TEXT_W + 60, 3)
    lh = int(f.size * 1.08)
    sub = wrap(ImageDraw.Draw(Image.new("RGB", (1, 1))), hook.get("sub", ""), bold(46), TEXT_W)[:2] if hook.get("sub") else []
    y = 1180
    L.add(lambda d, y=y: pill(d, X, y, hook.get("kicker", "Live Louder")))
    y += 54 + 26
    for ln in lines:
        L.text((X, y), ln, f, WHITE)
        y += lh
    y += 36
    for ln in sub:
        L.text((X, y), ln, bold(46), PINK)
        y += 60
    cy = ((290 if comp.size[1] > 500 else 520) + comp.size[1] // 2) if comp is not None else 0
    return {"static": static_bg(pics[0] if pics else None, RED), "mask": fade_mask(960, 0.12), "pic": comp, "pic_c": (W // 2, cy),
            "enter": None, "layers": L, "disc": None}


def item_scene(sc, pic):
    """One artist or record: the card slides in from the right over moving footage; records get a vinyl that
    slides out of the sleeve and spins; the label, name and line land one after another."""
    L = Layers()
    L.add(logo)
    y = SQ_Y + SQ + 44
    if sc.get("label"):
        L.add(lambda d, y=y: pill(d, X, y, sc["label"]), 0.18)
        y += 54 + 22
    tmp = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    f, lines = fit_text(tmp, sc["title"].upper(), [100, 88, 78, 68, 60], TEXT_W + 60, 2)
    for i, ln in enumerate(lines):
        L.text((X, y), ln, f, WHITE, 0.28 + 0.08 * i)
        y += int(f.size * 1.08)
    y += 34
    for ln in wrap(tmp, sc.get("line", ""), bold(44), TEXT_W)[:1]:
        L.text((X, y), ln, bold(44), PINK, 0.46)
    disc = vinyl(pic, SQ - 140) if sc.get("disc") else None
    size = SQ - 80 if disc else SQ                 # a little smaller, so the record has room to show
    cx = W // 2 - (100 if disc else 0)
    return {"static": static_bg(pic), "mask": fade_mask(1060, 0.22), "pic": card(pic, size), "pic_c": (cx, SQ_Y + SQ // 2),
            "enter": "slide", "layers": L, "disc": disc}


def cta_scene(cta, pic):
    L = Layers()
    L.add(logo)
    tmp = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    f, lines = fit_text(tmp, cta["main"].upper(), [128, 112, 100, 88], TEXT_W + 60, 4)
    y = 620
    for i, ln in enumerate(lines):
        L.text((X, y), ln, f, WHITE, 0.05 + 0.1 * i)
        y += int(f.size * 1.08)
    y += 40
    L.add(lambda d, y=y: d.rectangle([X, y, X + 220, y + 12], fill=RED), 0.35)
    y += 54
    for ln in wrap(tmp, cta.get("sub", ""), bold(42), TEXT_W)[:3]:
        L.text((X, y), ln, bold(42), GREY, 0.45)
        y += 56
    y += 30
    # the red line: "Full list → livelouder.com.au" on Reels, "Tap @livelouderau → link in bio" on Stories
    for ln in wrap(tmp, cta.get("site") or "livelouder.com.au", bold(48), W - 2 * X)[:2]:
        L.text((X, y), ln, bold(48), RED, 0.6)
        y += 62
    st = static_bg(pic)
    return {"static": Image.blend(st, DARK, 0.35), "mask": fade_mask(300, 0.50), "pic": None, "layers": L, "disc": None, "enter": None}


# ---------- "motion" style: full-screen footage, captions synced to the voice, the cover as a small sticker ----------

def sticker(pic, size=400, angle=-5):
    """The cover or photo as a small tilted card (RGBA)."""
    return card(pic, size, 16).rotate(angle, resample=Image.BICUBIC, expand=True)


def motion_hook_scene(hook, pics):
    """Opening (also the cover frame, so complete from frame 0): footage, a fan of up to 3 covers, big headline."""
    comp = None
    if pics:
        n = min(3, len(pics))
        st = [sticker(p, 330, a) for p, a in zip(pics[:n], (-8, 3, 9)[:n] if n == 3 else (-6, 6)[:n] if n == 2 else (-4,))]
        w = sum(x.size[0] for x in st) - 120 * (n - 1)
        h = max(x.size[1] for x in st)
        comp = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        x = 0
        for im in st:
            comp.alpha_composite(im, (x, (h - im.size[1]) // 2))
            x += im.size[0] - 120
    L = Layers()
    L.add(logo)
    tmp = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    f, lines = fit_text(tmp, hook["big"].upper(), [150, 132, 116, 100, 88], TEXT_W + 60, 3)
    y = 1060
    L.add(lambda d, y=y: pill(d, X, y, hook.get("kicker", "Live Louder")))
    y += 54 + 26
    for ln in lines:
        L.text((X, y), ln, f, WHITE)
        y += int(f.size * 1.06)
    y += 30
    for ln in (wrap(tmp, hook.get("sub", ""), bold(50), TEXT_W)[:2] if hook.get("sub") else []):
        L.text((X, y), ln, bold(50), PINK)
        y += 64
    return {"static": static_bg(pics[0] if pics else None, RED), "mask": fade_mask(900, 0.12), "pic": comp,
            "pic_c": (W // 2, 560), "enter": None, "layers": L, "disc": None, "punch": False}


def motion_item_scene(sc, pic):
    """One artist or record: its own full-screen clip (punched in on the cut), the cover popping in as a sticker,
    and big captions in the middle, a few words at a time, in time with the voice (added in make_reel)."""
    L = Layers()
    L.add(logo)
    if sc.get("label"):
        L.add(lambda d: pill(d, X, 1010, sc["label"]), 0.1)
    return {"static": static_bg(pic), "mask": fade_mask(1100, 0.10), "pic": sticker(pic), "pic_c": (X + 250, 560),
            "enter": "pop", "layers": L, "disc": None, "punch": True, "captions": []}


def caption_image(text):
    """Big white caption with a black outline, centred (RGBA)."""
    tmp = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    f, lines = fit_text(tmp, text.upper(), [128, 112, 100, 88, 76], W - 2 * X - 40, 2)
    lh = int(f.size * 1.08)
    im = Image.new("RGBA", (W, lh * len(lines) + 40), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    for i, ln in enumerate(lines):
        tw = d.textlength(ln, font=f)
        d.text(((W - tw) / 2, 10 + i * lh), ln, font=f, fill=WHITE, stroke_width=9, stroke_fill=(10, 10, 10))
    return im.crop(im.getbbox() or (0, 0, 1, 1))


def caption_chunks(text, start, span):
    """Split a line into 2-3 word captions, timed across the voice (longer words get longer)."""
    words = text.replace(".", ". ").split()
    chunks, cur = [], []
    for w in words:
        cur.append(w)
        if len(cur) >= 3 or w.endswith((".", ",", "?", "!")) or sum(len(x) for x in cur) > 16:
            chunks.append(" ".join(cur)); cur = []
    if cur:
        chunks.append(" ".join(cur))
    chunks = [c.strip(" .,") for c in chunks if c.strip(" .,")]
    total = sum(len(c) + 3 for c in chunks) or 1
    out, t = [], start
    for c in chunks:
        dt_ = span * (len(c) + 3) / total
        out.append((t, t + dt_, caption_image(c)))
        t += dt_
    return out


def ease_back(t):
    t = min(1.0, max(0.0, t)) - 1
    return 1 + 2.7 * t ** 3 + 1.7 * t ** 2


def ease(t):
    return 1 - (1 - min(1.0, max(0.0, t))) ** 3


class Clip:
    """Frames of a stock clip, scaled and cropped to 9:16, read one at a time from ffmpeg (loops if too short)."""

    def __init__(self, path, dur, start=0.4):
        vf = (f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},fps={FPS},"
              "eq=saturation=0.85:contrast=1.05")
        cmd = ["ffmpeg", "-loglevel", "error", "-stream_loop", "-1", "-ss", f"{start:.2f}", "-i", path,
               "-t", f"{dur + 0.5:.3f}", "-vf", vf, "-an", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
        self.proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        self.last = None

    def frame(self):
        buf = self.proc.stdout.read(W * H * 3)
        if len(buf) == W * H * 3:
            self.last = Image.frombytes("RGB", (W, H), buf)
        return self.last.copy() if self.last is not None else None

    def close(self):
        try:
            self.proc.stdout.close()
            self.proc.kill()
        except Exception:
            pass


def render_frame(sc, t, dur, bg=None):
    """t: seconds into the scene. bg: this frame of the stock footage, if the scene has any."""
    p = t / dur
    if bg is None:
        # no footage: the blurred photo drifts slowly, so the background still moves
        st = sc["static"]
        k = 1.0 + 0.06 * p
        bw, bh = int(W * k), int(H * k)
        bg = st.resize((bw, bh), Image.BILINEAR).crop(((bw - W) // 2, (bh - H) // 2, (bw - W) // 2 + W, (bh - H) // 2 + H))
    if sc.get("punch") and t < 0.25:  # quick zoom-punch on the cut
        k = 1.08 - 0.08 * ease(t / 0.25)
        bw, bh = int(W * k), int(H * k)
        bg = bg.resize((bw, bh), Image.BILINEAR).crop(((bw - W) // 2, (bh - H) // 2, (bw - W) // 2 + W, (bh - H) // 2 + H))
    frame = bg
    frame.paste(DARK, (0, 0), sc["mask"])
    cx, cy = sc.get("pic_c", (W // 2, 0))
    slide = 0
    if sc.get("enter") == "slide":
        slide = int(W * 0.75 * (1 - ease(t / 0.35)))
    if sc.get("disc"):
        rec, shine = sc["disc"]
        out = ease((t - 0.3) / 0.6)                       # slides out of the sleeve after the card lands
        dx = int(300 * out)
        spun = rec.rotate(-200 * t, resample=Image.BICUBIC)  # about 33 rpm
        d = rec.size[0]
        x, y = cx + dx - d // 2 + slide, cy - d // 2
        frame.paste(spun, (x, y), spun)
        frame.paste(shine, (x, y), shine)
    if sc.get("pic") is not None:
        pic = sc["pic"]
        k = 1.0 + 0.04 * p                                   # slow push-in
        if sc.get("enter") == "slide":
            k *= 0.92 + 0.08 * ease(t / 0.35)
        elif sc.get("enter") == "pop":
            k *= max(0.05, ease_back((t - 0.12) / 0.35))
        w, h = int(pic.size[0] * k), int(pic.size[1] * k)
        im = pic.resize((w, h), Image.BILINEAR)
        frame.paste(im, (cx - w // 2 + slide, cy - h // 2), im)
    sc["layers"].paste_onto(frame, t)
    for t0, t1, cap in sc.get("captions", []):
        if t0 <= t < t1:
            k = 0.86 + 0.14 * ease((t - t0) / 0.12)
            w, h = int(cap.size[0] * k), int(cap.size[1] * k)
            im = cap.resize((w, h), Image.BILINEAR) if k < 1 else cap
            frame.paste(im, ((W - w) // 2, 1250 - h // 2), im)
    return frame


def pick_track(day, mood=None):
    """Today's backing track. With the AI library (ai_music.py), only tracks for the day's mood: rock on gig days,
    soul, psych and the like on record days."""
    tracks = json.loads((MUSIC / "music.json").read_text())
    fit = [t for t in tracks if t.get("mood") == mood] if mood else []
    tracks = fit or tracks
    return tracks[day.toordinal() % len(tracks)]


def vo_lines(reel, n_items):
    """What the voice says over each scene: the hook, each item's name, then the call to action."""
    import re as _re
    clean = lambda t: _re.sub(r"\s*→\s*", ", ", _re.sub(r"\s+", " ", (t or "").replace("#", "Number ").replace(" · ", ", ").replace("//", " ").replace("/", " "))).strip(" .,")
    join = lambda a, b: a + ("" if a.endswith(("?", "!")) else ".") + " " + b if a and b else (a or b)
    lines = [join(clean(reel["hook"].get("big", "")), clean(reel["hook"].get("sub", "")))]
    for sc in reel["scenes"][:n_items]:
        lab, title, line = clean(sc.get("label")), clean(sc.get("title")), clean(sc.get("line"))
        bits = [lab] if lab.startswith(("Number", "Comment")) else []
        bits.append(title)
        if line and len(line) <= 30:
            bits.append(line)
        lines.append(". ".join(b for b in bits if b))
    cta = reel["cta"]
    lines.append(join(clean(cta.get("main")), clean(cta.get("site") or "livelouder.com.au")))
    return lines


def make_voice(lines):
    """One WAV per line (Google's text-to-speech, see ai_media.py), or None if there's no key or it fails.
    Cached in /tmp so the Story version (same lines) doesn't pay twice."""
    import hashlib, os, wave
    if not os.environ.get("GEMINI_API_KEY"):
        return None
    try:
        from ai_media import speak, say_url
        out = []
        for ln in lines:
            ln = say_url(ln)
            p = Path("/tmp") / f"vo-{hashlib.md5(ln.encode()).hexdigest()[:12]}.wav"
            if not p.exists():
                p.write_bytes(speak(ln))
            with wave.open(str(p)) as w:
                out.append((str(p), w.getnframes() / w.getframerate()))
        return out
    except Exception as e:
        print(f"No voiceover ({e}); music only")
        return None


def make_reel(reel, out_path, day=None, clips=None):
    """Render the storyboard to out_path (MP4). Returns the length in seconds.
    clips: stock footage paths to use; if None, fetched by footage.py (needs PIXABAY_API_KEY), else blurred photos."""
    day = day or date.today()
    track = pick_track(day, reel.get("footage"))
    beat = 60 / track["bpm"]
    beats = lambda secs: max(2, round(secs / beat)) * beat  # every cut lands on a beat

    beats_up = lambda secs: max(2, -(-secs // beat)) * beat  # rounded up to whole beats

    motion = reel.get("style") == "motion"
    hook_pics = [p for p in (fetch(u) for u in reel["hook"].get("photos", [])) if p]
    scenes = [((motion_hook_scene if motion else hook_scene)(reel["hook"], hook_pics), beats(3.0))]
    first, used = None, []
    for sc in reel["scenes"]:
        pic = fetch(sc["photo"])
        if pic is None:
            continue
        first = first or pic
        used.append(sc)
        scenes.append(((motion_item_scene if motion else item_scene)(sc, pic), beats(1.8 if motion else 2.2)))
    need = reel.get("min", 3)
    if len(scenes) < need + 1:
        raise RuntimeError(f"fewer than {need} pictures loaded, not enough for a Reel")
    scenes.append((cta_scene(reel["cta"], hook_pics[0] if hook_pics else first), beats(3.0)))

    # Voiceover: each scene lasts at least as long as its line (plus a breath), still cut on the beat
    lines = vo_lines(dict(reel, scenes=used), len(used))
    voice = make_voice(lines) if reel.get("voice", True) else None
    if voice and len(voice) == len(scenes):
        scenes = [(sc, max(dur, beats_up(v[1] + 0.45))) for (sc, dur), v in zip(scenes, voice)]
    else:
        voice = None
    if motion:  # captions on the item scenes: in time with the voice, or just the name if there's no voice
        for i, (sc, dur) in enumerate(scenes):
            if "captions" in sc:
                if voice:
                    caps = caption_chunks(lines[i], 0.15, voice[i][1])
                    if caps:  # the last caption stays up until the cut
                        caps[-1] = (caps[-1][0], dur, caps[-1][2])
                    sc["captions"] = caps
                else:
                    u = used[i - 1]
                    sc["captions"] = caption_chunks(u.get("title", ""), 0.2, dur * 0.5) + caption_chunks(u.get("line", ""), 0.2 + dur * 0.5, dur * 0.45)
    total = sum(d for _, d in scenes)

    if clips is None:
        try:
            from footage import get_clips
            clips = get_clips(reel.get("footage", "gig"), len(scenes), day, ai_max=4 if motion else 2)
        except Exception as e:
            print(f"No stock footage ({e}); using the photos as the background")
            clips = []
    # every scene gets footage if there's enough; with fewer clips, the hook and the end card come first
    order = [0, len(scenes) - 1] + list(range(1, len(scenes) - 1))
    assign = {}
    for i, idx in enumerate(order):
        if clips:
            assign[idx] = clips[i % len(clips)]

    music = MUSIC / track["file"]
    inputs = ["-stream_loop", "-1", "-i", str(music)]  # loops if a voiced Reel runs past the track
    graph_ = f"[1:a]atrim=0:{total:.3f},afade=t=out:st={max(0, total - 1.2):.3f}:d=1.2[m]"
    if voice:
        # each line starts just after its scene starts; the music dips under the voice
        t, vo = 0.0, []
        for i, ((_, dur), (path, _)) in enumerate(zip(scenes, voice)):
            inputs += ["-i", path]
            ms = int((t + 0.15) * 1000)
            graph_ += f";[{i + 2}:a]aresample=48000,adelay={ms}|{ms},volume=1.7[v{i}]"
            vo.append(f"[v{i}]")
            t += dur
        graph_ += (f";{''.join(vo)}amix=inputs={len(vo)}:normalize=0,apad=whole_dur={total:.3f},asplit[vs][vm]"
                   ";[m][vs]sidechaincompress=threshold=0.02:ratio=8:attack=15:release=400[md]"
                   ";[md][vm]amix=inputs=2:normalize=0:duration=first,alimiter=limit=0.95[a]")
    else:
        graph_ = graph_.replace("[m]", "[a]")
    cmd = ["ffmpeg", "-y", "-loglevel", "error",
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", *inputs,
           "-filter_complex", graph_,
           "-map", "0:v", "-map", "[a]",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", "-profile:v", "high",
           "-c:a", "aac", "-b:a", "128k", "-ar", "48000", "-movflags", "+faststart", "-t", f"{total:.3f}", str(out_path)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for i, (sc, dur) in enumerate(scenes):
        clip = Clip(assign[i], dur) if i in assign else None
        for f in range(int(round(dur * FPS))):
            bg = clip.frame() if clip else None
            proc.stdin.write(render_frame(sc, f / FPS, dur, bg).tobytes())
        if clip:
            clip.close()
    proc.stdin.close()
    if proc.wait() != 0:
        raise RuntimeError("ffmpeg couldn't make the video")
    return total


def deezer_cover(artist, title):
    """An album cover from Deezer's public search ("" if not found): right artist, title starting the same."""
    norm = lambda x: "".join(c for c in x.lower() if c.isalnum())
    try:
        q = urllib.parse.quote(f"{artist} {title}")
        with urllib.request.urlopen(f"https://api.deezer.com/search/album?q={q}&limit=25", timeout=20) as r:
            for h in json.load(r).get("data") or []:
                if norm(h["artist"]["name"]) == norm(artist) and norm(h["title"]).startswith(norm(title)[:6]):
                    return h.get("cover_xl", "")
    except Exception:
        pass
    return ""


def _deezer(kind, q):
    try:
        with urllib.request.urlopen(f"https://api.deezer.com/search/{kind}?q={urllib.parse.quote(q)}&limit=25", timeout=20) as r:
            return json.load(r).get("data") or []
    except Exception:
        return []


def deezer_track_cover(artist, title):
    """The cover of the album a song is on ("" if not found): for "rank these songs" posts."""
    norm = lambda x: "".join(c for c in x.lower() if c.isalnum())
    for h in _deezer("track", f"{artist} {title}"):
        if norm(h["artist"]["name"]) == norm(artist) and norm(h["title"]).startswith(norm(title)[:6]):
            return (h.get("album") or {}).get("cover_xl", "")
    return ""


def deezer_artist_picture(artist):
    """The artist's photo on Deezer ("" if not found, or if it's Deezer's blank placeholder)."""
    norm = lambda x: "".join(c for c in x.lower() if c.isalnum())
    for h in _deezer("artist", artist):
        if norm(h.get("name", "")) == norm(artist):
            u = h.get("picture_xl", "")
            return "" if not u or "/artist//" in u else u
    return ""


def resolve_pictures(reel):
    """Fill in scenes that came without a picture (they carry "find": [artist, title]): the album cover,
    else the album the song is on, else the artist's photo. Scenes still without a picture are dropped.
    Returns how many scenes have a picture. Lets list posts (hot takes, rank these, if you love X) go out
    as Reels instead of carousels (Mick, 20 Dec 2026: Reels do far better)."""
    for sc in reel.get("scenes", []):
        f = sc.pop("find", None) or sc.pop("deezer", None)
        if sc.get("photo") or not f:
            continue
        artist, title = (list(f) + [""])[:2]
        sc["photo"] = ((deezer_cover(artist, title) or deezer_track_cover(artist, title)) if title else "") \
            or deezer_artist_picture(artist)
    reel["scenes"] = [sc for sc in reel.get("scenes", []) if sc.get("photo")]
    hook = reel.setdefault("hook", {})
    hook["photos"] = [u for u in hook.get("photos", []) if u] or [sc["photo"] for sc in reel["scenes"]][:4]
    return len(reel["scenes"])


def sample_storyboard():
    """Albums turning 30 in 2026, with covers from Deezer's public search (for a preview only)."""
    albums = [("Weezer", "Pinkerton"), ("Beck", "Odelay"), ("Powderfinger", "Double Allergic"),
              ("Fugees", "The Score"), ("Tool", "Aenima"), ("Nick Cave & The Bad Seeds", "Murder Ballads")]
    scenes = []
    norm = lambda x: "".join(c for c in x.lower() if c.isalnum())
    for artist, title in albums:
        hit = {}
        try:
            q = urllib.parse.quote(f"{artist} {title}")
            with urllib.request.urlopen(f"https://api.deezer.com/search/album?q={q}&limit=25", timeout=20) as r:
                for h in json.load(r).get("data") or []:
                    # only accept the right artist and an album title that starts with the one asked for
                    if norm(h["artist"]["name"]) == norm(artist) and norm(h["title"]).startswith(norm(title)[:6]):
                        hit = h
                        break
        except Exception:
            pass
        scenes.append((hit.get("cover_xl", ""), "1996", title, artist))
    photos = [s[0] for s in scenes]
    return {"hook": {"kicker": "Turning 30", "big": "These albums turn 30 in 2026", "sub": "Feel old yet?", "photos": photos[:4]},
            "scenes": [{"photo": u, "label": lab, "title": t, "line": ln, "disc": True} for u, lab, t, ln in scenes if u],
            "footage": "vinyl", "style": os.environ.get("REEL_STYLE", "motion"),
            "cta": {"main": "Which one still lives on your turntable?",
                    "sub": "Follow @livelouderau for every gig, tour and record worth knowing about."}}


if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "--sample":
        secs = make_reel(sample_storyboard(), sys.argv[2], date(2026, 12, 5))
    elif len(sys.argv) >= 3:
        post = json.loads(Path(sys.argv[1]).read_text())
        secs = make_reel(post["reel"], sys.argv[2], date.fromisoformat(post["date"]))
    else:
        sys.exit(__doc__)
    print(f"made {sys.argv[-1]} ({secs:.1f}s)")
