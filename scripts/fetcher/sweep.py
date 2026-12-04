#!/usr/bin/env python3
"""Ticket-seller sweeps: read what every Australian ticket seller is selling, then put
each gig at the right venue (adding venues we don't have yet).

Run from fetch.py (phase "sweeps"). Steps:
  1. Listing pages from data/seller_sweeps.json (each seller's live-music / city / town pages,
     paged) -> links to event pages (and any events listed in the page's structured data).
  2. Event pages not seen before (or not checked for a few days) -> schema.org Event data:
     name, date, venue name + address, performers, sold out / cancelled.
     data/seller_events.json keeps what each event page said, so each run only opens new pages.
  3. Data feeds: Ticketmaster's Discovery API (TICKETMASTER_API_KEY secret), Oztix, Live Nation,
     Stickytickets, Eventfinda (API v2 with the EVENTFINDA_USERNAME / EVENTFINDA_PASSWORD secrets, else its
     gig-guide pages) and Eventbrite (API v3 with the EVENTBRITE_TOKEN secret: each venue whose url or
     old_url is an Eventbrite organiser page, eventbrite.com.au/o/<name>-<id>).
Output goes in results["sweeps"]; apply.py adds the gigs and new venues.
"""
import concurrent.futures as cf
import datetime as dt
import json
import os
import re
import time
import urllib.parse

from bs4 import BeautifulSoup

import fetch as F

SWEEP_BUDGET = int(os.environ.get("SWEEP_BUDGET_MIN", "25")) * 60
MAX_EVENT_PAGES = int(os.environ.get("MAX_EVENT_PAGES", "2500"))
RECHECK_DAYS = 3

# ------------------------------------------------------------------ places

# postcode ranges -> the metro names the site uses (otherwise the town name is used)
METRO_POSTCODES = [
    ("Sydney", [(2000, 2234), (2555, 2574), (2740, 2786)]),
    ("Newcastle", [(2280, 2300), (2302, 2308), (2320, 2323)]),
    ("Wollongong", [(2500, 2530)]),
    ("Canberra", [(2600, 2620), (2900, 2914)]),
    ("Melbourne", [(3000, 3210), (3335, 3341), (3427, 3442), (3750, 3810), (3910, 3920), (3926, 3944), (3975, 3978)]),
    ("Geelong", [(3211, 3228)]),
    ("Ballarat", [(3350, 3356)]),
    ("Bendigo", [(3550, 3556)]),
    ("Brisbane", [(4000, 4208), (4300, 4306), (4500, 4521)]),
    ("Gold Coast", [(4209, 4230)]),
    ("Toowoomba", [(4350, 4350)]),
    ("Sunshine Coast", [(4550, 4575)]),
    ("Townsville", [(4810, 4819)]),
    ("Cairns", [(4865, 4879)]),
    ("Adelaide", [(5000, 5199)]),
    ("Fremantle", [(6158, 6163)]),
    ("Perth", [(6000, 6157), (6164, 6199)]),
    ("Hobart", [(7000, 7055)]),
    ("Launceston", [(7248, 7277)]),
    ("Darwin", [(800, 832)]),
]
STATES = {"new south wales": "NSW", "nsw": "NSW", "victoria": "VIC", "vic": "VIC", "queensland": "QLD", "qld": "QLD",
          "south australia": "SA", "sa": "SA", "western australia": "WA", "wa": "WA", "tasmania": "TAS", "tas": "TAS",
          "northern territory": "NT", "nt": "NT", "australian capital territory": "ACT", "act": "ACT"}
METROS = {"Sydney", "Melbourne", "Brisbane", "Perth", "Adelaide", "Canberra", "Hobart", "Darwin", "Newcastle", "Wollongong",
          "Geelong", "Gold Coast", "Sunshine Coast", "Cairns", "Townsville", "Launceston", "Toowoomba", "Ballarat",
          "Bendigo", "Fremantle"}


def state_of(s, postcode=""):
    s = (s or "").strip().lower()
    if s in STATES:
        return STATES[s]
    try:
        pc = int(postcode)
    except Exception:
        return ""
    if 2600 <= pc <= 2620 or 2900 <= pc <= 2920:
        return "ACT"
    for lo, hi, st in ((1000, 2999, "NSW"), (3000, 3999, "VIC"), (8000, 8999, "VIC"), (4000, 4999, "QLD"), (9000, 9999, "QLD"),
                       (5000, 5999, "SA"), (6000, 6999, "WA"), (7000, 7999, "TAS"), (800, 999, "NT")):
        if lo <= pc <= hi:
            return st
    return ""


def city_of(locality, postcode, state):
    try:
        pc = int(postcode)
    except Exception:
        pc = None
    if pc is not None:
        for name, ranges in METRO_POSTCODES:
            if any(lo <= pc <= hi for lo, hi in ranges):
                return name
    loc = (locality or "").strip()
    for m in METROS:
        if loc.lower() == m.lower() or loc.lower() == m.lower() + " city":
            return m
    return loc.title() if loc.isupper() or loc.islower() else loc


# ------------------------------------------------------------------ matching events to venues

STOP = {"the", "hotel", "club", "bar", "and", "of", "at", "venue", "live", "music", "inc", "ltd", "pty", "co",
        "room", "lounge", "tavern", "pub", "inn", "house", "hall", "theatre", "theater", "centre", "center",
        "arts", "rsl", "sub", "branch", "bowling", "bowls", "sports", "leagues", "community", "memorial", "s", "nsw",
        "vic", "qld", "wa", "sa", "tas", "act", "nt", "australia"}


GEO = {"park", "beach", "street", "st", "road", "rd", "gardens", "garden", "north", "south", "east", "west", "city",
       "reserve", "square", "lane", "upper", "lower", "point", "heads", "valley", "bay", "mount", "mt", "new", "old"}


KIND = re.compile(r"\b(stadium|arena|showground|racecourse|park|oval|amphitheatre)\b", re.I)


def tokens(s):
    s = F.html_lib.unescape(s or "").lower().replace("&", " and ").replace("'", "").replace("’", "")
    return [w for w in re.findall(r"[a-z0-9]+", s)]


def key_words(s):
    return {w for w in tokens(s) if w not in STOP and len(w) >= 3}


def nkey(s):
    return "".join(w for w in tokens(s) if w not in ("the",))


