"""Daily social posts for Instagram, Facebook (and TikTok by hand).

Every build makes today's post: branded 1080x1350 images in site/social/ plus a caption,
listed in site/social/today.json. scripts/social/post.py (GitHub Action "Social post") publishes it.
site/social/index.html shows today's post with a copy-caption button for TikTok.

Built for what grows an Instagram account: shares/sends, saves and comments.
Every post opens with a hook slide, asks a question, and ends with a "send this
to a mate" or "save this" slide.

Every day with enough pictures also gets a Reel storyboard in today.json ("format": "reel"):
the posting job turns it into a 9:16 video with music and posts that instead of the carousel.

Rotation (Sydney day of week), unless data/social_queue.json has a post for today:
  Mon  Tours that just dropped ("which one are you buying?")
  Tue  Tickets on sale this week ("save this")
  Wed  This or that? (two albums from touring artists, comment 1 or 2; linked from Thursday's email)
  Thu  This weekend in your city ("send to your gig crew")
  Fri  Mick's picks
  Sat  Albums turning 30/25/20 this year (nostalgia), or new on vinyl
  Sun  Most wanted records / story of the week
"""
import io, json, hashlib, colorsys, datetime as dt, urllib.request
from pathlib import Path

try:
    from PIL import Image, ImageDraw, ImageFont, ImageOps
except ImportError:  # Pillow missing: skip social images, the site still builds
    Image = None

W, H = 1080, 1350
INK, RED, PAPER, GREY, WHITE = (20, 20, 20), (226, 57, 31), (246, 245, 242), (160, 160, 160), (255, 255, 255)
FONTS = Path(__file__).parent / "fonts"
TAGS = "#livemusic #gigs #australianmusic #concerts #vinyl"
# The end card's small print: send people to the site (Dec 2026: Reels got views but almost no site visits).
SITE_SUB = "Every gig near you, from arenas to country pubs, free at livelouder.com.au. Link in bio."
# A line for captions that don't already point at the site, by post kind (Instagram captions can't link, so: "link in bio").
SITE_LINE = {"picks": "Both picks, plus every gig near you: livelouder.com.au/picks (link in bio).",
             "nostalgia": "See who's touring and what's out on vinyl at livelouder.com.au (link in bio).",
             "gig-of-the-week": "Tickets, plus every other gig near you, at livelouder.com.au (link in bio)."}
SITE_LINE_DEFAULT = "Every gig in Australia, near you: livelouder.com.au (link in bio)."
# Why go to Live Louder (Dec 2026: Mick wants the posts to sell the site, not just list gigs and albums).
# One a day, in rotation: (caption line, short line for the Reel/Story end card).
WHY = [
    ("Why Live Louder? We list every gig we can find in Australia, from arenas to country pubs and small rooms, "
     "so you can see what's on near you, not just in the capital cities.",
     "Every gig near you, from arenas to country pubs. Free."),
    ("On Live Louder you can follow your favourite artists and get an email the moment they announce an Australian tour. Free.",
     "Follow your artists. Hear the moment they tour. Free."),
    ("Make a free Live Louder account to save the gigs you're going to, see what your mates are going to, "
     "and keep your record collection and wantlist in one place.",
     "Save your gigs, follow your mates, track your records. Free."),
    ("Every Thursday the Live Louder Weekly sends your city's gigs, the week's on-sales and Mick's picks. "
     "Sign up free at livelouder.com.au/weekly.",
     "Your city's gigs in your inbox every Thursday. Free."),
    ("Live Louder is an independent Australian site for people into live music and records: "
     "tours, small gigs, new vinyl and the stories behind them, all in one place.",
     "Gigs and records in one place. Independent and Australian."),
]
# The red line at the end of each Reel, so people go and look the full list up on the site.
FULL_LIST = {"just-announced": "All the dates → livelouder.com.au", "on-sale": "Full on-sale list → livelouder.com.au",
             "this-weekend": "Every gig in your city → livelouder.com.au", "vinyl": "Full list → livelouder.com.au",
             "most-wanted": "Full list → livelouder.com.au", "nostalgia": "Who's touring → livelouder.com.au",
             "picks": "Both picks → livelouder.com.au", "this-or-that": "Both are touring → livelouder.com.au"}
FULL_LIST_DEFAULT = "Full list → livelouder.com.au"
# Each Reel also goes up as an Instagram and Facebook Story, with this end card instead (Stories made through
# the API can't carry a link sticker, so it points to the link in the bio).
STORY_MAIN = {"just-announced": "All the dates are on Live Louder", "on-sale": "The full list is on Live Louder",
              "this-weekend": "Every gig in your city is on Live Louder", "picks": "Both picks are on Live Louder",
              "this-or-that": "Vote on our last post, then see who's touring"}
STORY_MAIN_DEFAULT = "The full list is on Live Louder"
STORY_SITE = "Tap @livelouderau → link in bio"
RECORD_KINDS = {"vinyl", "most-wanted", "nostalgia", "this-or-that"}


def _f(name, size):
    return ImageFont.truetype(str(FONTS / name), size)


def head(size): return _f("Anton-Regular.ttf", size)
def bold(size): return _f("Inter-Bold.otf", size)
def reg(size): return _f("Inter-Regular.otf", size)


def _hue(s):
    return int(hashlib.md5(s.encode()).hexdigest()[:4], 16) % 360


def _rgb(h, s, l):
    r, g, b = colorsys.hls_to_rgb(h / 360, l, s)
    return int(r * 255), int(g * 255), int(b * 255)


_cache = {}
def _fetch(url):
    if not url:
        return None
    if url in _cache:
        return _cache[url]
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "LiveLouder/1.0 +https://livelouder.com.au"})
        with urllib.request.urlopen(req, timeout=15) as r:
            im = Image.open(io.BytesIO(r.read())).convert("RGB")
    except Exception:
        im = None
    _cache[url] = im
    return im


