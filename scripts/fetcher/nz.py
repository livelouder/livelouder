#!/usr/bin/env python3
"""New Zealand venue reader: reads the what's-on pages in data/nz/venue_sources.json with the same page
readers as Australia (fetch.py), in its own step after Australia's gigs are saved, so it can't disturb them.

  python3 scripts/fetcher/nz.py <repo> <out> fetch    -> <out>/nz.json, <out>/cache/nz/... (page copies)
  python3 scripts/fetcher/nz.py <repo> <out> apply    -> data/nz/ files, <out>/nz_summary.txt, <out>/cache/nz/index.json
  ... apply --report                                   -> same, but leaves data/nz/ alone

Careful by design (Mick, Dec 2026: no junk). It only ADDS gigs and fills gaps (a missing start time, a seller link
where there was none, sold out). It never renames, moves or removes a gig. Left for the daily New Zealand task to judge
from the page copy: pages covering several venues, theatres and halls (unless the page itself says "MusicEvent"),
and a different name on a date that venue already has a gig.
Eventfinda and Undertheradar listings are never read (see tasks/coverage/New_Zealand.md)."""
import concurrent.futures as cf
import datetime as dt
import json
import os
import re
import sys
import time
from collections import Counter
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fetch as F  # noqa: E402
import gigclean as GC  # noqa: E402
from bs4 import BeautifulSoup  # noqa: E402

REPO, OUT = sys.argv[1], sys.argv[2]
NZT = ZoneInfo("Pacific/Auckland")
F.STATE_TZ["NZ"] = "Pacific/Auckland"
F.TODAY = dt.datetime.now(NZT).date()
F.WINDOW_END = F.TODAY + dt.timedelta(days=122)
TODAY = F.TODAY.isoformat()
F.SELLER_HOSTS = F.SELLER_HOSTS + ("undertheradar.co.nz/ticket/", "iticket.co.nz", "flicket", "ticketfairy")
F.LISTING_HOSTS = F.LISTING_HOSTS + ("undertheradar.co.nz/gig", "undertheradar.co.nz/tour", "undertheradar.co.nz/venue")
NEVER_READ = ("undertheradar", "eventfinda", "facebook.", "instagram.")

# one website for several venues: can't tell from a card which one a gig is at
MULTI = ("venuesotautahi.co.nz", "aucklandlive.co.nz", "dunedinvenues.co.nz", "aucklandstadiums.co.nz", "nzicc.co.nz",
         "skycityauckland.co.nz", "wellingtonnz.com")
# places that also have plays, ballet, talks and exhibitions: only events the page itself marks as music
MIXED = re.compile(r"theatre|theater|opera house|centre|center|museum|gardens|arena|stadium|town hall|auditorium|incubator|"
                   r"junction|the piano|avondale|vogelmorn|playhouse|church", re.I)
# these sites mark comedians and kids' shows as music too, or list club nights with no named act: always checked by hand
EYE_SITES = ("tuningfork.co.nz", "sanfran.co.nz", "bnztheatre.co.nz", "neckofthewoods.co.nz", "thebuttonfactory.co.nz")
EYE = re.compile(r"\bnye\b|new.year|year.?s.eve|christmas|waitangi|anzac|part(y|ies)\b|festival|carnival|\bfest\b|comed|podcast|"
                 r"\bnight\b|\bsounds of\b|\s\d+$", re.I)
SKIP = re.compile(r"private (hire|event|function)|closed|venue hire|master ?class|\btb[ac]\b", re.I)
PLACES = ("auckland", "wellington", "christchurch", "hamilton", "tauranga", "dunedin", "queenstown", "nelson", "napier",
          "hastings", "rotorua", "taupo", "palmerston north", "new plymouth", "whanganui", "invercargill", "whangarei",
          "gisborne", "wanaka", "raglan", "blenheim", "timaru", "oamaru", "leigh", "melbourne", "sydney", "brisbane")
GENERIC = {"live", "with", "the", "and", "band", "tour", "music", "night", "party", "show", "presents", "release", "album",
           "single", "featuring", "special", "guests", "from", "summer", "festival", "club", "quartet", "trio", "duo"}


def norm(s):
    return re.sub(r"[^a-z0-9]", "", F.html_lib.unescape(s or "").lower())