class VenueIndex:
    def __init__(self, venues, aliases=None):
        self.venues = venues
        self.by_key = {}
        self.by_state = {}
        self.by_host = {}
        for i, v in enumerate(venues):
            if v.get("status") == "closed":
                continue
            names = [v["venue"]] + list(v.get("aliases") or [])
            for n in names:
                self.by_key.setdefault((nkey(n), v.get("state", "")), i)
                # "The Baso - Canberra" style: also the part before a dash / bracket
                short = re.split(r"\s+[-–(|]\s*|\s*\(", n)[0]
                if short != n and len(nkey(short)) >= 5:
                    self.by_key.setdefault((nkey(short), v.get("state", "")), i)
            self.by_state.setdefault(v.get("state", ""), []).append(i)
            h = F.host(v.get("url", ""))
            if h.endswith(".oztix.com.au") and h not in ("tickets.oztix.com.au", "oztix.com.au"):
                self.by_host[h] = i

    def match_any_state(self, name):
        """A venue we know by exactly this name (only if just one has it)."""
        k = nkey(name)
        hits = {i for (kk, st), i in self.by_key.items() if kk == k}
        return hits.pop() if len(hits) == 1 else None

    def match(self, name, state, city="", locality="", url=""):
        """Try the name as given, then its main part ("Coolangatta Hotel - Public Bar" -> "Coolangatta Hotel",
        "The Icon at Cooly Hotel" -> "Cooly Hotel")."""
        name = re.sub(r"\s+", " ", (name or "")).strip()
        tries = [name]
        for part in re.split(r"\s+[-–|]\s+|\s*\(", name)[:1] + re.split(r"\s+at\s+", name, flags=re.I)[1:]:
            part = part.strip(" )")
            if part and part != name and len(nkey(part)) >= 5:
                tries.append(part)
        for t in tries:
            i = self._match(t, state, city, locality, url)
            if i is not None:
                return i
        return None

    def _match(self, name, state, city="", locality="", url=""):
        """Index of the venue this event is at, or None. Strict: the distinctive words of both names
        (leaving out place names like the suburb or city) must be the same."""
        h = F.host(url)
        if h in self.by_host:
            return self.by_host[h]
        name = name or ""
        for p in filter(None, [city, locality]):
            name = re.sub(r"\s*[-–,|(]\s*" + re.escape(p) + r"\)?\s*$", "", name, flags=re.I)
        k = nkey(name)
        if not k or re.match(r"^\d", name.strip()):
            return None
        if (k, state) in self.by_key:
            return self.by_key[(k, state)]
        place = set(tokens(city)) | set(tokens(locality)) | GEO
        kw = key_words(name) - place
        if not kw:
            return None
        best, best_score = None, 0
        for i in self.by_state.get(state, []):
            v = self.venues[i]
            vplace = place | set(tokens(v.get("city", ""))) | set(tokens(v.get("suburb", "")))
            vw = key_words(v["venue"]) - vplace
            ew = kw - vplace
            if not vw or not ew:
                continue
            same_place = not city or v.get("city", "").lower() == city.lower() or \
                (locality and locality.lower() in (v.get("suburb", "") or v.get("city", "")).lower())
            if vw == ew and same_place:
                score = 10 + len(vw)
            elif (vw <= ew or ew <= vw) and same_place and (len(vw & ew) >= 2 or (vw == (vw & ew) and len(next(iter(vw))) >= 6)) \
                    and bool(KIND.search(v["venue"])) == bool(KIND.search(name)):
                score = len(vw & ew)
            else:
                continue
            if score > best_score:
                best, best_score = i, score
        return best


# ------------------------------------------------------------------ reading event pages

def addr_parts(loc):
    """(venue name, locality, state, postcode, street) from a schema.org location."""
    if isinstance(loc, list):
        loc = next((x for x in loc if isinstance(x, dict) and x.get("@type") != "VirtualLocation"), loc[0] if loc else {})
    if isinstance(loc, str):
        return loc, "", "", "", ""
    if not isinstance(loc, dict):
        return "", "", "", "", ""
    name = F.html_lib.unescape(str(loc.get("name") or "")).strip()
    a = loc.get("address") or {}
    if isinstance(a, str):
        m = re.search(r"([A-Za-z .'-]+?)\s*,?\s+(NSW|VIC|QLD|SA|WA|TAS|NT|ACT)\s*,?\s*(\d{4})?", a)
        return name, (m.group(1).split(",")[-1].strip() if m else ""), (m.group(2) if m else ""), (m.group(3) or "" if m else ""), a
    if not isinstance(a, dict):
        return name, "", "", "", ""
    pc = str(a.get("postalCode") or "").strip()
    country = str(a.get("addressCountry") or "")
    if isinstance(a.get("addressCountry"), dict):
        country = a["addressCountry"].get("name", "")
    if country and country.upper() not in ("AU", "AUS", "AUSTRALIA"):
        return name, "", "", "", "foreign"
    street = str(a.get("streetAddress") or "")
    locality = str(a.get("addressLocality") or "").strip()
    region = state_of(str(a.get("addressRegion") or ""), pc)
    if street and (not locality or not region or not pc):
        # "139-147 Hyde St, Yarraville VIC 3013, Australia"
        m = re.search(r"(?:^|,)\s*([^,]*?)\s+(NSW|VIC|QLD|SA|WA|TAS|NT|ACT)\b\s*,?\s*(\d{4})?", street)
        if m:
            locality = locality or m.group(1).strip()
            region = region or m.group(2)
            pc = pc or (m.group(3) or "")
        elif re.search(r"\b(new zealand|nz|usa|united states|uk|united kingdom|canada|indonesia|bali)\b", street, re.I):
            return name, "", "", "", "foreign"
    return name, locality, region or state_of("", pc), pc, street


def event_record(d, page_url, seller):
    name, locality, state, pc, street = addr_parts(d.get("location"))
    if street == "foreign":
        return None
    if not state:
        state = state_of("", pc)
    status = str(d.get("eventStatus", "")).rsplit("/", 1)[-1]
    rec = {"seller": seller, "name": F.html_lib.unescape(str(d.get("name") or "")).strip(),
           "start": str(d.get("startDate") or ""), "venue": name, "locality": locality, "state": state, "postcode": pc,
           "performers": F.names(d.get("performer"))[:10], "type": str(d.get("@type")), "url": page_url,
           "status": "cancelled" if status in ("EventCancelled", "EventPostponed") else "",
           "soldout": F.availability(d.get("offers")) == "SoldOut"}
    offer = F.first_url(d.get("offers"))
    if offer and F.link_kind(offer) == "seller" and F.host(offer) != F.host(page_url):
        rec["buy"] = offer
    return rec


def events_on_page(html, url, seller):
    soup = BeautifulSoup(html, "lxml")
    found = [d for b in F.jsonld_blocks(soup) for d in F._walk(b) if isinstance(d, dict) and F.is_event(d)]
    if not found:
        found = F.microdata_events(soup, url)
    out = []
    for d in found:
        u = d.get("url") if isinstance(d.get("url"), str) and d["url"].startswith("http") else url
        r = event_record(d, u, seller)
        if r:
            out.append(r)
    return out, soup


def links_matching(soup, base, pattern):
    rx = re.compile(pattern, re.I)
    out = []
    for a in soup.find_all("a", href=True):
        u = urllib.parse.urljoin(base, a["href"]).split("#")[0]
        if rx.search(u):
            u = re.sub(r"[?&](hxref|hxchl|aff|utm_[a-z]+|ref)=[^&]*", "", u).rstrip("?&")
            if u not in out:
                out.append(u)
    return out


CHALLENGE = re.compile(r"Performing security verification|Just a moment|Checking your browser|cf-challenge", re.I)


