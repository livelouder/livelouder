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
from fetch import link_kind, slugify, event_to_gig, fix_caps, host, SHORT_HOSTS, REGION_LISTING  # noqa: E402
import sweep as SW  # noqa: E402
import gigclean as GC  # noqa: E402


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
NOT_GIG = re.compile(r"\b(fitness|ecstatic dance|meetup|meet-up|expo|charity walk|walking tour|run club|"
                     r"(art|dance|yoga|cooking|music|guitar|singing|craft|pottery) (class|classes|lesson|lessons)|masterclass|seminar|"
                     r"conference|networking|retreat|ceremony|church service|fundraiser dinner|gala dinner|awards|"
                     r"festival of lights|craft fair|school fair|street fair|fete|parade|swap|sessions on|drop-in|kids'? (show|disco|club|party|concert)|toddler|baby|family day)\b", re.I)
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
    # gigs we've already listed, by their ticket page: a gig the venue gig finder renamed, moved to the right venue
    # or merged keeps its url, so it isn't added again under the seller's raw name
    by_url = {}
    for i, g in enumerate(gigs):
        for u in (g.get("url"), g.get("info")):
            if u:
                by_url.setdefault((u, g.get("date")), i)
    # sweep gigs added on earlier runs ("url|date" -> day added): if one is gone now, someone removed it on purpose
    # (not a gig, a duplicate, a festival...), so it isn't put back every run
    mpath = os.path.join(REPO, "data", "sweep_memory.json")
    mem = json.load(open(mpath)) if os.path.exists(mpath) else {}
    added = {k: d for k, d in mem.get("added", {}).items() if k.rsplit("|", 1)[-1] >= TODAY}
    for g in gigs:
        if g.get("source", "").endswith(" sweep") and g.get("url"):
            added.setdefault(f'{g["url"]}|{g["date"]}', g.get("added", TODAY))
    st_kept_out = 0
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
        GC.finalize(g, v, g.get("url", ""))
        if not g["artist"]:
            continue
        st["matched"] += 1
        known_i = by_url.get((u, g["date"]))
        if known_i is None and g.get("url"):
            known_i = by_url.get((g["url"], g["date"]))
        if known_i is not None:
            o = gigs[known_i]
            fed.setdefault(vi, set()).add(r["seller"])
            if g.get("soldout") and not o.get("soldout"):
                o["soldout"] = True
                st["soldout"] += 1
            if not o.get("time") and g.get("time"):
                o["time"] = g["time"]
            continue
        if f'{u}|{g["date"]}' in added or (g.get("url") and f'{g["url"]}|{g["date"]}' in added):
            st_kept_out += 1
            continue
        key = (v["venue"], v.get("city", ""))
        fed.setdefault(vi, set()).add(r["seller"])
        known = by_venue.setdefault(key, {})
        k = (norm(g["artist"]), g["date"])
        if k in known:
            o = gigs[known[k]]
            if link_kind(o.get("url", "")) != "seller" and link_kind(g["url"]) == "seller":
                o["info"] = o.get("url", "")
                o["url"] = g["url"]
                o.pop("linktype", None)   # a real ticket seller now: "Get tickets", not "Venue info"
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
        by_url[(u, g["date"])] = len(gigs) - 1
        added[f'{u}|{g["date"]}'] = TODAY
        st["new_gigs"] += 1
        by_seller = st.setdefault("new_gigs_by_seller", {})
        by_seller[r["seller"]] = by_seller.get(r["seller"], 0) + 1
    st["removed_by_hand_kept_out"] = st_kept_out
    with open(mpath, "w", encoding="utf-8") as f:
        json.dump({"_about": "Sweep gigs the gig fetcher has added (\"<ticket url>|<date>\": day added). If one is no "
                   "longer in gigs_found.json it was removed on purpose, so the sweeps don't add it again.",
                   "added": dict(sorted(added.items()))}, f, indent=0, ensure_ascii=False)
        f.write("\n")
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


def site_slug(name, city):
    return re.sub(r"[^a-z0-9]+", "-", (name + "-" + city).lower().replace("&", "and").replace("'", "").replace("’", "")).strip("-")


