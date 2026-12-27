#!/usr/bin/env python3
"""Upcoming Australian gigs that still rest on Eventfinda's listing only (its feed was switched off 28 Dec 2026).
Usage: python3 scripts/eventfinda_left.py Sydney | Regional_NSW | (nothing = all)"""
import datetime, json, os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CAP = {"Sydney": "NSW", "Melbourne": "VIC", "Brisbane": "QLD", "Perth": "WA", "Adelaide": "SA", "Hobart": "TAS", "Canberra": "ACT", "Darwin": "NT"}
task = sys.argv[1] if len(sys.argv) > 1 else ""
gigs = json.load(open(os.path.join(ROOT, "data", "gigs_found.json"), encoding="utf-8"))
sites = {(v["venue"], v["city"]): v.get("url") for v in json.load(open(os.path.join(ROOT, "data", "venue_sources.json"), encoding="utf-8"))}
today = (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=10)).date().isoformat()
def mine(g):
    if not task: return True
    if task in CAP: return g["city"] == task
    return g["state"] == task.split("_")[-1] and g["city"] not in CAP
left = sorted((g for g in gigs if g["date"] >= today and "eventfinda" in str(g.get("source", "")).lower() and mine(g)), key=lambda g: g["date"])
print(f"{len(left)} gigs to confirm somewhere other than Eventfinda" + (f" ({task})" if task else ""))
for g in left:
    print(f'{g["date"]} {g.get("time", "")} | {g["artist"]} | {g["venue"]}, {g["city"]} | looked: {g.get("ef_checked", "no")} | venue site: {sites.get((g["venue"], g["city"])) or "-"} | {g["url"]}')