def render_patient(urls, conc=4, settle=8000):
    """Load pages in a headless browser, waiting out bot checks (Cloudflare's "Performing security
    verification" page usually clears itself after a few seconds). Returns ({url: html}, n_challenged)."""
    if not urls:
        return {}, 0
    import asyncio
    from playwright.async_api import async_playwright
    out, stuck = {}, set()

    async def run(batch, conc, settle):
        async with async_playwright() as p:
            b = await p.chromium.launch()
            ctx = await b.new_context(user_agent=F.UA, locale="en-AU", timezone_id="Australia/Sydney")
            sem = asyncio.Semaphore(conc)

            async def one(u):
                async with sem:
                    if time.time() - F.STARTED > F.BUDGET:
                        return
                    page = await ctx.new_page()
                    try:
                        await page.goto(u, timeout=30000, wait_until="domcontentloaded")
                        for _ in range(12):
                            html = await page.content()
                            if not CHALLENGE.search(html[:20000]):
                                break
                            await page.wait_for_timeout(2500)
                        try:
                            await page.wait_for_load_state("networkidle", timeout=settle)
                        except Exception:
                            pass
                        html = await page.content()
                        if CHALLENGE.search(html[:20000]):
                            stuck.add(u)
                        else:
                            out[u] = html
                            stuck.discard(u)
                    except Exception:
                        stuck.add(u)
                    finally:
                        await page.close()
            await asyncio.gather(*(one(u) for u in batch))
            await b.close()

    try:
        asyncio.run(run(urls, conc, settle))
        retry = [u for u in urls if u in stuck]
        if retry:   # second, slower pass for the ones still stuck
            time.sleep(20)
            asyncio.run(run(retry, 1, settle + 4000))
    except Exception as e:
        print("render failed:", e)
    return out, len(stuck)


# ------------------------------------------------------------------ data feeds behind the sellers' own sites

from zoneinfo import ZoneInfo

MUSIC_CATS = re.compile(r"music|rock|indie|alternative|pop|punk|metal|hardcore|country|folk|blues|jazz|soul|funk|hip ?hop|rap|"
                        r"r n b|rnb|electronic|dj|house|techno|trance|drum|bass|disco|reggae|ska|roots|acoustic|tribute|festival|"
                        r"australian artists|emo|grunge|psychedelic|shoegaze|bluegrass|rockabilly|world|afrobeat|ambient|garage|"
                        r"singer|songwriter|orchestra|classical|choir|concert|gig|live", re.I)
BAD_CATS = re.compile(r"comedy|adult|male revue|bingo|trivia|motor|horse|sport|film|cinema|movie|corporate|exhibition|"
                      r"food|wine|beer|cruise|boat|rodeo|attraction|tourism|lifestyle|kids|family|theatre|cabaret|burlesque|"
                      r"drag|magic|circus|conference|seminar|workshop|market|wrestling|membership", re.I)


def local_iso(ts=None, iso_utc=None, tz="Australia/Sydney"):
    try:
        if ts is not None:
            d = dt.datetime.fromtimestamp(int(ts), ZoneInfo(tz or "Australia/Sydney"))
        else:
            d = dt.datetime.fromisoformat(iso_utc.replace("Z", "+00:00")).astimezone(ZoneInfo(tz or "Australia/Sydney"))
        return d.strftime("%Y-%m-%dT%H:%M")
    except Exception:
        return ""


def clean_url(u):
    return re.sub(r"[?&](utm_[a-z]+|hxref|hxchl|aff|ref)=[^&]*", "", u or "").rstrip("?&")


def oztix(started, note_render):
    """Every event on sale at Oztix (and its white-label sites), from the search index its own site uses.
    The search key is read from the site each run (it is the public key every visitor's browser uses)."""
    out, note = [], ""
    app = key = None
    try:
        import asyncio
        from playwright.async_api import async_playwright
        found = {}

        async def run():
            async with async_playwright() as p:
                b = await p.chromium.launch()
                page = await (await b.new_context(user_agent=F.UA, locale="en-AU")).new_page()
                page.on("request", lambda rq: found.setdefault("url", rq.url)
                        if "algolia" in rq.url and "x-algolia-api-key" in rq.url else None)
                await page.goto("https://www.oztix.com.au/search?q=", timeout=40000)
                for _ in range(20):
                    if "url" in found:
                        break
                    await page.wait_for_timeout(500)
                await b.close()
        asyncio.run(run())
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlparse(found["url"]).query))
        app, key = q["x-algolia-application-id"], q["x-algolia-api-key"]
    except Exception as e:
        return out, f"couldn't read the Oztix search key: {e!r}"[:200]
    s = F.sess()
    endpoint = f"https://{app.lower()}-dsn.algolia.net/1/indexes/*/queries"
    hdr = {"x-algolia-api-key": key, "x-algolia-application-id": app}

    def query(filters):
        params = "query=&hitsPerPage=1000&page=0&facets=%5B%22DateStartMonth%22%5D&facetFilters=" + \
                 urllib.parse.quote(json.dumps(filters))
        r = s.post(endpoint, headers=hdr, data=json.dumps({"requests": [{"indexName": "prod_oztix_eventguide", "params": params}]}), timeout=40)
        return r.json()["results"][0]

    hits = {}
    for st in ("NSW", "VIC", "QLD", "WA", "SA", "TAS", "ACT", "NT"):
        if time.time() - started > SWEEP_BUDGET:
            note = "out of time"
            break
        try:
            res = query([[f"Venue.State:{st}"]])
            batches = [res]
            if res.get("nbHits", 0) > 1000:   # the index only gives 1,000 per search: split by month
                batches = [query([[f"Venue.State:{st}"], [f"DateStartMonth:{m}"]]) for m in (res.get("facets", {}).get("DateStartMonth") or {})]
            for b in batches:
                for h in b.get("hits", []):
                    hits[h.get("EventGuid") or h.get("objectID")] = h
        except Exception as e:
            note = f"{st}: {e!r}"[:200]
    for h in hits.values():
        v = h.get("Venue") or {}
        cats = h.get("Categories") or []
        if h.get("IsCancelled") or h.get("IsPostponed"):
            status = "cancelled"
        else:
            status = ""
        music = any(MUSIC_CATS.search(c) for c in cats) and not any(BAD_CATS.search(c) for c in cats)
        title = h.get("EventName") or ""
        bands = sorted(h.get("Bands") or [], key=lambda b: (title.lower().find(b.lower()) if b.lower() in title.lower() else 999))
        out.append({"seller": "Oztix", "name": title, "start": local_iso(ts=h.get("DateStartUnix"), tz=v.get("Timezone")),
                    "venue": v.get("Name", ""), "locality": v.get("Locality", ""), "state": v.get("State", ""),
                    "postcode": v.get("Postcode", ""), "performers": bands[:10], "type": "MusicEvent" if music else "Event",
                    "url": clean_url(h.get("EventUrl")), "status": status, "soldout": h.get("Availability") is False,
                    "music": music, "support": h.get("SpecialGuests") or "", "website": v.get("WebsiteUrl") or ""})
    return out, note or f"{len(hits)} events"


def ln_locality(v):
    line = (v.get("address") or "").replace("\r", "").strip().split("\n")[-1]
    line = re.sub(r"\b(NSW|VIC|QLD|SA|WA|TAS|NT|ACT|Australia)\b|\d{4}", "", line)
    parts = [x.strip(" .") for x in line.split(",") if x.strip(" .")]
    loc = parts[-1] if parts else ""
    return loc if loc and not re.search(r"\d", loc) and len(loc) < 40 else (v.get("city") or "")


