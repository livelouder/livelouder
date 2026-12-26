"""The New Zealand section (livelouder.com.au/nz/), made by the same build as the rest of the site (Dec 2026).

build.py calls add() as its last step. It copies the build into a scratch folder, swaps in New Zealand's gigs and venues
(data/nz/), runs build.py again with LL_COUNTRY=NZ, and puts the pages it makes in site/nz/. So a design or wording change
to build.py, style.css or app.js reaches both countries at once, and nothing here can change the Australian pages:
if the New Zealand run fails or takes too long, the site publishes without it and the build log says why.

data/nz/config.json: "cities" (the main cities, biggest first) and "live".
  "live": false  the pages exist at /nz/gigs/ but aren't linked anywhere, aren't in the sitemap, and tell Google not to list them.
  "live": true   linked from the Gigs menu, in the sitemap, open to Google.
"""
import json, os, re, shutil, subprocess, sys, tempfile
from pathlib import Path

DATA = ("gigs_found.json", "venue_sources.json")                          # written by the New Zealand gig finder task
KEEP = ("ticketmaster.json", "geo.json", "gig_archive.json")              # New Zealand's own lookups, kept between builds (keep-cache)
EMPTY = {"tours.json": [], "news.json": [], "stories.json": [], "festivals.json": [], "picks.json": [], "seller_events.json": {},
         "ticket_links.json": {}, "venue_guides.json": {}, "venue_websites.json": {}, "gig_archive_seed.json": {}, "geo.json": {},
         "gig_archive.json": {}}


def add(root, out, site, elapsed=0):
    root, out = Path(root), Path(out)
    nz = root / "data" / "nz"
    if os.environ.get("LL_COUNTRY") or not (nz / "gigs_found.json").exists():
        return
    try:
        _add(root, out, site, nz, elapsed)
    except Exception as ex:
        shutil.rmtree(out / "nz", ignore_errors=True)
        print("new zealand: section left out of this build:", repr(ex)[:300])


def _add(root, out, site, nz, elapsed):
    live = bool(json.loads((nz / "config.json").read_text()).get("live"))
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
        env = dict(os.environ, LL_COUNTRY="NZ")
        for k in ("NO_GEOCODE", "LL_CAPPED", "LL_QUICK"):
            env.pop(k, None)
        if elapsed > 660 or (os.environ.get("NO_GEOCODE") and not os.environ.get("LL_CAPPED")):
            env["NO_GEOCODE"] = "1"          # offline build, or already late: use saved lookups only
        else:
            env["LL_LOOKUP_SECS"] = "60"     # Netlify stops a build at 18 minutes
        r = subprocess.run([sys.executable, "-W", "ignore", str(t / "build.py")], env=env, cwd=t, capture_output=True, text=True, timeout=240)
        if r.returncode or "built nz:" not in r.stdout:
            raise RuntimeError((r.stderr or r.stdout)[-280:])
        shutil.rmtree(out / "nz", ignore_errors=True)
        shutil.copytree(t / "site", out / "nz", ignore=shutil.ignore_patterns("news", "venue-suggestions.json"))
        for f in KEEP:
            if (t / "data" / f).exists():
                shutil.copy(t / "data" / f, nz / f)
        if (t / "data" / "deezer.json").exists():
            shutil.copy(t / "data" / "deezer.json", root / "data" / "deezer.json")   # Australia's lookups plus any new ones
        print(re.search(r"built nz:.*", r.stdout).group(0) + (", live" if live else ", not launched yet"))
    if live:
        sm = out / "sitemap.xml"
        urls = [p for p in sorted((out / "nz").rglob("*.html")) if 'content="noindex' not in p.read_text()[:4000]]
        add_ = "".join(f"<url><loc>{site}/{re.sub(r'(index)?[.]html$', '', p.relative_to(out).as_posix())}</loc></url>" for p in urls)
        sm.write_text(sm.read_text().replace("</urlset>", add_ + "</urlset>"))
