#!/usr/bin/env python3
"""Coverage scorecard for Live Louder (Dec 2026), for the Tonight near me view: each capital, then each state's regional areas.

Prints, per capital: venues on file, upcoming gigs, gigs in the next 7 days, and the share with a start time,
plus the same for the inner-city nightlife suburbs where "walking distance" matters most.
Run after a build or straight from the repo:  python3 scripts/coverage.py [--json]
"""
import datetime as dt
import json
import os
import sys
from zoneinfo import ZoneInfo

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TODAY = dt.datetime.now(ZoneInfo("Australia/Sydney")).date()
CAPITALS = ["Sydney", "Melbourne", "Brisbane", "Perth", "Adelaide", "Canberra", "Hobart", "Darwin"]
# Inner-city nightlife suburbs: the places someone out for dinner asks "what's on near us tonight?"
NIGHTLIFE = {
    "Sydney": ["Newtown", "Enmore", "Marrickville", "Surry Hills", "Darlinghurst", "Sydney", "Haymarket", "Ultimo",
               "Chippendale", "Redfern", "Glebe", "Leichhardt", "Annandale", "Petersham", "Erskineville", "Dulwich Hill", "Bondi"],
    "Melbourne": ["Fitzroy", "Collingwood", "Brunswick", "Northcote", "Thornbury", "Melbourne", "Melbourne CBD", "St Kilda",
                  "Richmond", "Abbotsford", "Carlton", "Footscray", "Prahran", "South Yarra", "Fitzroy North", "Brunswick East"],
    "Brisbane": ["Fortitude Valley", "West End", "New Farm", "Woolloongabba", "Brisbane", "South Brisbane", "Paddington", "Spring Hill"],
    "Perth": ["Northbridge", "Perth", "Leederville", "Mount Lawley", "Highgate", "Fremantle"],
    "Adelaide": ["Adelaide", "North Adelaide", "Hindmarsh", "Bowden", "Norwood"],
    "Canberra": ["Canberra", "Braddon", "Civic", "Kingston", "Belconnen"],
    "Hobart": ["Hobart", "North Hobart", "Sandy Bay", "Battery Point"],
    "Darwin": ["Darwin", "Darwin City", "Parap", "Nightcliff"],
}
# Venue targets for the capitals (raised Dec 2026 for Tonight near me).
TARGETS = {"Sydney": 200, "Melbourne": 200, "Brisbane": 110, "Perth": 90, "Adelaide": 80, "Canberra": 45, "Hobart": 45, "Darwin": 25}


def main():
    venues = json.load(open(os.path.join(ROOT, "data", "venue_sources.json")))
    gigs = json.load(open(os.path.join(ROOT, "data", "gigs_found.json")))
    t0, t7 = TODAY.isoformat(), (TODAY + dt.timedelta(days=7)).isoformat()
    live = [v for v in venues if v.get("status") != "closed" and "not a regular venue" not in (v.get("note") or "")]
    up = [g for g in gigs if g.get("date", "") >= t0]
    rows = []
    for c in CAPITALS:
        cg = [g for g in up if g.get("city") == c]
        wk = [g for g in cg if g["date"] < t7]
        inner = [g for g in wk if g.get("suburb") in NIGHTLIFE[c]]
        pct = lambda xs: round(100 * sum(1 for g in xs if g.get("time")) / len(xs)) if xs else 0
        rows.append({"city": c, "venues": sum(1 for v in live if v.get("city") == c), "target": TARGETS[c],
                     "upcoming": len(cg), "next7": len(wk), "next7_inner": len(inner),
                     "time_pct": pct(cg), "time_pct_next7": pct(wk)})
    # Regional and rural: everything in the state outside the capitals (and Fremantle, which counts toward Perth).
    caps = set(CAPITALS) | {"Fremantle"}
    for st in ["NSW", "VIC", "QLD", "WA", "SA", "TAS", "NT"]:
        cg = [g for g in up if g.get("state") == st and g.get("city") not in caps]
        wk = [g for g in cg if g["date"] < t7]
        pct = lambda xs: round(100 * sum(1 for g in xs if g.get("time")) / len(xs)) if xs else 0
        rows.append({"city": "Regional " + st, "venues": sum(1 for v in live if v.get("state") == st and v.get("city") not in caps),
                     "target": 0, "upcoming": len(cg), "next7": len(wk), "next7_inner": 0, "time_pct": pct(cg), "time_pct_next7": pct(wk)})
    # New Zealand (its own files in data/nz/, shown at /nz/): the main cities, then everywhere else.
    try:
        load = lambda f: json.load(open(os.path.join(ROOT, "data", "nz", f)))
        nzv, nzg = [v for v in load("venue_sources.json") if v.get("status") != "closed"], [g for g in load("gigs_found.json") if g.get("date", "") >= t0]
        nzc = [c["name"] for c in load("config.json")["cities"]]
    except (OSError, ValueError):
        nzv, nzg, nzc = [], [], []
    for name in nzc + (["Other NZ towns"] if nzc else []):
        mine = lambda x: x.get("city") == name if name in nzc else x.get("city") not in nzc
        cg = [g for g in nzg if mine(g)]
        wk = [g for g in cg if g["date"] < t7]
        pct = lambda xs: round(100 * sum(1 for g in xs if g.get("time")) / len(xs)) if xs else 0
        rows.append({"city": name if name not in nzc else name + " NZ", "venues": sum(1 for v in nzv if mine(v)), "target": 0, "upcoming": len(cg),
                     "next7": len(wk), "next7_inner": 0, "time_pct": pct(cg), "time_pct_next7": pct(wk)})
    if "--json" in sys.argv:
        print(json.dumps({"date": t0, "cities": rows}, indent=1))
        return
    print(f"Coverage {t0}  (venues / target, gigs upcoming, next 7 days (inner city), % with start time (next 7 days))")
    for r in rows:
        print(f"{r['city']:12} {r['venues']:4}/{r['target'] or '-':<4} {r['upcoming']:5} {r['next7']:5} ({r['next7_inner']:3})  "
              f"{r['time_pct']:3}% ({r['time_pct_next7']}%)")


if __name__ == "__main__":
    main()