EF_STATES = {"act": "ACT", "new-south-wales": "NSW", "northern-territory": "NT", "queensland": "QLD", "south-australia": "SA",
             "tasmania": "TAS", "victoria": "VIC", "west-australia": "WA"}
EF_SKIP_CATS = re.compile(r"open mic|quiz|karaoke|variety|comedy|theatre|kids|family", re.I)
MONTHS = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}


def ef_listing(text, fetched):
    """Events from the plain-text copy of an Eventfinda 'Concerts & Gig Guide' listing page."""
    lines = [re.sub(r"\s+", " ", l.replace("\xa0", " ")).strip() for l in text.splitlines()]
    out = []
    rx_ev = re.compile(r"^<(https://www\.eventfinda\.com\.au/(20\d\d)/([a-z0-9-]+)/([a-z0-9-]+)(?:/([a-z0-9-]+))?)>$")
    i = 0
    while i < len(lines):
        m = rx_ev.match(lines[i])
        # an event block: <event url>, title, <event url>, venue, <venue url>, ", Suburb, State", date line, [– more dates], category
        if m and i + 6 < len(lines) and lines[i + 2] == lines[i] and lines[i + 4].startswith("<https://www.eventfinda.com.au/venue/"):
            url, year, slug, region, sub = m.groups()
            title, venue, place, when = lines[i + 1], lines[i + 3], lines[i + 5], lines[i + 6]
            j = i + 7
            more = False
            while j < len(lines) and j < i + 12 and (lines[j] in ("–", "more dates") or lines[j] == "<" + url + ">"):
                more = more or lines[j] == "more dates"
                j += 1
            cat = lines[j] if j < len(lines) and not lines[j].startswith("<") and "eventfinda" not in lines[j].lower() else ""
            i = j
            if not place.startswith(","):
                continue
            parts = [x.strip() for x in place.lstrip(", ").rsplit(",", 1)]
            locality, region_txt = parts[0], (parts[1] if len(parts) > 1 else "")
            state = state_of(region_txt) or next((v for k, v in STATES.items() if len(k) > 3 and k in region_txt.lower()), "")
            day = None
            tm = re.search(r"(\d{1,2})(?::(\d\d))?\s*(am|pm)", when, re.I)
            if when.lower().startswith("today"):
                day = fetched
            elif when.lower().startswith("tomorrow"):
                day = fetched + dt.timedelta(days=1)
            else:
                dm = re.search(r"(\d{1,2})\s+([A-Za-z]{3})[a-z]*(?:\s+(20\d\d))?", when)
                if dm and dm.group(2).lower() in MONTHS:
                    try:
                        day = dt.date(int(dm.group(3) or year), MONTHS[dm.group(2).lower()], int(dm.group(1)))
                        if not dm.group(3) and day < fetched - dt.timedelta(days=1):
                            day = dt.date(int(year) + 1, day.month, day.day)
                    except ValueError:
                        day = None
            if not day or more:      # "more dates" = a series/residency (its first date is shown): skip
                continue
            t = ""
            if tm:
                h = int(tm.group(1)) % 12 + (12 if tm.group(3).lower() == "pm" else 0)
                t = f"{h:02d}:{tm.group(2) or '00'}"
            cancelled = bool(re.search(r"\bcancel+ed\b|\bpostponed\b", title, re.I))
            title = re.sub(r"\s*[:\-–]\s*(cancel+ed|postponed)\b.*$", "", title, flags=re.I)
            reg = region.replace("-", " ").title()
            out.append({"seller": "Eventfinda", "name": title, "start": day.isoformat() + ("T" + t if t else ""),
                        "venue": venue, "locality": locality, "state": state, "postcode": "", "region_hint": reg,
                        "performers": [], "type": "Event", "url": url, "status": "cancelled" if cancelled else "",
                        "soldout": False, "music": not EF_SKIP_CATS.search(cat), "category": cat})
            continue
        i += 1
    return out


def eventfinda(started):
    """Eventfinda's 'Concerts & Gig Guide', state by state, page by page. Its pages sit behind a bot check
    that a real browser passes, so they're loaded in the headless browser."""
    base = "https://www.eventfinda.com.au/concerts-gig-guide/events/{st}"
    out, seen, n_pages = [], set(), 0
    active = {st: base.format(st=st) for st in EF_STATES}
    for p in range(1, 31):
        if not active or time.time() - started > SWEEP_BUDGET:
            break
        urls = {st: (u if p == 1 else f"{u}/page/{p}") for st, u in active.items()}
        got, _ = render_patient(list(urls.values()), conc=3, settle=5000)
        n_pages += len(got)
        nxt = {}
        for st, u in urls.items():
            html = got.get(u)
            if not html:
                continue
            evs = ef_listing(F.page_text(BeautifulSoup(html, "lxml"), u), F.TODAY)
            fresh = [r for r in evs if r["url"] not in seen]
            for r in fresh:
                seen.add(r["url"])
            out += fresh
            # keep paging while the page still lists events (series and past dates are skipped, so look at links)
            if len(set(re.findall(r'href="(?:https://www\.eventfinda\.com\.au)?(/20\d\d/[^"]+)"', html))) >= 8:
                nxt[st] = active[st]
        active = nxt
    return out, f"{len(out)} events from {n_pages} pages"


EF_API = "https://api.eventfinda.com.au/v2/"
# fields we'd like from each event; any of these that never come back are probably "full access" only
EF_WANTED = ("url", "name", "datetime_start", "location", "location_summary", "category", "is_cancelled",
             "sessions", "artists", "web_sites", "ticket_types")


class EFAuthError(Exception):
    pass