def venue_page(v, sites):
    """The venue's own page for a gig with no ticket seller: (url, linktype). Its listing url if that's the venue's
    own site ("venue"), its page on a ticket seller (no linktype), else its official website ("venue")."""
    u = v.get("url", "")
    if u and link_kind(u) == "seller":
        return u, ""
    if u and link_kind(u) == "other" and not REGION_LISTING.search(host(u)):
        return u, "venue"
    w = sites.get(site_slug(v.get("venue", ""), v.get("city", "")), "")
    if w and link_kind(w) == "other":
        return w, "venue"
    return "", ""


def fix_link(g, v, sites):
    """TICKET LINKS order for a gig the program read: seller > venue's own page ("linktype": "venue", guide kept in
    "info") > the guide. Resale: Tixel only when sold out; Viagogo/StubHub/Twickets never (not even in "info").
    Returns "venue", "info", "drop" or ""."""
    def banned(u):
        return link_kind(u) == "resale" and not ("tixel" in host(u) and g.get("soldout"))
    if g.get("info") and link_kind(g["info"]) == "resale" and "tixel" not in host(g["info"]):
        g.pop("info")
    u = g.get("url", "")
    k = link_kind(u)
    if k == "seller":
        g.pop("linktype", None)
        return ""
    if k == "listing" or banned(u):
        vu, lt = venue_page(v, sites)
        if vu:
            if k == "listing":
                g["info"] = u
            g["url"] = vu
            if lt:
                g["linktype"] = lt
            else:
                g.pop("linktype", None)
            return "venue"
        if banned(u):
            info = g.get("info", "")
            if info and not banned(info):
                g["url"] = info
                g.pop("info", None)
                return "info"
            return "drop"
    return ""


def shared_pages(venues, read=None):
    """Venues listed from the same page (same listing address, or the same page copy): every show appears at each.
    Reported so the venue gig finder can merge them (e.g. Brunswick Ballroom and Brunswick Artists' Bar)."""
    groups = {}
    for v in venues:
        if v.get("status") == "closed":
            continue
        a = v.get("auto", {})
        u = (v.get("url") or "").split("#")[0].split("?")[0].rstrip("/").lower()
        u = re.sub(r"^https?://(www\.)?", "", u)
        if u and link_kind(v["url"]) != "listing":
            groups.setdefault(("url", u), []).append(v)
        if a.get("date") == TODAY and a.get("hash") and a.get("result") in ("ok", "no-gigs-read") and u \
                and link_kind(v["url"]) == "other":
            # same page copy on the same site (not ticket sellers or gig guides, whose empty pages look alike)
            groups.setdefault(("copy", a["hash"] + " " + host(v["url"])), []).append(v)
    # the same shows read for two venues (3+ gigs, at least 80% the same): e.g. two rooms listed on one page
    read = {k: s for k, s in (read or {}).items() if len(s) >= 3}
    keys = sorted(read)
    vby = {(v["venue"], v.get("city", "")): v for v in venues if v.get("status") != "closed"}
    for i, a in enumerate(keys):
        for b in keys[i + 1:]:
            sa, sb = read[a], read[b]
            if a in vby and b in vby and len(sa & sb) >= 0.8 * max(len(sa), len(sb)):
                groups.setdefault(("gigs", "|".join(sorted({a[0], b[0]}))), []).extend([vby[a], vby[b]])
    out, done = [], set()
    for (kind, key), vs in sorted(groups.items(), key=lambda x: x[0]):
        names = sorted({f'{v["venue"]} ({v.get("city", "")})' for v in vs})
        if len(names) < 2 or tuple(names) in done or (kind == "copy" and len(names) > 6):
            continue
        done.add(tuple(names))
        out.append({"same": {"url": "listing url", "copy": "page copy", "gigs": "gigs read"}[kind],
                    "page": key if kind == "url" else (vs[0].get("url") or ""), "venues": names})
    return out


