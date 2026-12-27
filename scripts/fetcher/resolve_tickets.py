"""Find the real ticket-seller link behind promoter and venue links (Dec 2026).

Many Live Louder ticket links go to a promoter or venue page (Frontier's frntr.co, Untitled's untld.group,
bit.ly, ffm.link, promoter tour pages, venue "what's on" pages) that only passes fans on to the seller.
That's an extra click for fans, and sales made after it aren't credited to Live Louder (e.g. Ticketek pays
commission only through our own tracking link). This script opens each such link in a real browser,
follows any redirects, and if the page leads to one clear seller page for that show (Ticketek, Ticketmaster,
AXS, Oztix, Moshtix...) saves it in data/ticket_links.json. build.py then links straight there.

Keys in data/ticket_links.json: the original url, or "url|City" when one promoter page covers several cities.
Values: {"to": seller url or null (couldn't tell), "at": "YYYY-MM-DD" (last checked)}.
Found links are rechecked after 30 days, unresolved ones after 7.

Usage: python3 scripts/fetcher/resolve_tickets.py <repo dir> [max lookups]
"""
import asyncio, base64, datetime as dt, json, re, sys
from pathlib import Path
from urllib.parse import urlparse, unquote, parse_qsl

_cli = __name__ == "__main__"   # build.py imports this file for is_seller_event/tidy only
ROOT = Path(sys.argv[1] if _cli and len(sys.argv) > 1 else ".")
MAX = int(sys.argv[2]) if _cli and len(sys.argv) > 2 else 2500
OUT = ROOT / "data/ticket_links.json"
TODAY = dt.date.today()

# Where tickets are actually sold. A link already on one of these is left alone.
SELLERS = ("ticketek.com.au", "ticketmaster.com.au", "ticketmaster.com", "axs.com", "moshtix.com.au", "oztix.com.au",
           "humanitix.com", "eventbrite.com.au", "eventbrite.com", "trybooking.com", "stickytickets.com.au", "dice.fm",
           "megatix.com.au", "ticketsearch.com", "gotix.com.au", "eventfinda.com.au", "ticketebo.com.au",
           "ticketswap.com", "tickettailor.com", "qtix.com.au", "ticketmaster.co.nz", "ticketek.co.nz")
# Not ticket links at all (listings, news, social, resale): leave alone. Kept in step with build.py INFO/RESALE hosts.
SKIP = ("songkick.com", "jambase.com", "allevents.in", "musick.com.au", "tasguide.com.au", "pubsandevents.com.au", "bandsintown.com",
        "facebook.com", "instagram.com", "tixel.com", "viagogo.com", "stubhub.com", "youtube.com", "spotify.com", "concertful.com",
        "concerty.com", "ents24.com", "gigguide.com.au", "livemusic.com.au", "whatson.com.au", "timeout.com", "setlist.fm")
# Link shorteners / smart links that just redirect somewhere.
SHORT = ("frntr.co", "untld.group", "bit.ly", "ffm.link", "ffm.to", "arep.co", "bnds.us", "lnk.to", "fanlink.to", "smarturl.it",
         "tinyurl.com", "found.ee", "orcd.co", "t.co", "ow.ly", "linkfire.com", "lnkfi.re")

def host(u):
    h = urlparse(u or "").netloc.lower()
    return h[4:] if h.startswith("www.") else h

def on(h, hosts):
    return any(h == x or h.endswith("." + x) for x in hosts)

# What a seller's page for one show looks like (anything else, e.g. help pages, images, sign-up pages, is ignored).
# Kept in step with EVENT_PAGE in build.py.
EVENT_PAGE = re.compile(r"(ticketek\.com\.au|ticketek\.co\.nz)/shows/show\.aspx\?sh=|ticketmaster\.com(\.au)?/([a-z0-9-]+/)?(event|venueartist)/"
    r"|axs\.com/(au/)?events/\d+|//(www\.)?moshtix\.com\.au/v2/event/|oztix\.com\.au/(outlet/event/|default\.aspx\?event=)"
    r"|\.sales\.ticketsearch\.com/sales/salesevent/\d+|events\.humanitix\.com/[^/?#]+|trybooking\.com/(au/events?/\d+|book/|[a-z0-9]{4,6}($|\?))"
    r"|megatix\.com\.au/events/|eventbrite\.com(\.au)?/e/|dice\.fm/event/|eventfinda\.com\.au/20\d\d/"
    r"|stickytickets\.com\.au/[a-z0-9]{4,}|qtix\.com\.au/shop/tickets/|gotix\.com\.au/.+event|ticketebo\.com\.au/.+")