def ef_events_from_api(e, state, seen_keys):
    """One Eventfinda API event -> a sweep record (or None)."""
    seen_keys.update(k for k, v in e.items() if v not in (None, "", [], {}))
    url = clean_url(e.get("url") or "")
    if not url.startswith("http"):
        return None, "no url"
    name = F.html_lib.unescape(str(e.get("name") or "")).strip()
    loc = e.get("location") if isinstance(e.get("location"), dict) else {}
    venue = F.html_lib.unescape(str(loc.get("name") or "")).strip()
    # "Oxford Art Factory, Darlinghurst, Sydney" -> Darlinghurst
    parts = [p.strip() for p in F.html_lib.unescape(str(e.get("location_summary") or loc.get("summary") or "")).split(",") if p.strip()]
    if parts and venue and parts[0].lower() == venue.lower():
        parts = parts[1:]
    locality = parts[0] if parts else ""
    m = re.match(r"https://www\.eventfinda\.com\.au/20\d\d/[a-z0-9-]+/([a-z0-9-]+)", url)
    region = m.group(1).replace("-", " ").title() if m else ""
    # sessions: a one-off gig has one; a short run (2-3 nights) uses its first date; more than that is a series/residency
    sess = e.get("sessions") if isinstance(e.get("sessions"), dict) else {}
    slist = [s for s in (sess.get("sessions") or []) if isinstance(s, dict)]
    up = sorted((s for s in slist if not s.get("is_cancelled") and str(s.get("datetime_start", ""))[:10] >= F.TODAY.isoformat()),
                key=lambda s: str(s.get("datetime_start", "")))
    if len(up) > 3:
        return None, "series"
    start = str((up[0].get("datetime_start") if up else None) or e.get("datetime_start") or "")
    mt = re.match(r"(\d{4}-\d\d-\d\d)(?:[ T](\d\d:\d\d))?", start)
    if not mt:
        return None, "no date"
    when = mt.group(1) + ("T" + mt.group(2) if mt.group(2) and mt.group(2) != "00:00" else "")
    if mt.group(1) > F.WINDOW_END.isoformat():
        return None, "later"
    cat = e.get("category") if isinstance(e.get("category"), dict) else {}
    cat_name = str(cat.get("name") or "")
    arts = e.get("artists") if isinstance(e.get("artists"), dict) else {}
    perf = [F.html_lib.unescape(a.get("name", "")).strip() for a in (arts.get("artists") or []) if isinstance(a, dict) and a.get("name")]
    cancelled = bool(e.get("is_cancelled")) or bool(re.search(r"\bcancel+ed\b|\bpostponed\b", name, re.I))
    name = re.sub(r"\s*[:\-–]\s*(cancel+ed|postponed)\b.*$", "", name, flags=re.I)
    # a real ticket seller's link, if the event gives one (web sites / ticket types)
    buy = ""
    for k in ("web_sites", "ticket_types"):
        for x in F._walk(e.get(k)):
            u = x.get("url") if isinstance(x, dict) else None
            if isinstance(u, str) and u.startswith("http") and F.link_kind(u) == "seller" and "eventfinda" not in F.host(u):
                buy = clean_url(u)
                break
        if buy:
            break
    rec = {"seller": "Eventfinda", "name": name, "start": when, "venue": venue, "locality": locality, "state": state,
           "postcode": "", "region_hint": region, "performers": perf[:10], "type": "Event", "url": url,
           "status": "cancelled" if cancelled else "", "soldout": False, "music": not EF_SKIP_CATS.search(cat_name),
           "category": cat_name}
    if buy:
        rec["buy"] = buy
    return rec, ""


def eventfinda_api(user, password, started):
    """Upcoming music events in Australia from the Eventfinda API v2 (HTTP Basic auth, 20 rows a request,
    at most one request a second), state by state and month by month so the paging stays short."""
    import requests
    s = requests.Session()
    s.auth = (user, password)
    s.headers.update({"User-Agent": F.UA, "Accept": "application/json"})
    last = [0.0]
    n_req = [0]

    def call(path, params):
        wait = last[0] + 1.1 - time.time()
        if wait > 0:
            time.sleep(wait)
        for attempt in range(3):
            last[0] = time.time()
            n_req[0] += 1
            try:
                r = s.get(EF_API + path, params=params, timeout=40)
            except Exception as ex:
                if attempt == 2:
                    raise
                time.sleep(3)
                continue
            if r.status_code in (401, 403):
                raise EFAuthError(f"HTTP {r.status_code} from {path} (check EVENTFINDA_USERNAME / EVENTFINDA_PASSWORD)")
            if r.status_code == 429 or r.status_code >= 500:
                time.sleep(5 * (attempt + 1))
                continue
            r.raise_for_status()
            return r.json()
        raise RuntimeError(f"{path}: gave up after 3 tries")

    # 1. the music category (searching a category includes its sub-categories)
    cats = {}
    for off in range(0, 400, 20):
        data = call("categories.json", {"rows": 20, "offset": off, "levels": 2})
        page = [c for c in F._walk(data.get("categories") or []) if isinstance(c, dict) and c.get("id") and c.get("name")]
        new = [c for c in page if str(c["id"]) not in cats]
        for c in new:
            cats[str(c["id"])] = c
        if not new or len(data.get("categories") or []) < 10:   # the list isn't paged (same page again) or it's the last page
            break
    cats = list(cats.values())
    music = [c for c in cats if re.search(r"concert|gig guide|^music$|live music", str(c.get("name")), re.I)
             or str(c.get("url_slug", "")) in ("concerts-gig-guide", "music")]
    ids = {str(c["id"]) for c in music}
    # keep only the top ones (a parent already includes its children)
    top = [c for c in music if str(c.get("parent_id") or "") not in ids]
    cat_ids = ",".join(dict.fromkeys(str(c["id"]) for c in top))
    if not cat_ids:
        raise RuntimeError("no music category found in categories.json")
    cat_note = "categories " + ", ".join(f"{c['name']} ({c['id']})" for c in top)

    # 2. the states (location ids; fall back to the url slugs the website uses)
    loc_param = {}
    try:
        data = call("locations.json", {"rows": 20, "url_slugs": ",".join(EF_STATES)})
        for l in data.get("locations") or []:
            if isinstance(l, dict) and l.get("url_slug") in EF_STATES:
                loc_param[l["url_slug"]] = {"location": l["id"]}
    except EFAuthError:
        raise
    except Exception:
        pass
    for slug in EF_STATES:
        loc_param.setdefault(slug, {"location_slug": slug})

    # 3. events, state by state, a month at a time
    out, seen, keys, skipped, note, n_rows = [], set(), set(), {}, "", 0
    for slug, st in EF_STATES.items():
        m = F.TODAY
        while m <= F.WINDOW_END:
            end = min(m + dt.timedelta(days=30), F.WINDOW_END)
            off, first_url = 0, None
            while True:
                if time.time() - started > SWEEP_BUDGET:
                    note = "out of time; "
                    break
                params = dict(loc_param[slug], category=cat_ids, rows=20, offset=off, order="date",
                              start_date=f"{m.isoformat()} 00:00:00", end_date=f"{end.isoformat()} 23:59:59")
                data = call("events.json", params)
                evs = [e for e in (data.get("events") or []) if isinstance(e, dict)]
                if not evs or (off and evs[0].get("url") == first_url):
                    break   # done (or offset ignored)
                first_url = evs[0].get("url")
                for e in evs:
                    rec, why = ef_events_from_api(e, st, keys)
                    if not rec:
                        skipped[why] = skipped.get(why, 0) + 1
                    elif rec["url"] not in seen:
                        seen.add(rec["url"])
                        out.append(rec)
                total = int(((data.get("@attributes") or {}).get("count")) or 0)
                off += len(evs)    # standard access may give fewer than 20 rows a page
                n_rows = max(n_rows, len(evs))
                if off >= total or off >= 3000:
                    break
            if note:
                break
            m = end + dt.timedelta(days=1)
        if note:
            break
    missing = [k for k in EF_WANTED if k not in keys]
    note += (f"{len(out)} events from {n_req[0]} API requests (up to {n_rows} rows a page; {cat_note}); "
             f"skipped {', '.join(f'{v} {k}' for k, v in skipped.items()) or 'none'}"
             + (f"; fields never returned (may need full access): {', '.join(missing)}" if missing else "; all wanted fields returned"))
    return out, note


def eventfinda_feed(started):
    """The API when the EVENTFINDA_USERNAME / EVENTFINDA_PASSWORD secrets are set, otherwise (or if the API
    fails) the gig-guide pages as before."""
    user, pw = os.environ.get("EVENTFINDA_USERNAME", ""), os.environ.get("EVENTFINDA_PASSWORD", "")
    why = "no EVENTFINDA_USERNAME/EVENTFINDA_PASSWORD secrets"
    if user and pw:
        try:
            recs, note = eventfinda_api(user, pw, started)
            if recs:
                return recs, "API: " + note
            why = "API gave no events (" + note[:150] + ")"
        except Exception as e:
            why = f"API failed: {e!r}"[:250]
    recs, note = eventfinda(started)
    return recs, f"{why}; used the gig-guide pages: {note}"


