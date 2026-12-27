"""Links the two country sites (Dec 2026): an artist playing Australia and New Zealand gets the other country's dates on
their page and gig pages in both. Called by src/nz.py once both sets of pages are built. The country switch in the header and
the "Looks like you're in New Zealand" line are in src/app.js; links to a page the other site has are sorted out by
netlify/edge-functions/nz-domain.js, which reads netlify/nz-pages.json (written here on every build)."""
import datetime as dt, html, json, re
from pathlib import Path

AU, NZ = "https://livelouder.com.au", "https://livelouder.co.nz"
MAX_ROWS, MAX_GAP = 12, 21
D = dt.date.fromisoformat
e = lambda s: html.escape(str(s), quote=True)


def write_pages(root, out):
    """Which artist, gig and venue pages New Zealand has, and which of its artists and venues Australia doesn't."""
    nz, both = [], []
    for k in ("artists", "gig", "venues", "festivals"):
        for p in sorted((out / "nz" / k).glob("*.html")):
            if p.stem == "index": continue
            nz.append(f"{k}/{p.stem}")
            if k != "gig" and not (out / k / p.name).exists(): both.append(f"{k}/{p.stem}")
    both += [f"news/{p.stem}" for p in sorted((out / "nz" / "news").glob("*.html")) if not (out / "news" / p.name).exists()]   # its own stories
    (root / "netlify" / "nz-pages.json").write_text(json.dumps({"nz": nz, "only": both, "auFests": sorted(p.stem for p in (out / "festivals").glob("*.html") if p.stem != "index")}, separators=(",", ":")))


def _rows(p):
    by = {}
    for r in json.loads(p.read_text()):
        if r[14]: by.setdefault(r[3], []).append(r)
    for v in by.values(): v.sort(key=lambda r: (r[0], r[1]))
    return by


def _absolute(block, site, assets):
    """The other site's date rows, with their links spelled out in full."""
    def fix(m):
        attr, u = m.groups()
        if re.match(r"[a-z]+:|//|#|data:", u): return m.group(0)
        path = re.sub(r"^/?(\.\./)*", "", u)
        return f'{attr}="{assets if "." in path.rsplit("/", 1)[-1] else site}/{path}"'
    return re.sub(r'\b(href|src)="([^"]*)"', fix, block)


def _dates_block(page):
    h = page.read_text()
    m = re.search(r'<div class="ydates">(.*?</ul>)</div>', h, re.S)
    return m.group(1) if m else ""


def _trim(block, n):
    """The first n dates (and only the month headings above them)."""
    seen = 0; res = []
    for part in re.split(r'(<li class="gig.*?</li>)', block, flags=re.S):
        if part.startswith('<li class="gig'):
            seen += 1
            if seen > n: break
        res.append(part)
    s = "".join(res)
    if seen > n:
        s = re.sub(r'</ul>\s*<h3 class="month">[^<]*</h3>\s*<ul class="gigs">\s*$', "", s)
        s += "</ul>" if s.count("<ul") > s.count("</ul>") else ""
    return s


def _short(r):
    d_ = D(r[0]); return f"{e(r[6])}, {d_.day} {d_.strftime('%b')}"


def link(root, out):
    root, out = Path(root), Path(out)
    au, nz = _rows(out / "gigs.json"), _rows(out / "nz" / "gigs.json")
    conf = json.loads((root / "data" / "nz" / "same_artist.json").read_text())
    n_art = n_gig = 0; far = []
    pages = []
    for s in sorted(set(au) & set(nz)):
        if s in conf["different"] or not all((out / x / "artists" / f"{s}.html").exists() for x in ("", "nz")): continue
        gap = min(abs((D(a[0]) - D(b[0])).days) for a in au[s] for b in nz[s])
        if gap > MAX_GAP and s not in conf["same"]:
            far.append(s); continue
        blocks = {k: _dates_block(out / x / "artists" / f"{s}.html") for k, x in (("au", ""), ("nz", "nz"))}
        for here, there, base, site, name, assets, rows in (("au", "nz", out, NZ, "New Zealand", AU, nz[s]), ("nz", "au", out / "nz", AU, "Australia", AU, au[s])):
            if not blocks[there]: continue
            url, n = f"{site}/artists/{s}", len(rows)
            more = f'<p><a class="btn ghost" href="{url}">All {n} dates in {name} →</a></p>' if n > MAX_ROWS else ""
            box = (f'<section class="xdates" data-xc="/artists/{s}"><h2>Also playing {name}</h2>'
                   f'{_absolute(_trim(blocks[there], MAX_ROWS), site, assets)}{more}</section>')
            p = base / "artists" / f"{s}.html"; h = p.read_text()
            h2 = re.sub(r'(<div class="ydates">.*?</ul></div>(?:<figure class="map">.*?</figure>)?)', lambda m: m.group(1) + box, h, count=1, flags=re.S)
            if h2 != h: pages.append((p, h2)); n_art += 1
            chips = "".join(f'<a href="{site}{r[14].removeprefix("/nz").removesuffix(".html")}">{_short(r)}</a>' for r in rows[:8])
            if n > 8: chips += f'<a href="{url}">+{n - 8} more</a>'
            line = f'<div class="xline" data-xc="/artists/{s}"><p>Also playing {name}</p><div>{chips}</div></div>'
            for r in (au if here == "au" else nz)[s]:
                g = base / r[14].removeprefix("/nz").lstrip("/")
                if not g.exists(): continue
                h = g.read_text()
                h2 = re.sub(r'(<p><a class="btn ghost" href="[^"]*artists/' + re.escape(s) + r'">All about [^<]*</a></p>)', lambda m: m.group(1) + line, h, count=1)
                if h2 != h: pages.append((g, h2)); n_gig += 1
    for p, h in pages: p.write_text(h)
    write_pages(root, out)
    print(f"country links: {n_art} artist pages, {n_gig} gig pages" + (f"; same name but dates far apart, check and add to data/nz/same_artist.json: {', '.join(far)}" if far else ""))