def is_seller_event(u):
    """A seller link that points at one show, not the seller's home, help or sign-up pages."""
    if u and "/outlet/event/" in u.lower(): return True   # Oztix shops under a venue's own name (tickets.cornerhotel.com)
    return bool(u) and on(host(u), SELLERS) and bool(EVENT_PAGE.search(u.lower()))

def show_key(u):
    """The same show reached through different ticket types (general, presale, VIP package) has one key."""
    p = urlparse(u.replace("&amp;", "&"))
    h = host(u)
    m = re.search(r"(?:^|&)sh=([A-Za-z0-9]+)", p.query, re.I)
    if "ticketek" in h and m: return ("ticketek", m.group(1).upper())
    a = re.search(r"/events?/(\d{5,})", p.path)          # AXS, Moshtix: the number is the show (promo pages share it)
    if a and any(x in h for x in ("axs.com", "moshtix")): return (h.split(".")[-3] if h.count(".") > 1 else h, a.group(1))
    t = re.search(r"/event/([0-9A-F]{16})", p.path, re.I)  # Ticketmaster event id
    if t and "ticketmaster" in h: return ("ticketmaster", t.group(1).upper())
    return (h, p.path.rstrip("/").lower())

def plain(u):
    """The seller's page for the show without ticket-type or tracking extras."""
    p = urlparse(u.replace("&amp;", "&"))
    m = re.search(r"(?:^|&)sh=([A-Za-z0-9]+)", p.query, re.I)
    if "ticketek" in host(u) and m: return f"https://premier.ticketek.{'co.nz' if host(u).endswith('.co.nz') else 'com.au'}/shows/show.aspx?sh={m.group(1)}"
    if "axs.com" in host(u):
        a = re.match(r"(.*?/events/\d+(?:/[^/]+)?)", p.path)
        return f"https://{p.netloc}{a.group(1) if a else p.path}"
    if any(x in host(u) for x in ("ticketmaster", "moshtix", "megatix", "eventbrite", "oztix")):
        return f"https://{p.netloc}{p.path}"
    return u

def tidy(u):
    """Drop embed/widget bits some venues add, so the link opens the normal page."""
    u = re.sub(r"[?&]embed$", "", u.replace("&amp;", "&"))
    m = re.search(r"trybooking\.com/au/apiv2/events/(\d+)", u, re.I)
    return f"https://www.trybooking.com/au/events/landing/{m.group(1)}" if m else u

URL_RE = re.compile(r"https?://[^\s\"'<>\\)]+")

def seller_urls_in(text):
    """Seller event links hidden in page source or query strings (smart links often carry the destination encoded)."""
    found = []
    for u in URL_RE.findall(text or ""):
        u = unquote(u)
        for v in [u] + [val for _, val in parse_qsl(urlparse(u).query)]:
            cands = [v]
            if re.fullmatch(r"[A-Za-z0-9_\-+/=]{16,}", v or ""):
                try: cands.append(base64.urlsafe_b64decode(v + "=" * (-len(v) % 4)).decode("utf-8", "ignore"))
                except Exception: pass
            for c in cands:
                for w in URL_RE.findall(c):
                    w = unquote(w).rstrip(".,;")
                    if is_seller_event(w): found.append(w)
    return found

def norm(s):
    return re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).strip()