EB_API = "https://www.eventbriteapi.com/v3/"
EB_ORG = re.compile(r"eventbrite\.[a-z.]+/o/(?:[a-z0-9-]*?-)?(\d{6,})/?(?:[?#].*)?$", re.I)
EB_MUSICISH = {"", "103", "105", "110", "113", "116", "199"}   # music, performing arts, food & drink, community, holiday, other
# query options, most useful first; if the API refuses one (HTTP 400 ARGUMENTS_ERROR) the next set is used
EB_PARAMS = [{"status": "live", "expand": "venue", "order_by": "start_asc"},
             {"status": "live", "expand": "venue"},
             {"status": "live"},
             {}]
EB_VENUE_EVENTS = {}   # venue url (an Eventbrite organiser page) -> its music events (fetch.py reads the venue from these)


def eventbrite(token, repo, started):
    """Events of each venue that sells on Eventbrite, from its organiser page (API v3; public search is gone).
    Venues whose url or old_url is eventbrite.com.au/o/<name>-<id> are read."""
    EB_VENUE_EVENTS.clear()
    if not token:
        return [], "no EVENTBRITE_TOKEN secret"
    import requests
    venues = json.load(open(os.path.join(repo, "data/venue_sources.json")))
    orgs = {}
    for v in venues:
        if v.get("status") == "closed":
            continue
        for k in ("url", "old_url"):
            m = EB_ORG.search(v.get(k) or "")
            if m:
                orgs.setdefault(m.group(1), []).append((v, k))
                break
    if not orgs:
        return [], "no venues with an Eventbrite organiser page"
    s = requests.Session()
    s.headers.update({"Authorization": f"Bearer {token}", "User-Agent": F.UA})
    out, errors, n_req, n_all = [], [], 0, 0
    eb_level = [0]
    for oid, vs in orgs.items():
        evs, cont = [], None
        for _ in range(20):
            if time.time() - started > SWEEP_BUDGET:
                errors.append("out of time")
                break
            try:
                while True:
                    params = dict(EB_PARAMS[eb_level[0]])
                    if cont:
                        params["continuation"] = cont
                    r = s.get(f"{EB_API}organizers/{oid}/events/", params=params, timeout=30)
                    n_req += 1
                    # an option the endpoint doesn't take (HTTP 400): try again with fewer options
                    if r.status_code == 400 and "ARGUMENT" in r.text.upper() and eb_level[0] + 1 < len(EB_PARAMS):
                        eb_level[0] += 1
                        continue
                    break
            except Exception as e:
                errors.append(f"{oid}: {type(e).__name__}")
                evs = None
                break
            if r.status_code != 200:
                try:
                    msg = r.json().get("error_description") or r.text
                except Exception:
                    msg = r.text
                errors.append(f"{oid}: HTTP {r.status_code} {str(msg)[:200]}")
                evs = None if not evs else evs
                if r.status_code in (401, 403) and "token" in r.text.lower():
                    return out, f"EVENTBRITE_TOKEN refused: HTTP {r.status_code}"
                break
            data = r.json()
            evs += data.get("events") or []
            pg = data.get("pagination") or {}
            if not pg.get("has_more_items") or not pg.get("continuation"):
                break
            cont = pg["continuation"]
            time.sleep(0.3)
        if evs is None:
            continue
        n_all += len(evs)
        for v, k in vs:
            mine = []
            for e in evs:
                if e.get("online_event") or e.get("status") not in (None, "live", "started"):
                    continue
                start = ((e.get("start") or {}).get("local") or "")[:16]
                if not start or start[:10] > F.WINDOW_END.isoformat() or start[:10] < F.TODAY.isoformat():
                    continue
                name = F.html_lib.unescape(((e.get("name") or {}).get("text") or "")).strip()
                cat = str(e.get("category_id") or "")
                music = cat == "103" or (cat in EB_MUSICISH and not F.NOT_MUSIC.search(name))
                ev = e.get("venue") or {}
                addr = ev.get("address") or {}
                if str(addr.get("country") or "AU").upper() not in ("AU", "AUSTRALIA"):
                    continue
                ev_name = F.html_lib.unescape(ev.get("name") or "").strip()
                at_venue = len(vs) == 1 and (not ev_name or nkey(ev_name) == nkey(v["venue"]) or
                                             bool(key_words(ev_name) & key_words(v["venue"])))
                rec = {"seller": "Eventbrite", "name": name, "start": start.replace(" ", "T"),
                       "venue": v["venue"] if at_venue else ev_name, "locality": addr.get("city") or "",
                       "state": v.get("state", "") if at_venue else state_of(addr.get("region") or "", addr.get("postal_code") or ""),
                       "postcode": addr.get("postal_code") or "", "performers": [], "type": "MusicEvent" if cat == "103" else "Event",
                       "url": clean_url(e.get("url") or ""), "status": "", "soldout": False, "music": music,
                       "category": cat}
                if not rec["url"]:
                    continue
                if at_venue:
                    rec["for_venue"] = [v["venue"], v.get("city", "")]
                    if k == "url" and music:
                        mine.append(rec)
                if rec["venue"]:
                    out.append(rec)
            if k == "url":
                EB_VENUE_EVENTS[v["url"]] = mine
    music_n = sum(1 for r in out if r.get("music"))
    return out, (f"{len(orgs)} organiser pages, {n_all} live events, {len(out)} in the next 4 months ({music_n} music), "
                 f"{n_req} API requests, options {EB_PARAMS[eb_level[0]]}" + (f"; errors: {'; '.join(errors[:5])}" if errors else ""))


def livenation(started):
    """Every Live Nation Australia show, from the data feed behind livenation.com.au/event/allevents."""
    out, note, page = [], "", 1
    while time.time() - started < SWEEP_BUDGET and page <= 30:
        code, final, body, err = F.get("https://www.livenation.com.au/__api/search/events?IncludePostponed=true&IncludeCancelled=true"
                                       f"&Url=%2Fevent%2Fallevents&PageSize=100&Page={page}&culture=en-AU", timeout=40)
        if code != 200:
            note = f"page {page}: HTTP {code} {err}"
            break
        try:
            data = json.loads(body)
        except Exception:
            note = f"page {page}: not JSON"
            break
        docs = data.get("documents") or []
        for d in docs:
            if d.get("isDeleted"):
                continue
            v = d.get("venue") or {}
            genres = [g.get("name", "") for g in d.get("genres") or []]
            music = not any(re.search(r"comedy|sport|arts and culture", g, re.I) for g in genres)
            loc = (d.get("localizations") or [{}])[0]
            tz = d.get("ianaTimeZone") or "Australia/Sydney"
            when = local_iso(iso_utc=d.get("eventDateUtc", ""), tz=tz) if d.get("eventDateUtc") else ""
            t = d.get("showTime") or d.get("doorTime") or ""
            if re.match(r"^\d\d:\d\d", t):
                when = (d.get("eventDate") or when)[:10] + "T" + t[:5]
            buy = ""
            for tk in d.get("tickets") or []:
                u = tk.get("ticketUrl") or ""
                if u.startswith("http"):
                    buy = u
                    break
            lineup = [x.get("name") for x in sorted(d.get("lineup") or [], key=lambda x: x.get("rank", 99)) if x.get("name")]
            pc = str(v.get("zipCode") or "").strip()
            st = state_of(v.get("state", ""), pc)
            status = "cancelled" if re.search(r"\bcancel", str(loc.get("alertText", "")), re.I) else ""
            out.append({"seller": "Live Nation", "name": loc.get("name") or (lineup[0] if lineup else ""), "start": when,
                        "venue": v.get("name", ""), "locality": ln_locality(v),
                        "state": st, "postcode": pc, "performers": lineup[:10], "type": "MusicEvent" if music else "Event",
                        "url": "https://www.livenation.com.au" + loc.get("url", "") if loc.get("url", "").startswith("/") else loc.get("url", ""),
                        "buy": buy, "status": status, "soldout": d.get("allTicketStatus") == 3, "music": music})
        total = data.get("total") or 0
        if not docs or page * 100 >= total:
            break
        page += 1
    return out, note or f"{len(out)} events"


