#!/usr/bin/env python3
"""Apply the fetcher's results (results.json from fetch.py) to the repo's data files.

Safe to re-run on a freshly pulled checkout (the workflow does that if another task
pushed in the meantime). Prints a one-line summary used as the commit message.

Usage: python3 scripts/fetcher/apply.py <repo dir> <out dir>
"""
import datetime as dt
import json
import os
import re
import sys
from zoneinfo import ZoneInfo

REPO, OUT = sys.argv[1], sys.argv[2]
TODAY = dt.datetime.now(ZoneInfo("Australia/Sydney")).date().isoformat()
sys.path.insert(0, os.path.dirname(__file__))
from fetch import link_kind, slugify, event_to_gig, fix_caps, host, SHORT_HOSTS  # noqa: E402
import sweep as SW  # noqa: E402


def load(name):
    return json.load(open(os.path.join(REPO, "data", name)))


def dump(name, obj):
    with open(os.path.join(REPO, "data", name), "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=1, ensure_ascii=False)
        f.write("\n")


def norm(s):
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


BAD_PLACE = re.compile(r"^(tba|tbc|to be (announced|confirmed)|online|virtual|various|secret|private|livestream|"
                       r"multiple venues|various venues|location tba|address (provided|on)|see (below|details)|venue$|\d)", re.I)
NOT_A_VENUE = re.compile(r"\b(park|reserve|beach|gardens?|school|college|library|campus|oval|showground|foreshore|"
                         r"cruise|boat|vessel|winery tour|office|level \d|suite|online)\b", re.I)
NOT_GIG = re.compile(r"\b(fitness|ecstatic dance|meetup|meet-up|expo|walk|run club|class|classes|lesson|lessons|seminar|"
                     r"conference|networking|retreat|ceremony|church service|fundraiser dinner|gala dinner|awards|"
                     r"festival of lights|fair|fete|parade|swap|sessions on|drop-in|kids|toddler|baby|family day)\b", re.I)
RESIDENCY = re.compile(r"\b(mondays|tuesdays|wednesdays|thursdays|fridays|saturdays|sundays|weekly|every (mon|tue|wed|thu|fri|sat|sun)\w*|"
                       r"series|session[s]?|night!?$|party$)\b", re.I)
DECOR = re.compile(r"[★☆☼✦✧✨🎶🎵🎸🎤🔥💃🏻•]+")
DATE_WORDS = re.compile(r"\b(mon|tue|wed|thu|fri|sat|sun)[a-z]*\.?,?\s+\d{1,2}(st|nd|rd|th)?\s+(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\b\.?(\s+20\d\d)?|"
                        r"\b\d{1,2}(st|nd|rd|th)?\s+(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*(\s+20\d\d)?\b|\bvol\.?\s*\d+\b", re.I)


def tidy_title(t, city=""):
    t = DECOR.sub(" - ", t or "")
    t = DATE_WORDS.sub("", t)
    m = re.search(r"\s*[-–:|]?\s*\blive (at|@|in)\b.*$", t, flags=re.I)
    if m and m.start() > 2:
        t = t[:m.start()]
    if city:
        t = re.sub(r"\s+" + re.escape(city) + r"\s*(?=-|$)", " ", t, flags=re.I)
    parts = [p.strip(" -–:,") for p in re.split(r"\s+-\s+", t) if p.strip(" -–:,")]
    return " - ".join(parts)


def clean_support(sup, artist):
    """Support acts as a plain list: no "special guests", tour names or the headliner repeated."""
    sup = re.sub(r"^\s*(supported by|support from|support:|with special guests?|special guests?:?|plus special guests?|guests?:?|with|w/|\+)\s*",
                 "", sup or "", flags=re.I)
    out = []
    for p in re.split(r"\s*(?:,|\s\+\s|\|)\s*", sup):
        p = p.strip(" .-–")
        if not p or re.fullmatch(r"(special guests?|guests?|tba|more|and more|plus more|\d+)", p, re.I):
            continue
        if re.search(r"\btour\b|\blaunch\b|\bpresents?\b|\btickets?\b", p, re.I):
            continue
        if p.lower() == (artist or "").lower():
            continue
        out.append(fix_caps(p))
    return ", ".join(dict.fromkeys(out))[:200]


# sellers that mostly sell gigs: one music gig on sale is enough to add a venue we don't know
# (general sellers like Humanitix need two, since they sell lots of one-off events)
GIG_SELLERS = ("Oztix", "Live Nation", "Ticketmaster", "Moshtix", "DICE", "Megatix")
TRUSTED = ("Ticketmaster", "Moshtix", "Oztix", "DICE", "Live Nation", "Megatix", "Ticketek")


def apply_sweeps(res, venues, gigs):
    """Gigs the ticket sellers are selling -> the venue they're at (adding venues we don't have)."""
    events = res.get("sweep_events")
    if events is None:
        return gigs, {}
    json.dump(events, open(os.path.join(REPO, "data", "seller_events.json"), "w", encoding="utf-8"),
              indent=0, ensure_ascii=False, sort_keys=True)
    idx = SW.VenueIndex(venues)
    by_key = {(v["venue"], v.get("city", "")): i for i, v in enumerate(venues) if v.get("status") != "closed"}
    st = {"events": 0, "matched": 0, "new_gigs": 0, "better_links": 0, "new_venues": 0, "cancelled": 0, "soldout": 0}
    by_venue = {}
    for i, g in enumerate(gigs):
        by_venue.setdefault((g.get("venue"), g.get("city")), {})[(norm(g["artist"]), g["date"])] = i
    cancelled_urls = {u for u, r in events.items() if r.get("status") == "cancelled"}
    drop = set()
    for i, g in enumerate(gigs):
        if g.get("url") in cancelled_urls:
            drop.add(i)
    st["cancelled"] = len(drop)
    fed = {}
    # where we already know a suburb's city (from gigs already listed), use it
    suburb_city = {}
    for g in gigs:
        if g.get("suburb") and g.get("city"):
            suburb_city.setdefault((g["suburb"].strip().lower(), g.get("state", "")), g["city"])
    town_state = {}
    for v in venues:
        if v.get("city"):
            k = v["city"].lower()
            town_state[k] = v.get("state", "") if town_state.get(k, v.get("state", "")) == v.get("state", "") else ""
    towns = {}
    for v in venues:
        if v.get("city") and v.get("status") != "closed" and len(v["city"]) >= 4:
            towns.setdefault(v.get("state", ""), set()).add(v["city"])
    wpath = os.path.join(REPO, "data", "venue_websites.json")
    sites = json.load(open(wpath)) if os.path.exists(wpath) else {}
    n_sites = len(sites)
    # a place we don't know becomes a new venue only once it has 2+ music events on sale
    place_count = {}
    for r in events.values():
        if r.get("venue") and r.get("state") and not r.get("noevent"):
            place_count[(SW.nkey(r["venue"]), r["state"])] = place_count.get((SW.nkey(r["venue"]), r["state"]), 0) + 1
    for u, r in sorted(events.items(), key=lambda x: x[1].get("first", "")):
        if r.get("noevent") or r.get("status") == "cancelled" or not r.get("venue"):
            continue
        if r.get("for_venue"):
            # read from that venue's own organiser page (Eventbrite): it's at that venue
            j = by_key.get(tuple(r["for_venue"]))
            if j is not None:
                r = dict(r, venue=venues[j]["venue"], state=venues[j].get("state", ""), _vi=j)
        if not r.get("state") and not r.get("match_only"):
            st_guess = town_state.get((r.get("locality") or "").lower())
            if st_guess:
                r = dict(r, state=st_guess)
        if not r.get("state"):
            j = idx.match_any_state(r["venue"])
            if j is None:
                continue
            r = dict(r, state=venues[j]["state"], _vi=j)
        music = r.get("music") or "MusicEvent" in r.get("type", "") or r.get("seller") in ("Moshtix", "DICE", "Ticketmaster")
        if not music or NOT_GIG.search(r.get("name", "")):
            continue
        st["events"] += 1
        r["locality"] = (r.get("locality") or "").strip().strip(",")
        loc_key = (r["locality"].lower(), r["state"])
        city = suburb_city.get(loc_key) or SW.city_of(r.get("locality"), r.get("postcode"), r["state"])
        if city not in SW.METROS and r.get("region_hint") in SW.METROS:
            city = r["region_hint"]    # Eventfinda: ".../sydney/cronulla" -> Sydney
        if city not in SW.METROS:
            # "One Nightclub Bundaberg" in Avoca -> Bundaberg: a known town named in the venue's name
            named = [t for t in towns.get(r["state"], ()) if t.lower() in r["venue"].lower()]
            if named:
                city = max(named, key=len)
        vi = r["_vi"] if "_vi" in r else idx.match(r["venue"], r["state"], city, r.get("locality", ""), u)
        if vi is None:
            r["venue"] = re.sub(r"\s*\([^)]*\d[^)]*\)\s*$", "", r["venue"]).strip()   # "(25 Smith Rd ...)"
            city = city.split(",")[0].strip()
            if r.get("match_only") or BAD_PLACE.search(r["venue"]) or re.search(r"\b(tba|tbc|crawl)\b", r["venue"], re.I) or NOT_A_VENUE.search(r["venue"]) or len(r["venue"]) < 3 or not city \
                    or len(r["venue"]) > 60 \
                    or place_count.get((SW.nkey(r["venue"]), r["state"]), 0) < (1 if r.get("seller") in GIG_SELLERS else 2):
                continue
            venues.append({"venue": r["venue"].strip(), "city": city, "state": r["state"], "url": "", "checked": TODAY,
                           "status": "active", "found_by": f"{r['seller']} sweep",
                           "suburb": r.get("locality", "") if city in SW.METROS else city})
            vi = len(venues) - 1
            idx = SW.VenueIndex(venues)
            site = r.get("website") or ""
            if site.startswith("http") and link_kind(site) == "other":
                sites[re.sub(r"[^a-z0-9]+", "-", (venues[vi]["venue"] + "-" + city).lower().replace("&", "and").replace("'", "")).strip("-")] = site
            st["new_venues"] += 1
            nv = st.setdefault("new_venues_by_seller", {})
            nv[r["seller"]] = nv.get(r["seller"], 0) + 1
        v = venues[vi]
        title = tidy_title(r["name"], v.get("city", ""))
        if not r.get("performers") and RESIDENCY.search(title):
            continue  # weekly nights / series with no named act
        d = {"@type": r.get("type") or "Event", "name": title, "startDate": r["start"], "url": u,
             "performer": [{"name": p} for p in r.get("performers", [])]}
        if r.get("buy"):
            d["offers"] = {"url": r["buy"]}
        if r.get("soldout"):
            d["offers"] = dict(d.get("offers", {}), availability="SoldOut")
        g = event_to_gig(d, v)
        if not g:
            continue
        g["support"] = re.sub(r"\s*[|–-]\s*(free entry|free|tickets.*|sold out|all ages|18\+).*$", "", g.get("support", ""), flags=re.I).strip()
        if r.get("support") and not g.get("support"):
            g["support"] = r["support"].strip()[:200]
        g["support"] = clean_support(g.get("support", ""), g["artist"])
        st["matched"] += 1
        key = (v["venue"], v.get("city", ""))
        fed.setdefault(vi, set()).add(r["seller"])
        known = by_venue.setdefault(key, {})
        k = (norm(g["artist"]), g["date"])
        if k in known:
            o = gigs[known[k]]
            if link_kind(o.get("url", "")) != "seller" and link_kind(g["url"]) == "seller":
                o["info"] = o.get("url", "")
                o["url"] = g["url"]
                st["better_links"] += 1
            if g.get("soldout") and not o.get("soldout"):
                o["soldout"] = True
                st["soldout"] += 1
            if not o.get("time") and g.get("time"):
                o["time"] = g["time"]
            continue
        new = {"artist": g["artist"], "support": g.get("support", ""), "date": g["date"], "time": g.get("time", ""),
               "venue": v["venue"], "city": v.get("city", ""), "state": v.get("state", ""),
               "suburb": v.get("suburb") or (r.get("locality", "") if v.get("city") in SW.METROS else v.get("city", "")),
               "url": g["url"], "genre": "", "source": f"{r['seller']} sweep", "added": TODAY}
        if g.get("info"):
            new["info"] = g["info"]
        if g.get("soldout"):
            new["soldout"] = True
        gigs.append(new)
        known[k] = len(gigs) - 1
        st["new_gigs"] += 1
        by_seller = st.setdefault("new_gigs_by_seller", {})
        by_seller[r["seller"]] = by_seller.get(r["seller"], 0) + 1
    for vi, sellers in fed.items():
        venues[vi]["sweep"] = {"date": TODAY, "sellers": sorted(sellers)}
        if venues[vi].get("status") in ("unchecked", "no-listings"):
            venues[vi]["status"] = "active"
    gigs = [g for i, g in enumerate(gigs) if i not in drop]
    found = (res.get("sweep_report") or {}).get("places_found") or []
    if found:
        cpath = os.path.join(REPO, "data", "seller_sweeps.json")
        cfg = json.load(open(cpath))
        for sl in cfg.get("sellers", []):
            if sl.get("name") == "Humanitix":
                have = set(sl.get("places", []))
                new = [p for p in found if p not in have]
                if new:
                    sl["places"] = sl.get("places", []) + new
                    st["new_places"] = len(new)
                    json.dump(cfg, open(cpath, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    if len(sites) > n_sites:
        json.dump(sites, open(wpath, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    return gigs, st


def main():
    res = json.load(open(os.path.join(OUT, "results.json")))
    venues = load("venue_sources.json")
    gigs = load("gigs_found.json")
    tours = load("tours.json")
    by_name = {(v["venue"], v.get("city", "")): i for i, v in enumerate(venues)}

    # past gigs drop off
    gigs = [g for g in gigs if g.get("date", "") >= TODAY]

    refreshed, added_total, direct, nogigs, failed, cards_venues = 0, 0, 0, 0, 0, 0
    for r in res["venues"].values():
        i = by_name.get((r["venue"], r["city"]))
        if i is None:
            continue  # venue renamed/removed since the fetch
        v = venues[i]
        auto = {"date": TODAY, "http": r["http"], "gigs": len(r["gigs"])}
        if r.get("rendered"):
            auto["rendered"] = True
        if r.get("cache"):
            auto["cache"] = r["cache"]
        if r.get("hash"):
            auto["hash"] = r["hash"]
            old = v.get("auto", {})
            # when the listing last changed (Claude reads changed pages first)
            auto["changed"] = old.get("changed", TODAY) if old.get("hash") == r["hash"] else TODAY
        if r["gigs"]:
            auto["result"] = "ok"
            if r.get("reader"):
                auto["reader"] = r["reader"]
            subs = [g.get("suburb") for g in gigs if g.get("venue") == v["venue"] and g.get("city") == v.get("city") and g.get("suburb")]
            vsub = max(set(subs), key=subs.count) if subs else ""
            old = {(norm(g["artist"]), g["date"]): g for g in gigs
                   if g.get("venue") == v["venue"] and g.get("city") == v.get("city")}
            others = [g for g in gigs if not (g.get("venue") == v["venue"] and g.get("city") == v.get("city"))]
            fresh = []
            for n in r["gigs"]:
                o = old.get((norm(n["artist"]), n["date"]), {})
                g = {"artist": n["artist"], "support": n.get("support") or o.get("support", ""),
                     "date": n["date"], "time": n.get("time") or o.get("time", ""),
                     "venue": v["venue"], "city": v.get("city", ""), "state": v.get("state", ""),
                     "suburb": o.get("suburb") or v.get("suburb") or vsub or (v.get("city") if v.get("city") not in
                               ("Sydney", "Melbourne", "Brisbane", "Perth", "Adelaide", "Canberra", "Hobart", "Darwin") else ""),
                     "url": n.get("url", ""), "genre": o.get("genre", ""), "source": r["url"],
                     "added": o.get("added", TODAY)}
                # keep a better link found earlier (e.g. Claude found the real seller for a Songkick listing)
                if o.get("url") and link_kind(o["url"]) == "seller" and link_kind(g["url"]) != "seller":
                    g["info"] = g["url"]
                    g["url"] = o["url"]
                elif n.get("info") or o.get("info"):
                    g["info"] = n.get("info") or o.get("info")
                if not g["url"]:
                    g["url"] = r["url"] if link_kind(r["url"]) in ("seller", "other") else (o.get("url") or r["url"])
                if n.get("soldout") or o.get("soldout"):
                    g["soldout"] = True
                if o.get("linkfix"):
                    g["linkfix"] = o["linkfix"]
                if link_kind(g["url"]) == "seller" and (norm(n["artist"]), n["date"]) not in old:
                    direct += 1
                fresh.append(g)
            added_total += sum(1 for n in r["gigs"] if (norm(n["artist"]), n["date"]) not in old)
            if r.get("reader") == "cards":
                cards_venues += 1
            if r.get("reader") == "cards":
                # read from the page's layout, not structured data: keep the gigs already listed (Claude's reads,
                # sweeps) and only add new ones (same date + a similar name counts as the same gig)
                mine = [g for g in gigs if g.get("venue") == v["venue"] and g.get("city") == v.get("city")]
                def same(a, b):
                    if a["date"] != b["date"]:
                        return False
                    x, y = norm(a["artist"]), norm(b["artist"])
                    return bool(x and y) and (x in y or y in x)
                fresh = [g for g in fresh if not any(same(g, o) for o in mine)]
                for g in fresh:
                    g["source"] = r["url"] + " (page layout)"
                gigs = gigs + fresh
            else:
                gigs = others + fresh
            v["checked"] = TODAY
            v["status"] = "active"
            refreshed += 1
        elif r["http"] and 200 <= r["http"] < 400:
            auto["result"] = "no-gigs-read"  # page loaded but no structured gigs: Claude reads the cached text
            nogigs += 1
        else:
            if "out of time" in (r.get("error") or ""):
                continue  # not reached this run: leave the venue as it was
            auto["result"] = "blocked" if r["http"] in (401, 403, 406, 429, 503) or "refusing" in (r.get("error") or "") else "error"
            auto["error"] = r.get("error") or f"HTTP {r['http']}"
            failed += 1
        v["auto"] = auto

    gigs, sweep_st = apply_sweeps(res, venues, gigs)

    # seller pages: sold out / cancelled / gone
    sell = res.get("sellers", {})
    sold, cancelled = 0, 0
    keep = []
    for g in gigs:
        s = sell.get(g.get("url", ""), {}).get("status")
        if s == "cancelled":
            cancelled += 1
            continue
        if s == "soldout" and not g.get("soldout"):
            g["soldout"] = True
            sold += 1
        keep.append(g)
    gigs = keep
    tours_sold = 0
    for t in tours:
        rows = [r for r in t.get("dates", []) if r[0] >= TODAY and len(r) > 3]
        st = [sell.get(r[3], {}).get("status") for r in rows]
        if rows and all(x == "soldout" for x in st) and not t.get("soldout"):
            t["soldout"] = True
            tours_sold += 1

    # short Tickets links (frntr.co, untld.group...) -> the seller page they lead to
    links_resolved = 0
    for t in tours:
        for row in t.get("dates", []):
            if len(row) > 3 and isinstance(row[3], str) and host(row[3]) in SHORT_HOSTS:
                fin = sell.get(row[3], {}).get("final", "")
                path = re.sub(r"^https?://[^/]+", "", fin).split("?")[0].strip("/")
                if fin and link_kind(fin) == "seller" and path:
                    row[3] = fin
                    links_resolved += 1

    ppath = os.path.join(REPO, "data", "promoters.json")
    if os.path.exists(ppath):
        promoters = load("promoters.json")
        for pr in promoters:
            r = res.get("promoters", {}).get(pr.get("name"))
            if r:
                old = pr.get("auto", {})
                oldp = old.get("pages", {})
                pages = {}
                # when each page last changed: Claude's promoter task only re-reads pages changed since "checked"
                for pg in r.get("pages", []):
                    if pg.get("hash"):
                        o = oldp.get(pg["url"], {})
                        pg["changed"] = o.get("changed", TODAY) if o.get("hash") == pg["hash"] else TODAY
                        pages[pg["url"]] = {"hash": pg["hash"], "changed": pg["changed"]}
                    elif pg["url"] in oldp:
                        pages[pg["url"]] = oldp[pg["url"]]  # not loaded this run: keep what we had
                auto = {"date": TODAY, "http": r.get("http"), "tour_pages": len(r.get("pages", [])),
                        "cache": r.get("cache", "")}
                if r.get("hash"):
                    auto["hash"] = r["hash"]
                    r["changed"] = auto["changed"] = old.get("changed", TODAY) if old.get("hash") == r["hash"] else TODAY
                auto["changed_pages"] = sum(1 for pg in r.get("pages", []) if pg.get("changed", "") >= (pr.get("checked") or "0"))
                auto["pages"] = pages
                pr["auto"] = auto
        dump("promoters.json", promoters)

    gigs.sort(key=lambda g: (g.get("date", ""), g.get("venue", ""), g.get("artist", "")))
    dump("gigs_found.json", gigs)
    dump("venue_sources.json", venues)
    dump("tours.json", tours)
    # the real backlog: page copies Claude hasn't read at their current version, and blocked venues that still
    # need a better link (ones Claude has noted as Moshtix/Ticketek-only or with no online listing are parked)
    to_read, need_link, parked = 0, 0, 0
    for v in venues:
        a = v.get("auto", {})
        if v.get("status") == "closed" or a.get("date") != TODAY:
            continue
        if a.get("result") == "no-gigs-read" and v.get("read_hash") != a.get("hash"):
            to_read += 1
        elif a.get("result") in ("blocked", "error"):
            note = v.get("note", "")
            if "fetcher can't read" in note or "no online gig listing found" in note:
                parked += 1
            else:
                need_link += 1
    summary = (f"Gig fetcher: {refreshed} venues read ({cards_venues} from page layout), {added_total} new gigs ({direct} with direct seller links), "
               f"{to_read} need reading (new or changed; {nogigs} pages without structured gigs in all), "
               f"{failed} blocked/errors ({need_link} need a new link, {parked} parked: no readable listing), "
               f"{sold} sold out, {cancelled} cancelled removed"
               + (f", {tours_sold} tours sold out" if tours_sold else "")
               + (f", {links_resolved} short ticket links resolved" if links_resolved else "")
               + (f"; seller sweeps: {sweep_st['new_gigs']} new gigs, {sweep_st['new_venues']} new venues, "
                  f"{sweep_st['better_links']} better ticket links" if sweep_st else ""))
    open(os.path.join(OUT, "summary.txt"), "w").write(summary)
    # small report next to the cache so Claude knows what's left
    left = [{"index": int(k), "venue": r["venue"], "city": r["city"], "url": r["url"], "http": r["http"],
             "error": r.get("error", ""), "cache": r.get("cache", "")}
            for k, r in res["venues"].items() if not r["gigs"]]
    os.makedirs(os.path.join(OUT, "cache"), exist_ok=True)
    json.dump({"run": res["run"], "summary": summary, "seconds": res.get("seconds"),
               "venues_without_gigs_read": left,
               "backlog": {"need_reading": to_read, "need_link": need_link, "parked": parked,
                           "no_gigs_read": nogigs, "blocked_or_error": failed},
               "promoters": {k: {kk: vv for kk, vv in p.items()} for k, p in res.get("promoters", {}).items()},
               "sellers": sell, "sweeps": res.get("sweep_report", {}), "sweep_stats": sweep_st},
              open(os.path.join(OUT, "cache", "index.json"), "w"), indent=1, ensure_ascii=False)
    print(summary)


if __name__ == "__main__":
    main()