async def lookup(page, url, city, venue, date, artist=""):
    """Open url; return the one seller link for this show, or None."""
    hops = []   # every page the browser was sent to on the way (short links often hop 2-3 times)
    def on_req(r):
        try:
            if r.is_navigation_request() and r.frame == page.main_frame: hops.append(r.url)
        except Exception: pass
    page.on("request", on_req)
    try:
        # start from a blank page: when a seller blocks this browser the page never changes, and page.url would still be the
        # PREVIOUS link's show (Dec 2026: Madness went to Chris Stassy, Kim Petras to KALEO)
        try: await page.goto("about:blank")
        except Exception: pass
        hops.clear()
        try:
            await page.goto(url, wait_until="domcontentloaded", timeout=25000)
            try: await page.wait_for_load_state("networkidle", timeout=8000)
            except Exception: pass
        except Exception:
            # a redirect straight to a seller often "fails" because sellers like Ticketek block data-centre browsers,
            # but the hop to the seller's page was still made, so it is in hops
            pass
    finally:
        page.remove_listener("request", on_req)
    final = page.url
    for u in [final] + hops[::-1]:
        if is_seller_event(u):
            return u
    try:
        links = await page.eval_on_selector_all("a[href]", """els => els.map(a => {
            let t = a.innerText || '', p = a;
            for (let i = 0; i < 4 && p.parentElement; i++) { p = p.parentElement; if ((p.innerText || '').length > 400) break; t = p.innerText || t; }
            return [a.href, (a.innerText || '').slice(0, 200), t.slice(0, 400)];
        })""")
        html = await page.content()
    except Exception:
        return None
    cands = {}
    for href, text, ctx in links:
        for u in [href] + seller_urls_in(href):
            if is_seller_event(u):
                cands.setdefault(u.split("#")[0], [text, ctx])
    if not cands:
        for u in seller_urls_in(html):
            cands.setdefault(u.split("#")[0], ["", ""])
    if not cands:
        return None
    # one show listed several times (general sale, presale, VIP packages) counts as one
    groups = {}
    for u, tc in cands.items():
        k = show_key(u)
        if k in groups: groups[k][1][1] += " " + tc[1]
        else: groups[k] = [plain(u), [tc[0], tc[1]]]
    cands = {u: tc for u, tc in groups.values()}
    c, v, a = norm(city), norm(venue), norm(artist)
    short = on(host(url), SHORT)
    if len(cands) == 1:
        u, (text, ctx) = next(iter(cands.items()))
        # a smart link that leads to one seller page is that show; on a promoter/venue page, the one seller link
        # must name the artist, or the page itself must be about this artist, before we trust it
        if short: return u
        page_title = norm(await page.title())
        blob = norm(f"{u} {text} {ctx}")
        first = a.split(" ")[0] if a else ""
        if a and (a in blob or a in page_title or (len(first) > 3 and first in blob)): return u
        return None
    if not city:
        return None
    # several shows on one page: pick the one whose link (or the text around it) names this city/venue/date
    d = dt.date.fromisoformat(date) if re.fullmatch(r"\d{4}-\d{2}-\d{2}", date or "") else None
    day_words = {f"{d.day} {d.strftime('%b').lower()}", f"{d.day} {d.strftime('%B').lower()}"} if d else set()
    scored = []
    for u, (text, ctx) in cands.items():
        blob = norm(f"{u} {text} {ctx}")
        s = (3 if c and c in blob else 0) + (2 if v and v in blob else 0) + (2 if any(w in blob for w in day_words) else 0)
        if c and c.replace(" ", "") in norm(u).replace(" ", ""): s += 1
        scored.append((s, u))
    scored.sort(reverse=True)
    if scored[0][0] >= 3 and (len(scored) == 1 or scored[0][0] > scored[1][0]):
        return scored[0][1]
    return None

