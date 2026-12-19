#!/usr/bin/env python3
"""Live Louder page fetcher (runs on GitHub Actions twice a day).

Phase 1 (this file, `fetch`): download every venue's gig listing, every promoter's
tour pages, and ticket-seller pages for tours and gigs. Pull gigs out of the pages'
structured event data (schema.org JSON-LD, which Oztix, Moshtix, Humanitix,
Eventbrite, Songkick, WordPress event calendars and many venue sites include).
Writes:
  OUT/results.json   what was found (applied to the repo by apply.py)
  OUT/cache/...      a plain-text copy of every page (with links), published on the
                     `fetch-cache` branch so Claude's scheduled tasks can read pages
                     they can't download themselves.

Usage: python3 scripts/fetcher/fetch.py <repo dir> <out dir>
"""
import concurrent.futures as cf
import datetime as dt
import html as html_lib
import json
import os
import re
import sys
import threading
import time
import urllib.parse
from collections import defaultdict
from zoneinfo import ZoneInfo

import requests
from bs4 import BeautifulSoup

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gigclean  # noqa: E402  (not-gig filter and act-name fixes, shared with apply.py)

REPO = sys.argv[1] if len(sys.argv) > 1 else "."
OUT = sys.argv[2] if len(sys.argv) > 2 else "/tmp/fetch-out"
SYD = ZoneInfo("Australia/Sydney")
TODAY = dt.datetime.now(SYD).date()
WINDOW_END = TODAY + dt.timedelta(days=122)
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/131.0 Safari/537.36 (compatible; LiveLouder gig guide; +https://livelouder.com.au)")
STATE_TZ = {"NSW": "Australia/Sydney", "ACT": "Australia/Sydney", "VIC": "Australia/Melbourne",
            "QLD": "Australia/Brisbane", "SA": "Australia/Adelaide", "WA": "Australia/Perth",
            "TAS": "Australia/Hobart", "NT": "Australia/Darwin"}
MAX_RENDER = int(os.environ.get("MAX_RENDER", "250"))
STARTED = time.time()
BUDGET = int(os.environ.get("FETCH_BUDGET_MIN", "75")) * 60   # stop fetching after this, so the run always saves
MAX_SELLER_CHECKS = int(os.environ.get("MAX_SELLER_CHECKS", "500"))
TEXT_LIMIT = 80_000

# Hosts that list gigs but don't sell tickets (never use as a gig's ticket link).
LISTING_HOSTS = ("songkick", "jambase", "bandsintown", "allevents", "musick.com.au", "tasguide",
                 "pubsandevents", "russh", "concertarchives", "whatson", "timeout", "facebook",
                 "instagram", "eventfinda.com.au/whatson", "thebrag", "themusic.com.au",
                 "musicfeeds", "happymag", "beat.com.au")
# Local gig guides (radio stations, tourism sites, MATO): a venue's gigs may be read from them, but the guide
# is never a gig's ticket link (apply.py links those gigs to the venue's own page instead). Matched by site.
GUIDE_HOSTS = ("ma.to", "entertainmentcairns.com", "sydneymusic.net", "southcoastfm.au", "southcoastfm.com.au",
               "visitbroome.com.au", "visitmorningtonpeninsula.org", "mackayandwhitsundaylife.com", "gigguide.com.au",
               "livemusic.com.au", "tasguide.com.au", "pubsandevents.com.au")
RESALE_HOSTS = ("tixel", "viagogo", "stubhub", "twickets")
SELLER_HOSTS = ("oztix", "moshtix", "ticketek", "ticketmaster", "humanitix", "trybooking",
                "stickytickets", "eventbrite", "megatix", "dice.fm", "ferve", "tickettailor",
                "eventfinda", "qtix", "ticketebo", "axs.com", "livenation.com.au/event",
                "premier.ticketek", "ticketswap", "tix.", "tickets.")
NOT_MUSIC = re.compile(r"\b(trivia|karaoke|open mic|open-mic|comedy|comedian|quiz|bingo|market|workshop|"
                       r"brunch|yoga|kids|children|screening|footy|nrl|afl|ufc|boxing|melbourne cup|"
                       r"high tea|paint and sip|sip and paint|book club|meat raffle|members draw|"
                       r"function|wedding|christmas party|private event|gift card|gift voucher|"
                       r"magic show|hypno|pantomime|musical theatre|ballet|circus|drag brunch|"
                       r"speed dating|poker|line dancing lessons|dance class|tour of the|tasting|pre-?order|cheese pack|"
                       r"voucher|parking|add-on|upgrade|merch pack|dinner package|meal deal|season|wine|paint|"
                       r"stand-?up|standup|long lunch|degustation|cooking|masterclass|exhibition|auction)\b", re.I)

session_local = threading.local()
host_locks = defaultdict(lambda: threading.Semaphore(2))
host_gap = defaultdict(lambda: 0.5)      # seconds between requests to the same site
host_last = defaultdict(float)
host_time_lock = threading.Lock()
host_refusals = defaultdict(int)   # refusals in a row per site; after 4 we leave that site alone this run


def pace_hosts(urls):
    """Sites we visit a lot get one request at a time, a few seconds apart (Songkick and others
    refuse quick repeated requests; we slow down rather than disguise the program)."""
    counts = defaultdict(int)
    for u in urls:
        counts[host(u)] += 1
    for h, n in counts.items():
        if n >= 15:
            host_locks[h] = threading.Semaphore(1)
            host_gap[h] = 3.0


def sess():
    s = getattr(session_local, "s", None)
    if s is None:
        s = requests.Session()
        s.headers.update({"User-Agent": UA, "Accept-Language": "en-AU,en;q=0.9",
                          "Accept": "text/html,application/xhtml+xml,application/json;q=0.9,*/*;q=0.8"})
        session_local.s = s
    return s


def host(url):
    try:
        return urllib.parse.urlparse(url).netloc.lower().removeprefix("www.")
    except Exception:
        return ""


def slugify(s):
    s = s.lower().replace("&", "and")
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")[:90] or "x"


def get(url, timeout=25, data=None):
    """Fetch a page (POST when data is given, for "Next page" form buttons). Returns (status, final_url, html or '', error)."""
    h = host(url)
    if time.time() - STARTED > BUDGET:
        return 0, url, "", "out of time this run"
    if host_refusals[h] >= 4:
        return 0, url, "", "site refusing automated requests (skipped this run)"
    with host_locks[h]:
        if host_refusals[h] >= 4:
            return 0, url, "", "site refusing automated requests (skipped this run)"
        for attempt in range(2):
            with host_time_lock:
                wait = host_last[h] + host_gap[h] - time.time()
                host_last[h] = max(time.time(), host_last[h] + host_gap[h])
            if wait > 0:
                time.sleep(wait)
            try:
                if data is not None:
                    r = sess().post(url, data=data, timeout=timeout, allow_redirects=True, headers={"Referer": url})
                else:
                    r = sess().get(url, timeout=timeout, allow_redirects=True)
                ctype = r.headers.get("content-type", "")
                if "html" not in ctype and "json" not in ctype and "text" not in ctype:
                    return r.status_code, r.url, "", f"not a web page ({ctype[:40]})"
                r.encoding = r.encoding or "utf-8"
                if r.status_code in (403, 406, 429):
                    host_refusals[h] += 1
                    if r.status_code != 403 and attempt == 0 and host_refusals[h] < 4:  # told to slow down: back off once
                        with host_time_lock:
                            host_gap[h] = max(host_gap[h], 6.0)
                        time.sleep(10)
                        continue
                else:
                    host_refusals[h] = 0
                return r.status_code, r.url, r.text, ""
            except Exception as e:  # network error: retry once
                err = type(e).__name__
                time.sleep(2)
        return 0, url, "", err


# ---------------------------------------------------------------- structured data

def _walk(o):
    if isinstance(o, dict):
        yield o
        for v in o.values():
            yield from _walk(v)
    elif isinstance(o, list):
        for v in o:
            yield from _walk(v)


def jsonld_blocks(soup):
    out = []
    for tag in soup.find_all("script", type=re.compile("ld\\+json", re.I)):
        txt = (tag.string or tag.get_text() or "").strip()
        if not txt:
            continue
        try:
            out.append(json.loads(txt))
        except Exception:
            try:  # some sites put several objects or trailing commas
                out.append(json.loads(re.sub(r",\s*([\]}])", r"\1", txt)))
            except Exception:
                pass
    return out


def microdata_events(soup, base):
    """schema.org Event in microdata (itemscope/itemprop), e.g. Oztix venue pages."""
    out = []
    for el in soup.find_all(attrs={"itemtype": re.compile(r"schema\.org/\w*Event", re.I)}):
        def prop(name):
            t = el.find(attrs={"itemprop": name})
            if not t:
                return None
            return t
        n, sd = prop("name"), prop("startDate")
        if not n or not sd:
            continue
        d = {"@type": "Event", "name": n.get("content") or n.get_text(" ", strip=True),
             "startDate": sd.get("content") or sd.get("datetime") or sd.get_text(strip=True)}
        a = n if n.name == "a" else (n.find("a") or el.find("a", href=True))
        u = el.find(attrs={"itemprop": "url"})
        href = (u.get("href") or u.get("content")) if u else (a.get("href") if a and a.get("href") else "")
        if href:
            d["url"] = urllib.parse.urljoin(base, href)
        loc = el.find(attrs={"itemprop": "location"})
        if loc:
            ln = loc.find(attrs={"itemprop": "name"})
            if ln:
                d["location"] = {"name": ln.get("content") or ln.get_text(" ", strip=True)}
        if "oztix" in host(base) and re.match(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d+$", d["startDate"]):
            d["startDate"] = d["startDate"].split(".")[0] + "Z"  # Oztix gives UTC without saying so
        if el.find(string=re.compile(r"sold\s*out", re.I)):
            d["offers"] = {"availability": "SoldOut"}
        out.append(d)
    return out


def appdata_events(soup):
    """Event lists inside a page's app data (e.g. Eventbrite organiser pages' __NEXT_DATA__)."""
    out = []
    for tag in soup.find_all("script", attrs={"type": re.compile("json", re.I)}):
        if "ld+json" in (tag.get("type") or ""):
            continue
        try:
            data = json.loads(tag.string or "")
        except Exception:
            continue
        for o in _walk(data):
            if not isinstance(o, dict):
                continue
            name = o.get("name") or o.get("title")
            start = o.get("startDate") or o.get("start_date") or o.get("start")
            if isinstance(start, dict):
                start = start.get("local") or start.get("utc")
            if not isinstance(name, str) or not isinstance(start, str) or not re.match(r"\d{4}-\d\d-\d\d", start):
                continue
            if str(o.get("is_cancelled", "")).lower() == "true":
                continue
            if o.get("start_time") and "T" not in start:
                start = f"{start}T{str(o['start_time'])[:5]}"
            d = {"@type": "Event", "name": name, "startDate": start}
            if isinstance(o.get("url"), str):
                d["url"] = o["url"]
            out.append(d)
    return out


def is_event(d):
    t = d.get("@type")
    types = t if isinstance(t, list) else [t]
    return any(isinstance(x, str) and x.endswith("Event") for x in types) and d.get("startDate")


def names(v):
    out = []
    for x in v if isinstance(v, list) else [v]:
        if isinstance(x, dict):
            n = x.get("name")
        else:
            n = x
        if isinstance(n, str) and n.strip():
            out.append(n.strip())
    return out


def first_url(v):
    for x in v if isinstance(v, list) else [v]:
        if isinstance(x, dict):
            u = x.get("url") or x.get("@id")
        else:
            u = x
        if isinstance(u, str) and u.startswith("http"):
            return u
    return ""


def availability(offers):
    for x in offers if isinstance(offers, list) else [offers]:
        if isinstance(x, dict):
            a = str(x.get("availability", ""))
            if a:
                return a.rsplit("/", 1)[-1]
    return ""


def parse_start(s, state):
    s = str(s).strip()
    m = re.match(r"(\d{4}-\d{2}-\d{2})(?:[T ](\d{2}):(\d{2}))?(.*)$", s)
    if not m:
        return None, ""
    d, hh, mm, rest = m.groups()
    rest = rest.strip()
    if hh and (rest.endswith("Z") or rest.startswith("Z")):
        try:
            u = dt.datetime.fromisoformat(f"{d}T{hh}:{mm}:00+00:00")
            loc = u.astimezone(ZoneInfo(STATE_TZ.get(state, "Australia/Sydney")))
            return loc.date(), loc.strftime("%H:%M")
        except Exception:
            return None, ""
    try:
        day = dt.date.fromisoformat(d)
    except Exception:
        return None, ""
    t = f"{hh}:{mm}" if hh else ""
    if t in ("00:00", "23:59"):
        t = ""
    return day, t


def fix_caps(s):
    if " " not in s.strip() and len(re.sub(r"[^A-Za-z]", "", s)) <= 5:
        return s  # DMA'S, INXS, AC/DC, KISS: short all-caps names stay as they are
    if len(s) > 3 and s.isupper():
        s = s.title().replace("'S ", "'s ").replace("’S ", "’s ")
        if s.endswith("'S"):
            s = s[:-2] + "'s"
    return s


def clean_artist(name):
    n = re.sub(r"\s+", " ", name).strip()
    n = re.sub(r"^(sold out|selling fast|new show|final tickets|cancelled|postponed|free entry|free)\s*[!:|–—-]+\s*", "", n, flags=re.I)
    n = re.sub(r"\s*[\(\[](sold out|18\+|all ages|lic\. all ages|free entry|free|\d{1,2}\+)[\)\]]", "", n, flags=re.I)
    n = re.sub(r"\s*(\+|w/|with|ft\.?|feat\.?)\s*special guests?.*$", "", n, flags=re.I)
    n = re.sub(r"\s*\[[^\]]*\]", "", n)
    n = re.sub(r"\s*\((?:[A-Z]{2,3}|USA|UK|NZ|CAN|IRE|JPN)\)", "", n)
    n = re.sub(r"\s*['‘’\"“”].*$", "", n) if re.search(r"\s['‘\"“]", n) and len(re.split(r"\s['‘\"“]", n)[0]) >= 3 else n
    n = re.sub(r"\s+(?:(?:australian|australia|aus|nz|new zealand|national|east coast|world|summer|winter|spring|"
               r"autumn|farewell|reunion|anniversary|album|ep|single|headline|regional|debut|\d{4})\s+)*"
               r"(?:tour|album launch|ep launch|single launch|launch party)\b(?:\s+\d{4})?(?:\s+live)?\s*$", "", n, flags=re.I)
    n = re.sub(r"\s+live\s*$", "", n, flags=re.I)
    n = re.sub(r"\s+(?:in concert|live in concert)\s*$", "", n, flags=re.I)
    n = re.sub(r"^live\s*[:\-–]\s*", "", n, flags=re.I)
    return fix_caps(n.strip(" -–—|:"))


def split_support(name):
    """'Headliner w/ A, B' -> ('Headliner', 'A, B')."""
    m = re.split(r"\s+(?:w/|with|\+|supported by|support from|ft\.?|feat\.?)\s+", name, maxsplit=1, flags=re.I)
    if len(m) == 2 and len(m[0]) >= 2:
        return m[0], m[1]
    return name, ""


def is_guide(url):
    hh = host(url)
    return any(hh == g or hh.endswith("." + g) for g in GUIDE_HOSTS)


def link_kind(url):
    if is_guide(url):
        return "listing"
    h = host(url) + urllib.parse.urlparse(url).path.lower()
    if any(x in h for x in RESALE_HOSTS):
        return "resale"
    if any(x in h for x in LISTING_HOSTS):
        return "listing"
    if any(x in h for x in SELLER_HOSTS):
        return "seller"
    return "other"


GENERIC = {"the", "hotel", "club", "bar", "theatre", "theater", "hall", "venue", "room", "house", "live",
           "music", "lounge", "tavern", "inn", "pub", "and", "centre", "center", "arts", "rsl", "bowling",
           "sydney", "melbourne", "brisbane", "perth", "adelaide", "hobart", "canberra", "darwin"}


def norm_words(s):
    return re.sub(r"[^a-z0-9]+", " ", html_lib.unescape(s).lower()).strip()


def venue_words(name):
    return {w for w in re.findall(r"[a-z0-9]+", name.lower()) if len(w) >= 4 and w not in GENERIC}


def event_to_gig(d, venue, base=""):
    """One schema.org Event -> a gig dict for this venue (or None if it isn't a live music gig in the window)."""
    status = str(d.get("eventStatus", "")).rsplit("/", 1)[-1]
    if status in ("EventCancelled", "EventPostponed"):
        return None
    day, t = parse_start(d.get("startDate"), venue.get("state", ""))
    if not day or day < TODAY or day > WINDOW_END:
        return None
    title = html_lib.unescape(str(d.get("name") or "")).strip()
    if not title or NOT_MUSIC.search(title):
        return None
    why = gigclean.not_gig(title, venue)
    if why:
        gigclean.log(title, venue, why)   # listed in index.json so false positives can be spotted
        return None
    if base and link_kind(base) == "listing" and "MusicEvent" not in str(d.get("@type")):
        return None  # general listing sites (AllEvents etc.) mix in wine nights and markets: music events only
    evurl0 = d.get("url") if isinstance(d.get("url"), str) else ""
    title, title_time = gigclean.pre_title(title, venue, evurl0 or first_url(d.get("offers")))
    if title is None:
        gigclean.log(html_lib.unescape(str(d.get("name") or "")).strip(), venue, title_time)
        return None
    title = re.sub(r"\s+(?:@|at)\s+" + re.escape(venue["venue"]) + r".*$", "", title, flags=re.I)
    title = re.split(r"\s+@\s+", title)[0]
    perf = [html_lib.unescape(p) for p in names(d.get("performer"))
            if p.lower() != venue["venue"].lower() and p.lower() not in ("organization", "person", "performer", "tba", "various")
            and norm_words(p) and norm_words(p) in norm_words(title)]
    if perf and len(perf) <= 8:
        artist, support = clean_artist(perf[0]), ", ".join(clean_artist(p) for p in perf[1:])
    else:
        a, s = split_support(title)
        # "Artist - Tour Name" / "Artist: Tour Name"
        a = re.split(r"\s+[|–—-]\s+|:\s+", a, maxsplit=1)[0]
        artist, support = clean_artist(a), s.strip()
    if not artist or len(artist) > 90 or norm_words(artist) == norm_words(venue["venue"]):
        return None
    evurl = d.get("url") if isinstance(d.get("url"), str) else ""
    offer = first_url(d.get("offers"))
    cands = [u for u in (offer, evurl) if u and u.startswith("http")]
    url = next((u for u in cands if link_kind(u) == "seller"), "") or \
        next((u for u in cands if link_kind(u) == "other"), "") or (cands[0] if cands else "")
    info = next((u for u in cands if u != url), "")
    g = {"artist": artist, "support": support[:200], "date": day.isoformat(), "time": t or title_time, "url": url}
    gigclean.finalize(g, venue, url)
    if not g["artist"] or norm_words(g["artist"]) == norm_words(venue["venue"]):
        return None
    if info and not (link_kind(info) == "resale" and "tixel" not in host(info)):
        g["info"] = info   # never Viagogo/StubHub/Twickets, not even as a source link
    if availability(d.get("offers")) == "SoldOut":
        g["soldout"] = True
    return g


def events_from(soup, venue, base=""):
    """Gigs from a page's JSON-LD (only events at this venue if the page has many venues)."""
    gigs, seen = [], set()
    vname = slugify(venue["venue"])
    multi_venue = False
    found = [d for b in jsonld_blocks(soup) for d in _walk(b) if isinstance(d, dict) and is_event(d)]
    if not found:
        found = microdata_events(soup, base) or appdata_events(soup)
    locs = {slugify(names(d.get("location"))[0]) for d in found if names(d.get("location"))}
    if len(locs) > 2:
        multi_venue = True
    for d in found:
        if multi_venue:
            loc = d.get("location")
            ltxt = " ".join(names(loc))
            if isinstance(loc, dict) and isinstance(loc.get("address"), dict):
                ltxt += " " + " ".join(str(x) for x in loc["address"].values() if isinstance(x, str))
            vw = venue_words(venue["venue"])
            if vw and not (vw & venue_words(ltxt + " " + str(d.get("name", "")))):
                continue
        g = event_to_gig(d, venue, base)
        if not g:
            continue
        k = (slugify(g["artist"]), g["date"])
        if k in seen:
            continue
        seen.add(k)
        gigs.append(g)
    return gigs[:80]


CARD_NOT_GIG = re.compile(r"\b(raffles?|members'? draws?|lucky draws?|meat tray|aerobics|line danc\w*|dance (school|academy|studio|showcase|recital|class(es)?)|"
                          r"presentation night|graduation|film (night|screening|festival)|movie night|cinema|screening|nt live|toddler|buffet|lunch|dinner|"
                          r"breakfast|brunch|markets?|burlesque|cabaret spectacular|podcast|salsa night|bachata|tarot|members' night|bingo|workshops?|"
                          r"(art|dance|yoga|cooking|music|craft|pottery) class(es)?|masterclass|exhibition|in conversation|author talk|scribbl\w*|"
                          r"book (club|launch)|poetry (night|slam|reading)|meditation|yoga|pilates|ballet school|eisteddfod|panto\w*|magic show|magician|circus|drag (show|queen|brunch|bingo)|"
                          r"comedy (night|show|gala|festival)|comedian|stand-?up comedy|improv|play reading|trivia|quiz|karaoke|open mic|open jam|jam night|jam session|life drawing|"
                          r"craft (fair|night|market)|colouring|coloring|coffee with|kids'? (show|disco|club|party|concert)|children's (show|concert)|school (holiday|concert|formal)|"
                          r"seminar|conference|expo|auction|tasting|degustation|wine (tasting|dinner|night|festival)|beer (tasting|dinner|festival)|"
                          r"christmas party|end of year party|function|wedding|swim|fun run|walking tour|charity walk|tour of|cooking|paint and sip|sip and paint)\b", re.I)


# arts centres, entertainment centres and stadiums list plenty of non-music (dance schools, sport, comedy,
# theatre), so their pages are left to Claude's reading rather than read from the layout
BROAD_VENUE = re.compile(r"performing arts|arts centre|arts center|entertainment centre|entertainment center|convention|"
                         r"civic|town hall|stadium|arena|cultural centre|community (arts|centre)|showground|racecourse|"
                         r"leagues|panthers|entertainment ?quarter|library|"
                         # cinemas: their session pages list films ("Avengers", "Jumanji") that read like act names
                         r"cinemas?|picture ?(?:house|theatre|palace)|drive-?in", re.I)
SPORT = re.compile(r"\b(v|vs\.?)\s+[A-Z]|\b(36ers|basketball|netball|football|soccer|cricket|rugby|afl|nrl|a-league|nbl|wwe|ufc)\b", re.I)


REGION_LISTING = re.compile(r"visit|experience|tourism|\.gov\.au|whatson|what-s-on|council|society|region|guide", re.I)
SHARED_URLS = set()   # listing pages used by more than one venue (filled in main)


def own_site(venue, base, html):
    """Is this the venue's own website? (its name in the web address or in the page title)"""
    words = venue_words(venue.get("venue", "")) | {w for w in re.findall(r"[a-z0-9]+", venue.get("venue", "").lower()) if len(w) >= 5}
    h = host(base).replace("-", "")
    if any(w in h for w in words):
        return True
    m = re.search(r"<title[^>]*>(.*?)</title>", html[:200000], re.I | re.S)
    t = norm_words(m.group(1)) if m else ""
    return bool(words) and sum(1 for w in words if w in t) >= max(1, (len(words) + 1) // 2)


def gigs_from_cards(html, venue, base):
    """Gigs from a page's repeated event cards (cards.py) when it has no structured event data.
    Stricter than structured data: also drops anything that sounds like a non-music event, and needs
    at least 2 good gigs on the page."""
    import cards
    if BROAD_VENUE.search(" ".join([venue.get("venue", "")] + list(venue.get("aliases") or []))) or BROAD_VENUE.search(host(base).replace(".", " ")):
        return []
    page = (venue.get("url") or base).split("?")[0].rstrip("/")
    if page in SHARED_URLS or REGION_LISTING.search(host(base)):
        return []   # a page listing many venues' gigs: can't tell which are at this venue
    if link_kind(base) != "seller" and not own_site(venue, base, html):
        return []   # someone else's gig guide (a radio station, a local paper): same problem
    try:
        found = cards.cards_from(html, base, TODAY, link_kind, urllib.parse.urljoin)
    except Exception:
        return []
    gigs, seen = [], set()
    for c in found:
        title = c["title"]
        title = re.sub(r"\s*\((copy|\d+)\)\s*$", "", title, flags=re.I)
        # "Yamba Bowls Club in Yamba, NSW Barnes Storm" -> "Barnes Storm"
        title = re.sub(r"^.{3,60}?\bin\s+[A-Z][\w ]+,\s*(NSW|VIC|QLD|SA|WA|TAS|NT|ACT)\s+", "", title)
        if title.endswith(("...", "…")):
            # cut-off title: use the event page's address instead ("/event/the-reytons-2/" -> "The Reytons")
            slug = next((u for u in c["links"] if host(u) == host(base)), "").rstrip("/").rsplit("/", 1)[-1]
            slug = re.sub(r"-\d+$|-20\d\d.*$", "", slug)
            title = slug.replace("-", " ").title() if re.fullmatch(r"[a-z0-9-]{4,80}", slug or "") else ""
        if re.fullmatch(r"(christmas|xmas|boxing|new year'?s|nye|australia|melbourne cup|anzac|easter|mother'?s|father'?s)\s*(day|eve|night|party|celebrations?)?( \d{4})?[!.]*", title.strip(), re.I):
            continue   # a date on the calendar, not a gig
        if not title or CARD_NOT_GIG.search(title) or SPORT.search(title):
            continue
        if not (TODAY <= c["date"] <= WINDOW_END):
            continue
        # a seller link is only trusted if it's clearly this card's: its address names the act, or it's
        # the card's only seller link (and the card is small), so a neighbour's ticket link is never borrowed
        sellers = [u for u in c["links"] if link_kind(u) == "seller"]
        tw = {w for w in re.findall(r"[a-z0-9]{4,}", title.lower())}
        seller = next((u for u in sellers if tw & set(re.findall(r"[a-z0-9]{4,}", urllib.parse.urlparse(u).path.lower()))), "")
        if not seller and len(sellers) == 1 and len(c["text"]) < 300 and \
                not re.search(r"[a-z]{4,}-[a-z]{4,}", urllib.parse.urlparse(sellers[0]).path):
            seller = sellers[0]   # an id-only link (e.g. Oztix /outlet/event/<id>) that is the card's only one
        detail = next((u for u in c["links"] if host(u) == host(base) and u.rstrip("/") != base.rstrip("/")), "")
        d = {"@type": "Event", "name": title, "startDate": c["date"].isoformat() + ("T" + c["time"] if c["time"] else ""),
             "url": detail or base}
        if seller:
            d["offers"] = {"url": seller}
        g = event_to_gig(d, venue, base)
        if not g:
            continue
        g["artist"] = re.sub(r"^[^\w(]+", "", g["artist"]).strip()   # leading emoji / bullets
        g["artist"] = re.sub(r"\.(png|jpe?g|gif|webp)$", "", g["artist"], flags=re.I).strip()
        if re.match(r"^(two|three|four|one|an?|the) of\b|^(australia|melbourne|sydney)'?s (best|finest|favourite)", g["artist"], re.I):
            continue   # a line of blurb, not an act
        if not g["artist"] or cards.GENERIC_TITLE.match(g["artist"]) or re.search(r"\$\s?\d", g["artist"]):
            continue
        k = (slugify(g["artist"]), g["date"])
        if k in seen:
            continue
        seen.add(k)
        g["reader"] = "cards"
        gigs.append(g)
    return gigs[:80] if len(gigs) >= 2 else []


def page_text(soup, base):
    for t in soup(["script", "style", "noscript", "svg", "iframe", "head"]):
        t.decompose()
    for a in soup.find_all("a", href=True):
        href = urllib.parse.urljoin(base, a["href"])
        if href.startswith("http"):
            a.append(f" <{href}>")
    txt = soup.get_text("\n")
    txt = re.sub(r"[ \t\r\f\v]+", " ", txt)
    txt = re.sub(r"\n\s*\n+", "\n", txt)
    return txt.strip()[:TEXT_LIMIT]


SKIP_PATHS = re.compile(r"^/(about|news|contact|faq|faqs|privacy|terms|search|past-tours|login|account|"
                        r"careers|jobs|media|accessibility|cookies|subscribe|sign-?up|cart|shop|merch|blog)(/|$)", re.I)


DATEISH = re.compile(r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\b|\b(mon|tue|wed|thu|fri|sat|sun)[a-z]*\b|"
                     r"\b\d{1,2}[/.-]\d{1,2}([/.-]\d{2,4})?\b|\b20\d\d-\d\d-\d\d\b", re.I)


def listing_hash(text):
    """Fingerprint of a page's gig listing: only the lines that look like they carry dates (and the line
    after each, usually the act), so menus, banners and ads changing don't count as a new listing."""
    import hashlib
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    keep = []
    for i, l in enumerate(lines):
        if DATEISH.search(l):
            keep.append(re.sub(r"<[^>]+>", "", l))
            if i + 1 < len(lines):
                keep.append(re.sub(r"<[^>]+>", "", lines[i + 1]))
    return hashlib.sha1("\n".join(keep).encode()).hexdigest()[:12] if keep else ""


def page_hash(text):
    """Fingerprint of a promoter page: its date lines (listing_hash) plus every ticket-seller link on it, so a
    new date, venue or ticket link counts as a change but menus and banners don't. Claude only re-reads changed pages."""
    import hashlib
    sellers = sorted({u for u in re.findall(r"<(https?://[^>]+)>", text) if link_kind(u) == "seller"})
    return hashlib.sha1((listing_hash(text) + "\n" + "\n".join(sellers)).encode()).hexdigest()[:12]


# Link shorteners promoters use for their Tickets buttons. The seller check follows them so the real
# seller page can replace the short link (apply.py), and checks those first.
SHORT_HOSTS = ("frntr.co", "untld.group", "bit.ly", "tinyurl.com", "ow.ly", "rebrand.ly")


def same_site_links(soup, base, pattern):
    out = []
    bh = host(base)
    for a in soup.find_all("a", href=True):
        u = urllib.parse.urljoin(base, a["href"]).split("#")[0]
        path = urllib.parse.urlparse(u).path
        if host(u) == bh and re.search(pattern, path, re.I) and not SKIP_PATHS.search(path) \
                and u.rstrip("/") != base.rstrip("/") and not re.search(r"\.(jpg|png|pdf|css|js)$", path, re.I):
            if u not in out:
                out.append(u)
    return out


# ---------------------------------------------------------------- listings split over several pages (Dec 2026)
# Arts centres and council venues (OpenCities sites: Frankston, Karralyka, PACC, Glasshouse...), Drupal sites
# (Bendigo's Ulumbarra) and MATO show only page 1 of N. Follow "next page" links / buttons, up to MAX_PAGES pages,
# and add each page to the same page copy (marked "----- PAGE n <url> -----").
MAX_PAGES = int(os.environ.get("MAX_PAGES", "10"))
PAGE_PARAM = re.compile(r"^(\w*page\w*|pg|p|paged|pageindex|pagenum|start)$", re.I)
NEXT_WORDS = re.compile(r"\bnext\b|›|»|→|load more|show more|see (all|every|more)|more (dates|events|shows|gigs)", re.I)


def page_num(u):
    """The page number in a listing address (?page=2, ?upcomingPage=2, /page/2/), or None."""
    q = urllib.parse.parse_qs(urllib.parse.urlparse(u).query)
    for k, vals in q.items():
        if PAGE_PARAM.match(k) and vals and vals[0].isdigit():
            return int(vals[0])
    m = re.search(r"/page/(\d+)/?$", urllib.parse.urlparse(u).path)
    return int(m.group(1)) if m else None


def form_data(form, button):
    """What the browser would send when this form's button is pressed (ASP.NET keeps the page state in hidden fields)."""
    data = []
    for el in form.find_all(["input", "select", "textarea"]):
        name = el.get("name")
        if not name or el.has_attr("disabled"):
            continue
        if el.name == "select":
            opt = el.find("option", selected=True) or el.find("option")
            data.append((name, (opt.get("value") if opt and opt.get("value") is not None else (opt.get_text() if opt else ""))))
        elif el.name == "textarea":
            data.append((name, el.get_text()))
        else:
            t = (el.get("type") or "text").lower()
            if t in ("submit", "button", "image", "reset", "file"):
                continue
            if t in ("checkbox", "radio") and not el.has_attr("checked"):
                continue
            data.append((name, el.get("value", "")))
    data.append((button["name"], button.get("value", "")))
    return data


def next_page(html, cur, page_no):
    """How to get the next page of a listing: ("GET", url, None) / ("POST", url, form data) / None."""
    soup = BeautifulSoup(html, "lxml")
    for el in soup.find_all(["a", "link"], href=True):
        rel = [x.lower() for x in (el.get("rel") or [])]
        if "next" in rel:
            u = urllib.parse.urljoin(cur, el["href"]).split("#")[0]
            if host(u) == host(cur) and page_num(u) is not None and u.rstrip("/") != cur.rstrip("/"):
                return ("GET", u, None)
    cands = []
    for a in soup.find_all("a", href=True):
        href = a["href"].strip()
        if not href or href.startswith(("#", "javascript", "mailto", "tel")):
            continue
        u = urllib.parse.urljoin(cur, href).split("#")[0]
        if host(u) != host(cur) or u.rstrip("/") == cur.rstrip("/"):
            continue
        n = page_num(u)
        if n is None or urllib.parse.urlparse(u).path.rstrip("/") != urllib.parse.urlparse(cur).path.rstrip("/") and "/page/" not in u:
            continue
        label = " ".join([a.get_text(" ", strip=True), a.get("aria-label") or "", a.get("title") or ""]).lower()
        cands.append((u, n, label))
    for u, n, label in cands:
        if NEXT_WORDS.search(label):
            return ("GET", u, None)
    for u, n, label in cands:
        if re.search(rf"(^|\D){page_no + 1}(\D|$)", label):
            return ("GET", u, None)
    btn = soup.find("input", attrs={"type": re.compile("submit", re.I), "value": re.compile(r"^\s*next(\s+page)?\s*[›»>]?\s*$", re.I)})
    if btn and btn.get("name") and not btn.has_attr("disabled"):
        form = btn.find_parent("form")
        if form is not None:
            return ("POST", urllib.parse.urljoin(cur, form.get("action") or cur), form_data(form, btn))
    return None


def follow_pages(v, url, html, mode):
    """Pages 2..N of a venue's listing. Returns (gigs, [text of each page], pages read in all)."""
    gigs, texts, seen = [], [], {url.rstrip("/")}
    hashes = {listing_hash(page_text(BeautifulSoup(html, "lxml"), url))}
    cur, page_no = url, 1
    while page_no < MAX_PAGES:
        try:
            nxt = next_page(html, cur, page_no)
        except Exception:
            nxt = None
        if not nxt:
            break
        method, u, data = nxt
        if method == "GET" and u.rstrip("/") in seen:
            break
        seen.add(u.rstrip("/"))
        code, final, h2, err = get(u, data=data)
        if not h2 or not (200 <= code < 400):
            break
        txt = page_text(BeautifulSoup(h2, "lxml"), final)
        hsh = listing_hash(txt)
        if not hsh or hsh in hashes:
            break   # the same page again (or no dates on it): stop
        hashes.add(hsh)
        page_no += 1
        texts.append(f"----- PAGE {page_no} <{final if method == 'GET' else u}> -----\n{txt}")
        soup2 = BeautifulSoup(h2, "lxml")
        found = events_from(soup2, v, final) if mode != "cards" else []
        if not found and mode != "structured" and link_kind(final) not in ("listing", "resale"):
            found = gigs_from_cards(h2, v, final)
            for g in found:
                g.setdefault("reader", "cards")
        gigs += found
        html, cur = h2, (final if method == "GET" else cur)
    return gigs, texts, page_no


def merge_pages(r, v, html, final):
    """Add a listing's later pages to the venue's result (gigs and page copy)."""
    mode = "structured" if r["gigs"] and r.get("reader") != "cards" else ("cards" if r["gigs"] else "")
    more, texts, n = follow_pages(v, final, html, mode)
    if n <= 1:
        return
    r["pages"] = n
    have = {(slugify(g["artist"]), g["date"]) for g in r["gigs"]}
    for g in more:
        k = (slugify(g["artist"]), g["date"])
        if k not in have:
            have.add(k)
            r["gigs"].append(g)
    r["gigs"] = r["gigs"][:150]
    if r["gigs"] and not r.get("reader") and all(g.get("reader") == "cards" for g in r["gigs"]):
        r["reader"] = "cards"
    r["text"] = (r.get("text", "") + "\n\n" + "\n\n".join(texts))[:TEXT_LIMIT * 4]


# ---------------------------------------------------------------- rendering (pages built by script)

def render_pages(urls):
    """Load pages in a real (headless) browser. Returns {url: html}."""
    if not urls:
        return {}
    try:
        import asyncio
        from playwright.async_api import async_playwright
    except Exception:
        return {}
    out = {}

    async def run():
        async with async_playwright() as p:
            b = await p.chromium.launch()
            ctx = await b.new_context(user_agent=UA, locale="en-AU", timezone_id="Australia/Sydney")
            sem = asyncio.Semaphore(6)

            async def one(u):
                async with sem:
                    if time.time() - STARTED > BUDGET:
                        return
                    page = await ctx.new_page()
                    try:
                        await page.goto(u, timeout=25000, wait_until="domcontentloaded")
                        try:
                            await page.wait_for_load_state("networkidle", timeout=8000)
                        except Exception:
                            pass
                        out[u] = await page.content()
                    except Exception:
                        pass
                    finally:
                        await page.close()

            await asyncio.gather(*(one(u) for u in urls[:MAX_RENDER]))
            # (each page has its own timeout; the whole batch is bounded by MAX_RENDER)
            await b.close()

    try:
        asyncio.run(run())
    except Exception as e:
        print("render failed:", e)
    return out


# ---------------------------------------------------------------- main

def save(rel, text):
    path = os.path.join(OUT, "cache", rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def main():
    os.makedirs(OUT, exist_ok=True)
    venues = json.load(open(os.path.join(REPO, "data/venue_sources.json")))
    started = time.time()
    results = {"run": dt.datetime.now(SYD).isoformat(timespec="minutes"), "today": TODAY.isoformat(),
               "venues": {}, "promoters": {}, "sellers": {}}
    raw_samples = defaultdict(int)

    # ---- ticket-seller sweeps first: everything the sellers are selling, matched to venues (sweep.py)
    eb_events = {}   # Eventbrite organiser page -> its events (read through the API in the sweep)
    if os.environ.get("NO_SWEEPS") != "1":
        try:
            import sweep as SW
            events, rep = SW.sweep(REPO, save)
            results["sweep_events"], results["sweep_report"] = events, rep
            eb_events = dict(SW.EB_VENUE_EVENTS)
            print("sweeps:", json.dumps({k: v for k, v in rep.items() if k != "events"})[:3000])
        except Exception as e:  # a broken sweep must never stop the venue fetch
            import traceback
            traceback.print_exc()
            results["sweep_report"] = {"error": repr(e)}

    todo = [(i, v) for i, v in enumerate(venues) if v.get("url") and v.get("status") != "closed"]
    from collections import Counter
    for u, n in Counter(v["url"].split("?")[0].rstrip("/") for _, v in todo).items():
        if n > 1:
            SHARED_URLS.add(u)
    # start somewhere different each run, so if a run runs out of time it isn't always the same venues missed
    if todo:
        off = (int(time.time() // 3600) * 97) % len(todo)
        todo = todo[off:] + todo[:off]

    def eventbrite_venue(i, v, recs):
        """A venue whose listing is its Eventbrite organiser page: its gigs come from the API (see sweep.py)."""
        url = v["url"]
        gigs, lines = [], []
        for e in sorted(recs, key=lambda x: x["start"]):
            g = event_to_gig({"@type": "MusicEvent", "name": e["name"], "startDate": e["start"], "url": e["url"]}, v, url)
            if g:
                gigs.append(g)
            lines.append(f'{e["start"].replace("T", " ")}  {e["name"]}\n<{e["url"]}>')
        text = "Upcoming events on this Eventbrite organiser page (read through the Eventbrite API)\n\n" + \
            ("\n\n".join(lines) if lines else "No upcoming music events listed.")
        return {"index": i, "venue": v["venue"], "city": v.get("city", ""), "url": url, "http": 200, "bytes": len(text),
                "error": "", "gigs": gigs, "rendered": False, "reader": "eventbrite api", "text": text, "html": ""}

    def do_venue(item):
        i, v = item
        url = v["url"]
        if url in eb_events:
            return eventbrite_venue(i, v, eb_events[url])
        code, final, html, err = get(url)
        r = {"index": i, "venue": v["venue"], "city": v.get("city", ""), "url": url, "http": code,
             "bytes": len(html), "error": err, "gigs": [], "rendered": False}
        if html and 200 <= code < 400:
            soup = BeautifulSoup(html, "lxml")
            r["gigs"] = events_from(soup, v, final)
            if not r["gigs"] and link_kind(final) not in ("listing", "resale"):
                r["gigs"] = gigs_from_cards(html, v, final)
                r["reader"] = "cards" if r["gigs"] else ""
            r["text"] = page_text(BeautifulSoup(html, "lxml"), final)
            r["html"] = html if (not r["gigs"]) else ""
            merge_pages(r, v, html, final)
        return r

    pace_hosts([v["url"] for _, v in todo])
    with cf.ThreadPoolExecutor(24) as ex:
        vres = list(ex.map(do_venue, todo))

    # Pages that came back nearly empty or without events are often built by script: load those in a browser.
    need = [r for r in vres if not r["gigs"] and r["http"] == 200 and (link_kind(r["url"]) != "listing" or (is_guide(r["url"]) and not re.search(r"tasguide|pubsandevents", r["url"])))
            and r.get("reader") != "eventbrite api"]
    need.sort(key=lambda r: (0 if any(x in r["url"] for x in ("oztix", "humanitix", "tixel", "moshtix", "dice.fm", "eventbrite")) else 1))
    rendered = render_pages([r["url"] for r in need])
    for r in need:
        html = rendered.get(r["url"])
        if not html:
            continue
        v = venues[r["index"]]
        soup = BeautifulSoup(html, "lxml")
        gigs = events_from(soup, v, r["url"])
        if not gigs and link_kind(r["url"]) not in ("listing", "resale"):
            gigs = gigs_from_cards(html, v, r["url"])
            r["reader"] = "cards" if gigs else ""
        txt = page_text(BeautifulSoup(html, "lxml"), r["url"])
        r["rendered"] = True
        if gigs or len(txt) > len(r.get("text", "")):
            r["gigs"], r["text"], r["http"], r["error"] = gigs, txt, 200, ""
            r["html"] = html if not gigs else ""
            r.pop("pages", None)
            merge_pages(r, v, html, r["url"])

    for r in vres:
        key = f'{slugify(r["venue"])}-{slugify(r["city"])}'
        txt = r.pop("text", "")
        html = r.pop("html", "")
        r["hash"] = listing_hash(txt) if txt else ""
        if txt:
            save(f"venues/{key}.txt", f'{r["venue"]} ({r["city"]})\nSOURCE: {r["url"]}\nFETCHED: {results["run"]}\n\n{txt}')
        h = host(r["url"])
        if html and raw_samples[h] < 2:
            raw_samples[h] += 1
            save(f"raw/{slugify(h)}-{raw_samples[h]}.html", html[:300_000])
        r["cache"] = f"venues/{key}.txt" if txt else ""
        results["venues"][str(r["index"])] = r

    # ---- promoters: their tours page plus each tour page linked from it
    ppath = os.path.join(REPO, "data/promoters.json")
    promoters = json.load(open(ppath)) if os.path.exists(ppath) else []

    pat = lambda p: p.get("link_pattern") or r"tour|event|show|live|concert|artist"
    first = {}
    for p in promoters:
        if p.get("tours_url"):
            first[p["tours_url"]] = get(p["tours_url"])
    thin = [u for u, (c, f, h, e) in first.items()
            if len(same_site_links(BeautifulSoup(h or "", "lxml"), f, r".")) < 5]
    for u, h in render_pages(thin).items():
        first[u] = (200, u, h, "")

    def do_promoter(p):
        url = p.get("tours_url") or ""
        res = {"name": p.get("name"), "url": url, "pages": []}
        if not url:
            return res
        code, final, html, err = first[url]
        res.update(http=code, error=err)
        if not html:
            return res
        soup = BeautifulSoup(html, "lxml")
        links = same_site_links(soup, final, pat(p))[:80]
        res["links_found"] = len(links)
        res["cache"] = f"promoters/{slugify(p.get('name', 'x'))}/_tours.txt"
        listing = page_text(soup, final)
        res["hash"] = page_hash(listing)
        save(res["cache"], f"{p.get('name')} tours page\nSOURCE: {url}\n\n" + listing)
        for u in links:
            c2, f2, h2, e2 = get(u)
            if not h2:
                res["pages"].append({"url": u, "http": c2, "error": e2})
                continue
            s2 = BeautifulSoup(h2, "lxml")
            rel = f"promoters/{slugify(p.get('name', 'x'))}/{slugify(urllib.parse.urlparse(u).path)}.txt"
            txt = page_text(s2, f2)
            save(rel, f"SOURCE: {u}\n\n" + txt)
            has_seller = any(link_kind(x) == "seller" for x in re.findall(r"<(https?://[^>]+)>", txt))
            res["pages"].append({"url": u, "http": c2, "cache": rel, "thin": len(txt) < 1500 or not has_seller,
                                 "hash": page_hash(txt)})
        return res

    with cf.ThreadPoolExecutor(6) as ex:
        for res in ex.map(do_promoter, promoters):
            results["promoters"][res.get("name") or res.get("url")] = res
    thin_pages = [pg for res in results["promoters"].values() for pg in res["pages"] if pg.get("thin")]
    for u, h in render_pages([pg["url"] for pg in thin_pages][:300]).items():
        pg = next(x for x in thin_pages if x["url"] == u)
        txt = page_text(BeautifulSoup(h, "lxml"), u)
        save(pg["cache"], f"SOURCE: {u}\n(rendered in a browser)\n\n" + txt)
        pg["thin"] = False
        pg["hash"] = page_hash(txt)

    # ---- ticket-seller pages: sold out / cancelled for tour dates and found gigs
    sellers = []
    tours = json.load(open(os.path.join(REPO, "data/tours.json")))
    for t in tours:
        for row in t.get("dates", []):
            if len(row) > 3 and isinstance(row[3], str) and row[3].startswith("http") and row[0] >= TODAY.isoformat():
                sellers.append(row[3])
    refreshed = {r["index"] for r in vres if r["gigs"]}
    vkey = {(v["venue"], v.get("city", "")): i for i, v in enumerate(venues)}
    for g in json.load(open(os.path.join(REPO, "data/gigs_found.json"))):
        if g.get("date", "") >= TODAY.isoformat() and link_kind(g.get("url", "")) == "seller" \
                and vkey.get((g.get("venue"), g.get("city"))) not in refreshed:
            sellers.append(g["url"])
    sellers = list(dict.fromkeys(sellers))
    # short links first (they get swapped for the real seller page, so this list shrinks), then rotate the rest by day
    short = [u for u in sellers if host(u) in SHORT_HOSTS]
    rest = [u for u in sellers if host(u) not in SHORT_HOSTS]
    if len(sellers) > MAX_SELLER_CHECKS:
        off = (TODAY.toordinal() * MAX_SELLER_CHECKS) % max(len(rest), 1)
        rest = rest[off:] + rest[:off]
    sellers = (short + rest)[:MAX_SELLER_CHECKS]

    def do_seller(u):
        code, final, html, err = get(u, timeout=20)
        r = {"http": code, "error": err, "status": ""}
        if final and final.split("#")[0] != u:
            r["final"] = final.split("#")[0]  # where a short link really goes
        if html and code == 200:
            soup = BeautifulSoup(html, "lxml")
            evs = [d for b in jsonld_blocks(soup) for d in _walk(b) if isinstance(d, dict) and is_event(d)]
            if evs:
                st = str(evs[0].get("eventStatus", "")).rsplit("/", 1)[-1]
                av = availability(evs[0].get("offers"))
                r["status"] = "cancelled" if st == "EventCancelled" else "soldout" if av == "SoldOut" else "onsale" if av else "listed"
        elif code in (404, 410):
            r["status"] = "gone"
        return u, r

    with cf.ThreadPoolExecutor(16) as ex:
        for u, r in ex.map(do_seller, sellers):
            results["sellers"][u] = r

    # venue suggestions sent in through the site (Claude's venue task reviews them)
    c, f, h, e = get("https://livelouder.com.au/data/venue-suggestions.json")
    if h and c == 200:
        save("venue-suggestions.json", h)

    results["not_gigs_skipped"] = gigclean.LOG
    results["names_fixed"] = gigclean.RENAMED
    results["seconds"] = int(time.time() - started)
    json.dump(results, open(os.path.join(OUT, "results.json"), "w"), ensure_ascii=False)
    print(f"fetched {len(vres)} venues, {len(promoters)} promoters, {len(sellers)} seller pages in {results['seconds']}s")


if __name__ == "__main__":
    main()
