"""Gig tidying shared by the venue reader (fetch.py) and the seller sweeps (apply.py), added 7 Dec 2026.

Moves into the program the fixes the venue gig finder task used to make by hand every run:
  - not_gig(): events that aren't live music gigs (word list in data/not_gigs.json) and festivals from
    data/festivals.json listed as a gig at some other venue
  - pre_title() / finalize(): act names ("X Presents", "live at <venue>", "|| 6 FEB 6:00pm", NYE nights,
    "A & B + C", "Feat:", tour names left in, ALL CAPS)
  - dedupe(): near-duplicates at one venue on one date
Everything skipped or dropped is logged in LOG (written to index.json on the fetch-cache branch).
"""
import json
import os
import re
import sys
import urllib.parse

REPO = sys.argv[1] if len(sys.argv) > 1 else "."
LOG = []          # [{"title", "venue", "city", "why"}] events skipped as not-gigs
RENAMED = []      # [{"from", "to", "venue"}] name fixes (sample, for checking)
_seen_log = set()


def _load(name, default):
    try:
        return json.load(open(os.path.join(REPO, "data", name)))
    except Exception:
        return default


def _phrase_rx(phrases):
    ps = sorted({p.strip().lower() for p in phrases if p and p.strip()}, key=len, reverse=True)
    if not ps:
        return None
    alt = "|".join(r"\s+".join(re.escape(w) for w in p.split()) for p in ps)
    return re.compile(r"(?<![\w'])(" + alt + r")(?![\w'])", re.I)


_cfg = _load("not_gigs.json", {})
NOT_GIGS = _phrase_rx(_cfg.get("phrases", []))
ALLOW = {re.sub(r"\s+", " ", a.strip().lower()) for a in _cfg.get("allow", [])}


def _fest_key(name):
    n = re.sub(r"\b(19|20)\d\d(/\d\d)?\b|\b\d{1,2}(st|nd|rd|th)\b", " ", name or "")
    n = re.sub(r"\s*:.*$", "", n)
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9&' ]", " ", n.lower())).strip()


FESTIVALS = []    # (regex for the festival's name, site words or None for town-wide festivals, name)
for _f in _load("festivals.json", []):
    _k = _fest_key(_f.get("name", ""))
    if len(_k.replace(" ", "")) < 8 or len(_k.split()) < 2:
        continue      # short one-word names ("Sonder", "Festivale") would catch real gigs
    _specific = [str(d[2]) for d in _f.get("dates", []) if len(d) > 2 and not re.match(r"(venues?|various|venue to be|tbc|tba)\b", str(d[2]), re.I)]
    _words = {w for w in re.findall(r"[a-z0-9]{4,}", " ".join(_specific).lower())} - {"park", "centre", "street", "hotel", "club", "site", "festival"}
    FESTIVALS.append((re.compile(r"(?<!\w)" + r"\s+".join(re.escape(w) for w in _k.split()) + r"(?!\w)", re.I),
                      _words if _specific else None, _f.get("name", "")))
SIDE_EVENT = re.compile(r"\b(after ?party|after ?parties|pre-?party|warm[- ]?up|side ?shows?|official after)\b", re.I)
FEST_FILLER = re.compile(r"\b(the|presents?|tickets?|ticket|day|days|pass|passes|weekend|festival|fest|at|official|"
                         r"(19|20)\d\d(/\d\d)?|ga|general admission|vip|session|sessions|\d+)\b|[^a-z0-9]+", re.I)


def log(title, venue, why):
    k = (title, venue.get("venue", ""), why)
    if k in _seen_log:
        return
    _seen_log.add(k)
    LOG.append({"title": title[:120], "venue": venue.get("venue", ""), "city": venue.get("city", ""), "why": why})


MOVED = re.compile(r"^\s*(?:show|gig|event|this show)?\s*(?:has\s+)?(?:been\s+)?(?:moved|relocated)\s+to\s+(?:the\s+)?(.+?)\s*[:!\-–|]\s*(.+)$", re.I)


def moved_here(t, venue):
    """"Show moved to the Triffid: <Act>" listed AT the Triffid is the real gig (the act's name follows)."""
    m = MOVED.match(t or "")
    return bool(m) and any(re.search(r"(?<!\w)" + vn + r"(?!\w)", m.group(1), re.I) for vn in _venue_rx(venue)[:1])