def stickytickets(started):
    """Live music on Stickytickets (its search lists the whole country; venue names only, so these
    are only matched to venues we already know)."""
    out, note = [], ""
    s = F.sess()
    hdr = {"x-sticky-tickets": "HmVGgzTMQrvigRe6okICStP11Ls="}
    cat = "Live Music & Concerts"
    try:
        cats = s.get("https://www.stickytickets.com.au/api/events/categories", timeout=30).json()
        cat = next((c["name"] for c in cats if re.search(r"live music|concert", c.get("name", ""), re.I)), cat)
    except Exception:
        pass
    for page in range(1, 41):
        if time.time() - started > SWEEP_BUDGET:
            return out, "out of time"
        try:
            r = s.get("https://www.stickytickets.com.au/api/events/search", headers=hdr, timeout=30, params={
                "city": "Melbourne", "country": "Australia", "state": "Victoria", "postalCode": "", "showNearMeOnly": "false",
                "keywords": "", "categories": cat, "itemsPerPage": 50, "quickFilter": "All", "page": page})
            evs = r.json().get("events") or []
        except Exception as e:
            note = f"page {page}: {e!r}"[:200]
            break
        for e in evs:
            u = "https://www.stickytickets.com.au/" + e["eventCode"] if e.get("eventCode") else (e.get("eventUrl") or "")
            out.append({"seller": "Stickytickets", "name": F.html_lib.unescape(e.get("name") or ""), "start": (e.get("startDate") or "")[:16],
                        "venue": F.html_lib.unescape(e.get("venue") or ""), "locality": "", "state": "", "postcode": "",
                        "performers": [], "type": "MusicEvent", "url": u, "status": "", "soldout": False, "music": True,
                        "match_only": True})
        if len(evs) < 50:
            break
    return out, note or f"{len(out)} events"


# ------------------------------------------------------------------ Ticketmaster data feed

def ticketmaster(key, started):
    """All music events in Australia from Ticketmaster's Discovery API (state by state, month by month,
    because the API only pages through 1,000 results per search)."""
    out = []
    if not key:
        return out, "no TICKETMASTER_API_KEY secret"
    start = F.TODAY
    note = ""
    for st in ("NSW", "VIC", "QLD", "WA", "SA", "TAS", "ACT", "NT"):
        m = start
        while m <= F.WINDOW_END:
            end = min(m + dt.timedelta(days=31), F.WINDOW_END)
            for page in range(5):
                if time.time() - started > SWEEP_BUDGET:
                    return out, "out of time"
                q = urllib.parse.urlencode({"apikey": key, "countryCode": "AU", "stateCode": st, "classificationName": "music",
                                            "size": 200, "page": page, "sort": "date,asc",
                                            "startDateTime": f"{m.isoformat()}T00:00:00Z", "endDateTime": f"{end.isoformat()}T23:59:59Z"})
                code, final, body, err = F.get("https://app.ticketmaster.com/discovery/v2/events.json?" + q, timeout=30)
                if code != 200:
                    note = f"HTTP {code} {err}"
                    break
                try:
                    data = json.loads(body)
                except Exception:
                    break
                evs = (data.get("_embedded") or {}).get("events") or []
                for e in evs:
                    v = ((e.get("_embedded") or {}).get("venues") or [{}])[0]
                    dates = e.get("dates") or {}
                    s = dates.get("start") or {}
                    when = s.get("localDate", "") + ("T" + s["localTime"][:5] if s.get("localTime") and not s.get("noSpecificTime") else "")
                    perf = [a.get("name") for a in ((e.get("_embedded") or {}).get("attractions") or []) if a.get("name")]
                    code_st = (dates.get("status") or {}).get("code", "")
                    out.append({"seller": "Ticketmaster", "name": e.get("name", ""), "start": when, "venue": v.get("name", ""),
                                "locality": (v.get("city") or {}).get("name", ""), "state": (v.get("state") or {}).get("stateCode", st),
                                "postcode": v.get("postalCode", ""), "performers": perf[:10], "type": "MusicEvent",
                                "url": e.get("url", ""), "status": "cancelled" if code_st in ("cancelled", "postponed") else "",
                                "soldout": False, "music": True})
                pg = data.get("page") or {}
                if page + 1 >= pg.get("totalPages", 0):
                    break
                time.sleep(0.25)
            m = end + dt.timedelta(days=1)
    return out, note


# ------------------------------------------------------------------ main sweep