def main():
    res = json.load(open(os.path.join(OUT, "results.json")))
    venues = load("venue_sources.json")
    gigs = load("gigs_found.json")
    tours = load("tours.json")
    by_name = {(v["venue"], v.get("city", "")): i for i, v in enumerate(venues)}

    # past gigs drop off
    gigs = [g for g in gigs if g.get("date", "") >= TODAY]

    refreshed, added_total, direct, nogigs, failed, cards_venues = 0, 0, 0, 0, 0, 0
    wpath = os.path.join(REPO, "data", "venue_websites.json")
    sites = json.load(open(wpath)) if os.path.exists(wpath) else {}
    linked_to_venue, link_dropped = 0, 0
    # Gigs this program wrote from venue pages on earlier runs ("venue|city|date|name"). The venue gig finder fixes
    # some by hand (removes a non-gig, renames an act). Without this memory every run would read the page again and
    # undo the fix, and the finder would redo it twice a day. A gig we wrote that has since gone was removed or
    # renamed on purpose: it isn't added again, and a hand-named gig on that date at that venue is kept.
    rpath = os.path.join(REPO, "data", "read_memory.json")
    rmem = json.load(open(rpath)) if os.path.exists(rpath) else {}
    prev_written = {k for k in rmem.get("written", []) if k.split("|")[2] >= TODAY}
    prev_gone = {k for k in rmem.get("gone", []) if k.split("|")[2] >= TODAY}
    have_keys = {f'{g.get("venue")}|{g.get("city", "")}|{g.get("date")}|{norm(g.get("artist", ""))}' for g in gigs}
    gone_keys = prev_gone | {k for k in prev_written if k not in have_keys}
    new_written = set()
    kept_out_by_hand, hand_kept = 0, 0
    for r in res["venues"].values():
        i = by_name.get((r["venue"], r["city"]))
        if i is None:
            continue  # venue renamed/removed since the fetch
        v = venues[i]
        auto = {"date": TODAY, "http": r["http"], "gigs": len(r["gigs"])}
        if r.get("rendered"):
            auto["rendered"] = True
        if r.get("pages", 1) > 1:
            auto["pages"] = r["pages"]   # listing read over several pages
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
            vkey = f'{v["venue"]}|{v.get("city", "")}|'
            gone_dates = set()
            for n in r["gigs"]:
                rk = vkey + f'{n["date"]}|{norm(n["artist"])}'
                if rk in gone_keys:
                    kept_out_by_hand += 1
                    gone_dates.add(n["date"])
                    continue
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
                # no ticket seller: link the venue's own page ("Venue info"), keeping a gig guide as the source
                if g["url"] == r["url"] and link_kind(g["url"]) == "other" and not REGION_LISTING.search(host(g["url"])):
                    g["linktype"] = "venue"
                elif o.get("linktype") and o.get("url") == g["url"]:
                    g["linktype"] = o["linktype"]
                how = fix_link(g, v, sites)
                if how == "venue":
                    linked_to_venue += 1
                elif how == "drop":
                    link_dropped += 1
                    continue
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
                # (a page gig matched to one already listed isn't "written": only gigs we actually add are remembered)
                for g in fresh:
                    g["source"] = r["url"] + " (page layout)"
                    new_written.add(vkey + f'{g["date"]}|{norm(g["artist"])}')
                gigs = gigs + fresh
            else:
                # keep the finder's hand-named version of a gig we wrote earlier (same venue and date, a name we
                # never wrote ourselves); sweep gigs are re-added by the sweeps below
                fkeys = {(g["date"], norm(g["artist"])) for g in fresh}
                hand = [g for g in old.values() if g.get("date") in gone_dates and not g.get("source", "").endswith(" sweep")
                        and vkey + f'{g["date"]}|{norm(g.get("artist", ""))}' not in prev_written
                        and (g["date"], norm(g.get("artist", ""))) not in fkeys]
                hand_kept += len(hand)
                new_written.update(vkey + f'{g["date"]}|{norm(g["artist"])}' for g in fresh)
                gigs = others + fresh + hand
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

    read_vkeys = {f'{r["venue"]}|{r["city"]}|' for r in res["venues"].values() if r.get("gigs")}
    keep_written = {k for k in prev_written if not any(k.startswith(p) for p in read_vkeys)}
    with open(rpath, "w") as f:
        json.dump({"_about": "Gigs the fetcher wrote from venue pages (venue|city|date|name) and ones since removed or renamed "
                             "by hand (gone): the fetcher doesn't add a 'gone' one again. Kept by scripts/fetcher/apply.py.",
                   "written": sorted(keep_written | new_written), "gone": sorted(k for k in gone_keys if k.split("|")[2] >= TODAY)},
                  f, indent=0, ensure_ascii=False)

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

    # the program's own earlier gigs (seller sweeps, page layouts): same not-gig filter and name fixes as new ones
    vby = {(v["venue"], v.get("city", "")): v for v in venues}
    kept, old_dropped, old_renamed = [], 0, 0
    for g in gigs:
        src = g.get("source", "")
        if not (src.endswith(" sweep") or src.endswith("(page layout)")) or g.get("tidied"):
            kept.append(g)      # tidied once already: never re-tidy, so a name the venue gig finder fixed by hand stays
            continue
        v = vby.get((g.get("venue"), g.get("city")), {"venue": g.get("venue", ""), "city": g.get("city", "")})
        why = GC.not_gig(g.get("artist", ""), v)
        if why:
            GC.log(g.get("artist", ""), v, why + " (removed)")
            old_dropped += 1
            continue
        a0, s0 = g.get("artist", ""), g.get("support", "")
        t, tm = GC.pre_title(a0, v, g.get("url", ""))
        if t is None:
            GC.log(a0, v, tm + " (removed)")
            old_dropped += 1
            continue
        g["artist"] = t
        if tm and not g.get("time"):
            g["time"] = tm
        GC.finalize(g, v, g.get("url", ""))
        if not g["artist"]:
            g["artist"], g["support"] = a0, s0
        if (g["artist"], g.get("support", "")) != (a0, s0):
            old_renamed += 1
        g["tidied"] = 1
        kept.append(g)
    gigs = kept
    for g in gigs:
        if link_kind(g.get("url", "")) == "seller":
            g.pop("linktype", None)
    gigs, merged = GC.dedupe(gigs, link_kind)

    gigs.sort(key=lambda g: (g.get("date", ""), g.get("venue", ""), g.get("artist", "")))
    dump("gigs_found.json", gigs)
    dump("venue_sources.json", venues)
    dump("tours.json", tours)
    skipped = list(res.get("not_gigs_skipped", [])) + GC.LOG
    why_counts = {}
    for x in skipped:
        w = re.sub(r'"[^"]*"|:.*$', "", x["why"]).strip()
        why_counts[w] = why_counts.get(w, 0) + 1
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
               f"{sold} sold out, {cancelled} cancelled removed, "
               f"{len(skipped)} non-gigs skipped, {merged} duplicates merged, {linked_to_venue} linked to the venue"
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
               "sellers": sell, "sweeps": res.get("sweep_report", {}), "sweep_stats": sweep_st,
               # what the not-gig filter left out (check for false positives; data/not_gigs.json "allow" un-blocks a name)
               "not_gigs_skipped": skipped[:600], "not_gigs_counts": why_counts,
               "names_fixed": (list(res.get("names_fixed", [])) + GC.RENAMED)[:300],
               "hand_fixes_kept": {"not_readded": kept_out_by_hand, "hand_named_kept": hand_kept},
               "tidy": {"old_gigs_removed": old_dropped, "old_gigs_renamed": old_renamed, "duplicates_merged": merged,
                        "linked_to_venue": linked_to_venue, "resale_only_dropped": link_dropped},
               "multi_page": [{"venue": r["venue"], "city": r["city"], "pages": r["pages"]}
                              for r in res["venues"].values() if r.get("pages", 1) > 1],
               "shared_pages": shared_pages(venues, {(r["venue"], r["city"]): {(norm(g["artist"]), g["date"]) for g in r["gigs"]}
                                                     for r in res["venues"].values() if r.get("gigs")})},
              open(os.path.join(OUT, "cache", "index.json"), "w"), indent=1, ensure_ascii=False)
    print(summary)


if __name__ == "__main__":
    main()