# image captions/file names a card-style page offers as the event's name ("Ca208500 Edit", "santana graphic",
# "Ladies in Jazz Placeholder", "closed easter", "Merry brassmas header", "tina b&w")
IMAGE_NAME = re.compile(r"\b(placeholder|(?<!double )header|screenshot|hi-?res|high-?res|highres|landscape|promo ?pic|main photo|press shot|"
                        r"graphic|thumbnail|banner|b&w|bw|hq|jpe?g|png|webp|img|dsc|edit)\.?$|"
                        r"\.(jpe?g|png|webp)\b|^(img|dsc|ca|pcc)[ _-]?\d{3,}|^closed\b|\b\d{6,}\b", re.I)


def not_gig(title, venue):
    """Why this event isn't a live music gig at this venue ("" if it is one)."""
    t = re.sub(r"\s+", " ", (title or "").strip())
    if not t or t.lower() in ALLOW:
        return ""
    if IMAGE_NAME.search(t):
        return "looks like an image name, not an act"
    if moved_here(t, venue):
        t = MOVED.match(t).group(2)
    if NOT_GIGS:
        # ignore the venue's own name ("Regatta Point") and asides in brackets ("(+ Dance Workshop!)")
        bare = re.sub(r"\([^)]*\)", " ", t) if not re.fullmatch(r"\(.*\)", t) else t
        for vn in _venue_rx(venue)[:1]:
            bare = re.sub(r"(?<!\w)" + vn + r"(?!\w)", " ", bare, flags=re.I)
        m = NOT_GIGS.search(bare)
        if m:
            return f"not a gig: \"{m.group(1).lower()}\""
    vwords = {w for w in re.findall(r"[a-z0-9]{4,}", (venue.get("venue", "") + " " + venue.get("city", "")).lower())}
    for rx, site_words, fname in FESTIVALS:
        if not rx.search(t) or SIDE_EVENT.search(t):
            continue
        if site_words is None:
            # held at venues all over town (Tamworth, Dark Mofo): only the bare festival name is dropped,
            # "Tamworth Country Music Festival: Kasey Chambers" is a real gig
            if not FEST_FILLER.sub("", rx.sub("", t)):
                return f"festival name with no act: {fname}"
        elif not (site_words & vwords):
            return f"festival listed at another venue: {fname}"
    return ""


# ---------------------------------------------------------------- names

MONTH = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?"
TIME_RX = re.compile(r"\b(\d{1,2})(?:[:.](\d\d))?\s*(am|pm)\b", re.I)
DATE_TIME_PART = re.compile(r"^(?:(?:mon|tue|wed|thu|fri|sat|sun)[a-z]*\.?,?\s*)?(?:\d{1,2}(?:st|nd|rd|th)?\s+" + MONTH +
                            r"(?:\s+20\d\d)?|" + MONTH + r"\s+\d{1,2}(?:st|nd|rd|th)?(?:,?\s+20\d\d)?|\d{1,2}[./]\d{1,2}(?:[./]\d{2,4})?)?"
                            r"[\s,@-]*(?:\d{1,2}(?:[:.]\d\d)?\s*(?:am|pm)(?:\s*[-–]\s*\d{1,2}(?:[:.]\d\d)?\s*(?:am|pm))?)?\s*$", re.I)
ACRONYMS = {"DJ", "MC", "UK", "US", "USA", "NZ", "AU", "NYE", "AC/DC", "INXS", "ABBA", "KISS", "UB40", "ELO", "REM", "R.E.M.",
            "AFI", "MGMT", "RnB", "R&B", "II", "III", "IV", "EP", "LP", "TV", "SBTRKT", "DMA'S", "DMAS", "LCD", "BBQ", "XO",
            "WAAX", "ZZ", "TOOL", "RÜFÜS", "DU", "SOL", "CHVRCHES", "MØ", "BTS", "SZA", "PNAU", "IDLES", "MUNA", "ADÉLA"}
SMALL = {"of", "and", "the", "a", "an", "in", "on", "at", "to", "for", "with", "vs", "by", "or"}


