"""Turn today's post into a 9:16 Reel (1080x1920 MP4 with music).

The 7am build writes a storyboard into today.json ("reel": hook, scenes, cta) on photo-led days.
post.py calls make_reel() just before posting. Needs Pillow and ffmpeg.

    python3 scripts/social/reel.py --sample out.mp4   # a sample Reel (albums turning 30) to look at
    python3 scripts/social/reel.py today.json out.mp4 # the Reel for a given post

Layout keeps text out of the areas Instagram covers (top bar, caption and buttons at the bottom,
icons on the right), and cuts on the beat of the backing track.
"""
import io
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


def bottom_fade(im, start=1050):
    """Darken the lower part so the text always reads, whatever the picture."""
    g = Image.new("L", (1, H))
    for y in range(H):
        g.putpixel((0, y), int(235 * min(1.0, max(0.0, (y - start) / 380)) ** 1.1))
    im.paste(Image.new("RGB", (W, H), (6, 6, 6)), (0, 0), g.resize((W, H)))


# ---------- scenes: each gives a static background, a picture layer that zooms, and a text layer ----------

def hook_scene(hook, pics):
    """Opening frame (also the Reel's cover): collage of up to 4 pictures, headline underneath."""
    bg = blurred_bg(pics[0]) if pics else Image.new("RGB", (W, H), RED)
    n = len(pics)
    if n >= 4:
        s, g = 410, 20
        comp = Image.new("RGBA", (2 * s + g, 2 * s + g), (0, 0, 0, 0))
        for i, p in enumerate(pics[:4]):
            comp.paste(ImageOps.fit(p, (s, s), Image.LANCZOS), ((i % 2) * (s + g), (i // 2) * (s + g)))
    elif n >= 2:
        s, g = 410, 20
        comp = Image.new("RGBA", (2 * s + g, s), (0, 0, 0, 0))
        for i, p in enumerate(pics[:2]):
            comp.paste(ImageOps.fit(p, (s, s), Image.LANCZOS), (i * (s + g), 0))
    elif n == 1:
        comp = ImageOps.fit(pics[0], (SQ, SQ), Image.LANCZOS).convert("RGBA")
    else:
        comp = None
    bottom_fade(bg, 1000)
    txt = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(txt)
    logo(d)
    f, lines = fit_text(d, hook["big"].upper(), [124, 110, 98, 88, 78], TEXT_W + 60, 3)
    lh = int(f.size * 1.08)
    sub = wrap(d, hook.get("sub", ""), bold(46), TEXT_W)[:2] if hook.get("sub") else []
    y = 1180
    y = pill(d, X, y, hook.get("kicker", "Live Louder")) + 26
    for ln in lines:
        d.text((X, y), ln, font=f, fill=WHITE)
        y += lh
    y += 36
    for ln in sub:
        d.text((X, y), ln, font=bold(46), fill=PINK)
        y += 60
    return {"bg": bg, "pic": comp, "pic_y": 290 if comp is not None and comp.size[1] > 500 else 520, "txt": txt, "animate_text": False}


def item_scene(sc, pic):
    bg = blurred_bg(pic)
    bottom_fade(bg, 1080)
    comp = ImageOps.fit(pic, (SQ, SQ), Image.LANCZOS).convert("RGBA")
    txt = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(txt)
    logo(d)
    y = SQ_Y + SQ + 44
    if sc.get("label"):
        y = pill(d, X, y, sc["label"]) + 22
    f, lines = fit_text(d, sc["title"].upper(), [100, 88, 78, 68, 60], TEXT_W + 60, 2)
    for ln in lines:
        d.text((X, y), ln, font=f, fill=WHITE)
        y += int(f.size * 1.08)
    y += 34
    for ln in wrap(d, sc.get("line", ""), bold(44), TEXT_W)[:1]:
        d.text((X, y), ln, font=bold(44), fill=PINK)
    return {"bg": bg, "pic": comp, "pic_y": SQ_Y, "txt": txt, "animate_text": True}


def cta_scene(cta, pic):
    bg = blurred_bg(pic) if pic else Image.new("RGB", (W, H), INK)
    bg = Image.blend(bg, Image.new("RGB", (W, H), (8, 8, 8)), 0.35)
    txt = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(txt)
    logo(d)
    f, lines = fit_text(d, cta["main"].upper(), [128, 112, 100, 88], TEXT_W + 60, 4)
    y = 620
    for ln in lines:
        d.text((X, y), ln, font=f, fill=WHITE)
        y += int(f.size * 1.08)
    y += 40
    d.rectangle([X, y, X + 220, y + 12], fill=RED)
    y += 54
    for ln in wrap(d, cta.get("sub", ""), bold(42), TEXT_W)[:3]:
        d.text((X, y), ln, font=bold(42), fill=GREY)
        y += 56
    y += 30
    # the red line: "Full list → livelouder.com.au" on Reels, "Tap @livelouderau → link in bio" on Stories
    for ln in wrap(d, cta.get("site") or "livelouder.com.au", bold(48), W - 2 * X)[:2]:
        d.text((X, y), ln, font=bold(48), fill=RED)
        y += 62
    return {"bg": bg, "pic": None, "txt": txt, "animate_text": True}


def ease(t):
    return 1 - (1 - min(1.0, max(0.0, t))) ** 3


def render_frame(sc, t, dur):
    """t: seconds into the scene."""
    frame = sc["bg"].copy()
    p = t / dur
    if sc.get("pic") is not None:
        pic = sc["pic"]
        # pop in (first 0.25s) then a slow push-in for the rest of the scene
        k = (0.94 + 0.06 * ease(t / 0.25)) if sc["animate_text"] else 1.0
        k *= 1.0 + 0.05 * p
        w, h = int(pic.size[0] * k), int(pic.size[1] * k)
        im = pic.resize((w, h), Image.BILINEAR)
        cy = sc["pic_y"] + pic.size[1] // 2
        frame.paste(im, ((W - w) // 2, cy - h // 2), im)
    txt = sc["txt"]
    if sc["animate_text"] and t < 0.4:
        a = ease(t / 0.4)
        layer = txt.copy()
        layer.putalpha(layer.getchannel("A").point(lambda v: int(v * a)))
        shift = int(40 * (1 - a))
        frame.paste(layer, (0, shift), layer)
    else:
        frame.paste(txt, (0, 0), txt)
    return frame


def pick_track(day):
    tracks = json.loads((MUSIC / "music.json").read_text())
    return tracks[day.toordinal() % len(tracks)]


def make_reel(reel, out_path, day=None):
    """Render the storyboard to out_path (MP4). Returns the length in seconds."""
    day = day or date.today()
    track = pick_track(day)
    beat = 60 / track["bpm"]
    beats = lambda secs: max(2, round(secs / beat)) * beat  # every cut lands on a beat

    hook_pics = [p for p in (fetch(u) for u in reel["hook"].get("photos", [])) if p]
    scenes = [(hook_scene(reel["hook"], hook_pics), beats(3.0))]
    first = None
    for sc in reel["scenes"]:
        pic = fetch(sc["photo"])
        if pic is None:
            continue
        first = first or pic
        scenes.append((item_scene(sc, pic), beats(1.9)))
    need = reel.get("min", 3)
    if len(scenes) < need + 1:
        raise RuntimeError(f"fewer than {need} pictures loaded, not enough for a Reel")
    scenes.append((cta_scene(reel["cta"], hook_pics[0] if hook_pics else first), beats(3.0)))
    total = sum(d for _, d in scenes)

    music = MUSIC / track["file"]
    cmd = ["ffmpeg", "-y", "-loglevel", "error",
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
           "-i", str(music),
           "-filter_complex", f"[1:a]atrim=0:{total:.3f},afade=t=out:st={max(0, total - 1.2):.3f}:d=1.2[a]",
           "-map", "0:v", "-map", "[a]",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", "-profile:v", "high",
           "-c:a", "aac", "-b:a", "128k", "-ar", "48000", "-movflags", "+faststart", "-t", f"{total:.3f}", str(out_path)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for sc, dur in scenes:
        for i in range(int(round(dur * FPS))):
            proc.stdin.write(render_frame(sc, i / FPS, dur).tobytes())
    proc.stdin.close()
    if proc.wait() != 0:
        raise RuntimeError("ffmpeg couldn't make the video")
    return total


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
            "scenes": [{"photo": u, "label": lab, "title": t, "line": ln} for u, lab, t, ln in scenes if u],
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
