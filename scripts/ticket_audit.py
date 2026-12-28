#!/usr/bin/env python3
"""Ticket button audit (Dec 2026). Run after a build:  python3 scripts/ticket_audit.py [site_dir]

Every "Get tickets" button must go where you can buy: a ticket seller, or the venue's / festival's own ticket page.
Prints a short report and exits 1 if anything needs fixing:
  - festivals (upcoming) whose button isn't a ticket seller, or that have no button
  - buttons going to news, tourism, council, social, resale or listing sites
  - buttons going to promoters' general tour pages, or to a website's home page
  - Ticketek links that skip the Impact affiliate link (ticketekau.pxf.io), which earns commission
  - gig buttons going to a website that's neither a ticket seller nor approved in data/ticket_hosts_checked.json
Also lists "Websites to check": sites gigs link to that aren't approved, or whose check is over 90 days old
(from ticket_hosts_pending.json, written by build.py). Approve or reject them in data/ticket_hosts_checked.json.
Fix festivals by adding a "tickets" link in data/festivals.json (the seller's event page).
"""
import collections, datetime as dt, html, json, os, re, sys
from urllib.parse import urlparse

SITE = sys.argv[1] if len(sys.argv) > 1 else "site"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

SELLER = re.compile(r"oztix|moshtix|humanitix|ticketmaster|ticketek|pxf\.io|axs\.com|eventbrite|trybooking|stickytickets|megatix|"
                    r"ticketsearch|eventfinda|dice\.fm|ticketebo|qtix|gotix|iwannaticket|flicket|eventflo|123tix|triniq|showticks|"
                    r"feverup|ticketfairy|tickettailor|ticketbooth|ticketlink|seeitlive|leapevents|frntr\.co|untld\.group|simpletix|red61|(^|\.)universe\.com$|(^|\.)yourkind\.io$|"
                    r"^tickets\.|^tix\.|^boxoffice\.|^splash\.|livenation\.com\.au$|livenation\.co\.nz$|undertheradar\.co\.nz|iticket\.co\.nz")
BAD = re.compile(r"noise11|themusic\.com|^ra\.co$|indaily|russh|rollingstone|thenote|timeout\.com|glamadelaide|scenestr|beat\.com\.au|"
                 r"tonedeaf|musicfeeds|happymag|broadsheet|concreteplayground|theurbanlist|theaureview|^visit|tourism|"
                 r"outbackqueensland|discovertasmania|queensland\.com$|sydney\.com$|atdw\.com\.au|facebook|instagram|tixel|viagogo|"
                 r"stubhub|songkick|jambase|bandsintown|allevents|evnts\.au|hyrox|startmycareer")
PROMO_PAGE = re.compile(r"untitledgroup\.com\.au/events|sbmpresents\.com/tours|thephoenix\.au/|frontiertouring\.com/[a-z]|"
                        r"totaltouring\.com\.au/|noisygroup\.com\.au|tegdainty\.com/tour|teglive\.com\.au/live_tour|"
                        r"handsometours\.com/tours|lovepolice\.com\.au/tours|livenation\.com\.au/[a-z0-9-]+-tickets-adp")
OK_PROMOTER_FESTIVALS = {"foreverafter-2027"}  # Frontier's own festival page lists each city's ticket link
# Festivals checked by hand that rightly stay on their own site (ballot, free, sold out, many shows, not on sale yet):
# {slug: {"checked": "YYYY-MM-DD", "why": "..."}}. Re-checked once the check is over 30 days old.
CHECKED = os.path.join(ROOT, "data/fest_tickets_checked.json")
HOSTS_CHECKED = os.path.join(ROOT, "data/ticket_hosts_checked.json")
HOSTS_PENDING = os.path.join(ROOT, "ticket_hosts_pending.json")


def approved(h, hosts):
    parts = h.split(".")
    for i in range(len(parts) - 1):
        r = hosts.get(".".join(parts[i:]))
        if r is not None:
            return bool(r.get("ok")), r
    return False, None


def host(u):
    return urlparse(u).netloc.lower().removeprefix("www.")


