#!/usr/bin/env python3
"""List the ticket buttons to open and check (Dec 2026). Run after a build:  python3 scripts/ticket_link_list.py [--max 45]

New Zealand (site/nz): every "Get tickets" button on a gig or festival, soonest first, that is due a check:
  - gigs in the next 14 days: every run
  - new or changed links: next run
  - everything else: when the last check is over 10 days old
Last checks are kept in data/nz/ticket_checks.json: {"<link>": {"at": "YYYY-MM-DD", "ok": true/false, "why": "..."}}.
undertheradar.co.nz links are listed apart: its own list of everything on sale checks them all in one go.
Also lists links whose address names a different act (both countries): a short link looked up wrongly.
"""
import datetime as dt, html, json, os, re, sys
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAX = int(sys.argv[sys.argv.index("--max") + 1]) if "--max" in sys.argv else 45
TODAY = dt.datetime.now(ZoneInfo("Pacific/Auckland")).date()
load = lambda p, d=None: json.load(open(os.path.join(ROOT, p), encoding="utf-8")) if os.path.exists(os.path.join(ROOT, p)) else d
CHECKS = load("data/nz/ticket_checks.json", {})
A_RX = re.compile(r"<a\b([^>]*)>(.*?)</a>", re.S)
words = lambda s: [w for w in re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).split() if len(w) > 2 and w not in ("the", "and", "with", "band", "duo", "trio")]


def clean(u):
    u = re.sub(r"([?&])utm_(source|medium|campaign)=[^&#]*", r"\1", html.unescape(u))
    return re.sub(r"[?&]+$", "", re.sub(r"([?&])&+", r"\1", u))


def button(path, kinds):
    """The page's own ticket button (not the ones on its "more gigs" lists)."""
    if not os.path.exists(path):
        return ""
    for m in A_RX.finditer(open(path, encoding="utf-8").read()):
        k, h = re.search(r'data-tk="(\w+)"', m[1]), re.search(r'href="([^"]*)"', m[1])
        if k and h and k[1] in kinds and ("utm_campaign=gig-page" in h[1] or k[1] == "festival_tickets" or "resale" in m[2].lower()):
            return clean(h[1])
    return ""


def main():
    items = []
    for r in load("site/nz/gigs.json", []):
        u = button(os.path.join(ROOT, "site/nz/gig", r[13] + ".html"), ("tickets",))
        if u:
            items.append((r[0], r[2], r[4], r[5], u, r[18] == "sold out"))
    for f in load("data/nz/festivals.json", []):
        first, last = min(d[0] for d in f["dates"]), max(d[0] for d in f["dates"])
        u = button(os.path.join(ROOT, "site/nz/festivals", f["slug"] + ".html"), ("festival_tickets",))
        if last >= TODAY.isoformat() and (u or f.get("no_tickets")):
            items.append((max(first, TODAY.isoformat()), "FESTIVAL " + f["name"], "", "", u or "(no button on purpose: " + f["source"] + ")", bool(f.get("soldout"))))
    items = sorted({i[4]: i for i in sorted(items, reverse=True)}.values())
    soon, old = (TODAY + dt.timedelta(days=14)).isoformat(), (TODAY - dt.timedelta(days=10)).isoformat()
    utr = [i for i in items if "undertheradar.co.nz/ticket/" in i[4]]
    rest = [i for i in items if i not in utr]
    due = [i for i in rest if i[0] <= soon] + [i for i in rest if i[0] > soon and i[4] not in CHECKS]
    due += sorted([i for i in rest if i[0] > soon and i[4] in CHECKS and CHECKS[i[4]].get("at", "") < old], key=lambda i: CHECKS[i[4]].get("at", ""))
    row = lambda i: f"  {i[0]}  {i[1]} | {i[2]}, {i[3]} | {'SOLD OUT on our site | ' if i[5] else ''}{i[4]}"
    print(f"New Zealand ticket buttons: {len(items)} links ({len(utr)} on undertheradar.co.nz). To open this run: {min(len(due), MAX)} of {len(due)} due")
    print("\n".join(map(row, due[:MAX])) or "  none")
    print(f"\nCheck against https://www.undertheradar.co.nz/utr/ticket ({len(utr)}: ticket number, date, act):")
    print("\n".join(f"  {re.search(r'/ticket/([0-9]+)', i[4])[1]}  {i[0]}  {i[1]}" for i in utr) or "  none")
    # links whose address names a different act
    links, seen = load("data/ticket_links.json", {}), set()
    slug_rx = re.compile(r"axs\.com/.*events/\d+/([^/?]+)|moshtix[^/]+/v2/event/([^/]+)|humanitix\.com/([^/?]+)|eventfinda[^/]+/\d+/([^/]+)|livenation[^/]+/event/([^/]+)")
    print("\nAddress names a different act (short links and swapped links, both countries):")
    rows = [(t["artist"], d[0], d[1], d[3]) for p in ("data/tours.json", "data/nz/tours.json") for t in load(p, []) for d in t.get("dates", []) if len(d) > 3 and d[3]]
    rows += [(g["artist"] + " " + (g.get("support") or ""), g["date"], g["city"], g["url"]) for p in ("data/gigs_found.json", "data/nz/gigs_found.json") for g in load(p, [])]
    for a, d, c, u in sorted(rows, key=lambda x: x[1]):
        to = (links.get(u) or {}).get("to")
        m = slug_rx.search(to or "")
        if d < TODAY.isoformat() or not m or to == u or u in seen:
            continue
        s, w = " ".join(words(next(x for x in m.groups() if x))), words(a)
        if w and not any(x in s for x in w):
            seen.add(u)
            print(f"  {d}  {a.strip()[:60]} | {c} | {u} -> {to}")
    # two different acts whose own links end at one seller page: at least one is wrong
    to_acts = {}
    for a, d, c, u in rows[:sum(len(t.get("dates", [])) for t in load("data/tours.json", []) + load("data/nz/tours.json", []))]:
        to = (links.get(u) or {}).get("to")
        if to and d >= TODAY.isoformat():
            to_acts.setdefault(to, {}).setdefault(a, (d, c, u))
    for to, acts in to_acts.items():
        names = [set(words(a)) for a in acts]
        if len(acts) > 1 and not set.intersection(*names):
            seen.add(to)
            print(f"  SHARED {to}")
            print("\n".join(f"      {d}  {a} | {c} | {u}" for a, (d, c, u) in acts.items()))
    if not seen:
        print("  none")


if __name__ == "__main__":
    main()
