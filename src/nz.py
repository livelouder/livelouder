"""The New Zealand section (livelouder.com.au/nz/), made by the same build as the rest of the site (Dec 2026).

build.py calls add() as its last step. It copies the build into a scratch folder, swaps in New Zealand's gigs and venues
(data/nz/), runs build.py again with LL_COUNTRY=NZ, and puts the pages it makes in site/nz/. So a design or wording change
to build.py, style.css or app.js reaches both countries at once, and nothing here can change the Australian pages:
if the New Zealand run fails or takes too long, the site publishes without it and the build log says why.

THE DOMAIN: livelouder.co.nz is a second address (domain alias) for this same Netlify site. netlify/edge-functions/nz-domain.js
shows the files in site/nz/ at livelouder.co.nz/..., so visitors stay on the .co.nz address. News, vinyl, My gigs
and the other shared pages get a copy with New Zealand's menu and footer, and tell Google the livelouder.com.au one is the
original. Tours and festivals are New Zealand's own (data/nz/festivals.json; tours are worked out from the gigs, plus
data/nz/tours.json). The scene, genres and on-sale pages are Australian: on livelouder.co.nz those addresses open livelouder.com.au.

data/nz/config.json: "cities" (the main cities, biggest first) and "live".
  "live": false  everything above works, but nothing links to it and Google is told not to list it. Preview: livelouder.com.au/nz/
  "live": true   Google can list it, "New Zealand" is in the Australian Gigs menu, and livelouder.com.au/nz/... moves to livelouder.co.nz.
Only set live once livelouder.co.nz is connected in Netlify and opens the New Zealand home page, or those links go nowhere.
"""
import json, os, re, shutil, subprocess, sys, tempfile
from pathlib import Path
import crosslink

DATA = ("gigs_found.json", "venue_sources.json", "tours.json", "festivals.json")                          # written by the New Zealand gig finder task
KEEP = ("ticketmaster.json", "geo.json", "gig_archive.json")              # New Zealand's own lookups, kept between builds (keep-cache)
SHARED_LOOKUPS = ("deezer_related.json", "mb_tags.json", "wiki_photos.json")   # looked up by both countries
EMPTY = {"tours.json": [], "festivals.json": [], "picks.json": [], "seller_events.json": {},
         "ticket_links.json": {}, "venue_guides.json": {}, "venue_websites.json": {}, "gig_archive_seed.json": {}, "geo.json": {},
         "gig_archive.json": {}}


AU, NZ = "https://livelouder.com.au", "https://livelouder.co.nz"


def _shared(html, chrome, keep, data):
    """A shared page (news, vinyl, My gigs...) with New Zealand's menu, footer and phone bar."""
    r = re.search(r'<body data-root="([^"]*)"', html).group(1)
    on = re.search(r'<a class="ndt" href="[^"]*" aria-current=page>([^<]+)<', html)      # the menu item this page sits under
    def part(rx, s): return re.search(rx, s, re.S)
    for rx in (r'<nav id="mainnav".*?</nav>', r'<footer class="foot">.*?</footer>'):
        new = part(rx, chrome).group(0).replace(" aria-current=page", "")
        if on: new = re.sub(r'(<a class="ndt" href="[^"]*")>(' + re.escape(on.group(1)) + "<)", r"\1 aria-current=page>\2", new)
        old = part(rx, html)
        html = html[:old.start()] + "\0" + str(len(data["bits"])) + "\0" + html[old.end():]
        data["bits"].append(new)
    html = re.sub(r'<section class="band signup">.*?</section>', "", html, flags=re.S)   # the Weekly only covers Australian gigs so far
    def link(m):
        attr, u = m.group(1), m.group(2)
        if re.match(r"[a-z]+:|//|#|\?|/|\0|'", u): return m.group(0)      # ' = a link a script fills in (search results)
        path = re.sub(r"^(\.\./)+", "", u)
        n = re.split(r"[?#]", path)[0]
        if n in ("", "./") or n.rstrip("/") in keep: return m.group(0)
        if "." not in n.rsplit("/", 1)[-1] and not n.startswith((".netlify", "u/", "data/")):   # an Australian page
            return f'{attr}="{AU}/{path}" target="_blank" rel="noopener"'
        return f'{attr}="{r}../{path}"'   # design files, pictures
    html = re.sub(r'\b(href|src|action)="([^"]*)"', link, html)
    html = re.sub("\0(\\d+)\0", lambda m: data["bits"][int(m.group(1))], html)
    html = html.replace(f'<body data-root="{r}"', f'<body data-root="{r}../"').replace('lang="en-AU"', 'lang="en-NZ"', 1)
    return html


MORE = re.compile(r'<h2>More news</h2><div class="nlist cols">.*?</div></div></section>', re.S)