def main():
    today = dt.date.today().isoformat()
    fests = {f["slug"]: f for f in json.load(open(os.path.join(ROOT, "data/festivals.json")))}
    a_rx = re.compile(r"<a\b([^>]*)>", re.S)
    links, fest_btn = {}, {}
    for root, _, files in os.walk(SITE):
        for fn in files:
            if not fn.endswith(".html"):
                continue
            path = os.path.join(root, fn)
            page = os.path.relpath(path, SITE)
            for m in a_rx.finditer(open(path, encoding="utf-8").read()):
                a = m.group(1)
                tk = re.search(r'data-tk="(tickets|festival_tickets)"', a)
                hr = re.search(r'href="([^"]*)"', a)
                if not (tk and hr):
                    continue
                u = html.unescape(hr.group(1))
                if not u.startswith("http"):
                    continue
                links.setdefault(u, (tk.group(1), page))
                if tk.group(1) == "festival_tickets" and page.startswith("festivals/") and page != "festivals/index.html":
                    fest_btn[page[10:-5]] = u

    hosts = json.load(open(HOSTS_CHECKED)) if os.path.exists(HOSTS_CHECKED) else {}
    stale = (dt.date.today() - dt.timedelta(days=90)).isoformat()
    counts = collections.Counter()
    problems = []
    seen_hosts = collections.Counter()
    for u, (tk, page) in links.items():
        h, p = host(u), urlparse(u).path
        if BAD.search(h):
            problems.append(f"news/tourism/resale/listing site: {u[:110]}  (on {page})")
        elif PROMO_PAGE.search(u) and not any(page == f"festivals/{x}.html" for x in OK_PROMOTER_FESTIVALS):
            problems.append(f"promoter tour page: {u[:110]}  (on {page})")
        elif p in ("", "/") and not SELLER.search(h) and tk == "tickets":
            problems.append(f"home page, not a ticket page: {u[:110]}  (on {page})")
        elif tk == "tickets" and not SELLER.search(h) and not approved(h, hosts)[0]:
            problems.append(f"website not approved: {u[:110]}  (on {page})")
        if tk == "tickets" and not SELLER.search(h):
            seen_hosts[h] += 1
        if re.search(r"(^|\.)ticketek\.com\.au$", h) and not h.startswith("marketplace."):
            problems.append(f"Ticketek link without the Impact affiliate link (lost commission): {u[:110]}  (on {page})")
        counts[("festival " if tk == "festival_tickets" else "gig ") + ("ticket seller" if SELLER.search(h) else "own/venue ticket page")] += 1

    checked = json.load(open(CHECKED)) if os.path.exists(CHECKED) else {}
    fresh = (dt.date.today() - dt.timedelta(days=30)).isoformat()
    fest_todo = []
    for slug, f in fests.items():
        if max(d[0] for d in f["dates"]) < today:
            continue
        u = fest_btn.get(slug)
        if not u:
            if checked.get(slug, {}).get("checked", "") < fresh:
                fest_todo.append(f"{f['name']}: no Get tickets button (needs a ticket link in data/festivals.json)")
        elif not SELLER.search(host(u)) and slug not in OK_PROMOTER_FESTIVALS and checked.get(slug, {}).get("checked", "") < fresh:
            fest_todo.append(f"{f['name']}: goes to {host(u)}, check for a ticket seller page")

    print(f"Ticket button audit {today}: {len(links)} unique Get tickets links")
    for k, v in sorted(counts.items()):
        print(f"  {v:6d}  {k}")
    print(f"\nBroken rules ({len(problems)}):")
    print("\n".join("  - " + x for x in problems[:60]) or "  none")
    # websites to check: unapproved sites gigs link to (now showing "Details"), then approved sites with no check or an old one
    pending = json.load(open(HOSTS_PENDING)) if os.path.exists(HOSTS_PENDING) else {}
    todo = []
    for h, v in pending.items():
        ok, r = approved(h, hosts)
        if r is None or (r.get("checked") or "") < stale:
            todo.append((v["gigs"], h, v["example"], "not checked yet" if r is None else f"recheck ({r.get('kind')}, {r.get('checked') or 'never opened'})"))
    for h, n in seen_hosts.items():
        ok, r = approved(h, hosts)
        if r is not None and (r.get("checked") or "") < stale:
            ex = next(u for u in links if host(u) == h)
            todo.append((n, h, ex, f"approved, confirm ({r.get('checked') or 'never opened'})"))
    todo.sort(key=lambda x: -x[0])
    print(f"\nWebsites to check ({len(todo)}), most gigs first:")
    print("\n".join(f"  - {h} ({n} gigs/links, {why}): {ex[:120]}" for n, h, ex, why in todo) or "  none")
    print(f"\nUpcoming festivals to check ({len(fest_todo)}):")
    print("\n".join("  - " + x for x in fest_todo) or "  none")
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
