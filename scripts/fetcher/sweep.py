#!/usr/bin/env python3
"""Ticket-seller sweeps: read what every Australian ticket seller is selling, then put
each gig at the right venue (adding venues we don't have yet).

Run from fetch.py (phase "sweeps"). Steps:
  1. Listing pages from data/seller_sweeps.json (each seller's live-music / city / town pages,
     paged) -> links to event pages (and any events listed in the page's structured data).
  2. Event pages not seen before (or not checked for a few days) -> schema.org Event data:
     name, date, venue name + address, performers, sold out / cancelled.
     data/seller_events.json keeps what each event page said, so each run only opens new pages.
  3. Ticketmaster's official data feed (when the TICKETMASTER_API_KEY secret is set).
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

    def match(self, name, state, city="", locality="", url=""):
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
            elif (vw <= ew or ew <= vw) and len(vw & ew) >= 2 and same_place:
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
        for u in s.get("lists", []):
            for place in (s.get("places") or [None]):
                base = u.replace("{place}", place) if place else u
                for p in range(1, int(s.get("pages", 1)) + 1):
                    lists.append((s, base.replace("{page}", str(p)), p))
    F.pace_hosts([u for _, u, _ in lists])
    for _, u, _ in lists:
        seller_hosts.add(F.host(u))
    found = {}   # event url -> (seller cfg, record or None)

    def do_list(item):
        s, u, p = item
        code, final, html, err = F.get(u)
        return s, u, p, code, final, html, err

    need_render = []
    pages_by_seller = {}
    with cf.ThreadPoolExecutor(12) as ex:
        for s, u, p, code, final, html, err in ex.map(do_list, lists):
            rs = report["sellers"].setdefault(s["name"], {"list_pages": 0, "list_ok": 0, "event_links": 0, "errors": []})
            rs["list_pages"] += 1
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
    for u, html in F.render_pages([u for _, u in need_render]).items():
        s = next(x for x, y in need_render if y == u)
        evs, soup = events_on_page(html, u, s["name"])
        links = links_matching(soup, u, s["event_link"]) if s.get("event_link") else []
        rs = report["sellers"][s["name"]]
        rs["list_ok"] += 1
        rs["rendered"] = rs.get("rendered", 0) + 1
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

    # 3. Ticketmaster feed
    tm, note = ticketmaster(os.environ.get("TICKETMASTER_API_KEY", ""), started)
    report["sellers"]["Ticketmaster (data feed)"] = {"events": len(tm), "note": note}
    for r in tm:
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
    report["seconds"] = int(time.time() - started)
    report["cache_size"] = len(keep)
    return keep, report