def caps(s):
    """ALL CAPS names to normal capitals, keeping short acronyms (AC/DC, INXS, DJ, C.O.F.F.I.N)."""
    s = (s or "").strip()
    letters = re.sub(r"[^A-Za-zÀ-ÿ]", "", s)
    if not letters or not s.upper() == s or s.lower() == s:
        return s
    if len(s.split()) < 3:
        return s      # one or two words in capitals are usually the act's own styling (DVRKWORLD, PEKING DUK): leave them
    out = []
    for i, w in enumerate(s.split(" ")):
        core = w.strip("()[]\"'‘’“”,.!?:")
        if core.upper() in ACRONYMS or re.fullmatch(r"(?:[A-Z]\.){2,}[A-Z]?\.?", core) or "/" in core or re.search(r"\d", core):
            out.append(w)
            continue
        lw = w.lower()
        if i and lw in SMALL:
            out.append(lw)
            continue
        t = lw[:1].upper() + lw[1:]
        t = re.sub(r"(?<=[-(\"'‘“])([a-z])", lambda m: m.group(1).upper(), t)       # Hip-Hop, (Live)
        t = re.sub(r"^(Mc)([a-z])", lambda m: m.group(1) + m.group(2).upper(), t)
        t = re.sub(r"(['’])S\b", r"\1s", t)
        out.append(t)
    return " ".join(out)


PLACES = {"sydney", "melbourne", "brisbane", "perth", "adelaide", "hobart", "canberra", "darwin", "newcastle", "wollongong",
          "geelong", "gold", "coast", "sunshine", "cairns", "townsville", "launceston", "toowoomba", "ballarat", "bendigo",
          "fremantle", "byron", "bay", "nsw", "vic", "qld", "wa", "sa", "tas", "nt", "act", "australia", "aus", "tour"}


def slug_act(url, venue=None):
    """The act's name from an event address: ".../debaser-presents-slow-down-soldier-tickets-123" -> "Slow Down Soldier"."""
    path = urllib.parse.unquote(urllib.parse.urlparse(url or "").path.lower())
    m = re.search(r"presents?[-_](.+)$", path)
    if not m:
        return ""
    s = m.group(1).split("/")[0]
    s = re.sub(r"(^|[-_])(tickets?|event|events|live|at|in|the-[a-z]+-hotel|w|with)([-_].*)?$", "", s)
    s = re.sub(r"[-_]((19|20)\d\d|\d{1,2}(st|nd|rd|th)?[-_](jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*|"
               r"(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*[-_]\d{1,2}).*$", "", s)
    s = re.sub(r"[-_]\d+$", "", s)
    words = [w for w in re.split(r"[-_]+", s) if w]
    places = PLACES | set(re.findall(r"[a-z]+", ((venue or {}).get("city", "") + " " + (venue or {}).get("suburb", "")).lower()))
    while len(words) > 1 and words[-1] in places:
        words.pop()
    if not words or len(words) > 6 or not re.search(r"[a-z]{2,}", s):
        return ""
    return " ".join(w if i and w in SMALL else w.capitalize() for i, w in enumerate(words))


def _venue_rx(venue):
    words = [w for w in re.findall(r"[a-z0-9']+", (venue.get("venue", "") or "").lower()) if w not in ("the", "hotel", "bar", "club")]
    names = []
    if words:
        names.append(r"\s+".join(re.escape(w) for w in words))
    if venue.get("city"):
        names.append(re.escape(venue["city"].lower()))
    if venue.get("suburb"):
        names.append(re.escape(venue["suburb"].lower()))
    return names


PERSON_RX = re.compile(r"(?:(?:Mc|Mac|O['’])?[A-Z][a-zà-ÿ'’-]+\s+){1,2}(?:Mc|Mac|O['’])?[A-Z][a-zà-ÿ'’-]+")
PROMOTER_RX = re.compile(r"\b(productions?|promotions?|presents|music|entertainment|events?|records|club|collective|touring|"
                         r"tours|live|group|agency|bookings|sounds?|nights?|society|festival|radio|fm)\b", re.I)
TRIBUTE_RX = re.compile(r"\b(tribute|experience|show|revisited|songs of|the music of|celebrat\w*|anniversary)\b", re.I)


