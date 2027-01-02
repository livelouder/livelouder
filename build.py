"""Builds the Live Louder static site into ./site.

Content:
  data/tours.json       hand-picked tours (with notes, support acts, sources)
  data/news.json        news briefs (written fresh, each linking its source)
  data/festivals.json   festival guides
  data/releases.json    upcoming vinyl releases
  data/stories.json     stories
  Ticketmaster feed     every Australian music show (src/feed.py, needs TICKETMASTER_KEY)
  Deezer lookups        artist players and photos (src/feed.py, no key needed)

Run: python3 build.py   (Netlify runs this on every deploy)
"""
import time as _time; _T0 = _time.time()
import os, json, html, re, shutil, sys, hashlib, unicodedata, datetime as dt
from pathlib import Path
import threading as _threading
try: sys.stdout.reconfigure(line_buffering=True)   # each line reaches Netlify's log as it happens, so its times are real
except Exception: pass
_lap_t = [_time.time()]
def _lap(what):
    """How long each group of online lookups took, for the build log."""
    now = _time.time(); print(f"time: {what} {now - _lap_t[0]:.0f}s (build at {now - _T0:.0f}s)"); _lap_t[0] = now
# Netlify stops a build at 18 minutes. Lookups to Deezer, Wikipedia and the map service are slow when Netlify's saved
# copy of their results is missing (it is only saved when a build finishes), so after 5 minutes (9 until 30 Dec 2026) the build stops
# looking things up and carries on with what it has. It then finishes, saves its results, and the next build picks
# up where this one stopped.
if not os.environ.get("NO_GEOCODE"):
    def _net_deadline():
        os.environ["NO_GEOCODE"] = "1"
        os.environ["LL_CAPPED"] = "1"
        if int(os.environ.get("LL_LOOKUP_SECS", "300")) < 300:
            os.environ["LL_QUICK"] = "1"   # one-off quick build (a change to every page): no after-cap lookups either, caches only   # (not set for a local offline build) Scene still gets a short lookup budget: src/scene.py
        print(f"build: {int(os.environ.get('LL_LOOKUP_SECS', '300'))//60} minutes in, skipping remaining online lookups this time (they continue next build)", flush=True)
    _t = _threading.Timer(int(os.environ.get("LL_LOOKUP_SECS", "300")), _net_deadline); _t.daemon = True; _t.start()  # 5 min. A change to every page (~10k+ files to upload) won't fit in 18 min with this: build once with a short cap, as on 17 Dec
from urllib.parse import quote_plus, quote, urlparse as _urlparse

ROOT = Path(__file__).parent
# Which version of the site's code made a page: changes when build.py, a script or the styles change, not with new gigs. It goes
# in every page and in app.js, so app.js can spot an old saved page and refresh it (Dec 2026). The New Zealand build uses the same one.
# Changed by hand (29 Dec 2026), not worked out from the code: every page carries it, so changing it rewrites every page
# (~23,000 files), which can't deploy in Netlify's 18 minutes. Hashing build.py made every code change do that, and the
# deploys of 29 Dec timed out. Bump it only when old saved pages would break with new scripts, and roll it out with
# STAMP_QUARTERS (a quarter of the pages per deploy). 12 hex characters (app.js checks the format).
BUILD_ID = os.environ.get("LL_BUILD_ID") or "20261229a001"
# How many quarters of the pages (by a hash of their address) carry the ll-build tag: 0 none ... 4 all. Raise it by one a
# deploy (each quarter is ~4,500 changed files); 29 Dec: even half the pages plus the day's normal changes timed out.
STAMP_QUARTERS = 0
os.environ["LL_BUILD_ID"] = BUILD_ID
sys.path.insert(0, str(ROOT / "src"))
import feed  # noqa: E402
import presales  # noqa: E402
import gigfacts  # noqa: E402
import emails  # noqa: E402
import extras  # noqa: E402
import social  # noqa: E402
import scene  # noqa: E402
import artist_clean  # noqa: E402
import followable  # noqa: E402

OUT = ROOT / "site"
SITE = "https://livelouder.com.au"
HEATHEN = "https://heathenrecords.com.au/search?type=product&q="
CITY_CENTRE = {"Sydney": (-33.8688, 151.2093), "Melbourne": (-37.8136, 144.9631), "Brisbane": (-27.4698, 153.0251), "Perth": (-31.9523, 115.8613),
               "Adelaide": (-34.9285, 138.6007), "Canberra": (-35.2809, 149.13), "Hobart": (-42.8821, 147.3272), "Darwin": (-12.4634, 130.8456),
               "Gold Coast": (-28.0167, 153.4), "Newcastle": (-32.9283, 151.7817), "Wollongong": (-34.4278, 150.8931), "Geelong": (-38.1499, 144.3617),
               "Sunshine Coast": (-26.65, 153.0667), "Cairns": (-16.9186, 145.7781), "Townsville": (-19.259, 146.8169), "Launceston": (-41.4332, 147.1441),
               "Byron Bay": (-28.6474, 153.602), "Ballarat": (-37.5622, 143.8503), "Bendigo": (-36.757, 144.2794), "Katoomba": (-33.7148, 150.3118),
               "Springwood": (-33.6996, 150.5636), "Lithgow": (-33.4823, 150.1566), "Penrith": (-33.7507, 150.6877), "Parramatta": (-33.815, 151.0011)}
# ---------------------------------------------------------------- New Zealand section (Dec 2026)
# The same build makes the New Zealand pages (livelouder.com.au/nz/), so both countries always look and work the same.
# src/nz.py runs this file a second time with LL_COUNTRY=NZ, using the gigs and venues in data/nz/, keeps the gig guide,
# city, town, weekend, venue, gig and artist pages, and puts them in site/nz/. data/nz/config.json has the cities and "live".
NZ = os.environ.get("LL_COUNTRY") == "NZ"
CN, CADJ, CTY = ("New Zealand", "New Zealand", "NZ") if NZ else ("Australia", "Australian", "AU")
NZ_CFG = json.loads((ROOT / "data/nz/config.json").read_text()) if (ROOT / "data/nz/config.json").exists() else {"live": False, "cities": []}
NZ_LIVE = bool(NZ_CFG.get("live"))
if NZ:
    SITE = "https://livelouder.co.nz"   # its own address; the files sit in site/nz/ and Netlify shows them there (rules: src/nz.py)
    feed.COUNTRY = "NZ"
    feed.METROS = [(c_["name"], "NZ", c_["lat"], c_["lon"], 40) for c_ in NZ_CFG["cities"]]
    CITY_CENTRE = {c_["name"]: (c_["lat"], c_["lon"]) for c_ in NZ_CFG["cities"]}
NZ_PAGES = ("index.html", "gigs/", "gig/", "venues/", "artists/", "this-weekend.html", "news/", "tours.html", "festivals/")   # pages made from New Zealand's own gigs and news
# Pages both countries share: src/nz.py puts a copy with New Zealand's menu and footer on livelouder.co.nz. Google is told
# the livelouder.com.au one is the original. Anything not listed (scene, genres, on sale) is Australian: links to it open livelouder.com.au.
NZ_SHARED = ("news/", "stories/", "out-soon.html", "most-wanted.html", "picks.html", "my-gigs.html", "messages.html", "search.html", "submit-a-gig.html",
             "about.html", "how-we-work.html", "contact.html", "privacy.html", "terms.html", "photo-credits.html", "for-venues.html")
NOW_UTC = dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)
if os.environ.get("LL_NOW"): NOW_UTC = dt.datetime.fromisoformat(os.environ["LL_NOW"])   # testing: build as if it were another day
try:
    from zoneinfo import ZoneInfo as _ZI
    TODAY = NOW_UTC.replace(tzinfo=dt.timezone.utc).astimezone(_ZI("Pacific/Auckland" if NZ else "Australia/Sydney")).replace(tzinfo=None)  # Sydney date/time at build, daylight saving included
except Exception:
    TODAY = NOW_UTC + dt.timedelta(hours=10)  # fallback: AEST
TODAY_S = TODAY.date().isoformat()
UPDATED = TODAY.strftime("%-d %B %Y")
TZ = {"NSW": "Australia/Sydney", "ACT": "Australia/Sydney", "VIC": "Australia/Melbourne", "QLD": "Australia/Brisbane",
      "SA": "Australia/Adelaide", "WA": "Australia/Perth", "TAS": "Australia/Hobart", "NT": "Australia/Darwin", "NZ": "Pacific/Auckland"}
CITY_GEO = {m[0]: (m[2], m[3]) for m in feed.METROS}
if not NZ: CITY_GEO.update({"Fremantle": (-32.0569, 115.7439), "Meredith": (-37.84, 144.08), "Thirroul": (-34.32, 150.92), "Auckland": None})
CITY_STATE = {m[0]: m[1] for m in feed.METROS}
if not NZ: CITY_STATE.update({"Fremantle": "WA", "Meredith": "VIC", "Thirroul": "NSW"})

e = lambda s: html.escape(str(s), quote=True)
def glow(g): return g.lower().replace("r&b", "R&B")   # genre name mid-sentence: "hip hop & R&B"
def slug(s): return re.sub(r"[^a-z0-9]+", "-", s.lower().replace("&", "and").replace("'", "")).strip("-") or "x"
def d(s): return dt.date.fromisoformat(s)
def fmt_long(s):
    """Page headers: 'Thu 17 December 2026'. Lists and rows use fmt(): 'Thu 17 Dec 2026'."""
    x = d(s)
    return f"{x.strftime('%a')} {x.day} {x.strftime('%B %Y')}"
def fmt(s, wd=True, yr=True):
    x = d(s)
    return (x.strftime("%a ") if wd else "") + f"{x.day} {x.strftime('%b')}" + (x.strftime(" %Y") if yr else "")
def hue(name):
    """A colour (0-359) for a name. Same sum as the browser's hueOf() in app.js, so a band looks the same everywhere."""
    h = 0
    for ch in name:
        h = (h * 31 + ord(ch)) % 360
    return h
def plain(h): return re.sub(r"\s+", " ", re.sub("<[^>]+>", " ", h)).strip()
def snippet(h, n=155):
    """Plain text for a search-result description: tags and entities removed, cut at a word, not mid-word."""
    t = html.unescape(plain(h))
    if len(t) <= n: return t
    t = t[:n - 1].rsplit(" ", 1)[0].rstrip(" ,;:–-")
    return t + "…"
def city_list(cs, n=6):
    cs = list(dict.fromkeys(cs))
    return ", ".join(cs) if len(cs) <= n else ", ".join(cs[:n]) + f" and {len(cs) - n} more"

# ---------------------------------------------------------------- data
tours = json.loads((ROOT / "data/tours.json").read_text())
# Tour notes are shown to visitors. Drop the research notes that sometimes ride along: links, sold-out/waitlist remarks
# (sold out shows as the red tag), and "excluded / omitted / the page lists..." working notes.
_NOTE_DROP = re.compile(r"https?://|bit\.ly|\bexclud|\bomitted\b|\bapparently\b|\bthe page\b|\bpage only\b|\blists [\w/ ]+ as\b|"
                        r"\bonly on \w+ page\b|\(not the\b|\bwaitlist http", re.I)
def _public_note(n):
    n = re.sub(r"\s*\([^()]*\)", lambda m_: "" if _NOTE_DROP.search(m_.group(0)) or re.search(r"\bnot the\b|\bexcluded\b|\bwaitlist\b", m_.group(0)) else m_.group(0), (n or "").strip())
    sents = []
    for sent_ in re.split(r"(?<=\.)\s+", n):
        all_ = [c_.strip().rstrip(".") for c_ in sent_.split(";")]
        cl_ = [c_ for c_ in all_ if c_ and not _NOTE_DROP.search(c_) and not re.search(r"\bSOLD OUT\b", c_)]
        if cl_:
            j_ = "; ".join(cl_)
            sents.append(j_ if cl_[0] == all_[0] else j_[0].upper() + j_[1:])
    return (". ".join(sents) + ".") if sents else ""
for _t in (tours if isinstance(tours, list) else []):
    if isinstance(_t, dict) and _t.get("note"):
        _t["note"] = _public_note(_t["note"])
    if isinstance(_t, dict) and _t.get("tour"):
        _t["tour"] = re.sub(r"\s+-\s+", " – ", _t["tour"])   # site style: spaced en dash in titles
# Real seller links behind promoter/venue links (data/ticket_links.json, written by the "Ticket links" GitHub job, Dec 2026):
# "Tickets" goes straight to Ticketek/Ticketmaster/AXS/Oztix... instead of via frntr.co, untld.group or a promoter page.
TICKET_LINKS = json.loads((ROOT / "data/ticket_links.json").read_text()) if (ROOT / "data/ticket_links.json").exists() else {}
import importlib.util as _ilu
_spec = _ilu.spec_from_file_location("resolve_tickets", ROOT / "scripts/fetcher/resolve_tickets.py")
_rt = _ilu.module_from_spec(_spec); _spec.loader.exec_module(_rt)
# One Ticketmaster "venueartist" page given to several different shows is right for one of them at most (Jan 2027: nine State
# Theatre shows shared one), so those shows keep their venue's own page instead.
_TL_SHOWS = {}
for _k, _v in TICKET_LINKS.items():
    if isinstance(_v, dict) and "/venueartist/" in (_v.get("to") or ""):
        _TL_SHOWS.setdefault(re.sub(r"^https?|\?.*$", "", _v["to"]), set()).add(_k.split("|")[0])
_TL_SHARED = {k_ for k_, v_ in _TL_SHOWS.items() if len(v_) > 1}
def real_ticket(u, city=""):
    """The seller's own page for this show if the Ticket links job found one, else the link as it was."""
    if not u: return u
    to = (TICKET_LINKS.get(f"{u}|{city}") or TICKET_LINKS.get(u) or {}).get("to")
    if to and re.sub(r"^https?|\?.*$", "", to) in _TL_SHARED: return u
    return _rt.tidy(to) if to and _rt.is_seller_event(to) else u
# The venue gig finder often already has the seller's own page for a tour date (e.g. AXS from the Hordern's site),
# even when the tour's link is only a promoter sign-up page. Same artist + same date = same show.
_SELLER_BY_SHOW = {}
for _g in (json.loads((ROOT / "data/gigs_found.json").read_text()) if (ROOT / "data/gigs_found.json").exists() else []):
    _u = real_ticket(_g.get("url", ""), _g.get("city", ""))
    if _u and _rt.is_seller_event(_u):
        _SELLER_BY_SHOW.setdefault((slug(_g.get("artist", "")), _g.get("date", "")), _rt.tidy(_u))
# Also the daily sweep of seller listings (Oztix, Humanitix, Eventbrite...): a listing on the same date whose
# name or performers include the artist is that show.
_SELLER_BY_DAY = {}
for _u, _v in (json.loads((ROOT / "data/seller_events.json").read_text()) if (ROOT / "data/seller_events.json").exists() else {}).items():
    if _rt.is_seller_event(_u) or "/outlet/event/" in _u:
        _SELLER_BY_DAY.setdefault((_v.get("start") or "")[:10], []).append(
            (" " + _rt.norm(" ".join([_v.get("name", "")] + list(_v.get("performers") or []))) + " ", _u))
def _seller_listing(artist, day):
    a = " " + _rt.norm(artist) + " "
    hits = {u for blob, u in _SELLER_BY_DAY.get(day, []) if len(a.strip()) > 3 and a in blob}
    return hits.pop() if len(hits) == 1 else None
for _t in tours:
    for _row in _t.get("dates", []):
        if len(_row) > 3 and isinstance(_row[3], str) and _row[3].startswith("http"):
            _row[3] = real_ticket(_row[3], _row[1] if len(_row) > 1 else "")
        elif len(_row) == 3 and _t.get("tickets"):
            _r = real_ticket(_t["tickets"], _row[1])
            if _r != _t["tickets"]: _row.append(_r)
        _have = _row[3] if len(_row) > 3 and isinstance(_row[3], str) else ""
        if not (_have and _rt.is_seller_event(_have)):
            _seller = _SELLER_BY_SHOW.get((slug(_t.get("artist", "")), _row[0])) or _seller_listing(_t.get("artist", ""), _row[0])
            if _seller:
                if len(_row) > 3: _row[3] = _seller
                else: _row.append(_seller)
rels = json.loads((ROOT / "data/releases.json").read_text())
stories = json.loads((ROOT / "data/stories.json").read_text())
# Image rule (Dec 2026, copyright safety): story pictures may only be record covers from Discogs, or photos
# with a licence we can show (Wikimedia Commons CC, Unsplash, Pixabay, Pexels, our own or supplied by the artist/label)
# AND a caption crediting them ("Photo: <name>, <licence>"). Any other picture is dropped from the page at build
# time and listed in the build log, so a scheduled task can't publish an uncredited press or news photo.
IMG_OK_HOSTS = ("i.discogs.com", "upload.wikimedia.org", "commons.wikimedia.org", "images.unsplash.com",
                "cdn.pixabay.com", "pixabay.com", "images.pexels.com")
IMG_CREDIT = re.compile(r"Photo:.*?(CC[ -]BY|CC0|public domain|Wikimedia|Unsplash|Pixabay|Pexels|Live Louder|"
                        r"courtesy|supplied|used with permission)", re.I | re.S)
def safe_story_images(st):
    def fix(m):
        fig = m.group(0)
        src = (re.search(r'<img[^>]+src="([^"]+)"', fig) or [None, ""])[1]
        host = re.sub(r"^https?://([^/]+)/.*$", r"\1", src) if src.startswith("http") else ""
        cover = host == "i.discogs.com"
        credited = bool(IMG_CREDIT.search(re.sub(r"<[^>]+>", " ", fig)))
        ok = cover or (credited and (host in IMG_OK_HOSTS or src.startswith("/img/")))
        if not ok:
            print(f"image rule: dropped a picture from story '{st.get('slug')}' ({src[:80]})")
        return fig if ok else ""
    st["body"] = re.sub(r"<figure\b.*?</figure>", fix, st.get("body", ""), flags=re.S)
    parts = re.split(r"(<figure\b.*?</figure>)", st["body"], flags=re.S)
    for i_ in range(0, len(parts), 2):  # text outside figures: a bare <img> has no caption, so only covers may stay
        parts[i_] = re.sub(r"<img\b[^>]*>", lambda m: m.group(0) if "i.discogs.com" in m.group(0) else
                           (print(f"image rule: dropped an uncaptioned picture from story '{st.get('slug')}'") or ""), parts[i_])
    st["body"] = "".join(parts)
    return st
stories = [safe_story_images(x) for x in stories]
# A story with "publish_on" in the future is a draft: it gets a hidden preview page (not linked, not in Google) until that date.
held_stories = [x for x in stories if x.get("publish_on", "") > dt.date.today().isoformat()]
stories = [x for x in stories if x not in held_stories]
news = sorted(json.loads((ROOT / "data/news.json").read_text()), key=lambda n: n["date"], reverse=True)
# New Zealand's own news (data/nz/news.json, same format; written by tasks/news/New_Zealand.md) only appears on livelouder.co.nz.
# "instead_of": the slug of an Australian article on the same subject, which then drops off the New Zealand lists.
_nzn = ROOT / "data/nz/news.json"
nz_news = [dict(n, nz=True) for n in json.loads(_nzn.read_text())] if _nzn.exists() else []
# News review hold (defamation safety). From 15 Dec 2026, a brief about lawsuits, allegations,
# arrests, court cases or similar isn't published until Mick approves it. Held briefs go to
# site/email/held-news.json; netlify/functions/news-held-email.mjs emails Mick each morning with
# a review button (news-review.mjs), and his choice is saved into data/news.json by the
# "News decision" GitHub Action ("approved": true publishes it, "rejected": true keeps it off).
# Briefs still waiting after 7 days drop off the list and are never published.
NEWS_HOLD_FROM = "2026-12-15"
NEWS_RISK = re.compile(
    r"\b(sues|sued|suing|to sue|lawsuits?|legal action|class action|alleg\w*|accus\w*|charged with|"
    r"arrested|convicted|pleaded (?:guilty|not guilty)|jailed|sentenced|assault\w*|harass\w*|"
    r"misconduct|abus(?:e|ed|ive)|fraud\w*|defam\w*|restraining order|under investigation|"
    r"police (?:said|say|are|were|have|investigat\w*)|in court|court case|court hearing|"
    r"(?:federal|district|high|supreme|magistrates|local) court|testif\w*|settlement)\b", re.I)
def news_risk(n):
    text = re.sub(r"<[^>]+>", " ", n.get("title", "") + " " + n.get("body", ""))
    return sorted({m.group(0).lower() for m in NEWS_RISK.finditer(text)})
news = [n for n in news if not n.get("rejected")]
held_news = [n for n in news if n["date"] >= NEWS_HOLD_FROM and not n.get("approved") and news_risk(n)]
news = [n for n in news if n not in held_news]
nz_news = [n for n in nz_news if not n.get("rejected")]
_nz_held = [n for n in nz_news if not n.get("approved") and news_risk(n)]
nz_news = sorted([n for n in nz_news if n not in _nz_held], key=lambda n: n["date"], reverse=True)
held_news += _nz_held   # reviewed by Mick in the same email
AU_ONLY_NEWS = []
if NZ:
    # The order on livelouder.co.nz: New Zealand's own stories and any that mention New Zealand first, then music news from
    # anywhere, with Australian tours, festivals, charts and radio in their own list at the bottom of the News page.
    # Newer still beats older within reason: each kind is held back by a few days rather than sorted strictly by kind.
    _NZ_IN = re.compile(r"New Zealand|Aotearoa|\bNZ\b|Auckland|Wellington|Christchurch|Dunedin|Queenstown|Tauranga")
    _AU_IN = re.compile(r"\bARIA\b|triple j|Double J|Triple R|Like A Version|Austral|\bABC\b|Aussie|NSW|Sydney|Melbourne|Brisbane|Perth|Adelaide|Hobart|Darwin|Canberra")
    def _news_kind(n):
        if n.get("nz"): return 0
        t_ = re.sub(r"<[^>]+>", " ", n["title"] + " " + n["body"]).replace("AU/NZ", "")
        if _NZ_IN.search(t_): return 1
        return 3 if n["tag"] in ("Tour", "Live", "Festival") or _AU_IN.search(n["title"]) or len(_AU_IN.findall(t_)) > 1 else 2
    _gone = {n.get("instead_of") for n in nz_news}
    news = nz_news + [n for n in news if n["slug"] not in _gone]
    _nk = {n["slug"]: _news_kind(n) for n in news}
    news.sort(key=lambda n: (dt.date.fromisoformat(n["date"]) - dt.timedelta(days=(0, 2, 6, 0)[_nk[n["slug"]]])).isoformat(), reverse=True)
    AU_ONLY_NEWS = [n for n in news if _nk[n["slug"]] == 3]
    news = [n for n in news if _nk[n["slug"]] != 3]
fests = json.loads((ROOT / "data/festivals.json").read_text())
if NZ: fests = [f_ for f_ in fests if f_.get("dates") and max(x_[0] for x_ in f_["dates"]) >= TODAY_S]
picks_all = json.loads((ROOT / "data/picks.json").read_text()) if (ROOT / "data/picks.json").exists() else []
picks_all.sort(key=lambda x: x["date"], reverse=True)
pick = picks_all[0] if picks_all and picks_all[0]["date"] >= (TODAY.date() - dt.timedelta(days=14)).isoformat() else None
VENUE_WEB = json.loads((ROOT / "data/venue_websites.json").read_text()) if (ROOT / "data/venue_websites.json").exists() else {}
vguides = json.loads((ROOT / "data/venue_guides.json").read_text()) if (ROOT / "data/venue_guides.json").exists() else {}
tm = feed.fetch(ROOT)

shows = []
for t in tours:
    for row_ in t["dates"]:
        dd, c, v = row_[:3]
        tk_ = (row_[3] if len(row_) > 3 and row_[3] else "") or t.get("tickets", "")
        shows.append({"id": f"c-{slug(t['artist'])}-{dd}-{slug(c)}", "artist": t["artist"], "event": t["tour"],
                      "support": [t["support"]] if t.get("support") else [], "date": dd, "time": (t.get("times") or {}).get(dd, ""), "venue": v,
                      "suburb": c, "city": c, "state": CITY_STATE.get(c, ""), "url": tk_ or t["source"], "info": t["source"], "image": "",
                      "genre": t.get("genre", ""), "onsale": "", "presales": [], "status": "sold out" if t.get("soldout") else "", "src": "curated"})

# ---------------------------------------------------------------- ticket links (Nov 2026)
# "Tickets" must go where you can actually buy. Listing sites (Songkick, JamBase, AllEvents...) and news articles are
# not ticket links: those gigs show "Details" to our own gig page instead. Tixel is resale, so it's labelled as such.
RESALE_HOSTS = ("tixel.com", "viagogo.com", "viagogo.com.au", "stubhub.com", "stubhub.com.au", "twickets.live", "ticketswap.com")
INFO_HOSTS = ("songkick.com", "jambase.com", "allevents.in", "musick.com.au", "tasguide.com.au", "pubsandevents.com.au", "russh.com",
              "bandsintown.com", "concertarchives.org", "setlist.fm", "whatson.com.au", "eventbrite.com/d/", "timeout.com", "themusic.com.au",
              "musicfeeds.com.au", "rollingstone.com", "au.rollingstone.com", "variety.com", "au.variety.com", "theaureview.com", "happymag.tv",
              "abc.net.au", "beat.com.au", "tonedeaf.thebrag.com", "thebrag.com", "concertful.com", "songkick.net", "facebook.com",
              "instagram.com", "visitnsw.com", "visitvictoria.com", "concerty.com", "ents24.com", "livemusic.com.au", "gigguide.com.au",
              "ma.to", "entertainmentcairns.com", "sydneymusic.net", "southcoastfm.au", "southcoastfm.com.au", "visitbroome.com.au", "visitmorningtonpeninsula.org", "mackayandwhitsundaylife.com")
def link_host(u):
    m_ = re.match(r"https?://([^/]+)", u or "")
    return re.sub(r"^www\.", "", m_.group(1).lower()) if m_ else ""
def link_kind(u):
    """'tickets' (buy here), 'resale', or 'info' (a listing or news page, not somewhere to buy)."""
    h = link_host(u)
    if not h: return "info"
    if any(h == x or h.endswith("." + x) for x in RESALE_HOSTS): return "resale"
    if any(h == x or h.endswith("." + x) for x in INFO_HOSTS): return "info"
    if h == "undertheradar.co.nz" and "/ticket/" not in u: return "info"   # its gig listings; only its /ticket/ pages sell
    return "tickets"
def add_utm(u, campaign="gig"):
    """Tag outbound ticket links so sellers' and venues' own dashboards show the sale came from Live Louder."""
    if not u or link_kind(u) == "info":
        return u
    if "utm_source=" in u:
        return impact_link(u, campaign)
    base, frag = (u.split("#", 1) + [""])[:2]
    tagged = f'{base}{"&" if "?" in base else "?"}utm_source=livelouder&utm_medium=referral&utm_campaign={campaign}'
    tagged += f"#{frag}" if frag else ""
    return impact_link(tagged, campaign)

# Ticketek affiliate program (Impact, approved 15 Dec 2026): Ticketek ticket links go through Live Louder's
# Impact tracking link so ticket sales earn commission. subId1 records which part of the site sent the click.
IMPACT_TICKETEK = "https://ticketekau.pxf.io/c/8359723/1070554/13713"
IMPACT_PROPERTY = "9249738"  # livelouder.com.au, as registered in Impact
def impact_link(u, campaign="gig"):
    h = link_host(u)
    if not (h == "ticketek.com.au" or h.endswith(".ticketek.com.au")) or h.startswith("marketplace."):
        return u
    return f"{IMPACT_TICKETEK}?u={quote(u, safe='')}&partnerpropertyid={IMPACT_PROPERTY}&subId1={quote(campaign, safe='')}"
# Catches any Ticketek link that didn't go through add_utm (news stories, venue pages and so on).
TICKETEK_LINK = re.compile(r'href="(https://(?:[a-z0-9-]+\.)*ticketek\.com\.au[^"]*)"')
_vs = json.loads((ROOT / "data/venue_sources.json").read_text()) if (ROOT / "data/venue_sources.json").exists() else []
VENUE_SITES = {(re.sub(r"[^a-z0-9]", "", x.get("venue", "").lower()), x.get("city", "")): x.get("url", "") for x in _vs if x.get("url")}

# Gigs sent in through the "Submit a gig" form (pulled from Netlify Blobs by the keep-cache plugin).
# They go live automatically when the ticket link is on a real ticketing site and the details check out;
# anything else is held back.
TRUSTED_TICKETS = ("ticketek.co.nz", "ticketmaster.co.nz", "moshtix.co.nz", "eventfinda.co.nz", "undertheradar.co.nz", "iticket.co.nz", "oztix.com.au", "moshtix.com.au", "ticketmaster.com.au", "ticketek.com.au", "humanitix.com", "eventbrite.com",
                   "eventbrite.com.au", "trybooking.com", "megatix.com.au", "dice.fm", "ticketebo.com.au", "stickytickets.com.au",
                   "eventfinda.com.au", "ticketfairy.com", "showclix.com", "tix.com.au", "livenation.com.au", "frontiertouring.com",
                   "teglive.com.au", "chuggentertainment.com", "secretsounds.com", "destroyalllines.com", "handsometours.com",
                   "premier.ticketek.com.au", "qtix.com.au", "ticketsearch.com", "eventflo.io", "venuetix.com.au", "tickets.oztix.com.au")
_gm = ROOT / "netlify/lib/gigs.mjs"   # the "gig submitted" email has its own copy of this list
if _gm.exists() and set(re.findall(r'"([^"]+)"', re.search(r"TRUSTED = \[(.*?)\]", _gm.read_text(), re.S).group(1))) != set(TRUSTED_TICKETS):
    print("gig submissions: TRUSTED in netlify/lib/gigs.mjs differs from TRUSTED_TICKETS, update it")
def venue_link(s):
    """True when a gig's link is the venue's own site (no online tickets found): set by the venue gig finder as
    "linktype": "venue". Ignored once a seller sweep has swapped in a real ticket seller's page."""
    if s.get("linktype") != "venue" or link_kind(s.get("url", "")) != "tickets":
        return False
    h = link_host(s.get("url", ""))
    return not any(h == t or h.endswith("." + t) for t in TRUSTED_TICKETS + ("oztix.com.au", "moshtix.com.au", "humanitix.com", "ticketek.com.au", "ticketmaster.com.au", "axs.com", "dice.fm"))
subs = json.loads((ROOT / "data/gig_submissions.json").read_text()) if (ROOT / "data/gig_submissions.json").exists() else []
# Gigs venues emailed in that Mick has approved (tasks/email/gig_emails.md). Added here only after his OK, so no trusted-seller check.
_gem = ROOT / "data/gigs_emailed.json"
subs = [{k_: v_ for k_, v_ in x.items() if k_ != "ok"} for x in subs]
if _gem.exists():
    subs += [dict(x, ok=True) for x in json.loads(_gem.read_text()) if x.get("date", "") >= TODAY_S]
sub_ok, sub_held, per_sender = [], [], {}
subs = [x for x in subs if (x.get("state") == "NZ") == NZ]
limit_day = (TODAY.date() + dt.timedelta(days=550)).isoformat()
# Held gigs Mick has OK'd (artist and date): published even though the link isn't a trusted ticket seller's.
_gap = ROOT / "data/gigs_approved.json"
APPROVED_SUBS = {(slug(x["artist"]), x["date"]) for x in json.loads(_gap.read_text())} if _gap.exists() else set()
for x in sorted(subs, key=lambda x: x.get("received", "")):
    url = re.sub(r"([?&])fbclid=[^&#]*&?", r"\1", x.get("ticket_url", "")).rstrip("?&")   # Facebook's tracking tag
    host = re.sub(r"^www\.", "", (re.match(r"https://([^/]+)", url) or [None, ""])[1].lower())
    city = x.get("city", "")
    if city not in CITY_STATE:
        city = x.get("town", "").strip().title()
    state = CITY_STATE.get(city) or x.get("state", "")
    per_sender[x.get("email_hash", "")] = per_sender.get(x.get("email_hash", ""), 0) + 1
    ok = (re.fullmatch(r"\d{4}-\d{2}-\d{2}", x.get("date", "")) and TODAY_S <= x["date"] <= limit_day
          and ((x.get("ok") and host) or any(host == h or host.endswith("." + h) for h in TRUSTED_TICKETS) or (slug(x.get("artist", "")), x["date"]) in APPROVED_SUBS)
          and 1 < len(x.get("artist", "")) < 80 and 1 < len(x.get("venue", "")) < 100 and city and state
          and (x.get("ok") or per_sender[x.get("email_hash", "")] <= 30) and not re.search(r"https?://|<|>", x["artist"] + x["venue"]))
    if not ok:
        sub_held.append(x)
        continue
    tm_time = x.get("time", "") if re.fullmatch(r"\d{2}:\d{2}", x.get("time", "")) else ""
    sub_ok.append({"id": f"s-{slug(x['artist'])}-{x['date']}-{slug(city)}", "artist": x["artist"].strip(), "event": "",
                   "support": [x["support"].strip()] if x.get("support", "").strip() else [], "date": x["date"], "time": tm_time,
                   "venue": x["venue"].strip(), "suburb": city, "city": city, "state": state, "url": url, "image": "",
                   "genre": x.get("genre", ""), "onsale": "", "presales": [], "status": "", "src": "submitted"})
tm_keys = {(slug(s["artist"]), s["date"], s["city"]) for s in tm}
shows = [s for s in shows if (slug(s["artist"]), s["date"], s["city"]) not in tm_keys] + tm
have_keys = {(slug(s["artist"]), s["date"], s["city"]) for s in shows}
shows += [s for s in sub_ok if (slug(s["artist"]), s["date"], s["city"]) not in have_keys]
# Gigs found on venue and ticketing pages by the daily venue gig finder task (data/gigs_found.json).
found = json.loads((ROOT / "data/gigs_found.json").read_text()) if (ROOT / "data/gigs_found.json").exists() else []
for _g in found:
    if _g.get("url"): _g["url"] = real_ticket(_g["url"], _g.get("city", ""))
    # Some venues' pages still give http:// links. Those gigs count too (until Jan 2027 they were silently left out); the big sellers all have https.
    if re.match(r"http://www\.(ticketmaster\.(com\.au|co\.nz)|songkick\.com)/", _g.get("url", "")): _g["url"] = "https" + _g["url"][4:]
have_keys = {(slug(s["artist"]), s["date"], s["city"]) for s in shows}
n_found = 0
for x in found:
    try:
        if not (x.get("artist") and x.get("venue") and x.get("city") and x.get("url", "").startswith(("https://", "http://"))
                and re.fullmatch(r"\d{4}-\d{2}-\d{2}", x.get("date", "")) and x["date"] >= TODAY_S):
            continue
        k = (slug(x["artist"]), x["date"], x["city"])
        if k in have_keys:
            continue
        have_keys.add(k)
        shows.append({"id": f"f-{slug(x['artist'])}-{x['date']}-{slug(x['city'])}", "artist": x["artist"].strip(), "event": "",
                      "support": [x["support"].strip()] if x.get("support", "").strip() else [], "date": x["date"],
                      "time": x.get("time", "") if re.fullmatch(r"\d{2}:\d{2}", x.get("time", "")) else "", "venue": x["venue"].strip(),
                      "suburb": x.get("suburb") or x["city"], "city": x["city"], "state": x.get("state") or CITY_STATE.get(x["city"], ""),
                      "url": x["url"], "info": x.get("info", ""), "image": "", "genre": x.get("genre", ""), "onsale": "", "presales": [],
                      "status": "sold out" if x.get("soldout") else "", "src": "found", "linktype": x.get("linktype", ""),
                      "price": x.get("price", "")})
        n_found += 1
    except Exception as ex:
        print("gigs_found: skipped a row", ex)
if NZ:
    _nzgeo = {(slug(x.get("venue", "")), x.get("city", "")): x for x in _vs if x.get("lat")}
    for s_ in shows:
        x = _nzgeo.get((slug(s_["venue"]), s_["city"]))
        if x: s_["lat"], s_["lon"] = x["lat"], x["lon"]
# Show names that aren't artists ("A Christmas Concert", "NYE 2026") are sorted out here; see src/artist_clean.py.
SORTER = artist_clean.Sorter(ROOT)
ART_KIND = SORTER.apply(shows, slug)
# The same gig can arrive twice (two sources, or two spellings that the tidy-up above has now merged). Keep one per
# artist, venue, day and start time; drop a copy with no time when the same gig is also listed with one.
_gk = lambda s_: (slug(s_["artist"]), slug(s_["venue"] + "-" + s_["city"]), s_["date"])
_seen_g, _kept, _first, DUP_GIGS = {}, [], {}, []   # DUP_GIGS: (dropped show, kept show) for redirects
for s_ in shows:
    k_ = _gk(s_) + ((s_.get("time") or "").strip(),)
    if k_ not in _seen_g:
        _seen_g[k_] = s_; _kept.append(s_)
        if k_[3]: _first.setdefault(k_[:3], s_)
    else:
        DUP_GIGS.append((s_, _seen_g[k_]))
_timed = {k_[:3] for k_ in _seen_g if k_[3]}
_n0 = len(shows)
shows[:] = [s_ for s_ in _kept if (s_.get("time") or "").strip() or _gk(s_) not in _timed]
DUP_GIGS += [(s_, _first[_gk(s_)]) for s_ in _kept if not (s_.get("time") or "").strip() and _gk(s_) in _timed]
print(f"duplicate gigs removed: {_n0 - len(shows)}")
# Same gig listed under two names ("Peter Garrett" and "Peter Garrett & The Alter Egos"), or one bill split into a listing per act.
# The ticket link is the event id: same day + same venue + the same event-specific link = one gig. A link counts as
# event-specific when it's used on that one date only (a venue's general What's-on page covers many dates).
# Weaker match without a shared link: same venue, day and start time, and one name contains the other.
try: _fans = {k_: (v_ or {}).get("fans", 0) or 0 for k_, v_ in json.loads((ROOT / "data/deezer.json").read_text()).items() if isinstance(v_, dict)}
except Exception: _fans = {}
try: _fans = {k_: v_ for k_, v_ in _fans.items() if slug(k_) not in {slug(n_) for n_ in json.loads((ROOT / "data/deezer_wrong.json").read_text()).get("names", [])}}
except Exception: pass
_n_by_slug = {}
for s_ in shows: _n_by_slug[slug(s_["artist"])] = _n_by_slug.get(slug(s_["artist"]), 0) + 1
def _lnk(u_):   # one event's ticket link however it was copied: no query, no trailing slash or "/tickets"
    return re.sub(r"/tickets?$", "", (u_ or "").split("?")[0].split("#")[0].rstrip("/"), flags=re.I)
_url_dates = {}
for s_ in shows:
    u_ = _lnk(s_.get("url"))
    if u_: _url_dates.setdefault(u_, set()).add(s_["date"])
def _ev_link(s_):
    u_ = _lnk(s_.get("url"))
    return u_ if u_ and len(_url_dates.get(u_, ())) == 1 and _urlparse(u_).path.strip("/") else ""
_JUNKNAME = re.compile(r"press image|\b\d{3,4}\s*x\s*\d{3,4}\b|\bFB$|\bAlt$|^an evening$", re.I)
def _rank(s_):   # who heads the merged gig: a real act over an event label or scraped junk, then Deezer following, then listings elsewhere, then fuller name
    f_ = _fans.get(s_["artist"], 0)
    return (ART_KIND.get(slug(s_["artist"])) != "e", not _JUNKNAME.search(s_["artist"]), f_ > 0, f_, _n_by_slug.get(slug(s_["artist"]), 0), len(s_["artist"]))
_par = {}   # union-find over listings that are the same gig
def _root(x_):
    while _par.get(x_, x_) != x_: x_ = _par[x_]
    return x_
def _join(a_, b_): _par[_root(id(a_))] = _root(id(b_))
_by_link, _by_day = {}, {}
_VSTOP = {"the", "hotel", "bar", "club", "room", "theatre", "music", "hall", "live", "lounge", "venue", "centre", "center", "and"}
def _vwords(s_): return {w_ for w_ in slug(s_["venue"]).split("-") if len(w_) > 3 and w_ not in _VSTOP}
for s_ in shows:
    if artist_clean.not_a_gig(s_["artist"]): continue   # dropped further down anyway; never let one head a merged gig
    l_ = _ev_link(s_)
    if l_:   # same event link on the same day in the same city: one gig, even if the venue is spelt differently
        k_ = (s_["date"], s_["city"], l_)
        if k_ in _by_link: _join(s_, _by_link[k_])
        else: _by_link[k_] = s_
    _by_day.setdefault((s_["date"], s_["city"]), []).append(s_)
# Without a shared link: same day and city, one act's name inside the other's ("William Crighton" / "William Crighton &
# Beans On Toast"), same venue (or venue names sharing a real word: "The Baroque Room" / "Baroque Room (Carrington
# Hotel)"), and the same start time or one of them without a time.
import difflib as _difflib
def _nk(x_): return re.sub(r"^the-", "", slug(re.sub(r"\([^)]*\)", "", x_)))   # "The Kings of Country Rock", "Flook (UK/Ireland)"
_SESS = re.compile(r"\b(matinee|early|evening|late|session|afternoon)\b", re.I)
for g_ in _by_day.values():
    if len(g_) < 2: continue
    for i_, a_ in enumerate(g_):
        for b_ in g_[i_ + 1:]:
            x_, y_ = _nk(a_["artist"]), _nk(b_["artist"])
            if len(x_) <= 3 or len(y_) <= 3: continue
            # same act: identical, one inside the other, or a typo apart ("Surely Shirley" / "Surley Shirley")
            if not (x_ == y_ or x_ in y_ or y_ in x_ or _difflib.SequenceMatcher(None, x_, y_).ratio() >= 0.9): continue
            # same venue, or names sharing a real word that isn't the suburb or city ("Crowbar" / "Crowbar Brisbane",
            # but not "Brunswick Ballroom" / "Brunswick Artists' Bar"); and not an early and a late session
            place_ = set(slug(a_.get("suburb") or "").split("-")) | set(slug(a_["city"]).split("-")) | set(slug(b_.get("suburb") or "").split("-"))
            same_v_ = slug(a_["venue"]) == slug(b_["venue"]) or bool((_vwords(a_) & _vwords(b_)) - place_)
            if (_SESS.search(a_["venue"]) or _SESS.search(b_["venue"])) and slug(a_["venue"]) != slug(b_["venue"]): same_v_ = False
            ta_, tb_ = (a_.get("time") or "").strip(), (b_.get("time") or "").strip()
            if same_v_ and (ta_ == tb_ or not ta_ or not tb_): _join(a_, b_)
_groups = {}
for s_ in shows:
    _groups.setdefault(_root(id(s_)), []).append(s_)
_drop, MERGED_GIGS = set(), []
for g_ in _groups.values():
    if len(g_) < 2: continue
    head_ = max(g_, key=_rank)
    for o_ in g_:
        if o_ is head_: continue
        so_, sh_ = slug(o_["artist"]), slug(head_["artist"])
        if not (so_ in sh_ or sh_ in so_) and ART_KIND.get(so_) != "e" and not _JUNKNAME.search(o_["artist"]):   # another act on the bill: keep as support
            head_["support"] = list(dict.fromkeys((head_.get("support") or []) + [o_["artist"]] + [x_ for x_ in (o_.get("support") or []) if slug(x_) != sh_]))
        for f_ in ("time", "url", "image", "genre", "onsale", "info"):
            if not head_.get(f_) and o_.get(f_): head_[f_] = o_[f_]
        _drop.add(id(o_)); DUP_GIGS.append((o_, head_)); MERGED_GIGS.append((o_["artist"], head_["artist"], head_["venue"], head_["date"]))
if _drop:
    shows[:] = [s_ for s_ in shows if id(s_) not in _drop]
    json.dump(MERGED_GIGS, open("/tmp/merged.json", "w")) if os.environ.get("LL_DEBUG_MERGE") else None
    print(f"same gig under two listings merged: {len(_drop)} (e.g. {'; '.join(f'{a_} into {b_}' for a_, b_, _v, _d in MERGED_GIGS[:6])})")
SESSIONS = {}   # several sessions on one day (festival-style time slots): their pages put the time in the title
for s_ in shows: SESSIONS[_gk(s_)] = SESSIONS.get(_gk(s_), 0) + 1
print("artist names: {renamed} tidied, {merged} merged, {event} events, {tribute} tribute acts".format(**SORTER.counts))
# Not gigs (happy hours, kids' discos, expos, courses...: artist_clean.NOT_GIG_RX, plus names listed by hand)
_ng_hand = set()
try:
    _ng_hand = {artist_clean._slug(n) for n in json.loads((ROOT / "data/artist_kinds.json").read_text()).get("not_gig", [])}
except Exception:
    pass
_ng = [s_ for s_ in shows if artist_clean.not_a_gig(s_["artist"], _ng_hand)]
if _ng:
    shows = [s_ for s_ in shows if not artist_clean.not_a_gig(s_["artist"], _ng_hand)]
    print(f"not gigs removed: {len(_ng)} ({', '.join(sorted({s_['artist'] for s_ in _ng})[:12])})")
# A 5–6:59am start is a listing slip for an evening time (Bar Open lists its 6:30pm sets as "6:30"): read it as pm.
_am = 0
for s_ in shows:
    if re.fullmatch(r"0[56]:\d\d", s_.get("time") or ""):
        s_["time"] = f"{int(s_['time'][:2]) + 12}:{s_['time'][3:]}"; _am += 1
if _am: print(f"early-morning start times read as evening: {_am}")
# 11:59pm is a stand-in some sellers use for "time not set" (Pond at The Triffid): show it as time to be confirmed.
for s_ in shows:
    if (s_.get("time") or "") == "23:59": s_["time"] = ""
# Names as sellers write them use " - "; the site style is a spaced en dash. Slugs and addresses don't change (slug() drops both).
# Support lines also get split when a seller crams a whole bill into one (" - " between 3+ acts), and lose listing junk
# like "Dec 20 - Free Entry" or "Saturday DEC 19th".
_JUNK = re.compile(r"^(?:free entry|free|(?:mon|tue|wed|thu|fri|sat|sun)[a-z]*(?: (?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]* \d{1,2}(?:st|nd|rd|th)?)?|"
                   r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]* \d{1,2}(?:st|nd|rd|th)?|\*?night \d\*?|australia|cleveland)$", re.I)
def _dash(x): return re.sub(r"\s+-\s+", " – ", x or "").strip()
def _clean_support(xs):
    out = []
    for x in xs or []:
        x = re.sub(r"^starring\s+", "", (x or "").strip(), flags=re.I)
        x = re.sub(r"\s+(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]* \d{1,2}(?:st|nd|rd|th)?(?=\s+-\s+|$)", "", x, flags=re.I)
        x = re.sub(r"\s*\*night \d\*", "", x, flags=re.I)
        parts = [p_.strip() for p_ in re.split(r"\s+-\s+", x) if p_.strip()]
        parts = [p_ for p_ in parts if not _JUNK.match(p_)] or parts[:1]
        if len(parts) >= 3:
            out += [p_.title() if p_.isupper() and len(p_) > 4 else p_ for p_ in parts]
        else:
            out.append(" – ".join(parts))
    return list(dict.fromkeys(o_ for o_ in out if o_))
for s_ in shows:
    s_["artist"] = _dash(s_["artist"]); s_["venue"] = _dash(s_["venue"])
    if (s_.get("suburb") or "").isupper() and len(s_["suburb"]) > 3: s_["suburb"] = s_["suburb"].title()   # "CURRUMBIN" -> "Currumbin"
    if isinstance(s_.get("support"), list): s_["support"] = _clean_support(s_["support"])
_past_src = [s for s in shows if s["date"] < TODAY_S and s.get("id")]
shows = [s for s in shows if s["date"] >= TODAY_S]
shows.sort(key=lambda s: (s["date"], s["time"] or "99", s["artist"].lower()))

curated = {slug(t["artist"]): t for t in tours}
artists = {}
for s in shows:
    a = artists.setdefault(slug(s["artist"]), {"name": s["artist"], "slug": slug(s["artist"]), "shows": [], "image": "", "genre": ""})
    a["shows"].append(s)
    a["image"] = a["image"] or s["image"]
    a["genre"] = a["genre"] or s["genre"]
for k, t in curated.items():
    artists.setdefault(k, {"name": t["artist"], "slug": k, "shows": [], "image": "", "genre": t.get("genre", "")})
for a in artists.values():
    a["tour"] = curated.get(a["slug"])
    a["kind"] = ART_KIND.get(a["slug"]) or SORTER.kind_of(a["name"])
    a["cities"] = sorted({s["city"] for s in a["shows"]})
    a["genre"] = a["genre"] or (a["tour"] or {}).get("genre", "")
if NZ:   # Tours nobody has to type in: an act playing two or more New Zealand towns, or one show here within three weeks of dates
         # in Australia (most overseas tours only do Auckland). data/nz/tours.json adds the notes, support acts and on-sale times.
    _aug, _aut = {}, {}
    for _r in (json.loads((ROOT / "data/au_gigs.json").read_text()) if (ROOT / "data/au_gigs.json").exists() else []): _aug.setdefault(_r[3], []).append(_r[0])
    for _t in (json.loads((ROOT / "data/au_tours.json").read_text()) if (ROOT / "data/au_tours.json").exists() else []): _aut[slug(_t["artist"])] = _t
    _diff = set(json.loads((ROOT / "data/nz/same_artist.json").read_text()).get("different", []))
    _not = set(json.loads((ROOT / "data/nz/same_artist.json").read_text()).get("not_tours", []))   # club nights, tributes
    _addd = {}
    for _g in found: _addd[slug(_g.get("artist", ""))] = min(_addd.get(slug(_g.get("artist", "")), "9999"), _g.get("added") or "9999")
    _day = dt.date.fromisoformat
    for a in artists.values():
        if a["tour"] or a["kind"] != "artist" or not a["shows"] or a["slug"] in _not: continue
        _near = a["slug"] not in _diff and any(abs((_day(x_) - _day(s_["date"])).days) <= 21 for x_ in _aug.get(a["slug"], []) for s_ in a["shows"])
        if len(a["cities"]) < 2 and not _near: continue
        _at = _aut.get(a["slug"]) if _near else None
        _n = (_at or {}).get("tour", "")
        if not _n or re.search(r"\||new zealand|perth|brisbane|tasmania|adelaide|austral|\baus\b|\bAU\b|national|sydney|melbourne|sideshow|east coast|regional|headline|debut|first|farewell|biggest", _n, re.I):
            _n = "New Zealand tour" if len(a["cities"]) > 1 else "Live in New Zealand"
        a["tour"] = {"artist": a["name"], "tour": _n, "support": "", "note": "", "source": "", "tickets": "", "dates": [], "auto": True,
                     "genre": a["genre"] or (_at or {}).get("genre", ""), "added": (lambda x_: "" if x_ == "9999" else x_)(_addd.get(a["slug"], ""))}
        tours.append(a["tour"])

# Deezer players and photos: hand-picked artists first, then the busiest touring artists.
# Every artist with a gig gets looked up (touring acts first, then busiest first). Only new names are looked up,
# and the results are kept between builds (netlify/plugins/keep-cache), so each artist is checked once.
ranked = [a["name"] for a in artists.values() if a["tour"]] + \
         [a["name"] for a in sorted(artists.values(), key=lambda a: -len(a["shows"])) if not a["tour"] and a["kind"] != "event"]
_fest_acts = [n for f in fests for n in (f.get("headliners", []) + f.get("lineup", []))[:12]]
_fest_acts = [s_["artist"] for s_ in stories + held_stories if s_.get("artist")] + _fest_acts  # story acts too, so every story has a picture
_fest_acts = [n_["artist"] for n_ in news[:40] if n_.get("artist")] + _fest_acts  # and the acts in the latest news (homepage banner)
dz = feed.deezer_lookup(ranked + [n for n in dict.fromkeys(_fest_acts) if n not in set(ranked)], ROOT, limit=2500)  # up to ~5 min of new lookups; the 5-minute cap above still applies
# Deezer matches on name only, so a local band can pick up a famous namesake's fans and photo ("Tank" at a Newtown pub
# got the US singer). Drop a match when (a) it's on the hand list data/deezer_wrong.json, or (b) it claims a big
# following (50k+) for an act that isn't touring (not on Tours, under 3 dates in 2 cities) and only plays rooms where
# touring acts don't play. Dropped = no fans, photo or player for that name; everything that ranks by following uses dz.
try: DZ_WRONG = {slug(n_) for n_ in json.loads((ROOT / "data/deezer_wrong.json").read_text()).get("names", [])}
except Exception: DZ_WRONG = set()
_tour_set = {slug(t_["artist"]) for t_ in tours}
_reach0 = {}
for s_ in shows:
    if s_["date"] >= TODAY_S: _reach0.setdefault(slug(s_["artist"]), set()).add((s_["date"], s_["city"]))
def _is_touring(k_):
    r_ = _reach0.get(k_, set())
    return k_ in _tour_set or (len(r_) >= 3 and len({c_ for _d, c_ in r_}) >= 2)
_tour_rooms = {}
for s_ in shows:
    if _is_touring(slug(s_["artist"])): _tour_rooms.setdefault(slug(s_["venue"] + "-" + s_["city"]), set()).add(slug(s_["artist"]))
_big_rooms = {v_ for v_, a_ in _tour_rooms.items() if len(a_) >= 2}
_rooms_of = {}
for s_ in shows: _rooms_of.setdefault(slug(s_["artist"]), set()).add(slug(s_["venue"] + "-" + s_["city"]))
_dz_drop = []
for n_ in list(dz):
    k_, f_ = slug(n_), ((dz.get(n_) or {}).get("fans", 0) or 0)
    # The automatic size check (b) also caught real acts on one-off dates (Fatboy Slim, Fat Freddy's Drop, Cookin' On 3
    # Burners), so for now only the hand list applies; the banner keeps its own touring-act rule.
    if k_ in DZ_WRONG:
        _dz_drop.append(f"{n_} ({f_:,})"); dz.pop(n_, None)
if _dz_drop: print(f"deezer matches not trusted (namesake of a bigger act): {len(_dz_drop)} ({', '.join(_dz_drop[:10])})")
REAL_PIC = re.compile(r"/images/artist/[0-9a-f]{20,}/")  # Deezer's blank placeholder has no picture id
# Some Deezer picture ids just show Deezer's grey silhouette. Known ones are listed in data/deezer_blank.json;
# new ones are found by downloading each new small photo once and comparing it with the silhouette
# (results kept between builds in data/deezer_checked.json). Those artists get a genre poster instead.
# Deezer sometimes swaps a real photo for the silhouette later (and sometimes only at one size), so photos that
# passed are checked again after 30 days, at both the small size and the 500px size the tiles use.
DZ_BLANK_SHA = "2efe9d6a7da99aee11e6a5373b8c07a1b4277adbb522465a5a4a846662b0cd68"
DZ_BLANK_SHA_500 = "06c767fe2f3f1eff9ef6f5126b627660a7e5c3e0c6e9caeb8e1799eee7e19a0e"
_dzb_path, _dzc_path = ROOT / "data/deezer_blank.json", ROOT / "data/deezer_checked.json"
_dzb = set(json.loads(_dzb_path.read_text()).get("blank", [])) if _dzb_path.exists() else set()
_dzc = json.loads(_dzc_path.read_text()) if _dzc_path.exists() else {}
_dzbig = set(json.loads(_dzb_path.read_text()).get("big_only", [])) if _dzb_path.exists() else set()
def _dz_id(u):
    m = re.search(r"/images/artist/([0-9a-f]{20,})/", u or "")
    return m.group(1) if m else ""
def _dz_check(ids, limit=300):
    import hashlib, urllib.request
    from concurrent.futures import ThreadPoolExecutor
    _old = (TODAY.date() - dt.timedelta(days=30)).isoformat()
    stale = lambda i: i not in _dzc or (_dzc[i] in (0, [0]) or (isinstance(_dzc[i], list) and not _dzc[i][0] and _dzc[i][1] < _old))
    todo = [i for i in dict.fromkeys(ids) if i and i not in _dzb and i not in _dzbig and stale(i)]
    todo = sorted(todo, key=lambda i: i in _dzc)[:limit]   # never-checked first
    if not todo or os.environ.get("NO_GEOCODE"):
        return
    def one(i):
        try:
            b = urllib.request.urlopen(f"https://cdn-images.dzcdn.net/images/artist/{i}/120x120-000000-80-0-0.jpg", timeout=10).read()
            if hashlib.sha256(b).hexdigest() == DZ_BLANK_SHA:
                return i, True
            b = urllib.request.urlopen(f"https://cdn-images.dzcdn.net/images/artist/{i}/500x500-000000-80-0-0.jpg", timeout=10).read()
            return i, hashlib.sha256(b).hexdigest() == DZ_BLANK_SHA_500
        except Exception:
            return i, None
    with ThreadPoolExecutor(12) as ex:
        res = list(ex.map(one, todo))
    for i, blank in res:
        if blank is not None:
            _dzc[i] = 1 if blank else [0, TODAY_S]
    _dzc_path.write_text(json.dumps(_dzc, separators=(",", ":")))
    print(f"deezer photos: checked {sum(1 for _, b in res if b is not None)} new, {sum(1 for _, b in res if b)} blank")
_lap("gigs loaded, deezer names")
_dz_check([_dz_id((dz.get(a["name"]) or {}).get("picture", "")) for a in artists.values() if dz.get(a["name"])] + [_dz_id((dz.get(n) or {}).get("picture", "")) for n in _fest_acts if dz.get(n)])
_dzb |= {i for i, b in _dzc.items() if b == 1}
_dzb -= _dzbig
def _dz_photo(pic_):
    """A Deezer photo the site can show, or "". For "big only" ids (only the 1000px photo is real; Faster Horses, Dec 2026)
    the 1000px photo goes through Netlify's image service at 600px, so nothing swaps it for a smaller (grey) Deezer size."""
    if not REAL_PIC.search(pic_ or "") or _dz_id(pic_) in _dzb:
        return ""
    if _dz_id(pic_) in _dzbig:
        big_ = re.sub(r"/\d+x\d+-", "/1000x1000-", pic_)
        # "?v=big": a fresh address on Deezer's network (the plain one can come back as the grey copy there)
        return "/.netlify/images?url=" + quote(big_ + "?v=big", safe="") + "&w=600&h=600&fit=cover"
    return pic_
for a in artists.values():
    hit = dz.get(a["name"])
    a["deezer"] = hit["id"] if hit else None
    pic_ = (hit or {}).get("picture", "")
    a["photo"] = a["image"] or _dz_photo(pic_)

# Acts still without a photo: a free-licence photo from Wikimedia Commons where Wikidata clearly knows them
# (src/wikiphotos.py). Each one is shown with its photographer and licence; all are listed on /photo-credits.html.
_lap("deezer photos")
import wikiphotos  # noqa: E402
_rank = {n: i for i, n in enumerate(ranked)}
WIKI = {}
try:
    WIKI = wikiphotos.fetch([(a["slug"], a["name"], a.get("deezer")) for a in sorted(artists.values(), key=lambda a: _rank.get(a["name"], 9e9))
                             if a["shows"] and not a["photo"] and a["kind"] != "event"],
                            ROOT / "data" / "wiki_photos.json", TODAY_S, limit=30 if NZ else 120, offline=bool(os.environ.get("NO_GEOCODE")))
except Exception as ex_:
    print("wiki photos skipped:", ex_)
for a in artists.values():
    w_ = WIKI.get(a["slug"])
    if w_ and not a["photo"]:
        a["photo"], a["credit"] = w_["img"], w_
_lap("wiki photos")
# "Is this your band?": photos, bios and links that artists sent and Mick approved (netlify/functions/band-*.mjs).
# Fetched each build and kept in data/band_submissions.json, so a failed fetch keeps the last good copy.
_bands_p = ROOT / "data" / "band_submissions.json"
BANDS = {}
if not os.environ.get("NO_GEOCODE"):
    try:
        import urllib.request as _ur
        _bj = json.loads(_ur.urlopen(_ur.Request("https://livelouder.com.au/.netlify/functions/band-approved", headers={"User-Agent": "LiveLouder build"}), timeout=20).read())
        if isinstance(_bj.get("artists"), dict):
            _bands_p.write_text(json.dumps(_bj["artists"], separators=(",", ":"), ensure_ascii=False))
    except Exception as ex_:
        print("band updates: using saved copy:", ex_)
try: BANDS = json.loads(_bands_p.read_text())
except Exception: BANDS = {}
# Pictures venues and bands emailed in that Mick has approved (src/gig_photo.py adds them). They beat the automatic ones;
# a photo from the band itself, just below, beats them.
_gph = ROOT / "data/gig_photos.json"
_gph_rows = json.loads(_gph.read_text()) if _gph.exists() else []
_gph_lost = []
for x in _gph_rows:
    a = artists.get(slug(x["artist"]))
    if not a or not (ROOT / "src/img/gigs" / x["photo"]).exists():
        _gph_lost.append(x["artist"])
        continue
    a["photo"], a["credit"] = "https://livelouder.com.au/img/gigs/" + x["photo"], {"sent": True, "by": x.get("credit", "")}
if _gph_rows:
    print(f"gig photos: {len(_gph_rows) - len(_gph_lost)} shown" + (f"; no act or file for: {', '.join(_gph_lost)}" if _gph_lost else ""))
for k_, b_ in BANDS.items():
    a = artists.get(k_)
    if not a:
        continue
    if b_.get("photo"):
        a["photo"], a["credit"] = b_["photo"], {"own": True, "by": b_.get("credit", "")}
    a["own_bio"], a["own_links"] = b_.get("bio", ""), {k2: v2 for k2, v2 in (b_.get("links") or {}).items() if v2}
print(f"band updates: {len(BANDS)} approved")
CREDIT_BY_IMG = {a["photo"]: a["credit"] for a in artists.values() if a.get("credit")}
def credit_html(url):
    """The credit line a Commons photo needs (photographer, licence, link), or nothing."""
    c_ = CREDIT_BY_IMG.get(url or "")
    if not c_:
        return ""
    if c_.get("sent"):
        return f'<p class="pcredit">Photo: {e(c_["by"])}</p>' if c_.get("by") else ""
    if c_.get("own"):
        return f'<p class="pcredit">Photo from the artist{(" · by " + e(c_["by"])) if c_.get("by") else ""}</p>'
    lic_ = f'<a href="{e(c_["lurl"])}" target="_blank" rel="noopener license">{e(c_["lic"])}</a>' if c_.get("lurl") else e(c_["lic"])
    return f'<p class="pcredit">Photo: <a href="{e(c_["page"])}" target="_blank" rel="noopener">{e(c_["by"])}</a>, {lic_}, via Wikimedia Commons</p>'

# setlist.fm and Discogs extras (only when their keys are set in Netlify)
_lap("band updates")
extra_names = ranked[:80]
SETS = extras.setlists(extra_names, ROOT)
_lap("setlists")
DISCOGS = extras.discogs(extra_names, ROOT)
_lap("discogs artists")
REL_DG = extras.discogs_releases([i for i in rels["items"] if i[0] == "2027" or i[0] >= (TODAY.date() - dt.timedelta(days=28)).isoformat()], ROOT)
for a in artists.values():
    a["setlist"] = (SETS.get(a["name"]) or {}).get("set")
    a["discogs"] = DISCOGS.get(a["name"]) or {}

# Genres people browse by. An artist's genre comes from the tour data or Ticketmaster first, then Discogs tags.
GENRES = [("Metal & heavy", r"metal|hardcore|thrash|doom|deathcore|djent|nu metal"),
          ("Punk", r"(?<!post-)(?<!post )punk|\bska\b|\bemo\b"),
          ("Hip hop & R&B", r"hip.?hop|rap\b|r&b|rnb|trap\b|grime"),
          ("Electronic & dance", r"electro|dance|house|techno|edm|trance|drum n bass|dubstep|synth.?wave|disco"),
          ("Country & folk", r"country|folk|americana|bluegrass|singer.?songwriter"),
          ("Soul, blues & jazz", r"soul|blues|jazz|gospel|funk"),
          ("Indie & alternative", r"indie|alternative|post.?punk|shoegaze|grunge|dream pop|lo.?fi|garage"),
          ("Pop", r"pop"),
          ("Rock", r"rock|psychedelic|britpop")]
def genre_bucket(text):
    t = (text or "").lower()
    for name, rx in GENRES:
        if re.search(rx, t):
            return name
    return ""
for a in artists.values():
    g = genre_bucket(a["genre"])
    if not g:
        votes = {}
        for tag, n in (a["discogs"].get("tags") or []):
            b = genre_bucket(tag)
            if b:
                votes[b] = votes.get(b, 0) + n
        g = max(votes, key=votes.get) if votes else ""
    a["gb"] = g
    a["gb_src"] = "data" if g else ""
# About half the gigs (mostly local acts) had no genre, so they were missing from genre pages, filters and the picks.
# Fill the gaps, most reliable first: Last.fm tags, a clear genre word in the act's name, the acts they share bills
# with, then what the venue mostly hosts. Guessed genres (bills, venue) are used for browsing but not shown on the
# artist's page as fact.
_need = [a for a in artists.values() if not a["gb"] and a["shows"] and a["kind"] != "event"]
# Tags come from MusicBrainz now (Last.fm made API keys Pro-only in Dec 2026). Tags Last.fm gave before that
# are still used (data/lastfm_tags.json, read only, no lookups); MusicBrainz tags win where both exist.
_lap("discogs releases")
_lf_old = followable.lastfm_tags([], ROOT, budget=0)
_mb = followable.mb_tags([a["name"] for a in sorted(_need, key=lambda a: -len(a["shows"]))], ROOT,
                         budget=0 if os.environ.get("NO_GEOCODE") else 15 if NZ else 40, max_secs=30 if NZ else 90)
_lap("musicbrainz genres")
_lf = {**_lf_old, **{k: v for k, v in _mb.items() if v.get("t")}}
_NAME_RX = re.compile(r"\b(jazz|blues|country|folk|bluegrass|metal|punk|hip ?hop|techno|reggae|soul|funk|swing|big band|rockabilly|grunge)\b", re.I)
_NAME_MAP = {"reggae": "Soul, blues & jazz", "swing": "Soul, blues & jazz", "big band": "Soul, blues & jazz", "rockabilly": "Rock"}
for a in _need:
    votes = {}
    for tag, n in ((_lf.get(a["name"]) or {}).get("t") or []):
        b = genre_bucket(tag)
        if b: votes[b] = votes.get(b, 0) + max(n, 1)
    if votes:
        a["gb"], a["gb_src"] = max(votes, key=votes.get), "lastfm"; continue
    m = _NAME_RX.search(a["name"])
    if m:
        w = m.group(1).lower()
        a["gb"], a["gb_src"] = _NAME_MAP.get(w) or genre_bucket(w), "name"
# share a bill with acts of a known genre
_bill = {}
for s_ in shows:
    names_ = [s_["artist"]] + list(s_.get("support") or [])
    for x_ in names_:
        for y_ in names_:
            if x_ != y_: _bill.setdefault(slug(x_), []).append(slug(y_))
for a in _need:
    if a["gb"]: continue
    votes = {}
    for k_ in _bill.get(a["slug"], []):
        g_ = (artists.get(k_) or {}).get("gb")
        if g_ and (artists.get(k_) or {}).get("gb_src") in ("data", "lastfm", "name"): votes[g_] = votes.get(g_, 0) + 1
    if votes: a["gb"], a["gb_src"] = max(votes, key=votes.get), "bill"
# what their venues mostly host (only venues with a clear lean: 4+ known acts, 60%+ one genre)
_vg = {}
for a in artists.values():
    if a["gb"] and a["gb_src"] in ("data", "lastfm", "name"):
        for s_ in a["shows"]: _vg.setdefault(slug(s_["venue"] + "-" + s_["city"]), {}).setdefault(a["gb"], set()).add(a["slug"])
_vlean = {}
for v_, d_ in _vg.items():
    tot_ = sum(len(x) for x in d_.values()); g_, xs_ = max(d_.items(), key=lambda kv: len(kv[1]))
    if tot_ >= 4 and len(xs_) / tot_ >= 0.6: _vlean[v_] = g_
for a in _need:
    if a["gb"]: continue
    votes = {}
    for s_ in a["shows"]:
        g_ = _vlean.get(slug(s_["venue"] + "-" + s_["city"]))
        if g_: votes[g_] = votes.get(g_, 0) + 1
    if votes: a["gb"], a["gb_src"] = max(votes, key=votes.get), "venue"
_gsrc = {}
for a in artists.values():
    if a["shows"] and a["kind"] != "event": _gsrc[a["gb_src"] or "none"] = _gsrc.get(a["gb_src"] or "none", 0) + 1
print("artist genres by source:", _gsrc)
GENRE_HUE = {g: (i * 41 + 8) % 360 for i, (g, _) in enumerate(GENRES)}
GENRE_LIST = [g for g, _ in GENRES if any(a["gb"] == g and a["shows"] for a in artists.values())]

def venue_slug(s): return slug(s["venue"] + "-" + s["city"])
def gig_path(s): return f"{'/nz' if NZ else ''}/gig/{slug(s['id'])}.html"
venues = {}
for s in shows:
    v = venues.setdefault(venue_slug(s), {"name": s["venue"], "city": s["city"], "suburb": s["suburb"], "state": s.get("state", ""), "shows": []})
    v["shows"].append(s)
    if s.get("lat") and not v.get("geo"):
        try: v["geo"] = [round(float(s["lat"]), 5), round(float(s["lon"]), 5)]
        except (TypeError, ValueError): pass
# Map positions for venues Ticketmaster didn't give us (OpenStreetMap lookup, cached).
_geo = extras.geocode({k: (v["name"], v["suburb"], v["city"], v["state"]) for k, v in venues.items() if not v.get("geo")}, ROOT,
                      limit=0 if os.environ.get("NO_GEOCODE") else 25 if NZ else 120)
for k, v in venues.items():
    if not v.get("geo") and _geo.get(k):
        v["geo"] = _geo[k]

city_count = {}
for s in shows:
    city_count[s["city"]] = city_count.get(s["city"], 0) + 1
MAIN_CITIES = [m[0] for m in feed.METROS if city_count.get(m[0])]
if NZ:
    MAIN_CITIES = [m[0] for i_, m in enumerate(feed.METROS) if i_ < 3 or city_count.get(m[0])]   # Auckland, Wellington and Christchurch always have a page
elif len(MAIN_CITIES) < 5:
    MAIN_CITIES = ["Sydney", "Melbourne", "Brisbane", "Adelaide", "Perth"]
_lap("venue map positions")
SC = scene.Scene(globals())  # Scene section: small-room tours, on the rise, labels (src/scene.py)
_lap("scene")
have_feed = bool(tm)

# ---------------------------------------------------------------- helpers
NAV = [("Gigs", "gigs/index.html"), ("Tours", "tours.html"), ("Festivals", "festivals/index.html"), ("Scene", "scene/index.html"), ("News", "news/index.html"), ("Vinyl", "out-soon.html")]
# The one menu (Dec 2026 menu overhaul): each header item opens one panel of plain columns. Every page has exactly one
# home here. There's no second menu bar under the header and no tabs on pages; a small "Section / Page" label above the
# page title says where you are. The footer lists the same things as the site map. (name, link, optional one-line note)
MEGA = {
    "gigs/index.html": [("Find a gig", [("Gig guide", "gigs/index.html", "Every gig in Australia"), ("This weekend", "this-weekend.html", ""),
                                        ("Tonight near me", "gigs/index.html?tonight=1", "Gigs around you tonight"), ("On sale soon", "on-sale.html", "Presales and on-sale times")]),
                        ("By city", [("Sydney", "gigs/sydney.html", ""), ("Melbourne", "gigs/melbourne.html", ""), ("Brisbane", "gigs/brisbane.html", ""),
                                     ("Adelaide", "gigs/adelaide.html", ""), ("Perth", "gigs/perth.html", ""), ("Regional towns", "gigs/regional.html", "")]),
                        ("Browse", [("Venues", "venues/index.html", ""), ("Genres", "genres/index.html", ""), ("Submit a gig", "submit-a-gig.html", "")])],
    "tours.html": [("Tours", [("All tours", "tours.html", "Every artist touring Australia"), ("Small-room tours", "scene/tours.html", "Up-and-coming Aussie acts on the road")]),
                   ("Artists", [("Artists A–Z", "artists/index.html", ""), ("Is this your band?", "your-band.html", "Add your photo and bio")])],
    "festivals/index.html": [("Festivals", [("All festivals", "festivals/index.html", "Line-ups, dates and tickets")])],
    "scene/index.html": [("Scene", [("Scene overview", "scene/index.html", "Up-and-coming Australian music"), ("Ones to Watch", "scene/ones-to-watch.html", "Our picks to see before they blow up"),
                                    ("Labels", "scene/labels/index.html", "Australian independent labels")])],
    "news/index.html": [("Read", [("Latest news", "news/index.html", ""), ("Stories", "stories/index.html", "Guides, interviews and longer reads")])],
    "out-soon.html": [("Vinyl", [("Out soon on vinyl", "out-soon.html", ""), ("Most wanted", "most-wanted.html", ""), ("Mick's picks", "picks.html", "")])]}
if NZ:   # same menu, with New Zealand's places under Gigs; the scene is Australian for now
    NAV = [n_ for n_ in NAV if n_[0] != "Scene"]
    MEGA.pop("scene/index.html")
    MEGA["tours.html"] = [("Tours", [("All tours", "tours.html", "Who's touring New Zealand")]), ("Artists", [("Artists A–Z", "artists/index.html", "")])]
    MEGA["gigs/index.html"] = [("Find a gig", [("Gig guide", "gigs/index.html", "Every gig in New Zealand"), ("This weekend", "this-weekend.html", ""),
                                               ("Tonight near me", "gigs/index.html?tonight=1", "Gigs around you tonight")]),
                               ("By city", [(c_, f"gigs/{slug(c_)}.html", "") for c_ in MAIN_CITIES[:5]] + [("Other towns", "gigs/regional.html", "")]),
                               ("Browse", [("Venues", "venues/index.html", ""), ("Submit a gig", "submit-a-gig.html", ""), ("Australian gigs", "@au/gigs/index.html", "")])]
elif NZ_LIVE:
    MEGA["gigs/index.html"][1][1].append(("New Zealand", "https://livelouder.co.nz/", "Auckland, Wellington, Christchurch and more"))
MEGA_PAGE = {h: (sec, n) for sec, cols in MEGA.items() for _, links in cols for n, h, _ in links}
# Pages that live under each menu item (for highlighting the menu, and the small sub-menu under the header).
NAV_GROUP = {"this-weekend.html": "gigs/index.html", "on-sale.html": "gigs/index.html", "genres/index.html": "gigs/index.html",
             "gigs/regional.html": "gigs/index.html", "venues/index.html": "gigs/index.html", "submit-a-gig.html": "gigs/index.html", "for-venues.html": "gigs/index.html",
             "artists/index.html": "tours.html", "scene/tours.html": "tours.html", "most-wanted.html": "out-soon.html", "picks.html": "out-soon.html",
             "stories/index.html": "news/index.html", "scene/ones-to-watch.html": "scene/index.html", "scene/labels/index.html": "scene/index.html",
             "your-band.html": "tours.html"}
SUBNAV = {"gigs/index.html": [("Gig guide", "gigs/index.html"), ("Tonight near me", "gigs/index.html?tonight=1"), ("This weekend", "this-weekend.html"), ("Regional", "gigs/regional.html"),
                              ("Venues", "venues/index.html"), ("On sale soon", "on-sale.html"), ("Genres", "genres/index.html"), ("Submit a gig", "submit-a-gig.html")],
          "tours.html": [("All tours", "tours.html"), ("Small-room tours", "scene/tours.html"), ("Artists A–Z", "artists/index.html")],
          "festivals/index.html": [("Festival map and guides", "festivals/index.html"), ("Regional gigs", "gigs/regional.html")],
          "out-soon.html": [("Out soon on vinyl", "out-soon.html"), ("Most wanted", "most-wanted.html"), ("Mick's picks", "picks.html")],
          "news/index.html": [("News", "news/index.html"), ("Stories", "stories/index.html"), ("Scene", "scene/index.html"), ("Ones to Watch", "scene/ones-to-watch.html"), ("Labels", "scene/labels/index.html")]}
# The drop-down under each header item: the ways people actually look for things.
if NZ:
    SUBNAV["gigs/index.html"] = [("Gig guide", "gigs/index.html"), ("Tonight near me", "gigs/index.html?tonight=1"), ("This weekend", "this-weekend.html"),
                                 ("Other towns", "gigs/regional.html"), ("Venues", "venues/index.html"), ("Submit a gig", "submit-a-gig.html")]
NAV_DROP = {"gigs/index.html": [("Gig guide", "gigs/index.html"), ("Tonight near me", "gigs/index.html?tonight=1"), ("This weekend", "this-weekend.html"), ("Sydney", "gigs/sydney.html"),
                                ("Melbourne", "gigs/melbourne.html"), ("Brisbane", "gigs/brisbane.html"), ("Regional towns", "gigs/regional.html"),
                                ("Venues", "venues/index.html"), ("Genres", "genres/index.html"), ("On sale soon", "on-sale.html")],
            "tours.html": [("All tours", "tours.html"), ("Small-room tours", "scene/tours.html"), ("Artists A–Z", "artists/index.html")],
            "festivals/index.html": [("All festivals", "festivals/index.html")],
            "news/index.html": [("Latest news", "news/index.html"), ("Stories", "stories/index.html"), ("Scene", "scene/index.html"),
                                ("Ones to Watch", "scene/ones-to-watch.html"), ("Labels", "scene/labels/index.html")],
            "out-soon.html": [("Out soon", "out-soon.html"), ("Most wanted", "most-wanted.html"), ("Mick's picks", "picks.html")]}

def gcal(s, a_name):
    day = d(s["date"])
    if s["time"]:
        h, m = map(int, s["time"].split(":"))
        st = dt.datetime(day.year, day.month, day.day, h, m)
        dates = f"{st:%Y%m%dT%H%M%S}/{st + dt.timedelta(hours=3):%Y%m%dT%H%M%S}"
    else:
        dates = f"{day:%Y%m%d}/{day + dt.timedelta(days=1):%Y%m%d}"
    q = {"action": "TEMPLATE", "text": f"{a_name} live", "dates": dates,
         "location": f"{s['venue']}, {s['suburb']}", "details": f"Tickets and info: {s['url'] if link_kind(s['url']) != 'info' else 'https://livelouder.com.au' + gig_path(s)}"}
    tz = TZ.get(s["state"])
    if tz and s["time"]:
        q["ctz"] = tz
    return "https://calendar.google.com/calendar/render?" + "&".join(f"{k}={quote(str(v))}" for k, v in q.items())

def ics(a):
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Live Louder//livelouder.com.au//EN", f"X-WR-CALNAME:{a['name']} – Live Louder"]
    for s in a["shows"]:
        day = d(s["date"])
        lines += ["BEGIN:VEVENT", f"UID:{s['id']}@livelouder.com.au", "DTSTAMP:20260101T000000Z",   # fixed, so calendar files only change when the gigs do (faster daily deploys)
                  f"DTSTART;VALUE=DATE:{day:%Y%m%d}", f"DTEND;VALUE=DATE:{day + dt.timedelta(days=1):%Y%m%d}",
                  f"SUMMARY:{a['name']} live", f"LOCATION:{s['venue']}\\, {s['suburb']}", f"URL:{s['url']}", "END:VEVENT"]
    return "\r\n".join(lines + ["END:VCALENDAR"]) + "\r\n"

def city_signup(city, place=""):
    """A compact 'get this every Thursday' box for city, town and weekend pages."""
    if NZ: return ""   # the Weekly only covers Australian gigs so far: don't promise NZ ones
    where = place or city
    return (f'<form name="newsletter" method="POST" action="/thanks.html" data-netlify="true" netlify-honeypot="bot-field" class="csign">'
            f'<input type="hidden" name="form-name" value="newsletter"><input type="hidden" name="interest"><p hidden><label>Leave this empty <input name="bot-field"></label></p>'
            f'<input type="hidden" name="city" value="{e(city)}">'
            + (f'<div class="csign-t"><strong>{e(city)}\'s gigs in your inbox every Thursday</strong><span>What\'s on this week, new tours and on-sales. Free.</span></div>' if city == where else
               f'<div class="csign-t"><strong>Gigs near {e(where)}, every Thursday</strong><span>The {e(city)} edition of Live Louder Weekly: what\'s on, new tours and on-sales. Free.</span></div>')
            + f'<input type="email" name="email" required placeholder="Your email" aria-label="Email address"><button>Sign me up</button></form>')

def nearest_city(centre):
    if not centre: return MAIN_CITIES[0]
    best = min(((c, _km(centre, CITY_CENTRE[c])) for c in MAIN_CITIES if CITY_CENTRE.get(c)), key=lambda x: x[1], default=(MAIN_CITIES[0], 0))
    return best[0]

def signup_band(r):
    if NZ: return ""
    opts = "".join(f"<option>{e(c)}</option>" for c in MAIN_CITIES)
    return (f'<section class="band signup"><div class="wrap signwrap"><div><h2>Live Louder Weekly</h2><p>Every Thursday: what\'s on in your city this week, the tours just announced, '
            f'what goes on sale, and what\'s out on vinyl. Free, and easy to unsubscribe.</p></div>'
            f'<form name="newsletter" method="POST" action="{r}thanks.html" data-netlify="true" netlify-honeypot="bot-field" class="sform">'
            f'<input type="hidden" name="form-name" value="newsletter"><input type="hidden" name="interest"><p hidden><label>Leave this empty <input name="bot-field"></label></p>'
            f'<input type="email" name="email" required placeholder="Your email" aria-label="Email address">'
            f'<select name="city" aria-label="Your city"><option value="">Your city (optional)</option>{opts}</select>'
            f'<button>Sign me up</button></form></div></section>')

# Every link to Heathen Records carries tracking tags, so Shopify shows how many visits and sales came from Live Louder.
HEATHEN_LINK = re.compile(r'href="(https://(?:www\.)?heathenrecords\.com\.au[^"]*)"')
def _utm(m, campaign):
    url = m.group(1)
    if "utm_source=" in url:
        return m.group(0)
    return f'href="{url}{"&" if "?" in url else "?"}utm_source=livelouder&utm_medium=referral&utm_campaign={campaign}"'

# Links to other websites open in a new tab; links within Live Louder stay in the same tab.
EXT_LINK = re.compile(r'<a ([^>]*?)href="(https?://[^"]+)"([^>]*)>')
def _new_tab(m):
    before, url, after = m.groups()
    if url.startswith(SITE) or "target=" in before + after:
        return m.group(0)
    attrs = before + 'href="' + url + '"' + after
    if "rel=" in attrs:
        attrs = re.sub(r'rel="([^"]*)"', lambda r: 'rel="' + " ".join(dict.fromkeys(r.group(1).split() + ["noopener"])) + '"', attrs)
    else:
        attrs += ' rel="noopener"'
    return f'<a {attrs} target="_blank">'

# Google Analytics 4 (property "Live Louder"). Also sends a few named events: ticket clicks, saved gigs, followed artists, form sends.
GA_ID = "G-236J3ZHG27"
GA_HEAD = ("" if not GA_ID else
    # Google Analytics loads just after the page has finished, so it doesn't slow the first picture down (events queue up until then).
    f'<script>addEventListener("load",function(){{setTimeout(function(){{var s=document.createElement("script");s.async=1;s.src="https://www.googletagmanager.com/gtag/js?id={GA_ID}";document.head.appendChild(s)}},800)}})</script>'
    "<script>window.dataLayer=window.dataLayer||[];function gtag(){dataLayer.push(arguments);}gtag('js',new Date());"
    # Our own visits: open any page once with ?internal=1 on each phone/computer (or sign in with a work address)
    # and Analytics tags them traffic_type=internal; the "Internal traffic" data filter then drops them. ?internal=0 undoes it.
    "var llI=false;try{var q=location.search;if(/[?&]internal=1(&|$)/.test(q))localStorage.setItem('ll_internal','1');"
    "if(/[?&]internal=0(&|$)/.test(q))localStorage.removeItem('ll_internal');llI=localStorage.getItem('ll_internal')==='1';}catch(e){}"
    # Coming back from "Sign in with Google" isn't a new visit from Google: ignore that referrer (it showed up as accounts.google.com).
    "var llC={};if(llI)llC.traffic_type='internal';if(/^https:\\/\\/(accounts\\.google\\.[a-z.]+|[a-z0-9]+\\.supabase\\.co)\\//.test(document.referrer))llC.ignore_referrer=true;"
    f"gtag('config','{GA_ID}',llC);"
    "document.addEventListener('click',function(ev){try{var t=ev.target.closest('a,button');if(!t)return;"
    "var g=t.closest('.gig,.gp,main');var art=(g&&g.querySelector('.gname,h1')||{}).textContent||document.title;"
    "if(t.tagName==='A'&&t.dataset.tk){var k=t.dataset.tk,en={tickets:'ticket_click',resale:'ticket_click',festival_tickets:'ticket_click',info:'gig_info_click',directions:'directions_click',venue_site:'venue_site_click',tour_info:'tour_info_click'}[k]||(k+'_click');gtag('event',en,{link_type:k,seller:t.dataset.seller||t.host,artist:(t.dataset.artist||art).trim().slice(0,100),venue:(t.dataset.venue||'').slice(0,100),city:t.dataset.city||'',page_type:location.pathname.split('/')[1]||'home',link_url:t.href});}"
    "else if(t.tagName==='A'&&t.host&&t.host!==location.host&&/ticket/i.test(t.textContent)){gtag('event','ticket_click',{link_type:'other',seller:t.host,artist:art.trim().slice(0,100),link_url:t.href});}"
    "else if(t.matches('button.save')){gtag('event','save_gig',{artist:art.trim().slice(0,100)});}"
    "else if(t.matches('button.saveartist')){gtag('event','follow_artist',{artist:(t.dataset.name||'').slice(0,100)});}"
    "}catch(e){}},true);"
    "document.addEventListener('submit',function(ev){try{var f=ev.target,n=f.getAttribute('name')||'';"
    "if(n==='newsletter')gtag('event','sign_up',{method:'newsletter'});else if(n)gtag('event','form_'+n);}catch(e){}},true);</script>")


def _km(a, b):
    import math
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 12742 * math.asin(math.sqrt(h))

# ---------------------------------------------------------------- page banners (Nov 2026)
# The top of most pages is a picture banner instead of plain red. Three safe styles, so faces are never cut off:
#   row   - whole square photos side by side (artists on that page), never cropped
#   wall  - record covers in a tilted grid (vinyl pages)
#   blur  - one photo shown whole and sharp, over a lightly blurred copy of itself (news)
#   photo - one real landscape photo: the region for city, town and venue pages; a fixed one for the rest
# Photos: Unsplash (free licence, no credit needed); artist photos and covers come from the page itself.
UNS = lambda id_, w=1800: f"https://images.unsplash.com/photo-{id_}?w={w}&q=70&auto=format&fit=crop"
REGION_PICS = {"sydney": "1506973035872-a4ec16b8e8d9", "melbourne": "1595434971780-79d5c20c5090", "brisbane": "1566734904496-9309bb1798ae",
    "perth": "1524586410818-196d249560e4", "adelaide": "1677893111398-0ebb0ed2aa85", "hobart": "1728555429641-391c49d9754a",
    "canberra": "1773821023994-bffda5c96617", "nt": "1557214997-7eae7e0e7aaa", "newcastle": "1624706495494-7a143e8ed526",
    "wollongong": "1671524916677-a51d1d1b3db6", "centralcoast": "1729581203722-e728a5ccf5d5", "byron": "1786637706242-468806f00769",
    "goldcoast": "1759222977031-234980be6ddc", "sunshine": "1607014593352-adca51a032bd", "geelong": "1511233389693-4a066f739752",
    "bluemts": "1665395492464-fa1da74d2e5c", "northqld": "1727523368539-ee9fcef8ed67", "cairns": "1688337707006-64d5a1f6582c",
    "launceston": "1675665121651-55b2cec1bcd5", "NSW": "1560160266-62102d011867", "QLD": "1775990694711-5b59dcdd9d88",
    "VIC": "1592660716806-9d25f5a0e124", "WA": "1776679768423-114637549209", "SA": "1472352327492-9765783b74e1",
    "TAS": "1701389357376-5b72922c5c8a", "NT": "1557214997-7eae7e0e7aaa", "ACT": "1773821023994-bffda5c96617"}
if NZ: REGION_PICS.update({"auckland": "1595125990323-885cec5217ff", "wellington": "1589871973318-9ca1258faa5d", "christchurch": "1634348407697-393e5b24a52d", "NZ": "1704669324636-4b50020d0ce8"})
REGION_LABEL = {"sydney": "Sydney, NSW", "melbourne": "Melbourne, VIC", "brisbane": "Brisbane, QLD", "perth": "Perth, WA", "adelaide": "Adelaide, SA",
    "hobart": "Hobart, TAS", "canberra": "Canberra, ACT", "nt": "Northern Territory", "newcastle": "Newcastle & Hunter, NSW",
    "wollongong": "Illawarra, NSW", "centralcoast": "Central Coast, NSW", "byron": "Northern Rivers, NSW", "goldcoast": "Gold Coast, QLD",
    "sunshine": "Sunshine Coast, QLD", "geelong": "Geelong & Surf Coast, VIC", "bluemts": "Blue Mountains, NSW", "northqld": "North Queensland",
    "cairns": "Far North Queensland", "launceston": "Northern Tasmania", "NSW": "New South Wales", "QLD": "Queensland", "VIC": "Victoria",
    "WA": "Western Australia", "SA": "South Australia", "TAS": "Tasmania", "NT": "Northern Territory", "ACT": "Canberra, ACT"}
# Region centres and how far (km) each reaches. Nearest one in reach wins; otherwise the state's photo.
REGIONS = [("bluemts", -33.71, 150.31, 35), ("sydney", -33.87, 151.21, 60), ("melbourne", -37.81, 144.96, 60), ("brisbane", -27.47, 153.03, 50),
    ("perth", -31.95, 115.86, 60), ("adelaide", -34.93, 138.60, 50), ("hobart", -42.88, 147.33, 50), ("canberra", -35.28, 149.13, 40),
    ("nt", -12.46, 130.84, 2500), ("newcastle", -32.93, 151.78, 70), ("wollongong", -34.43, 150.89, 45), ("centralcoast", -33.43, 151.34, 30),
    ("byron", -28.64, 153.61, 70), ("goldcoast", -28.02, 153.40, 35), ("sunshine", -26.65, 153.07, 45), ("geelong", -38.15, 144.36, 70),
    ("northqld", -19.26, 146.82, 250), ("cairns", -16.92, 145.78, 200), ("launceston", -41.43, 147.14, 90)]
FIXED_PICS = {"venues/index.html": "1499364615650-ec38552f4f34", "festivals/index.html": "1533174072545-7a4b6ad7a6c3",
    "gigs/regional.html": "1665395492464-fa1da74d2e5c", "stories/index.html": "1603048588665-791ca8aea617"}
if NZ:
    REGION_LABEL.update({"auckland": "Auckland", "wellington": "Wellington", "christchurch": "Christchurch", "NZ": "New Zealand"})
    REGIONS = [("auckland", -36.85, 174.76, 60), ("wellington", -41.29, 174.78, 60), ("christchurch", -43.53, 172.64, 60)]
    FIXED_PICS["gigs/regional.html"] = REGION_PICS["NZ"]
CROWDS = ["1470229722913-7c0e2dbbafd3", "1540039155733-5bb30b53aa14", "1499364615650-ec38552f4f34"]
PLACE = None  # set just before page() for city, town and venue pages: ((lat, lon), state)

def region_for(place):
    (c, st) = place
    best = None
    if c:
        for k, la, lo, r in REGIONS:
            dd = _km(c, (la, lo))
            if dd <= r and (best is None or dd < best[1]):
                best = (k, dd)
    k = best[0] if best else ("NZ" if NZ else st or "NSW")
    return k if k in REGION_PICS else "NSW"

_ROW_DEFAULT = None
def row_default():
    """Photos of artists playing soonest, for pages whose lists are drawn in the browser (the gig guide)."""
    global _ROW_DEFAULT
    if _ROW_DEFAULT is None:
        seen_, out_ = set(), []
        for s_ in shows:
            a_ = artists.get(slug(s_["artist"])) or {}
            if a_.get("photo") and a_["slug"] not in seen_:
                seen_.add(a_["slug"]); out_.append(a_["photo"])
            if len(out_) >= 10: break
        _ROW_DEFAULT = out_
    return _ROW_DEFAULT

def event_ld(s, name=None, image=""):
    from zoneinfo import ZoneInfo
    tz = {"WA": "Australia/Perth", "SA": "Australia/Adelaide", "NT": "Australia/Darwin", "QLD": "Australia/Brisbane", "VIC": "Australia/Melbourne",
          "TAS": "Australia/Hobart", "ACT": "Australia/Sydney", "NZ": "Pacific/Auckland"}.get(s.get("state", ""), "Australia/Sydney")
    start = s["date"]
    if s["time"]:
        start = dt.datetime.fromisoformat(f'{s["date"]}T{s["time"]}').replace(tzinfo=ZoneInfo(tz)).isoformat()
    town = s["suburb"] or s["city"]
    offer = {"@type": "Offer", "url": s["url"] or ("https://livelouder.com.au" + gig_path(s)), "availability": "https://schema.org/InStock", "priceCurrency": "NZD" if NZ else "AUD"}
    if s.get("onsale"): offer["validFrom"] = s["onsale"][:10]   # only a real on-sale date: today's date here made every page change daily
    m = re.search(r"\d+(?:\.\d+)?", str(s.get("price") or ""))
    if m:
        offer["price"] = m.group(0)
    ld = {"@context": "https://schema.org", "@type": "MusicEvent", "name": name or f'{s["artist"]} at {s["venue"]}',
          "description": f'{s["artist"]} live at {s["venue"]}, {town}' + (f' with {", ".join(s["support"][:3])}' if s.get("support") else "") + f' on {d(s["date"]).strftime("%-d %B %Y")}. Tickets and details on Live Louder.',
          "startDate": start, "endDate": s["date"], "eventStatus": "https://schema.org/EventScheduled",
          "eventAttendanceMode": "https://schema.org/OfflineEventAttendanceMode",
          "location": {"@type": "Place", "name": s["venue"], "address": {"@type": "PostalAddress", "addressLocality": town, "addressRegion": "" if NZ else s.get("state", ""), "addressCountry": CTY}},
          "performer": [{"@type": "MusicGroup", "name": s["artist"]}] + [{"@type": "MusicGroup", "name": x} for x in (s.get("support") or [])],
          "organizer": {"@type": "Organization", "name": s["venue"]},
          "image": [image or "https://livelouder.com.au/og-default.png"], "offers": offer, "url": "https://livelouder.com.au" + gig_path(s)}
    return ld

# Simple line icons (instead of emoji, which look different on every phone)
def _ico(path_, w=16): return f'<svg class="ico" viewBox="0 0 24 24" width="{w}" height="{w}" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">{path_}</svg>'
ICON_PIN = _ico('<path d="M12 21s-7-6.2-7-11.5A7 7 0 0 1 19 9.5C19 14.8 12 21 12 21z"/><circle cx="12" cy="9.5" r="2.5"/>')
ICON_HEART = _ico('<path d="M12 20s-7-4.4-9-9a4.8 4.8 0 0 1 9-3 4.8 4.8 0 0 1 9 3c-2 4.6-9 9-9 9z"/>')
ICON_CHAT = _ico('<path d="M4 5h16v11H9l-5 4z"/>')
ICON_FRIENDS = _ico('<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20c0-3.6 2.9-6 6.5-6s6.5 2.4 6.5 6"/><path d="M16 4.5a3.5 3.5 0 0 1 0 7M18 14c2.2.6 3.5 2.6 3.5 6"/>')
ICON_GEAR = _ico('<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z"/>')

def banner(path, body):
    """Opening tag + picture layer for the page-title banner, or None to leave it plain."""
    dz = lambda u: re.sub(r"/1000x1000-", "/500x500-", u)
    photos = list(dict.fromkeys(dz(u) for u in re.findall(r'https://cdn-images\.dzcdn\.net/images/artist/[0-9a-f]+/1000x1000-[^"&]+', body)))
    covers = list(dict.fromkeys(re.findall(r'https://i\.discogs\.com/[^"&\s]+', body)))
    def photo(id_, label="", pos="center"):
        tag = f'<span class="pbtag">{e(label)}</span>' if label else ""
        # phones get an 800px photo (--pbs, see style.css); the 1800px one was 400 KB and slowed city pages most
        return (f'<section class="page-title pb pb-photo" style="background-image:url(&quot;{UNS(id_)}&quot;);--pbs:url(&quot;{UNS(id_, 800)}&quot;);background-position:{pos}">', tag)
    def row(list_):
        list_ = (list_ * 3)[:10]
        return ('<section class="page-title pb pb-row"><div class="pbg" aria-hidden="true">' +
                "".join(f'<span style="background-image:url(&quot;{e(u)}&quot;)"></span>' for u in list_) + '</div>', "")
    if PLACE:
        k = region_for(PLACE)
        return photo(REGION_PICS[k], REGION_LABEL[k], "center 55%")
    if path in FIXED_PICS:
        return photo(FIXED_PICS[path])
    if path in ("out-soon.html", "most-wanted.html") and len(covers) < 4:
        return photo("1603048588665-791ca8aea617")
    if path in ("out-soon.html", "most-wanted.html"):
        list_ = (covers * 4)[:16]
        return ('<section class="page-title pb pb-wall"><div class="pbg" aria-hidden="true">' +
                "".join(f'<span style="background-image:url(&quot;{e(u)}&quot;)"></span>' for u in list_) + '</div>', "")
    if path == "news/index.html" and photos:
        u = photos[0]
        return (f'<section class="page-title pb pb-blur"><div class="pbg" aria-hidden="true" style="background-image:url(&quot;{e(u)}&quot;)"></div>'
                f'<img class="pbsharp" src="{e(u)}" alt="" aria-hidden="true">', "")
    if path in ("tours.html", "on-sale.html", "this-weekend.html", "artists/index.html") or path.startswith("genres/") or path.endswith("-this-weekend.html"):
        if len(photos) >= 4: return row(photos)
        return row(row_default()) if len(row_default()) >= 4 else photo(CROWDS[0], "", "center 40%")
    if path == "gigs/index.html":
        return row(row_default()) if len(row_default()) >= 4 else photo(CROWDS[0], "", "center 40%")
    if path == "news/index.html":
        return photo(CROWDS[1], "", "center 40%")
    if path.startswith("news/") or path.startswith("artists/") or path.startswith("gig/") or path.startswith("festivals/") or path.startswith("stories/"):
        return None  # these have their own heroes
    return photo(CROWDS[hue(path) % len(CROWDS)], "", "center 40%")


# Clean web addresses: every page is served at /page and /page.html; the short one is the official address everywhere.
_ABS_HTML = re.compile(r'(https://livelouder\.(?:com\.au|co\.nz)/[^"\s<>\)\]]*?)(?:index\.html|\.html)(?=[#?"\s<>\)\]]|$)')
def clean_urls(t): return _ABS_HTML.sub(lambda m: m.group(1), t)
# Links between our own pages use the short address too, so Google doesn't see two addresses for every page
# (it was still picking /page.html as the main one for some pages because every internal link pointed there).
_REL_HTML = re.compile(r'(href=")((?![a-z]+:|//|#)[^"]*?)(index\.html|\.html)(?=[#?"])')
def clean_links(t):
    def fix(m):
        base = m.group(2)
        if m.group(3) == "index.html":
            return m.group(1) + (base or "./")
        if base.endswith("/") or base == "": return m.group(0)   # "/.html" or similar: leave it
        return m.group(1) + base
    return _REL_HTML.sub(fix, t)

# A picture for link previews (Facebook, WhatsApp, X): the page's own image, else the first photo on it, else the Live Louder card.
OG_PIC = re.compile(r'https://(?:cdn-images\.dzcdn\.net/images/(?:artist|cover)/[0-9a-f]+/(?:1000x1000|500x500)-[^"&\s)]+|i\.discogs\.com/[^"&\s)]+|images\.unsplash\.com/photo-[^"&\s)]+)')
CRUMB_SECTION = {"gig": ("Gigs", "gigs/"), "gigs": ("Gigs", "gigs/"), "venues": ("Venues", "venues/"), "artists": ("Artists", "artists/"),
                 "festivals": ("Festivals", "festivals/"), "news": ("News", "news/"), "genres": ("Genres", "genres/"), "scene": ("Scene", "scene/"),
                 "stories": ("Stories", "stories/")}
ORG_LD = {"@type": "Organization", "@id": "https://livelouder.com.au/#org", "name": "Live Louder", "url": "https://livelouder.com.au/", "alternateName": ["LiveLouder", "Live Louder Australia"], "sameAs": ["https://www.instagram.com/livelouderau/"],
          "logo": "https://livelouder.com.au/icon-512.png", "email": "hello@livelouder.com.au",
          "description": "An independent Australian music site: gigs near you, tours, festivals, music news and new vinyl.",
          "founder": {"@type": "Person", "name": "Mick Wells", "url": "https://livelouder.com.au/about.html"},
          "address": {"@type": "PostalAddress", "addressRegion": "NSW", "addressLocality": "Blue Mountains", "addressCountry": "AU"}}
def site_ld(path, title, canon):
    """Who we are (on the homepage and About), plus breadcrumbs on inside pages, for Google and AI tools."""
    items = []
    if path in ("index.html", "about.html"):
        items.append(ORG_LD)
        items.append({"@type": "WebSite", "@id": "https://livelouder.com.au/#site", "name": "Live Louder", "url": "https://livelouder.com.au/", "alternateName": ["LiveLouder", "livelouder.com.au"],
                      "inLanguage": "en-AU", "publisher": {"@id": "https://livelouder.com.au/#org"},
                      "potentialAction": {"@type": "SearchAction", "target": "https://livelouder.com.au/search.html?q={q}", "query-input": "required name=q"}})
    seg = path.split("/")[0] if "/" in path else ""
    if path != "index.html" and path != "404.html":
        crumbs = [("Home", SITE + "/")]
        if seg in CRUMB_SECTION and not path.endswith(CRUMB_SECTION[seg][1] + "index.html") and path != CRUMB_SECTION[seg][1] + "index.html":
            crumbs.append((CRUMB_SECTION[seg][0], SITE + "/" + CRUMB_SECTION[seg][1]))
        name = re.split(r" \| | – ", title)[0].strip()
        crumbs.append((name, canon))
        items.append({"@type": "BreadcrumbList", "itemListElement": [{"@type": "ListItem", "position": i + 1, "name": n, "item": u} for i, (n, u) in enumerate(crumbs)]})
    if not items: return ""
    return '<script type="application/ld+json">' + json.dumps({"@context": "https://schema.org", "@graph": items}, ensure_ascii=False).replace("</", "<\\/") + "</script>"

# Rolling out a change that touches every page in two deploys (Dec 2026): Netlify needs about 0.05s per changed file
# after upload, so ~15,000 changed pages can't fit in its 18 minutes. ROLLOUT_PHASE = 1 gives half the pages (by a hash
# of their address) the new share tags, share buttons, friendly dates and smaller images, and builds the other half
# exactly as before; ROLLOUT_PHASE = 0 is everything new. Set back to 0 straight after the first half is live.
ROLLOUT_PHASE = 0
def _late(path):
    return ROLLOUT_PHASE == 1 and int(hashlib.md5(path.encode()).hexdigest(), 16) % 2 == 1
def _as_before(body):
    body = re.sub(r'<span class="wd" data-d="[^"]*" data-t="[^"]*">([^<]*)</span>', r"\1", body)
    body = body.replace("/120x120-", "/250x250-")
    body = re.sub(r'(<div class="gp-bg" style="background-image:url\(&quot;[^&]*?)/500x500-', r"\1/1000x1000-", body)
    body = re.sub(r';--pbs:url\(&quot;[^"]*?&quot;\)', "", body)
    body = re.sub(r'<button class="gp-save gp-share"[^>]*>.*?</button>', "", body)
    body = re.sub(r'<button class="llshare"[^>]*>.*?</button>', "", body)
    body = re.sub(r' · <button class="linkshare"[^>]*>.*?</button>', "", body)
    return body

def share_image(u):
    """A shared link's picture as a 1200x630 card (the shape Facebook, WhatsApp and Messages show). Artist photos are
    square, so Netlify's image service crops them, keeping the top (where the faces are). Unsplash crops its own."""
    if "images.unsplash.com" in u:
        return re.sub(r"\?.*$", "", u) + "?w=1200&h=630&fit=crop&q=70"
    if re.match(r"https://(cdn-images\.dzcdn\.net|upload\.wikimedia\.org|thumb\.wikimedia\.org)/", u):
        return "https://livelouder.com.au/.netlify/images?url=" + quote(u, safe="") + "&w=1200&h=630&fit=cover&position=top&fm=jpg&q=80"
    return u

def _stamp(path):
    if int(hashlib.md5(path.encode()).hexdigest(), 16) % 4 >= STAMP_QUARTERS:
        return ""
    return f'<meta name="ll-build" content="{BUILD_ID}">'

def page(path, title, desc, body, active=None, extra_head="", image="", share=None):
    global PLACE
    if NZ:
        path = path.removeprefix("nz/")
        if not path.startswith(NZ_PAGES): PLACE = None; return   # shared with the Australian site
        if active == "scene/index.html": active = "gigs/index.html"
        if not NZ_LIVE and "noindex" not in extra_head: extra_head += '<meta name="robots" content="noindex,follow">'   # not launched yet: keep it out of Google
        body = body.replace('href="/nz/', 'href="/')
        body = re.sub(r'<button class="saveartist".*?</button>|<button type="button" class="savevenue[^"]*".*?</button>', "", body, flags=re.S)
        body = re.sub(r'<p class="vfol">.*?</p>', "", body, flags=re.S)   # venue and artist emails only cover Australia so far
        body = body.replace("<p></p>", "")
    late_ = _late(path)
    if late_:
        body = _as_before(body)
    if '<section class="page-title">' in body:
        b_ = banner(path, body)
        if b_:
            open_, tag_ = b_
            body = body.replace('<section class="page-title"><div class="wrap">', open_ + '<div class="wrap">' + tag_, 1)
    PLACE = None
    # The "not found" page can be shown at any address (e.g. /artists/typo.html), so its links must start from the root.
    r = "/" if path == "404.html" else "../" * path.count("/")
    group = (None if NZ else NAV_GROUP.get(path)) or (MEGA_PAGE[path][0] if path in MEGA_PAGE else NAV_GROUP.get(active, active))
    def _mcol(t_, links_):
        return (f'<div class="mcol"><p class="mh">{e(t_)}</p>' + "".join(
            f'<a href="{"" if h2.startswith("http") else r}{h2}"{" aria-current=page" if h2 == path else ""}>{e(n2)}{f"<small>{e(s2)}</small>" if s2 else ""}</a>' for n2, h2, s2 in links_) + '</div>')
    nav = "".join(
        f'<div class="nd"><a class="ndt" href="{r}{h}"{" aria-current=page" if h == group else ""}>{e(n)}</a>'
        + (f'<button type="button" class="ndx" aria-expanded="false" aria-label="More in {e(n)}"><i class=ic-chev aria-hidden=true></i></button>'
           f'<div class="ndm"><div class="wrap">' + "".join(_mcol(t_, l_) for t_, l_ in MEGA[h]) + '</div></div>' if h in MEGA and sum(len(l_) for _, l_ in MEGA[h]) > 1 else "")
        + '</div>' for n, h in NAV)
    subnav = ""
    # Where you are: a small "Section / Page" label above the page title (instead of a second menu)
    _sec = group if group in MEGA else None
    if _sec and 'class="page-title' in body:
        _sname = next(n for n, h in NAV if h == _sec)
        _pname = MEGA_PAGE[path][1] if path in MEGA_PAGE and MEGA_PAGE[path][0] == _sec and path != _sec else ""
        # pages that live under a listed page link back to it: "Gigs / Venues", "Scene / Labels"
        _parent = next((p_ for pre_, p_ in (("scene/labels/", "scene/labels/index.html"), ("venues/", "venues/index.html"), ("genres/", "genres/index.html"),
                                             ("presales.html", "on-sale.html"), ("safe-tickets.html", "on-sale.html"), ("stories/", "stories/index.html"))
                        if path.startswith(pre_) and path != p_ and p_ in MEGA_PAGE), None)
        if not _pname and path.startswith("gigs/") and path not in MEGA_PAGE:
            # a big city's weekend and area pages sit under that city ("Gigs / Sydney"); towns under Regional towns
            _parent = next((f"gigs/{slug(c_)}.html" for c_ in MAIN_CITIES if path.startswith(f"gigs/{slug(c_)}-") and f"gigs/{slug(c_)}.html" in MEGA_PAGE),
                           "gigs/regional.html")
        _crumb = (f'<p class="crumb"><a href="{r}{_sec}">{e(_sname)}</a>' + (f' <i>/</i> <span>{e(_pname)}</span>' if _pname else "")
                  + (f' <i>/</i> <a href="{r}{_parent}">{e(MEGA_PAGE[_parent][1])}</a>' if _parent and not _pname else "") + '</p>')
        i_ = body.find('class="page-title'); j_ = body.find('<div class="wrap', i_); k_ = body.find('>', j_) + 1
        # only plain title bands (the artist header has its own layout)
        if i_ >= 0 and j_ > 0 and body[j_:k_] == '<div class="wrap">' and body[k_:k_ + 20].find('class="crumb"') < 0:
            body = body[:k_] + _crumb + body[k_:]
            _say = _pname or (MEGA_PAGE[_parent][1] if _parent and _parent != "gigs/regional.html" and _parent in MEGA_PAGE else "")
            if _say:  # "Gigs / Sydney" already says it: drop the "Sydney, NSW" tag under it
                body = re.sub(r'<span class="pbtag">' + re.escape(e(_say)) + r'(, [A-Z]{2,3})?</span>', '', body, count=1)
    # Title bands are the title and, at most, one short line of facts ("89 gigs · 18–20 Dec", "Kirrawee, Sydney · 1 upcoming
    # gig"). The descriptive sentence many pages had under the title ("Every gig we know about in and around Sydney, from
    # arenas to the local pub.") is dropped here: it pushed the listings down, and Google gets it from the page description.
    # Kept: news and story standfirsts (ptlong), and any line with a number in it (dates, counts).
    _pt = re.search(r'<section class="page-title(?![^"]*ptlong)[^"]*"[^>]*>', body)
    if _pt:
        _h = body.find('</h1>', _pt.end())
        if _h > 0:
            _m = re.match(r'\s*<p>((?:(?!</p>).)*)</p>', body[_h + 5:], re.S)
            if _m and not re.search(r"\d", re.sub(r"<[^>]+>", "", _m.group(1))):
                body = body[:_h + 5] + body[_h + 5 + _m.end():]
    # Pages with their own header layout (artist, news, story) get the same "Section / Page" line, just above the title.
    # Gig pages build theirs in the gig page code ("Gigs / Melbourne").
    if _sec and 'class="crumb"' not in body and '<h1' in body and not path.startswith("gig/"):
        _p2 = next((p_ for pre_, p_ in (("artists/", "artists/index.html"), ("stories/", "stories/index.html"), ("news/", "news/index.html"))
                    if path.startswith(pre_) and path != p_ and p_ in MEGA_PAGE), None)
        _c2 = (f'<p class="crumb"><a href="{r}{_sec}">{e(next(n for n, h in NAV if h == _sec))}</a>'
               + (f' <i>/</i> <a href="{r}{_p2}">{e(MEGA_PAGE[_p2][1])}</a>' if _p2 and _p2 != _sec else "") + '</p>')
        h_ = body.find('<h1')
        m_ = re.search(r'<span class="ntag">[^<]*</span>$', body[:h_])   # keep the "TOUR" / "STORY" label between crumb and title
        if m_: h_ = m_.start()
        body = body[:h_] + _c2 + body[h_:]
    canon = clean_urls(SITE + "/" + ("" if path == "index.html" else path))
    body = body.replace('href="/', 'href="' + r).replace('src="/', 'src="' + r).replace('action="/', 'action="' + r)
    if not image.startswith("http"):
        m_ = OG_PIC.search(body)
        image = (m_.group(0).replace("&amp;", "&") if m_ else "https://livelouder.com.au/og-default.png")
    if late_:
        if "images.unsplash.com" in image and "?" not in image: image += "?w=1200&q=70"
    else:
        image = share_image(image)
    # What a shared link shows (Facebook, WhatsApp, Messages...): a short title of its own, e.g. "underscores · Metro Theatre,
    # Sydney · Fri 18 Dec". The page title stays as it is for Google. The site name shows separately, so it's dropped here.
    sh_title, sh_desc = (title, desc) if late_ else share or (re.sub(r"\s*\|\s*(Tickets\s*\|\s*)?Live Louder$", "", title) or title, desc)
    og_img = (f'<meta property="og:image" content="{e(image)}">' + ('<meta property="og:image:width" content="1200"><meta property="og:image:height" content="630">' if "w=1200" in image else "")
              + f'<meta property="og:type" content="{"article" if path.startswith(("news/", "stories/")) and not path.endswith("index.html") else "website"}">'
              f'<meta name="twitter:card" content="summary_large_image"><meta name="twitter:title" content="{e(sh_title)}"><meta name="twitter:description" content="{e(sh_desc)}"><meta name="twitter:image" content="{e(image)}">')
    og_img += site_ld(path, title, canon)
    credit = "Event data from Ticketmaster. Music previews from Deezer." if have_feed else "Music previews from Deezer."
    cities = " · ".join(f'<a href="{r}gigs/{slug(c)}.html">{e(c)}</a>' for c in MAIN_CITIES[:8]) + f' · <a href="{r}gigs/regional.html">Regional</a>'
    # Phone bar along the bottom of the screen: the things people use most, always in thumb reach
    # Home, Gigs, Tonight (near me, in the middle and highlighted), My gigs, Menu (search is at the top of the menu).
    _tb = [("Home", "index.html", "home"), ("Gigs", "gigs/index.html", "ticket"), ("My gigs", "my-gigs.html", "heart"), ("Search", "search.html", "search")]
    tabbar = "".join(f'<a href="{r}{h}"{" aria-current=page" if (h == path or (h == "gigs/index.html" and group == h)) else ""}><i class=ic-{ic} aria-hidden=true></i>{n}</a>' for n, h, ic in _tb)
    tabbar += '<button type="button" class="tbmenu" aria-controls="mainnav" aria-expanded="false"><i class=ic-menu aria-hidden=true></i>Menu</button>'
    # Footer site map: every page once, in the same groups as the header menu
    fmap = "".join(f'<div><p class="fh"><a href="{r}{h}">{e(n)}</a></p>' + "".join(f'<a href="{"" if h2.startswith("http") else r}{h2}">{e(n2)}</a>' for _, l_ in MEGA.get(h, []) for n2, h2, _ in l_ if h2 != h and "#" not in h2 and not h2.startswith("gigs/") or h2 == "gigs/regional.html") + '</div>' for n, h in NAV)
    fmap += (f'<div><p class="fh">Live Louder</p><a href="{r}my-gigs.html">My gigs</a>{"" if NZ else f'<a href="{r}weekly.html">Weekly email</a>'}<a href="{r}about.html">About</a><a href="{r}how-we-work.html">How we work</a>'
             f'<a href="{r}contact.html">Contact</a><a href="{r}search.html">Search</a><a href="{r}privacy.html">Privacy</a><a href="{r}terms.html">Terms</a><a href="{r}photo-credits.html">Photo credits</a></div>')
    doc = f"""<!DOCTYPE html>
<html lang="{"en-NZ" if NZ else "en-AU"}"><head>{GA_HEAD}<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name='impact-site-verification' value='753f3bb9-d2b4-4447-9ab0-315ba500c16b'>
<title>{e(title)}</title><meta name="description" content="{e(desc)}"><link rel="canonical" href="{canon}">
<meta property="og:title" content="{e(sh_title)}"><meta property="og:description" content="{e(sh_desc)}"><meta property="og:site_name" content="Live Louder"><meta property="og:url" content="{canon}">{og_img}
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="preload" as="style" href="https://fonts.googleapis.com/css2?family=Anton&family=Archivo:wght@400;600;700&display=swap" onload="this.onload=null;this.rel='stylesheet'"><noscript><link href="https://fonts.googleapis.com/css2?family=Anton&family=Archivo:wght@400;600;700&display=swap" rel="stylesheet"></noscript>
<link rel="alternate" type="application/rss+xml" title="Live Louder news" href="{SITE}/news/feed.xml">
<link rel="icon" href="{r}favicon.ico" sizes="48x48"><link rel="icon" href="{r}favicon.svg" type="image/svg+xml">
<link rel="apple-touch-icon" href="{r}apple-touch-icon.png"><link rel="manifest" href="{r}site.webmanifest"><meta name="theme-color" content="#141414">{_stamp(path)}
<link rel="stylesheet" href="{r}style.css">{extra_head}</head><body data-root="{r}">
<header class="top"><div class="wrap"><a class="wm" href="{r}index.html">LIVE <span>LOUDER</span></a>
<a class="mylink" href="{r}my-gigs.html" data-signin><svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true"><circle cx="12" cy="8" r="4" fill="none" stroke="currentColor" stroke-width="2"/><path d="M4 21c0-4.4 3.6-7 8-7s8 2.6 8 7" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg><span>Sign in</span></a>
<div class="meav" hidden><button type="button" class="meavbtn" aria-haspopup="true" aria-expanded="false" aria-label="Your account"><span class="meimg"></span><span class="msgcount medot" hidden></span><span class="mefirst">You</span><i class=ic-chev aria-hidden=true></i></button>
<div class="memenu" hidden><a class="memh" href="{r}my-gigs.html"><span class="meimg"></span><span><strong class="mename">You</strong><small>View your profile</small></span></a>
<a href="{r}my-gigs.html#gigs"><span>{ICON_HEART} Saved gigs</span><span class="mycount" hidden></span></a><a href="{r}messages.html"><span>{ICON_CHAT} Messages</span><span class="msgcount" hidden></span></a>
<a href="{r}my-gigs.html#friends"><span>{ICON_FRIENDS} Friends</span></a><a href="{r}my-gigs.html#settings"><span>{ICON_GEAR} Settings</span></a><button type="button" data-signout><span>Sign out</span></button></div></div>
<button class="menu" type="button" aria-expanded="false" aria-controls="mainnav"><span aria-hidden="true"><i class=ic-menu aria-hidden=true></i></span> Menu</button><nav id="mainnav" aria-label="Main">{nav}<button class="installbtn" type="button" hidden><i class=ic-phone aria-hidden=true></i> Get the app</button><div class="mnfoot"><a class="btn" href="{r}my-gigs.html"><i class=ic-heart aria-hidden=true></i> My gigs</a>{"" if NZ else f'<a class="btn ghost" href="{r}weekly.html"><i class=ic-bell aria-hidden=true></i> Weekly email</a>'}</div></nav>
<form class="hsearch" action="{r}search.html" role="search"><input type="search" name="q" placeholder="Search artists, venues, towns" aria-label="Search Live Louder"></form></div></header>{subnav}
<main>{body}</main>
{signup_band(r)}
<footer class="foot"><div class="wrap"><div><div class="wm">LIVE <span>LOUDER</span></div>
<p>{"New Zealand gigs, music news, new vinyl and stories, from an independent music site made by music fans in the Blue Mountains, Australia." if NZ else "An independent Australian music site: news, gigs, tours, festivals, new vinyl and stories, made in the Blue Mountains, NSW."}</p>
<p>Dates change. Always check with the official ticket seller before you buy. Updated every morning.</p><p>{credit}</p></div>
<nav class="sitemap" aria-label="Site map">{fmap}</nav><div><p>Gigs by city: {cities}</p>
<p>Records for the drive to the show: our friends at <a href="https://heathenrecords.com.au">Heathen Records</a>.</p>
<p>© {TODAY.year} Live Louder</p></div></div></footer>
<nav class="tabbar" aria-label="Quick links">{tabbar}</nav>
<script src="{r}app.js" defer></script><script src="{r}account.js" defer></script><script src="{r}friends.js" defer></script></body></html>"""
    doc = clean_links(clean_urls(doc))
    doc = HEATHEN_LINK.sub(lambda m: _utm(m, "site"), doc)
    doc = TICKETEK_LINK.sub(lambda m: 'href="' + html.escape(impact_link(html.unescape(m.group(1)), "site"), quote=True) + '"', doc)
    doc = EXT_LINK.sub(_new_tab, doc)
    if late_:
        doc = _as_before(doc)
    if NZ:   # links to the pages this section has stay in it; everything else (news, vinyl, My gigs, the design files) is the main site's
        def _nzl(m_):
            u_ = m_.group(2); n_ = u_.split("?")[0].split("#")[0]
            if n_ in ("", "./", "index.html") or n_.startswith(tuple(x_.removesuffix(".html") for x_ in NZ_PAGES[1:] + NZ_SHARED)): return m_.group(0)
            if u_.startswith("@au/") or ("." not in n_.rsplit("/", 1)[-1] and not n_.startswith((".netlify", "u/", "data/"))):   # an Australian page
                return m_.group(1) + "https://livelouder.com.au/" + u_.removeprefix("@au/") + '" target="_blank" rel="noopener'
            return m_.group(1) + r + "../" + u_   # design files, pictures
        doc = re.sub(r'((?:href|src|action)=")' + re.escape(r) + r'(?!\.\./|https?:|//|#|\?|data:|mailto:|/)([^"]*)', _nzl, doc)
        for a_, b_ in ((">Regional<", ">Other towns<"), ("More regional gigs", "More gigs in other towns"), ("to regional pubs", "to small-town pubs"),
                       ("https://livelouder.com.au/nz/", "https://livelouder.co.nz/")):
            doc = doc.replace(a_, b_)
        doc = doc.replace(f'data-root="{r}"', f'data-root="{r}../" data-cc="nz/"')
    elif NZ_LIVE and path.startswith(("gig/", "artists/", "venues/")) and not path.endswith("/index.html"):
        # The "New Zealand" menu link is on the main pages only: adding it to all ~16,000 gig, artist and venue pages in one go is more than Netlify can process in 18 minutes.
        doc = re.sub(r'(?:<li>)?<a [^>]*href="https://livelouder\.co\.nz/"[^>]*>(?:(?!</a>).)*</a>(?:</li>)?', "", doc, flags=re.S)
    p = OUT / path
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(doc)

# Gig-poster artwork for acts with no photo: the band's name in big type, styled by genre
# (rough for rock/punk/metal, paper for folk/country/blues/jazz, neon for electronic/hip hop, bright for pop/indie).
POSTER_STYLE = {"Rock": "grit", "Metal & heavy": "grit", "Punk": "grit", "Country & folk": "paper", "Soul, blues & jazz": "paper",
                "Electronic & dance": "neon", "Hip hop & R&B": "neon", "Pop": "pop", "Indie & alternative": "pop"}
def poster_style(name, genre=""):
    return POSTER_STYLE.get(genre) or ("grit", "paper", "pop", "neon")[hue(name) % 4]
def poster(name, genre="", cls="gcpic", tag="span"):
    n = len(name)
    size = "s" if n <= 9 else "m" if n <= 18 else "l" if n <= 30 else "xl"
    return (f'<{tag} class="{cls} poster ps ps-{poster_style(name, genre)} pl-{size}" style="--h:{hue(name)}" aria-hidden="true">'
            f'<span class="pn">{e(name)}</span><span class="plive">Live</span></{tag}>')

def small_photo(u, size="500x500"):
    """Smaller Deezer photo (the build stores the 1000px one)."""
    return re.sub(r"/1000x1000-", f"/{size}-", u or "")

def art(a, cls="art"):
    """Artist picture, or a coloured poster-style card when there's no photo."""
    if a.get("photo"):
        return f'<div class="{cls}"><img src="{e(a["photo"])}" alt="{e(a["name"])}" loading="lazy"></div>'
    return poster(a["name"], a.get("gb", ""), cls, "div")

def stub(s):
    x = d(s["date"])
    return (f'<a class="stub" data-date="{s["date"]}" href="/artists/{slug(s["artist"])}.html"><div class="d"><b>{x.day}</b>'
            f'<small>{x.strftime("%b")}</small></div><div class="i"><strong>{e(s["artist"])}</strong>'
            f'<span>{e(s["city"])} · {e(s["venue"])}</span></div></a>')

def big_img(a):
    if ((a or {}).get("credit") or {}).get("sent"):   # an emailed picture Mick approved
        return a["photo"]
    for s_ in (a or {}).get("shows", []):
        if s_.get("image_big") or s_.get("image"):
            return s_.get("image_big") or s_.get("image")
    return ""

def gcard(s, extra=""):
    """Picture card for a gig (homepage): artist photo, else venue photo, else a colourful poster with initials."""
    x = d(s["date"])
    a_ = artists.get(slug(s["artist"])) or {}
    u_ = a_.get("photo") or big_img(a_) or (vguides.get(venue_slug(s)) or {}).get("photo", "")
    u_ = re.sub(r"/1000x1000-", "/500x500-", u_)
    if u_:
        face = f'<span class="gcpic" style="background-image:url(&quot;{e(u_)}&quot;)"></span>'
    else:
        face = poster(s["artist"], a_.get("gb", ""))
    return (f'<a class="gcard{extra}" data-date="{s["date"]}" href="{gig_path(s)}">{face}<span class="gcd"><b>{x.day}</b><small>{x.strftime("%b")}</small></span>'
            f'<span class="gcin"><strong>{e(s["artist"])}</strong><span>{x.strftime("%a")} · {e(s["venue"])}, {e(s["city"])}</span></span></a>')

def gthumb(s):
    """Small square picture for a gig row: artist photo, else venue photo, else a colourful poster with initials."""
    a_ = artists.get(slug(s["artist"])) or {}
    u_ = re.sub(r"/1000x1000-", "/120x120-", a_.get("photo") or big_img(a_) or (vguides.get(venue_slug(s)) or {}).get("photo", ""))
    if u_:
        return f'<a class="gth" href="{gig_path(s)}" tabindex="-1" aria-hidden="true"><img src="{e(u_)}" alt="{e(s["artist"])}" loading="lazy" width="58" height="58"></a>'
    ini = "".join(w[0] for w in re.findall(r"[A-Za-z0-9]+", s["artist"])[:2]).upper()
    return (f'<a class="gth poster ps ps-{poster_style(s["artist"], a_.get("gb", ""))}" href="{gig_path(s)}" tabindex="-1" aria-hidden="true" '
            f'style="--h:{hue(s["artist"])}"><span class="pn">{e(ini)}</span></a>')

# ---------------------------------------------------------------- one set of ticket wording (Dec 2026)
# Every list row (here and in app.js) and every gig page use these, so the same gig never says "Tickets" in one place and
# something else in another. Only what we actually know is shown: no waitlist or reminder buttons we can't back up.
def nice_time(t):
    """'19:30' -> '7:30pm', '12:00' -> '12pm' (same as niceTime() in app.js). Anything else stays as it is."""
    m_ = re.fullmatch(r"(\d{1,2}):(\d{2})", (t or "").strip())
    if not m_:
        return t or ""
    h_, mi_ = int(m_.group(1)), m_.group(2)
    return f'{h_ % 12 or 12}{"" if mi_ == "00" else ":" + mi_}{"am" if h_ < 12 else "pm"}'

def onsale_when(o):
    """'2026-12-19T10:00' -> 'Fri 19 Dec, 10am' (time only when we know it)."""
    x_ = d(o[:10])
    return f'{x_.strftime("%a")} {x_.day} {x_.strftime("%b")}' + (f', {nice_time(o[11:16])}' if len(o) >= 16 and o[11:16] != "00:00" else "")

# Promoters' general tour pages aren't somewhere to buy (Dec 2026 audit): their event-specific ticket links are fine
# (Frontier's frntr.co, Live Nation /event/ pages, Metropolis and Leap ticket outlets), a tour overview page isn't.
PROMOTER_HOSTS = ("untitledgroup.com.au", "sbmpresents.com", "lovepolice.com.au", "tegdainty.com", "noisygroup.com.au", "thephoenix.au",
                  "frontiertouring.com", "totaltouring.com.au", "livenation.com.au", "teglive.com.au", "metropolistouring.com",
                  "handsometours.com", "chuggentertainment.com", "secretsounds.com", "destroyalllines.com", "mjrpresents.com.au",
                  "aagpresents.com", "soundsaround.com.au")
_SELLER_OR_EVENT = re.compile(r"/(event|events)/[^/?]+|/outlet/|edp\d+|/buy|/book|/tickets?/[^/?]+", re.I)
GENERIC_PATH = re.compile(r"^/?(whats-?on|events?|gigs?|live-?music|entertainment|shows?|music|calendar|tickets?|bookings?|book|home|"
                          r"index\.html?|live|whats-?on/[a-z-]*music|upcoming(-events)?|venue)?/?$", re.I)
SELLER_HOSTS = ("undertheradar.co.nz", "iticket.co.nz", "oztix.com.au", "moshtix.com.au", "humanitix.com", "ticketmaster.com.au", "ticketek.com.au", "pxf.io", "axs.com", "eventbrite.com",
                "eventbrite.com.au", "trybooking.com", "stickytickets.com.au", "megatix.com.au", "ticketsearch.com", "eventfinda.com.au", "dice.fm",
                "ticketebo.com.au", "qtix.com.au", "gotix.com.au", "iwannaticket.com.au", "feverup.com", "ticketfairy.com", "showclix.com", "universe.com", "yourkind.io")
# Same seller patterns as scripts/ticket_audit.py SELLER, so the build and the audit agree on what a ticket seller is.
_SELLER_RX = re.compile(r"oztix|moshtix|humanitix|ticketmaster|ticketek|pxf\.io|axs\.com|eventbrite|trybooking|stickytickets|megatix|"
                        r"ticketsearch|eventfinda|dice\.fm|ticketebo|qtix|gotix|iwannaticket|flicket|eventflo|123tix|triniq|showticks|"
                        r"feverup|ticketfairy|tickettailor|ticketbooth|ticketlink|seeitlive|leapevents|frntr\.co|untld\.group|simpletix|red61|(^|\.)universe\.com$|(^|\.)yourkind\.io$|"
                        r"^tickets\.|^tix\.|^boxoffice\.|^splash\.|livenation\.com\.au$|livenation\.co\.nz$")
def _is_seller(h):
    return (any(h == x or h.endswith("." + x) for x in SELLER_HOSTS) or h.startswith(("tickets.", "tix.", "ticketing.", "boxoffice."))
            or bool(_SELLER_RX.search(h)))

# Allow-only ticket buttons (Dec 2026): a gig gets "Get tickets" only when its link goes to a ticket seller, or to a website
# that's been checked and approved in data/ticket_hosts_checked.json ({host: {"ok": true/false, "kind", "checked", "why"}}).
# Any other website (new, unchecked, or checked and not somewhere to buy) shows "Details" to our own gig page instead.
# The every-second-day ticket link check task opens new websites and records them there.
try:
    TICKET_HOSTS = json.load(open(ROOT / "data" / "ticket_hosts_checked.json", encoding="utf-8"))
except (OSError, ValueError):
    TICKET_HOSTS = {}
def ticket_site_ok(u):
    """True if a gig's ticket link may show "Get tickets": a ticket seller, or a website checked as somewhere to buy."""
    h = link_host(u)
    if not h: return False
    if _is_seller(h): return True
    parts = h.split(".")
    for i in range(len(parts) - 1):
        r_ = TICKET_HOSTS.get(".".join(parts[i:]))
        if r_ is not None:
            return bool(r_.get("ok"))
    return False
# Websites gigs link to that aren't approved yet, for the ticket link check: written next to the build as
# ticket_hosts_pending.json ({host: {"gigs": n, "example": url}}), not published and not committed.
TICKET_PENDING = {}
_PENDING_PATH = str(ROOT / "ticket_hosts_pending.json")
def _save_ticket_pending():
    try:
        out_ = dict(sorted(TICKET_PENDING.items(), key=lambda kv: -len(kv[1]["gigs"])))
        out_ = {h: {"gigs": len(v["gigs"]), "example": v["example"], "known": h in TICKET_HOSTS} for h, v in out_.items()}
        open(_PENDING_PATH, "w", encoding="utf-8").write(
            json.dumps(out_, ensure_ascii=False, indent=1) + "\n")
    except OSError:
        pass
import atexit as _atexit
_atexit.register(_save_ticket_pending)
def promoter_page(u):
    h = link_host(u)
    return any(h == x or h.endswith("." + x) for x in PROMOTER_HOSTS) and not h.startswith("tickets.") and not _SELLER_OR_EVENT.search(_urlparse(u).path)
def venue_homepage(u):
    """A pub or venue's home or what's-on page: no tickets for this gig there, so no "Get tickets" promise."""
    h = link_host(u)
    return bool(h) and not _is_seller(h) and not promoter_page(u) and bool(GENERIC_PATH.match(_urlparse(u).path or "/"))
def tix(s, campaign="gig"):
    """What to say about tickets for a gig: {"tags": [(class, text)], "label", "url", "ext", "kind"}."""
    kind = link_kind(s["url"])
    if venue_link(s) or (kind == "tickets" and venue_homepage(s["url"])):
        kind = "venue"   # the venue's own site: no online tickets found (free, or pay at the door)
    elif kind == "tickets" and promoter_page(s["url"]):
        kind = "info"    # a promoter's tour overview: our venue page rather than another site with no tickets on it
    pending = kind == "tickets" and not ticket_site_ok(s["url"])
    if pending:
        _p = TICKET_PENDING.setdefault(link_host(s["url"]), {"gigs": set(), "example": s["url"]})
        _p["gigs"].add(s.get("id"))
        kind = "info"    # not a ticket seller or an approved website (yet): no "Get tickets" promise
    # nowhere to buy: lists send people to our own gig page ("Details"); the gig page itself offers the venue page
    here_ = ({"url": f"/venues/{venue_slug(s)}.html", "label": "Venue info"} if campaign == "gig-page"
             else {"url": gig_path(s), "label": "Details"})
    tu = add_utm(s["url"], campaign)
    tags = [("free", "Free")] if gigfacts.is_free(s) else []
    if s.get("status") == "sold out":
        rs = gigfacts.resale_for(s["url"])
        if not rs and kind in ("info", "venue"):   # nowhere to buy or resell: our venue page, not a promoter's or band's homepage
            return {"tags": [("soldout", "Sold out")], "kind": "info", "ext": False, "pending": pending, **here_}
        return {"tags": [("soldout", "Sold out")], "kind": "resale" if rs or kind == "resale" else kind, "ext": True,
                "url": rs["url"] if rs else tu,
                "label": f'Resale: {rs["name"]}' if rs else ("Resale tickets" if kind == "resale" else "Check for resale")}
    if kind == "venue":
        return {"tags": tags, "kind": "venue", "ext": True, "url": tu, "label": "Venue info"}
    if kind == "tickets":
        soon = bool(s.get("onsale")) and s["onsale"][:10] > TODAY_S
        return {"tags": tags, "kind": "tickets", "ext": True, "url": tu, "label": f'On sale {onsale_when(s["onsale"])}' if soon else "Get tickets"}
    if kind == "resale":
        return {"tags": tags, "kind": "resale", "ext": True, "url": tu, "label": "Resale tickets"}
    # only on a listing site (Songkick and the like) or a website not checked yet: nowhere to buy, so stay on Live Louder
    return {"tags": tags, "kind": "info", "ext": False, "pending": pending, **here_}

def tix_tags(t_):
    return "".join(f'<span class="tag {c_}">{e(x_)}</span>' for c_, x_ in t_["tags"])

def gig_row(s, show_artist=True, show_city=True, more=None):
    """more: (how many other shows this artist has in the list it came from, their other cities or None).
    Used by one_per_artist() lists, so a touring act gets one row with '+3 more dates' instead of four rows."""
    who = f'<a class="gname" href="{gig_path(s)}">{e(s["artist"])}</a>' if show_artist else ""
    sup = f'<span class="gsup">with {e(", ".join(s["support"]))}</span>' if s["support"] and show_artist else ""
    # show_city: True = "Venue, City" (national lists); "suburb" = "Venue, Suburb" (a city's own guide, where the city says nothing)
    place_ = (s.get("suburb") or s["city"]) if show_city == "suburb" else s["city"] if show_city else ""
    where = f'<a class="vlink" href="/venues/{venue_slug(s)}.html">{e(s["venue"])}</a>' + (", " + e(place_) if place_ else "")
    # the weekday becomes "Tonight", "Today" or "Tomorrow" in the browser (src/app.js llDay), so it's right after midnight too
    wd = f'<span class="wd" data-d="{s["date"]}" data-t="{e(s["time"] or "")}">{d(s["date"]).strftime("%a")}</span>'
    t = f" · {wd} {e(nice_time(s['time']))}" if s["time"] else f" · {wd}"
    t_ = tix(s)
    sale = tix_tags(t_)
    track_ = (f' data-tk="{t_["kind"]}" data-seller="{e(link_host(t_["url"]) if t_["ext"] else "")}" data-artist="{e(s["artist"])}" data-venue="{e(s["venue"])}" '
              f'data-city="{e(s["city"])}"')
    if t_["ext"]:
        rcls_ = ' class="resale"' if t_["kind"] == "resale" else ""
        buy_ = f'<a{rcls_} href="{e(t_["url"])}" rel="noopener"{track_}>{e(t_["label"])} ↗</a>'
        if s.get("status") == "sold out":
            buy_ += '<a class="safe" href="/safe-tickets.html">Buying safely →</a>'
    else:
        buy_ = f'<a href="{e(t_["url"])}">{e(t_["label"])} →</a>'
    snap = json.dumps({"id": s["id"], "d": s["date"], "tm": s["time"], "a": s["artist"], "s": slug(s["artist"]), "v": s["venue"],
                       "c": s["city"], "u": s["url"], "vs": venue_slug(s), "p": gig_path(s)}, separators=(",", ":"))
    save = f'<button class="save" type="button" data-gig="{e(snap)}" aria-pressed="false" title="Save to My gigs" aria-label="Save to My gigs"><i class=ic-heart aria-hidden=true></i></button>'
    return (f'<li class="gig{" th" if show_artist else ""}" data-date="{s["date"]}" data-city="{e(s["city"])}"><a class="gd" href="{gig_path(s)}" aria-label="Gig details"><b>{d(s["date"]).day}</b>'
            f'<small>{d(s["date"]).strftime("%b")}</small></a>{gthumb(s) if show_artist else ""}<div class="gi">{who}{sup}<span class="gw">{where}{t}</span>{sale}{_more_link(s, more)}</div>'
            f'<div class="ga">{buy_}<span class="ga2"><a class="cal" href="{e(gcal(s, s["artist"]))}" rel="noopener" title="Add to calendar" aria-label="Add to calendar"><i class=ic-cal aria-hidden=true></i></a>{save}</span></div></li>')

def _more_link(s, more):
    if not more or more[0] < 1: return ""
    n, cities = more
    where_ = f': {", ".join(cities[:4])}{" and more" if len(cities) > 4 else ""}' if cities else ""
    return f'<a class="gmore" href="/artists/{slug(s["artist"])}.html">+{n} more {"date" if n == 1 else "dates"}{e(where_)} →</a>'

def one_per_artist(xs, limit=None, cities=False):
    """Keeps each artist's first show only (xs should be in date order) and counts the rest, for lists of picks
    where four rows of the same act would crowd everything else out. Returns (shows, {slug: (more, other cities)})."""
    first, rest = {}, {}
    for x in xs:
        k = slug(x["artist"])
        if k not in first: first[k] = x
        else: rest.setdefault(k, []).append(x)
    out = list(first.values())[:limit] if limit else list(first.values())
    more = {}
    for x in out:
        r = rest.get(slug(x["artist"]), [])
        cs = [c for c in dict.fromkeys(y["city"] for y in r) if c != x["city"]] if cities else None
        more[slug(x["artist"])] = (len(r), cs)
    return out, more

def _g1(xs):
    """Genre pages: the next 100 acts, one row each, with their other cities."""
    out, more = one_per_artist(xs, 100, cities=True)
    return out, more

def gig_list(items, more=None, **kw):
    out, month = "", None
    for s in items:
        m = d(s["date"]).strftime("%B %Y")
        if m != month:
            out += ("</ul>" if month else "") + f'<h3 class="month">{m}</h3><ul class="gigs">'
            month = m
        out += gig_row(s, more=(more or {}).get(slug(s["artist"])), **kw)
    return out + ("</ul>" if month else '<p class="note">No upcoming gigs listed right now.</p>')

def chips(cur=None):
    return '<nav class="chips" aria-label="Cities">' + "".join(
        f'<a href="/gigs/{slug(c)}.html"{" aria-current=page" if c == cur else ""}>{e(c)}</a>' for c in MAIN_CITIES) + '<a href="/gigs/regional.html">Regional</a></nav>'

# Australia outline (lon, lat), simplified, for the tour maps.
AUS = [(142.5,-10.7),(143.5,-14.0),(145.3,-15.0),(145.9,-17.0),(146.3,-18.9),(148.8,-20.3),(150.8,-22.6),(153.0,-25.3),(153.6,-28.2),
       (153.0,-31.0),(152.0,-32.6),(151.2,-33.9),(150.1,-36.3),(149.9,-37.5),(148.2,-37.8),(146.3,-39.1),(144.9,-37.9),(143.6,-38.8),
       (141.0,-38.1),(140.0,-37.4),(139.6,-36.2),(138.1,-35.6),(138.4,-34.6),(137.5,-35.0),(136.0,-34.9),(135.8,-34.7),(134.2,-32.7),
       (131.1,-31.5),(128.9,-31.7),(126.1,-32.3),(123.5,-33.9),(120.0,-33.9),(117.9,-35.1),(115.0,-34.3),(115.7,-32.6),(115.0,-30.0),
       (114.1,-26.4),(113.4,-24.0),(114.0,-21.8),(116.7,-20.6),(118.6,-20.3),(121.0,-19.5),(122.2,-17.9),(123.6,-16.6),(125.0,-15.0),
       (127.0,-13.9),(128.3,-15.0),(129.5,-14.9),(130.3,-12.7),(131.5,-12.2),(132.6,-11.4),(135.0,-12.2),(136.7,-12.2),(135.9,-13.6),
       (135.4,-14.9),(137.6,-16.2),(139.3,-17.4),(140.8,-17.4),(141.6,-15.0),(141.6,-12.5)]
TAS = [(144.6,-40.7),(146.6,-41.1),(148.3,-40.9),(148.3,-42.2),(147.6,-43.1),(146.0,-43.6),(145.2,-42.2)]

def proj(lon, lat):
    return (lon - 112.5) * 9.0, (-lat - 9.5) * 10.0

def tour_map(cities):
    if NZ: return ""   # the outline map is Australia
    pts = [(c, CITY_GEO[c]) for c in cities if CITY_GEO.get(c)]
    if not pts:
        return ""
    poly = lambda P: " ".join(f"{proj(x, y)[0]:.1f},{proj(x, y)[1]:.1f}" for x, y in P)
    dots = ""
    for c, (la, lo) in pts:
        x, y = proj(lo, la)
        anchor, dx = ("end", -12) if x > 300 else ("start", 12)
        dots += (f'<circle cx="{x:.1f}" cy="{y:.1f}" r="13" class="pulse"/><circle cx="{x:.1f}" cy="{y:.1f}" r="7" class="dot"/>'
                 f'<text x="{x + dx:.1f}" y="{y + 5:.1f}" text-anchor="{anchor}">{e(c)}</text>')
    label = ", ".join(c for c, _ in pts)
    return (f'<figure class="map"><svg viewBox="0 0 390 350" role="img" aria-label="Tour map: {e(label)}">'
            f'<polygon points="{poly(AUS)}" class="land"/><polygon points="{poly(TAS)}" class="land"/>{dots}</svg></figure>')

def countdown(date, label):
    return (f'<div class="count-box" data-countdown="{date}"><b class="cd-num">–</b><span class="cd-lab">days to go</span>'
            f'<small>{e(label)}</small></div>')

def news_card(n, big=False):
    a = artists.get(slug(n.get("artist", "")))
    if NZ and not (a or {}).get("photo") and (dz.get(n.get("artist", "")) or {}).get("picture"):   # an act with no New Zealand dates
        a = {"name": n["artist"], "photo": _dz_photo(dz[n["artist"]]["picture"])}
    pic = art(a, "art nart") if a else ""
    blurb = plain(n["body"]).split(". ")[0].rstrip(".") + "."
    para = f"<p>{e(blurb)}</p>" if big else ""
    return (f'<a class="ncard{" big" if big else ""}" href="/news/{n["slug"]}.html">{pic}<div class="nbody"><span class="ntag">{e(n["tag"])}</span>'
            f'<h3>{e(n["title"])}</h3>{para}<span class="ndate">{fmt(n["date"], False)}</span></div></a>')

def story_card(s):
    return f'<a class="storycard" href="/stories/{s["slug"]}.html"><h3>{e(s["title"])}</h3><p>{e(s["dek"])}</p></a>'

STORY_IMG = re.compile(r'<img[^>]+src="([^"]+)"')
def story_pic(s, cls):
    """A story's picture (Dec 2026): its own "image" if set, else the first photo in the story (Wikimedia Commons, credited
    in the story), else the photo of the act it's about, else the black poster with the act's name. Same look as the news cards."""
    src = s.get("image") or (STORY_IMG.search(s.get("body", "")) or [None, None])[1]
    if src:
        return f'<div class="{cls}"><img src="{e(html.unescape(src))}" alt="" loading="lazy"></div>'
    a = artists.get(slug(s.get("artist", "")))
    if a:
        return art(a, cls)
    pic_ = photo_of(s["artist"]) if s.get("artist") else ""
    if pic_:
        return f'<div class="{cls}"><img src="{e(pic_)}" alt="{e(s["artist"])}" loading="lazy"></div>'
    return poster(s.get("artist") or s["title"], "", cls, "div")

def story_ncard(s, big=False):
    """A story in the same card as a news item."""
    para = f'<p>{e(s["dek"])}</p>' if big else ""
    return (f'<a class="ncard{" big" if big else ""}" href="/stories/{s["slug"]}.html">{story_pic(s, "art nart")}<div class="nbody"><span class="ntag">{e(s.get("kind") or "Story")}</span>'
            f'<h3>{e(s["title"])}</h3>{para}<span class="ndate">{fmt(s["date"], False)}</span></div></a>')

if OUT.exists():
    shutil.rmtree(OUT)
OUT.mkdir()

# ---------------------------------------------------------------- ticket sales (presales and on-sales)
try:
    from zoneinfo import ZoneInfo
    SYD = ZoneInfo("Australia/Sydney")
except Exception:
    SYD = dt.timezone(dt.timedelta(hours=11))
def sale_time(v):
    """Ticketmaster sale times are UTC ('...Z'); curated ones are Sydney local 'YYYY-MM-DDTHH:MM'. Returns a Sydney datetime."""
    if not v:
        return None
    try:
        if v.endswith("Z") or "+" in v[10:]:
            return dt.datetime.fromisoformat(v.replace("Z", "+00:00")).astimezone(SYD)
        return dt.datetime.fromisoformat(v if "T" in v else v + "T09:00").replace(tzinfo=SYD)
    except ValueError:
        return None

def sale_fmt(x):
    t = x.strftime("%-I:%M%p").lower().replace(":00", "")
    return f'{x.strftime("%a %-d %b")}, {t}'

def sale_gcal(title, x, url):
    st = x.astimezone(dt.timezone.utc)
    en = st + dt.timedelta(minutes=30)
    f = lambda y: y.strftime("%Y%m%dT%H%M%SZ")
    return ("https://calendar.google.com/calendar/render?action=TEMPLATE&text=" + quote_plus(title)
            + f"&dates={f(st)}/{f(en)}&details=" + quote_plus("Tickets: " + url))

now_syd = dt.datetime.now(SYD)
horizon = now_syd + dt.timedelta(days=21)
recent = now_syd - dt.timedelta(days=7)
sales = {}  # (artist, kind, name, start) -> info
def add_sale(artist, kind, name, when, city, url, link):
    if not when or not (recent <= when <= horizon):
        return
    k = (artist, kind, name, when.isoformat())
    x = sales.setdefault(k, {"artist": artist, "kind": kind, "name": name, "when": when, "cities": [], "url": url, "link": link})
    if city and city not in x["cities"]:
        x["cities"].append(city)
for s_ in tm:
    al = f"/artists/{slug(s_['artist'])}.html"
    add_sale(s_["artist"], "General sale", "", sale_time(s_.get("onsale", "")), s_["city"], s_["url"], al)
    for pr in s_.get("presales", []):
        add_sale(s_["artist"], "Presale", pr.get("name", "Presale"), sale_time(pr.get("start", "")), s_["city"], s_["url"], al)
for t in tours:
    al = f"/artists/{slug(t['artist'])}.html"
    cities = sorted({x[1] for x in t["dates"]})
    if t.get("onsale"):
        for c in cities:
            add_sale(t["artist"], "General sale", "", sale_time(t["onsale"]), c, add_utm(t.get("tickets") or t["source"], "on-sale"), al)
    for pr in t.get("presales", []):
        for c in cities:
            add_sale(t["artist"], "Presale", pr.get("name", "Presale"), sale_time(pr.get("start", "")), c, add_utm(t.get("tickets") or t["source"], "on-sale"), al)
upcoming_sales = sorted([x for x in sales.values() if x["when"] >= now_syd], key=lambda x: x["when"])
_unk = presales.unknown(x["name"] for x in upcoming_sales if x["kind"] == "Presale")
if _unk: print("presales with no how-to yet (add to src/presales.py):", "; ".join(_unk))
just_sales = sorted([x for x in sales.values() if x["when"] < now_syd and x["kind"] == "General sale"], key=lambda x: x["when"], reverse=True)

def sale_row(x, past=False):
    label = (f'{e(x["name"])} presale' if x["kind"] == "Presale" and x["name"] and "presale" not in x["name"].lower()
             else e(x["name"]) if x["kind"] == "Presale" else "General public on-sale")
    rem = "" if past else f'<a class="cal" href="{e(sale_gcal(x["artist"] + " tickets: " + (x["name"] or "on sale"), x["when"], x["url"]))}" rel="noopener">⏰ Remind me</a>'
    cls = "presale" if x["kind"] == "Presale" else "general"
    # How to get into this presale (src/presales.py), so people can join in time rather than find out on the day.
    h_ = presales.help_for(x["name"]) if x["kind"] == "Presale" and not past else None
    how_ = (f'<span class="shelp"><b>{e(h_["who"])}.</b> {e(h_["how"])} '
            + (f'<a href="{e(h_["url"])}" rel="noopener">{e(h_["link"])} ↗</a>' if h_["url"] else f'<a href="/presales.html#{h_["id"]}">How it works →</a>')
            + '</span>') if h_ else (f'<span class="shelp"><a href="/presales.html">How to get into presales →</a></span>' if x["kind"] == "Presale" and not past else "")
    return (f'<li class="sale {cls}"><div class="sw"><b>{x["when"].day}</b><small>{x["when"].strftime("%b")}</small></div>'
            f'<div class="si"><a class="gname" href="{x["link"]}">{e(x["artist"])}</a><span class="stype">{label}</span>'
            f'<span class="gw">{e(sale_fmt(x["when"]))} {e(x["when"].tzname() or "")} · {e(", ".join(x["cities"][:6]))}</span>{how_}</div>'
            f'<div class="ga"><a href="{e(x["url"])}" rel="noopener">Get tickets ↗</a>{rem}</div></li>')

# ---------------------------------------------------------------- home
featured = [s for s in shows if slug(s["artist"]) in curated] or shows
# "Big shows coming up": one card per artist (soonest show first), with their date range and cities,
# linking to the artist's page where every date is listed.
def tour_stub(a_name, ss):
    a_ = artists.get(slug(a_name)) or {}
    first, last = d(ss[0]["date"]), d(ss[-1]["date"])
    u_ = re.sub(r"/1000x1000-", "/500x500-", a_.get("photo") or big_img(a_) or (vguides.get(venue_slug(ss[0])) or {}).get("photo", ""))
    if u_:
        face = f'<span class="gcpic" style="background-image:url(&quot;{e(u_)}&quot;)"></span>'
    else:
        face = poster(a_name, a_.get("gb", ""))
    if len(ss) == 1:
        when = f'{first.strftime("%a")} {first.day} {first.strftime("%b")}'
        where = f'{e(ss[0]["venue"])}, {e(ss[0]["city"])}'
        href = gig_path(ss[0])
    else:
        when = f'{first.day} {first.strftime("%b")} – {last.day} {last.strftime("%b")}'
        cities = list(dict.fromkeys(x["city"] for x in ss))
        where = e(", ".join(cities[:4]) + (f" + {len(cities) - 4} more" if len(cities) > 4 else ""))
        href = f'/artists/{slug(a_name)}.html'
    n = f'<span class="gcn">{len(ss)} shows</span>' if len(ss) > 1 else ""
    return (f'<a class="gcard big" data-date="{ss[-1]["date"]}" href="{href}">{face}<span class="gcd"><b>{first.day}</b><small>{first.strftime("%b")}</small></span>{n}'
            f'<span class="gcin"><strong>{e(a_name)}</strong><span><b>{when}</b> · {where}</span></span></a>')

by_artist = {}
for s in featured:
    by_artist.setdefault(s["artist"], []).append(s)
stubs = [tour_stub(a_n, ss) for a_n, ss in sorted(by_artist.items(), key=lambda kv: kv[1][0]["date"])[:14]]
week_end = (TODAY.date() + dt.timedelta(days=7)).isoformat()
this_week = [s for s in shows if s["date"] < week_end][:12]
onsale = {}
for s in tm:
    if s["onsale"] and TODAY_S < s["onsale"][:10] <= (TODAY.date() + dt.timedelta(days=21)).isoformat():
        onsale.setdefault(slug(s["artist"]), s)
onsale = sorted(onsale.values(), key=lambda s: s["onsale"])[:8]
announced = sorted(tours, key=lambda t: t.get("added", ""), reverse=True)[:6]
fortnight = (TODAY.date() + dt.timedelta(days=14)).isoformat()
gotw = next((s for s in featured if s["date"] <= fortnight), featured[0] if featured else None)

def tour_card(t):
    a = artists[slug(t["artist"])]
    first = fmt(a["shows"][0]["date"]) if a["shows"] else "Dates to come"
    where = ", ".join(a["cities"]) or t.get("note", "")
    return (f'<a class="card tcard" href="/artists/{a["slug"]}.html">{art(a, "art tart")}<div class="tc"><h3>{e(t["artist"])}</h3><div class="meta">{e(t["tour"])}</div>'
            f'<div><span class="first">From {e(first)}</span><br><span class="meta">{e(where)}</span></div></div></a>')

# A festival's place line. One regional town gets its state ("Texas, QLD" reads as the US otherwise); metros and
# multi-town tours stay as plain names.
_FP_STATE = {}
for _k in (json.loads((ROOT / "data/fest_places.json").read_text()) if (ROOT / "data/fest_places.json").exists() else {}):
    _t, _, _s = _k.partition("|"); _FP_STATE.setdefault(_t, _s)
def fest_where(f, towns_=None, sep=", "):
    ts_ = list(dict.fromkeys(towns_ if towns_ is not None else [x[1] for x in f["dates"]]))
    if len(ts_) == 1 and ts_[0] not in CITY_STATE:
        st_ = f.get("state") or _FP_STATE.get(ts_[0]) or ((globals().get("towns") or {}).get(ts_[0]) or {}).get("state")
        if st_: return f"{ts_[0]}{sep}{st_}"
    return ", ".join(ts_)
def fest_card(f):
    places = fest_where(f)
    return (f'<a class="fcard" href="/festivals/{f["slug"]}.html"><span class="ntag">Festival guide</span><h3>{e(f["name"])}</h3>'
            f'<p>{e(f["when"])} · {e(places)}</p><p class="meta">{e(", ".join(f["headliners"]))} and more</p></a>')

disc = "".join(f'<circle r="{r}" fill="none" stroke="#333" stroke-width="1.2"/>' for r in range(96, 238, 9))
news_html = ""
if news:
    news_html = (f'<section class="band newsband"><div class="wrap"><div class="shead"><h2>Latest news</h2><span class="shlinks"><a href="/stories/index.html">Stories</a> · <a href="/scene/index.html">Scene</a> · <a href="/news/index.html">All news →</a></span></div>'
                 f'<div class="newsgrid">{news_card(news[0], True)}<div class="nlist">{"".join(news_card(n) for n in news[1:5])}</div></div></div></section>')
gotw_html = ""
if gotw:
    ga = artists[slug(gotw["artist"])]
    blurb = (ga["tour"] or {}).get("note") or "One of the biggest shows on the calendar this fortnight."
    gotw_html = (f'<section class="band gotw"><div class="wrap gotwrap">{art(ga, "art gart")}<div class="gtext"><span class="ntag light">Gig of the week</span>'
                 f'<h2><a href="/artists/{ga["slug"]}.html">{e(ga["name"])}</a></h2><p class="gotw-where">{e(gotw["venue"])}, {e(gotw["city"])} · {fmt(gotw["date"])}</p>'
                 f'<p>{e(blurb)}</p><a class="btn" href="/artists/{ga["slug"]}.html#dates">Dates &amp; tickets →</a></div>'
                 f'{countdown(gotw["date"], gotw["city"])}</div></section>')
week_html = gig_list(this_week) if this_week else '<p class="note">Check the <a href="/gigs/index.html">gig guide</a> for what is on.</p>'
onsale_html = ""
wk_sales = [x for x in upcoming_sales if x["when"] <= now_syd + dt.timedelta(days=7)]
sales_title = "Tickets on sale this week" if wk_sales else "Tickets on sale soon"
sales_html = ""
if wk_sales or upcoming_sales:
    sales_html = (f'<section class="band salesband"><div class="wrap"><div class="shead"><h2>{sales_title}</h2><a href="/on-sale.html">Every presale &amp; on-sale →</a></div>'
                  f'<p class="note" style="margin-top:0">Presales first. Tap ⏰ Remind me and it goes straight in your calendar.</p>'
                  f'<ul class="sales">{"".join(sale_row(x) for x in (wk_sales or upcoming_sales)[:6])}</ul></div></section>')
STATES = ["NZ"] if NZ else ["NSW", "VIC", "QLD", "WA", "SA", "TAS", "ACT", "NT"]
def venue_form(town="", state="", title="Know a local venue we're missing?", intro="Tell us where the bands play near you. We'll add the venue and its gigs, usually within a day or two."):
    """"Tell us your local venues" (Netlify form "venue"): goes to the venue gig finder's list."""
    st = "".join(f'<option{" selected" if x == state else ""}>{x}</option>' for x in STATES)
    return (f'<form class="card venueform" name="venue" method="POST" action="/venue-thanks.html" data-netlify="true" netlify-honeypot="bot-field">'
            f'<h3>{e(title)}</h3><p>{e(intro)}</p><input type="hidden" name="form-name" value="venue"><p hidden><label>Leave this empty <input name="bot-field"></label></p>'
            f'<div class="vfrow"><label>Venue name<input name="venue" required maxlength="120" placeholder="e.g. {"Wunderbar" if NZ else "The Hotel Blackheath"}"></label>'
            f'<label>Town or suburb<input name="town" required maxlength="80" value="{e(town)}" placeholder="e.g. {"Lyttelton" if NZ else "Blackheath"}"></label>'
            + ('<input type="hidden" name="state" value="NZ"></div>' if NZ else f'<label>State<select name="state">{st}</select></label></div>') +
            f'<label>Where they list their gigs <small>(optional: website, Oztix, Humanitix, Moshtix or Facebook page)</small><input name="url" type="url" maxlength="200" placeholder="https://"></label>'
            f'<fieldset class="vrole"><legend>You are…</legend><label><input type="radio" name="role" value="local" checked> A local who goes there</label>'
            f'<label><input type="radio" name="role" value="band"> In a band that plays there</label><label><input type="radio" name="role" value="venue"> From the venue</label></fieldset>'
            f'<label>Your email <small>(optional, only if you\'d like to hear when it\'s added)</small><input name="email" type="email" maxlength="120"></label>'
            f'<button class="btn">Add this venue</button></form>')

city_opts_near = "".join(f'<option value="{e(c)}" data-slug="{slug(c)}" data-lat="{CITY_CENTRE.get(c, ("", ""))[0]}" data-lon="{CITY_CENTRE.get(c, ("", ""))[1]}">{e(c)}</option>' for c in MAIN_CITIES)
near_c = MAIN_CITIES[0] if MAIN_CITIES else "Sydney"
near_fallback = "".join(gcard(s) for s in [s for s in shows if s["city"] == near_c][:6])
# Walking distance (2 km), just my suburb (by name), then km. With no choice saved, the page picks the smallest
# distance with a good number of gigs (app.js), so 5 km in the middle of a city and 25 km or more out of town.
km_opts = "".join(f'<option value="{k}" data-t="{t}"{" selected" if k == "25" else ""}>{t}</option>' for k, t in
                  (("2", "Walking distance"), ("sub", "Just my suburb"), ("5", "Within 5 km"), ("10", "Within 10 km"), ("25", "Within 25 km"),
                   ("50", "Within 50 km"), ("100", "Within 100 km"), ("200", "Within 200 km")))
near_html = (f'<section class="band nearband" id="near"><div class="wrap"><div class="shead"><h2>Gigs near you</h2>'
             f'<div class="nearctl"><button class="locbtn" id="nearLoc" type="button" aria-expanded="false" aria-controls="locBox"><i class=ic-pin aria-hidden=true></i> <span id="nearWhere">{e(near_c)}</span> <small>Change</small></button>'
             f'<select id="nearKm" aria-label="How far you\'ll travel" hidden>{km_opts}</select></div></div>'
             f'<div class="locbox" id="locBox" hidden><button class="btn" id="locGps" type="button"><i class=ic-pin aria-hidden=true></i> Use my location</button>'
             f'<form id="locForm" class="locform"><input name="q" placeholder="Or type your town or postcode, e.g. Blackheath" aria-label="Your town or postcode" autocomplete="address-level2"><button class="btn ghost">Set</button></form>'
             f'<label class="citypick"><span>or a city</span><select id="nearCity" aria-label="Your city"><option value="" disabled>Pick a city…</option>{city_opts_near}</select></label>'
             f'<p class="note" id="locMsg">Your location stays on this device. We only use it to sort gigs by distance.</p></div>'
             f'<p class="note nearsum" id="nearSum"></p>'
             f'<div class="nearlist" id="nearList">{near_fallback}</div><div class="nearsuggest" id="nearSuggest" hidden>{venue_form()}</div>'
             f'<p class="nearlinks"><a class="btn" href="/gigs/index.html?tonight=1"><i class=ic-pin aria-hidden=true></i> Tonight near me</a> <a class="btn ghost" id="nearWk" href="/gigs/{slug(near_c)}-this-weekend.html">This weekend in&nbsp;<span class="nc">{e(near_c)}</span></a> '
             f'<a class="btn ghost" id="nearAll" href="/gigs/{slug(near_c)}.html">All&nbsp;<span class="nc">{e(near_c)}</span>&nbsp;gigs</a></p></div></section>')
genre_count = {g: sum(1 for a in artists.values() if a["gb"] == g and a["shows"]) for g in GENRE_LIST}
genre_html = ""
if GENRE_LIST:
    genre_html = ('<section class="band genreband" style="padding-top:0"><div class="wrap"><div class="shead"><h2>Browse by genre</h2><a href="/genres/index.html">All genres →</a></div>'
                  '<nav class="chips gchips" aria-label="Genres">' + "".join(f'<a href="/genres/{slug(g)}.html">{e(g)} <small>{genre_count[g]}</small></a>' for g in GENRE_LIST) + "</nav></div></section>")
fest_html = "".join(fest_card(f) for f in fests)
rel_items = [i for i in rels["items"] if i[0] == "2027" or i[0] >= TODAY_S][:8]
rel_html = "".join(f'<li><div class="when">{"TBC" if a == "2027" else d(a).strftime("%-d %b")}</div><div class="what"><strong>{e(b)} – {e(c)}</strong><span>{e(fm)}</span></div></li>' for a, b, c, fm in rel_items)
fest_h = "<h2>Festival guides</h2>"
picks_html = ""
if pick:
    g_, r_ = pick.get("gig") or {}, pick.get("record") or {}
    cards = ""
    if g_:
        ga_ = artists.get(slug(g_["artist"]))
        img_ = art(ga_, "art pk-art") if ga_ else ""
        when_ = f'{fmt(g_["date"])} · {e(g_.get("venue", ""))}, {e(g_.get("city", ""))}' if g_.get("date") else ""
        link_ = f'<a class="btn" href="/artists/{slug(g_["artist"])}.html#dates">Dates &amp; tickets →</a>' if ga_ else ""
        cards += (f'<div class="pk">{img_}<div><span class="ntag">Gig pick</span><h3>{e(g_["artist"])}</h3><p class="pk-when">{when_}</p>'
                  f'<p>{e(g_["text"])}</p>{link_}</div></div>')
    if r_:
        hit_ = (REL_DG.get(f'{r_["artist"]}|{r_["title"]}') or {}).get("hit") or {}
        cov_ = (f'<div class="art pk-art"><img src="{e(hit_["cover"])}" alt="{e(r_["artist"])} – {e(r_["title"])} cover" loading="lazy"></div>' if hit_.get("cover")
                else f'<div class="art pk-art poster" style="--h:{hue(r_["title"])}"><span>{e(r_["title"][:2].upper())}</span></div>')
        cards += (f'<div class="pk">{cov_}<div><span class="ntag">Record pick</span><h3>{e(r_["artist"])} – {e(r_["title"])}</h3>'
                  f'<p>{e(r_["text"])}</p><a class="btn" href="{HEATHEN + quote_plus(r_["artist"] + " " + r_["title"])}" rel="noopener">Find it on vinyl</a></div></div>')
    picks_html = (f'<section class="band picks"><div class="wrap"><div class="shead"><h2>Mick\'s picks</h2><span class="note">This week\'s gig and record, from the bloke who runs the place.</span></div>'
                  f'<div class="pkgrid">{cards}</div><p class="pk-sign">— Mick</p></div></section>')
# Homepage (Dec 2026 redesign, Live Nation-style): a full-width banner of 6 slides that changes every morning
# (big tour, news, festival, story, another tour, a record), then simple rows of 16:9 tiles: name and date,
# the whole tile is the link, one "See all" per row.
DAY = TODAY.toordinal()

def photo_of(name):
    """Artist photo for any act name: the site's artist photo, else their Deezer photo (festival acts are looked up too)."""
    a_ = artists.get(slug(name))
    if a_ and (a_.get("photo") or big_img(a_)):
        return big_img(a_) or a_["photo"]
    pic_ = (dz.get(name) or {}).get("picture", "")
    return _dz_photo(pic_)

def rot(items, k=0):
    """Today's pick from a list (a different one each day; repeats after a while are fine)."""
    return items[(DAY + k) % len(items)] if items else None

def collage(names, n, cls):
    pics = [p_ for p_ in (photo_of(x) for x in names) if p_]
    pics = list(dict.fromkeys(pics))
    if not pics:
        return ""
    sz = "250x250" if cls == "htcol" else "500x500"
    cells = "".join(f'<img src="{e(small_photo(pics[i % len(pics)], sz))}" alt="" loading="lazy" decoding="async">' for i in range(n))
    return f'<span class="{cls}">{cells}</span>'

def tile(href, title, sub, img="", inner="", name="", gb=""):
    if img:
        pic_ = f'<span class="htim"><img class="hti" src="{e(small_photo(img))}" alt="{e(title)}" loading="lazy" decoding="async">{inner}</span>'
    elif inner:
        pic_ = f'<span class="htim">{inner}</span>'
    else:
        pic_ = poster(name or title, gb, "htim")
    ext = ' rel="noopener"' if href.startswith("http") else ""
    return f'<a class="ht" href="{e(href)}"{ext}>{pic_}<b>{e(title)}</b><span>{e(sub)}</span></a>'

def hrow(title, link, tiles, extra=""):
    if not tiles:
        return ""
    return (f'<section class="hrow"><div class="wrap"><div class="hrh"><h2>{title}</h2>{extra}<a href="{link}">See all →</a></div>'
            f'<div class="htiles">{"".join(tiles)}</div></div></section>')

def when_span(ss):
    first, last = d(ss[0]["date"]), d(ss[-1]["date"])
    return f'{first.day} {first.strftime("%b")}' if len(ss) == 1 else f'{first.day} {first.strftime("%b")} – {last.day} {last.strftime("%b")}'

# ---- the banner
_HSLIDE_N = 0
def hslide(kind, title, line, href, cta, bg="", collage_names=None, cover=""):
    ext = ' rel="noopener"' if href.startswith("http") else ""
    if cover:
        back = (f'<span class="hmbg rec" aria-hidden="true" style="--u:url(&quot;{e(cover)}&quot;)"></span>'
                f'<span class="hmcover" aria-hidden="true"><img src="{e(cover)}" alt="" loading="lazy"></span>')
    elif collage_names:
        back = collage(collage_names, 8, "hmcol") or f'<span class="hmbg plain" style="--h:{hue(title)}"></span>'
    elif bg:
        global _HSLIDE_N
        _HSLIDE_N += 1
        srcset_ = (f'srcset="{e(small_photo(bg))} 500w, {e(bg)} 1000w" sizes="100vw"' if "/1000x1000-" in bg else "")
        if _HSLIDE_N == 1:
            back = f'<img class="hmbg" src="{e(bg)}" {srcset_} alt="" fetchpriority="high" decoding="async">'
        else:  # later slides wait until the page has loaded (see the small script after the banner)
            back = f'<img class="hmbg" data-src="{e(bg)}" {srcset_.replace("srcset=", "data-srcset=")} alt="" decoding="async">'
    else:
        back = f'<span class="hmbg plain" style="--h:{hue(title)}"></span>'
    return (f'<a class="hxs" href="{e(href)}"{ext}>{back}<span class="hmsh" aria-hidden="true"></span>'
            f'<span class="hxcap"><span class="ntag">{e(kind)}</span><strong{' class="long"' if len(title) > 34 else ""}>{e(title)}</strong><span class="hsub">{e(line)}</span>'
            f'<span class="hcta">{e(cta)}</span></span></a>')

used = set()
def tour_line(a_):
    t_ = a_.get("tour") or {}
    cs = list(dict.fromkeys(s["city"] for s in a_["shows"]))
    bits = [t_.get("tour") or ("Live in New Zealand" if NZ else "Australian tour"), f'{len(a_["shows"])} {"date" if len(a_["shows"]) == 1 else "dates"}', ", ".join(cs[:4]) + (" + more" if len(cs) > 4 else "")]
    return " · ".join(b for b in bits if b)
big_tours = sorted([artists[slug(t["artist"])] for t in tours if artists.get(slug(t["artist"])) and artists[slug(t["artist"])]["shows"]],
                   key=lambda a_: -len(a_["shows"]))
big_tours = [a_ for a_ in big_tours if photo_of(a_["name"])]
new_tours = [artists[slug(t["artist"])] for t in sorted(tours, key=lambda t: t.get("added", ""), reverse=True)
             if artists.get(slug(t["artist"])) and artists[slug(t["artist"])]["shows"] and photo_of(t["artist"])]
soon_fests = [f for f in fests if f.get("dates") and f["dates"][-1][0] >= TODAY_S and f["dates"][0][0] <= (TODAY.date() + dt.timedelta(days=150)).isoformat()]
soon_fests.sort(key=lambda f: -len(f.get("headliners", []) + f.get("lineup", [])))
all_stories = sorted(stories, key=lambda x: x["date"], reverse=True)
rel_cov = [(i, ((REL_DG.get(f"{i[1]}|{i[2]}") or {}).get("hit") or {}).get("cover", "")) for i in rels["items"] if (i[0] == "2027" or i[0] >= (TODAY.date() - dt.timedelta(days=14)).isoformat())]
rel_cov = [(i, c) for i, c in rel_cov if c]
slides = []
# First slide: the biggest gig near you this week. The page carries one slide per main city (in a <template>); the
# visitor's saved city, or a rough location from /api/geo (no popup), picks which one shows. Until then it's the
# biggest gig in the country this week. Biggest = largest Deezer following among acts with a photo.
_wk_end = (TODAY.date() + dt.timedelta(days=7)).isoformat()
# Only touring acts can headline it: on our Tours list, or playing 3+ dates across 2+ cities. A local band that shares
# a name with a famous act ("Tank" at a Newtown pub, matched on Deezer to the US singer) would otherwise win on fans.
_tour_slugs = {slug(t_["artist"]) for t_ in tours}
_reach = {}
for s_ in shows:
    if s_["date"] >= TODAY_S: _reach.setdefault(slug(s_["artist"]), set()).add((s_["date"], s_["city"]))
def _touring(s_):
    k_ = slug(s_["artist"]); r_ = _reach.get(k_, set())
    return k_ in _tour_slugs or (len(r_) >= 3 and len({c__ for _d, c__ in r_}) >= 2)
def _is_tek(u):
    h_ = link_host(u or "")
    return (h_ == "ticketek.com.au" or h_.endswith(".ticketek.com.au")) and not h_.startswith("marketplace.")
def _banner_ok(s_):
    # The banner says "Get tickets": only gigs with a real ticket seller link (no "Venue info", promoter or homepage links).
    return tix(s_)["kind"] == "tickets" and not s_.get("soldout")
def banner_photo(name):
    """A photo good enough for the big banner: the site's own artist photo, or a Deezer photo that has been checked and
    isn't Deezer's grey silhouette (Dec 2026: an unchecked Deezer id put a blank banner on the Sydney homepage)."""
    a_ = artists.get(slug(name))
    if a_ and (a_.get("image") or big_img(a_)):
        return big_img(a_) or a_["image"]
    p_ = photo_of(name)
    i_ = _dz_id((dz.get(name) or {}).get("picture", ""))
    if not p_ or not i_:
        return p_ if p_ and not i_ else ""
    v_ = _dzc.get(i_)
    if i_ in _dzbig or (isinstance(v_, list) and not v_[0]):
        return p_
    return ""
# Banner candidates' Deezer photos are checked first (the general check only gets through 300 a build).
_bn_end = (TODAY.date() + dt.timedelta(days=31)).isoformat()
_dz_check([_dz_id((dz.get(s_["artist"]) or {}).get("picture", "")) for s_ in shows
           if TODAY_S <= s_["date"] <= _bn_end and s_["city"] in MAIN_CITIES and dz.get(s_["artist"])
           and not (artists.get(slug(s_["artist"])) or {}).get("image")], limit=400)
_dzb |= {i for i, b in _dzc.items() if b == 1}
_dzb -= _dzbig
def _local_pick(c_=None):
    # A big banner needs a real photo and a real ticket link. Ticketek first (our affiliate seller): its biggest gig in
    # the next 4 weeks. Otherwise touring acts first on any seller; if a city has none this week, look two weeks, then
    # a month ahead. Nothing qualifies: no city slide (that city keeps the national one).
    base_ = [s_ for s_ in shows if TODAY_S <= s_["date"] <= _bn_end and (c_ is None or s_["city"] == c_)
             and ART_KIND.get(slug(s_["artist"])) != "e" and _banner_ok(s_) and banner_photo(s_["artist"])]
    key_ = lambda s_: (_touring(s_), (dz.get(s_["artist"]) or {}).get("fans", 0) or 0, -int(s_["date"].replace("-", "")))
    tek_end_ = (TODAY.date() + dt.timedelta(days=28)).isoformat()
    tek_ = [s_ for s_ in base_ if s_["date"] <= tek_end_ and _is_tek(s_["url"])]
    if tek_:
        return max(tek_, key=key_)
    for days_ in (7, 14, 31):
        end_ = (TODAY.date() + dt.timedelta(days=days_)).isoformat()
        xs_ = [s_ for s_ in base_ if s_["date"] <= end_]
        if any(_touring(s_) for s_ in xs_) or days_ == 31:
            break
    if not xs_: return None
    return max(xs_, key=key_)
def _local_slide(s_, c_):
    when_ = ("Tonight" if s_["date"] == TODAY_S else d(s_["date"]).strftime("%a %-d %b")) + (f' {nice_time(s_["time"])}' if s_.get("time") else "")
    place_ = s_.get("suburb") or s_["city"]
    soon_ = s_["date"] <= _wk_end
    h_ = hslide((f"Big this week · {c_}" if soon_ else f"Coming up · {c_}") if c_ else ("Big gig this week" if soon_ else "Coming up"), s_["artist"], f'{s_["venue"]}, {place_} · {when_}', gig_path(s_), "Get tickets", banner_photo(s_["artist"]))
    return h_.replace('<a class="hxs"', f'<a class="hxs hxlocal" data-city="{e(c_ or "")}"', 1)
_nat = _local_pick()
LOCAL_TPL = ""
if _nat:
    used.add(slug(_nat["artist"]))
    slides.append(_local_slide(_nat, ""))
    _lc = {c_: _local_pick(c_) for c_ in MAIN_CITIES}
    LOCAL_TPL = ('<template id="hxlocal">' + "".join(_local_slide(x_, c_) for c_, x_ in _lc.items() if x_) + '</template>'
                 '<script>window.LLCITIES=' + json.dumps({c_: CITY_CENTRE[c_] for c_, x_ in _lc.items() if x_ and CITY_CENTRE.get(c_)}) + '</script>')
# Four slides only (Dec 2026): with no autoplay few visitors click past the second or third, so each one has to count.
# 1 big gig near you (above), 2 the biggest tour, 3 one news item or story (whichever is newer), 4 the record pick.
# Never the same act twice. Festivals and Just announced have their own sections further down the homepage.
a_ = rot([x for x in big_tours[:12] if x["slug"] not in used][:10])
if a_:
    used.add(a_["slug"]); slides.append(hslide("Tour", a_["name"], tour_line(a_), f'/artists/{a_["slug"]}.html', "Dates & tickets", photo_of(a_["name"])))
def _fresh(x_):
    return not x_.get("artist") or slug(x_["artist"]) not in used
nw_ = rot([n_ for n_ in news[:12] if n_.get("artist") and photo_of(n_["artist"]) and _fresh(n_)][:6]) or rot([n_ for n_ in news[:6] if _fresh(n_)])
st_ = rot([x_ for x_ in all_stories[:6] if _fresh(x_)])
if nw_ and st_ and st_.get("date", "") > nw_.get("date", ""):
    sa_ = st_.get("artist", ""); used.add(slug(sa_))
    slides.append(hslide(st_.get("kind", "Story"), st_["title"], st_.get("dek", ""), f'/stories/{st_["slug"]}.html', "Read", photo_of(sa_) if sa_ else ""))
elif nw_ or st_:
    nw_ = nw_ or st_
    na_ = nw_.get("artist", ""); used.add(slug(na_))
    if nw_ is st_:
        slides.append(hslide(st_.get("kind", "Story"), st_["title"], st_.get("dek", ""), f'/stories/{st_["slug"]}.html', "Read", photo_of(na_) if na_ else ""))
    else:
        slides.append(hslide("News", nw_["title"], (lambda t_: t_ if len(t_) <= 140 else t_[:140].rsplit(" ", 1)[0] + "…")(plain(nw_["body"]).split(". ")[0].rstrip(".") + "."), f'/news/{nw_["slug"]}.html', "Read", photo_of(na_) if na_ else ""))
# Slide 4: the biggest act going on sale this week (general sale in the next 7 days, or opened in the last 2).
# Ticket clicks earn commission, and an on-sale is when people are ready to buy. No sale with a photo: the record pick.
_os_from, _os_to = now_syd - dt.timedelta(days=2), now_syd + dt.timedelta(days=7)
_os = {}
for x_ in sales.values():
    k_ = slug(x_["artist"])
    if (x_["kind"] == "General sale" and _os_from <= x_["when"] <= _os_to and k_ not in used and photo_of(x_["artist"])
            and artists.get(k_) and artists[k_]["shows"] and ART_KIND.get(k_) != "e"):
        if k_ not in _os or x_["when"] < _os[k_]["when"]: _os[k_] = x_
_os_pick = max(_os.values(), key=lambda x_: ((dz.get(x_["artist"]) or {}).get("fans", 0) or 0, len(artists[slug(x_["artist"])]["shows"]))) if _os else None
rp = (pick or {}).get("record") or {}
rp_cover = ((REL_DG.get(f'{rp.get("artist")}|{rp.get("title")}') or {}).get("hit") or {}).get("cover", "") if rp else ""
if _os_pick:
    a_ = artists[slug(_os_pick["artist"])]; used.add(a_["slug"])
    if _os_pick["when"] > now_syd:   # not open yet: say when, link to the artist page
        slides.append(hslide(f'On sale {onsale_when(_os_pick["when"].strftime("%Y-%m-%dT%H:%M"))}', a_["name"], tour_line(a_), f'/artists/{a_["slug"]}.html', "Dates & tickets", photo_of(a_["name"])))
    else:   # open now. The artist page, not the sale link: tours often only have the promoter's page, and the artist page has the ticket buttons
        slides.append(hslide("On sale now", a_["name"], tour_line(a_), f'/artists/{a_["slug"]}.html', "Dates & tickets", photo_of(a_["name"])))
elif rp and rp_cover:
    slides.append(hslide("Mick's record pick", rp["title"], f'{rp["artist"]} · ' + (rp["text"] if len(rp["text"]) <= 110 else rp["text"][:110].rsplit(" ", 1)[0].rstrip(" ,;:") + "…"), HEATHEN + quote_plus(rp["artist"] + " " + rp["title"]), "Find it on vinyl ↗", cover=rp_cover))
elif rel_cov:
    (rd, ra, rt, rf), rc = rot(rel_cov[:10], 1)
    out = "Out now" if rd != "2027" and rd <= TODAY_S else ("Coming 2027" if rd == "2027" else f'Out {d(rd).strftime("%-d %b")}')
    slides.append(hslide(f"New on vinyl · {ra}", rt, f"{rf} · {out}" if rf else out, HEATHEN + quote_plus(ra + " " + rt), "Find it on vinyl ↗", cover=rc))
if NZ and len(slides) < 4:   # a quiet week: the next gigs people can buy tickets to, best known acts and acts with a photo first
    _seen, _more = set(used), []
    for s_ in sorted((s_ for s_ in shows if TODAY_S < s_["date"] <= _bn_end and tix(s_)["kind"] == "tickets" and not s_.get("soldout")),
                     key=lambda s_: (not photo_of(s_["artist"]), -((dz.get(s_["artist"]) or {}).get("fans", 0) or 0), s_["date"])):
        k_ = slug(s_["artist"])
        if k_ in _seen: continue
        _seen.add(k_)
        _more.append(hslide(f'Coming up · {s_["city"]}', s_["artist"], f'{s_["venue"]}, {s_["city"]} · {d(s_["date"]).strftime("%a %-d %b")}' + (f' {nice_time(s_["time"])}' if s_.get("time") else ""),
                            gig_path(s_), "Get tickets", photo_of(s_["artist"]) or ""))
        if len(slides) + len(_more) >= 4: break
    slides = _more[:1] + slides + _more[1:]
dots = "".join(f'<button type="button" class="cdot" data-i="{i}" aria-label="Show slide {i + 1}"></button>' for i in range(len(slides)))
HXCITY = '<button type="button" class="hxcity" hidden><i class=ic-pin aria-hidden=true></i><b></b><span class="hxch">Change</span></button>' if LOCAL_TPL or not NZ else ""
hero_x = (f'<section class="hx full" aria-roledescription="carousel" aria-label="Featured"><div class="hxtrack">{"".join(slides)}</div>'
          f'<button type="button" class="hxgo prev" data-hx="-1" aria-label="Previous">‹</button><button type="button" class="hxgo next" data-hx="1" aria-label="Next">›</button>'
          f'<div class="cdots">{dots}</div>{HXCITY}</section>{LOCAL_TPL}'
          '<script>(function(){var done=0;function go(){if(done)return;done=1;document.querySelectorAll("img.hmbg[data-src]").forEach(function(i){if(i.dataset.srcset)i.srcset=i.dataset.srcset;i.src=i.dataset.src;i.removeAttribute("data-src")})}if(document.readyState==="complete")go();else{addEventListener("load",go);setTimeout(go,2500)}})()</script>') if slides else ""

# ---- rows of tiles
t_just = [tile(f'/artists/{a_["slug"]}.html', a_["name"], f'From {fmt(a_["shows"][0]["date"], True, False)}', photo_of(a_["name"]), name=a_["name"], gb=a_.get("gb", ""))
          for a_ in [artists[slug(t["artist"])] for t in sorted(tours, key=lambda t: t.get("added", ""), reverse=True) if artists.get(slug(t["artist"])) and artists[slug(t["artist"])]["shows"]][:8]]
t_big = [tile(f'/artists/{a_["slug"]}.html', a_["name"], f'{when_span(a_["shows"])} · {len(a_["shows"])} shows', photo_of(a_["name"]), name=a_["name"], gb=a_.get("gb", ""))
         for a_ in sorted([a_ for a_ in artists.values() if a_.get("tour") and len(a_["shows"]) >= 2], key=lambda a_: -len(a_["shows"]))[:8]]
up_fests = sorted([f for f in fests if f.get("dates") and f["dates"][-1][0] >= TODAY_S], key=lambda f: f["dates"][0][0])
t_fest = [tile(f'/festivals/{f["slug"]}.html', f["name"], f["when"], inner=collage(f.get("headliners", []) + f.get("lineup", []), 6, "htcol"), name=f["name"]) for f in up_fests[:8]]
t_news = [tile(f'/news/{n_["slug"]}.html', n_["title"], f'{n_.get("tag", "News")} · {d(n_["date"]).strftime("%-d %b")}', photo_of(n_.get("artist", "")) if n_.get("artist") else "", name=n_.get("artist") or n_["title"]) for n_ in news[:8]]
rel_rows = [i for i in rels["items"] if i[0] == "2027" or i[0] >= TODAY_S][:8]
def rel_tile(i):
    rd, ra, rt, rf = i
    c_ = ((REL_DG.get(f"{ra}|{rt}") or {}).get("hit") or {}).get("cover", "")
    inner = f'<span class="htcov"><img src="{e(c_)}" alt="" loading="lazy"></span>' if c_ else ""
    return tile(HEATHEN + quote_plus(ra + " " + rt), f"{ra} – {rt}", "Coming 2027" if rd == "2027" else ("Out now" if rd <= TODAY_S else f'Out {d(rd).strftime("%a %-d %b")}'), inner=inner, name=rt)
t_rel = [rel_tile(i) for i in rel_rows]
near_html = (f'<section class="hrow" id="near"><div class="wrap"><div class="hrh"><h2>Gigs near you</h2>'
             f'<button class="locbtn" id="nearLoc" type="button" aria-expanded="false" aria-controls="locBox"><i class=ic-pin aria-hidden=true></i> <span id="nearWhere">{e(near_c)}</span> <small>Change</small></button>'
             f'<select id="nearKm" aria-label="How far you\'ll travel" hidden>{km_opts}</select><a id="nearAll" href="/gigs/index.html?city={quote(near_c)}">See all →</a></div>'
             f'<div class="locbox" id="locBox" hidden><button class="btn" id="locGps" type="button"><i class=ic-pin aria-hidden=true></i> Use my location</button>'
             f'<form id="locForm" class="locform"><input name="q" placeholder="Or type your town or postcode, e.g. {"Lyttelton" if NZ else "Blackheath"}" aria-label="Your town or postcode" autocomplete="address-level2"><button class="btn ghost">Set</button></form>'
             f'<label class="citypick"><span>or a city</span><select id="nearCity" aria-label="Your city"><option value="" disabled>Pick a city…</option>{city_opts_near}</select></label>'
             f'<p class="note" id="locMsg">Your location stays on this device. We only use it to sort gigs by distance.</p></div>'
             f'<p class="note nearsum" id="nearSum" hidden></p>'
             f'<div class="nearlist htiles" id="nearList">{near_fallback}</div><div class="nearsuggest" id="nearSuggest" hidden>{venue_form()}</div>'
             f'<a id="nearWk" hidden href="/gigs/{slug(near_c)}-this-weekend.html"><span class="nc">{e(near_c)}</span></a></div></section>')
# Ticketek gift voucher promotion (Ticketek affiliate program, via Impact). Shows on the homepage until 31 Dec 2026, then drops off.
# The link is Live Louder's Impact tracking link for the promo page; Ticketek asks for the T&Cs line to go with it.
GV_LINK = "https://ticketekau.pxf.io/c/8359723/1070554/13713?u=" + quote("https://premier.ticketek.com.au/shows/show.aspx?sh=GVXMAS", safe="") + "&partnerpropertyid=9249738&subId1=gift-voucher"
promo_html = ((f'<section class="band gvpromo"><div class="wrap gvwrap"><div><span class="ntag light">Christmas gift idea</span>'
               f'<h2>Give a year of live music</h2>'
               f'<p>Ticketek Gift Vouchers work for thousands of gigs, festivals, sport, comedy and theatre shows across Australia. '
               f'Spend $100 or more on vouchers before 31 December and you\'re in the draw for a share of $20,000 in live entertainment.</p>'
               f'<p class="gvterms">T&amp;Cs apply, ends 11:59pm AEDT 31 December 2026. Find out more at '
               f'<a href="{e(GV_LINK)}" rel="sponsored noopener">premier.ticketek.com.au/shows/show.aspx?sh=GVXMAS</a></p></div>'
               f'<a class="btn big" href="{e(GV_LINK)}" rel="sponsored noopener" data-tk="gift_voucher" data-seller="ticketek.com.au">Get a gift voucher ↗</a>'
               f'</div></section>') if TODAY.date() <= dt.date(2026, 12, 31) and not NZ else "")
home = f"""{hero_x}
<section class="hsbar"><div class="wrap"><h1 class="vh">Live Louder: every gig in {CN}, the tours, festivals, news and records</h1>
<form class="hsform" action="/search.html" role="search"><input type="search" name="q" placeholder="Search artists, venues or towns" aria-label="Search Live Louder"></form>
</div></section>
{near_html}
<section class="band ffeedband" id="ffeed" hidden></section>
{hrow("Just announced", "/tours.html", t_just)}
{promo_html}
{hrow("Big tours", "/tours.html", t_big)}
{hrow("Festivals", "/festivals/index.html", t_fest)}
{hrow("Latest news", "/news/index.html", t_news)}
{hrow("Out on vinyl", "/out-soon.html", t_rel)}
<div class="hgap"></div>"""
page("index.html", f"Live Louder{' NZ' if NZ else ''} | {CADJ} gig guide: every gig near you, and the records to match",
     f"Find gigs near you anywhere in {CN}, see what your friends are going to, and keep your record collection. Tours, {'festivals' if NZ else 'presales'}, news and new vinyl.", home,
     extra_head=(lambda m_: '<link rel="preconnect" href="https://cdn-images.dzcdn.net">' + (f'<link rel="preload" as="image" href="{m_.group(1)}" imagesrcset="{m_.group(2)}" imagesizes="100vw" fetchpriority="high">' if m_ else ""))(
         re.search(r'<img class="hmbg" src="([^"]+)" srcset="([^"]+)" sizes="100vw" alt="" fetchpriority="high"', home)))
# Mick's picks get their own page now that the homepage is simpler
if picks_html:
    page("picks.html", "Mick's picks: this week's gig and record | Live Louder", "This week's gig pick and record pick from Live Louder.",
         '<section class="page-title"><div class="wrap"><h1>Mick\'s picks</h1><p>A gig and a record each week.</p></div></section>' + picks_html, "out-soon.html")

# ---------------------------------------------------------------- news
lead = news_card(news[0], True) if news else ""
nl = f"""<section class="page-title"><div class="wrap"><h1>News</h1><p>{"Tours, new albums and music news from New Zealand and around the world." if NZ else "Tour announcements, festival line-ups, new albums and Australian music news, updated daily."}</p></div></section>
<section class="band"><div class="wrap"><div class="newsgrid">{lead}<div class="nlist">{''.join(news_card(n) for n in news[1:5])}</div></div>
<div class="grid ngrid">{''.join(news_card(n, True) for n in news[5:80])}</div></div></section>"""
if AU_ONLY_NEWS:
    nl += (f'<section class="band" style="padding-top:0"><div class="wrap"><div class="shead"><h2>From Australia</h2><a href="https://livelouder.com.au/news/">All Australian news →</a></div>'
           f'<div class="nlist cols">{"".join(news_card(n) for n in AU_ONLY_NEWS[:12])}</div></div></section>')
page("news/index.html", f"{CADJ} music news | Live Louder", f"The latest {CADJ} music news: tour announcements, {'new albums and gigs' if NZ else 'festival line-ups, new albums'} and vinyl.", nl, "news/index.html")
# Articles are written with plain page addresses ("See all the dates at /artists/beck.html"): shown as a link that says "here".
NEWS_PATH = re.compile(r'(?:\s+(?:at|on))?\s+(/(?:[a-z-]+/)?[a-z0-9-]+\.html(?:#[\w-]+)?)(?![^<]*</a>)')
_fest_slugs = {f["slug"] for f in fests}
def news_body(n):
    def gone(m):   # the tour or festival is over and its page has gone: leave that sentence out
        k_, s_ = m.group(1), m.group(2)
        return "" if (k_ == "artists" and s_ not in artists and not NZ) or (k_ == "festivals" and s_ not in _fest_slugs and not NZ) else m.group(0)
    b_ = re.sub(r"[^.>]*\s/(artists|festivals)/([a-z0-9-]+)\.html[^.<]*\.?", gone, n["body"]).replace("<p></p>", "")
    return NEWS_PATH.sub(lambda m: f' <a href="{m.group(1)}">here</a>', b_)
for n in news + AU_ONLY_NEWS:
    a = artists.get(slug(n.get("artist", "")))
    side = ""
    if a:
        nxt = a["shows"][0] if a["shows"] else None
        nxt_html = f'<p>Next show: {fmt(nxt["date"])}, {e(nxt["city"])}</p>' if nxt else ""
        side = (f'<aside class="side"><div class="card">{art(a, "art sart")}<h3><a href="/artists/{a["slug"]}.html">{e(a["name"])}</a></h3>'
                f'{nxt_html}<a class="btn" href="/artists/{a["slug"]}.html#dates">Dates &amp; tickets →</a></div></aside>')
    more = "".join(news_card(m) for m in [m for m in news if m is not n][:4])
    src_name = n.get("sourceName", "original report")
    body = f"""<section class="page-title ptlong"><div class="wrap"><span class="ntag">{e(n['tag'])}</span><h1>{e(n['title'])}</h1>
<p class="byline">Live Louder news desk · edited by <a href="/about.html">Mick Wells</a> · {fmt(n['date'], False)} · <a href="/how-we-work.html">How we work</a> · <button class="linkshare" type="button" data-share><i class=ic-share aria-hidden=true></i> Share</button></p></div></section>
<section class="band"><div class="wrap split"><article class="article" style="margin:0">{news_body(n)}<p class="note">Source: <a href="{e(n['source'])}" rel="noopener">{e(src_name)} ↗</a></p></article>{side}</div></section>
<section class="band" style="padding-top:0"><div class="wrap"><h2>More news</h2><div class="nlist cols">{more}</div></div></section>"""
    jsonld = {"@context": "https://schema.org", "@type": "NewsArticle", "headline": n["title"], "datePublished": n["date"], "dateModified": n.get("updated", n["date"]),
              "mainEntityOfPage": f"{SITE}/news/{n['slug']}.html", "isBasedOn": n.get("source", ""),
              "author": {"@type": "Organization", "name": "Live Louder", "url": SITE + "/"},
              "editor": {"@type": "Person", "name": "Mick Wells", "url": SITE + "/about.html"},
              "publisher": {"@type": "Organization", "name": "Live Louder", "url": SITE + "/", "logo": {"@type": "ImageObject", "url": SITE + "/icon-512.png"}}}
    if (a or {}).get("photo"): jsonld["image"] = [a["photo"]]
    page(f"news/{n['slug']}.html", f"{html.unescape(n['title'])} | Live Louder", snippet(n["body"]), body, "news/index.html",
         f'<script type="application/ld+json">{json.dumps(jsonld)}</script>', (a or {}).get("photo", ""))
items = ""
for n in news[:30]:
    pub = d(n["date"]).strftime("%a, %d %b %Y") + " 06:00:00 +1000"
    items += (f"<item><title>{e(n['title'])}</title><link>{SITE}/news/{n['slug']}.html</link><guid>{SITE}/news/{n['slug']}.html</guid>"
              f"<pubDate>{pub}</pubDate><description>{e(plain(n['body']))}</description></item>")
(OUT / "news").mkdir(exist_ok=True)
(OUT / "news" / "feed.xml").write_text(clean_urls(f'<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel><title>Live Louder news</title><link>{SITE}/news/</link><description>{CADJ} music news</description>{items}</channel></rss>'))

# ---------------------------------------------------------------- gig guide
# The gig guide (search, city, genre, under-18s, free, date strip). The main guide and every city page use the same one;
# a city page starts set to its city and has its first 150 gigs already in the page (for Google and slow phones).
# Grey placeholder rows while the gig guide loads (style guide: shapes, not "Loading...").
SKELETON_ROWS = '<ul class="sklist" aria-hidden="true">' + '<li><span class="sk"></span><span class="sk"></span><div><span class="sk" style="height:14px;width:55%"></span><span class="sk" style="height:12px;width:35%"></span></div><span class="sk" style="height:36px"></span></li>' * 6 + '</ul>'
def guide_html(c=None, first="", intro="", below=""):
    opts = "".join(f"<option{' selected' if x == c else ''}>{e(x)}</option>" for x in MAIN_CITIES)
    title = (f'<h1>{e(c)} gig guide</h1><p>Every gig we know about in and around {e(c)}, from arenas to the local pub.</p>' if c
             else f'<h1>Gig guide</h1><p>Every gig we know about across {CN}, from arenas to the local pub.</p>')
    # One page for every way in (Dec 2026): the Gigs tab, /tonight, the homepage's Gigs near you. Where (your spot, a city
    # or all of Australia), how far, List or Map on top, the same controls as the homepage; then search and Filters;
    # then the date strip (Tonight first). app.js draws it all.
    gcity = '<option value="-" disabled selected>Pick a city…</option><option value="">All of ' + CN + '</option>' + city_opts_near
    gkm = "".join(f'<option value="{k}" data-t="{t}">{t}</option>' for k, t in (("2", "Walking distance"), ("5", "Within 5 km"), ("10", "Within 10 km"), ("25", "Within 25 km"), ("50", "Within 50 km"), ("100", "Within 100 km")))
    return f"""<section class="page-title"><div class="wrap">{title}</div></section>
<div class="bbar" id="gbar"><div class="wrap">
<div class="gplace"><button class="locbtn" id="gLoc" type="button" aria-expanded="false" aria-controls="gBox"><i class=ic-pin aria-hidden=true></i> <span id="gWhere">{e(c) if c else "All of " + CN}</span> <small>Change</small></button>
<select id="gKm" aria-label="How far you'll go" hidden>{gkm}</select>
<div class="tnview" role="group" aria-label="Show as"><button type="button" data-v="list" aria-pressed="true" aria-label="List"><i class=ic-list aria-hidden=true></i><span> List</span></button><button type="button" data-v="map" aria-pressed="false" aria-label="Map"><i class=ic-map aria-hidden=true></i><span> Map</span></button></div></div>
<div class="locbox" id="gBox" hidden><button class="btn" id="gGps" type="button"><i class=ic-pin aria-hidden=true></i> Use my location</button>
<form id="gForm" class="locform"><input name="q" placeholder="Or type a suburb or postcode, e.g. {"Ponsonby" if NZ else "Newtown"}" aria-label="Suburb or postcode" autocomplete="address-level2"><button class="btn ghost">Set</button></form>
<label class="citypick"><span>or a city</span><select id="gCity" aria-label="City">{gcity}</select></label>
<p class="note" id="gMsg">Your location stays on this device. We only use it to find gigs near you.</p></div>
<div class="brow bsrow">
<select id="city" aria-label="City" hidden><option value="">All cities</option>{opts}</select>
<input id="q" class="bsearch" type="search" placeholder="Search artists, venues or suburbs" aria-label="Search">
<button type="button" class="bfbtn" id="gfOpen" aria-expanded="false" aria-controls="gfx"><i class=ic-filter aria-hidden=true></i> Filters <span class="bfn" id="gfN" hidden></span></button>
<div class="bfx" id="gfx"><div class="bfp" role="group" aria-label="Filters"><div class="bfh"><b>Filters</b><button type="button" class="bfclose" id="gfClose" aria-label="Close filters"><i class=ic-x aria-hidden=true></i></button></div>
<select id="genre" class="bsel" aria-label="Genre"><option value="">All genres</option>{"".join(f'<option value="{slug(g)}">{e(g)}</option>' for g in GENRE_LIST)}</select>
<button type="button" class="bchip tog" id="fAge" aria-pressed="false" title="All-ages shows, and venues where under-18s can come with a parent">Under-18s welcome</button>
<button type="button" class="bchip tog" id="fFree" aria-pressed="false">Free</button>
<button type="button" class="btn bfdone" id="gfDone">Show gigs</button></div></div></div>
<div class="brow"><div class="filters dstrip" role="group" aria-label="When"><button data-when="all" aria-pressed="true"><small>Any</small><b>All</b><small>time</small></button></div></div></div></div>
<section class="band tband"><div class="wrap" id="guide"{f' data-city="{e(c)}"' if c else ""}>{intro}<div id="tonight"></div>
<div class="ghead"><h2 id="gHead">Coming up</h2><p class="count" id="count" aria-live="polite"></p></div><div id="results">{first or SKELETON_ROWS}</div><button id="moreBtn" class="morebtn" hidden>Show more</button>
<div class="tnmap" id="gMap" hidden role="region" aria-label="Map of these gigs"></div><div class="tnnext" id="gNext" hidden></div>
<p class="note addgig">Know a gig we're missing? <a href="/submit-a-gig.html">Add it to the guide →</a></p>
{below}</div></section>"""
gg = guide_html(below=f"<noscript>{gig_list(shows[:300])}</noscript>")
page("gigs/index.html", f"Gig guide: concerts and gigs in {CN} | Live Louder",
     f"Search every big gig in {CN} by artist, venue, city and date. Concerts in {', '.join(MAIN_CITIES[:3]) if NZ else 'Sydney, Melbourne, Brisbane, Perth, Adelaide'} and more.", gg, "gigs/index.html")
# What a gig page is about, for the visitor's taste profile (app.js LLRANK): artist, venue and genre.
def _taste_meta(s):
    a_ = artists.get(slug(s["artist"])) or {}
    if a_.get("kind") == "event": return f'<meta name="ll-taste" content="v={venue_slug(s)}">'
    return f'<meta name="ll-taste" content="a={slug(s["artist"])};v={venue_slug(s)};g={slug(a_["gb"]) if a_.get("gb") else ""}">'
# Where each gig is: the venue's map position, or the city centre (marked approximate) so "Gigs near you" can sort by distance.
def gig_geo(s):
    g = (venues.get(venue_slug(s)) or {}).get("geo") or []
    if len(g) >= 2: return [g[0], g[1], 1 if len(g) > 2 else 0]
    c = (CITY_CENTRE.get(s["suburb"]) or CITY_CENTRE.get(s["city"]) or _PLACES_.get(s["suburb"]) or _PLACES_.get(s["city"])
         or CITY_GEO.get(s["suburb"]) or CITY_GEO.get(s["city"]))   # else the town's centre, when we know it
    return [c[0], c[1], 2] if c else [None, None, 0]   # 2: only the town's centre (1: the venue's suburb)
_PLACES_ = json.loads((ROOT / "data/places.json").read_text()) if (ROOT / "data/places.json").exists() else {}
# How good a pick each gig is for someone who knows nothing else (0-100); app.js adds what it knows about the visitor.
# Up: artists lots of people listen to, curated tours, acts playing several cities, sold-out demand.
# Down: tribute acts, events that aren't really gigs, and residencies (the same act at the same venue again and again).
import math as _m
_res = {}
for s_ in shows:
    _res[(slug(s_["artist"]), venue_slug(s_))] = _res.get((slug(s_["artist"]), venue_slug(s_)), 0) + 1
def gig_score(s):
    a = artists.get(slug(s["artist"])) or {}
    fans = (dz.get(s["artist"]) or dz.get(a.get("name", "")) or {}).get("fans", 0) or 0
    sc = 25 + min(40, 6 * _m.log10(fans + 1))
    if a.get("tour"): sc += 18
    sc += min(9, 3 * (len(a.get("cities") or []) - 1))
    if s.get("status") == "sold out": sc += 4
    if s.get("support"): sc += 2
    k = a.get("kind", "artist")
    if k == "tribute": sc -= 22
    elif k == "event": sc -= 30
    if _res.get((slug(s["artist"]), venue_slug(s)), 0) >= 3: sc -= 12
    return max(0, min(100, round(sc)))
(OUT / "gigs.json").write_text(json.dumps([[s["date"], s["time"], s["artist"], slug(s["artist"]), s["venue"], s["suburb"], s["city"], s["url"],
                                           ", ".join(s["support"]), s["src"], TZ.get(s["state"], ""), venue_slug(s),   # [10]: time zone; app.js builds the calendar link (was the full link: half the file)
                                           slug(artists[slug(s["artist"])]["gb"]) if artists.get(slug(s["artist"])) and artists[slug(s["artist"])]["gb"] else "", s["id"], gig_path(s)] + gig_geo(s) + [s.get("status", ""), gig_score(s),   # [19] score
                                           ((artists.get(slug(s["artist"])) or {}).get("kind") or "artist")[0],   # [20] a/t/e
                                           gigfacts.age_of(s, (vguides.get(venue_slug(s)) or {}).get("age", "")), 1 if gigfacts.is_free(s) else 0,   # [21] age [22] free
                                           "v" if venue_link(s) else "",   # [23] "v" = link is the venue's own site (no online tickets found)
                                           s["onsale"] if s.get("onsale") and s["onsale"][:10] > TODAY_S else "",   # [24] on-sale time, if still to come
                                           (lambda r_: [r_["name"], r_["url"]] if r_ else "")(gigfacts.resale_for(s["url"]) if s.get("status") == "sold out" else None)]   # [25] official resale
                                          for s in shows], separators=(",", ":")))


# Pictures for the gig tiles (app.js): artist photo by artist slug, venue photo by venue slug. Deezer photos are
# stored as "dz:<id>" and asked for at 500px, which is plenty for a tile and much lighter than the 1000px original.
def _short(u):
    m_ = re.match(r"https://cdn-images\.dzcdn\.net/images/artist/([0-9a-f]+)/", u or "")
    return "dz:" + m_.group(1) if m_ else (u or "")
_pa = {}
for s in shows:
    a_ = artists.get(slug(s["artist"])) or {}
    u_ = a_.get("photo") or big_img(a_)
    if u_:
        _pa[slug(s["artist"])] = _short(u_)
_pv = {k: (g.get("photo") or "") for k, g in vguides.items() if g.get("photo")}
(OUT / "data").mkdir(exist_ok=True)
(OUT / "data" / "pics.json").write_text(json.dumps({"a": _pa, "v": _pv}, separators=(",", ":")))

towns = {}
for s_ in shows:
    if s_["city"] in MAIN_CITIES: continue
    t = towns.setdefault(s_["city"], {"name": s_["city"], "state": s_.get("state", ""), "shows": [], "pts": []})
    t["shows"].append(s_)
    g = gig_geo(s_)
    if g[0] is not None: t["pts"].append(g[:2])
    if not t["state"] and s_.get("state"): t["state"] = s_["state"]
for tn_, t_ in towns.items():   # slug and centre, needed by the city pages (nearby towns) and gig pages (links back to the town)
    t_["slug"] = slug(tn_) if slug(tn_) not in {slug(c) for c in MAIN_CITIES} else slug(tn_) + "-" + slug(t_["state"] or "au")
    t_["centre"] = CITY_CENTRE.get(tn_) or ((sum(p[0] for p in t_["pts"]) / len(t_["pts"]), sum(p[1] for p in t_["pts"]) / len(t_["pts"])) if t_["pts"] else None)
_towns_pre = towns
def place_url(city):
    if city in MAIN_CITIES: return f"/gigs/{slug(city)}.html"
    t_ = towns.get(city)
    return f"/gigs/{t_['slug']}.html" if t_ else ""

# ---------------------------------------------------------------- city and town pages
# "Live music in X" block: plain facts worked out from the guide's own data, so every city and town page says something
# specific about that place (Google won't rank a page that's only a list), plus links to nearby towns.
_DAYS = ["Mondays", "Tuesdays", "Wednesdays", "Thursdays", "Fridays", "Saturdays", "Sundays"]
def place_facts(name, ss, nearby=(), weekend_url=""):
    if not ss: return ""
    from collections import Counter
    vc = Counter(venue_slug(x) for x in ss)
    vname = {venue_slug(x): x["venue"] for x in ss}
    top_v = [k for k, _ in vc.most_common(4)]
    days = Counter(d(x["date"]).weekday() for x in ss)
    busy = [_DAYS[k] for k, _ in days.most_common(2)]
    gen = Counter((artists.get(slug(x["artist"])) or {}).get("gb") for x in ss)
    gen.pop(None, None); gen.pop("", None)
    top_g = [g for g, n in gen.most_common(3) if n >= 2]
    free_n = sum(1 for x in ss if gigfacts.is_free(x))
    acts = len({slug(x["artist"]) for x in ss})
    vlinks = [f'<a href="/venues/{k}.html">{e(vname[k])}</a>' for k in top_v]
    vtxt = (", ".join(vlinks[:-1]) + " and " + vlinks[-1]) if len(vlinks) > 1 else vlinks[0]
    if len(vc) == 1:
        out = [f'<p>Live Louder lists {len(ss):,} upcoming {"gig" if len(ss) == 1 else "gigs"} by {acts:,} {"act" if acts == 1 else "different acts"} in {e(name)}, all at {vtxt}.</p>']
    else:
        out = [f'<p>Live Louder lists {len(ss):,} upcoming gigs by {acts:,} {"act" if acts == 1 else "different acts"} at {len(vc)} venues in {e(name)}. '
               f'The busiest {"are" if len(vc) > 2 else "is"} {vtxt if len(vc) > 2 else vlinks[0]}.</p>']
    line = []
    if len(ss) >= 8 and busy:
        line.append(f'{busy[0]}{" and " + busy[1] if len(busy) > 1 else ""} are the busiest nights')
    if top_g:
        line.append("the most-listed styles are " + (", ".join(glow(g) for g in top_g[:-1]) + " and " + glow(top_g[-1]) if len(top_g) > 1 else glow(top_g[0])))
    if free_n:
        line.append(f'{free_n} {"gig is" if free_n == 1 else "gigs are"} free or pay at the door')
    if line:
        out.append("<p>" + (line[0][0].upper() + line[0][1:]) + ("; " + "; ".join(line[1:]) if len(line) > 1 else "") + ".</p>")
    tips = [f'<a href="{weekend_url}">This weekend in {e(name)}</a>'] if weekend_url else []
    tips += ['<a href="/on-sale.html">Tickets going on sale soon</a>', '<a href="/submit-a-gig.html">Add a gig we\'re missing</a>']
    out.append('<p class="note">' + " · ".join(tips) + "</p>")
    if nearby:
        out.append(f'<h3>More live music near {e(name)}</h3><nav class="chips small">' + "".join(f'<a href="{u}">{e(n)}</a>' for n, u in nearby) + "</nav>")
    return f'<section class="placefacts"><h2>Live music in {e(name)}</h2>{"".join(out)}</section>'

# Areas inside the big cities (data/areas.json): each gig goes to the area with the nearest point to its venue. Only
# gigs whose venue we've placed on the map count (a gig we only know as "Sydney" stays on the city page). The city page
# gets one plain line of area links; each area gets its own page. No extra filters on the guide itself.
try: AREAS = {k_: v_ for k_, v_ in json.loads((ROOT / "data/areas.json").read_text()).items() if not k_.startswith("_")}
except Exception: AREAS = {}
from collections import Counter as _Counter
AREA_MIN = 8   # an area needs this many upcoming gigs for its own page and link
def area_of(s_):
    pts_ = AREAS.get(s_["city"])
    if not pts_: return ""
    g_ = gig_geo(s_)
    if g_[2] == 2 or g_[0] is None: return ""
    best_, bd_ = "", 1e9
    for name_, ps_ in pts_:
        for la_, lo_ in ps_:
            dd_ = _km((g_[0], g_[1]), (la_, lo_))
            if dd_ < bd_: best_, bd_ = name_, dd_
    return best_ if bd_ <= 35 else ""
CITY_AREAS = {}   # city -> [(area, slug, shows)]
for c_ in AREAS:
    by_ = {}
    for s_ in shows:
        if s_["city"] == c_:
            a_ = area_of(s_)
            if a_: by_.setdefault(a_, []).append(s_)
    CITY_AREAS[c_] = [(a_, f"{slug(c_)}-{slug(a_)}", by_[a_]) for a_, _p in AREAS[c_] if len(by_.get(a_, [])) >= AREA_MIN]
def area_line(c_, here_=""):
    xs_ = CITY_AREAS.get(c_) or []
    if not xs_: return ""
    return ('<p class="arealine"><b>Areas:</b> ' + " · ".join(
        (f'<span aria-current="page">{e(a_)}</span>' if sl_ == here_ else f'<a href="/gigs/{sl_}.html">{e(a_)}</a>') for a_, sl_, _x in xs_)
        + (f' · <a href="/gigs/{slug(c_)}.html">All {e(c_)}</a>' if here_ else "") + '</p>')
for c in MAIN_CITIES:
    cs = [s for s in shows if s["city"] == c]
    counts = {}
    for s in cs:
        counts[venue_slug(s)] = (s["venue"], counts.get(venue_slug(s), ("", 0))[1] + 1)
    cv = sorted(counts.items(), key=lambda kv: -kv[1][1])[:12]
    vchips = ('<h2 style="margin-top:28px;font-size:26px">Venues</h2><nav class="chips small">' + "".join(f'<a href="/venues/{k}.html">{e(v[0])}</a>' for k, v in cv) + "</nav>") if cv else ""
    more_link = f'<p class="note">Showing the next 150. <a href="/gigs/index.html?city={quote_plus(c)}">See them all in the gig guide</a>.</p>' if len(cs) > 150 else ""
    _wk7 = (TODAY.date() + dt.timedelta(days=7)).isoformat()
    _n7 = sum(1 for s in cs if s["date"] <= _wk7)
    _top3 = [v[0] for k, v in cv[:3]]
    city_lead = (f'<p class="lead answer">There are {len(cs):,} upcoming gigs in and around {e(c)} on Live Louder, {_n7} of them in the next seven days.'
                 + (f' The busiest venues right now are {e(", ".join(_top3[:-1]))} and {e(_top3[-1])}.' if len(_top3) > 1 else "") + "</p>")
    _cnear = []
    if CITY_CENTRE.get(c):
        _ct = sorted(((t_["name"], t_) for t_ in _towns_pre.values() if t_.get("centre") and _km(CITY_CENTRE[c], t_["centre"]) <= 150 and len(t_["shows"]) >= 3),
                     key=lambda x: -len(x[1]["shows"]))[:12]
        _cnear = [(n_, f"/gigs/{t_['slug']}.html") for n_, t_ in _ct]
    body = guide_html(c, first=gig_list(cs[:150], show_city="suburb"), intro=area_line(c),
                      below=f"{city_lead}{place_facts(c, cs, _cnear, f'/gigs/{slug(c)}-this-weekend.html')}{city_signup(c)}{chips(c)}{vchips}")
    PLACE = (CITY_CENTRE.get(c), CITY_STATE.get(c, ""))
    page(f"gigs/{slug(c)}.html", f"{c} gig guide: live music this week & this weekend | Live Louder",
         f"What's on in {c}: {len(cs):,} upcoming gigs" + (f" at venues like {_top3[0]} and {_top3[1]}" if len(_top3) >= 2 else "") + ". Live music this week, this weekend and every venue, updated daily.", body, "gigs/index.html")

for c_, xs_ in CITY_AREAS.items():
    for a_, sl_, as_ in xs_:
        _w7 = (TODAY.date() + dt.timedelta(days=7)).isoformat()
        subs_ = [x_ for x_, _n in sorted(_Counter((s_.get("suburb") or "") for s_ in as_ if (s_.get("suburb") or "") not in ("", c_)).items(), key=lambda kv: -kv[1])][:5]
        lead_ = (f'<p class="lead answer">There are {len(as_):,} upcoming gigs in {e(a_)}, {e(c_)} on Live Louder, {sum(1 for s_ in as_ if s_["date"] <= _w7)} of them in the next seven days'
                 + (f', at venues in {e(", ".join(subs_[:-1]))} and {e(subs_[-1])}' if len(subs_) > 1 else "") + '.</p>')
        body_ = (f'<section class="page-title"><div class="wrap"><span class="pbtag">{e(c_)}</span><h1>Gigs in {e(a_)}</h1><p>Live music in {e(a_)}, {e(c_)}: every gig we know about, updated daily.</p></div></section>'
                 f'<section class="band"><div class="wrap">{area_line(c_, sl_)}{gig_list(as_[:200], show_city="suburb")}{lead_}'
                 f'<p class="note"><a href="/gigs/{slug(c_)}.html">All gigs in {e(c_)} →</a> · <a href="/gigs/{slug(c_)}-this-weekend.html">This weekend in {e(c_)} →</a></p></div></section>')
        page(f"gigs/{sl_}.html", f"Gigs in {a_}, {c_}: live music this week | Live Louder",
             f"What's on in {a_}, {c_}: {len(as_):,} upcoming gigs" + (f" in {', '.join(subs_[:3])} and nearby" if subs_ else "") + ". Updated daily.", body_, "gigs/index.html")
print("city areas: " + "; ".join(f"{c_} " + ", ".join(f"{a_} {len(x_)}" for a_, _s, x_ in xs_) for c_, xs_ in CITY_AREAS.items()))

# ---------------------------------------------------------------- regional towns: a page for every town with gigs
TOWN_WK_PAGES = []
TOWN_WK_MIN = 8   # towns with at least this many upcoming gigs get their own "this weekend" page
def town_lead(tn, t):
    ss = t["shows"]
    if not ss: return ""
    vs = list(dict.fromkeys(x["venue"] for x in ss))[:3]
    vtxt = (f' Venues with gigs coming up include {e(", ".join(vs[:-1]))} and {e(vs[-1])}.' if len(vs) > 1 else f' Most of them are at {e(vs[0])}.')
    return (f'<p class="lead answer">There are {len(ss)} upcoming {"gig" if len(ss) == 1 else "gigs"} in {e(tn)} on Live Louder. '
            f'Next up is {e(ss[0]["artist"])} at {e(ss[0]["venue"])} on {fmt(ss[0]["date"], True, False)}.{vtxt}</p>')
for tn, t in towns.items():
    t["slug"] = slug(tn) if slug(tn) not in {slug(c) for c in MAIN_CITIES} else slug(tn) + "-" + slug(t["state"] or "au")
    c = CITY_CENTRE.get(tn) or ((sum(p[0] for p in t["pts"]) / len(t["pts"]), sum(p[1] for p in t["pts"]) / len(t["pts"])) if t["pts"] else None)
    t["centre"] = c
    near = []
    if c:
        for s_ in shows:
            if s_["city"] == tn: continue
            g = gig_geo(s_)
            if g[0] is not None:
                k = _km(c, g)
                if k <= 80: near.append((s_, k))
    near.sort(key=lambda x: (x[0]["date"], x[1]))
    near_list = ""
    if near:
        _km_of = {id(x): k for x, k in near}
        _nx, _nm = one_per_artist([x for x, _ in near], 40)
        rows = "".join(gig_row(x, more=_nm.get(slug(x["artist"]))).replace('<span class="gw">', f'<span class="gw"><b class="kmtag">{round(_km_of[id(x)] / 5) * 5 if _km_of[id(x)] >= 10 else round(_km_of[id(x)])} km</b> ', 1) for x in _nx)
        near_list = f'<h2>Within an hour or so of {e(tn)}</h2><p class="note">Gigs within about 80 km, soonest first.</p><ul class="gigs">{rows}</ul>'
    st = t["state"]
    _tnear = []
    if c:
        _tn = sorted(((t2["name"], t2, _km(c, t2["centre"])) for t2 in towns.values() if t2 is not t and t2.get("centre") and _km(c, t2["centre"]) <= 120),
                     key=lambda x: x[2])[:10]
        _tnear = [(n_, f"/gigs/{t2['slug']}.html") for n_, t2, _ in _tn]
        _nc = nearest_city(c)
        if _nc and _km(c, CITY_CENTRE.get(_nc, c)) <= 200: _tnear.append((f"{_nc} gig guide", f"/gigs/{slug(_nc)}.html"))
    body = f"""<section class="page-title"><div class="wrap"><h1>Gigs in {e(tn)}</h1><p>{len(t["shows"])} upcoming {"gig" if len(t["shows"]) == 1 else "gigs"}</p></div></section>
<section class="band"><div class="wrap split"><div>{gig_list(t["shows"], show_city=False)}{f'<p><a class="btn" href="/gigs/{t["slug"]}-this-weekend.html">This weekend in {e(tn)} →</a></p>' if len(t["shows"]) >= TOWN_WK_MIN else ""}{near_list}{town_lead(tn, t)}{city_signup(nearest_city(t.get("centre")), tn)}
{place_facts(tn, t["shows"], _tnear, f"/gigs/{t['slug']}-this-weekend.html" if len(t["shows"]) >= TOWN_WK_MIN else "")}</div>
<aside class="side">{venue_form(tn, st, f"Missing a venue in {tn}?", f"Tell us where the bands play in and around {tn} and we'll add their gigs.")}
<div class="card"><h3>Playing in {e(tn)}?</h3><p>Add your show to the guide. It's free.</p><a class="btn" href="/submit-a-gig.html">Submit a gig</a></div></aside></div></section>"""
    PLACE = (t.get("centre"), t.get("state", ""))
    _tv = list(dict.fromkeys(x["venue"] for x in t["shows"]))[:2]
    page(f"gigs/{t['slug']}.html", f"Live music in {tn}{', ' + st if st else ''}: gigs & what's on | Live Louder",
         snippet(f"What's on in {tn}: {len(t['shows'])} upcoming {'gig' if len(t['shows']) == 1 else 'gigs'}" + (f" at {' and '.join(_tv)}" if _tv else "")
                 + ", plus live music within an hour's drive. Dates, venues and tickets, updated daily."), body, "gigs/index.html")
# Regional index: a map of every town with gigs, plus photo cards (busiest first) that filter by state and search.
def _show_pic(s_, size="500x500"):
    a_ = artists.get(slug(s_["artist"])) or {}
    return small_photo(a_.get("photo", ""), size) or (vguides.get(venue_slug(s_)) or {}).get("photo", "")
_tlist = sorted(towns.values(), key=lambda t: -len(t["shows"]))
def town_card(t, i):
    ph_s = next((x for x in t["shows"] if _show_pic(x)), None)
    face = (f'<span class="pci" style="background-image:url(&quot;{e(_show_pic(ph_s))}&quot;)"></span>' if ph_s
            else poster(t["name"], "", "pci", "span"))
    nxt = "".join(f'<span class="pcl">{d(x["date"]).strftime("%a %-d %b")} · {e(x["artist"])}</span>' for x in t["shows"][:2])
    return (f'<a class="pc" href="/gigs/{t["slug"]}.html" data-st="{e(t["state"] or "Other")}" data-n="{e(t["name"].lower())}"{" hidden" if i >= 24 else ""}>{face}'
            f'<span class="pcb"><strong>{e(t["name"])}</strong><span>{e(t["state"])}{" · " if t["state"] else ""}<b>{len(t["shows"])} {"gig" if len(t["shows"]) == 1 else "gigs"}</b> coming up</span>{nxt}</span></a>')
_tjs = json.dumps([[t["name"], t["slug"], t["state"], round(t["centre"][0], 4), round(t["centre"][1], 4), len(t["shows"])] for t in _tlist if t.get("centre")], ensure_ascii=False).replace("</", "<\\/")
_stc = {st: sum(1 for t in _tlist if t["state"] == st) for st in STATES if not NZ}
reg_body = f"""<section class="page-title"><div class="wrap"><h1>{"Other towns" if NZ else "Regional gigs"}</h1><p>{sum(len(t["shows"]) for t in _tlist):,} gigs · {len(_tlist)} towns</p></div></section>
<div class="bbar" id="regbar"><div class="wrap brow"><input id="regq" class="bsearch" type="search" placeholder="Search a town" aria-label="Search towns">
<div class="bchips" id="regst" role="group" aria-label="State"><button type="button" class="on" data-st="">All {"towns" if NZ else "states"}</button>{"".join(f'<button type="button" data-st="{st}">{st} <span class="bn">{_stc[st]}</span></button>' for st in STATES if _stc.get(st))}</div></div></div>
<section class="band tband"><div class="wrap"><div class="regw"><div class="regmap"><div id="regmap" role="region" aria-label="Map of regional towns with gigs"></div></div>
<div><div class="ghead"><h2>Busiest towns</h2><p class="bcount" id="regcount">{len(_tlist)} towns</p></div><div class="pcg pcg2" id="regcards">{"".join(town_card(t, i) for i, t in enumerate(_tlist))}</div>
<button type="button" class="morebtn" id="regmore"{" hidden" if len(_tlist) <= 24 else ""}>Show all {len(_tlist)} towns</button></div></div>
<p class="note" style="margin-top:28px">Looking for a {"bigger" if NZ else "capital"} city? {" · ".join(f'<a href="/gigs/{slug(c)}.html">{e(c)}</a>' for c in MAIN_CITIES)}</p>
<div style="max-width:720px;margin-top:24px">{venue_form(title="Is your town missing?", intro="Tell us the venues that put on bands near you, and we'll add your town to the guide.")}</div></div></section>
<script id="regdata" type="application/json">{_tjs}</script>"""
page("gigs/regional.html", ("Live music in towns across New Zealand | Live Louder" if NZ else "Regional gigs: live music across regional Australia | Live Louder"),
     f"Gigs and live music in {'' if NZ else 'regional '}towns across {CN}, town by town, updated daily.", reg_body, "gigs/index.html",
     extra_head='<link rel="stylesheet" href="/vendor/leaflet/leaflet.css"><script src="/vendor/leaflet/leaflet.js" defer></script><script src="/gigsui.js" defer></script>')
page("venue-thanks.html", "Thanks for the venue | Live Louder", "Thanks for telling us about a venue.",
     '<section class="page-title"><div class="wrap"><h1>Thanks, legend</h1><p>We\'ll check out the venue and add its gigs, usually within a day or two. <a style="color:#fff" href="/gigs/regional.html">See regional gigs</a> or <a style="color:#fff" href="/">head home</a>.</p></div></section>')
# Venue suggestions for the venue gig finder (names and links only; never emails).
_vs = json.loads((ROOT / "data/venue_suggestions.json").read_text()) if (ROOT / "data/venue_suggestions.json").exists() else []
_known = {re.sub(r"[^a-z0-9]", "", x.get("venue", "").lower()) for x in json.loads((ROOT / "data/venue_sources.json").read_text())}
(OUT / "data").mkdir(exist_ok=True)
(OUT / "data/venue-suggestions.json").write_text(json.dumps([{k: x.get(k, "") for k in ("venue", "town", "state", "url", "role", "notes", "received")}
    for x in _vs if (x.get("state") == "NZ") == NZ and re.sub(r"[^a-z0-9]", "", x.get("venue", "").lower()) not in _known], ensure_ascii=False))

# ---------------------------------------------------------------- this weekend, per city
_wd = TODAY.date().weekday()  # Mon=0
wk_fri = TODAY.date() + dt.timedelta(days=(4 - _wd) if _wd <= 4 else -(_wd - 4))
wk_days = [wk_fri + dt.timedelta(days=i) for i in range(3)]
wk_iso = [x.isoformat() for x in wk_days]
wk_label = f"{wk_days[0].day} {wk_days[0].strftime('%b')} – {wk_days[2].day} {wk_days[2].strftime('%b')}"
weekend_counts = {}
for c in MAIN_CITIES:
    ws = [s for s in shows if s["city"] == c and s["date"] in wk_iso]
    weekend_counts[c] = len(ws)
    days_html = ""
    for dd in wk_days:
        ds = [s for s in ws if s["date"] == dd.isoformat()]
        if ds:
            days_html += f'<h2 style="font-size:30px;margin-top:30px">{dd.strftime("%A %-d %B")}</h2>{gig_list(ds, show_city="suburb")}'
    picks = [s for s in ws if slug(s["artist"]) in curated][:3]
    pick_txt = (" Big ones: " + ", ".join(e(p["artist"]) + f' at {e(p["venue"])}' for p in picks) + ".") if picks else ""
    if not days_html:
        days_html = f'<p class="lead">Nothing listed for {e(c)} this weekend yet. <a href="/gigs/{slug(c)}.html">See all upcoming gigs in {e(c)}</a>.</p>'
    others = " · ".join(f'<a href="/gigs/{slug(x)}-this-weekend.html">{e(x)}</a>' for x in MAIN_CITIES if x != c)
    _per = ", ".join(f'{sum(1 for s in ws if s["date"] == dd.isoformat())} on {dd.strftime("%A")}' for dd in wk_days)
    _wlead = (f'<p class="lead answer">{len(ws)} {"gig" if len(ws) == 1 else "gigs"} in {e(c)} this weekend ({e(wk_label)}): {_per}.{pick_txt}</p>' if ws else "")
    body = (f'<section class="page-title"><div class="wrap"><h1>This weekend in {e(c)}</h1><p>{len(ws)} {"gig" if len(ws) == 1 else "gigs"} · {e(wk_label)}</p></div></section>'
            f'<section class="band"><div class="wrap">{area_line(c)}{days_html}{_wlead}{city_signup(c)}'
            f'<p class="note" style="margin-top:28px"><a href="/gigs/{slug(c)}.html">All upcoming gigs in {e(c)} →</a><br>Other cities this weekend: {others}</p></div></section>')
    PLACE = (CITY_CENTRE.get(c), CITY_STATE.get(c, ""))
    page(f"gigs/{slug(c)}-this-weekend.html", f"Gigs in {c} this weekend ({wk_label}) | Live Louder",
         f"What's on in {c} this weekend, {wk_label}: every gig and concert by day, with venues and tickets.", body, "this-weekend.html",
         ('<script type="application/ld+json">' + json.dumps({"@context": "https://schema.org", "@type": "ItemList", "name": f"Gigs in {c} this weekend ({wk_label})",
          "itemListElement": [{"@type": "ListItem", "position": i_ + 1, "item": {k_: v_ for k_, v_ in event_ld(s_).items() if k_ != "@context"}} for i_, s_ in enumerate(ws[:25])]},
          ensure_ascii=False).replace("</", "<\\/") + "</script>") if ws else "")
for tn, t in towns.items():
    if len(t["shows"]) < TOWN_WK_MIN: continue
    ws = [s for s in t["shows"] if s["date"] in wk_iso]
    days_html = ""
    for dd in wk_days:
        ds = [s for s in ws if s["date"] == dd.isoformat()]
        if ds: days_html += f'<h2 style="font-size:30px;margin-top:30px">{dd.strftime("%A %-d %B")}</h2>{gig_list(ds, show_city="suburb")}'
    nxt, _nmore = one_per_artist([s for s in t["shows"] if s["date"] > wk_iso[-1]], 10)
    if ws:
        _per = ", ".join(f'{sum(1 for s in ws if s["date"] == dd.isoformat())} on {dd.strftime("%A")}' for dd in wk_days)
        lead_ = f'<p class="lead answer">{len(ws)} {"gig" if len(ws) == 1 else "gigs"} in {e(tn)} this weekend ({e(wk_label)}): {_per}.</p>'
    else:
        lead_ = (f'<p class="lead answer">Nothing is listed in {e(tn)} this weekend ({e(wk_label)}) yet.'
                 + (f' The next gig is {e(nxt[0]["artist"])} at {e(nxt[0]["venue"])} on {fmt(nxt[0]["date"], True, False)}.' if nxt else "") + "</p>")
    after_ = f'<h2 style="margin-top:34px">Coming up after this weekend</h2>{gig_list(nxt, more=_nmore, show_city="suburb")}' if nxt else ""
    body = (f'<section class="page-title"><div class="wrap"><h1>This weekend in {e(tn)}</h1><p>{len(ws)} {"gig" if len(ws) == 1 else "gigs"} · {e(wk_label)}</p></div></section>'
            f'<section class="band"><div class="wrap">{days_html}{after_}{lead_}{city_signup(nearest_city(t.get("centre")), tn)}'
            f'<p class="note" style="margin-top:28px"><a href="/gigs/{t["slug"]}.html">All upcoming gigs in {e(tn)} →</a> · <a href="/gigs/regional.html">Regional gigs</a></p></div></section>')
    PLACE = (t.get("centre"), t.get("state", ""))
    page(f"gigs/{t['slug']}-this-weekend.html", f"Gigs in {tn} this weekend ({wk_label}) | Live Louder",
         f"What's on in {tn} this weekend, {wk_label}: every gig by day, with venues and tickets.", body, "this-weekend.html",
         ('<script type="application/ld+json">' + json.dumps({"@context": "https://schema.org", "@type": "ItemList", "name": f"Gigs in {tn} this weekend ({wk_label})",
          "itemListElement": [{"@type": "ListItem", "position": i_ + 1, "item": {k_: v_ for k_, v_ in event_ld(s_).items() if k_ != "@context"}} for i_, s_ in enumerate(ws[:25])]},
          ensure_ascii=False).replace("</", "<\\/") + "</script>") if ws else "")
    TOWN_WK_PAGES.append(f"gigs/{t['slug']}-this-weekend.html")
wk_cards = "".join(f'<a class="fcard" href="/gigs/{slug(c)}-this-weekend.html"><span class="ntag">This weekend</span><h3>{e(c)}</h3>'
                   f'<p>{weekend_counts[c]} {"gig" if weekend_counts[c] == 1 else "gigs"}</p></a>' for c in MAIN_CITIES)
twp = (f'<section class="page-title"><div class="wrap"><h1>This weekend</h1><p>{e(wk_label)}</p></div></section>'
       f'<div class="bbar" id="wkbar"><div class="wrap brow"><label class="bcity"><span aria-hidden="true"><i class=ic-pin aria-hidden=true></i></span><select id="wkcity" aria-label="City">'
       + "".join(f'<option>{e(c)}</option>' for c in MAIN_CITIES) + '</select></label>'
       f'<div class="bchips" id="wkdays" role="group" aria-label="Day"><button type="button" class="on" data-d="">Whole weekend</button>'
       + "".join(f'<button type="button" data-d="{x.isoformat()}">{x.strftime("%a")} <span class="bn"></span></button>' for x in wk_days) + '</div>'
       f'<select id="wkgenre" class="bsel" aria-label="Genre"><option value="">All genres</option>' + "".join(f'<option value="{slug(g)}">{e(g)}</option>' for g in GENRE_LIST) + '</select></div></div>'
       f'<section class="band tband"><div class="wrap" id="wk" data-days="{",".join(wk_iso)}" data-label="{e(wk_label)}"><p class="bcount" id="wkcount" aria-live="polite">Loading…</p>'
       f'<div id="wkpicks"></div><div id="wkcols" class="wkcols"></div>'
       f'<h2 style="margin-top:40px;font-size:30px">Every city this weekend</h2><div class="grid">{wk_cards}</div></div></section>')
page("this-weekend.html", f"Gigs this weekend in {CN} ({wk_label}) | Live Louder",
     f"Every gig on this weekend ({wk_label}) in {', '.join(MAIN_CITIES[:3]) if NZ else 'Sydney, Melbourne, Brisbane, Perth, Adelaide'} and more.", twp, "this-weekend.html",
     extra_head='<script src="/gigsui.js" defer></script>')

# ---------------------------------------------------------------- venues
# A festival's button goes to a ticket seller or the festival's own site, never to where we read about it (Dec 2026:
# Castaway's went to a Noise11 article). The research "source" only counts when it's the festival's own site.
FEST_NOT_TICKETS = re.compile(r"(^|\.)(noise11\.com|themusic\.com\.au|ra\.co|indaily(sa|qld)?\.com\.au|russh\.com|rollingstone\.com|thenote\.com\.au|"
                              r"timeout\.com|glamadelaide\.com\.au|beat\.com\.au|scenestr\.com\.au|tonedeaf\.thebrag\.com|musicfeeds\.com\.au|"
                              r"happymag\.tv|broadsheet\.com\.au|concreteplayground\.com|theurbanlist\.com|weekendnotes\.com|theaureview\.com|"
                              r"[a-z.]*gov\.au|visit[a-z.]*|[a-z]*tourism[a-z.]*|outbackqueensland\.com\.au|discovertasmania\.com\.au|"
                              r"facebook\.com|instagram\.com|tixel\.com|viagogo\.com(\.au)?|stubhub\.com(\.au)?|songkick\.com|jambase\.com)$")
def fest_ticket_url(f):
    if f.get("no_tickets"): return ""   # free, or not on sale yet: no "Get tickets" button
    for u in (f.get("tickets"), f.get("source")):
        if u and link_kind(u) == "tickets" and not FEST_NOT_TICKETS.search(link_host(u)):
            return u
    return ""
def fest_btn(f):
    """'Get tickets' button to the festival's ticket page or own site (tracked as festival_tickets); none if we have neither."""
    u = fest_ticket_url(f)
    if not u:
        return ""
    return (f'<p><a class="btn big" href="{e(add_utm(u, "festival"))}" rel="noopener" data-tk="festival_tickets" '
            f'data-seller="{e(link_host(u))}" data-artist="{e(f["name"])}">{"Sold out: resale and waitlist" if f.get("soldout") else "Get tickets"} ↗</a></p>')

def venue_map(v, small=False):
    """Map, directions and a "how far is it?" button for a venue."""
    q = quote_plus(f"{v['name']}, {v['suburb']}, {v['city']}, {CN}")
    geo = v.get("geo") or []
    dest = f"{geo[0]},{geo[1]}" if geo else q
    embed = f"https://maps.google.com/maps?q={dest if geo else q}&amp;z=15&amp;output=embed"
    near = (f'<button type="button" class="distbtn" data-lat="{geo[0]}" data-lon="{geo[1]}"><i class=ic-pin aria-hidden=true></i> How far is it from me?</button><span class="distout" aria-live="polite"></span>'
            if geo else "")
    vg = vguides.get(slug(v["name"] + "-" + v["city"])) or {}
    photo = (f'<figure class="vphoto"><img src="{e(vg["photo"])}" alt="{e(v["name"])}" loading="lazy"><figcaption>{e(vg.get("photo_credit", ""))}</figcaption></figure>'
             if vg.get("photo") else "")
    site_ = VENUE_SITES.get((re.sub(r"[^a-z0-9]", "", v["name"].lower()), v["city"]), "")
    trk_ = f'data-venue="{e(v["name"])}" data-city="{e(v["city"])}"'
    site_btn = ""
    web_ = VENUE_WEB.get(slug(v["name"] + "-" + v["city"]), "")
    if web_:
        site_btn = f'<a class="btn ghost" href="{e(add_utm(web_, "venue-page"))}" rel="noopener" data-tk="venue_site" data-seller="{e(link_host(web_))}" {trk_}>Venue website ↗</a>'
    elif site_ and link_kind(site_) == "tickets":
        words_ = [w for w in re.findall(r"[a-z0-9]+", v["name"].lower()) if len(w) > 3 and w not in ("hotel", "theatre", "club", "centre", "music", "live", "the")]
        own_ = any(w in link_host(site_).replace("-", "") for w in words_)
        lab_ = "Venue website ↗" if own_ else "Gig listing ↗"
        site_btn = f'<a class="btn ghost" href="{e(add_utm(site_, "venue-page"))}" rel="noopener" data-tk="venue_site" data-seller="{e(link_host(site_))}" {trk_}>{lab_}</a>'
    return (f'<div class="vmap{" small" if small else ""}">{photo}<iframe title="Map of {e(v["name"])}" src="{embed}" loading="lazy" referrerpolicy="no-referrer-when-downgrade"></iframe>'
            f'<div class="vmapbar"><a class="btn" href="https://www.google.com/maps/dir/?api=1&amp;destination={dest}" rel="noopener" data-tk="directions" {trk_}>Directions ↗</a>{site_btn}{near}</div></div>')

def venue_lead(v, loc):
    """One plain sentence that answers 'what's on at this venue' before anything else (for readers, Google and AI answers)."""
    ss = v["shows"]
    if not ss: return ""
    nxt = ss[0]
    more = f", then {e(ss[1]['artist'])} on {fmt(ss[1]['date'], True, False)}" if len(ss) > 1 else ""
    return (f'<p class="lead answer">{e(v["name"])} in {loc} has {len(ss)} upcoming {"gig" if len(ss) == 1 else "gigs"} on Live Louder. '
            f'Next up is {e(nxt["artist"])} on {fmt(nxt["date"], True, False)}{more}.</p>')

for k, v in venues.items():
    loc = e(v["city"]) if v["suburb"] == v["city"] else e(v["suburb"]) if v["city"] in v["suburb"] else f'{e(v["suburb"])}, {e(v["city"])}'
    n = len(v["shows"])
    maps = "https://www.google.com/maps/search/?api=1&amp;query=" + quote_plus(f"{v['name']}, {v['suburb']} {CN}")
    g = vguides.get(k) or {}
    guide = ""
    if g:
        rows = ""
        for key, lab in (("address", "Address"), ("capacity", "Capacity"), ("age", "Age rules"), ("bags", "Bags & what to bring"),
                         ("getting_there", "Getting there"), ("parking", "Parking"), ("food", "Food & drink"), ("accessibility", "Accessibility")):
            if g.get(key):
                rows += f"<dt>{lab}</dt><dd>{e(g[key])}</dd>"
        tips = "".join(f"<li>{e(t)}</li>" for t in g.get("tips", []))
        tips = f"<h3>Good to know</h3><ul class=\"tips\">{tips}</ul>" if tips else ""
        srcs = " · ".join(f'<a href="{e(u)}" rel="noopener">source ↗</a>' for u in g.get("sources", [])[:3])
        intro = f'<p class="lead">{e(g["intro"])}</p>' if g.get("intro") else ""
        guide = (f'<div class="card vguide"><h2 style="margin-top:0">Before you go</h2>{intro}<dl class="vfacts">{rows}</dl>{tips}'
                 f'<p class="note">Checked {e(fmt(g["checked"], False)) if g.get("checked") else "recently"}. Venue rules change, so check the venue\'s website before you go. {srcs}</p></div>')
    # Titles use the words people search: "<venue> upcoming events", "what's on at <venue>", "<venue> gigs".
    _vnext = ", ".join(dict.fromkeys(x["artist"] for x in v["shows"][:3]))
    vtitle = f"{v['name']}, {v['city']}: what's on & upcoming events"   # short enough not to be cut off in Google
    vdesc = ((f"What's on at {v['name']} in {v['city']}: {n} upcoming {'gig' if n == 1 else 'gigs'}" + (f", including {_vnext}" if _vnext else "") + ". "
              + ("Getting there, bag and age rules, and tickets." if g else "Dates, times, tickets and a map, plus more live music nearby."))
             if n else f"What's on at {v['name']} in {v['city']}: upcoming events and gigs, with dates and tickets.")
    body = f"""<section class="page-title"><div class="wrap"><h1>{e(v['name'])}</h1><p>{loc} · {n} upcoming {'gig' if n == 1 else 'gigs'}</p>
<p class="vfol"><button type="button" class="savevenue" data-venue="{k}" data-name="{e(v['name'])}" aria-pressed="false"><i class=ic-heart aria-hidden=true></i> Follow venue</button><span>Get its new gigs on My gigs and by email</span></p></div></section>
<section class="band"><div class="wrap">{f'<h2>Upcoming gigs</h2>' + gig_list(v['shows'], show_city=False) if v['shows'] else ''}{venue_lead(v, loc)}{guide}{venue_map(v)}
<p><a href="/gigs/{slug(v['city'])}.html">More gigs in {e(v['city'])} →</a>{f' · <a href="/gigs/{slug(v["city"])}-this-weekend.html">This weekend in {e(v["city"])} →</a>' if v['city'] in MAIN_CITIES else ' · <a href="/gigs/regional.html">More regional gigs →</a>'} · <a href="/venues/index.html">All venues →</a></p>
</div></section>"""
    _g = next((gig_geo(x) for x in v["shows"] if gig_geo(x)[0] is not None), [])
    PLACE = ((_g[0], _g[1]) if _g else CITY_CENTRE.get(v["suburb"]) or CITY_CENTRE.get(v["city"]), v.get("state") or CITY_STATE.get(v["city"], ""))
    _addr = {"@type": "PostalAddress", "addressLocality": v["suburb"], "addressRegion": v.get("state") or CITY_STATE.get(v["city"], ""), "addressCountry": CTY}
    if g.get("address"): _addr["streetAddress"] = g["address"]
    _vld = {"@context": "https://schema.org", "@type": "MusicVenue", "name": v["name"], "url": f"{SITE}/venues/{k}.html", "address": _addr}
    if _g: _vld["geo"] = {"@type": "GeoCoordinates", "latitude": _g[0], "longitude": _g[1]}
    if g.get("photo"): _vld["image"] = g["photo"]
    _cap = re.search(r"\d[\d,]*", str(g.get("capacity", "")))
    if _cap: _vld["maximumAttendeeCapacity"] = int(_cap.group(0).replace(",", ""))
    _vld["event"] = [event_ld(x) for x in v["shows"][:10]]
    for _ev in _vld["event"]: _ev.pop("@context", None)
    _vhead = '<script type="application/ld+json">' + json.dumps(_vld, ensure_ascii=False).replace("</", "<\\/") + "</script>"
    page(f"venues/{k}.html", vtitle + " | Live Louder", vdesc, body, "gigs/index.html", _vhead + f'<meta name="ll-taste" content="v={k}">', g.get("photo", ""))
(OUT / "data").mkdir(parents=True, exist_ok=True)
(OUT / "data" / "venues.json").write_text(json.dumps(sorted(
    [{"slug": k, "name": v["name"], "suburb": v["suburb"], "city": v["city"], "shows": len(v["shows"]),
      "guide_checked": (vguides.get(k) or {}).get("checked", "")} for k, v in venues.items()], key=lambda x: -x["shows"])))

# Venues directory: every venue, grouped by state then city/town, so every venue page is one click from a list.
STATE_ORDER = ["NSW", "VIC", "QLD", "WA", "SA", "TAS", "ACT", "NT"]
STATE_NAME = {"NSW": "New South Wales", "VIC": "Victoria", "QLD": "Queensland", "WA": "Western Australia", "SA": "South Australia",
              "TAS": "Tasmania", "ACT": "Australian Capital Territory", "NT": "Northern Territory", "NZ": "New Zealand"}
_byst = {}
for k, v in venues.items():
    _byst.setdefault(v.get("state") or "Other", {}).setdefault(v["city"], []).append((k, v))
_vrows = ""
for st in sorted(_byst, key=lambda x: STATE_ORDER.index(x) if x in STATE_ORDER else 99):
    _vrows += f'<h2 id="{slug(st)}">{e(STATE_NAME.get(st, st))}</h2>'
    for c in sorted(_byst[st], key=lambda c: (c not in MAIN_CITIES, c)):
        vs = sorted(_byst[st][c], key=lambda kv: kv[1]["name"].lower())
        _vrows += (f'<h3 class="month"><a href="/gigs/{slug(c)}.html">{e(c)}</a></h3><nav class="chips">'
                   + "".join(f'<a href="/venues/{k}.html">{e(v["name"])} <small>{len(v["shows"])}</small></a>' for k, v in vs) + "</nav>")
# Venue cards: the venue's photo, else the photo of the next act playing there ("Coming up"), else a poster.
def venue_card(k, v, i):
    vp = (vguides.get(k) or {}).get("photo", "")
    nx = next((x for x in v["shows"] if small_photo((artists.get(slug(x["artist"])) or {}).get("photo", ""))), None)
    if vp:
        face = f'<span class="pci" style="background-image:url(&quot;{e(vp)}&quot;)"></span>'
    elif nx:
        face = (f'<span class="pci" style="background-image:url(&quot;{e(small_photo(artists[slug(nx["artist"])]["photo"]))}&quot;)">'
                f'<span class="pctag">Coming up: {e(nx["artist"])}</span></span>')
    else:
        face = poster(v["name"], "", "pci", "span")
    n_ = len(v["shows"])
    nxt = "".join(f'<span class="pcl">{d(x["date"]).strftime("%a %-d %b")} · {e(x["artist"])}</span>' for x in v["shows"][:2])
    grp = v["city"] if v["city"] in MAIN_CITIES else "Regional"
    return (f'<a class="pc"{" hidden" if i >= 48 else ""} href="/venues/{k}.html" data-c="{e(grp)}" data-n="{e((v["name"] + " " + v["suburb"] + " " + v["city"]).lower())}" data-s="{n_}">{face}'
            f'<span class="pcb"><strong>{e(v["name"])}</strong><span>{e(v["suburb"] if v["suburb"] != v["city"] else v["city"])}{", " + e(v["city"]) if grp == "Regional" and v["suburb"] != v["city"] else ""} · '
            f'<b>{n_} {"gig" if n_ == 1 else "gigs"}</b> coming up</span>{nxt}</span></a>')
_vsorted = sorted(venues.items(), key=lambda kv: -len(kv[1]["shows"]))
_vgroups = [c for c in MAIN_CITIES if any(v["city"] == c for v in venues.values())] + ["Regional"]
page("venues/index.html", f"Live music venues in {CN}: every venue's gig guide | Live Louder",
     f"Gig guides for {len(venues):,} live music venues across {CN}, from {'big' if NZ else 'capital'} city band rooms to regional pubs, clubs and theatres.",
     f"""<section class="page-title"><div class="wrap"><h1>Venues</h1><p>{len(venues):,} venues</p></div></section>
<div class="bbar" id="vbar"><div class="wrap brow"><input id="vq" class="bsearch" type="search" placeholder="Search {len(venues):,} venues by name or suburb" aria-label="Search venues">
<div class="bchips" id="vcity" role="group" aria-label="City"><button type="button" class="on" data-c="">All</button>{"".join(f'<button type="button" data-c="{e(c)}">{e(c)}</button>' for c in _vgroups)}</div>
<select id="vsort" class="bsel" aria-label="Sort"><option value="s">Most gigs</option><option value="n">A–Z</option></select></div></div>
<section class="band tband"><div class="wrap"><p class="bcount" id="vcount" aria-live="polite">{len(venues):,} venues</p>
<div class="pcg" id="vcards">{"".join(venue_card(k, v, i) for i, (k, v) in enumerate(_vsorted))}</div>
<button type="button" class="morebtn" id="vmore">Show more venues</button>
<p class="note addgig">Run one of these venues? <a href="/for-venues.html">Email us your gigs →</a></p>
<div style="max-width:720px;margin-top:32px">{venue_form(title="Missing a venue?", intro="Tell us the venues that put on bands near you, and we'll add their gigs.")}</div></div></section>""", "venues/index.html",
     extra_head='<script src="/gigsui.js" defer></script>')


# ---- extra help on each gig page, so it's worth landing on from Google
def gig_answer(s):
    town = s["suburb"] if s["suburb"] and s["suburb"] != s["city"] else s["city"]
    t = f' at {nice_time(s["time"])}' if s["time"] else ""
    seller = link_host(s["url"]) if link_kind(s["url"]) in ("tickets", "resale") else ""
    sup = f', with {", ".join(s["support"][:3])} supporting' if s.get("support") else ""
    tail = (f' Tickets are through {e(seller)}' + (f', from {e(s["price"])} at last check.' if s.get("price") else '.')) if seller else ""
    return (f'<p class="lead answer">See {e(s["artist"])} live at {e(s["venue"])} in {e(town)} on {d(s["date"]).strftime("%A %-d %B %Y")}{e(t)}{e(sup)}.{tail}</p>')

def gig_before_you_go(s):
    g = vguides.get(venue_slug(s)) or {}
    rows = ""
    # Age and price, when we know them (src/gigfacts.py); anything not from the listing says so.
    ag_ = gigfacts.age_of(s, g.get("age", ""))
    if ag_ in ("a", "18") and not g.get("age"):
        rows += f"<dt>Age</dt><dd>{gigfacts.AGE_LABEL[ag_]} (from the listing).</dd>"
    elif ag_ == "u":
        rows += f"<dt>Age</dt><dd>Usually all ages at this kind of venue. Check the ticket page to be sure.</dd>"
    if gigfacts.is_free(s):
        rows += "<dt>Price</dt><dd>Free entry (from the listing).</dd>"
    for key, lab in (("age", "Age rules"), ("getting_there", "Getting there"), ("bags", "Bags"), ("capacity", "Capacity")):
        if g.get(key): rows += f"<dt>{lab}</dt><dd>{e(g[key])}</dd>"
    if not rows: return ""
    return (f'<h2>Before you go</h2><dl class="vfacts">{rows}</dl>'
            + (f'<p class="note">From our <a href="/venues/{venue_slug(s)}.html">{e(s["venue"])} guide</a>. Venue rules change, so check before you go.</p>' if g else ""))

def gig_resale(s):
    """Sold out: where to get a ticket safely (the seller's official resale) and what to avoid."""
    if s.get("status") != "sold out": return ""
    r_ = gigfacts.resale_for(s["url"])
    first = (f'<p><b>Safest:</b> {e(r_["name"])}. {e(r_["how"])}</p><p><a class="btn" href="{e(r_["url"])}" rel="noopener">Resale: {e(r_["name"])} ↗</a></p>' if r_
             else '<p><b>Safest:</b> the official ticket seller\'s own resale or waitlist, linked from the ticket page.</p>')
    return (f'<div class="card resale"><h2 style="margin-top:0">Sold out: getting a ticket safely</h2>{first}'
            '<p>Avoid tickets offered in social media posts or comments' + ('.' if NZ else ': ') + ('' if NZ else 'it\'s the most common ticket scam in Australia. In some states it\'s also illegal to resell above the original price plus 10%.') + '</p>'
            '<p><a href="/safe-tickets.html">How to buy resale tickets safely →</a></p></div>')

def gig_also_venue(s, v):
    xs, more = one_per_artist([x for x in (v or {}).get("shows", []) if x["artist"] != s["artist"]], 6)   # their own other nights are under "More dates"
    if not xs: return ""
    return f'<h2>Also at {e(s["venue"])}</h2>{gig_list(xs, more=more, show_city=False)}<p><a href="/venues/{venue_slug(s)}.html">Every gig at {e(s["venue"])} →</a></p>'

def gig_similar(s, a):
    gb = (a or {}).get("gb", "")
    if not gb: return ""
    lim = (d(s["date"]) + dt.timedelta(days=30)).isoformat()
    xs = [x for x in SHOWS_BY_CITY.get(s["city"], []) if x["id"] != s["id"] and x["artist"] != s["artist"] and x["date"] <= lim
          and (artists.get(slug(x["artist"])) or {}).get("gb") == gb]
    xs, more = one_per_artist(xs, 6)
    if not xs: return ""
    return f'<h2>More {e(glow(gb))} in {e(s["city"])}</h2>{gig_list(xs, more=more)}<p><a href="/genres/{slug(gb)}.html">All {e(glow(gb))} gigs →</a></p>'

SHOWS_BY_CITY = {}
for _s in shows:
    if _s["date"] >= TODAY_S: SHOWS_BY_CITY.setdefault(_s["city"], []).append(_s)

# ---------------------------------------------------------------- one page per gig (tickets, price, venue, map)
# Full schema.org MusicEvent for Google (all the recommended fields, so Search Console stays happy).

for s in shows:
    a = artists.get(slug(s["artist"])) or {}
    v = venues.get(venue_slug(s)) or {}
    wd = d(s["date"]).strftime("%A")
    when = f'{d(s["date"]).strftime("%a")} {d(s["date"]).day} {d(s["date"]).strftime("%B %Y")}' + (f' · {nice_time(s["time"])}' if s["time"] else " · Time to be confirmed")
    pic = big_img(a) if a else ""
    photo = a.get("photo", "") if a else ""
    hero_img = (f'<div class="gp-bg" style="background-image:url(&quot;{e(small_photo(pic or photo))}&quot;)"></div>' if (pic or photo) else "")   # blurred: a small photo looks the same
    sold = "on sale soon" if s.get("onsale") and s["onsale"][:10] > TODAY_S else ""
    price = (f'<p class="gp-price"><b>{e(s["price"])}</b> <span>ticket prices at last check, plus fees. Check the ticket page for the latest.</span></p>' if s.get("price")
             else "" if gigfacts.is_free(s) or s.get("status") == "sold out" or venue_link(s)
             else '<p class="gp-price"><span>Prices are on the ticket page.</span></p>')
    sale_note = f'<p class="note">Tickets on sale {fmt(s["onsale"][:10])}.</p>' if sold else ""
    snap = json.dumps({"id": s["id"], "d": s["date"], "tm": s["time"], "a": s["artist"], "s": slug(s["artist"]), "v": s["venue"],
                       "c": s["city"], "u": s["url"], "vs": venue_slug(s), "p": gig_path(s)}, separators=(",", ":"))
    others = [x for x in (a.get("shows") or []) if x["id"] != s["id"]]
    more = f'<h2>More {e(s["artist"])} dates</h2>{gig_list(others[:30])}' if others else ""
    before = ""
    dg = (a.get("discogs") or {}) if a else {}
    if dg.get("records"):
        cards = ""
        for r in dg["records"][:4]:
            hq = HEATHEN + quote_plus(f'{a["name"]} {r["title"]}') + "&utm_source=livelouder&utm_medium=referral&utm_campaign=gig-page"
            img = f'<img src="{e(r["thumb"])}" alt="{e(r["title"])} cover" loading="lazy" width="150" height="150">' if r.get("thumb") else '<span class="rec-blank"></span>'
            rj = e(json.dumps({"rid": f'm{r["master"]}', "a": a["name"], "t": r["title"], "y": r["year"], "img": r.get("thumb", "")}, separators=(",", ":"))) if r.get("master") else ""
            addb = (f'<span class="radd sm"><button type="button" class="addbtn" data-addrec="{rj}" data-list="records">+ Collection</button>'
                    f'<button type="button" class="addbtn" data-addrec="{rj}" data-list="wants">+ Wantlist</button></span>') if rj else ""
            cards += (f'<div class="rec">{img}<strong>{e(r["title"])}</strong><span class="meta">{r["year"]}</span>'
                      f'<a href="{hq}" rel="noopener">Find on vinyl ↗</a>{addb}</div>')
        before = (f'<h2>Before the show</h2><p class="note">Get to know the records before you go, or tick off the ones you own.</p>'
                  f'<div class="recs four">{cards}</div>')
    support = f'<p class="gp-sup">with {e(", ".join(s["support"]))}</p>' if s["support"] else ""
    t_ = tix(s, "gig-page")
    kind_ = t_["kind"]
    seller_ = link_host(t_["url"]) if t_["ext"] else ""
    track_ = (f' data-tk="{kind_}" data-seller="{e(seller_)}" data-artist="{e(s["artist"])}" data-venue="{e(s["venue"])}" data-city="{e(s["city"])}"')
    info_ = s.get("info") or ""
    more_ = ""   # only ticket links leave the site: the gig info lives on this page
    # Same label as the gig's row in every list (tix()), as the big button here
    if t_["ext"]:
        rcls_ = " resale" if kind_ == "resale" else " ghost" if kind_ == "venue" else ""
        buy_btn = f'<a class="btn big{rcls_}" href="{e(t_["url"])}" rel="noopener"{track_}>{e(t_["label"])} ↗</a>'
    else:
        buy_btn = f'<a class="btn big ghost" href="{e(t_["url"])}">{e(t_["label"])}</a>'
    if s.get("status") == "sold out":
        src_note = (f'Sold out at {e(link_host(s["url"]))}.' + (f' {e(t_["label"].replace("Resale: ", ""))} is the official resale.' if t_["label"].startswith("Resale: ") else "")
                    + f' <a href="/safe-tickets.html">Buying safely →</a>{more_}')
    elif kind_ == "venue":
        src_note = (f'No online tickets found: it may be free entry or pay at the door. Check with the '
                    f'<a href="{e(s["url"])}" rel="noopener">venue</a> before you go.{more_}')
    elif kind_ == "tickets":
        src_note = (f'Tickets through {e(seller_)}' + (f', on sale {e(onsale_when(s["onsale"]))}' if t_["label"].startswith("On sale") else "")
                    + f'. Always buy from the official seller.{more_}')
    elif kind_ == "resale":
        src_note = f'{e(seller_)} is a fan-to-fan resale site. Check the venue for official tickets first.{more_}'
    elif t_.get("pending"):
        src_note = "We haven't confirmed where to buy tickets for this one yet. Check with the venue before you go."
    else:
        src_note = 'No online tickets found: it may be free entry or pay at the door. Check with the venue before you go.'

    ld = json.dumps(event_ld(s, image=pic or photo), ensure_ascii=False).replace("</", "<\\/")
    body = f"""<script type="application/ld+json">{ld}</script>
<section class="gp-hero">{hero_img}<div class="wrap gp-in"><div>
<div class="gp-top"><span class="gd gp-date" aria-hidden="true"><b>{d(s["date"]).day}</b><small>{d(s["date"]).strftime("%b")}</small></span><div>
<p class="crumb"><a href="/gigs/index.html">Gigs</a>{f' <i>/</i> <a href="{place_url(s["city"])}">{e(s["city"])}</a>' if place_url(s["city"]) else f' <i>/</i> <span>{e(s["city"])}</span>'}</p><h1>{e(s["artist"])}</h1>{support}</div></div>
<p class="gp-when"><a href="/venues/{venue_slug(s)}.html">{e(s["venue"])}</a>, {e(s["suburb"] if s["suburb"] and s["suburb"] != s["city"] else s["city"])} · {e(when)}</p>
<p class="gp-tags" id="tix">{tix_tags(t_)}</p>{price}
<div class="gp-acts">{buy_btn}
<button class="save gp-save" type="button" data-gig="{e(snap)}" aria-pressed="false" aria-label="Save to My gigs"><i class=ic-heart aria-hidden=true></i></button><button class="gp-save gp-share" type="button" data-share aria-label="Share this gig"><i class=ic-share aria-hidden=true></i></button>
<a class="btn ghost" href="{e(gcal(s, s["artist"]))}" rel="noopener"><i class=ic-cal aria-hidden=true></i> Add to calendar</a></div>
<p class="note gp-src">{src_note}</p>{credit_html(photo)}</div>
{f'<img class="gp-photo" src="{e(photo)}" alt="{e(s["artist"])}">' if photo else ""}</div></section>
<section class="band"><div class="wrap split"><div>
{gig_resale(s)}{gig_answer(s)}{f'<p class="lead">{e(a["bio"])}</p>' if a.get("bio") else ""}
<p><a class="btn ghost" href="/artists/{slug(s["artist"])}.html">All about {e(s["artist"])} →</a></p>
{gig_before_you_go(s)}{before}{more}{gig_also_venue(s, v)}{gig_similar(s, a)}</div>
<aside class="side"><div class="card"><h3 style="margin-top:0">The venue</h3><p><a href="/venues/{venue_slug(s)}.html"><b>{e(s["venue"])}</b></a><br>{e(s["suburb"] or s["city"])}, {e(s.get("state", ""))}</p><p><button type="button" class="savevenue sm" data-venue="{venue_slug(s)}" data-name="{e(s["venue"])}" aria-pressed="false"><i class=ic-heart aria-hidden=true></i> Follow venue</button></p>{venue_map(v, small=True) if v else ""}
<p><a href="/venues/{venue_slug(s)}.html">Venue guide and more gigs →</a></p>{f'<p><a href="{place_url(s["city"])}">More gigs in {e(s["city"])} →</a></p>' if place_url(s["city"]) else ""}</div></aside></div></section>"""
    _sess = f' {nice_time(s["time"])}' if SESSIONS.get(_gk(s), 0) > 1 and s.get("time") else ""
    page(gig_path(s)[1:], f'{s["artist"]} at {s["venue"]}, {s["city"]} – {fmt(s["date"], False)}{_sess} | Tickets | Live Louder',
         snippet(f'{s["artist"]} live at {s["venue"]}, {s["city"]} on {fmt(s["date"])}' + (f' with {", ".join(_sup[:2])}' if (_sup := [x for x in (s.get("support") or []) if not re.match(r"(?i)\s*(all ages|ages?\b|\d+\s*\+|18\+|free\b|lic)", x)]) else "")
                 + f'. Start time, tickets and prices, how to get there, and more live music in {s["city"]}.', 165), body, "gigs/index.html", _taste_meta(s), pic or photo,
         share=(f'{s["artist"]} · {s["venue"]}, {s["suburb"] if s["suburb"] and s["suburb"] != s["city"] else s["city"]} · {d(s["date"]).strftime("%a %-d %b")}{" " + nice_time(s["time"]) if s.get("time") else ""}',
                (f'With {", ".join(_sup[:2])}. ' if _sup else "") + "Tickets, times and venue info on Live Louder."))

# ---------------------------------------------------------------- finished gigs
# A gig page stays up for a year after the show, marked as finished and pointing to the artist's next dates and the venue's
# next gigs, so links people (and Google) found keep working. Kept out of Google's index: the live page is what matters.
_arch_p = ROOT / "data" / "gig_archive.json"
try: _arch = json.loads(_arch_p.read_text())
except Exception: _arch = {}
# Past gigs from before Netlify's saved archive was lost (Dec 2026), so their finished pages come back instead of 404s.
try:
    for k_, v_ in json.loads((ROOT / "data" / "gig_archive_seed.json").read_text()).items():
        _arch.setdefault(k_, v_)
except Exception:
    pass
for s_ in _past_src + shows:
    _arch[gig_path(s_)] = {"a": s_["artist"], "v": s_["venue"], "vs": venue_slug(s_), "c": s_["city"], "sub": s_.get("suburb") or "",
                           "st": s_.get("state", ""), "d": s_["date"], "t": s_.get("time") or ""}
_live_paths = {gig_path(s_) for s_ in shows}
_cut = (TODAY.date() - dt.timedelta(days=365)).isoformat()
_arch = {k_: v_ for k_, v_ in _arch.items() if v_["d"] >= _cut}
_arch_p.write_text(json.dumps(_arch, ensure_ascii=False, separators=(",", ":")))
# A gig's address depends on where it came from (f- venue finder, tm- Ticketmaster, c- curated tours, s- submitted), so the
# same upcoming gig can move to a new address when another source picks it up. Old addresses that are still upcoming
# send people (and Google) to the gig's current page instead of a 404. Matched on artist, date and city, else venue and date.
_by_acd = {(slug(s_["artist"]), s_["date"], s_["city"]): s_ for s_ in shows}
_by_vd = {}
for s_ in shows: _by_vd.setdefault((venue_slug(s_), s_["date"]), []).append(s_)
MOVED_GIGS = []
for path_, x in _arch.items():
    if path_ in _live_paths or x["d"] < TODAY_S: continue
    to_ = _by_acd.get((slug(x["a"]), x["d"], x["c"]))
    if not to_ and len(_by_vd.get((x["vs"], x["d"]), [])) == 1: to_ = _by_vd[(x["vs"], x["d"])][0]
    if to_ and gig_path(to_) != path_: MOVED_GIGS.append((path_, gig_path(to_)))
print(f"moved gig addresses redirected: {len(MOVED_GIGS)}")
n_past = 0
for path_, x in _arch.items():
    if path_ in _live_paths or x["d"] >= TODAY_S: continue
    x = dict(x, a=_dash(x["a"]), v=_dash(x["v"]))
    a = artists.get(slug(x["a"])) or {}
    v = venues.get(x["vs"]) or {}
    town = x["sub"] if x["sub"] and x["sub"] != x["c"] else x["c"]
    nxt = a.get("shows") or []
    art_bit = (f'<h2>{e(x["a"])}\'s next dates</h2>{gig_list(nxt[:20])}' if nxt else
               f'<p>{e(x["a"])} has no upcoming dates on Live Louder right now. ' + (f'<a href="/artists/{a["slug"]}.html">See {e(x["a"])} on Live Louder</a> to follow them for new tour dates.</p>' if a else "</p>"))
    ven_bit = (f'<h2>Next at {e(x["v"])}</h2>{gig_list(v["shows"][:8], show_city=False)}<p><a href="/venues/{x["vs"]}.html">Every gig at {e(x["v"])} →</a></p>' if v.get("shows") else "")
    body = (f'<section class="page-title"><div class="wrap"><span class="ntag">Finished</span><h1>{e(x["a"])}</h1><p>{e(x["v"])}, {e(town)} · {fmt_long(x["d"])}</p></div></section>'
            f'<section class="band"><div class="wrap"><p class="lead answer">This gig has finished: {e(x["a"])} played {e(x["v"])} in {e(town)} on {d(x["d"]).strftime("%A %-d %B %Y")}.</p>'
            f'{art_bit}{ven_bit}<p class="note"><a href="/gigs/{slug(x["c"])}.html">More gigs in {e(x["c"])} →</a></p></div></section>')
    page(path_[1:], f'{x["a"]} at {x["v"]}, {x["c"]} – {fmt(x["d"], False)} (finished) | Live Louder',
         f'{x["a"]} played {x["v"]}, {x["c"]} on {fmt(x["d"])}. See their next dates and what\'s next at the venue.', body, "gigs/index.html",
         '<meta name="robots" content="noindex,follow">', a.get("photo", ""))
    n_past += 1
print(f"finished gig pages: {n_past}")

# ---------------------------------------------------------------- festivals
# Festival map: every festival site gets a pin. Positions: data/places.json (hand-checked towns), the metro
# centres, a venue we already know, else an OpenStreetMap lookup on the live build (cached in data/geo.json).
_places = json.loads((ROOT / "data/places.json").read_text()) if (ROOT / "data/places.json").exists() else {}
_vgeo = {(v["name"].lower(), v["city"]): v["geo"] for v in venues.values() if v.get("geo")}
# data/fest_places.json: festival towns looked up once (Dec 2026), keyed "Town|STATE" because many town names repeat
# across states (Newstead, Swansea, St Albans...). Kept apart from places.json so gig towns can't pick them up.
_fplaces = json.loads((ROOT / "data/fest_places.json").read_text()) if (ROOT / "data/fest_places.json").exists() else {}
def _fst(d_, f):
    """A festival site's state: metro, the festival's own "state", a gig-guide town, or a venue we know."""
    if NZ: return ""
    return (CITY_STATE.get(d_[1]) or f.get("state") or (towns.get(d_[1]) or {}).get("state")
            or next((v.get("state") for v in venues.values() if v.get("state") and v["name"].lower() == d_[2].lower() and v["city"] == d_[1]), "") or "")
def _fest_geo(town, site, st=""):
    g_ = _places.get(town) or CITY_GEO.get(town) or _vgeo.get((site.lower(), town)) or (_fplaces.get(f"{town}|{st}") if st else None)
    return list(g_[:2]) if g_ else None
_fq = {}
for f in fests:
    for d_ in f["dates"]:
        if NZ and f.get("ll"): continue
        if not _fest_geo(d_[1], d_[2], _fst(d_, f)):
            _fq["fest:" + slug(d_[1])] = (d_[2], d_[1], d_[1], _fst(d_, f))
_fgeo = extras.geocode(_fq, ROOT, limit=0 if os.environ.get("NO_GEOCODE") else 30) if _fq else {}
# Each festival site's state, so the state buttons filter the list by state (not just by what's in view on the map):
# a metro or gig-guide town we know, else a venue we know, else the state of the nearest known town to its pin.
_vstate = {(v["name"].lower(), v["city"]): v.get("state") for v in venues.values() if v.get("state")}
_known = [(c_, CITY_STATE[c_]) for c_ in CITY_STATE if CITY_CENTRE.get(c_)] + [(tn_, t_["state"]) for tn_, t_ in towns.items() if t_.get("state") and t_.get("centre")]
_kpts = [((CITY_CENTRE.get(n_) or towns[n_]["centre"]), st_) for n_, st_ in _known]
def _fest_state(town, site, ll):
    st_ = CITY_STATE.get(town) or (towns.get(town) or {}).get("state") or _vstate.get((site.lower(), town))
    if st_ or not ll:
        return st_ or ""
    return min(_kpts, key=lambda k_: (k_[0][0] - ll[0]) ** 2 + (k_[0][1] - ll[1]) ** 2)[1] if _kpts else ""
fest_pts = []
for f in sorted(fests, key=lambda f: min(x[0] for x in f["dates"])):
    pl, seen_ = [], set()
    for d_ in sorted(f["dates"]):
        if d_[1] in seen_:
            continue
        seen_.add(d_[1])
        g_ = (f["ll"].get(d_[1]) if isinstance(f.get("ll"), dict) else f.get("ll")) or _fest_geo(d_[1], d_[2], _fst(d_, f)) or (_fgeo.get("fest:" + slug(d_[1])) or [None, None])[:2]
        ll_ = g_ if g_ and g_[0] is not None else None
        pl.append({"town": d_[1], "site": d_[2], "date": d_[0], "ll": ll_,
                   "st": ("" if not ll_ else "SI" if ll_[0] < -40.35 and ll_[1] < 174.4 else "NI") if NZ else CITY_STATE.get(d_[1]) or f.get("state") or _fest_state(d_[1], d_[2], ll_)})  # "state" in festivals.json: the festival's state when not a metro
    first_ = min(x[0] for x in f["dates"])
    fest_pts.append({"slug": f["slug"], "name": f["name"], "when": f["when"], "first": first_, "last": max(x[0] for x in f["dates"]),
                     "places": pl, "head": f.get("headliners", [])[:4]})
def fest_thumb(f):
    src_ = next((x for x in (FEST_BY_SLUG.get(f["slug"], {}).get("headliners", []) + FEST_BY_SLUG.get(f["slug"], {}).get("lineup", []))[:12] if photo_of(x)), "")
    return f'<img class="fxp" src="{e(small_photo(photo_of(src_), "250x250"))}" alt="" loading="lazy" decoding="async" width="56" height="56">' if src_ else ""
FEST_BY_SLUG = {f_["slug"]: f_ for f_ in fests}
def fest_item(f):
    d0 = d(f["first"])
    towns = fest_where(FEST_BY_SLUG.get(f["slug"], {}), [p_["town"] for p_ in f["places"]])
    hl = (f'<span class="fxh">{e(", ".join(f["head"]))}</span>') if f["head"] else '<span class="fxh">Line-up to be announced</span>'
    return (f'<li class="fxi" data-slug="{f["slug"]}" data-m="{f["first"][:7]}"><a href="/festivals/{f["slug"]}.html">'
            f'<span class="fxd"><b>{d0.day}</b>{d0.strftime("%b")}</span>{fest_thumb(f)}<span class="fxt"><strong>{e(f["name"])}</strong>'
            f'<span class="fxw">{e(f["when"])} · {e(towns)}</span>{hl}</span></a>'
            f'<button type="button" class="fxpin" aria-label="Show {e(f["name"])} on the map" title="Show on map"><i class=ic-pin aria-hidden=true></i></button></li>')
_fjson = json.dumps(fest_pts, ensure_ascii=False).replace("</", "<\\/")
_months = sorted({f["first"][:7] for f in fest_pts})
_mchips = '<button type="button" class="chip on" data-m="">All</button>' + "".join(
    f'<button type="button" class="chip" data-m="{m_}">{dt.date(int(m_[:4]), int(m_[5:]), 1).strftime("%b")}</button>' for m_ in _months)
_states = "".join(f'<button type="button" class="chip" data-z="{z_}">{z_}</button>' for z_ in ("NSW", "VIC", "QLD", "WA", "SA", "TAS", "ACT", "NT")) if not NZ else (
    '<button type="button" class="chip" data-z="NI">North Island</button><button type="button" class="chip" data-z="SI">South Island</button>')
fl = f"""<section class="page-title"><div class="wrap"><h1>Festivals</h1><p>Line-ups, dates, venues and tips for {CN}'s music festivals, from the big ones to small-town weekenders.</p></div></section>
<section class="fmapsec"><div class="fmw">
<aside class="fside"><div class="fctl"><div class="chips" aria-label="Month">{_mchips}</div><div class="chips" aria-label="Zoom to {"an island" if NZ else "a state"}">{_states}<button type="button" class="chip" data-z="AU">All of {CN}</button></div>
<p class="fcount" aria-live="polite">{len(fest_pts)} festivals</p></div>
<ol class="flist">{"".join(fest_item(f) for f in fest_pts)}</ol></aside>
<div class="fmapbox"><div id="fmap" role="region" aria-label="Map of festivals"></div></div>
</div></section>
<script id="festdata" type="application/json">{_fjson}</script>"""
page("festivals/index.html", f"{CADJ} music festivals: map, line-ups and guides | Live Louder", f"Map of {CN}'s music festivals with line-ups, dates, venues and tips, from the big ones to small regional weekenders.", fl, "festivals/index.html",
     extra_head='<link rel="stylesheet" href="/vendor/leaflet/leaflet.css"><script src="/vendor/leaflet/leaflet.js" defer></script><script src="/festmap.js" defer></script>')
def fest_more(f):
    m0 = min(x[0] for x in f["dates"])[:7]
    xs = [g for g in fests if g is not f and g.get("dates") and g["dates"][-1][0] >= TODAY_S and min(x[0] for x in g["dates"])[:7] == m0][:6]
    if not xs: return ""
    return (f'<h2>More festivals in {dt.date(int(m0[:4]), int(m0[5:]), 1).strftime("%B %Y")}</h2><ul class="tips">'
            + "".join(f'<li><a href="/festivals/{g["slug"]}.html">{e(g["name"])}</a>, {e(g["when"])}</li>' for g in xs) + '</ul><p><a href="/festivals/index.html">All festivals →</a></p>')
def ln(n):
    a = artists.get(slug(n))
    return f'<a href="/artists/{a["slug"]}.html">{e(n)}</a>' if a else e(n)
def fest_banner(f):
    """Festival page header (Dec 2026): a collage of the line-up's photos behind the title, like the homepage festival slide.
    4+ photos fill two rows of four; 1-3 photos sit side by side; none keeps the plain dark band."""
    acts = list(dict.fromkeys(f.get("headliners", []) + f.get("lineup", [])))
    pics = list(dict.fromkeys(p_ for p_ in (photo_of(x) for x in acts[:24]) if p_))[:8]
    if not pics:
        return ""
    n = 8 if len(pics) >= 4 else len(pics)
    style = "" if n == 8 else f' style="grid-template-columns:repeat({n},1fr);grid-template-rows:1fr"'
    cells = "".join(f'<img src="{e(small_photo(pics[i % len(pics)], "500x500"))}" alt="" loading="{"eager" if i < 4 else "lazy"}" decoding="async">' for i in range(n))
    return f'<span class="hmcol"{style} aria-hidden="true">{cells}</span><span class="hmsh" aria-hidden="true"></span>'

def fest_faces(f):
    """Headliners (then the line-up) with photos, as a row of artist tiles under "Line-up"."""
    acts = list(dict.fromkeys(f.get("headliners", []) + f.get("lineup", [])))
    out = []
    for n_ in acts:
        p_ = photo_of(n_)
        if not p_: continue
        a_ = artists.get(slug(n_))
        inner = f'<img src="{e(small_photo(p_, "250x250"))}" alt="" loading="lazy" decoding="async"><b>{e(n_)}</b>'
        out.append(f'<a class="ffc" href="/artists/{a_["slug"]}.html">{inner}</a>' if a_ else f'<span class="ffc">{inner}</span>')
        if len(out) == 8: break
    return f'<div class="ffaces">{"".join(out)}</div>' if len(out) >= 2 else ""

for f in fests:
    rows = "".join(f"<tr><td>{fmt(dd)}</td><td>{e(c)}</td><td>{e(v)}</td><td>{e(x)}</td></tr>" for dd, c, v, x in f["dates"])
    first = f["dates"][0]
    heads = " · ".join(ln(n) for n in f["headliners"])
    lineup = " · ".join(ln(n) for n in f["lineup"])
    tips = "".join(f"<li>{e(t)}</li>" for t in f["tips"])
    _fb = fest_banner(f)
    body = f"""<section class="page-title fest{" fcol" if _fb else ""}">{_fb}<div class="wrap"><span class="ntag light">Festival guide</span><h1>{e(f['name'])}</h1><p>{e(f['when'])}</p><div class="fhrow">{fest_btn(f)}<button class="llshare" type="button" data-share aria-label="Share"><i class=ic-share aria-hidden=true></i></button>{countdown(first[0], fest_where(f) if len(set(x[1] for x in f["dates"])) == 1 else first[1])}</div></div></section>
<section class="band"><div class="wrap split"><div><p class="lead">{e(f['intro'])}</p>
<h2>Dates and venues</h2><table class="ftable"><tbody>{rows}</tbody></table>
<h2>Line-up</h2>{fest_faces(f)}<p class="headliners">{heads or "Line-up to be announced"}</p><p class="lineup">{lineup}</p>
<h2>Good to know</h2><ul class="tips">{tips}</ul>
<p class="note">Line-up and dates from the festival announcement (<a href="{e(f['source'])}" rel="noopener" data-tk="info" data-artist="{e(f['name'])}">source ↗</a>). Always check the official festival site before you go.</p>{fest_more(f)}</div>
<aside class="side">{tour_map([x[1] for x in f['dates']])}</aside></div></section>"""
    _fd = sorted(f["dates"])
    _places = [{"@type": "Place", "name": v_, "address": {"@type": "PostalAddress", "addressLocality": c_, "addressCountry": CTY}} for _, c_, v_, _x in _fd]
    _fpic = next((photo_of(n_) for n_ in f["headliners"] + f["lineup"] if photo_of(n_)), "")
    _fld = {"@context": "https://schema.org", "@type": "Festival", "name": f["name"], "description": f.get("intro", "")[:300],
            "startDate": _fd[0][0], "endDate": _fd[-1][0], "eventStatus": "https://schema.org/EventScheduled",
            "eventAttendanceMode": "https://schema.org/OfflineEventAttendanceMode",
            "location": _places[0] if len(_places) == 1 else _places,
            "performer": [{"@type": "MusicGroup", "name": n_} for n_ in (f["headliners"] + f["lineup"])[:40]],
            "image": [_fpic or SITE + "/og-default.png"], "url": f"{SITE}/festivals/{f['slug']}.html"}
    if fest_ticket_url(f):
        _fld["offers"] = {"@type": "Offer", "url": fest_ticket_url(f), "availability": "https://schema.org/InStock", "priceCurrency": "NZD" if NZ else "AUD"}
    _fh = '<script type="application/ld+json">' + json.dumps(_fld, ensure_ascii=False).replace("</", "<\\/") + "</script>"
    _fcities = ", ".join(dict.fromkeys(x[1] for x in f["dates"]))
    _fwhen = (fmt(f["dates"][0][0], False) + ("" if len(f["dates"]) == 1 else " – " + fmt(f["dates"][-1][0], False))) if f["dates"] else f["when"]
    _ftown = list(dict.fromkeys(x[1] for x in f["dates"]))
    _ftitle = (f"{f['name']}: line-up, dates & tickets ({len(_ftown)} towns) | Live Louder" if len(_ftown) > 2
               else f"{f['name']} {(fest_where(f, sep=' ') + ' ') if len(_ftown) == 1 and _ftown[0].lower() not in f['name'].lower() else ''}line-up, dates & tickets | Live Louder")
    page(f"festivals/{f['slug']}.html", _ftitle,
         snippet((f"{f['name']} line-up" + (f": {', '.join(f['headliners'][:3])} and more" if f.get('headliners') else "") + f". {_fwhen}"
                  + (f" in {fest_where(f) if len(_ftown) == 1 else city_list(_ftown, 5)}" if _ftown else "") + ". Tickets, set times, getting there and tips.")),
         body, "festivals/index.html", _fh, _fpic,
         share=(f"{f['name']} · {f['when']}" + (f" · {fest_where(f) if len(_ftown) == 1 else city_list(_ftown, 3)}" if _ftown else ""),
                (f"{', '.join(f['headliners'][:3])} and more. " if f.get('headliners') else "") + "Line-up, tickets and tips on Live Louder."))


# ---- links between artists: who they share bills and festivals with, and who's like them on the road
FEST_OF = {}
for f_ in fests:
    if f_.get("dates") and f_["dates"][-1][0] >= TODAY_S:
        for n_ in f_["headliners"] + f_["lineup"]: FEST_OF.setdefault(slug(n_), []).append(f_)
COBILL = {}
for s_ in shows:
    names_ = [s_["artist"]] + list(s_.get("support") or [])
    for x_ in names_:
        for y_ in names_:
            if x_ != y_: COBILL.setdefault(slug(x_), {}).setdefault(slug(y_), 0); COBILL[slug(x_)][slug(y_)] += 1
# Similar artists (Deezer), so a visitor who likes one act sees gigs by acts like them: {slug: [similar slugs with dates]}.
_with_dates = {k_ for k_, a_ in artists.items() if a_["shows"] and a_["kind"] != "event"}
_rel_ids = {k_: (dz.get(artists[k_]["name"]) or {}).get("id") for k_ in sorted(_with_dates, key=lambda k_: -len(artists[k_]["shows"]))}
_drel = followable.deezer_related(list(_rel_ids.values()), ROOT, budget=(0 if os.environ.get("LL_QUICK") else 150) if os.environ.get("LL_CAPPED") else 0 if os.environ.get("NO_GEOCODE") else 100 if NZ else 600)
RELATED = {}
for k_, i_ in _rel_ids.items():
    rs_ = [slug(n_) for n_ in ((_drel.get(str(i_)) or {}).get("r") or [])] if i_ else []
    rs_ += [c_ for c_, _ in sorted(COBILL.get(k_, {}).items(), key=lambda x: -x[1])]
    rs_ = [r_ for r_ in dict.fromkeys(rs_) if r_ != k_ and r_ in _with_dates][:10]
    if rs_: RELATED[k_] = rs_
(OUT / "data" / "related.json").write_text(json.dumps(RELATED, separators=(",", ":")))
print(f"related artists: {len(RELATED)} artists with similar acts on tour ({len(_drel)} looked up on Deezer)")
def own_about(a):
    """The bio and links an artist sent us through "Is this your band?" (approved by Mick)."""
    if not a.get("own_bio") and not a.get("own_links"):
        return ""
    lab = {"web": "Website", "instagram": "Instagram", "music": "Listen"}
    links = "".join(f'<a href="{e(u)}" target="_blank" rel="noopener">{lab.get(k, "Link")} ↗</a>' for k, u in a.get("own_links", {}).items())
    bio = "".join(f"<p>{e(p)}</p>" for p in a.get("own_bio", "").split("\n") if p.strip())
    links = f'<p class="ownlinks">{links}</p>' if links else ""
    return f'<div class="ownabout">{bio}{links}<p class="note">From {e(a["name"])}</p></div>'

def your_band_card(a):
    has = a.get("own_bio") or (a.get("credit") or {}).get("own")
    msg = "Send us a new photo, bio or links." if has else f"Send us a photo, a short bio and your links, and we'll put them on the {e(a['name'])} page. Free."
    return (f'<div class="card ybc"><h3>{"Update" if has else "Is this your band?"}</h3><p>{msg}</p>'
            f'<a class="btn ghost sm" href="/your-band.html?a={a["slug"]}">{"Update this page" if has else "Add your photo and bio"}</a></div>')

def artist_related(a):
    me = a["slug"]
    out = ""
    fs = list({f_["slug"]: f_ for f_ in FEST_OF.get(me, [])}.values())
    if fs:
        out += ('<h2>At festivals</h2><ul class="tips">' + "".join(
            f'<li><a href="/festivals/{f_["slug"]}.html">{e(f_["name"])}</a>, {e(f_["when"])}</li>' for f_ in fs[:6]) + "</ul>")
    score = {}
    for k_, n_ in COBILL.get(me, {}).items(): score[k_] = score.get(k_, 0) + 3 * n_
    for f_ in fs:
        for n_ in f_["headliners"] + f_["lineup"]: score[slug(n_)] = score.get(slug(n_), 0) + 2
    my_months = {x["date"][:7] for x in a.get("shows", [])}
    if a.get("gb"):
        for b in BY_GB.get(a["gb"], []):
            if b["slug"] != me and my_months & {x["date"][:7] for x in b["shows"][:12]}: score[b["slug"]] = score.get(b["slug"], 0) + 1
    picks = [artists[k_] for k_, v_ in sorted(score.items(), key=lambda kv: -kv[1]) if k_ != me and k_ in artists and artists[k_].get("shows") and artists[k_]["kind"] != "event"][:8]
    if picks:
        out += ('<h2>If you like ' + e(a["name"]) + '</h2><div class="htiles simtiles">' + "".join(
            tile(f'/artists/{b["slug"]}.html', b["name"], when_span(b["shows"]) + " · " + (", ".join(b.get("cities", [])[:2]) or ""), b.get("photo", ""), name=b["name"], gb=b.get("gb", ""))
            for b in picks) + "</div>")
    return out
BY_GB = {}
for a_ in artists.values():
    if a_.get("gb") and a_.get("shows") and a_["kind"] != "event": BY_GB.setdefault(a_["gb"], []).append(a_)
for _l in BY_GB.values(): _l.sort(key=lambda a_: -len(a_["shows"]))
for _k in BY_GB: BY_GB[_k] = BY_GB[_k][:300]

# Heathen Records "On the Record" collector's guides (pressings, value, how to spot an original), linked from the
# matching artist page. Read from the blog's public Atom feed at build time, so only posts Mick has published show up.
def heathen_otr():
    out = {}
    if os.environ.get("NO_GEOCODE") and not os.environ.get("OTR_FEED"):
        return out
    import urllib.request, xml.etree.ElementTree as ET
    ns = {"a": "http://www.w3.org/2005/Atom"}
    seen = set()
    try:
        for pg in range(1, 6):
            if os.environ.get("OTR_FEED"):   # local test: path to a saved copy of the feed
                raw = open(os.environ["OTR_FEED"], "rb").read() if pg == 1 else b""
            else:
                req = urllib.request.Request(f"https://heathenrecords.com.au/blogs/spotlight-on.atom?page={pg}", headers={"User-Agent": "LiveLouder/1.0 (+https://livelouder.com.au)"})
                raw = urllib.request.urlopen(req, timeout=25).read()
            if not raw:
                break
            new = 0
            for en in ET.fromstring(raw).findall("a:entry", ns):
                title = (en.findtext("a:title", "", ns) or "").strip()
                lk = en.find("a:link[@rel='alternate']", ns)
                if lk is None:
                    lk = en.find("a:link", ns)
                url = lk.get("href", "") if lk is not None else ""
                if not url or url in seen:
                    continue
                seen.add(url); new += 1
                m = re.match(r"(?:On the Record|Spotlight On)\s*:\s*(.+?)\s+[–—-]\s+(.+)$", title, re.I)
                if not m:
                    continue
                artist, rest = m.group(1).strip(), m.group(2).strip()
                album = re.split(r"\s*\(\d{4}\)|\s+(?:Vinyl|vinyl)\b|:", rest, 1)[0].strip(" ,")
                out.setdefault(slug(artist), []).append({"title": title, "album": album, "url": url.split("?")[0]})
            if not new:
                break
    except Exception as ex:
        print("heathen on the record: failed", ex)
    print(f"heathen on the record: {sum(len(v) for v in out.values())} guides for {len(out)} artists")
    return out
OTR = heathen_otr()
def otr_card(a):
    posts = OTR.get(a["slug"]) or OTR.get(slug(a["name"].split(" & ")[0])) or []
    if not posts:
        return ""
    items = "".join(
        f'<p>Our friends at Heathen Records on <em>{e(p_["album"])}</em>: the pressings, what an original is worth and how to spot one.</p>'
        f'<a class="btn ghost" href="{e(p_["url"])}?utm_source=livelouder&amp;utm_medium=artist&amp;utm_campaign=on-the-record" rel="noopener">Read the collector\'s guide ↗</a>'
        for p_ in posts[:2])
    return f'<div class="card otr"><h3>On the Record</h3>{items}</div>'

# ---------------------------------------------------------------- artist pages
for a in artists.values():
    t = a["tour"]
    sh = a["shows"]
    title_tour = (t["tour"] if t and t["tour"] not in ("Australian tour",) else f"{CADJ} tour" if not NZ or len(a["cities"]) > 1 else "Live in New Zealand")
    if sh and not re.search(r"\b20\d\d\b|'\d\d\b", title_tour): title_tour += f" {d(sh[0]['date']).year}"   # no "Tour 2027 2026"
    is_ev = a["kind"] == "event"   # a show name, not an artist: no follow, hidden from search engines
    if is_ev:
        title_tour = "Event"
    head = f'<p class="sup">With {e(t["support"])}</p>' if t and t.get("support") else ""
    note = f'<p class="tnote">{e(t["note"])}</p>' if t and t.get("note") else ""
    src = ""
    if t:
        tk_ = t.get("tickets", "")
        # Only ticket links leave the site (the info lives here). When every date has its own seller link, those buttons do the job.
        all_direct_ = bool(t.get("dates")) and all(len(r) > 3 and r[3] for r in t["dates"])
        src = (f'<p><a class="btn" href="{e(add_utm(tk_, "tour"))}" rel="noopener" data-tk="{link_kind(tk_)}" data-seller="{e(link_host(tk_))}" '
               f'data-artist="{e(a["name"])}">Get tickets ↗</a></p>') if tk_ and link_kind(tk_) == "tickets" and ticket_site_ok(tk_) and not promoter_page(tk_) and not venue_homepage(tk_) and not all_direct_ else ""
    q = quote_plus(a["name"])
    player = ""
    if a.get("deezer"):
        player = (f'<iframe title="{e(a["name"])} top tracks" src="https://widget.deezer.com/widget/auto/artist/{a["deezer"]}/top_tracks" '
                  f'width="100%" height="300" frameborder="0" allow="encrypted-media; clipboard-write" loading="lazy"></iframe>')
    listen = (f'<div class="card listen"><h3>Hear them before you go</h3>{player}'
              f'<div class="lrow"><a href="https://open.spotify.com/search/{quote(a["name"])}" rel="noopener">Spotify ↗</a>'
              f'<a href="https://music.apple.com/{CTY.lower()}/search?term={q}" rel="noopener">Apple Music ↗</a>'
              f'<a href="https://www.youtube.com/results?search_query={q}+live" rel="noopener">YouTube ↗</a></div>'
              + ("" if a.get("setlist") else f'<p class="setl"><a href="https://www.setlist.fm/search?query={q}" rel="noopener">What they\'ve been playing: recent setlists on setlist.fm ↗</a></p>') + '</div>')
    if is_ev:
        listen = ""
    setlist_html = ""
    sl = a.get("setlist")
    if sl:
        where = ", ".join(x for x in (sl["venue"], sl["city"], sl["country"]) if x)
        songs = "".join(f"<li>{e(x)}</li>" for x in sl["songs"])
        enc = ('<p class="enc-h">Encore</p><ol class="songs enc">' + "".join(f"<li>{e(x)}</li>" for x in sl["encore"]) + "</ol>") if sl["encore"] else ""
        tour_l = f' · {e(sl["tour"])}' if sl.get("tour") else ""
        setlist_html = (f'<h2>What they\'ve been playing</h2><p class="note">Their most recent setlist: {e(fmt(sl["date"], False))}, {e(where)}{tour_l}.</p>'
                        f'<ol class="songs">{songs}</ol>{enc}'
                        f'<p class="note"><a href="{e(sl["url"])}" rel="noopener">Full setlist on setlist.fm ↗</a></p>')
    records_html = ""
    dg = a.get("discogs") or {}
    if dg.get("records"):
        cards = ""
        for r in dg["records"]:
            hq = HEATHEN + quote_plus(f'{a["name"]} {r["title"]}')
            img = f'<img src="{e(r["thumb"])}" alt="{e(r["title"])} cover" loading="lazy" width="150" height="150">' if r.get("thumb") else '<span class="rec-blank"></span>'
            rj = e(json.dumps({"rid": f'm{r["master"]}', "a": a["name"], "t": r["title"], "y": r["year"], "img": r.get("thumb", "")}, separators=(",", ":"))) if r.get("master") else ""
            addb = (f'<span class="radd sm"><button type="button" class="addbtn" data-addrec="{rj}" data-list="records">+ Collection</button>'
                    f'<button type="button" class="addbtn" data-addrec="{rj}" data-list="wants">+ Wantlist</button></span>') if rj else ""
            cards += (f'<div class="rec">{img}<strong>{e(r["title"])}</strong><span class="meta">{r["year"]}</span>'
                      f'<a href="{hq}" rel="noopener">Find on vinyl ↗</a>{addb}</div>')
        records_html = (f'<h2>Essential records</h2><div class="recs">{cards}</div>'
                        f'<p class="note">Record data from <a href="{e(dg.get("url") or "https://www.discogs.com")}" rel="noopener">Discogs ↗</a></p>')
    follow = "" if is_ev or NZ else (f'<form class="card follow" name="follow" method="POST" action="/thanks.html" data-netlify="true" netlify-honeypot="bot-field">'
              f'<h3>Never miss {e(a["name"])} tickets</h3><p>Follow {e(a["name"])} and we\'ll email you when new Australian dates are announced, and when presales and tickets go on sale.</p>'
              f'<input type="hidden" name="form-name" value="follow"><input type="hidden" name="artist" value="{e(a["name"])}">'
              f'<p hidden><label>Leave this empty <input name="bot-field"></label></p>'
              f'<input type="email" name="email" required placeholder="Your email" aria-label="Email address"><button class="btn">Follow</button></form>')
    extra_cards = "".join(story_card(s) for s in stories if slug(s.get("artist", "")) == a["slug"]) + \
        "".join(news_card(n) for n in [n for n in news if slug(n.get("artist", "")) == a["slug"]][:3])
    cd = countdown(sh[0]["date"], f'{sh[0]["venue"]}, {sh[0]["city"]}') if sh else ""
    genre = (f' · <a class="glink" href="/genres/{slug(a["gb"])}.html">{e(a["gb"])}</a>' if a["gb"] and a.get("gb_src") in ("data", "lastfm", "name")
             else (" · " + e(a["genre"]) if a["genre"] else ""))
    dates_html = gig_list(sh, show_artist=False) if sh else '<p class="note">Dates to be announced. Check the tour announcement.</p>'
    cal = f'<a class="btn ghost" href="/cal/{a["slug"]}.ics" rel="nofollow">Add all dates to calendar</a>' if len(sh) > 1 and not NZ else ""
    vinyl = HEATHEN + quote_plus(a["name"].split(" & ")[0])
    _ph = re.sub(r"/1000x1000-", "/500x500-", a.get("photo", ""))
    _hs = (f' hasph" style="--u:url(&quot;{e(_ph)}&quot;)"><span class="abg" aria-hidden="true"></span>' if _ph else f'" style="--h:{hue(a["name"])}">')
    body = f"""<section class="page-title artist{_hs}<div class="wrap ahead"><div><h1>{e(a['name'])}</h1><p>{e(title_tour)}{" · Tribute act" if a["kind"] == "tribute" else ""}{genre}</p>{"" if is_ev else f'<button class="saveartist" id="follow" type="button" data-artist="{e(a["slug"])}" data-name="{e(a["name"])}" aria-pressed="false"><span aria-hidden="true"><i class=ic-heart aria-hidden=true></i></span> Follow</button><button class="llshare" type="button" data-share aria-label="Share"><i class=ic-share aria-hidden=true></i></button>'}{SC.badge(a)}{cd}{credit_html(a.get("photo"))}</div>{art(a, 'art hart')}</div></section>
<section class="band"><div class="wrap split"><div>{head}{note}{own_about(a)}
<h2 id="dates">{len(sh)} {'show' if len(sh) == 1 else 'shows'} in {CN}</h2><div class="ycity" hidden></div><div class="ydates">{dates_html}</div>{tour_map(a['cities'])}{setlist_html}{records_html}{artist_related(a)}</div>
<aside class="side">{listen}{follow}{otr_card(a)}{"" if is_ev and not (cal or src) else f'<div class="card"><h3>Before the show</h3>' + ("" if is_ev else f'<a class="btn" href="{vinyl}" rel="noopener">Find {e(a["name"])} on vinyl ↗</a>') + f'{cal}{src}</div>'}{extra_cards}{"" if is_ev else your_band_card(a)}</aside></div></section>"""
    # Search-result wording: what people type ("X australia tour 2027", "X tour dates") and the facts that earn the click.
    _yrs = sorted({d(x["date"]).year for x in sh})
    _yr = "–".join(str(y) for y in (_yrs[0], _yrs[-1])) if len(_yrs) > 1 else (str(_yrs[0]) if _yrs else "")
    if not sh:
        desc, a_title = f"{a['name']} {CADJ} tour news.", f"{a['name']}: dates & tickets | Live Louder"
    elif is_ev:
        desc = snippet(f"{a['name']}: {len(sh)} {'date' if len(sh) == 1 else 'dates'} in " + city_list(a["cities"]) + f" from {fmt(sh[0]['date'])}. Times, venues and ticket links.")
        a_title = f"{a['name']}: dates & tickets | Live Louder"
    elif len(sh) == 1:
        s0 = sh[0]
        _where = s0['venue'] if s0['city'].lower() in s0['venue'].lower() else f"{s0['venue']}, {s0['city']}"
        desc = snippet(f"{a['name']} plays {_where} on {fmt(s0['date'])}. Times, prices and tickets, plus alerts if new dates are added.")
        a_title = f"{a['name']} {s0['city']} {_yr}: tickets & date | Live Louder"
    else:
        _span = f"{fmt(sh[0]['date'], False, False)} – {fmt(sh[-1]['date'], False)}" if _yrs[0] == _yrs[-1] else f"{fmt(sh[0]['date'], False)} – {fmt(sh[-1]['date'], False)}"
        desc = snippet(f"{a['name']} {CADJ} tour {_yr}: {len(sh)} shows, {_span}, in " + city_list(a["cities"], 4) + ". Dates, venues and tickets.", 165)
        a_title = f"{a['name']} {CADJ} tour {_yr}: dates & tickets | Live Louder"
    jsonld = [event_ld(s, f"{a['name']} live at {s['venue']}", a.get("photo", "")) for s in sh[:20]]
    extra = f'<script type="application/ld+json">{json.dumps(jsonld, ensure_ascii=False).replace("</", "<\\/")}</script>' if jsonld else ""
    if is_ev:
        extra += '<meta name="robots" content="noindex,follow">'
    if not is_ev: extra += f'<meta name="ll-taste" content="a={a["slug"]};g={slug(a["gb"]) if a.get("gb") else ""}">'
    _sh_bits = [a["name"], title_tour] + ([f'{len(sh)} {"date" if len(sh) == 1 else "dates"}'] if len(sh) > 1 else [])
    page(f"artists/{a['slug']}.html", a_title, desc, body, "tours.html", extra, a.get("photo", ""),
         share=(" · ".join(b_ for b_ in _sh_bits if b_), desc))
    if sh:
        pass   # calendar files are made on request now (/cal/<artist>.ics, netlify/functions/artist-ics.mjs)

# Artists A–Z: every artist page linked from one list.
_letters = {}
for a in sorted((a for a in artists.values() if a["kind"] != "event"), key=lambda a: re.sub(r"^the\s+", "", a["name"].lower())):
    ch = unicodedata.normalize("NFKD", re.sub(r"^the\s+", "", a["name"].lower()).replace("ł", "l").replace("ø", "o"))[:1].upper()
    _letters.setdefault(ch if ch.isalpha() else "#", []).append(a)
_order = sorted(_letters, key=lambda x: (x == "#", x))
_soon = (dt.date.fromisoformat(TODAY_S) + dt.timedelta(days=30)).isoformat()
def aztile(a):
    sh = a["shows"]
    nx = sh[0] if sh else None
    ph = small_photo(a.get("photo", ""), "250x250")
    pic = (f'<span class="azp"><img src="{e(ph)}" alt="" loading="lazy"></span>' if ph
           else poster(a["name"], a.get("gb", ""), "azp", "span"))
    badge = f'<em>{len(sh)} shows</em>' if len(sh) > 2 else ""
    trib = '<i class="aztrib">Tribute</i>' if a["kind"] == "tribute" else ""
    nxt = f'<small>Next: {d(nx["date"]).strftime("%-d %b")} · {e(nx["city"])}</small>' if nx else '<small>No dates yet</small>'
    cities = "|".join(dict.fromkeys(s_["city"] for s_ in sh))
    return (f'<a class="azt" href="/artists/{a["slug"]}.html" data-n="{e(a["name"].lower())}" data-g="{e(a.get("gb", ""))}" '
            f'data-next="{nx["date"] if nx else ""}" data-c="{e(cities)}" data-tour="{1 if a.get("tour") else 0}" data-k="{a["kind"]}">'
            f'<span class="azw">{pic}{badge}{trib}</span><b>{e(a["name"])}</b>{nxt}</a>')
_azgen = [g for g, _ in GENRES if any(a.get("gb") == g and a["kind"] != "event" for a in artists.values())]
_az_n = sum(len(v) for v in _letters.values())
# The A–Z used to send every tile in the page (1 MB, 2,400+ tiles), which froze phones for seconds and queued up taps.
# Now the page sends the first few tiles plus a small data file (data/az.json), and browse.js draws tiles as you scroll.
# Each letter also has a plain list page (artists/browse/<letter>.html) so search engines still reach every artist.
def _azrow(a):
    sh = a["shows"]
    return [a["slug"], a["name"], small_photo(a.get("photo", ""), "250x250"), poster_style(a["name"], a.get("gb", "")), hue(a["name"]),
            a.get("gb", ""), sh[0]["date"] if sh else "", sh[0]["city"] if sh else "", "|".join(dict.fromkeys(s_["city"] for s_ in sh)),
            1 if a.get("tour") else 0, a["kind"][0], len(sh)]
_azrows = [_azrow(a) for L in _order for a in _letters[L]]
(OUT / "data").mkdir(parents=True, exist_ok=True)
(OUT / "data" / "az.json").write_text(json.dumps({"order": _order, "n": [len(_letters[L]) for L in _order], "rows": _azrows}, ensure_ascii=False, separators=(",", ":")))
_lslug = lambda L: (slug(L) or "num")
_first = "".join(aztile(a) for a in _letters[_order[0]][:24]) if _order else ""
page("artists/index.html", f"Artists A–Z: tour dates and upcoming gigs in {CN} | Live Louder",
     f"{_az_n:,} artists with {CADJ} tour dates and gigs, from A to Z.",
     f"""<section class="page-title"><div class="wrap"><h1>Artists A–Z</h1><p>Every artist with a gig or tour coming up in {CN}.{"" if NZ else " Search for anyone else to follow them before they announce dates."}</p></div></section>
<div class="bbar" id="azbar" data-soon="{_soon}"><div class="wrap brow"><input id="azq" class="bsearch" type="search" placeholder="Search {_az_n:,} artists" aria-label="Search artists">
<div class="bchips" id="azf" role="group" aria-label="Show"><button type="button" class="on" data-f="">Everyone</button><button type="button" data-f="soon">Playing soon</button><button type="button" data-f="tour">Touring now</button><button type="button" data-f="trib">Tribute acts</button><button type="button" data-f="near"><i class=ic-pin aria-hidden=true></i> Near me</button>{"".join(f'<button type="button" data-g="{e(g)}">{e(g)}</button>' for g in _azgen)}</div></div>
<div class="wrap brow"><nav class="azl" aria-label="Artists by letter"><a href="/artists/" data-l="" class="on">All</a>{"".join(f'<a href="/artists/browse/{_lslug(L)}.html" data-l="{e(L)}">{e(L)}</a>' for L in _order)}</nav></div></div>
<section class="band tband"><div class="wrap"><p class="bcount" id="azcount" aria-live="polite">{_az_n:,} artists</p>
<div id="azlist"><section class="azsec"><h2>{e(_order[0]) if _order else ""}</h2><div class="azg">{_first}</div></section></div>
<div id="azmore" class="azmore" aria-hidden="true"></div>
<div id="azfol" class="azfol" hidden></div>
<p class="note" id="aznone" hidden>No artists match. Try a different search or filter.</p></div></section>""", "artists/index.html",
     extra_head='<script src="/browse.js" defer></script>')
for L in _order:
    _lis = "".join(f'<li><a href="/artists/{a["slug"]}.html">{e(a["name"])}</a>'
                   + (f' <span class="note">{fmt(a["shows"][0]["date"], False)}, {e(a["shows"][0]["city"])}</span>' if a["shows"] else "") + "</li>" for a in _letters[L])
    _nav = " ".join(f'<a href="/artists/browse/{_lslug(x)}.html"{" aria-current=page" if x == L else ""}>{e(x)}</a>' for x in _order)
    page(f"artists/browse/{_lslug(L)}.html", f"Artists starting with {L}: {CADJ} tour dates and gigs | Live Louder",
         f"{len(_letters[L])} artists starting with {L} with gigs or tours coming up in {CN}.",
         f"""<section class="page-title"><div class="wrap"><h1>Artists: {e(L)}</h1><p>{len(_letters[L])} artists with dates</p></div></section>
<section class="band"><div class="wrap"><p class="azlnav">{_nav}</p><ul class="azlist">{_lis}</ul></div></section>""", "artists/index.html")

# ---------------------------------------------------------------- tours
def tour_block(t):
    a = artists[slug(t["artist"])]
    rows = "".join(f'<tr data-date="{s["date"]}" data-city="{e(s["city"])}"><td>{fmt(s["date"])}</td><td>{e(s["city"])}</td><td>{e(s["venue"])}</td></tr>' for s in a["shows"])
    tbl = f"<table><tbody>{rows}</tbody></table>" if rows else ""
    cities = " ".join(a["cities"]) or "Sydney Melbourne Brisbane Adelaide Perth"
    sup = f'<p class="sup">With {e(t["support"])}</p>' if t.get("support") else ""
    note = f'<p class="tnote">{e(t["note"])}</p>' if t.get("note") else ""
    vinyl = HEATHEN + quote_plus(t["artist"].split(" & ")[0])
    return (f'<article class="tour" id="{a["slug"]}" data-cities="{e(cities)}"><header>{art(a, "art mini")}<h3><a href="/artists/{a["slug"]}.html">{e(t["artist"])}</a></h3>'
            f'<span class="tn">{e(t["tour"])}</span></header>{sup}{note}{tbl}'
            f'<footer><a href="/artists/{a["slug"]}.html">All dates, tickets &amp; a listen</a><a href="{e(t["source"])}" rel="noopener">Announcement ↗</a>'
            f'<a class="rec" href="{vinyl}" rel="noopener">Get the records ↗</a></footer></article>')
big = [t for t in tours if artists[slug(t["artist"])]["shows"] or not t["dates"]]
big.sort(key=lambda t: (artists[slug(t["artist"])]["shows"] or [{"date": "9999"}])[0]["date"])
def sortname(n): return re.sub(r"^the\s+", "", n.lower())
letters = {}
for a in sorted(artists.values(), key=lambda a: sortname(a["name"])):
    if a["shows"]:
        ch = sortname(a["name"])[:1].upper()
        letters.setdefault(ch if ch.isalpha() else "#", []).append(a)
az_html = ""
if have_feed:
    jump = "".join(f'<a href="#az-{k}">{k}</a>' for k in letters)
    blocks = ""
    for k, v in letters.items():
        lis = "".join(f'<li><a href="/artists/{a["slug"]}.html">{e(a["name"])}</a> <span>{len(a["shows"])} · {e(", ".join(a["cities"][:3]))}</span></li>' for a in v)
        blocks += f'<h3 class="month" id="az-{k}">{k}</h3><ul class="az">{lis}</ul>'
    az_html = f'<section class="band" style="padding-top:0"><div class="wrap"><h2>Every artist touring</h2><nav class="chips">{jump}</nav>{blocks}</div></section>'
# Tours page: photo cards grouped by month; browse.js adds the city picker (remembered), search, genre and month filters.
tour_data = []
for t in big:
    a_ = artists[slug(t["artist"])]
    ds_ = []
    for s_ in a_["shows"]:
        u_ = s_.get("url") or ""
        ds_.append([s_["date"], s_["city"], s_["venue"], add_utm(u_, "tour") if u_ and link_kind(u_) != "info" else ""])
    tour_data.append({"s": a_["slug"], "n": t["artist"], "t": t.get("tour", ""), "g": a_.get("gb", ""), "p": small_photo(a_.get("photo", "")),
                      "h": hue(t["artist"]), "gs": slug(a_.get("gb", "")), "so": 1 if t.get("soldout") else 0, "d": ds_})
def _dshort(x):
    return d(x).strftime("%-d %b")
def tcard(x):
    img = (f'<a class="tc2i" href="/artists/{x["s"]}.html" aria-hidden="true" tabindex="-1"><img src="{e(small_photo(x["p"]))}" alt="{e(x["n"])}" loading="lazy" decoding="async"></a>' if x["p"]
           else f'<a class="tc2i tc2n" href="/artists/{x["s"]}.html" aria-hidden="true" tabindex="-1">{poster(x["n"], x["g"])}</a>')
    cs = list(dict.fromkeys(r[1] for r in x["d"]))
    if x["d"]:
        when = _dshort(x["d"][0][0]) + (f' – {_dshort(x["d"][-1][0])}' if x["d"][-1][0] != x["d"][0][0] else "")
        more = f'{len(cs)} {"city" if len(cs) == 1 else "cities"}: ' + ", ".join(cs[:3]) + (f" +{len(cs) - 3}" if len(cs) > 3 else "")
    else:
        when, more = "Dates to be announced", ""
    so = '<span class="tc2so">Sold out</span>' if x["so"] else ""
    return (f'<article class="tc2" data-s="{x["s"]}">{img}<div class="tc2b"><h3><a href="/artists/{x["s"]}.html">{e(x["n"])}</a></h3>'
            f'<p class="tc2t">{e(x["t"])}</p><p class="tc2d"><b>{e(when)}</b>{so}</p><p class="tc2m">{e(more)}</p>'
            f'<a class="tc2btn" href="/artists/{x["s"]}.html#dates">Dates &amp; tickets →</a></div></article>')
_tmonths = {}
for x in tour_data:
    k_ = x["d"][0][0][:7] if x["d"] else "9999-99"
    _tmonths.setdefault(k_, []).append(x)
def _mlabel(k_):
    if k_ == "9999-99":
        return "Dates to be announced"
    return dt.date(int(k_[:4]), int(k_[5:]), 1).strftime("%B %Y")
_tsecs = "".join(f'<section class="tmon" data-m="{k_}"><h2>{_mlabel(k_)}</h2><div class="tgrid">{"".join(tcard(x) for x in v)}</div></section>'
                 for k_, v in sorted(_tmonths.items()))
_tcities = sorted({r[1] for x in tour_data for r in x["d"]}, key=lambda c: (c not in MAIN_CITIES, MAIN_CITIES.index(c) if c in MAIN_CITIES else 0, c))
_tgen = [g for g, _ in GENRES if any(x["g"] == g for x in tour_data)]
_tjson = json.dumps(tour_data, ensure_ascii=False).replace("</", "<\\/")
tp = f"""<section class="page-title"><div class="wrap"><h1>Tours</h1><p>{"Who's touring New Zealand" if NZ else "The big tours coming to Australia"}. Pick your city to see your dates.</p></div></section>
<div class="bbar" id="tbar"><div class="wrap brow"><label class="bcity"><span aria-hidden="true"><i class=ic-pin aria-hidden=true></i></span><select id="tcity" aria-label="Your city"><option value="">All cities</option>{"".join(f'<option>{e(c)}</option>' for c in _tcities)}</select></label>
<input id="tq" class="bsearch" type="search" placeholder="Search artists or venues" aria-label="Search tours"><div class="bchips" id="tgen" role="group" aria-label="Genre"><button type="button" class="on" data-g="">All genres</button>{"".join(f'<button type="button" data-g="{e(g)}">{e(g)}</button>' for g in _tgen)}</div></div>
<div class="wrap brow"><div class="bchips" id="tmonths" role="group" aria-label="Jump to month"></div></div></div>
<section class="band tband"><div class="wrap"><p class="bcount" id="tcount" aria-live="polite">{len(tour_data)} tours</p><div id="tlist">{_tsecs}</div>
<p class="note">Looking for a smaller act? Every artist with a gig booked is in the <a href="/artists/index.html">Artists A–Z</a>.</p></div></section>
<script id="tourdata" type="application/json">{_tjson}</script>"""
page("tours.html", f"{CADJ} tours: every artist touring {CN} | Live Louder",
     f"The biggest tours coming to {CN}, with dates, venues and tickets for your city.", tp, "tours.html",
     extra_head='<script src="/browse.js" defer></script>')

if NZ:   # the rest of the site is shared with Australia
    _srch = ([["Artist", a_["name"], f'/artists/{a_["slug"]}', f'{len(a_["shows"])} {"gig" if len(a_["shows"]) == 1 else "gigs"}'] for a_ in artists.values() if a_["shows"]]
             + [["Venue", v_["name"], f"/venues/{k_}", v_.get("city", "")] for k_, v_ in venues.items()]
             + [["City", c_, f"/gigs/{slug(c_)}", "Gig guide"] for c_ in MAIN_CITIES] + [["Town", t_["name"], f'/gigs/{t_["slug"]}', ""] for t_ in _tlist]
             + [["Festival", f_["name"], f'/festivals/{f_["slug"]}', f_["when"]] for f_ in fests]
             + [["News", n_["title"], f'/news/{n_["slug"]}', fmt(n_["date"], False)] for n_ in news[:200]])
    (OUT / "data" / "search.json").write_text(json.dumps(_srch, ensure_ascii=False, separators=(",", ":")))
    print(f"built nz: {len(shows)} shows, {len(artists)} artists, {len(venues)} venues")
    sys.stdout.flush(); os._exit(0)
# ---------------------------------------------------------------- releases
def rel_card(a, b, c, fm):
    hit = (REL_DG.get(f"{b}|{c}") or {}).get("hit") or {}
    cover = (f'<img src="{e(hit["cover"])}" alt="{e(b)} – {e(c)} cover" loading="lazy">' if hit.get("cover")
             else f'<span class="vc-blank" style="--h:{hue(b + c)}"><b>{e(b)}</b></span>')
    when = "Date TBC" if a == "2027" else ("Out now" if a < TODAY_S else d(a).strftime("%a %-d %b"))
    details = " · ".join(x for x in (fm, hit.get("formats", ""), hit.get("label", "")) if x)
    links = f'<a href="{HEATHEN + quote_plus(b + " " + c)}" rel="noopener">Find it on vinyl ↗</a>'
    if hit.get("url"):
        links += f' <a class="dg" href="{e(hit["url"])}" rel="noopener">Discogs ↗</a>'
    return (f'<div class="vcard">{cover}<div class="vtext"><span class="vwhen">{e(when)}</span><strong>{e(b)}</strong>'
            f'<span class="vtitle">{e(c)}</span><span class="meta">{e(details)}</span><span class="vlinks">{links}</span></div></div>')

groups = {}
for a, b, c, fm in rels["items"]:
    groups.setdefault(a, []).append((a, b, c, fm))
rp = ('<section class="page-title"><div class="wrap"><h1>Out soon on vinyl</h1><p>New albums, reissues and box sets coming out on vinyl. '
      'Also: <a style="color:#fff" href="/most-wanted.html">the most-wanted records from artists touring Australia →</a></p></div></section><section class="band"><div class="wrap">')
for k in sorted(groups, key=lambda k: "9999" if len(k) == 4 else k):
    past = len(k) > 4 and k < TODAY_S
    head = "Coming in 2027, date to be confirmed" if len(k) == 4 else ("Out now · " if past else "") + d(k).strftime("%A %-d %B %Y")
    rp += f'<h2 style="font-size:28px;margin-top:28px">{e(head)}</h2><div class="vgrid">{"".join(rel_card(*x) for x in groups[k])}</div>'
rp += f'<p class="note">International release dates. Australian stock often lands a week or two later. Pressing details from Discogs where listed. Updated {UPDATED}.</p></div></section>'
page("out-soon.html", "New vinyl releases: what's coming out soon | Live Louder",
     "Upcoming vinyl releases, reissues and box sets, with covers, formats, labels and release dates.", rp, "out-soon.html")

# ---------------------------------------------------------------- most wanted (Discogs want counts, artists touring Australia)
wanted = []
for a in artists.values():
    if not a["shows"]:
        continue
    recs = sorted([r for r in (a.get("discogs") or {}).get("records", []) if r.get("want")], key=lambda r: -r["want"])[:2]
    for r in recs:
        wanted.append(dict(r, artist=a["name"], slug=a["slug"], first=a["shows"][0]["date"], cities=a["cities"]))
wanted.sort(key=lambda r: -r["want"])
wanted = wanted[:30]
(OUT / "data").mkdir(parents=True, exist_ok=True)
(OUT / "data" / "most-wanted.json").write_text(json.dumps({"updated": TODAY_S, "records": wanted}))
if wanted:
    rows = ""
    for i, r in enumerate(wanted, 1):
        img = f'<img src="{e(r["thumb"])}" alt="{e(r["title"])} cover" loading="lazy">' if r.get("thumb") else f'<span class="vc-blank" style="--h:{hue(r["title"])}"></span>'
        rows += (f'<li><span class="mw-n">{i}</span>{img}<div><strong>{e(r["title"])}</strong> <span class="meta">({r["year"]})</span><br>'
                 f'<a href="/artists/{r["slug"]}.html">{e(r["artist"])}</a> <span class="meta">· touring from {e(fmt(r["first"], False, False))}: {e(", ".join(r["cities"][:4]))}</span><br>'
                 f'<span class="meta">{r["want"]:,} collectors want it · {r["owned"]:,} own it</span> · '
                 f'<a href="{HEATHEN + quote_plus(r["artist"] + " " + r["title"])}" rel="noopener">Find it on vinyl ↗</a></div></li>')
    mw = (f'<section class="page-title"><div class="wrap"><h1>Most wanted</h1><p>The records collectors want most, from artists playing Australia soon. Ranked by Discogs wantlists. Updated {UPDATED}.</p></div></section>'
          f'<section class="band"><div class="wrap" style="max-width:860px"><ol class="mw">{rows}</ol>'
          f'<p class="note">"Want" counts are how many Discogs users have the record on their wantlist. Data from <a href="https://www.discogs.com" rel="noopener">Discogs</a>.</p></div></section>')
else:
    mw = '<section class="page-title"><div class="wrap"><h1>Most wanted</h1><p>Check back soon: we\'re pulling in collector data.</p></div></section>'
page("most-wanted.html", "Most wanted records from artists touring Australia | Live Louder",
     "The vinyl records collectors want most from artists playing Australia soon, ranked by Discogs wantlists.", mw, "out-soon.html")

# ---------------------------------------------------------------- on-sale & presale tracker

if upcoming_sales:
    pre = [x for x in upcoming_sales if x["kind"] == "Presale"]
    gen = [x for x in upcoming_sales if x["kind"] != "Presale"]
    up_html = ""
    if pre:
        up_html += '<h2>Presales</h2><p class="note">Most presales need you to sign up first, so join before the day. Each one below says how. <a href="/presales.html">How presales work in Australia →</a></p><ul class="sales">' + "".join(sale_row(x) for x in pre) + "</ul>"
    if gen:
        up_html += '<h2>General on-sales</h2><ul class="sales">' + "".join(sale_row(x) for x in gen) + "</ul>"
else:
    up_html = ""   # nothing coming up: the page opens on "On sale in the last week" instead of an empty section
just_html = ('<h2 style="margin-top:36px" class="osh">On sale in the last week</h2><ul class="sales">' + "".join(sale_row(x, True) for x in just_sales[:20]) + "</ul>") if just_sales else ""
# On sale: one hub with alerts, on-sale times, just-announced tours and sold-out shows, so it's never empty.
_td = {x["s"]: x for x in tour_data}
_ann = [t for t in sorted(tours, key=lambda t: t.get("added", ""), reverse=True) if _td.get(slug(t["artist"]))][:8]
_ann_html = "".join(tcard(_td[slug(t["artist"])]).replace('<p class="tc2t">', f'<p class="tc2t"><b class="tc2new">Announced {d(t["added"]).strftime("%a %-d %b")}</b> · ', 1) for t in _ann if t.get("added"))
_so = [x for x in shows if x.get("status") == "sold out"][:12]
_alist = "".join(f'<option value="{e(a["name"])}" data-s="{a["slug"]}"></option>' for a in sorted(artists.values(), key=lambda a: -len(a["shows"]))[:400] if a["shows"])
osp = (f'<section class="page-title"><div class="wrap"><h1>On sale</h1><p>Presales and on-sale times, just-announced tours and sold-out shows, all in one place.</p></div></section>'
       f'<div class="bbar"><div class="wrap brow"><div class="bchips">{"<a class=\'bchip on\' href=#soon>On sale soon</a>" if up_html else ""}<a class="bchip{"" if up_html else " on"}" href="#announced">Just announced</a>'
       f'{"<a class=bchip href=#soldout>Sold out</a>" if _so else ""}<a class="bchip" href="#alerts"><i class=ic-bell aria-hidden=true></i> Alerts</a></div></div></div>'
       f'<section class="band tband"><div class="wrap">'
       + (f'<h2 id="soon" class="osh" style="margin-top:0">On sale soon</h2>' if up_html else "") + f'<div style="max-width:920px">{up_html}{just_html.replace("margin-top:36px", "margin-top:0") if not up_html else just_html}'
       f'<p class="note">Times shown in Sydney time (AEDT/AEST). Sale times can change: always check the ticket page. Updated {UPDATED}.</p></div>'
       f'<form class="osalert" id="alerts" data-root="/"><div><strong>Never miss an on-sale</strong><span>Follow an artist and we\'ll email you before their presale starts.</span></div>'
       f'<input class="bsearch" id="osq" list="osartists" placeholder="Type an artist…" aria-label="Artist to follow"><datalist id="osartists">{_alist}</datalist>'
       f'<button class="btn" type="submit"><i class=ic-bell aria-hidden=true></i> Follow</button><small class="osmsg" id="osmsg" hidden></small></form>'
       + (f'<div class="ghead"><h2 id="announced" class="osh">Just announced</h2><a href="/tours.html">All tours →</a></div><div class="tgrid">{_ann_html}</div>' if _ann_html else "")
       + (f'<h2 id="soldout" class="osh">Sold out</h2><p class="note">The official seller says these are sold out. Tap through for the waitlist or official resale.</p>{gig_list(_so)}' if _so else "")
       + '</div></section>')
# Buying resale tickets safely (linked from every sold-out gig).
_rsx = "".join(f'<li><b><a href="{e(u_ or "#")}" rel="noopener">{e(n_)}</a></b>: {e(h_)}</li>' for _, n_, u_, h_ in gigfacts.RESALE if u_) + \
       '<li><b>Ticketmaster Resale</b>: resale tickets show on the show\'s own Ticketmaster page. Ticketmaster checks every resale ticket.</li>'
_sfaq = [("Is it legal to resell a ticket?", "Usually yes, at a fair price. In New South Wales and for declared events in other states (including Victoria, Queensland and Western Australia), reselling for more than the original price plus 10% is against the law."),
         ("Where do most ticket scams happen?", "On social media: a post or message, often from a hacked account of someone you know, offering tickets 'at cost' because they can't go. Once you pay, the tickets never arrive."),
         ("Will a ticket from an unofficial resale site get me in?", "Not always. Venues can cancel tickets that break the ticket's resale conditions, and box office staff can't help with tickets bought elsewhere."),
         ("What if I've been scammed?", "Contact your bank straight away, report it to the platform where you saw it, and report it to Scamwatch (scamwatch.gov.au).")]
_sld = {"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [{"@type": "Question", "name": q_, "acceptedAnswer": {"@type": "Answer", "text": a_}} for q_, a_ in _sfaq]}
page("safe-tickets.html", "Sold out? How to buy resale tickets safely in Australia | Live Louder",
     "Gig sold out? Where to find official resale tickets (Ticketek Marketplace, Ticketmaster Resale, Tixel), Australia's resale price rules, and how to avoid ticket scams.",
     f"""<section class="page-title"><div class="wrap"><h1>Buying resale tickets safely</h1><p>Sold out isn't always the end. Here's how to get a real ticket at a fair price.</p></div></section>
<section class="band"><div class="article"><p class="lead answer">If a gig is sold out, use the ticket seller's own resale. Tickets there are checked, so the one you buy is the one that gets you in, and prices are capped or close to the original. Never pay for tickets offered in social media posts or messages.</p>
<h2>Official resale</h2><ul class="tips">{_rsx}</ul><p class="note">Not sure who the official seller is? It's the ticket link on the gig's page here, or on the venue's or promoter's website.</p>
<h2>Good to know</h2>{"".join(f"<h3>{e(q_)}</h3><p>{e(a_)}</p>" for q_, a_ in _sfaq)}
<p class="note">Checked against Ticketek, Ticketmaster, Tixel, NSW Government and Scamwatch information in December 2026. This is general information, not legal advice.</p>
<p><a class="btn" href="/on-sale.html">See what's going on sale →</a></p></div></section>""", "on-sale.html",
     f'<script type="application/ld+json">{json.dumps(_sld, ensure_ascii=False)}</script>')

# How presales work in Australia: one section per kind of presale (src/presales.py), linked from every presale.
_pg = [g for g in presales.GUIDE]
_pnow = {}
for x_ in upcoming_sales:
    if x_["kind"] == "Presale":
        h_ = presales.help_for(x_["name"])
        if h_: _pnow.setdefault(h_["id"], []).append(x_)
_psecs = "".join(
    f'<h2 id="{g["id"]}">{e(g["title"])}</h2><p><b>{e(g["who"])}.</b> {e(g["how"])}</p>'
    + (f'<p><a class="btn" href="{e(g["url"])}" rel="noopener">{e(g["link"])} ↗</a></p>' if g["url"] else "")
    + (f'<p class="note">Coming up: ' + ", ".join(f'<a href="{x_["link"]}">{e(x_["artist"])}</a> ({e(sale_fmt(x_["when"]))})' for x_ in _pnow[g["id"]][:6]) + '</p>' if _pnow.get(g["id"]) else "")
    for g in _pg)
_pfaq = [("Do I need to pay to get into a presale?", "Most promoter presales (Frontier, Live Nation, Secret Sounds, TEG and others) are free to join. Bank, card and phone company presales are for their customers."),
         ("Does a presale guarantee tickets?", "No. A presale only lets you try before the general public. Tickets are limited and can sell out in the presale."),
         ("When should I sign up?", "As soon as a tour is announced. Some presale sign-ups close before the presale starts, and the code or link is often emailed the day before."),
         ("What else should I do before the day?", "Make an account with the ticket seller (Ticketek, Ticketmaster, Oztix, Moshtix and so on) and sign in before the sale starts. Only buy from the official seller linked from the tour.")]
_pld = {"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [{"@type": "Question", "name": q_, "acceptedAnswer": {"@type": "Answer", "text": a_}} for q_, a_ in _pfaq]}
page("presales.html", "How to get presale tickets in Australia: Frontier, Live Nation, Telstra and more | Live Louder",
     "How every common presale in Australia works and how to get in: Frontier Members, Live Nation, Secret Sounds, TEG, Telstra Plus, Mastercard, Amex, artist and venue presales.",
     f"""<section class="page-title"><div class="wrap"><h1>How to get presale tickets</h1><p>Every common presale in Australia, who can get in, and where to sign up.</p></div></section>
<section class="band"><div class="article"><p class="lead answer">Most presales need you to sign up before the day. Promoter presales like Frontier Members, Live Nation and Secret Sounds are free to join. Phone, bank and card presales are for their customers. Join the ones that suit you now, so you're ready when a tour is announced.</p>
{_psecs}
<h2>Good to know</h2>{"".join(f"<h3>{e(q_)}</h3><p>{e(a_)}</p>" for q_, a_ in _pfaq)}
<p class="note">Checked against each company's own help pages in December 2026. Presale rules change, so always check the tour's official page too.</p>
<p><a class="btn" href="/on-sale.html">See presales coming up →</a></p></div></section>""", "on-sale.html",
     f'<script type="application/ld+json">{json.dumps(_pld, ensure_ascii=False)}</script>')
page("on-sale.html", "Tickets on sale soon: presales and on-sale times in Australia | Live Louder",
     "When tickets go on sale for concerts and tours in Australia: presale and general on-sale dates and times, just-announced tours and sold-out shows.", osp, "on-sale.html",
     extra_head='<script src="/gigsui.js" defer></script>')

# ---------------------------------------------------------------- my gigs (saved on the visitor's device)
mg = """<div id="profile" class="p2">
<section class="pban" id="pHero"><button type="button" class="pcover" id="pCover" hidden><i class=ic-camera aria-hidden=true></i> Change cover</button></section>
<input type="file" accept="image/*" id="pFile" hidden>
<div class="wrap pid"><div class="pavwrap"><div class="pav" id="pAv" aria-hidden="true"><i class=ic-user aria-hidden=true></i></div><button type="button" class="pcam" id="pCam" hidden aria-label="Change profile photo"><i class=ic-camera aria-hidden=true></i></button></div>
<div class="pwho"><h1 id="pName">My gigs</h1><p class="phandle" id="pHandle"></p></div><div id="pCta" class="pbtns"></div></div>
<div class="wrap"><p class="pbio" id="pSub">Your gigs, your artists and your records, all in one place.</p><p class="pstats2" id="pStats"></p></div>
<nav class="ptabs" aria-label="My gigs sections"><div class="wrap">
<a href="#overview" data-tab="overview">Activity</a><a href="#gigs" data-tab="gigs">Gigs</a><a href="#seen" data-tab="seen">Seen live</a>
<a href="#records" data-tab="records">Records</a><a href="#artists" data-tab="artists">Following</a><a href="#friends" data-tab="friends">Friends</a></div></nav>
<section class="band pbody"><div class="wrap" id="pBody"><div class="skfeed" aria-label="Loading"><div><span class="sk skc"></span><div><span class="sk skw4"></span><span class="sk skw7"></span></div></div><div><span class="sk skc"></span><div><span class="sk skw4"></span><span class="sk skw7"></span></div></div><div><span class="sk skc"></span><div><span class="sk skw4"></span><span class="sk skw7"></span></div></div></div></div></section>
<dialog id="recDlg" aria-label="Record details"><form method="dialog" class="sclose"><button aria-label="Close">×</button></form><div id="recBody"></div></dialog>
</div>
<script src="/profile.js" defer></script>"""
page("my-gigs.html", "My gigs | Live Louder", "Your saved gigs, followed artists and record collection on Live Louder.", mg)

# ---------------------------------------------------------------- messages (between friends who follow each other, filled in by messages.js)
msgp = """<div id="msgs" class="msgs"><div class="wrap msgwrap">
<aside class="mlist" id="mList" aria-label="Your conversations"><div class="skfeed" aria-label="Loading"><div><span class="sk skc"></span><div><span class="sk skw4"></span><span class="sk skw7"></span></div></div><div><span class="sk skc"></span><div><span class="sk skw4"></span><span class="sk skw7"></span></div></div><div><span class="sk skc"></span><div><span class="sk skw4"></span><span class="sk skw7"></span></div></div></div></aside>
<section class="mthread" id="mThread" aria-label="Conversation"></section></div></div>
<script src="/messages.js" defer></script>"""
page("messages.html", "Messages | Live Louder", "Chat with your friends on Live Louder.", msgp, extra_head='<meta name="robots" content="noindex">')

# ---------------------------------------------------------------- shared profiles (/u/<username>, filled in by people.js)
pub = """<div id="pub" class="p2">
<section class="pban" id="uHero"></section>
<div class="wrap pid"><div class="pavwrap"><div class="pav" id="uAv" aria-hidden="true"><i class=ic-user aria-hidden=true></i></div></div>
<div class="pwho"><h1 id="uName"><span class="sk skname" aria-label="Loading"></span></h1><p class="phandle" id="uHandle"></p></div><div id="uCta" class="pbtns"></div></div>
<div class="wrap"><p class="pbio" id="uSub"></p><p class="pstats2" id="uStats"></p></div>
<nav class="ptabs" aria-label="Profile sections"><div class="wrap" id="uTabs"></div></nav>
<section class="band pbody"><div class="wrap" id="uBody"><div class="skfeed" aria-label="Loading"><div><span class="sk skc"></span><div><span class="sk skw4"></span><span class="sk skw7"></span></div></div><div><span class="sk skc"></span><div><span class="sk skw4"></span><span class="sk skw7"></span></div></div><div><span class="sk skc"></span><div><span class="sk skw4"></span><span class="sk skw7"></span></div></div></div></div></section>
</div>
<script src="/people.js" defer></script>"""
page("u/index.html", "A Live Louder profile | Live Louder", "Gigs they're going to and their record collection, on Live Louder.", pub,
     extra_head='<meta name="robots" content="noindex">')
(OUT / "data").mkdir(exist_ok=True)
(OUT / "data" / "artists.json").write_text(json.dumps({a["slug"]: [a["name"], a.get("photo", ""), a["gb"],
    a["shows"][0]["date"] if a["shows"] else "", a["shows"][0]["city"] if a["shows"] else "", len(a["shows"])] for a in artists.values()}, separators=(",", ":")))
# Heathen Records stock (records in stock right now), for "in stock at Heathen" on wantlists, record pages,
# gig pages and the daily wantlist email. Read from the shop's public product list at build time.
def heathen_stock():
    # Needed by the site, so it still runs after the 5-minute lookup cap (LL_CAPPED); skipped only in local offline builds.
    if os.environ.get("NO_GEOCODE") and not os.environ.get("LL_CAPPED"):
        return None
    import urllib.request
    out = []
    try:
        for pg in range(1, 41):
            req = urllib.request.Request(f"https://heathenrecords.com.au/products.json?limit=250&page={pg}", headers={"User-Agent": "LiveLouder/1.0 (+https://livelouder.com.au)"})
            ps = json.loads(urllib.request.urlopen(req, timeout=25).read()).get("products") or []
            if not ps:
                break
            for x in ps:
                _hp = re.split(r"\s+[–-]\s+", x.get("title", ""), 1)
                if len(_hp) == 2 and re.search(r'LP|EP|Vinyl|Single|Box|7"|10"|12"', x.get("product_type", "") or "", re.I):
                    HEATHEN_ALL[_hp[0].strip()] = HEATHEN_ALL.get(_hp[0].strip(), 0) + 1   # whole catalogue, for followable artists
                if not any(v.get("available") for v in x.get("variants") or []):
                    continue
                if not re.search(r'LP|EP|Vinyl|Single|Box|7"|10"|12"', x.get("product_type", "") or "", re.I):
                    continue   # records only (no shirts, sleeves or gift cards)
                parts = re.split(r"\s+[–-]\s+", x.get("title", ""), 1)
                if len(parts) < 2:
                    continue
                alb = re.sub(r"\s*\([^)]*\)\s*$", "", parts[1]).strip()
                img = ((x.get("images") or [{}])[0] or {}).get("src", "")
                if img:
                    img += ("&" if "?" in img else "?") + "width=300"
                out.append([parts[0].strip(), alb, x.get("handle", ""), img, x.get("product_type", ""), parts[1].strip()])
    except Exception as ex:
        print("heathen stock: failed", ex)
        return out or None
    print(f"heathen stock: {len(out)} records in stock")
    return out
HEATHEN_ALL = {}
_hs = heathen_stock()
if _hs is not None:
    (OUT / "data" / "heathen.json").write_text(json.dumps(_hs, ensure_ascii=False, separators=(",", ":")))
# Artists people can follow before they have dates: see src/followable.py.
# Like Heathen stock, this makes thousands of pages (some already in Google), so it must run after the 9-minute
# lookup cap too (Dec 2026: it was skipped and the pages vanished). Past the cap it works from what's saved, with a
# few Discogs searches (Deezer lookups stop by themselves past the cap and resume next build).
if not os.environ.get("NO_GEOCODE") or os.environ.get("LL_CAPPED"):
    _hist = [x_["a"] for x_ in _arch.values()] + [n_ for f_ in fests for n_ in f_.get("headliners", []) + f_.get("lineup", [])] + [t_["artist"] for t_ in tours]
    FOLLOW_ROWS, _fdz = followable.build(ROOT, OUT, artists, slug, SORTER, feed.deezer_lookup, HEATHEN_ALL, _hist,
                                         discogs_budget=(0 if os.environ.get("LL_QUICK") else 40) if os.environ.get("LL_CAPPED") else None,
                                         deezer_budget=(1 if os.environ.get("LL_QUICK") else 250) if os.environ.get("LL_CAPPED") else 1000)
else:   # offline test builds: data/followable_test.json (not in git) stands in for the real list
    _ft = ROOT / "data" / "followable_test.json"
    FOLLOW_ROWS, _fdz = (json.loads(_ft.read_text()) if _ft.exists() else []), dz
    (OUT / "data").mkdir(parents=True, exist_ok=True)
    (OUT / "data" / "followable.json").write_text(json.dumps(FOLLOW_ROWS, ensure_ascii=False, separators=(",", ":")))
if DZ_WRONG:   # a wrong Deezer match never becomes a follow page with someone else's photo and fans
    FOLLOW_ROWS = [r_ for r_ in FOLLOW_ROWS if slug(r_[0]) not in DZ_WRONG]
    (OUT / "data" / "followable.json").write_text(json.dumps(FOLLOW_ROWS, ensure_ascii=False, separators=(",", ":")))

# ---------------------------------------------------------------- artists with no dates yet
# Every followable artist gets a page: Follow, email alerts, their top tracks, their records at Heathen,
# their albums, and what they've done on Live Louder before. Google only gets the pages with real substance
# (records at Heathen or a past Live Louder gig, plus music to hear), released in daily batches
# (data/quiet_indexed.json, kept between builds) so the site doesn't suddenly grow by thousands of pages.
QUIET_MAX, QUIET_BATCH = 15000, 150
_qrows = [r_ for r_ in FOLLOW_ROWS if r_[1] not in artists][:QUIET_MAX]
_qalb = followable.deezer_albums([(_fdz.get(r_[0]) or {}).get("id") for r_ in _qrows], ROOT,
                                 budget=(0 if os.environ.get("LL_QUICK") else 150) if os.environ.get("LL_CAPPED") else 0 if os.environ.get("NO_GEOCODE") else 600)
_qnorm = lambda n_: re.sub(r"[^a-z0-9]", "", re.sub(r"^the\s+", "", n_.lower()).replace("&", "and"))
_qstock = {}
for x_ in (_hs or []):
    _qstock.setdefault(_qnorm(x_[0]), []).append(x_)
_qpast = {}
for x_ in _arch.values():
    if x_["d"] < TODAY_S:
        _qpast.setdefault(slug(x_["a"]), []).append(x_)
_qfest = {}
for f_ in fests:
    for n_ in f_.get("headliners", []) + f_.get("lineup", []):
        _qfest.setdefault(slug(n_), []).append(f_)
_qi_p = ROOT / "data" / "quiet_indexed.json"
try: _qindexed = set(json.loads(_qi_p.read_text()))
except Exception: _qindexed = set()
QUIET_URLS, QUIET_ART, _q_new, _q_strong = [], {}, 0, 0
for name_, k_, fans_, src_ in _qrows:
    hit_ = _fdz.get(name_) or {}
    pic_ = hit_.get("picture", "")
    photo_ = _dz_photo(pic_)
    albums_ = [x for x in ((_qalb.get(str(hit_.get("id"))) or {}).get("a") or []) if hit_.get("id")
               and not re.search(r"(?i)a ?cappella|instrumental|karaoke|commentary|remix|\blive\b|interview|sped up|slowed", x[0])]
    albums_ = (sorted(albums_, key=lambda x: x[3] != "album")[:12])   # albums first, then EPs and singles
    stock_, _seen_t = [], set()
    for x_ in _qstock.get(_qnorm(name_), []):
        if x_[1].lower() not in _seen_t and len(stock_) < 12:
            _seen_t.add(x_[1].lower()); stock_.append(x_)
    past_ = sorted(_qpast.get(k_, []), key=lambda x: x["d"], reverse=True)[:8]
    fest_ = _qfest.get(k_, [])[:4]
    a_ = {"name": name_, "slug": k_, "photo": photo_, "gb": ""}
    parts_ = []
    if fest_:
        parts_.append('<h2>On festival line-ups</h2><ul class="tips">' + "".join(
            f'<li><a href="/festivals/{f["slug"]}.html">{e(f["name"])}</a>, {e(f["when"])}</li>' for f in fest_) + "</ul>")
    if past_:
        parts_.append(f'<h2>{e(name_)} on Live Louder before</h2><ul class="tips">' + "".join(
            f'<li>{fmt(x["d"])}: <a href="/venues/{x["vs"]}.html">{e(x["v"])}</a>, {e(x["sub"] if x["sub"] and x["sub"] != x["c"] else x["c"])}</li>' for x in past_) + "</ul>")
    if stock_:
        parts_.append(f'<h2>{e(name_)} on vinyl</h2><p class="note">In stock now at <a href="https://heathenrecords.com.au" rel="noopener">Heathen Records</a>.</p><div class="recs">' + "".join(
            f'<div class="rec">' + (f'<img src="{e(x[3])}" alt="{e(x[1])} cover" loading="lazy" width="150" height="150">' if x[3] else '<span class="rec-blank"></span>') +
            f'<strong>{e(x[1])}</strong><span class="meta">{e(x[4])}</span>'
            f'<a href="https://heathenrecords.com.au/products/{e(x[2])}?utm_source=livelouder&amp;utm_medium=artist&amp;utm_campaign=no-dates" rel="noopener">Get it ↗</a></div>' for x in stock_) + "</div>")
    if albums_:
        parts_.append(f'<h2>Albums</h2><div class="recs">' + "".join(
            f'<div class="rec">' + (f'<img src="{e(x[1])}" alt="{e(x[0])} cover" loading="lazy" width="150" height="150">' if x[1] else '<span class="rec-blank"></span>') +
            f'<strong>{e(x[0])}</strong><span class="meta">{e(x[2])}{" · " + e(x[3].upper() if x[3] == "ep" else x[3].title()) if x[3] and x[3] != "album" else ""}</span>'
            f'<a href="{HEATHEN}{quote_plus(name_ + " " + x[0])}" rel="noopener">Find on vinyl ↗</a></div>' for x in albums_) + "</div>"
            '<p class="note">Album information from Deezer.</p>')
    q_ = quote_plus(name_)
    player_ = (f'<iframe title="{e(name_)} top tracks" src="https://widget.deezer.com/widget/auto/artist/{hit_["id"]}/top_tracks" width="100%" height="300" '
               f'frameborder="0" allow="encrypted-media; clipboard-write" loading="lazy"></iframe>') if hit_.get("id") else ""
    listen_ = (f'<div class="card listen"><h3>Have a listen</h3>{player_}<div class="lrow"><a href="https://open.spotify.com/search/{quote(name_)}" rel="noopener">Spotify ↗</a>'
               f'<a href="https://music.apple.com/au/search?term={q_}" rel="noopener">Apple Music ↗</a><a href="https://www.youtube.com/results?search_query={q_}" rel="noopener">YouTube ↗</a></div></div>')
    form_ = (f'<form class="card follow" name="follow" method="POST" action="/thanks.html" data-netlify="true" netlify-honeypot="bot-field">'
             f'<h3>Hear first when {e(name_)} tour</h3><p>We\'ll email you when {e(name_)} announce Australian dates, and when presales and tickets go on sale.</p>'
             f'<input type="hidden" name="form-name" value="follow"><input type="hidden" name="artist" value="{e(name_)}">'
             f'<p hidden><label>Leave this empty <input name="bot-field"></label></p>'
             f'<input type="email" name="email" required placeholder="Your email" aria-label="Email address"><button class="btn">Email me</button></form>')
    _ph = re.sub(r"/1000x1000-", "/500x500-", photo_)
    _hs2 = (f' hasph" style="--u:url(&quot;{e(_ph)}&quot;)"><span class="abg" aria-hidden="true"></span>' if _ph else f'" style="--h:{hue(name_)}">')
    lead_ = (f'There are no Australian dates for {e(name_)} on Live Louder right now. '
             f'Follow them and we\'ll tell you as soon as they announce a tour, with presale and on-sale times.')
    body_ = (f'<section class="page-title artist{_hs2}<div class="wrap ahead"><div><h1>{e(name_)}</h1><p>No Australian dates yet</p>'
             f'<button class="saveartist" id="follow" type="button" data-artist="{e(k_)}" data-name="{e(name_)}" aria-pressed="false"><span aria-hidden="true"><i class=ic-heart aria-hidden=true></i></span> Follow</button><button class="llshare" type="button" data-share aria-label="Share"><i class=ic-share aria-hidden=true></i></button></div>{art(a_, "art hart")}</div></section>'
             f'<section class="band"><div class="wrap split"><div><p class="lead answer">{lead_}</p>{"".join(parts_)}'
             f'<p class="note"><a href="/tours.html">See who is touring Australia now →</a></p></div>'
             f'<aside class="side">{listen_}{form_}</aside></div></section>')
    strong_ = bool(stock_ or past_ or fest_) and bool(player_ or albums_)
    _q_strong += strong_
    if strong_ and k_ not in _qindexed and _q_new < QUIET_BATCH:
        _qindexed.add(k_); _q_new += 1
    idx_ = strong_ and k_ in _qindexed
    ld_ = {"@context": "https://schema.org", "@type": "MusicGroup", "name": name_, "url": f"{SITE}/artists/{k_}"}
    if photo_: ld_["image"] = photo_
    extra_ = f'<script type="application/ld+json">{json.dumps(ld_, ensure_ascii=False)}</script>' + ("" if idx_ else '<meta name="robots" content="noindex,follow">')
    extra_ += f'<meta name="ll-taste" content="a={k_}">'
    page(f"artists/{k_}.html", f"{name_} Australian tour: news & presale alerts | Live Louder",
         f"No Australian dates for {name_} yet. Follow for tour and presale alerts" + (f", and get {name_} on vinyl." if stock_ else ", and have a listen."),
         body_, "tours.html", extra_, photo_)
    if idx_: QUIET_URLS.append(f"artists/{k_}.html")
    QUIET_ART[k_] = [name_, photo_, "", "", "", 0]
_qi_p.write_text(json.dumps(sorted(_qindexed)))
print(f"no-dates artist pages: {len(_qrows)} made, {_q_strong} strong enough for Google, {len(QUIET_URLS)} released to Google ({_q_new} new today)")
if QUIET_ART:   # so My gigs and profiles can show pictures and link to these pages too
    _aj = json.loads((OUT / "data" / "artists.json").read_text())
    _aj.update({k_: v_ for k_, v_ in QUIET_ART.items() if k_ not in _aj})
    (OUT / "data" / "artists.json").write_text(json.dumps(_aj, separators=(",", ":")))
(OUT / "data" / "releases.json").write_text(json.dumps([i for i in rels["items"] if i[0] == "2027" or i[0] >= TODAY_S], separators=(",", ":")))
# Pictures for the reminder emails: the artist's best photo and up to 4 records, for artists playing in the next 10 days.
_soon = (TODAY + dt.timedelta(days=10)).date().isoformat()
_art = {}
for a_ in artists.values():
    if not any(TODAY_S <= x["date"] <= _soon for x in a_.get("shows", [])):
        continue
    recs_ = [[r["title"], r.get("year", ""), r["thumb"]] for r in ((a_.get("discogs") or {}).get("records") or [])[:4] if r.get("thumb")]
    img_ = big_img(a_) or a_.get("photo", "")
    if img_ or recs_:
        _art[a_["slug"]] = {"img": img_, "wide": bool(big_img(a_)), "sq": a_.get("photo", ""), "recs": recs_}
(OUT / "data" / "email-art.json").write_text(json.dumps(_art, separators=(",", ":")))

# ---------------------------------------------------------------- submit a gig
metro_opts = "".join(f"<option>{e(m[0])}</option>" for m in feed.METROS)
state_opts = "".join(f"<option>{x}</option>" for x in ("NSW", "VIC", "QLD", "WA", "SA", "TAS", "ACT", "NT"))
genre_opts = "".join(f"<option>{e(g)}</option>" for g, _ in GENRES)
_vlist = "".join(f'<option value="{e(v["name"])}">{e(v["suburb"] or v["city"])}</option>' for v in sorted(venues.values(), key=lambda v: -len(v["shows"])))
sg = f"""<section class="page-title"><div class="wrap"><h1>Submit a gig</h1><p>Playing a show, running a venue or putting on a night? Add it to the Live Louder gig guide. It's free.</p></div></section>
<section class="band"><div class="wrap split"><form class="gigform" name="gig" method="POST" action="/gig-thanks.html" data-netlify="true" netlify-honeypot="bot-field">
<input type="hidden" name="form-name" value="gig"><p hidden><label>Leave this empty <input name="bot-field"></label></p>
<fieldset><legend>The show</legend>
<label>Artist or band <input name="artist" required maxlength="80" autocomplete="off"></label>
<label>Support acts <small>(optional)</small> <input name="support" maxlength="160"></label>
<div class="two"><label>Date <input type="date" name="date" required min="{TODAY_S}"></label><label>Start time <small>(optional)</small> <input type="time" name="time"></label></div>
<label>Genre <select name="genre"><option value="">Pick one</option>{genre_opts}</select></label></fieldset>
<fieldset><legend>Where</legend>
<label>Venue <input name="venue" required maxlength="100" list="gvenues" autocomplete="off"></label><datalist id="gvenues">{_vlist}</datalist>
<label>City <select name="city" id="gcity" required><option value="">Pick a city</option>{metro_opts}<option value="other">Somewhere else</option></select></label>
<div class="two" id="gother" hidden><label>Town or suburb <input name="town" maxlength="60"></label><label>State <select name="state"><option value="">State</option>{state_opts}</select></label></div></fieldset>
<fieldset><legend>Tickets</legend>
<label>Ticket or event link <input type="url" name="ticket_url" required placeholder="https://" maxlength="300"></label>
<p class="note" style="margin-top:4px">Use the link from your ticketing site: Oztix, Moshtix, Ticketmaster, Ticketek, Humanitix, Eventbrite, TryBooking, DICE and the like. That's how we know the gig is real. Free gig? A free ticket page on Humanitix, Eventbrite or TryBooking works too.</p></fieldset>
<fieldset><legend>About you</legend>
<label>You are <select name="role"><option>In the band</option><option>From the venue</option><option>The promoter</option><option>A fan</option></select></label>
<label>Your email <input type="email" name="email" required autocomplete="email"></label>
<p class="note" style="margin-top:4px">Only used if we need to check something. It's never shown on the site and we won't add you to any lists.</p>
<label>Anything else? <small>(optional)</small> <textarea name="notes" rows="3" maxlength="600"></textarea></label></fieldset>
<button class="btn">Add my gig</button></form>
<aside class="side"><div class="sgprev"><p class="sglab">How it'll look</p><div class="gcard sgcard" id="sgcard"><span class="gcpic poster ps ps-grit pl-s" style="--h:350" id="sgpic"><span class="pn" id="sgpn">Your band</span><span class="plive">Live</span></span>
<span class="gcd"><b id="sgd">–</b><small id="sgm"></small></span><span class="gcin"><strong id="sga">Your band</strong><span id="sgw">Venue, city</span></span></div>
<p class="note">We'll swap in a photo of the artist if we can find one.</p></div>
<div class="card"><h3>What happens next</h3><ol class="steps"><li>We check the ticket link overnight.</li><li>It goes live with the next morning's update, usually by 7am.</li><li>It shows up in the gig guide, on the venue page and on the city or town page.</li><li>Anyone following the artist gets an email about it.</li></ol></div>
<div class="card"><h3>Run a venue?</h3><p>Email us your whole gig calendar and we'll put it in for you.</p><a class="btn ghost" href="/for-venues.html">How it works</a></div>
<div class="card"><h3>Got a whole tour?</h3><p>Send each date separately. It only takes a minute each, and every show gets its own spot in the right city.</p></div>
{venue_form(title="Run a venue? Add it once", intro="Tell us your venue and where you list your gigs (website, Oztix, Humanitix, Moshtix). We'll check it regularly and add every show automatically, so you don't have to send each one.")}</aside></div></section>"""
page("submit-a-gig.html", "Submit a gig: add your show to the gig guide | Live Louder",
     "Add your gig to the Live Louder gig guide for free. Bands, venues and promoters across Australia.", sg, "gigs/index.html",
     extra_head='<script src="/gigsui.js" defer></script>')
page("gig-thanks.html", "Thanks for your gig | Live Louder", "Thanks for sending in your gig.",
     '<section class="page-title"><div class="wrap"><h1>Got it, thanks</h1><p>We\'ll check your gig overnight and it should be in the gig guide by 7am tomorrow. Got another date? <a style="color:#fff" href="/submit-a-gig.html">Add another gig</a>.</p></div></section>')

# ---------------------------------------------------------------- for venues: email us your gigs (Jan 2027)
# Linked from Submit a gig, Venues and Contact only: a menu or footer link would change every page at once (see ROLLOUT_PHASE).
# How the emails are handled: tasks/email/gig_emails.md.
_vmail = ("mailto:hello@livelouder.com.au?subject=" + quote("Gigs at [your venue]") + "&body=" + quote(
    "Venue:\r\nTown and state:\r\n\r\nDate:\r\nArtist and supports:\r\nStart time:\r\nTicket link and price, or free entry:\r\n\r\n(Copy the last four lines for each gig, or just attach your calendar.)"))
fv = f"""<section class="page-title"><div class="wrap"><h1>Run a venue? Email us your gigs</h1><p>Send us your gig calendar and we'll list your live music. It's free.</p></div></section>
<section class="band"><div class="wrap split"><div class="article">
<p class="lead answer">Email your gigs to <a href="{e(_vmail)}">hello@livelouder.com.au</a>. Send them in whatever form you already have: a list typed in the email, a spreadsheet or a PDF. There's nothing to fill in and no account to make.</p>
<p><a class="btn" style="text-decoration:none" href="{e(_vmail)}">Email us your gigs</a></p>
<h2>What to put in it</h2><ul class="tips"><li>Your venue's name and town</li><li>The band or artist, and any supports</li><li>The date and start time</li><li>The ticket link and price, or "free entry"</li></ul>
<p>If your calendar is a poster, please type the dates in the email as well, so we don't misread anything.</p>
<h2>Send it once a month, or whenever it changes</h2><p>If you already email a gig guide to your regulars, you can add hello@livelouder.com.au to that list. If a gig moves, sells out or is cancelled, email the same address and we'll fix the listing.</p>
<h2>Pictures</h2><p>Band photos are welcome. Only send ones the band or photographer is happy for us to use, and tell us who to credit.</p>
<h2>What we list</h2><p>Live music of every size, from a solo act in the front bar to a sold-out band room. Please leave out trivia, comedy and bingo nights.</p></div>
<aside class="side"><div class="card"><h3>What happens next</h3><ol class="steps"><li>We read new emails every day and check the details.</li><li>Your gigs go into the gig guide, and onto your venue's page and your town's page.</li><li>The ticket button goes to your own ticket link.</li></ol></div>
<div class="card"><h3>Just one gig?</h3><p>You can use the form instead.</p><a class="btn ghost" href="/submit-a-gig.html">Submit a gig</a></div>
<div class="card"><h3>Already listed?</h3><p>Find your venue on the <a href="/venues/index.html">venues page</a>. If something's wrong, or you'd rather not be listed, email us and we'll sort it out.</p></div></aside></div></section>"""
page("for-venues.html", "For venues: email us your gigs | Live Louder",
     "Run a live music venue? Email your gig calendar to Live Louder in any format and we'll list your gigs for free.", fv, "gigs/index.html")

# ---------------------------------------------------------------- genres
def genre_tiles(gs):
    return '<div class="gtiles">' + "".join(
        f'<a class="gtile" href="/genres/{slug(g)}.html" style="--h:{GENRE_HUE.get(g, 0)}"><strong>{e(g)}</strong><span>{genre_count[g]} {"artist" if genre_count[g] == 1 else "artists"} touring</span></a>' for g in gs) + "</div>"
# Genre index: big poster tiles (the same poster style as artists without a photo), with a few artist faces,
# gig counts and the top acts. Busiest genres first; the first two are wide.
def _gtile(g, i):
    ga_ = sorted([a for a in artists.values() if a["gb"] == g and a["shows"]], key=lambda a: -len(a["shows"]))
    n_g = sum(len(a["shows"]) for a in ga_)
    faces = "".join(f'<img src="{e(small_photo(a["photo"], "120x120"))}" alt="" loading="lazy">' for a in [a for a in ga_ if a.get("photo")][:4])
    top = ", ".join(e(a["name"]) for a in ga_[:3])
    return (f'<a class="gpt{" gpw" if i < 2 else ""}" href="/genres/{slug(g)}.html">{poster(g, "", "gpp", "span").replace(" ps-" + poster_style(g), " ps-" + ("grit", "neon", "paper", "pop")[i % 4])}'
            f'<span class="gpb"><span class="gpf">{faces}</span><strong>{e(g)}</strong><span>{n_g:,} {"gig" if n_g == 1 else "gigs"} · {len(ga_)} {"artist" if len(ga_) == 1 else "artists"}</span>'
            f'{f"<small>{top}</small>" if top else ""}</span></a>')
_gsorted = sorted(GENRE_LIST, key=lambda g: -genre_count[g])
gi = (f'<section class="page-title"><div class="wrap"><h1>Browse by genre</h1><p>Find the tours and gigs that are your kind of thing.</p></div></section>'
      f'<section class="band tband"><div class="wrap"><div class="gptiles">{"".join(_gtile(g, i) for i, g in enumerate(_gsorted) if genre_count[g])}</div>'
      f'<p class="note">Genres are a rough guide. Plenty of artists fit more than one.</p></div></section>')
page("genres/index.html", "Gigs by genre: rock, indie, pop, metal and more | Live Louder",
     "Browse Australian tours and gigs by genre: rock, indie, pop, metal, hip hop, electronic, country and more.", gi, "genres/index.html")
for g in GENRE_LIST:
    ga_list = sorted([a for a in artists.values() if a["gb"] == g and a["shows"]], key=lambda a: a["shows"][0]["date"])
    gshows = sorted([s for a in ga_list for s in a["shows"]], key=lambda s: (s["date"], s["time"]))
    # Same tour card as the Tours page (tcard), so a tour looks and reads the same everywhere
    tcards = "".join(tcard({"s": a["slug"], "n": a["name"], "t": (a["tour"] or {}).get("tour", "") or "Australian tour", "g": a.get("gb", ""),
                            "p": small_photo(a.get("photo", "")), "so": 1 if (a["tour"] or {}).get("soldout") else 0,
                            "d": [[s_["date"], s_["city"], s_["venue"], ""] for s_ in a["shows"]]}) for a in ga_list[:24])
    others = [x for x in GENRE_LIST if x != g]
    body = (f'<section class="page-title"><div class="wrap"><h1>{e(g)} gigs</h1><p>{len(gshows):,} {"gig" if len(gshows) == 1 else "gigs"} · {len(ga_list)} {"artist" if len(ga_list) == 1 else "artists"} touring</p></div></section>'
            f'<section class="band"><div class="wrap"><h2>Who\'s touring</h2><div class="tgrid">{tcards}</div>'
            f'<h2 style="margin-top:40px">Coming up: {e(glow(g))} gigs</h2>{gig_list(*_g1(gshows))}'
            + (f'<p><a class="btn" href="/gigs/index.html?genre={slug(g)}">See every {e(glow(g))} gig in the gig guide →</a></p>' if len(gshows) > 100 else "") +
            f'<h2 style="margin-top:40px;font-size:26px">Other genres</h2><nav class="chips small">' + "".join(f'<a href="/genres/{slug(x)}.html">{e(x)}</a>' for x in others) + "</nav></div></section>")
    page(f"genres/{slug(g)}.html", f"{g} gigs and tours in Australia | Live Louder",
         f"Upcoming {glow(g)} gigs and tours in Australia: dates, venues and tickets, updated daily.", body, "genres/index.html")

# ---------------------------------------------------------------- stories
_st = sorted(stories, key=lambda s: s["date"], reverse=True)
si = ('<section class="page-title"><div class="wrap"><h1>Stories</h1><p>Albums, artists and the shows worth catching.</p></div></section><section class="band"><div class="wrap">'
      + (f'<div class="newsgrid">{story_ncard(_st[0], True)}<div class="nlist">{"".join(story_ncard(s) for s in _st[1:5])}</div></div>' if _st else "")
      + f'<div class="grid ngrid">{"".join(story_ncard(s, True) for s in _st[5:])}</div></div></section>')
page("stories/index.html", "Music stories | Live Louder", "Album guides, artist primers and stories from Australian music.", si, "stories/index.html")
for s in stories:
    a = artists.get(slug(s.get("artist", "")))
    link = f'<p class="note"><a href="/artists/{a["slug"]}.html">{e(a["name"])} tour dates →</a></p>' if a and a["shows"] else ""
    vinyl = HEATHEN + quote_plus(s.get("artist", ""))
    body = f"""<section class="page-title ptlong"><div class="wrap"><span class="ntag">{e(s.get("kind") or "Story")}</span><h1>{e(s['title'])}</h1><p>{e(s['dek'])}</p>
<p class="byline">{fmt(s['date'], False)} · <button class="linkshare" type="button" data-share><i class=ic-share aria-hidden=true></i> Share</button></p></div></section>
<section class="band"><article class="article">{s['body']}{link}
<p class="note"><a href="{vinyl}" rel="noopener">Find {e(s.get('artist', ''))} on vinyl at Heathen Records ↗</a></p></article></section>"""
    page(f"stories/{s['slug']}.html", f"{s['title']} | Live Louder", s["dek"], body, "stories/index.html", "", (a or {}).get("photo", ""))

for s in held_stories:
    body = f"""<section class="band"><article class="article"><p class="note" style="background:#fff3cd;color:#5a4500;padding:10px 14px;border-radius:6px"><b>Draft preview.</b> This story goes live on {fmt(s['publish_on'], False)}. Only people with this link can see it.</p>
<h1>{e(s['title'])}</h1><p class="dek">{e(s['dek'])}</p>{s['body']}</article></section>"""
    page(f"stories/{s['slug']}.html", f"{s['title']} | Live Louder", s["dek"], body, "stories/index.html", '<meta name="robots" content="noindex,nofollow">')

scene_urls = SC.render()

# ---------------------------------------------------------------- privacy
pv = """<section class="page-title"><div class="wrap"><h1>Privacy</h1><p>What we keep, why, and how to get rid of it.</p></div></section>
<section class="band"><div class="article">
<p>Live Louder is a business name of Heathen Records Pty Ltd (ABN 29 676 507 074), run by Mick Wells in the Blue Mountains, NSW. This page explains what we collect when you use the site and what we do with it. The short version: we keep as little as we can, we never sell it, and you can delete it any time.</p>
<h2>If you just browse</h2>
<p>You don't need an account to use Live Louder. If you save gigs or follow artists without signing in, that list is kept in your own browser on your device. It isn't sent to us.</p>
<p>To put the gigs you're most likely to want first, your browser also keeps a simple note of the artists, venues and genres you look at on Live Louder, along with the artists you follow and gigs you save. That note stays in your browser and isn't sent to us. It fades over time, and clearing your browser's site data for Live Louder deletes it.</p>
<p>Like every website, our host (Netlify) keeps standard server logs, such as IP addresses and the pages requested, to keep the site running and secure.</p>
<h2>Site statistics</h2>
<p>We use Google Analytics to understand how people use Live Louder: which pages get visited, roughly where visitors are (country and city), what device they use, how they found us, and actions like clicking through to buy tickets or saving a gig. Google Analytics uses cookies to do this. We use it only to make the site better, we don't use it to identify you, and we never sell it. You can opt out with Google's <a href="https://tools.google.com/dlpage/gaoptout" rel="noopener">opt-out browser add-on</a>, or by blocking cookies in your browser.</p>
<h2>If you create an account</h2>
<p>When you sign in (with an email link or with Google) we keep:</p>
<ul><li>your email address, and your name if you sign in with Google</li><li>the gigs you save, whether you're going, and the artists you follow</li><li>the records in your collection and wantlist</li><li>your username, the name you choose to show, and the profile and cover photos you upload, if you add them</li><li>the people you follow and who follows you, and anyone you've blocked</li><li>messages you send and receive</li><li>your Discogs username, if you link it</li><li>your email settings (gig reminders, presale alerts)</li></ul>
<p>We use these only to run your account: showing your gigs on every device and sending the reminder emails you've switched on. Accounts are stored with Supabase in their Sydney data centre.</p>
<p>If you import from Discogs, we copy your public collection and wantlist into your Live Louder collection. You can remove records any time.</p><h2>Sharing your profile</h2><p>New accounts get a shared profile, so friends can find and follow you. You can make yours private any time: untick "Share my profile" in My gigs, Settings. (Accounts made before 27 November 2026 stay private unless the person switches sharing on.) When sharing is on, anyone with your link (livelouder.com.au/u/your-username) and people who follow you can see your name, username, bio, photos, posts and replies, the gigs you've saved and are going to and have been to, and your record collection and wantlist. Your email address is never shown. Switch sharing off and your profile goes private straight away. Photos you upload are checked automatically by Google's SafeSearch service to keep the site friendly. They're stored at a web address that isn't listed anywhere, and are deleted when you remove them or delete your account. Anyone signed in can report a photo, and reported photos are hidden until we've looked at them.</p><h2>Posts and replies</h2><p>Posts are short updates you write on your profile. If your profile is shared, anyone who can see your profile can see your posts, and people who follow you see them in their feed; if it's private, only you can see them. Friends can like a post and reply. You can delete your own posts and replies, and any reply on your own post, at any time. A small list of hateful words can't be posted. Anyone signed in can report a post or reply: it's hidden straight away until we've looked at it, and we may remove it or stop an account posting. Posts and replies are deleted when you delete your account.</p>
<h2>Messages</h2>
<p>You can send private messages to friends when you both follow each other. Messages are only shown to you and the person you're talking to. We don't read them, except when one is reported to us: then we see the reported message and that person's recent messages to the reporter, so we can decide whether to stop them messaging. Anyone can block someone, which stops them messaging or following you. "Delete conversation" removes it for you; the other person keeps their copy. When an account is deleted, every message it sent or received is deleted too. If a message isn't read within a few minutes, we may email you to say who it's from (never what it says). You can switch these emails off in Settings.</p>
<h2>Emails</h2>
<p>Sign-in links and reminder emails are sent through Resend. If you sign up to the Live Louder Weekly newsletter or to artist alerts, your email (and the city or artists you picked) is kept by Kit, our newsletter service. Every newsletter has an unsubscribe link, and reminder emails can be switched off on the My gigs page.</p>
<h2>Gig submissions</h2>
<p>If you send in a gig, we keep the gig details to publish them, and your email in case we need to check something. Your email is never shown on the site, and we don't add you to any mailing list. Submissions are deleted after the gig has happened.</p>
<h2>Links and tracking</h2>
<p>Links to Heathen Records (Mick's record shop) include a tag so the shop can see visits came from Live Louder. We don't use advertising trackers on this site.</p>
<h2>Who we share it with</h2>
<p>Only the services that run the site: Netlify (hosting), Supabase (accounts), Resend (account emails), Kit (newsletter) and Google (if you choose to sign in with Google). We don't sell or rent your details to anyone.</p>
<h2>Deleting your data</h2>
<p>Signed in? Go to <a href="/my-gigs.html">My gigs</a> and choose "Delete my account". Your account and everything saved in it is deleted straight away. Newsletter subscribers can unsubscribe from any email. For anything else, or a copy of what we hold about you, email <a href="mailto:hello@livelouder.com.au">hello@livelouder.com.au</a>.</p>
<p class="note">Last updated 15 December 2026.</p></div></section>"""
page("privacy.html", "Privacy | Live Louder", "What Live Louder collects, why, and how to delete it.", pv)

# ---------------------------------------------------------------- terms of use
tu = """<section class="page-title"><div class="wrap"><h1>Terms of use</h1><p>The ground rules for using Live Louder.</p></div></section>
<section class="band"><div class="article">
<p>Live Louder is an independent Australian music website based in the Blue Mountains, NSW. It is a business name of Heathen Records Pty Ltd (ABN 29 676 507 074), and in these terms "we" and "us" means Heathen Records Pty Ltd trading as Live Louder. These terms apply to everyone who uses livelouder.com.au, our emails and our social accounts. By using the site, or by creating an account, you agree to them. Our <a href="/privacy.html">privacy page</a> explains what we keep about you and why.</p>
<h2>Gig, news and record information</h2>
<p>We gather gig details from venues, promoters and official ticket sellers, and we work hard to keep them right. But gigs move, sell out, change line-ups and get cancelled, and we can't promise every detail is current. Always check with the venue or the official seller before you buy a ticket or travel. Our guides, news and picks are general information, not advice.</p>
<h2>Buying tickets and records</h2>
<p>Live Louder doesn't sell tickets. When you click through to buy, you're dealing with that seller, under their terms and refund policy, and any problem with the ticket or the event is between you and them. The same goes for records you buy from other stores, including <a href="https://heathenrecords.com.au">Heathen Records</a>. Some ticket links, including links to Ticketek, are affiliate links: if you buy through them, Live Louder may earn a small commission from the seller. It doesn't change the price you pay, and it doesn't affect which gigs we list or how we show them.</p>
<h2>Your account</h2>
<ul><li>You need to be 16 or older to create an account.</li><li>Keep your sign-in email secure. You're responsible for what happens on your account.</li><li>One person per account, and no pretending to be someone else (including a band, venue or business you don't represent).</li><li>You can delete your account any time from <a href="/my-gigs.html">My gigs</a>.</li></ul>
<h2>What you post</h2>
<p>Your profile, photos, posts, replies and messages are yours. By putting them on Live Louder, you give us permission to store them, show them on the site to the people your settings allow, and resize or format them so they display properly. That permission ends when you delete them or your account. We won't use your photos or posts in our own advertising or social media without asking you first.</p>
<p>Please don't post or send anything that:</p>
<ul><li>you don't have the right to share, such as someone else's photos or artwork without their permission</li><li>is abusive, threatening, harassing, hateful or discriminatory</li><li>is sexual, violent or otherwise not suitable for a general audience</li><li>shares someone else's private details, like their address or phone number</li><li>makes false claims about a real person or business</li><li>is spam, scams, ticket scalping or unofficial resale, or advertising we haven't agreed to</li><li>breaks the law</li></ul>
<p>You're responsible for what you post. We check photos automatically and look at anything that's reported, but we don't review everything before it appears.</p>
<h2>Reporting and moderation</h2>
<p>If you see something that breaks these rules, use the report button or email us. Reported posts, replies and photos are hidden while we look at them. We may remove anything that breaks these terms, and we may stop an account from posting or messaging, or close it, if it breaks them, especially more than once.</p>
<h2>Our content</h2>
<p>The Live Louder name, logo, design, stories and news writing belong to Live Louder. You're welcome to share links to any page. Please don't copy our stories or bulk-copy the gig guide, and don't use bots or scrapers to collect content from the site. Some information belongs to the services we get it from: release data is from <a href="https://www.discogs.com/">Discogs</a>, artist photos and music previews from Deezer, and maps from OpenStreetMap. Photos in stories are credited where they're used.</p>
<h2>Copyright and corrections</h2>
<p>If you think something on Live Louder uses your work without permission, or a story about you or your business is wrong, email <a href="mailto:hello@livelouder.com.au">hello@livelouder.com.au</a> with the page address and what the problem is. If it's your work, tell us what it is and that you own it or act for the owner. We'll look at it quickly, and while we do we may take it down. Gig details are fixed as soon as we can; news stories are updated with the date of the change.</p>
<h2>Links to other websites</h2>
<p>We link to ticket sellers, venues, artists, record stores and news sources. We don't control those sites and aren't responsible for what's on them or how they handle your information.</p>
<h2>Our responsibility</h2>
<p>Live Louder is free and provided as it is. We try to keep it running and accurate, but it may sometimes be unavailable, out of date or wrong. Nothing in these terms takes away your rights under the Australian Consumer Law. As far as the law allows, we're not responsible for any loss that comes from using the site or relying on its information, such as a missed or cancelled gig, travel costs, or a ticket bought from another seller.</p>
<h2>Changes</h2>
<p>We may update these terms as the site grows. When we do, we'll change the date below, and if it's a big change we'll let account holders know. Using the site after a change means you accept the new terms.</p>
<h2>The law that applies</h2>
<p>These terms are governed by the laws of New South Wales, Australia.</p>
<h2>Contact</h2>
<p>Questions about these terms? Email <a href="mailto:hello@livelouder.com.au">hello@livelouder.com.au</a>.</p>
<p class="note">Last updated 15 December 2026.</p></div></section>"""
page("terms.html", "Terms of use | Live Louder", "The rules for using Live Louder: gig information, tickets, accounts, what you can post, copyright and corrections.", tu)

# Artists who had no dates and now do: followers get told (artist alert emails and the daily reminders).
# data/artists_seen.json (kept between builds) records, per artist, when this run of dates started and when we last saw any.
# The first build without the file just records everyone, so nobody gets a flood of old news.
_seen_p = ROOT / "data" / "artists_seen.json"
try: _seen = json.loads(_seen_p.read_text())
except Exception: _seen = None
_fresh_cut, _gap_cut = (TODAY.date() - dt.timedelta(days=3)).isoformat(), (TODAY.date() - dt.timedelta(days=30)).isoformat()
_baseline = _seen is None
_seen = _seen or {}
NEW_DATES = []
for a_ in artists.values():
    if not a_["shows"] or a_["kind"] == "event":
        continue
    first_, last_ = _seen.get(a_["slug"], ["", ""])
    if not last_ or last_ < _gap_cut:
        first_ = "0000-00-00" if _baseline else TODAY_S
    _seen[a_["slug"]] = [first_, TODAY_S]
    if first_ >= _fresh_cut and not (a_["tour"] and a_["tour"].get("added", "") >= _fresh_cut):   # new tours already alert
        NEW_DATES.append({"artist": a_["name"], "slug": a_["slug"], "added": first_, "shows": a_["shows"], "cities": a_["cities"]})
_seen = {k_: v_ for k_, v_ in _seen.items() if v_[1] >= (TODAY.date() - dt.timedelta(days=400)).isoformat()}
_seen_p.write_text(json.dumps(_seen, separators=(",", ":")))
print(f"new dates: {len(NEW_DATES)} artists with fresh dates after none" + (" (first run: recorded everyone)" if _baseline else ""))

# New gigs at each venue, for people who follow venues. data/venue_gigs_seen.json (kept between builds) records the day
# each gig was first listed. The first build without the file records everything, so nobody gets a flood of old gigs.
_vgs_p = ROOT / "data" / "venue_gigs_seen.json"
try: _vgs = json.loads(_vgs_p.read_text())
except Exception: _vgs = None
_vgs_base = _vgs is None
_vgs = _vgs or {}
NEW_AT_VENUE = {}
for s_ in shows:
    if not s_.get("venue"):
        continue
    first_ = _vgs.get(s_["id"]) or ("0000-00-00" if _vgs_base else TODAY_S)
    _vgs[s_["id"]] = first_
    if first_ >= (TODAY.date() - dt.timedelta(days=2)).isoformat():
        NEW_AT_VENUE.setdefault(venue_slug(s_), []).append(s_)
_vgs = {k_: v_ for k_, v_ in _vgs.items() if v_ >= (TODAY.date() - dt.timedelta(days=500)).isoformat() or v_ == "0000-00-00"}
_live_ids = {s_["id"] for s_ in shows}
_vgs = {k_: v_ for k_, v_ in _vgs.items() if k_ in _live_ids}
_vgs_p.write_text(json.dumps(_vgs, separators=(",", ":")))
print(f"new gigs at venues: {sum(len(x) for x in NEW_AT_VENUE.values())} at {len(NEW_AT_VENUE)} venues" + (" (first run: recorded everything)" if _vgs_base else ""))

# Data for the daily reminder emails (netlify/functions/reminders.mjs): presales and on-sales, and newly announced tours.
(OUT / "data").mkdir(parents=True, exist_ok=True)
def _pic(name):
    a_ = artists.get(slug(name)) or {}
    return a_.get("photo", "") or big_img(a_)
(OUT / "data" / "alerts-feed.json").write_text(json.dumps({
    "built": TODAY_S,
    "sales": [{"artist": x["artist"], "slug": slug(x["artist"]), "kind": x["kind"], "name": x["name"], "when": x["when"].isoformat(),
               "cities": x["cities"][:6], "url": x["url"], "img": _pic(x["artist"]),
               **({"how": (presales.help_for(x["name"]) or {}).get("how", ""), "hurl": (presales.help_for(x["name"]) or {}).get("url", "") or f"{SITE}/presales"}
                  if x["kind"] == "Presale" else {})} for x in upcoming_sales],
    "tours": [{"artist": t["artist"], "slug": slug(t["artist"]), "tour": t["tour"], "added": t.get("added", ""),
               "cities": sorted({x[1] for x in t["dates"]}), "first": t["dates"][0][0] if t["dates"] else "", "img": _pic(t["artist"])}
              for t in tours if t.get("added", "") >= (TODAY.date() - dt.timedelta(days=3)).isoformat()]
             + [{"artist": x["artist"], "slug": x["slug"], "tour": "New Australian dates", "added": x["added"], "cities": x["cities"],
                 "first": x["shows"][0]["date"], "img": _pic(x["artist"])} for x in NEW_DATES],
    "venues": [{"slug": k_, "venue": xs_[0]["venue"], "city": xs_[0]["suburb"] or xs_[0]["city"],
                "gigs": [{"id": x["id"], "a": x["artist"], "d": x["date"], "tm": x.get("time", ""), "p": gig_path(x), "img": _pic(x["artist"])}
                         for x in sorted(xs_, key=lambda y: y["date"])[:8]]} for k_, xs_ in NEW_AT_VENUE.items()]}, separators=(",", ":")))

# ---------------------------------------------------------------- about, thanks, 404, assets, sitemap
ab = """<section class="page-title"><div class="wrap"><h1>About</h1></div></section><section class="band"><div class="article">
<p>Live Louder is an independent Australian music site. We keep track of who's playing where, the big tours heading our way, the festivals worth the trip, what's coming out on vinyl, and the stories behind the records worth owning.</p>
<p>The news and gig guide update every day. Our news briefs are written by us and always link to the original report. We're based in the Blue Mountains, NSW, and we're music fans first. If you're a band, a venue or a label with a tour or release we should know about, get in touch.</p>
<h2>Who's behind it</h2>
<p>G'day, I'm Mick Wells. I run Live Louder, and I also run <a href="https://heathenrecords.com.au">Heathen Records</a>, an independent online record store in Blackheath, up in the Blue Mountains. I spend most of my days around records and the people who love them, and I wanted one place that tells you who's coming, what's worth seeing and which records to grab before the show.</p>
<p>Every week I pick one gig and one record worth your time. You'll find them on the homepage and in the Live Louder Weekly. If you've got a tour, a release or a tip I should know about, email me at <a href="mailto:hello@livelouder.com.au">hello@livelouder.com.au</a>.</p>
<p>Where we link to records, that link usually goes to Heathen Records. That's how the site pays its way.</p></div></section>"""
page("about.html", "About | Live Louder", "Live Louder is an independent Australian music site: news, gigs, tours, festivals, new vinyl and stories.", ab)

# ---- "Is this your band?": artists, managers and labels send a photo, bio and links (src/yourband.js, netlify/functions/band-*.mjs)
page("your-band.html", "Is this your band? Add your photo and bio | Live Louder",
     "Artists, managers and labels: send us a photo, a short bio and your links for your Live Louder artist page. Free.",
     """<section class="page-title"><div class="wrap"><h1>Is this your band?</h1><p>Send us a photo, a short bio and your links, and we'll put them on your Live Louder page. It's free, and we check everything before it goes up.</p></div></section>
<section class="band"><div class="wrap yb">
<div id="ybdone" class="card" hidden><h2 style="margin-top:0">Thanks, got it</h2><p>We'll check it over and email you if we have any questions. Once it's approved, it shows on your page within a day.</p><p><a class="btn ghost" href="/">Back to Live Louder</a></p></div>
<form id="ybform" class="card gigform" novalidate>
<fieldset><legend>Which act?</legend>
<label>Artist or band name<input id="ybartist" name="artist_name" autocomplete="off" required placeholder="Start typing your band's name"></label><input type="hidden" id="ybslug">
<div id="ybpick" class="ybpick"></div></fieldset>
<fieldset><legend>Photo</legend>
<label>A press or live photo of the act<input id="ybphoto" type="file" accept="image/jpeg,image/png,image/webp"></label>
<div id="ybprev" class="ybprev"></div>
<label>Photographer, for the credit (optional)<input name="credit" maxlength="120" placeholder="e.g. Jess Smith"></label>
<p class="note">Landscape photos work best. Please only send photos you have permission to share.</p></fieldset>
<fieldset><legend>About you</legend>
<label>Bio (a few sentences)<textarea name="bio" rows="5" maxlength="700" placeholder="Who you are, where you're from, what you sound like, and what's next."></textarea></label>
<label>Website<input name="web" inputmode="url" placeholder="yourband.com"></label>
<label>Instagram<input name="instagram" inputmode="url" placeholder="instagram.com/yourband"></label>
<label>Where to listen (Spotify, Bandcamp…)<input name="music" inputmode="url"></label></fieldset>
<fieldset><legend>Who's sending this?</legend>
<label>Your name<input name="name" required maxlength="80" autocomplete="name"></label>
<label>Your email<input name="email" type="email" required autocomplete="email"></label>
<label>You are<select name="role"><option value="member">In the band / the artist</option><option value="manager">Their manager</option><option value="label">Their label</option><option value="publicist">Their publicist or agent</option><option value="other">Other</option></select></label>
<p hidden><label>Leave this empty <input name="website_hp" tabindex="-1" autocomplete="off"></label></p>
<label class="tog"><input type="checkbox" name="consent" value="1" required> I'm part of this act or work for them, and Live Louder can show this photo and info on its site and social posts about the act's gigs.</label></fieldset>
<p id="ybmsg" class="ybmsg" role="alert"></p>
<button class="btn big" type="submit">Send for checking</button>
<p class="note">We only use your name and email to check it's really you. See our <a href="/privacy.html">privacy policy</a>.</p>
</form></div></section><script src="/yourband.js" defer></script>""")

# ---- Photo credits: every Wikimedia Commons photo on the site, with photographer and licence
_cr = sorted((a for a in artists.values() if a.get("credit") and a["credit"].get("page") and a["shows"]), key=lambda a: a["name"].lower())
_crp = '<p class="pcredit">'
_crl = "".join(f'<li><a href="/artists/{a["slug"]}.html"><b>{e(a["name"])}</b></a>{credit_html(a["photo"]).replace(_crp, " · ").replace("</p>", "")}</li>' for a in _cr)
page("photo-credits.html", "Photo credits | Live Louder", "Who took the artist photos on Live Louder, and the licences they're shared under.",
     f"""<section class="page-title"><div class="wrap"><h1>Photo credits</h1><p>Where our artist photos come from.</p></div></section>
<section class="band"><div class="article"><p>Most artist photos on Live Louder come from Deezer, from venues, or from the artists themselves through <a href="/your-band.html">Is this your band?</a>.
Some come from Wikimedia Commons, where photographers share their work under free licences. Thank you to them. Each photo is credited on the artist's page and listed here.</p>
<p>Spot a photo of you that you'd like changed or taken down? <a href="/contact.html">Let us know</a> and we'll sort it the same day.</p>
<h2>Wikimedia Commons photos</h2>{f'<ul class="credits">{_crl}</ul>' if _crl else '<p class="note">None yet.</p>'}</div></section>""")

# ---- Contact, How we work, site search and llms.txt (trust and findability)
ct = """<section class="page-title"><div class="wrap"><h1>Contact</h1><p>Bands, venues, labels, promoters and readers: here's how to reach us.</p></div></section>
<section class="band"><div class="article">
<p class="lead answer">Email <a href="mailto:hello@livelouder.com.au">hello@livelouder.com.au</a> for anything to do with Live Louder. We read everything and usually reply within a couple of days.</p>
<h2>Add or fix a gig</h2><p>Use <a href="/submit-a-gig.html">Submit a gig</a> to add a show. If a date, time, venue or ticket link is wrong, email us the page address and what needs changing and we'll fix it, usually the same day.</p>
<h2>Venues</h2><p><a href="/for-venues.html">Email us your gig calendar</a> and we'll list your gigs for free. Missing venue, wrong address, or a gig guide page we should be reading? Email us, or use the venue form on any <a href="/gigs/regional.html">regional gigs</a> page.</p>
<h2>News, tours and releases</h2><p>Send tour announcements, festival line-ups and vinyl release news to the same address. Links to the official announcement help us move faster.</p>
<h2>Privacy and your account</h2><p>See our <a href="/privacy.html">privacy page</a> for what we keep and how to delete it, and our <a href="/terms.html">terms of use</a> for the rules on what you can post.</p>
<p class="note">Live Louder is run from the Blue Mountains, NSW. See <a href="/about.html">About</a> and <a href="/how-we-work.html">How we work</a>.</p></div></section>"""
_wk_opts = "".join(f"<option>{e(c)}</option>" for c in MAIN_CITIES)
wkp = f"""<section class="page-title"><div class="wrap"><h1>Live Louder Weekly</h1><p>Your city's gigs in your inbox every Thursday morning. Free.</p></div></section>
<section class="band"><div class="article">
<p class="lead answer">Pick your city and every Thursday you'll get what's on there this week, the tours just announced for your city, the week's presales and on-sales, and what's out on vinyl. One email a week, free, and easy to unsubscribe.</p>
<form name="newsletter" method="POST" action="/thanks.html" data-netlify="true" netlify-honeypot="bot-field" class="csign">
<input type="hidden" name="form-name" value="newsletter"><input type="hidden" name="interest"><p hidden><label>Leave this empty <input name="bot-field"></label></p>
<div class="csign-t"><strong>Sign up for Live Louder Weekly</strong><span>Choose your city so you get your local edition.</span></div>
<input type="email" name="email" required placeholder="Your email" aria-label="Email address">
<select name="city" aria-label="Your city" style="min-height:44px;border-radius:6px;padding:0 10px;border:1px solid var(--line);background:var(--bg);color:var(--ink)"><option value="">Your city</option>{_wk_opts}</select>
<button>Sign me up</button></form>
<h2>What's in it</h2><ul class="tips"><li>This week's gigs in your city, the big ones first</li><li>Tours just announced that are coming to your city</li><li>Presales and on-sale times, so you're not stuck in the queue</li><li>A gig pick and a record pick, plus the week's music news and new vinyl</li></ul>
<p class="note">Not near a big city? Choose the closest one: each edition includes gigs in and around it. See <a href="/privacy.html">privacy</a> for how we look after your email.</p></div></section>"""
page("weekly.html", "Live Louder Weekly: your city's gigs every Thursday | Live Louder", "Sign up free for Live Louder Weekly: your city's gigs this week, new tours, presales and on-sales, every Thursday morning.", wkp)
page("contact.html", "Contact | Live Louder", "How to contact Live Louder: add or fix a gig, send news and tour announcements, or ask about your account.", ct)

hw = """<section class="page-title"><div class="wrap"><h1>How we work</h1><p>Where our gigs, news and record information come from, and how we keep it right.</p></div></section>
<section class="band"><div class="article">
<p class="lead answer">Live Louder is an independent Australian music site. The gig guide is gathered automatically from venues and official ticket sellers and rebuilt every day; news briefs summarise official announcements and other outlets' reporting and always link to the original.</p>
<h2>The gig guide</h2><p>We collect gigs from venue websites and official ticket sellers across Australia, several times a day, and match them to venues and artists. Every gig links to the seller we found it on. Dates and times can change, so always check with the official seller before you buy.</p>
<h2>News and stories</h2><p>News briefs are written by the Live Louder news desk from official announcements and other music outlets, with a link to the source on every story. They're edited by <a href="/about.html">Mick Wells</a>. Stories about legal cases, allegations or arrests are checked by Mick before they're published. Longer stories and the weekly gig and record picks are Mick's own.</p>
<h2>Records and artist information</h2><p>Release information comes from <a href="https://www.discogs.com/" rel="noopener">Discogs</a> (Data provided by Discogs; Live Louder is not affiliated with Discogs), artist photos and music previews from Deezer, and maps from OpenStreetMap.</p>
<h2>Independence and money</h2><p>Live Louder isn't owned by any ticket seller, promoter or label, and nobody pays to be listed in the gig guide. Record links usually go to <a href="https://heathenrecords.com.au">Heathen Records</a>, Mick's record store, which helps the site pay its way. Some ticket links, including Ticketek's, are affiliate links, so Live Louder may earn a small commission when you buy through them. You pay the same price either way, and it has no say in which gigs we list.</p>
<h2>Corrections</h2><p>If something's wrong, email <a href="mailto:hello@livelouder.com.au">hello@livelouder.com.au</a> with the page address. We fix gig details as soon as we can, and we update news stories with the date of the change.</p></div></section>"""
page("how-we-work.html", "How we work: sources, independence and corrections | Live Louder", "Where Live Louder's gigs, news and record information come from, how often it updates, who runs it, and how to report a mistake.", hw)

_srch = []
for a_ in artists.values():
    if a_.get("shows") and a_["kind"] != "event": _srch.append(["Artist", a_["name"], f'/artists/{a_["slug"]}.html', f'{len(a_["shows"])} upcoming'])
for k_, v_ in venues.items():
    _srch.append(["Venue", v_["name"], f"/venues/{k_}.html", v_["city"]])
for f_ in fests:
    _srch.append(["Festival", f_["name"], f'/festivals/{f_["slug"]}.html', f_.get("when", "")])
for c_ in MAIN_CITIES:
    _srch.append(["City", c_, f"/gigs/{slug(c_)}.html", "Gig guide"])
for t_ in _tlist:
    _srch.append(["Town", t_["name"], f'/gigs/{t_["slug"]}.html', t_.get("state", "")])
for g_ in GENRE_LIST:
    _srch.append(["Genre", g_, f"/genres/{slug(g_)}.html", "Gigs and tours"])
for n_ in news[:200]:
    _srch.append(["News", n_["title"], f'/news/{n_["slug"]}.html', fmt(n_["date"], False)])
(OUT / "data" / "search.json").write_text(json.dumps([[t_, n_, re.sub(r"(?:index)?\.html$", "", u_), x_] for t_, n_, u_, x_ in _srch], ensure_ascii=False, separators=(",", ":")))
sp = """<section class="page-title"><div class="wrap"><h1>Search</h1><p>Artists, venues, towns, festivals, genres and news. Artists with no dates yet can be followed from here.</p></div></section>
<section class="band"><div class="wrap narrow"><form class="srform" action="/search.html" role="search"><input type="search" id="srq" name="q" placeholder="Search artists, venues, towns, festivals" aria-label="Search Live Louder" autofocus></form>
<p class="note" id="srn" aria-live="polite"></p><ol class="srlist" id="srl"></ol>
<p class="note" id="srgig"></p></div></section>
<script>(function(){const q=document.getElementById('srq'),l=document.getElementById('srl'),n=document.getElementById('srn'),gg=document.getElementById('srgig');let D=null;
const norm=s=>s.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g,'').replace(/&/g,'and').replace(/[^a-z0-9 ]+/g,' ').replace(/\s+/g,' ').trim();
const esc=s=>String(s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const rank={Artist:0,City:1,Venue:2,Festival:3,Town:4,Genre:5,Follow:6,News:7};
function run(){const v=norm(q.value);history.replaceState(null,'',v?'?q='+encodeURIComponent(q.value):location.pathname);
if(!v||!D){l.innerHTML='';n.textContent='';gg.innerHTML='';return}
const w=v.split(' ');const out=[];for(const r of D){const t=r._n||(r._n=norm(r[1]));if(!w.every(x=>t.includes(x)))continue;let sc=t===v?0:t.startsWith(v)?1:(' '+t).includes(' '+w[0])?2:3;out.push([sc,rank[r[0]]??9,r])}
out.sort((a,b)=>a[0]-b[0]||a[1]-b[1]);const top=out.slice(0,60);
n.textContent=out.length?(out.length+' result'+(out.length===1?'':'s')):'Nothing found.';
l.innerHTML=top.map(([,,r])=>r[0]==='Follow'?'<li class="srf"><span class="srk">Artist</span><a class="srfn" href="/artists/'+esc(r[2])+'"><strong>'+esc(r[1])+'</strong></a><span class="srs">No Australian dates yet</span><button class="saveartist" type="button" data-artist="'+esc(r[2])+'" data-name="'+esc(r[1])+'" aria-pressed="false"><i class=ic-heart aria-hidden=true></i> Follow</button></li>':'<li><a href="'+esc(r[2])+'"><span class="srk">'+esc(r[0])+'</span><strong>'+esc(r[1])+'</strong><span class="srs">'+esc(r[3])+'</span></a></li>').join('');
if(window.MY&&MY.paint)MY.paint();
gg.innerHTML='Looking for a gig on a date? <a href="/gigs/index.html?q='+encodeURIComponent(q.value)+'">Search the gig guide for \u201c'+esc(q.value)+'\u201d \u2192</a>'}
q.value=new URLSearchParams(location.search).get('q')||'';q.addEventListener('input',run);
Promise.all([fetch('/data/search.json').then(r=>r.json()),fetch('/data/followable.json').then(r=>r.json()).catch(()=>[])]).then(([j,f])=>{const has=new Set(j.filter(r=>r[0]==='Artist').map(r=>r[2].split('/').pop()));D=j.concat(f.filter(x=>!has.has(x[1])).map(x=>['Follow',x[0],x[1],'']));run()});})();</script>"""
page("search.html", "Search | Live Louder", "Search Live Louder for artists, venues, towns, festivals, genres and news.", sp, extra_head='<meta name="robots" content="noindex,follow">')

(OUT / "llms.txt").write_text(clean_urls(f"""# Live Louder

> Live Louder (livelouder.com.au) is an independent Australian music site: a daily-updated gig guide for every state and many regional towns, national tours, music festivals, Australian music news, up-and-coming bands, and new vinyl releases. Run by Mick Wells in the Blue Mountains, NSW.

Gig data is gathered from venues and official ticket sellers and rebuilt every day. Every gig page links to the official ticket seller. Last updated {UPDATED}.

## Gig guides
- [Gig guide, all of Australia]({SITE}/gigs/): every upcoming gig, searchable by city, date and genre
- [This weekend in Australia]({SITE}/this-weekend.html): gigs this Friday to Sunday, by city
""" + "".join(f"- [Gigs in {c_}]({SITE}/gigs/{slug(c_)}.html) and [{c_} this weekend]({SITE}/gigs/{slug(c_)}-this-weekend.html)\n" for c_ in MAIN_CITIES) + f"""- [Regional gigs]({SITE}/gigs/regional.html): gigs in regional towns across Australia
- [Venues]({SITE}/venues/): every live music venue we list, with upcoming gigs and venue guides
- [Genres]({SITE}/genres/)

## Tours and festivals
- [Australian tours]({SITE}/tours.html): every artist touring Australia, by month
- [Music festivals]({SITE}/festivals/): line-ups, dates and guides
- [Artists A to Z]({SITE}/artists/)

## News and scene
- [Australian music news]({SITE}/news/): updated daily ([RSS]({SITE}/news/feed.xml))
- [Scene]({SITE}/scene/): up-and-coming Australian bands, labels and small-room tours
- [Stories]({SITE}/stories/)

## Vinyl
- [Out soon on vinyl]({SITE}/out-soon.html)
- [Most wanted records]({SITE}/most-wanted.html)

## About
- [About Live Louder]({SITE}/about.html)
- [How we work: sources and corrections]({SITE}/how-we-work.html)
- [Contact]({SITE}/contact.html)
"""))
page("thanks.html", "Thanks | Live Louder", "Thanks for signing up.",
     '<section class="page-title"><div class="wrap"><h1>You\'re in</h1><p>Thanks! We\'ll be in touch. In the meantime, <a style="color:#fff" href="/gigs/index.html">find a gig</a> or catch up on the <a style="color:#fff" href="/news/index.html">latest news</a>.</p></div></section>')
page("404.html", "Page not found | Live Louder", "Page not found.",
     '<section class="page-title"><div class="wrap"><h1>Wrong stage</h1><p>That page isn\'t here. Try the <a style="color:#fff" href="/gigs/index.html">gig guide</a>, <a style="color:#fff" href="/news/index.html">news</a> or <a style="color:#fff" href="/tours.html">tours</a>.</p></div></section>')
shutil.copy(ROOT / "src/style.css", OUT / "style.css")
(OUT / "app.js").write_text((ROOT / "src/app.js").read_text(encoding="utf-8").replace("__LL_BUILD__", BUILD_ID), encoding="utf-8")
shutil.copy(ROOT / "src/festmap.js", OUT / "festmap.js")
shutil.copy(ROOT / "src/browse.js", OUT / "browse.js")
shutil.copy(ROOT / "src/gigsui.js", OUT / "gigsui.js")
shutil.copy(ROOT / "src/scene.js", OUT / "scene.js")
shutil.copytree(ROOT / "src/vendor", OUT / "vendor", dirs_exist_ok=True)
shutil.copytree(ROOT / "src/img", OUT / "img", dirs_exist_ok=True)  # photos hosted on the site (e.g. CC-licensed story photos)
shutil.copy(ROOT / "src/account.js", OUT / "account.js")
shutil.copy(ROOT / "src/welcome.js", OUT / "welcome.js")
shutil.copy(ROOT / "src/yourband.js", OUT / "yourband.js")
# For the new-account welcome (welcome.js): the cities (to find someone's edition) and the genres to pick from.
(OUT / "data" / "setup.json").write_text(json.dumps({
    "cities": [{"name": c, "slug": slug(c), "lat": (CITY_CENTRE.get(c) or (None, None))[0], "lon": (CITY_CENTRE.get(c) or (None, None))[1]} for c in MAIN_CITIES],
    "genres": [[g, slug(g)] for g in GENRE_LIST]}, separators=(",", ":")))
shutil.copy(ROOT / "src/profile.js", OUT / "profile.js")
shutil.copy(ROOT / "src/people.js", OUT / "people.js")
shutil.copy(ROOT / "src/friends.js", OUT / "friends.js")
shutil.copy(ROOT / "src/messages.js", OUT / "messages.js")
shutil.copy(ROOT / "src/sw.js", OUT / "sw.js")
shutil.copy(ROOT / "src/crowd.svg", OUT / "crowd.svg")
for icon in (ROOT / "src/icons").iterdir():
    shutil.copy(icon, OUT / icon.name)
(OUT / "site.webmanifest").write_text(json.dumps({"id": "/", "name": "Live Louder", "short_name": "Live Louder", "start_url": "/?app=1", "scope": "/", "display": "standalone",
    "description": "Australian gigs, your friends, and your records in one place.", "background_color": "#141414", "theme_color": "#141414",
    "shortcuts": [{"name": "Tonight near me", "url": "/gigs/index.html?tonight=1"}, {"name": "My gigs", "url": "/my-gigs.html"}, {"name": "Messages", "url": "/messages.html"}, {"name": "Gig guide", "url": "/gigs/index.html"}, {"name": "This weekend", "url": "/this-weekend.html"}],
    "icons": [{"src": "/icon-192.png", "sizes": "192x192", "type": "image/png"}, {"src": "/icon-512.png", "sizes": "512x512", "type": "image/png"}]}))
urls = ["", "news/", "gigs/", "on-sale.html", "presales.html", "safe-tickets.html", "this-weekend.html", "tours.html", "festivals/", "genres/", "out-soon.html", "most-wanted.html", "stories/", "submit-a-gig.html", "for-venues.html", "about.html", "privacy.html", "terms.html", "contact.html", "how-we-work.html", "weekly.html"] \
    + [f"genres/{slug(g)}.html" for g in GENRE_LIST] \
    + [gig_path(x)[1:] for x in shows] \
    + [f"news/{n['slug']}.html" for n in news] + [f"gigs/{slug(c)}.html" for c in MAIN_CITIES] + [f"gigs/{slug(c)}-this-weekend.html" for c in MAIN_CITIES] \
    + [f"festivals/{f['slug']}.html" for f in fests] + [f"artists/{a['slug']}.html" for a in artists.values() if a["kind"] != "event"] \
    + [f"venues/{k}.html" for k in venues] + [f"stories/{s['slug']}.html" for s in stories] \
    + QUIET_URLS + [f"artists/browse/{_lslug(L)}.html" for L in _order] + ["gigs/regional.html", "venues/", "artists/"] + [f"gigs/{t['slug']}.html" for t in towns.values()] + scene_urls + TOWN_WK_PAGES
(OUT / "sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
                                 + "".join(f"<url><loc>{clean_urls(SITE + '/' + u)}</loc><lastmod>{TODAY_S}</lastmod></url>" for u in dict.fromkeys(urls)) + "</urlset>")
# Gigs that turned out to be duplicates send anyone (or Google) to the copy that was kept.
(OUT / "_redirects").write_text("".join(f"{gig_path(a_)}  {gig_path(b_)}  301\n{gig_path(a_)[:-5]}  {gig_path(b_)[:-5]}  301\n"
                                       for a_, b_ in DUP_GIGS if a_.get("id") and b_.get("id") and gig_path(a_) != gig_path(b_))
                                + "".join(f"{a_}  {b_}  301\n{a_[:-5]}  {b_[:-5]}  301\n" for a_, b_ in MOVED_GIGS))
# Who's touring, for Heathen Records product pages ("Touring Australia: see dates on Live Louder"). Keyed by a loose
# version of the artist name (lower case, no "the", "&" = "and", letters and digits only) so it matches Shopify's vendor.
# Real artists only (no tribute acts or one-off event names). Read by the Heathen theme's live-louder-tour snippet (one small file per artist).
def _tkey(n): return re.sub(r"[^a-z0-9]", "", re.sub(r"^the\s+", "", unicodedata.normalize("NFKD", n).encode("ascii", "ignore").decode().lower().replace("&", "and")))
_tour_slugs = {slug(t_["artist"]) for t_ in tours}
_touring = {}
for a_ in artists.values():
    if a_.get("kind") != "artist" or not a_.get("shows"): continue
    # Only acts that are really touring: a promoter tour on file, or shows in at least two towns. This keeps a local
    # covers band that happens to share a name with a famous act (e.g. "Live", "Death") off Heathen's record pages.
    if slug(a_["name"]) not in _tour_slugs and len({x["city"] for x in a_["shows"]}) < 2: continue
    k_ = _tkey(a_["name"])
    if not k_ or k_ in _touring: continue
    sh_ = a_["shows"]
    _touring[k_] = [a_["slug"], len(sh_), sh_[0]["date"], list(dict.fromkeys(x["city"] for x in sh_))[:4]]
# One tiny file per artist (site/data/touring/<key>.json), so a product page asks only about its own artist.
(OUT / "data" / "touring").mkdir(parents=True, exist_ok=True)
(OUT / "data" / "touring-none.json").write_text("{}")
for k_, (s_, n_, d_, c_) in _touring.items():
    (OUT / "data" / "touring" / f"{k_}.json").write_text(json.dumps({"s": s_, "n": n_, "d": d_, "c": c_}, separators=(",", ":"), ensure_ascii=False))
(OUT / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {SITE}/sitemap.xml\n")
# Build stamp: the deploy-check function reads this each morning to see whether today's build went live.
(OUT / "build.json").write_text(json.dumps({"built": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}))
# IndexNow (Bing, Yandex, Seznam...): tell them about new pages the day they appear, instead of waiting for a sitemap crawl.
# build.py lists today's new addresses (plus the pages that change daily) in site/indexnow.json; the keep-cache plugin
# sends them after a successful deploy. data/indexnow_seen.json (kept between builds) remembers what was already sent.
INDEXNOW_KEY = "6f1d2c8a4b7e4e0f9a3c5d7b1e2f4a6c"
(OUT / f"{INDEXNOW_KEY}.txt").write_text(INDEXNOW_KEY)
_inow_f = ROOT / "data/indexnow_seen.json"
try: _inow_seen = set(json.loads(_inow_f.read_text()))
except Exception: _inow_seen = set()
_inow_all = [clean_urls(SITE + "/" + u) for u in dict.fromkeys(urls)]
_inow_daily = [clean_urls(SITE + "/" + u) for u in ["", "gigs/", "this-weekend.html", "on-sale.html", "tours.html", "news/", "festivals/", "gigs/regional.html"]
               + [f"gigs/{slug(c)}.html" for c in MAIN_CITIES] + [f"gigs/{slug(c)}-this-weekend.html" for c in MAIN_CITIES]]
_inow_new = [u for u in _inow_all if u not in _inow_seen]
(OUT / "indexnow.json").write_text(json.dumps({"key": INDEXNOW_KEY, "urls": list(dict.fromkeys(_inow_daily + _inow_new))[:10000]}))
_inow_f.write_text(json.dumps(sorted(set(_inow_all) | (_inow_seen & set(_inow_all)))))
print(f"indexnow: {len(_inow_new)} new pages queued")
# "This or that" pairs, fixed once chosen: the touring list changes every day, so Thursday's email (this week's result
# and next week's match-up) and Wednesday's Instagram post must use the pair that was first picked for that week.
_VP = ROOT / "data/vote_pairs.json"
_vp = json.loads(_VP.read_text()) if _VP.exists() else {}
def locked_pair(wanted_, day):
    iso_ = day.isocalendar(); k_ = f"{iso_[0]}-W{iso_[1]:02d}"
    if k_ in _vp: return _vp[k_]["a"], _vp[k_]["b"]
    p_ = social.vote_pair(wanted_, day)
    if p_:
        _vp[k_] = {"a": {x: p_[0].get(x) for x in ("artist", "title", "year", "thumb")}, "b": {x: p_[1].get(x) for x in ("artist", "title", "year", "thumb")}}
        for old in sorted(_vp)[:-8]: _vp.pop(old)
        _VP.write_text(json.dumps(_vp, ensure_ascii=False))
    return p_
weekly_mail, alert_mail = emails.build(OUT, SITE, TODAY.date(), tours, shows, tm, artists, news, stories, fests, rels, slug, REL_DG, pick, upcoming_sales, SC.mail(), MAIN_CITIES,
    wanted=wanted, vote_link=(json.loads((ROOT / "data/vote_link.json").read_text()) if (ROOT / "data/vote_link.json").exists() else {}),
    weekly_picks=(json.loads((ROOT / "data/weekly_picks.json").read_text()) if (ROOT / "data/weekly_picks.json").exists() else {}),
    vote_pair=locked_pair, curated=set(curated), new_dates=NEW_DATES)
# News briefs waiting for Mick's OK (see NEWS_RISK near the top). Only the last 7 days are offered.
_held_cut = (TODAY.date() - dt.timedelta(days=7)).isoformat()
(OUT / "email").mkdir(parents=True, exist_ok=True)
(OUT / "email/held-news.json").write_text(json.dumps([
    {"slug": n["slug"], "date": n["date"], "title": n["title"], "body": n["body"], "source": n.get("source", ""),
     "sourceName": n.get("sourceName", ""), "flags": news_risk(n)}
    for n in held_news if n["date"] >= _held_cut], ensure_ascii=False))
social_post = social.build(OUT, SITE, TODAY.date(), {
    "vote_pair": locked_pair,
    "tours": tours, "shows": shows, "artists": artists, "news": news, "stories": stories, "rels": rels, "rel_dg": REL_DG,
    "pick": pick, "upcoming_sales": upcoming_sales, "gotw": gotw, "wanted": wanted, "slug": slug, "curated": curated,
    "main_cities": MAIN_CITIES, "wk_days": wk_days,
    "social_queue": json.loads((ROOT / "data/social_queue.json").read_text()) if (ROOT / "data/social_queue.json").exists() else []})
players = sum(1 for a in artists.values() if a.get("deezer"))
print(f"gig submissions: {len(sub_ok)} live, {len(sub_held)} held back; venue finder gigs: {n_found}")
print(f"built: {len(news)} news, {len(shows)} shows, {len(artists)} artists, {len(venues)} venues, {len(fests)} festivals, feed={'on' if have_feed else 'off'}, players={players}, alerts={len(alert_mail)}, social={(social_post or {}).get('kind', 'none')}")
import nz as _nzs  # noqa: E402
_nzs.add(ROOT, OUT, SITE, _time.time() - _T0, NZ_SHARED)   # the New Zealand section, last so it can never hold up the Australian site