def words(s):
    return {w for w in re.findall(r"[a-z0-9]{4,}", (s or "").lower()) if w not in GENERIC}


def load(name, default=None):
    p = os.path.join(REPO, "data", "nz", name)
    return json.load(open(p, encoding="utf-8")) if os.path.exists(p) or default is None else default


def dump(name, obj):
    with open(os.path.join(REPO, "data", "nz", name), "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=1, ensure_ascii=False)
        f.write("\n")


def multi(url):
    return any(F.host(url) == h or F.host(url).endswith("." + h) for h in MULTI)


_event_to_gig = F.event_to_gig


def clean_url(u):
    """Drop tracking extras (utm_..., fbclid, brand) from a ticket link."""
    parts = F.urllib.parse.urlsplit(u or "")
    q = [(k, v) for k, v in F.urllib.parse.parse_qsl(parts.query) if not re.match(r"utm_|fbclid|gclid|_gl|brand$|did$", k, re.I)]
    return F.urllib.parse.urlunsplit(parts._replace(query=F.urllib.parse.urlencode(q)))


def tidy(n):
    """Last fixes to a gig read from a page."""
    n = dict(n, url=clean_url(n.get("url", "")))
    if n.get("time") and not "11:00" <= n["time"] <= "23:30":
        n["time"] = ""   # 23:59 means "no time given"; 06:30 is nearly always 6:30pm typed wrong
    a = re.sub(r"\s*\((mon|tue|wed|thu|fri|sat|sun)[a-z]*( night)?\)\s*$", "", n["artist"], flags=re.I)
    if a.count(",") >= 2:                       # "Ladi6, David Dallas, CHAII"
        a, rest = a.split(",", 1)
        n["support"] = ", ".join(x for x in (rest.strip(), n.get("support", "")) if x)
    if re.fullmatch(r"[A-Z][a-zāēīōū]+ [a-zāēīōū]+", a):
        a = a.title()
    n["artist"] = re.sub(r"\s+:", ":", a).strip()
    n["support"] = re.sub(r"\bspecial guests?:?\s+", "", n.get("support", ""), flags=re.I)
    return n


def event_to_gig(d, venue, base=""):
    """Australia's reader plus: the event must not be somewhere else (Valhalla's page also lists its Auckland shows)."""
    here = " ".join([venue["venue"], venue.get("city", ""), venue.get("suburb", "")] + list(venue.get("aliases") or [])).lower()
    loc = d.get("location")
    ltxt = " ".join(F.names(loc)) if loc else ""
    if isinstance(loc, dict):
        a = loc.get("address")
        ltxt += " " + (" ".join(str(x) for x in a.values() if isinstance(x, str)) if isinstance(a, dict) else str(a or ""))
    title = str(d.get("name") or "")
    named = [p for p in PLACES if re.search(r"\b" + p + r"\b", ltxt.lower())]
    if named and not any(p in here for p in named):
        return None
    m = re.search(r"(?:\b(?:in|at)\s+|[-–—|:,(]\s*)(" + "|".join(PLACES) + r")\b[\s)!.]*$", title.lower())
    if m and m.group(1) not in here:
        return None
    g = _event_to_gig(d, venue, base)
    if g:
        g["music"] = "MusicEvent" in str(d.get("@type"))
    return g


F.event_to_gig = event_to_gig


def fetch():
    t0 = time.time()
    venues = load("venue_sources.json")
    todo = [v for v in venues if v.get("url") and v.get("status") != "closed" and not any(x in v["url"].lower() for x in NEVER_READ)]
    for u, n in Counter(v["url"].split("?")[0].rstrip("/") for v in todo).items():
        if n > 1:
            F.SHARED_URLS.add(u)

    def read(v, html, final):
        gigs = F.events_from(BeautifulSoup(html, "lxml"), v, final)
        reader = "structured" if gigs else ""
        if not gigs and F.link_kind(final) not in ("listing", "resale"):
            gigs = F.gigs_from_cards(html, v, final)
            reader = "cards" if gigs else ""
        return gigs, reader

    def one(v):
        code, final, html, err = F.get(v["url"])
        r = {"venue": v["venue"], "city": v.get("city", ""), "url": v["url"], "http": code, "error": err, "gigs": [], "reader": "", "text": ""}
        if html and 200 <= code < 400:
            r["gigs"], r["reader"] = read(v, html, final)
            r["text"] = F.page_text(BeautifulSoup(html, "lxml"), final)
            F.merge_pages(r, v, html, final)
        return r

    F.pace_hosts([v["url"] for v in todo])
    with cf.ThreadPoolExecutor(8) as ex:
        res = list(ex.map(one, todo))
    need = [i for i, r in enumerate(res) if not r["gigs"] and r["http"] == 200]
    shown = F.render_pages(list(dict.fromkeys(res[i]["url"] for i in need)))
    for i in need:
        r, v, html = res[i], todo[i], shown.get(res[i]["url"])
        if not html:
            continue
        gigs, reader = read(v, html, r["url"])
        txt = F.page_text(BeautifulSoup(html, "lxml"), r["url"])
        r["rendered"] = True
        if gigs or len(txt) > len(r["text"]):
            r["gigs"], r["reader"], r["text"] = gigs, reader, txt
            r.pop("pages", None)
            F.merge_pages(r, v, html, r["url"])
    for r in res:
        txt = r.pop("text", "")
        r["hash"] = F.listing_hash(txt) if txt else ""
        if txt:
            r["cache"] = f'nz/venues/{F.slugify(r["venue"])}-{F.slugify(r["city"])}.txt'
            F.save(r["cache"], f'{r["venue"]} ({r["city"]})\nSOURCE: {r["url"]}\nFETCHED: {TODAY}\n\n{txt}')
    json.dump({"day": TODAY, "venues": res, "not_gigs": GC.LOG[:300], "seconds": int(time.time() - t0)},
              open(os.path.join(OUT, "nz.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"New Zealand: {len(res)} venue pages, {sum(1 for r in res if r['gigs'])} with gigs, in {int(time.time() - t0)}s")


def apply(report=False):
    res = json.load(open(os.path.join(OUT, "nz.json"), encoding="utf-8"))
    venues, gigs = load("venue_sources.json"), load("gigs_found.json")
    mem = load("read_memory.json", {"never": [], "written": [], "gone": []})
    by = {(v["venue"], v.get("city", "")): v for v in venues}
    key = lambda g: f'{g["venue"]}|{g["city"]}|{g["date"]}|{norm(g["artist"])}'
    have = {key(g) for g in gigs}
    slugs = {F.slugify(v["venue"]): v["venue"] for v in venues if len(F.slugify(v["venue"])) >= 7}
    written = {k for k in mem.get("written", []) if k.split("|")[2] >= TODAY}
    # a gig this program added that has since gone was removed or renamed on purpose: never add it again
    gone = {k for k in mem.get("gone", []) if k.split("|")[2] >= TODAY} | (written - have)
    never = {norm(x) for x in mem.get("never", [])}
    added, times, links, sold, judge, unread, failed, changed = [], 0, 0, 0, [], [], [], []
    for r in res["venues"]:
        v = by.get((r["venue"], r["city"]))
        if not v or v.get("url") != r["url"]:
            continue
        old = v.get("auto", {})
        auto = {"date": TODAY, "http": r["http"], "gigs": len(r["gigs"])}
        if r.get("cache"):
            auto["cache"] = r["cache"]
        if r.get("hash"):
            auto["hash"], auto["changed"] = r["hash"], old.get("changed", TODAY) if old.get("hash") == r["hash"] else TODAY
        auto["result"] = "ok" if r["gigs"] else "no-gigs-read" if r["http"] and 200 <= r["http"] < 400 else "error"
        v["auto"] = auto
        if not r["gigs"]:
            (unread if auto["result"] == "no-gigs-read" else failed).append(
                {"venue": r["venue"], "city": r["city"], "url": r["url"], "cache": r.get("cache", ""), "error": r.get("error", "")})
            continue
        mixed = bool(multi(r["url"]) or MIXED.search(r["venue"]))
        eye = any(F.host(r["url"]).endswith(h) for h in EYE_SITES)
        for n in map(tidy, r["gigs"]):
            if SKIP.search(n["artist"]):
                continue
            path = F.urllib.parse.urlparse(n["url"]).path.lower()
            day = [g for g in gigs if g["date"] == n["date"] and g["venue"] == v["venue"] and g["city"] == v.get("city", "")]
            a = norm(n["artist"])
            same = next((g for g in day if a and (a in norm(g["artist"]) or norm(g["artist"]) in a or a in norm(g.get("support", ""))
                                                  or words(n["artist"]) & words(g["artist"] + " " + g.get("support", "")))), None)
            sells = F.link_kind(n.get("url", "")) == "seller"
            if same:
                if n.get("time") and not same.get("time"):
                    same["time"] = n["time"]
                    times += 1
                if sells and F.link_kind(same.get("url", "")) != "seller" and a == norm(same["artist"]):
                    changed.append([same["date"], same["artist"], same["url"], n["url"]])
                    same["url"] = n["url"]
                    same.pop("linktype", None)
                    links += 1
                if n.get("soldout") and not same.get("soldout") and a == norm(same["artist"]):
                    same["soldout"] = True
                    sold += 1
                continue
            k = f'{v["venue"]}|{v.get("city", "")}|{n["date"]}|{a}'
            why = ""
            if k in gone or a in never:
                continue
            if day:
                why = "that venue already has a gig on this date under another name: " + day[0]["artist"]
            elif any(g["date"] == n["date"] and norm(g["artist"]) == a for g in gigs):
                why = "this act is already listed somewhere else on this date"
            elif any(sl in path and name != v["venue"] and sl not in F.slugify(v["venue"]) for sl, name in slugs.items()):
                why = "the gig's address names another venue"
            elif eye or EYE.search(n["artist"]) or EYE.search(re.sub(r"[-\d]+", " ", path.rstrip("/").rsplit("/", 1)[-1]).strip()):
                why = "check it's live music with a named act (not comedy, a party or a club night)"
            elif mixed and not n.get("music"):
                why = "theatre, hall or shared page: check that it's music and at this venue"
            if why:
                judge.append({"artist": n["artist"], "support": n.get("support", ""), "date": n["date"], "time": n.get("time", ""),
                              "venue": v["venue"], "city": v.get("city", ""), "url": n.get("url", ""), "why": why})
                continue
            url = n.get("url") or r["url"]
            if F.link_kind(url) in ("listing", "resale"):
                url = r["url"]
            g = {"artist": n["artist"], "support": n.get("support", ""), "date": n["date"], "time": n.get("time", ""),
                 "venue": v["venue"], "city": v.get("city", ""), "state": "NZ", "suburb": v.get("suburb") or v.get("city", ""),
                 "url": url, "info": "", "soldout": bool(n.get("soldout")), "genre": "", "source": r["url"], "added": TODAY}
            if url.rstrip("/") == r["url"].rstrip("/"):
                g["linktype"] = "venue"
            gigs.append(g)
            added.append(g)
            written.add(k)
        v["checked"], v["status"] = TODAY, "active"
    gigs.sort(key=lambda g: (g["date"], g["venue"], g["artist"]))
    read = sum(1 for r in res["venues"] if r["gigs"])
    summary = (f"New Zealand venue reader: {read} of {len(res['venues'])} pages read, {len(added)} new gigs, {times} start times, "
               f"{links} better ticket links, {sold} sold out, {len(judge)} left to check by hand")
    if not report:
        dump("gigs_found.json", gigs)
        dump("venue_sources.json", venues)
        dump("read_memory.json", {"_about": "Kept by scripts/fetcher/nz.py. 'never': acts it must not add. 'written': gigs it added "
                                            "(venue|city|date|name). 'gone': ones since removed or renamed by hand, never added again.",
                                  "never": mem.get("never", []), "written": sorted(written - gone), "gone": sorted(gone)})
    open(os.path.join(OUT, "nz_summary.txt"), "w").write(summary)
    F.save("nz/index.json", json.dumps({"day": res["day"], "summary": summary, "added": added, "links_changed": changed, "check_by_hand": judge,
                                        "pages_without_gigs_read": unread, "blocked_or_error": failed,
                                        "not_gigs_skipped": res.get("not_gigs", []), "raw": res["venues"] if report else None},
                                       ensure_ascii=False, indent=1))
    print(summary)


if __name__ == "__main__":
    if sys.argv[3] == "fetch":
        fetch()
    else:
        apply("--report" in sys.argv)