def jobs():
    """Every (key -> url, city, venue, date, artist) that may need looking up."""
    tours = json.loads((ROOT / "data/tours.json").read_text())
    gigs = json.loads((ROOT / "data/gigs_found.json").read_text()) if (ROOT / "data/gigs_found.json").exists() else []
    out = {}
    def add(url, city, venue, date, shared, artist=""):
        if not url or not url.startswith("http"): return
        h = host(url)
        # a venue's own Oztix ticket shop (tickets.cornerhotel.com/outlet/event/...) is already the seller
        if on(h, SELLERS) or on(h, SKIP) or "/outlet/event/" in url.lower(): return
        key = f"{url}|{city}" if shared and not on(h, SHORT) else url
        out.setdefault(key, (url, city, venue, date, artist))
    today = TODAY.isoformat()
    for t in tours:
        for row in t.get("dates", []):
            if not row or row[0] < today: continue
            city, venue = (row[1] if len(row) > 1 else ""), (row[2] if len(row) > 2 else "")
            if len(row) > 3 and isinstance(row[3], str) and row[3].startswith("http"):
                add(row[3], city, venue, row[0], False, t["artist"])
            elif t.get("tickets"):
                add(t["tickets"], city, venue, row[0], True, t["artist"])
    for g in gigs:
        if g.get("date", "") >= today:
            add(g.get("url", ""), g.get("city", ""), g.get("venue", ""), g.get("date", ""), False, g.get("artist", ""))
    return out

async def main():
    from playwright.async_api import async_playwright
    cache = json.loads(OUT.read_text()) if OUT.exists() else {}
    todo = []
    for key, job in jobs().items():
        old = cache.get(key)
        if old and old.get("to") and not is_seller_event(old["to"]):
            old = None   # saved by an older, looser version of this script: look it up again
        if old and old.get("to") and old.get("v", 1) < 4 and on(host(job[0]), SHORT):
            old = None   # may have been saved with the previous link's show (see lookup): check it again
        if old and not old.get("to") and old.get("v", 1) < 4:
            old = None   # not found by an older version (missed short-link hops and pages listing one show per ticket type); try again
        if old:
            age = (TODAY - dt.date.fromisoformat(old.get("at", "2000-01-01"))).days
            if age < (30 if old.get("to") else 7): continue
        todo.append((key, job))
    todo.sort(key=lambda kj: (not on(host(kj[1][0]), SHORT), kj[1][3]))  # shorteners and soonest shows first
    todo = todo[:MAX]
    print(f"{len(todo)} links to look up ({len(cache)} already known)")
    found = 0
    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        ctx = await browser.new_context(user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36",
                                        locale="en-AU", timezone_id="Australia/Sydney")
        async def light(r):
            await (r.abort() if r.request.resource_type in ("image", "media", "font") else r.continue_())
        await ctx.route("**/*", light)
        q = asyncio.Queue()
        for item in todo: q.put_nowait(item)
        async def worker():
            nonlocal found
            page = await ctx.new_page()
            while not q.empty():
                key, (url, city, venue, date, artist) = q.get_nowait()
                to = None
                try: to = await asyncio.wait_for(lookup(page, url, city, venue, date, artist), 45)
                except Exception as e: print("  error", url, type(e).__name__)
                to = tidy(to) if to else None
                if not to and (cache.get(key) or {}).get("to") and cache[key].get("v", 1) < 4: to = cache[key]["to"]   # re-check found nothing: keep it until its normal 30-day check
                cache[key] = {"to": to, "at": TODAY.isoformat(), "v": 4}
                if to: found += 1
                print(("  -> " + to) if to else "  ?? (left as is)", "|", url, city)
            await page.close()
        await asyncio.gather(*(worker() for _ in range(6)))
        await browser.close()
    # forget links for shows that have passed
    live = set(jobs())
    cache = {k: v for k, v in cache.items() if k in live}
    OUT.write_text(json.dumps(dict(sorted(cache.items())), indent=1, ensure_ascii=False) + "\n")
    total = sum(1 for v in cache.values() if v.get("to"))
    print(f"SUMMARY: looked up {len(todo)}, found {found} seller links this run; {total} of {len(cache)} known links now go straight to a seller")
    Path("/tmp/ticket_links_summary.txt").write_text(f"Ticket links: {found} new seller links found ({total} of {len(cache)} sorted)")

if __name__ == "__main__":
    asyncio.run(main())