def _shared_pages(out, nz_out, shared, cities, live, more={}):
    """Copies the shared pages into site/nz/. Returns how many."""
    esc = lambda s: s.replace("&", "&amp;").replace("<", "&lt;").replace('"', "&quot;")
    files = [p for s in shared for p in ([out / s] if s.endswith(".html") else sorted((out / s).rglob("*.html")))]
    files = [p for p in files if p.exists() and not (p.parent.name == "news" and (nz_out / "news" / p.name).exists())]   # New Zealand has its own News page
    keep = set()
    for p in [x.relative_to(nz_out) for x in nz_out.rglob("*.html")] + [x.relative_to(out) for x in files]:
        s = p.as_posix()[:-5]
        keep |= {s, s + ".html", s[:-6] if s.endswith("/index") else s}
    chrome = {0: (nz_out / "index.html").read_text(), 1: (nz_out / "gigs" / "index.html").read_text()}
    search = json.loads((nz_out / "data" / "search.json").read_text())
    for p in files:
        rel = p.relative_to(out)
        h = p.read_text()
        if rel.as_posix() in more:     # "More news" under an article: New Zealand's list
            h = MORE.sub(lambda m: more[rel.as_posix()], h, count=1)
        h = _shared(h, chrome[len(rel.parts) - 1], keep, {"bits": []})
        if rel.name == "search.html":
            h = (h.replace("fetch('/data/search.json').then(r=>r.json())", "fetch('/nz/data/search.json').then(r=>r.json()).then(j=>{if(!/co\\.nz$/.test(location.hostname))j.forEach(r=>r[2]='/nz'+r[2]);return j})")
                  .replace("fetch('/data/followable.json').then(r=>r.json())", "Promise.resolve([])")
                  .replace("Artists, venues, towns, festivals, genres and news. Artists with no dates yet can be followed from here.", "Artists, venues, towns, festivals and news."))
            assert "/nz/data/search.json" in h, "search page changed: update src/nz.py"
        if rel.name == "submit-a-gig.html":
            h = re.sub(r'(<datalist id="gvenues">).*?(</datalist>)', lambda m: m.group(1) + "".join(f'<option value="{esc(x[1])}">{esc(x[3])}</option>' for x in search if x[0] == "Venue") + m.group(2), h, flags=re.S)
            h = re.sub(r'(<option value="">Pick a city</option>).*?(<option value="other">)', lambda m: m.group(1) + "".join(f"<option>{c}</option>" for c in cities) + m.group(2), h, flags=re.S)
            h, n = re.subn(r'(<select name="state"[^>]*>).*?(</select>)', r"\1<option selected>NZ</option>\2", h, flags=re.S)
            assert n, "gig form changed: update src/nz.py"
            h = h.replace("across Australia", "across New Zealand")
        (nz_out / rel).parent.mkdir(parents=True, exist_ok=True)
        (nz_out / rel).write_text(h)
    return len(files)


def _check_domain(root, nz_out):
    """netlify/edge-functions/nz-domain.js lists the pages it shows at livelouder.co.nz: say so if one was added and not listed there."""
    js = (root / "netlify" / "edge-functions" / "nz-domain.js").read_text()
    named = lambda k: set(re.findall(r'"([^"]+)"', re.search(k + r" = \[(.*?)\]", js, re.S).group(1)))
    missing = ({p.name for p in nz_out.iterdir() if p.is_dir() and p.name != "data"} - named("DIRS")) \
        | ({p.stem for p in nz_out.glob("*.html") if p.name != "index.html"} - named("PAGES"))
    astray = [p.relative_to(nz_out).as_posix() for p in nz_out.rglob("*.html") if re.search(r'href="https://livelouder[.]com[.]au/([.]/|\'[+])', p.read_text())]
    if astray:
        print("new zealand: home or search links that go to livelouder.com.au by mistake:", ", ".join(astray[:9]))
    if missing:
        print("new zealand: add to nz-domain.js, or livelouder.co.nz shows the Australian page:", ", ".join(sorted(missing)))


def add(root, out, site, elapsed=0, shared=()):
    root, out = Path(root), Path(out)
    nz = root / "data" / "nz"
    if os.environ.get("LL_COUNTRY") or not (nz / "gigs_found.json").exists():
        return
    (root / "netlify" / "nz-pages.json").write_text('{"nz":[],"only":[]}')   # nz-domain.js needs it even if this section fails
    try:
        _add(root, out, site, nz, elapsed, shared)
    except Exception as ex:
        shutil.rmtree(out / "nz", ignore_errors=True)
        print("new zealand: section left out of this build:", repr(ex)[:300])