def _placeholder(name, w, h):
    hu = _hue(name)
    im = Image.new("RGB", (w, h), _rgb(hu, .55, .35))
    d = ImageDraw.Draw(im)
    for i in range(0, w + h, 36):  # grooves
        d.line([(i, h), (i + h // 2, 0)], fill=_rgb(hu, .55, .30), width=8)
    initials = "".join(x[0] for x in name.split()[:2]).upper() or "LL"
    f = head(int(min(w, h) * .38))
    tw = d.textlength(initials, font=f)
    d.text(((w - tw) / 2, h * .28), initials, font=f, fill=WHITE)
    return im


def _pic(url, name, w, h):
    im = _fetch(url)
    return ImageOps.fit(im, (w, h), method=Image.LANCZOS) if im else _placeholder(name, w, h)


def _wrap(d, text, font, width):
    words, lines, cur = text.split(), [], ""
    for wd in words:
        t = (cur + " " + wd).strip()
        if d.textlength(t, font=font) <= width:
            cur = t
        else:
            if cur:
                lines.append(cur)
            cur = wd
    if cur:
        lines.append(cur)
    return lines


def _fit(d, text, sizes, width, max_lines, fn=head):
    """Largest font size that fits the text in max_lines."""
    for s in sizes:
        f = fn(s)
        lines = _wrap(d, text, f, width)
        if len(lines) <= max_lines:
            return f, lines
    f = fn(sizes[-1])
    return f, _wrap(d, text, f, width)[:max_lines]


def _frame(kicker, page=None):
    im = Image.new("RGB", (W, H), INK)
    d = ImageDraw.Draw(im)
    for x in range(0, W, 90):
        d.line([(x, 0), (x, H)], fill=(26, 26, 26), width=2)
    d.rectangle([0, 0, W, 120], fill=(14, 14, 14))
    d.text((60, 34), "LIVE", font=head(52), fill=WHITE)
    d.text((60 + d.textlength("LIVE ", font=head(52)), 34), "LOUDER", font=head(52), fill=RED)
    kw = d.textlength(kicker.upper(), font=bold(26))
    d.text((W - 60 - kw, 50), kicker.upper(), font=bold(26), fill=GREY)
    d.rectangle([0, 120, W, 128], fill=RED)
    d.rectangle([0, H - 96, W, H], fill=(14, 14, 14))
    d.text((60, H - 66), "livelouder.com.au", font=bold(30), fill=WHITE)
    if page:
        pw = d.textlength(page, font=bold(28))
        d.text((W - 60 - pw, H - 64), page, font=bold(28), fill=GREY)
    return im, d


def _label(d, x, y, text, fill=RED):
    f = bold(26)
    tw = d.textlength(text.upper(), font=f)
    d.rounded_rectangle([x, y, x + tw + 32, y + 48], radius=6, fill=fill)
    d.text((x + 16, y + 9), text.upper(), font=f, fill=WHITE)
    return y + 48


def slide_cover(kicker, label, title, sub, photo_url="", photo_name="", page=None):
    im, d = _frame(kicker, page)
    top = 128
    if photo_url or photo_name:
        ph = _pic(photo_url, photo_name or title, W, 640)
        im.paste(ph, (0, top))
        grad = Image.new("L", (1, 640))
        for y in range(640):
            grad.putpixel((0, y), int(255 * max(0, (y - 380) / 260)))
        shade = Image.new("RGB", (W, 640), INK)
        im.paste(shade, (0, top), grad.resize((W, 640)))
        y = top + 600
    else:
        y = 300
    y = _label(d, 60, y, label) + 28
    f, lines = _fit(d, title.upper(), [130, 112, 96, 84, 72, 62], W - 120, 3)
    for ln in lines:
        d.text((60, y), ln, font=f, fill=WHITE)
        y += int(f.size * 1.08)
    y += 14
    for ln in _wrap(d, sub, bold(36), W - 120)[:4]:
        d.text((60, y), ln, font=bold(36), fill=(255, 179, 166))
        y += 48
    return im


def slide_list(kicker, title, rows, page=None):
    """rows: [(big, small, photo_url_or_None, name)]"""
    im, d = _frame(kicker, page)
    y = 170
    f, lines = _fit(d, title.upper(), [96, 84, 72], W - 120, 2)
    for ln in lines:
        d.text((60, y), ln, font=f, fill=WHITE)
        y += int(f.size * 1.12)
    y += 30
    rh = min(200, (H - 140 - y) // max(1, len(rows)))
    for big, small, url, name in rows:
        x = 60
        if url is not None:
            im.paste(_pic(url, name or big, rh - 24, rh - 24), (60, y))
            x = 60 + rh
        bf, bl = _fit(d, big.upper(), [56, 48, 42, 36], W - x - 60, 1)
        d.text((x, y + 4), bl[0], font=bf, fill=WHITE)
        for i, ln in enumerate(_wrap(d, small, reg(30), W - x - 60)[:2]):
            d.text((x, y + 8 + bf.size + 6 + i * 38), ln, font=reg(30), fill=(200, 200, 200))
        d.line([(60, y + rh - 8), (W - 60, y + rh - 8)], fill=(50, 50, 50), width=2)
        y += rh
    return im


def slide_text(kicker, label, title, body, page=None, photo_url="", photo_name=""):
    im, d = _frame(kicker, page)
    y = 180
    if photo_url or photo_name:
        im.paste(_pic(photo_url, photo_name or title, 360, 360), (60, y))
        y += 400
    y = _label(d, 60, y, label) + 26
    f, lines = _fit(d, title.upper(), [96, 84, 72, 62], W - 120, 3)
    for ln in lines:
        d.text((60, y), ln, font=f, fill=WHITE)
        y += int(f.size * 1.14)
    y += 30
    for ln in _wrap(d, body, reg(40), W - 120)[:9]:
        d.text((60, y), ln, font=reg(40), fill=PAPER)
        y += 56
    return im


def slide_end(cta):
    im, d = _frame("livelouder.com.au")
    f, lines = _fit(d, cta.upper(), [120, 100, 88], W - 120, 3)
    y = 460
    for ln in lines:
        d.text((60, y), ln, font=f, fill=WHITE)
        y += int(f.size * 1.08)
    y += 30
    d.text((60, y), "Link in bio  ·  livelouder.com.au", font=bold(40), fill=RED)
    y += 80
    for ln in _wrap(d, "Every gig, tour and festival in Australia, plus what's out on vinyl. Free weekly email every Thursday.", reg(36), W - 120):
        d.text((60, y), ln, font=reg(36), fill=(200, 200, 200))
        y += 50
    return im



def _collage(ims, w, h):
    """1 picture fills the space; 2 sit side by side; 3 = one big on top, two below; 4+ = a 2x2 grid."""
    out, g = Image.new("RGB", (w, h), INK), 6
    if len(ims) == 1:
        cells = [(0, 0, w, h)]
    elif len(ims) == 2:
        cells = [(0, 0, w // 2 - g // 2, h), (w // 2 + g // 2, 0, w, h)]
    elif len(ims) == 3:
        cells = [(0, 0, w, h // 2 - g // 2), (0, h // 2 + g // 2, w // 2 - g // 2, h), (w // 2 + g // 2, h // 2 + g // 2, w, h)]
    else:
        hw, hh = w // 2, h // 2
        cells = [(0, 0, hw - g // 2, hh - g // 2), (hw + g // 2, 0, w, hh - g // 2),
                 (0, hh + g // 2, hw - g // 2, h), (hw + g // 2, hh + g // 2, w, h)]
    for im, (x0, y0, x1, y1) in zip(ims, cells):
        # bias the crop towards the top so faces aren't cut off
        out.paste(ImageOps.fit(im, (x1 - x0, y1 - y0), method=Image.LANCZOS, centering=(0.5, 0.3)), (x0, y0))
    return out


def _photo_hook(im, d, pics, big, sub, kicker):
    """Full-bleed photo (or collage) with the question over a dark fade at the bottom."""
    top, bot = 128, H - 96
    area_h = bot - top
    im.paste(_collage(pics, W, area_h), (0, top))
    # dark fade: light at the top, near-black behind the text
    shade = Image.new("L", (1, area_h))
    for yy in range(area_h):
        t = yy / area_h
        shade.putpixel((0, yy), int(255 * (0.10 + 0.82 * max(0.0, (t - 0.30) / 0.70) ** 1.25)))
    im.paste(Image.new("RGB", (W, area_h), (8, 8, 8)), (0, top), shade.resize((W, area_h)))
    d = ImageDraw.Draw(im)
    f, lines = _fit(d, big.upper(), [132, 116, 100, 88, 76], W - 120, 3)
    sub_lines = _wrap(d, sub, bold(40), W - 120)[:2] if sub else []
    lh = int(f.size * 1.1)
    block = len(lines) * lh + (24 + len(sub_lines) * 54 if sub_lines else 0)
    y = bot - 70 - block
    # red tag above the headline, so the feed tile reads as Live Louder at a glance
    tag = kicker.upper()
    tw = d.textlength(tag, font=bold(28))
    d.rectangle([60, y - 74, 60 + tw + 36, y - 24], fill=RED)
    d.text((78, y - 66), tag, font=bold(28), fill=WHITE)
    for ln in lines:
        d.text((60, y), ln, font=f, fill=WHITE)
        y += lh
    if sub_lines:
        y += 24
        for ln in sub_lines:
            d.text((60, y), ln, font=bold(40), fill=(255, 179, 166))
            y += 54
    sw = "SWIPE →"
    d.text((W - 60 - d.textlength(sw, font=bold(30)), top + 30), sw, font=bold(30), fill=WHITE)
    return im


def slide_hook(kicker, big, sub="", photo_url="", photo_name="", red=True, page=None):
    """Bold opening slide. The text is the hook, so it's huge and short.
    photo_url can be one URL or a list of them. If any picture loads, the slide is a full-bleed
    photo (or a collage of up to 4) with the question over it; otherwise it falls back to plain red."""
    im, d = _frame(kicker, page)
    urls = [u for u in (photo_url if isinstance(photo_url, (list, tuple)) else [photo_url]) if u]
    pics = [p for p in (_fetch(u) for u in dict.fromkeys(urls)) if p][:4]
    if not pics:  # no photo: one of our AI background pictures (scripts/social/ai_media.py), picked by the headline
        bgs = sorted((Path(__file__).parent / "social_bg").glob("bg-*.jpg"))
        if bgs:
            try:
                pics = [Image.open(bgs[_hue(big) % len(bgs)]).convert("RGB")]
            except Exception:
                pics = []
    if pics:
        return _photo_hook(im, d, pics, big, sub, kicker)
    if red:
        d.rectangle([0, 128, W, H - 96], fill=RED)
    y = 300
    f, lines = _fit(d, big.upper(), [150, 132, 116, 100, 88, 76], W - 120, 4)
    for ln in lines:
        d.text((60, y), ln, font=f, fill=WHITE)
        y += int(f.size * 1.12)
    if sub:
        y += 34
        for ln in _wrap(d, sub, bold(42), W - 120)[:3]:
            d.text((60, y), ln, font=bold(42), fill=INK if red else (255, 179, 166))
            y += 56
    sw = "SWIPE →"
    d.text((W - 60 - d.textlength(sw, font=bold(30)), H - 150), sw, font=bold(30), fill=WHITE if red else GREY)
    return im


def slide_photo(kicker, label, title, lines, photo_url="", photo_name="", page=None):
    """Big picture, big name, two short lines. One artist or record per slide."""
    im, d = _frame(kicker, page)
    ph = _pic(photo_url, photo_name or title, W, 760)
    im.paste(ph, (0, 128))
    y = 128 + 790
    y = _label(d, 60, y, label) + 20
    f, tl = _fit(d, title.upper(), [104, 92, 80, 68], W - 120, 2)
    for ln in tl:
        d.text((60, y), ln, font=f, fill=WHITE)
        y += int(f.size * 1.14)
    y += 18
    for ln in lines[:2]:
        for w_ in _wrap(d, ln, bold(34), W - 120)[:1]:
            d.text((60, y), w_, font=bold(34), fill=(255, 179, 166))
            y += 46
    return im


def slide_vs(kicker, left, right, page=None):
    """left/right: (title, sub, image_url, name). 'This or that?' debate slide."""
    im, d = _frame(kicker, page)
    d.text((60, 160), "THIS OR THAT?", font=head(110), fill=WHITE)
    side = (W - 60 * 2 - 40) // 2
    for i, (title, sub, url, name) in enumerate((left, right)):
        x = 60 + i * (side + 40)
        im.paste(_pic(url, name or title, side, side), (x, 330))
        d.rounded_rectangle([x + 18, 348, x + 82, 412], radius=32, fill=RED)
        n = str(i + 1)
        d.text((x + 50 - d.textlength(n, font=head(44)) / 2, 352), n, font=head(44), fill=WHITE)
        y = 330 + side + 24
        f, tl = _fit(d, title.upper(), [56, 48, 42, 36], side, 2)
        for ln in tl:
            d.text((x, y), ln, font=f, fill=WHITE)
            y += int(f.size * 1.16)
        for ln in _wrap(d, sub, reg(28), side)[:2]:
            d.text((x, y + 12), ln, font=reg(28), fill=(200, 200, 200))
            y += 36
    vs_f = head(90)
    d.ellipse([W / 2 - 70, 330 + side / 2 - 70, W / 2 + 70, 330 + side / 2 + 70], fill=INK, outline=RED, width=8)
    d.text((W / 2 - d.textlength("VS", font=vs_f) / 2, 330 + side / 2 - 56), "VS", font=vs_f, fill=WHITE)
    d.text((60, H - 170), "Comment 1 or 2 below", font=bold(44), fill=RED)
    return im


def slide_cta(main, sub=SITE_SUB):
    """Last slide: ask for the share or the save."""
    im, d = _frame("livelouder.com.au")
    d.rectangle([0, 128, W, H - 96], fill=INK)
    y = 380
    f, lines = _fit(d, main.upper(), [124, 108, 96, 84], W - 120, 4)
    for ln in lines:
        d.text((60, y), ln, font=f, fill=WHITE)
        y += int(f.size * 1.12)
    y += 40
    d.rectangle([60, y, 260, y + 10], fill=RED)
    y += 50
    for ln in _wrap(d, sub, bold(38), W - 120)[:3]:
        d.text((60, y), ln, font=bold(38), fill=(220, 220, 220))
        y += 52
    d.text((60, H - 170), "Every gig in Australia → livelouder.com.au", font=bold(32), fill=RED)
    return im


TAGS = {"tours": "#australiantour #livemusic #gigs", "sale": "#tickets #presale #livemusic", "picks": "#vinyl #livemusic #australianmusic",
        "weekend": "#gigs #livemusic", "vs": "#vinyl #vinylcommunity #music", "nostalgia": "#vinyl #90smusic #albumanniversary",
        "vinyl": "#vinyl #newvinyl #nowspinning", "wanted": "#vinylcommunity #vinylcollection #recordcollector", "news": "#musicnews #australianmusic"}

def fb_links(text, kind):
    """Facebook posts can carry real links: make every livelouder.com.au address clickable and tagged,
    so Google Analytics shows which posts send people to the site (Instagram: set the bio link the same way)."""
    import re
    def tag(m):
        path = m.group(1) or "/"
        return f"https://livelouder.com.au{path}?utm_source=facebook&utm_medium=social&utm_campaign={kind or 'daily'}"
    return re.sub(r"(?<![/\w.])livelouder\.com\.au(/[\w\-/.]*\w)?", tag, text)


def _fmt(s):
    x = dt.date.fromisoformat(s[:10])
    return x.strftime("%a ") + f"{x.day} {x.strftime('%b')}"


def _queue_slides(post, photo):
    """Render a post written by the weekly social task (data/social_queue.json)."""
    # Hook pictures: "image"/"images" (URLs), "artist" or "artists" (names with photos on the site).
    # ALWAYS give the hook an "artist" (one act) or "artists" (up to 4 acts, e.g. the bands in a list post):
    # the first tile is then a full-bleed photo or collage, which stops the scroll far better than plain red.
    # If the hook names none, it borrows pictures from the post's other slides so the first tile is never bare.
    def pics(sl):
        names = ([sl["artist"]] if sl.get("artist") else []) + list(sl.get("artists", []))
        for side in ("left", "right"):
            if isinstance(sl.get(side), dict):
                names.append(sl[side].get("artist", ""))
        return [u for u in [sl.get("image", "")] + list(sl.get("images", [])) + [photo(n) for n in names] if u]
    slides = post.get("slides", [])
    out = []
    for i, sl in enumerate(slides[:10], 1):
        t = sl.get("type")
        if t == "hook":
            hp = pics(sl) or [u for s in slides if s is not sl for u in pics(s)]
            out.append(slide_hook(post.get("kicker", "Live Louder"), sl["text"], sl.get("sub", ""), hp[:4],
                                  sl.get("artist", ""), sl.get("red", True)))
        elif t == "photo":
            out.append(slide_photo(post.get("kicker", "Live Louder"), sl.get("label", ""), sl["title"], sl.get("lines", []),
                                   sl.get("image", "") or photo(sl.get("artist", "")), sl.get("artist", "") or sl["title"]))
        elif t == "list":
            out.append(slide_list(post.get("kicker", "Live Louder"), sl["title"], [(r[0], r[1] if len(r) > 1 else "", None, "") for r in sl.get("rows", [])][:6]))
        elif t == "text":
            out.append(slide_text(post.get("kicker", "Live Louder"), sl.get("label", ""), sl["title"], sl.get("body", ""),
                                  None, sl.get("image", "") or photo(sl.get("artist", "")), sl.get("artist", "")))
        elif t == "vs":
            L, R = sl["left"], sl["right"]
            out.append(slide_vs(post.get("kicker", "This or that"), (L["title"], L.get("sub", ""), L.get("image", "") or photo(L.get("artist", "")), L.get("artist", "")),
                                (R["title"], R.get("sub", ""), R.get("image", "") or photo(R.get("artist", "")), R.get("artist", ""))))
        elif t == "cta":
            out.append(slide_cta(sl["text"], sl.get("sub", SITE_SUB)))
    return out


def _reel(kicker, big, sub, photos, scenes, cta_main, cta_sub=SITE_SUB, need=3):
    """Storyboard for a 9:16 Reel (made into a video by scripts/social/reel.py when the post goes out).
    scenes: [(photo_url, label, title, line)] or (photo_url, label, title, line, (artist, title)). A scene without a
    picture is kept if it says what to look for: the posting job finds the cover or artist photo then
    (scripts/social/reel.py resolve_pictures), and posts the carousel if too few turn up."""
    sc = []
    for u, lab, t, ln, *f in scenes:
        if u or (f and f[0] and f[0][0]):
            sc.append(dict({"photo": u or "", "label": lab, "title": t, "line": ln}, **({} if u else {"find": list(f[0])})))
    if len(sc) < need:
        return None  # not enough pictures for a good Reel: post the carousel instead
    return {"hook": {"kicker": kicker, "big": big, "sub": sub, "photos": [u for u in photos if u][:4]},
            "scenes": sc[:6], "cta": {"main": cta_main, "sub": cta_sub}, "min": need}


def _queue_reel(post, photo):
    """Reel storyboard for a hand-written post (data/social_queue.json), from its pictures."""
    hook = next((x for x in post.get("slides", []) if x.get("type") == "hook"), {})
    scenes = []
    for sl in post.get("slides", []):
        t = sl.get("type")
        if t in ("photo", "text"):
            scenes.append((sl.get("image", "") or photo(sl.get("artist", "")), sl.get("label", ""), sl.get("title", ""),
                           (sl.get("lines") or [""])[0] if t == "photo" else sl.get("artist", "")))
        elif t == "vs":
            for i, side in enumerate((sl.get("left") or {}, sl.get("right") or {}), 1):
                scenes.append((side.get("image", "") or photo(side.get("artist", "")), f"Comment {i}", side.get("title", ""), side.get("sub", "")))
    # List rows (hot takes, rank these, if you love X try Y...): one scene per row, picture looked up when posting
    hook_artists = ([hook["artist"]] if hook.get("artist") else []) + list(hook.get("artists", []))
    for sl in post.get("slides", []):
        if sl.get("type") != "list":
            continue
        for r in sl.get("rows", [])[:6]:
            a, b = (list(r) + ["", ""])[:2]
            if "→" in a:  # "Nirvana → L7": the act being recommended
                act = a.split("→")[-1].strip()
                scenes.append((photo(act), a.split("→")[0].strip() and f"Love {a.split('→')[0].strip()}?", act, b, (act, "")))
            elif photo(a) or (" · " in b and len(hook_artists) != 1):  # "Custard", "Brisbane · Wahooti Fandango (1994)"
                album = b.split(" · ")[-1].split(" (")[0].strip() if b else ""
                scenes.append((photo(a), b.split(" · ")[0] if " · " in b else "", a, b.split(" · ")[-1] if b else "", (a, album)))
            elif len(hook_artists) == 1:  # "Rollover DJ", "2003" in a post about one act
                scenes.append(("", b, a, hook_artists[0], (hook_artists[0], a)))
            else:  # "Is This It", "The Strokes"
                scenes.append(("", "", a, b, (b, a) if b else (a, "")))
    pics = [u for u, *_ in scenes if u]
    cta = next((x.get("text", "") for x in post.get("slides", []) if x.get("type") == "cta"), "") or "What do you reckon?"
    return _reel(post.get("kicker", "Live Louder"), hook.get("text", post.get("kicker", "Live Louder")), hook.get("sub", ""),
                 pics, scenes, cta, need=2 if any(x.get("type") == "vs" for x in post.get("slides", [])) else 3)


def vote_pair(wanted, day):
    """This week's "this or that" pair (two loved records from artists touring Australia). The same pair all week,
    so Wednesday's Instagram vote post and Thursday's Live Louder Weekly email match."""
    ws = [w for w in wanted if w.get("thumb")] or list(wanted)
    if len(ws) < 2: return None
    iso = day.isocalendar()
    start = ((iso[0] * 53 + iso[1]) * 2) % len(ws)  # steps by two so next week's pair doesn't repeat an album
    order = ws[start:] + ws[:start]
    for a in order:
        for b in order:
            if a["artist"] != b["artist"] and abs(a["year"] - b["year"]) <= 12:
                return a, b
    return None


def build(out, site, today, ctx):
    """ctx: dict with tours, shows, artists, news, stories, rels, rel_dg, pick, upcoming_sales, gotw, wanted, slug, curated, main_cities, wk_days"""
    if Image is None:
        print("social: Pillow not installed, skipped")
        return None
    import os
    slug = ctx["slug"]
    photo = lambda n: (ctx["artists"].get(slug(n)) or {}).get("photo", "") if n else ""
    wd = int(os.environ["SOCIAL_WEEKDAY"]) if os.environ.get("SOCIAL_WEEKDAY") else today.weekday()
    week_ago = (today - dt.timedelta(days=7)).isoformat()
    slides, caption, kind, reel, vote = [], "", "", None, None
    follow = "Follow @livelouderau so you never miss a tour announcement."

    # 1. A hand-written post from the weekly social task wins, if there's one for today
    queue = ctx.get("social_queue") or []
    q = next((x for x in queue if x.get("date") == today.isoformat()), None)
    if q:
        slides = _queue_slides(q, photo)
        caption, kind = q.get("caption", ""), q.get("kind", "special")
        reel = _queue_reel(q, photo)

    elif wd == 0:  # Monday: tours that just dropped
        fresh = sorted([t for t in ctx["tours"] if t.get("added", "") >= week_ago and t["dates"]] or [t for t in ctx["tours"] if t["dates"]][:5],
                       key=lambda t: t.get("added", ""), reverse=True)[:6]
        if fresh:
            n = len(fresh) + 2
            slides.append(slide_hook("Just announced", f"{len(fresh)} tours just dropped", "Which one are you buying tickets for?", [photo(t["artist"]) for t in fresh], page=f"1/{n}"))
            for i, t in enumerate(fresh, 2):
                cities = ", ".join(sorted({x[1] for x in t["dates"]}))
                slides.append(slide_photo("Just announced", t["tour"][:38], t["artist"], [f"From {_fmt(t['dates'][0][0])}", cities],
                                          photo(t["artist"]), t["artist"], f"{i}/{n}"))
            slides.append(slide_cta("Send this to the mate you're going with"))
            reel = _reel("Just announced", f"{len(fresh)} tours just dropped", "Which one are you buying tickets for?",
                         [photo(t["artist"]) for t in fresh],
                         [(photo(t["artist"]), f"From {_fmt(t['dates'][0][0])}", t["artist"], ", ".join(sorted({x[1] for x in t["dates"]})), (t["artist"], "")) for t in fresh],
                         "Which one are you buying?")
            names = ", ".join(t["artist"] for t in fresh[:-1]) + (" and " + fresh[-1]["artist"] if len(fresh) > 1 else fresh[0]["artist"])
            caption = (f"{len(fresh)} tours just dropped 🎟️ Which one are you buying tickets for? Tell us below 👇\n\n{names}.\n\n"
                       f"Send this to whoever you're dragging along. Dates and tickets at livelouder.com.au/tours (link in bio).\n\n{follow}\n\n{TAGS['tours']}")
            kind = "just-announced"

    elif wd == 1:  # Tuesday: on sale (save-bait)
        ups = ctx["upcoming_sales"][:6]
        if ups:
            rows = [(x["artist"], f'{"Presale" if x["kind"] == "Presale" else "On sale"} {x["when"].strftime("%a %-d %b, %-I:%M%p").lower().replace(":00", "")} · {", ".join(x["cities"][:3])}',
                     photo(x["artist"]), x["artist"]) for x in ups]
            slides = [slide_hook("On sale this week", "Don't get stuck in the queue", "Tickets that drop this week. Save this so you don't miss them.", [r[2] for r in rows], page="1/3"),
                      slide_list("On sale this week", "Set your alarms", rows, "2/3"), slide_cta("Save this and set a reminder")]
            caption = ("⏰ Tickets that drop this week. SAVE this so you don't miss out.\n\n" + "\n".join(f"• {r[0]}: {r[1]}" for r in rows)
                       + f"\n\nWhich one are you queuing for? 👇\n\nTimes and calendar reminders at livelouder.com.au/on-sale (link in bio).\n\n"
                       + f"📬 Get the week's on-sales for your city every Thursday, free: livelouder.com.au/weekly\n\n{TAGS['sale']}")
            reel = _reel("On sale this week", "Don't get stuck in the queue", "Tickets that drop this week",
                         [r[2] for r in rows], [(r[2], r[1].split(" · ")[0], r[0], " · ".join(r[1].split(" · ")[1:])) for r in rows],
                         "Save this so you don't miss them")
            kind = "on-sale"

    elif wd == 4:  # Friday: Mick's picks
        p = ctx["pick"]
        if p:
            g, r = p.get("gig") or {}, p.get("record") or {}
            slides.append(slide_hook("Mick's picks", "What I'd spend my money on this week", "One gig. One record. — Mick",
                                     [photo(g.get("artist", "")), ((ctx["rel_dg"].get(f"{r.get('artist')}|{r.get('title')}") or {}).get("hit") or {}).get("cover", "")], page="1/4"))
            if g:
                slides.append(slide_text("Mick's picks", "Gig pick", g["artist"], g["text"], "2/4", photo(g["artist"]), g["artist"]))
            if r:
                hit = (ctx["rel_dg"].get(f"{r['artist']}|{r['title']}") or {}).get("hit") or {}
                slides.append(slide_text("Mick's picks", "Record pick", f"{r['artist']} – {r['title']}", r["text"], "3/4", hit.get("cover", ""), r["artist"]))
            slides.append(slide_cta("What's your pick this week?", "Tell me in the comments. — Mick"))
            caption = (f"What I'd spend my money on this week 🎸💿\n\nGig: {g.get('artist', '')}" + (f" ({_fmt(g['date'])}, {g.get('city', '')})" if g.get("date") else "")
                       + f"\nRecord: {r.get('artist', '')} – {r.get('title', '')}\n\nWhat's yours? Drop it below 👇 — Mick\n\n{TAGS['picks']}")
            cover = ((ctx["rel_dg"].get(f"{r.get('artist')}|{r.get('title')}") or {}).get("hit") or {}).get("cover", "")
            reel = _reel("Mick's picks", "What I'd spend my money on this week", "One gig. One record.",
                         [photo(g.get("artist", "")), cover],
                         [(photo(g.get("artist", "")), "Gig pick", g.get("artist", ""), (f"{_fmt(g['date'])}, {g.get('city', '')}" if g.get("date") else "")),
                          (cover, "Record pick", r.get("title", ""), r.get("artist", ""))],
                         "What's your pick this week?", "Tell me in the comments. — Mick", need=2)
            kind = "picks"

    elif wd == 2:  # Wednesday: this or that? (the same vote is in Thursday's email, which links here)
        pair = ctx.get("vote_pair", vote_pair)(ctx["wanted"], today)   # locked per week in build.py
        if pair:
            a, b = pair
            slides = [slide_vs("This or that", (a["title"], f"{a['artist']} · {a['year']}", a.get("thumb", ""), a["artist"]),
                               (b["title"], f"{b['artist']} · {b['year']}", b.get("thumb", ""), b["artist"])),
                      slide_cta("Only one goes on the turntable. Which one?", "Comment 1 or 2. Results in next week's Live Louder Weekly.")]
            caption = (f"This or that? 👇 Comment 1 or 2.\n\n1. {a['artist']} – {a['title']} ({a['year']})\n2. {b['artist']} – {b['title']} ({b['year']})\n\n"
                       f"Both are touring Australia soon. Dates at livelouder.com.au (link in bio).\n\n"
                       f"📬 It's in tomorrow's Live Louder Weekly too, and the result is in next week's. Free, with your city's gigs: livelouder.com.au/weekly\n\n{TAGS['vs']}")
            vote = {"a": {k: a.get(k) for k in ("artist", "title", "year", "thumb")}, "b": {k: b.get(k) for k in ("artist", "title", "year", "thumb")}}
            reel = _reel("This or that", "This or that?", "Only one goes on the turntable", [a.get("thumb", ""), b.get("thumb", "")],
                         [(a.get("thumb", ""), "Comment 1", a["title"], f"{a['artist']} · {a['year']}"),
                          (b.get("thumb", ""), "Comment 2", b["title"], f"{b['artist']} · {b['year']}")],
                         "Comment 1 or 2", "Results in next week's Live Louder Weekly. Sign up free at livelouder.com.au/weekly", need=2)
            kind = "this-or-that"
        elif ctx["gotw"]:
            g = ctx["gotw"]
            slides = [slide_photo("Gig of the week", f"{_fmt(g['date'])} · {g['city']}", g["artist"], [f"{g['venue']}, {g['city']}"], photo(g["artist"]), g["artist"]),
                      slide_cta("Tag who you'd take")]
            caption = f"Gig of the week: {g['artist']} at {g['venue']}, {g['city']} ({_fmt(g['date'])}) 🎤\n\nTag who you'd take 👇\n\n{TAGS['tours']}"
            kind = "gig-of-the-week"

    elif wd == 3:  # Thursday: this weekend (send-bait)
        days = [x.isoformat() for x in ctx["wk_days"]]
        cities = [c for c in ctx["main_cities"] if any(s["city"] == c and s["date"] in days for s in ctx["shows"])][:4]
        if cities:
            n = len(cities) + 2
            lab = f"{ctx['wk_days'][0].day}–{ctx['wk_days'][2].day} {ctx['wk_days'][2].strftime('%b')}"
            wk = sorted([s for s in ctx["shows"] if s["date"] in days and s["city"] in cities], key=lambda s: slug(s["artist"]) not in ctx["curated"])
            wk_pics = list(dict.fromkeys(u for u in (photo(s["artist"]) for s in wk) if u))[:4]
            slides.append(slide_hook("This weekend", "Your weekend, sorted", f"The best gigs on {lab}. Find your city →", wk_pics, page=f"1/{n}"))
            for i, c in enumerate(cities, 2):
                ss = [s for s in ctx["shows"] if s["city"] == c and s["date"] in days]
                ss.sort(key=lambda s: (slug(s["artist"]) not in ctx["curated"], s["date"]))
                rows = [(s["artist"], f"{_fmt(s['date'])} · {s['venue']}", photo(s["artist"]), s["artist"]) for s in ss[:5]]
                slides.append(slide_list("This weekend", c, rows, f"{i}/{n}"))
            slides.append(slide_cta("Send this to your gig crew"))
            caption = (f"Your weekend, sorted 🔥 The best gigs on {lab} in {', '.join(cities)}.\n\nSend this to whoever you're going out with 👀 "
                       f"Every gig in your city at livelouder.com.au (link in bio).\n\n"
                       f"📬 Want this in your inbox? Your city's gigs every Thursday, free: livelouder.com.au/weekly\n\n{TAGS['weekend']} " + " ".join("#" + c.lower().replace(" ", "") for c in cities))
            firsts = [next((s for s in wk if s["city"] == c and photo(s["artist"])), None) for c in cities]
            picks_ = [s for s in firsts if s] + [s for s in wk if s not in firsts and photo(s["artist"])]
            reel = _reel("This weekend", "Your weekend, sorted", f"The best gigs on {lab}", wk_pics,
                         [(photo(s["artist"]), f"{s['city']} · {_fmt(s['date'])}", s["artist"], s["venue"]) for s in picks_[:6]],
                         "Send this to your gig crew")
            kind = "this-weekend"

    elif wd == 5:  # Saturday: nostalgia, else new vinyl
        yr = today.year
        anniv = []
        for a in ctx["artists"].values():
            for r in (a.get("discogs") or {}).get("records", []):
                if yr - r["year"] in (30, 25, 20):
                    anniv.append(dict(r, artist=a["name"], age=yr - r["year"]))
        anniv.sort(key=lambda r: (-r["age"], -r.get("have", 0)))
        if len(anniv) >= 2:
            age = anniv[0]["age"]
            sel = [r for r in anniv if r["age"] == age][:6] or anniv[:6]
            n = len(sel) + 2
            slides.append(slide_hook("Feel old yet?", f"These albums turn {age} in {yr}", "Feel old yet?", [r.get("thumb", "") for r in sel], page=f"1/{n}"))
            for i, r in enumerate(sel, 2):
                slides.append(slide_photo(f"Turning {r['age']}", str(r["year"]), r["title"], [r["artist"]], r.get("thumb", ""), r["artist"], f"{i}/{n}"))
            slides.append(slide_cta("Which one still lives on your turntable?"))
            reel = _reel(f"Turning {age}", f"These albums turn {age} in {yr}", "Feel old yet?", [r.get("thumb", "") for r in sel],
                         [(r.get("thumb", ""), str(r["year"]), r["title"], r["artist"], (r["artist"], r["title"])) for r in sel], "Which one still lives on your turntable?")
            caption = (f"These albums turn {age} in {yr}. Feel old yet? 😅\n\n" + "\n".join(f"• {r['artist']} – {r['title']} ({r['year']})" for r in sel)
                       + f"\n\nWhich one still gets a spin at your place? 👇 Send this to someone who had it on repeat.\n\n{TAGS['nostalgia']}")
            kind = "nostalgia"
        else:
            end = (today + dt.timedelta(days=10)).isoformat()
            items = [i for i in ctx["rels"]["items"] if today.isoformat() <= i[0] <= end][:5] or [i for i in ctx["rels"]["items"] if i[0] >= today.isoformat()][:5]
            if items:
                n = len(items) + 2
                slides.append(slide_hook("Out on vinyl", "New on vinyl this week", "Which one's going on your shelf?",
                                             [((ctx["rel_dg"].get(f"{a}|{t}") or {}).get("hit") or {}).get("cover", "") for _, a, t, _ in items], page=f"1/{n}"))
                for i, (dd, a, t, fm) in enumerate(items, 2):
                    hit = (ctx["rel_dg"].get(f"{a}|{t}") or {}).get("hit") or {}
                    slides.append(slide_photo("Out on vinyl", _fmt(dd) if len(dd) > 4 else "Coming soon", t, [a, fm], hit.get("cover", ""), a, f"{i}/{n}"))
                slides.append(slide_cta("Which one's going on your shelf?"))
                covers = [((ctx["rel_dg"].get(f"{a}|{t}") or {}).get("hit") or {}).get("cover", "") for _, a, t, _ in items]
                reel = _reel("Out on vinyl", "New on vinyl this week", "Which one's going on your shelf?", covers,
                             [(c, _fmt(dd) if len(dd) > 4 else "Coming soon", t, a, (a, t)) for c, (dd, a, t, fm) in zip(covers, items)],
                             "Which one's going on your shelf?")
                caption = ("New on vinyl 💿 Which one's going on your shelf? 👇\n\n" + "\n".join(f"• {a} – {t} ({fm})" for _, a, t, fm in items)
                           + f"\n\nFull list with pressing details at livelouder.com.au/out-soon (link in bio).\n\n{TAGS['vinyl']}")
                kind = "vinyl"

    else:  # Sunday: most wanted ("how many do you own?")
        w = ctx["wanted"][:6]
        if len(w) >= 3:
            n = len(w) + 2
            slides.append(slide_hook("Most wanted", "The records everyone's hunting for", "How many do you own?", [r.get("thumb", "") for r in w], page=f"1/{n}"))
            for i, r in enumerate(w, 2):
                slides.append(slide_photo("Most wanted", f"#{i - 1}", r["title"], [f"{r['artist']} · {r['year']}", f"{r['want']:,} collectors want it"],
                                          r.get("thumb", ""), r["artist"], f"{i}/{n}"))
            slides.append(slide_cta("How many do you own? Be honest."))
            reel = _reel("Most wanted", "The records everyone's hunting for", "How many do you own?", [r.get("thumb", "") for r in w],
                         [(r.get("thumb", ""), f"#{i}", r["title"], f"{r['artist']} · {r['year']}", (r["artist"], r["title"])) for i, r in enumerate(w, 1)],
                         "How many do you own? Be honest.")
            caption = ("The records collectors are hunting for, from artists touring Australia soon 🔍\n\nHow many are in your collection? 👇\n\n"
                       + "\n".join(f"{i}. {r['artist']} – {r['title']}" for i, r in enumerate(w, 1))
                       + f"\n\nFull list at livelouder.com.au/most-wanted (link in bio).\n\n{TAGS['wanted']}")
            kind = "most-wanted"
        else:
            st = sorted(ctx["stories"], key=lambda s: s["date"], reverse=True)
            if st:
                s = st[0]
                slides = [slide_hook("Story", s["title"], s["dek"], photo(s.get("artist", "")), s.get("artist", "")), slide_cta("Read the full story")]
                caption = f"{s['title']}\n\n{s['dek']}\n\nRead it at livelouder.com.au/stories/{s['slug']} (link in bio).\n\n{TAGS['news']}"
                kind = "story"

    if not slides and ctx["news"]:
        n = ctx["news"][0]
        slides = [slide_hook("News", n["title"], "", photo(n.get("artist", "")), n.get("artist", "")), slide_cta("More news on Live Louder")]
        caption = f"{n['title']}\n\nWhat do you reckon? 👇 Full story at livelouder.com.au/news/{n['slug']} (link in bio).\n\n{TAGS['news']}"
        kind = "news"
    if not slides:
        return None

    d = out / "social"
    d.mkdir(parents=True, exist_ok=True)
    key = today.isoformat()
    urls = []
    for i, im in enumerate(slides[:10], 1):
        name = f"{key}-{kind}-{i}.jpg"
        im.save(d / name, "JPEG", quality=88, optimize=True)
        urls.append(f"{site}/social/{name}")
    if "livelouder.com.au" not in caption:
        line = SITE_LINE.get(kind, SITE_LINE_DEFAULT)
        body_, sep_, tags_ = caption.rpartition("\n\n")
        caption = (body_ + "\n\n" + line + "\n\n" + tags_) if sep_ and tags_.lstrip().startswith("#") else (caption + "\n\n" + line)
    # Why go to the site: one line a day, in rotation, just above the hashtags
    wi = today.toordinal() % len(WHY)
    if wi == 3 and "/weekly" in caption:  # the post already plugs the Weekly: use the next one
        wi = 4
    why, why_short = WHY[wi]
    body_, sep_, tags_ = caption.rpartition("\n\n")
    caption = (body_ + "\n\n" + why + "\n\n" + tags_) if sep_ and tags_.lstrip().startswith("#") else (caption + "\n\n" + why)
    if reel:
        cta = reel["cta"]
        if cta.get("sub") in (None, "", SITE_SUB):
            cta["sub"] = why_short
        cta["site"] = FULL_LIST.get(kind, FULL_LIST_DEFAULT)
        reel["story_cta"] = {"main": STORY_MAIN.get(kind, STORY_MAIN_DEFAULT), "sub": why_short, "site": STORY_SITE}
        # Moving stock footage behind the Reel (scripts/social/footage.py): turntables on record days, gigs otherwise.
        # Record scenes get a vinyl that slides out of the sleeve and spins.
        record_day = kind in RECORD_KINDS
        reel["footage"] = "vinyl" if record_day else "gig"
        # Gig days: "motion" style (full-screen footage, captions in time with the voice, the picture as a small sticker).
        # Record days: "cards" style (the cover big, a vinyl spinning out of it), since there the cover is the star.
        reel["style"] = "cards" if record_day else "motion"
        for s in reel["scenes"]:
            if record_day or s.get("label") == "Record pick":
                s["disc"] = True
    fb_message = fb_links(caption.replace(" (link in bio)", ""), kind)
    post = {"date": key, "kind": kind, "caption": caption[:2100], "images": urls,
            # ready-made lists in the shapes Make's Instagram carousel and Facebook photo modules expect
            "ig_files": [{"media_type": "IMAGE", "image_url": u} for u in urls],
            "fb_photos": [{"type": "url", "url": u} for u in urls],
            "fb_message": fb_message[:5000]}
    if vote:
        post["vote"] = vote  # the pair, so the posting job can save it for counting and Thursday's email
    if reel:
        # Photo-led days go out as a Reel (reaches new people); list and save days stay carousels
        post["format"], post["reel"] = "reel", reel
    else:
        post["format"] = "carousel"
    (d / "today.json").write_text(json.dumps(post))
    imgs = "".join(f'<img src="{u}" alt="" style="width:100%;max-width:420px;border-radius:8px;margin:0 8px 8px 0">' for u in urls)
    (d / "index.html").write_text(
        '<!doctype html><html><head><meta charset="utf-8"><meta name="robots" content="noindex"><meta name="viewport" content="width=device-width,initial-scale=1">'
        '<title>Today\'s post</title></head><body style="font-family:Helvetica,Arial,sans-serif;background:#141414;color:#f6f5f2;padding:20px">'
        f'<h1 style="margin:0 0 6px">Today\'s post ({key})</h1><p style="color:#aaa">Posted automatically to Instagram and Facebook. For TikTok: save the images '
        '(press and hold on a phone), open TikTok, tap + → Photo, pick them in order, add a trending sound, paste the caption.</p>'
        f'<div>{imgs}</div><textarea id="c" style="width:100%;max-width:860px;height:220px;font-size:15px">{caption.replace("<", "&lt;")}</textarea><br>'
        '<button onclick="navigator.clipboard.writeText(document.getElementById(\'c\').value);this.textContent=\'Copied!\'" '
        'style="font-size:18px;padding:12px 22px;background:#e2391f;color:#fff;border:0;border-radius:999px;margin-top:10px">Copy caption</button></body></html>')
    return post