def _venue_words(venue):
    """Distinctive words of the venue's name, town and suburb (for "<Act> live at <venue>")."""
    ws = set(re.findall(r"[a-z0-9']+", " ".join([venue.get("venue", "") or "", venue.get("city", "") or "", venue.get("suburb", "") or ""]).lower()))
    return {w for w in ws if len(w) >= 3} - {"the", "hotel", "bar", "club", "and", "pub", "room", "live", "music"}


def pre_title(title, venue, url=""):
    """Tidy an event name before the act is split out. Returns (title, time) or (None, why) to drop it."""
    t = re.sub(r"\s+", " ", (title or "").strip())
    time = ""
    if moved_here(t, venue):
        t = MOVED.match(t).group(2)
    # "SHOW || 6 FEB 6:00pm" / "SHOW | 6:00pm": a date/time tacked on after a bar
    parts = re.split(r"\s*\|\|\s*|\s+\|\s+", t)
    if len(parts) > 1:
        keep = [p for p in parts if not DATE_TIME_PART.fullmatch(p.strip())]
        dropped = [p for p in parts if p not in keep]
        for p in dropped:
            m = TIME_RX.search(p)
            if m and not time:
                h, mi, ap = int(m.group(1)), int(m.group(2) or 0), m.group(3).lower()
                if 1 <= h <= 12:
                    time = f"{(h % 12) + (12 if ap == 'pm' else 0):02d}:{mi:02d}"
        if keep:
            t = " | ".join(keep)
    # "Live at <venue>: <Act>" -> the act after the colon
    m = re.match(r"^live\s+(?:at|@|in)\b[^:]{2,60}:\s*(.{2,})$", t, re.I)
    if m:
        t = m.group(1)
    # "<Act> live at <venue>", "<Act> @ <venue>", "<Act> at The <venue>": only cut when what follows names THIS
    # venue or town, and never when it's a tribute/show ("AC/DC Live at Donington tribute", "Eagles Live at the
    # Forum" are album shows, and cutting them would make a tribute look like the real band)
    vwords = _venue_words(venue)
    m = re.search(r"\s*[-–:|]?\s*\blive\s+(?:at|@|in)\b(.*)$", t, re.I)
    if m and m.start() >= 2 and not TRIBUTE_RX.search(m.group(1)) and vwords & set(re.findall(r"[a-z0-9']+", m.group(1).lower())):
        t = t[:m.start()]
    for vn in _venue_rx(venue):
        m = re.search(r"\s+(?:@|at)\s+(?:the\s+)?(?:" + vn + r")\b.*$", t, re.I)
        if m and m.start() >= 2 and not TRIBUTE_RX.search(t[m.start():]):
            t = t[:m.start()]
            break
    # "<Promoter> Presents: <Act>" / "<Promoter> Presents" (act only in the address)
    m = re.match(r"^(.{2,60}?)\s+(presents?)\s*[:\-–…]*\s*(.*)$", t, re.I)
    if m and not re.search(r"\bpresented\b", t, re.I):
        rest = m.group(3).strip(" .…'\"‘’“”-–:")
        if m.group(2).lower() == "present" and re.search(r"\s(&|and)\s", m.group(1)):
            t = m.group(1)    # "Deborah Conway & Willy Zygier Present: Songs You Can Trust": the acts are presenting
        elif PERSON_RX.fullmatch(m.group(1).strip()) and not PROMOTER_RX.search(m.group(1)):
            pass      # "Richard Pavlidis presents 100 Years of Coltrane": a person presenting their own show
                      # (common on jazz and cabaret bills), so the name before "presents" is the act: keep it all
        elif TRIBUTE_RX.search(rest) or re.search(r"\b\d+(st|nd|rd|th)\b|\b(rumours|ladies of|legends of|greatest hits)\b", rest, re.I):
            pass      # "Dreams Presents Fleetwood Mac Rumours 50th": the presenter is the (tribute) act; cutting
                      # it would make the show look like the real Fleetwood Mac, so keep the whole name
        elif len(re.sub(r"[^A-Za-z0-9]", "", rest)) >= 2:
            t = rest
        else:
            act = slug_act(url, venue)
            if act:
                t = act
            else:
                return None, "\"presents\" night with no named act"
    # "TRIO Feat: Peter Northcote, Brydon Stace & Bronwyn Mulcahy" -> the named players
    m = re.match(r"^(.{2,40}?)\s+feat(?:uring|\.)?\s*:\s*(.+)$", t, re.I)
    if m:
        t = m.group(2).strip()
        acts = [a.strip() for a in re.split(r"\s*,\s*|\s+&\s+|\s+and\s+", t) if a.strip()]
        if len(acts) > 1:
            t = acts[0] + " + " + ", ".join(acts[1:])
    # "'Feels Like Home' AUST & NZ TOUR 2027, Central Coast": only a tour name, no act
    if re.match(r"^['‘\"“][^'’\"”]+['’\"”]\s*.*\btour\b", t, re.I):
        return None, "tour name with no act"
    # "PEKING DUK Paradise Tour" -> the ALL CAPS act before a mixed-case tour name
    m = re.match(r"^((?:[A-Z0-9][A-Z0-9'’&./!-]*\s+){0,4}[A-Z0-9][A-Z0-9'’&./!-]+)\s+((?:[A-Z][a-z'’]+\s+){1,5})(?i:world\s+|australian\s+|aus\s+|national\s+)?(?i:tour)\b.*$", t)
    if m and m.group(1).upper() == m.group(1) and len(re.sub(r"[^A-Z]", "", m.group(1))) >= 2:
        t = m.group(1)
    t = re.sub(r"\s*,\s*(?:" + "|".join(_venue_rx(venue)) + r")\s*$", "", t, flags=re.I) if _venue_rx(venue) else t
    return t.strip(" -–|:,"), time