def _add(root, out, site, nz, elapsed, shared):
    cfg = json.loads((nz / "config.json").read_text())
    live = bool(cfg.get("live"))
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        shutil.copy(root / "build.py", t / "build.py")
        for d in ("src", "scripts"):
            os.symlink((root / d).resolve(), t / d)
        shutil.copytree(root / "data", t / "data")
        (t / "data" / "ticketmaster.json").unlink(missing_ok=True)   # Australia's copy
        for f, v in EMPTY.items():
            (t / "data" / f).write_text(json.dumps(v))
        for f in DATA + KEEP:
            if (nz / f).exists():
                shutil.copy(nz / f, t / "data" / f)
        # Australia's dates and tours, so an act on its way through both countries counts as touring here too
        shutil.copy(out / "gigs.json", t / "data" / "au_gigs.json")
        shutil.copy(root / "data" / "tours.json", t / "data" / "au_tours.json")
        env = dict(os.environ, LL_COUNTRY="NZ")
        for k in ("NO_GEOCODE", "LL_CAPPED", "LL_QUICK"):
            env.pop(k, None)
        if elapsed > 660 or (os.environ.get("NO_GEOCODE") and not os.environ.get("LL_CAPPED")):
            env["NO_GEOCODE"] = "1"          # offline build, or already late: use saved lookups only
        else:
            env["LL_LOOKUP_SECS"] = "60"     # Netlify stops a build at 18 minutes
        def run(env, secs):
            r = subprocess.run([sys.executable, "-W", "ignore", str(t / "build.py")], env=env, cwd=t, capture_output=True, text=True, timeout=secs)
            if r.returncode or "built nz:" not in r.stdout:
                raise RuntimeError((r.stderr or r.stdout)[-280:])
            return r
        try:
            r = run(env, 150)
        except Exception as ex:      # lookups took too long or failed: make the pages from what's saved, so the site never goes out without them
            if env.get("NO_GEOCODE"): raise
            print("new zealand: lookups cut short, using saved ones:", repr(ex)[:160])
            env.pop("LL_LOOKUP_SECS", None)
            r = run(dict(env, NO_GEOCODE="1"), 120)
        shutil.rmtree(out / "nz", ignore_errors=True)
        shutil.copytree(t / "site", out / "nz", ignore=shutil.ignore_patterns("news", "venue-suggestions.json"))
        # News: its own News page, feed and stories. The other articles are copies of the Australian pages (_shared_pages).
        own = [n["slug"] for n in json.loads((nz / "news.json").read_text())] if (nz / "news.json").exists() else []
        (out / "nz" / "news").mkdir(exist_ok=True)
        for f in ["index.html", "feed.xml"] + [f"{s}.html" for s in own]:
            if (t / "site" / "news" / f).exists():
                shutil.copy(t / "site" / "news" / f, out / "nz" / "news" / f)
        more = {f"news/{p.name}": m.group(0) for p in (t / "site" / "news").glob("*.html") if (m := MORE.search(p.read_text()))}
        for f in KEEP:
            if (t / "data" / f).exists():
                shutil.copy(t / "data" / f, nz / f)
        if (t / "data" / "deezer.json").exists():
            shutil.copy(t / "data" / "deezer.json", root / "data" / "deezer.json")   # Australia's lookups plus any new ones
        for f in SHARED_LOOKUPS:     # add what New Zealand's pass looked up to the saved copies, or every build starts again
            try:
                new = json.loads((t / "data" / f).read_text())
                old = json.loads((root / "data" / f).read_text()) if (root / "data" / f).exists() else {}
                (root / "data" / f).write_text(json.dumps({**new, **old}, ensure_ascii=False, separators=(",", ":")))
            except (OSError, ValueError, TypeError):
                pass
        print(re.search(r"built nz:.*", r.stdout).group(0) + (", live" if live else ", not launched yet"))
    nz_out = out / "nz"
    # New Zealand's own pages only: the shared ones are in livelouder.com.au's sitemap.
    urls = [p.relative_to(nz_out).as_posix() for p in sorted(nz_out.rglob("*.html")) if live and 'content="noindex' not in p.read_text()[:6000]]
    (nz_out / "sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
        + "".join(f"<url><loc>{NZ}/{re.sub(r'(^|/)index[.]html$|[.]html$', lambda m: m.group(1) or '', u)}</loc></url>" for u in urls) + "</urlset>")
    (nz_out / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {NZ}/sitemap.xml\n")
    n = _shared_pages(out, nz_out, shared, [c["name"] for c in cfg["cities"]], live, more)
    _check_domain(root, nz_out)
    print(f"new zealand: {n} shared pages copied")
    if live:
        try: crosslink.link(root, out)
        except Exception as ex: print("country links: left out of this build:", repr(ex)[:300])