def sweep(repo, save):
    started = time.time()
    seller_hosts = set()
    cfg = json.load(open(os.path.join(repo, "data/seller_sweeps.json")))
    cpath = os.path.join(repo, "data/seller_events.json")
    cache = json.load(open(cpath)) if os.path.exists(cpath) else {}
    today = F.TODAY.isoformat()
    report = {"sellers": {}, "events": {}}

    # 1. listing pages
    lists = []
    for s in cfg["sellers"]:
        if s.get("off"):
            continue
        places = s.get("places") or [None]
        per_run = int(s.get("per_run") or 0)
        if per_run and len(places) > per_run:
            # cities and states every run; towns take turns (a different slice each run)
            fixed = [p for p in places if not re.search(r"--\d{4}$", p or "")]
            towns = [p for p in places if p not in fixed]
            n = max(1, per_run - len(fixed))
            slot = int(time.time() // 3600) // 9          # changes every run (runs are ~9-15 hours apart)
            off = (slot * n) % len(towns)
            places = fixed + (towns[off:] + towns[:off])[:n]
        for u in s.get("lists", []):
            for place in places:
                base = u.replace("{place}", place) if place else u
                for p in range(1, int(s.get("pages", 1)) + 1):
                    lists.append((s, base.replace("{page}", str(p)), p))
    F.pace_hosts([u for _, u, _ in lists])
    for _, u, _ in lists:
        seller_hosts.add(F.host(u))
    found = {}   # event url -> (seller cfg, record or None)

    def do_list(item):
        s, u, p = item
        if s.get("render_always"):
            return s, u, p, 0, u, "", "render"
        code, final, html, err = F.get(u)
        return s, u, p, code, final, html, err

    need_render = []
    pages_by_seller = {}
    with cf.ThreadPoolExecutor(12) as ex:
        for s, u, p, code, final, html, err in ex.map(do_list, lists):
            rs = report["sellers"].setdefault(s["name"], {"list_pages": 0, "list_ok": 0, "event_links": 0, "errors": []})
            rs["list_pages"] += 1
            if err == "render":
                need_render.append((s, u))
                continue
            if not html or code != 200:
                if len(rs["errors"]) < 5:
                    rs["errors"].append(f"{u} {code} {err}")
                continue
            evs, soup = events_on_page(html, final, s["name"])
            links = links_matching(soup, final, s["event_link"]) if s.get("event_link") else []
            if not evs and not links and s.get("render"):
                need_render.append((s, u))
                continue
            rs["list_ok"] += 1
            for r in evs:
                if s.get("music_page"):
                    r["music"] = True
                found.setdefault(r["url"], (s, r))
            for l in links:
                found.setdefault(l, (s, None))
            rs["event_links"] += len(links) + len(evs)
            if p == 1:
                save(f"sweeps/{F.slugify(s['name'])}/{F.slugify(urllib.parse.urlparse(u).path + urllib.parse.urlparse(u).query)[:80]}.txt",
                     f"SOURCE: {u}\n\n" + F.page_text(soup, final))
    rendered, challenged = render_patient([u for _, u in need_render])
    report["render_challenged"] = challenged
    places_found = set()
    for u, html in rendered.items():
        for m in re.findall(r"humanitix\.com/au/events/(au--[a-z0-9-]+--\d{4})\b", html):
            places_found.add(m)
        s = next(x for x, y in need_render if y == u)
        evs, soup = events_on_page(html, u, s["name"])
        links = links_matching(soup, u, s["event_link"]) if s.get("event_link") else []
        rs = report["sellers"][s["name"]]
        rs["list_ok"] += 1
        rs["rendered"] = rs.get("rendered", 0) + 1
        if rs["rendered"] <= 40:
            save(f"sweeps/{F.slugify(s['name'])}/{F.slugify(urllib.parse.urlparse(u).path + urllib.parse.urlparse(u).query)[:80]}.txt",
                 f"SOURCE: {u}\n(rendered in a browser)\n\n" + F.page_text(soup, u))
        for r in evs:
            if s.get("music_page"):
                r["music"] = True
            found.setdefault(r["url"], (s, r))
        for l in links:
            found.setdefault(l, (s, None))
        rs["event_links"] += len(links) + len(evs)

    # 2. event pages we haven't read lately
    todo = []
    for u, (s, rec) in found.items():
        c = cache.get(u)
        if rec and rec.get("venue"):
            rec["checked"] = today
            rec["first"] = (c or {}).get("first", today)
            cache[u] = rec
            continue
        if c and c.get("checked", "") >= (F.TODAY - dt.timedelta(days=RECHECK_DAYS)).isoformat():
            c["listed"] = today
            if s.get("music_page"):
                c["music"] = True
            continue
        todo.append((s, u))
    # never-seen pages first, then the oldest checked
    todo.sort(key=lambda x: (x[1] in cache, cache.get(x[1], {}).get("checked", "")))
    todo = todo[:MAX_EVENT_PAGES]
    F.pace_hosts([u for _, u in todo])
    import threading
    for _, u in todo:   # ticket sellers handle traffic well: 2 at a time, ~1 request a second each
        h = F.host(u)
        if F.host_gap[h] > 1.0:
            F.host_gap[h] = 1.0
            F.host_locks[h] = threading.Semaphore(2)

    def do_event(item):
        s, u = item
        if time.time() - started > SWEEP_BUDGET:
            return s, u, None, "out of time"
        code, final, html, err = F.get(u, timeout=20)
        if code in (404, 410):
            return s, u, {"gone": True}, ""
        if not html or code != 200:
            return s, u, None, f"{code} {err}"
        evs, _ = events_on_page(html, u, s["name"])
        return s, u, evs, ""

    rendered_needed = []
    with cf.ThreadPoolExecutor(16) as ex:
        for s, u, evs, err in ex.map(do_event, todo):
            rs = report["sellers"][s["name"]]
            if evs is None:
                rs["event_errors"] = rs.get("event_errors", 0) + 1
                continue
            if isinstance(evs, dict):
                cache.pop(u, None)
                continue
            if not evs and s.get("render_events"):
                rendered_needed.append((s, u))
                continue
            rs["event_pages_read"] = rs.get("event_pages_read", 0) + 1
            for r in evs[:3]:
                r["url"] = u if len(evs) == 1 else r["url"]
                r["checked"] = today
                r["listed"] = today
                r["first"] = cache.get(r["url"], {}).get("first", today)
                if s.get("music_page"):
                    r["music"] = True
                cache[r["url"]] = r
            if not evs:
                cache[u] = {"seller": s["name"], "url": u, "checked": today, "listed": today, "noevent": True,
                            "first": cache.get(u, {}).get("first", today)}
    if rendered_needed:
        for u, html in F.render_pages([u for _, u in rendered_needed][:300]).items():
            s = next(x for x, y in rendered_needed if y == u)
            evs, _ = events_on_page(html, u, s["name"])
            for r in evs[:1]:
                r.update(url=u, checked=today, listed=today, first=cache.get(u, {}).get("first", today))
                cache[u] = r

    # 3. data feeds: Ticketmaster (official API, needs a key), Oztix, Live Nation, Stickytickets, Eventfinda, Eventbrite
    feeds = [("Ticketmaster (data feed)", lambda: ticketmaster(os.environ.get("TICKETMASTER_API_KEY", ""), started)),
             ("Oztix (search index)", lambda: oztix(started, None)),
             ("Live Nation (data feed)", lambda: livenation(started)),
             ("Stickytickets (search)", lambda: stickytickets(started)),
             ("Eventfinda (API)" if os.environ.get("EVENTFINDA_USERNAME") and os.environ.get("EVENTFINDA_PASSWORD")
              else "Eventfinda (gig guide)", lambda: eventfinda_feed(started)),
             ("Eventbrite (organiser pages, API)", lambda: eventbrite(os.environ.get("EVENTBRITE_TOKEN", ""), repo, started))]
    for name, fn in feeds:
        if name.split(" ")[0] in cfg.get("feeds_off", []):
            continue
        t0 = time.time()
        try:
            recs, note = fn()
        except Exception as e:
            recs, note = [], f"failed: {e!r}"[:200]
        report["sellers"][name] = {"events": len(recs), "note": note, "seconds": int(time.time() - t0)}
        for r in recs:
            if not r.get("url"):
                continue
            r.update(checked=today, listed=today, first=cache.get(r["url"], {}).get("first", today))
            cache[r["url"]] = r

    # forget past events and pages that haven't been listed for a while
    keep = {}
    for u, r in cache.items():
        day = (r.get("start") or "")[:10]
        if day and day < today:
            continue
        if r.get("listed", r.get("checked", "")) < (F.TODAY - dt.timedelta(days=21)).isoformat():
            continue
        keep[u] = r
    report["places_found"] = sorted(places_found)
    report["seconds"] = int(time.time() - started)
    report["cache_size"] = len(keep)
    return keep, report