NYE_RX = re.compile(r"\b(nye|new\s*year'?s?(?:\s*eve)?|new\s*years\s*eve|new\s*year’s(?:\s*eve)?)\b", re.I)


def split_list(s, dashes=False):
    rx = r"\s*(?:,|\s\+\s|\||\s[-–]\s)\s*" if dashes else r"\s*(?:,|\s\+\s|\|)\s*"
    return [p.strip(" .-–") for p in re.split(rx, s or "") if p.strip(" .-–")]


def finalize(g, venue, url=""):
    """Last fixes on a gig's artist/support (after the act and support have been split out). Changes g in place."""
    a0 = g.get("artist", "")
    a, sup = a0.strip(), (g.get("support") or "").strip()
    # NYE nights: "Icf Nye" with the acts in support -> first act headlines
    if NYE_RX.search(a) and sup:
        acts = split_list(sup, dashes=True)
        acts = [x for x in acts if not re.fullmatch(r"(and |with |plus |\+ )?(dj|djs|tba|tbc|guests?|special guests?|more|many more|friends)", x, re.I)]
        if acts and len(acts) <= 4 and not re.match(r"(dj|mc)\b", acts[0], re.I):
            # a clear headliner: the first-billed act, when it isn't a DJ ("Nye '26" with "DIVISION 4 | LIVE & LOUD")
            a, sup = acts[0], ", ".join(acts[1:])
        # otherwise (only DJs, or a long bill with no clear headliner): keep the night's own name, acts in support
    # "(+Aleks' Birthday Bash)" style asides: not part of the act's name, and their "+" isn't a second act
    a = re.sub(r"\s*\(\s*\+[^)]*\)?\s*$", "", a).strip() or a
    # "A & B + C", "A+B+C" -> A, support B, C (never split on a "+" inside brackets)
    if re.search(r"\S\+\S", re.sub(r"\([^)]*\)?", "", a)) and not re.search(r"\b[A-Z]\+[A-Z]\b", a):
        bits = [b.strip() for b in a.split("+") if b.strip()]
        if len(bits) > 1 and all(len(re.sub(r"[^A-Za-z]", "", b)) >= 2 for b in bits):
            a, sup = bits[0], ", ".join(bits[1:] + ([sup] if sup else []))
    if " + " in a and not re.match(r"^[^\s+]+\s\+\s(?:the|her|his)\s", a, re.I):   # keep "Florence + The Machine"
        bits = [b.strip() for b in a.split(" + ") if b.strip()]
        first = re.split(r"\s+&\s+", bits[0], maxsplit=1)
        a = first[0]
        more = first[1:] + bits[1:]
        sup = ", ".join(more + ([sup] if sup else []))
    a = re.sub(r"\s+", " ", a).strip(" -–|:,")
    a = caps(a)
    if a[:4] == "the " and a[4:5].isupper():
        a = "The" + a[3:]       # "the Martini Set" pulled out of a support list
    sup_list = [caps(x) for x in split_list(sup) if x.lower() != a.lower()]
    g["artist"] = a
    g["support"] = ", ".join(dict.fromkeys(sup_list))[:200]
    if a != a0 and len(RENAMED) < 400:
        RENAMED.append({"from": a0, "to": a, "venue": venue.get("venue", "")})
    return g


# ---------------------------------------------------------------- duplicates

def dkey(name):
    n = (name or "").lower()
    n = re.sub(r"\s*(\|\||\s\|\s).*$", "", n)
    n = re.sub(r"^the\s+", "", n)
    n = re.sub(r"\b(\d{1,2}(st|nd|rd|th)?\s+" + MONTH + r"|\d{1,2}([:.]\d\d)?\s*(am|pm))\b", " ", n)
    return re.sub(r"[^a-z0-9]", "", n)


def dedupe(gigs, link_kind):
    """Merge gigs at one venue on one date whose names differ only by "The", capitals, punctuation or a
    date/time suffix. Keeps the one with a seller link (then a venue link), copying a missing time/support.
    Returns (gigs, merged count)."""
    rank = {"seller": 0, "other": 1, "listing": 2, "resale": 3}
    groups = {}
    for i, g in enumerate(gigs):
        k = (g.get("venue"), g.get("city"), g.get("date"), dkey(g.get("artist")))
        if k[3]:
            groups.setdefault(k, []).append(i)
    # an early and a late session ("4pm Show" and "6:15pm Show") are two gigs: only merge entries whose times
    # match or are missing
    split = {}
    for k, idx in groups.items():
        times = sorted({gigs[i].get("time") for i in idx if gigs[i].get("time")})
        if len(times) <= 1:
            split[k] = idx
            continue
        for tm in times:
            split[k + (tm,)] = [i for i in idx if gigs[i].get("time") == tm] + ([i for i in idx if not gigs[i].get("time")] if tm == times[0] else [])
    groups = split
    drop = set()
    for k, idx in groups.items():
        if len(idx) < 2:
            continue
        idx.sort(key=lambda i: (rank.get(link_kind(gigs[i].get("url", "")), 4), 0 if gigs[i].get("source", "").endswith(" sweep") else 1,
                                -len(gigs[i].get("support", "")), gigs[i].get("artist", "") != caps(gigs[i].get("artist", ""))))
        keep = gigs[idx[0]]
        for j in idx[1:]:
            o = gigs[j]
            for f in ("time", "support", "genre", "suburb"):
                if not keep.get(f) and o.get(f):
                    keep[f] = o[f]
            if o.get("soldout"):
                keep["soldout"] = True
            if not keep.get("info") and o.get("url") and o["url"] != keep.get("url") and link_kind(o["url"]) in ("listing", "other"):
                keep["info"] = o["url"]
            if o.get("added", "9") < keep.get("added", "9"):
                keep["added"] = o["added"]
            drop.add(j)
    return [g for i, g in enumerate(gigs) if i not in drop], len(drop)


# ---------------------------------------------------------------- safety net
# An odd event name must never crash a whole fetcher run (that would save no gigs at all). If a tidy-up step
# throws, the event is kept as it was and the error is logged in index.json "not_gigs_skipped".
import functools  # noqa: E402


def _safe(fn, fallback):
    @functools.wraps(fn)
    def run(*a, **k):
        try:
            return fn(*a, **k)
        except Exception as ex:      # noqa: BLE001
            try:
                LOG.append({"title": str(a[0])[:120] if a else "", "venue": "", "city": "", "why": f"tidy error in {fn.__name__}: {ex}"[:200]})
            except Exception:
                pass
            return fallback(*a, **k)
    return run


not_gig = _safe(not_gig, lambda *a, **k: "")
pre_title = _safe(pre_title, lambda title, *a, **k: ((title or "").strip(), ""))
finalize = _safe(finalize, lambda g, *a, **k: g)
dedupe = _safe(dedupe, lambda gigs, *a, **k: (gigs, 0))
caps = _safe(caps, lambda s, *a, **k: s)
