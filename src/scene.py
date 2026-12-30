"""The Scene section (/scene/): up-and-coming Australian acts, the labels behind them, and small-room tours.

Most of it runs itself from the gig guide:
  - "Small rooms, big tours": Australian acts with 2+ upcoming shows who aren't household names yet
    (Deezer fan count under a limit; Australian = MusicBrainz says so, or they're listed in data/scene.json).
  - "On the rise": badges worked out by comparing today's gigs with what earlier builds saw
    (data/scene_history.json, kept between Netlify builds by the keep-cache plugin).
  - Label pages: each label's roster and their upcoming gigs. Releases come live from Discogs in the browser
    (/.netlify/functions/discogs-user?label=ID, cached 6 hours as Discogs asks).
The hand-written parts (monthly Ones to Watch picks, label stories, new labels) are in data/scene.json,
written each month by the "Live Louder Scene monthly" scheduled task.
"""
import json, os, re, time, datetime as dt, urllib.request, urllib.parse
from concurrent.futures import ThreadPoolExecutor

UA = "LiveLouder/1.0 (+https://livelouder.com.au; hello@livelouder.com.au)"
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]


def _norm(s):
    return re.sub(r"[^a-z0-9]", "", re.sub(r"^the\s+", "", (s or "").lower()).replace("&", "and"))


def _get(url, timeout=12):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    return json.loads(urllib.request.urlopen(req, timeout=timeout).read())


def month_label(m):
    y, mo = m.split("-")
    return f"{MONTHS[int(mo) - 1]} {y}"


# ------------------------------------------------------------------ lookups (cached between builds)
def deezer_fans(ids, root, offline, budget=0):
    """Deezer fan counts by artist id, refreshed every 30 days. budget: stop starting new lookups after this many seconds (0 = no limit)."""
    p = root / "data/scene_fans.json"
    cache = json.loads(p.read_text()) if p.exists() else {}
    today = dt.date.today().isoformat()
    old = (dt.date.today() - dt.timedelta(days=30)).isoformat()
    # never-checked artists first (an empty cache means no small-room tours at all), then the oldest counts
    # a 0 may be a rate-limit error saved by an older build (Dec 2026), so zeros are re-checked too
    todo = sorted([i for i in ids if str(i) not in cache or cache[str(i)][1] < old or not cache[str(i)][0]], key=lambda i: str(i) in cache)[:800 if budget else 400]
    if todo and not offline:
        t0 = time.time()
        def one(i):
            if budget and time.time() - t0 > budget:
                return i, None
            try:
                j = _get(f"https://api.deezer.com/artist/{i}", timeout=6)
                if "error" in j or "nb_fan" not in j:   # rate-limited or missing: not "0 fans" (that would make big acts look small)
                    return i, None
                return i, int(j["nb_fan"] or 0)
            except Exception:
                return i, None
        with ThreadPoolExecutor(4) as ex:   # Deezer allows about 50 requests per 5 seconds
            for i, n in ex.map(one, todo):
                if n is not None:
                    cache[str(i)] = [n, today]
        p.write_text(json.dumps(cache, separators=(",", ":")))
        print(f"scene: deezer fans checked for {len(todo)} artists")
    # a 0 is treated as unknown: older builds saved Deezer rate-limit errors as 0, which put acts like King Gizzard
    # on the small-room list. Zeros keep being re-checked (see todo above) and count once a real number comes back.
    return {k: v[0] for k, v in cache.items() if v[0]}


def mb_country(names, root, offline, limit=45, budget=0):
    """Country of each act from MusicBrainz ("AU", another code, or "" if unknown). One request a second, as asked."""
    p = root / "data/scene_mb.json"
    cache = json.loads(p.read_text()) if p.exists() else {}
    todo = [n for n in names if not isinstance(cache.get(n), dict)][:limit]  # older entries were just a country: look again for the start year
    if todo and not offline:
        t0 = time.time()
        for n in todo:
            if budget and time.time() - t0 > budget:   # past the build's lookup cap: a strict time limit
                break
            try:
                q = urllib.parse.urlencode({"query": f'artist:"{n}"', "fmt": "json", "limit": 5})
                hits = [h for h in _get(f"https://musicbrainz.org/ws/2/artist?{q}", timeout=6 if budget else 12).get("artists", []) if _norm(h.get("name")) == _norm(n) and int(h.get("score", 0)) >= 90]
                c, yr = "", 0
                if hits:
                    h = hits[0]
                    c = h.get("country") or ((h.get("area") or {}).get("iso-3166-1-codes") or [""])[0] or ""
                    if not c and (h.get("area") or {}).get("name") in ("Australia",):
                        c = "AU"
                    if not c and h.get("begin-area"):
                        c = "AU?" if (h.get("begin-area") or {}).get("name") in AUS_PLACES else ""
                    yr = int(((h.get("life-span") or {}).get("begin") or "0")[:4] or 0)
                cache[n] = {"c": c, "y": yr}
            except Exception:
                pass
            time.sleep(1.1)
        p.write_text(json.dumps(cache, ensure_ascii=False, separators=(",", ":")))
        print(f"scene: musicbrainz country checked for {len(todo)} acts")
    return cache


AUS_PLACES = {"Sydney", "Melbourne", "Brisbane", "Perth", "Adelaide", "Hobart", "Canberra", "Darwin", "Fremantle", "Newcastle", "Wollongong",
              "Geelong", "Gold Coast", "Sunshine Coast", "Byron Bay", "Launceston", "Cairns", "Townsville", "Ballarat", "Bendigo", "Fitzroy",
              "Brunswick", "Northcote", "Collingwood", "Newtown", "Marrickville", "Fortitude Valley", "Naarm", "Eora", "Meanjin", "Boorloo",
              "New South Wales", "Victoria", "Queensland", "Western Australia", "South Australia", "Tasmania", "Northern Territory",
              "Australian Capital Territory"}


# ------------------------------------------------------------------ main
class Scene:
    def __init__(self, G):
        self.G = G
        root = G["ROOT"]
        self.root = root
        p = root / "data/scene.json"
        self.data = json.loads(p.read_text()) if p.exists() else {}
        st = self.data.get("settings", {})
        self.small = int(st.get("small_fans", 5000))
        self.max_years = int(st.get("max_years", 15))  # acts going longer than this aren't "up-and-coming"
        self.today = G["TODAY"].date()
        self.today_s = self.today.isoformat()
        self.month = self.today_s[:7]
        offline = bool(os.environ.get("NO_GEOCODE"))
        # Past the build's 5-minute lookup cap (but online), Scene still does a short, bounded set of lookups: without Deezer
        # fan counts and MusicBrainz countries there are no small-room tours at all (Dec 2026: the saved cache was lost and
        # the cap kept these lookups from ever running again). About 1-1.5 minutes at most.
        self.capped = bool(os.environ.get("LL_CAPPED"))
        offline_fans = offline and (not self.capped or bool(os.environ.get("LL_QUICK")))   # quick build: cached counts only
        slug, artists, shows = G["slug"], G["artists"], G["shows"]
        self.slug = slug
        self.labels = self.data.get("labels", [])
        self.label_of = {}
        for lb in self.labels:
            for n in lb.get("roster", []):
                self.label_of.setdefault(slug(n), lb)
        # this month's Ones to Watch (or the latest list before it)
        # next month's list goes up in the last week of the month
        show_upto = (self.today + dt.timedelta(days=7)).isoformat()[:7]
        otw = sorted([m for m in self.data.get("otw", []) if m.get("month", "") <= show_upto], key=lambda m: m["month"])
        self.otw = otw[-1] if otw else None
        self.otw_past = list(reversed(otw[:-1]))
        self.pick_month = {}
        for m in otw:
            for p_ in m.get("picks", []):
                self.pick_month.setdefault(slug(p_["artist"]), m["month"])
        # Pick of the week (Dec 2026): one new act every week, written by the weekly Scene task into "potw".
        # The latest one dated today or earlier shows at the top of Scene and Ones to Watch, and in that week's email.
        potw = sorted([w for w in self.data.get("potw", []) if w.get("date", "9") <= self.today_s and w.get("artist")], key=lambda w: w["date"])
        self.potw = potw[-1] if potw else None
        self.potw_past = list(reversed(potw[:-1]))
        for w in potw:
            self.pick_month.setdefault(slug(w["artist"]), w["date"][:7])
        self.lotm = next((lb for lb in self.labels if self.otw and lb["slug"] == self.otw.get("label")), self.labels[0] if self.labels else None)

        # candidates: acts with 2+ shows in the next 4 months
        end = (self.today + dt.timedelta(days=120)).isoformat()
        cand = {}
        for a in artists.values():
            sh = [s for s in a["shows"] if s["date"] <= end]
            if len(sh) >= 2 or slug(a["name"]) in self.pick_month or slug(a["name"]) in self.label_of:
                cand[a["slug"]] = (a, sh)
        fans = deezer_fans(sorted({a["deezer"] for a, _ in cand.values() if a.get("deezer")}), root, offline_fans, budget=40 if self.capped else 0)
        for a, _ in cand.values():
            a["fans"] = fans.get(str(a.get("deezer"))) if a.get("deezer") else None
        if os.environ.get("SCENE_FAKE"):  # local testing only: {"artist name": fans}
            fake = json.loads(open(os.environ["SCENE_FAKE"]).read())
            for a, _ in cand.values():
                if a["name"] in fake:
                    a["fans"] = fake[a["name"]]
        aussie_list = {_norm(n) for n in self.data.get("aussie", [])}
        not_aussie = {_norm(n) for n in self.data.get("not_aussie", [])}
        small = [(a, sh) for a, sh in cand.values() if a.get("fans") is not None and a["fans"] < self.small and len(sh) >= 2]
        need = sorted([a["name"] for a, sh in small if _norm(a["name"]) not in aussie_list and _norm(a["name"]) not in not_aussie],
                      key=lambda n: -len(cand[slug(n)][1]))
        mb = mb_country(need, root, offline_fans, limit=40 if self.capped else 45, budget=45 if self.capped else 60)

        def is_aus(a):
            n = _norm(a["name"])
            if n in not_aussie:
                return False
            m = mb.get(a["name"])
            c = m.get("c", "") if isinstance(m, dict) else (m or "")
            return n in aussie_list or a["slug"] in self.pick_month or a["slug"] in self.label_of or c in ("AU", "AU?")

        def is_new(a):
            m = mb.get(a["name"])
            y = m.get("y", 0) if isinstance(m, dict) else 0
            return _norm(a["name"]) in aussie_list or not y or y >= self.today.year - self.max_years
        self.is_aus = is_aus
        self.tours = [(a, sh) for a, sh in small if is_aus(a) and is_new(a)]

        # history: what earlier builds saw, for the "on the rise" badges
        hp = root / "data/scene_history.json"
        self.hist = json.loads(hp.read_text()) if hp.exists() else {}
        start = self.hist.setdefault("_start", self.today_s)
        # a big jump in gigs on the site means a bulk import (a new ticket seller read), not news: record it, but give no badges today
        total = len(shows)
        bulk = total > 1.2 * self.hist.get("_shows", total)
        self.hist["_shows"] = total
        settled = (self.today - dt.timedelta(days=7)).isoformat()
        H = self.hist.setdefault("a", {})
        recent = (self.today - dt.timedelta(days=30)).isoformat()
        track = {a["slug"]: (a, sh) for a, sh in self.tours}
        for s_ in self.pick_month:
            if s_ in cand:
                track.setdefault(s_, cand[s_])
        for k, (a, sh) in track.items():
            h = H.get(k)
            states = sorted({s["state"] for s in sh if s.get("state")})
            cities = sorted({s["city"] for s in sh})
            ids = [s["id"] for s in sh]
            if h is None:
                H[k] = {"name": a["name"], "first": self.today_s, "cities": {c: self.today_s for c in cities}, "states": states,
                        "ids": {i: self.today_s for i in ids}, "last": max((s["date"] for s in sh), default=""), "max": len(sh), "badges": {},
                        "fans": a.get("fans")}
                continue
            b = h.setdefault("badges", {})
            seen_before = h["first"] <= settled and self.today_s > start and not bulk
            new_ids = [i for i in ids if i not in h["ids"]]
            if seen_before and len(new_ids) >= 2:
                b["Just announced"] = self.today_s
            new_cities = [c for c in cities if c not in h["cities"]]
            if seen_before and new_cities and h["cities"]:
                b["New city"] = self.today_s
                h["newcity"] = new_cities[0]
            if seen_before and h.get("last") and h["last"] < (self.today - dt.timedelta(days=120)).isoformat() and sh:
                b["Back on the road"] = self.today_s
            if seen_before and len(states) >= 3 and len(h.get("states", [])) <= 1:
                b["First national tour"] = self.today_s
            if seen_before and len(sh) >= 4 and h.get("max", 0) and len(sh) >= 1.5 * h["max"]:
                b["Biggest run yet"] = self.today_s
            for c in cities:
                h["cities"].setdefault(c, self.today_s)
            for i in ids:
                h["ids"].setdefault(i, self.today_s)
            h["states"] = sorted(set(h.get("states", [])) | set(states))
            h["last"] = max([h.get("last", "")] + [s["date"] for s in sh])
            h["max"] = max(h.get("max", 0), len(sh))
            if a.get("fans") is not None:
                h["fans_now"] = a["fans"]
            h["badges"] = {n: d_ for n, d_ in b.items() if d_ >= (self.today - dt.timedelta(days=45)).isoformat()}
        # tidy: forget show ids from over a year ago
        cutoff = (self.today - dt.timedelta(days=400)).isoformat()
        for h in H.values():
            h["ids"] = {i: d_ for i, d_ in h.get("ids", {}).items() if d_ >= cutoff}
        # fan count when each pick was first listed (for Graduates)
        P = self.hist.setdefault("picks", {})
        for k in self.pick_month:
            a = artists.get(k)
            if a and a.get("fans") is not None:
                P.setdefault(k, {"fans": a["fans"], "month": self.pick_month[k]})
                P[k]["now"] = a["fans"]
        hp.write_text(json.dumps(self.hist, ensure_ascii=False, separators=(",", ":")))
        self.badges = {k: sorted([(d_, n) for n, d_ in (H.get(k, {}).get("badges") or {}).items() if d_ >= recent], reverse=True) for k in H}
        self.rise = [(artists[k], self.badges[k][0][1], H[k]) for k in self.badges if self.badges[k] and k in artists and self.badges[k][0][1] != "Just announced"]
        self.rise.sort(key=lambda x: -len(x[0]["shows"]))
        # graduates: past picks whose Deezer following has at least doubled (or grown past the "small" line)
        self.grads = []
        for k, v in P.items():
            if v.get("month", "9999") < self.month and v.get("fans") and v.get("now") and (v["now"] >= 2 * v["fans"] or (v["fans"] < self.small <= v["now"])):
                a = artists.get(k)
                if a:
                    self.grads.append((a, v))
        # tour order: freshest badge first, then the longest runs
        def tkey(x):
            bd = self.badges.get(x[0]["slug"]) or []
            return (0 if bd else 1, -(dt.date.fromisoformat(bd[0][0]).toordinal()) if bd else 0, -len(x[1]), x[1][0]["date"])
        self.tours.sort(key=tkey)
        print(f"scene: {len(self.tours)} small-room tours, {len(self.rise)} on the rise, {len(self.labels)} labels, "
              f"ones to watch {self.otw['month'] if self.otw else 'none'}")

    # -------------------------------------------------------------- bits used elsewhere on the site
    def badge(self, a):
        """Little Scene badges for an artist page hero."""
        out = ""
        k = a["slug"]
        if k in self.pick_month:
            out += f'<a class="scbadge" href="/scene/ones-to-watch.html">★ Ones to Watch · {month_label(self.pick_month[k])}</a>'
        lb = self.label_of.get(k)
        if lb:
            out += f'<a class="scbadge lb" href="/scene/labels/{lb["slug"]}.html">{self.G["e"](lb["name"])}</a>'
        bd = self.badges.get(k) or []
        if bd:
            out += f'<span class="scbadge up">↗ {self.G["e"](bd[0][1])}</span>'
        return f'<div class="scbadges">{out}</div>' if out else ""

    def mail(self):
        """What the Thursday email shows from Scene."""
        tours = [{"artist": a["name"], "slug": a["slug"], "cities": sorted({s["city"] for s in sh})[:5], "first": sh[0]["date"], "n": len(sh),
                  "badge": (self.badges.get(a["slug"]) or [("", "")])[0][1]} for a, sh in self.tours[:5]]
        otw = None
        if self.otw and self.today.day <= 7 and self.otw["month"] == self.month:
            otw = {"month": month_label(self.otw["month"]), "picks": [{"artist": p["artist"], "slug": self.slug(p["artist"]), "why": p.get("why", "")} for p in self.otw.get("picks", [])[:4]]}
        potw = None
        if self.potw and self.potw["date"] >= (self.today - dt.timedelta(days=7)).isoformat():
            potw = {"artist": self.potw["artist"], "slug": self.slug(self.potw["artist"]), "why": self.potw.get("why", "")}
        return {"tours": tours, "otw": otw, "potw": potw}

    # -------------------------------------------------------------- pages
    def render(self):
        G = self.G
        e, slug, page, fmt, artists = G["e"], G["slug"], G["page"], G["fmt"], G["artists"]
        small_photo, poster = G["small_photo"], G["poster"]
        d = lambda s: dt.date.fromisoformat(s)

        def pic(a, size="500x500"):
            return small_photo(a.get("photo", ""), size) if a and a.get("photo") else ""

        def ph(a, cls, extra=""):
            u = pic(a)
            if u:
                return f'<div class="{cls}" style="background-image:url(&quot;{e(u)}&quot;)">{extra}</div>'
            return f'<div class="{cls} noph" style="--h:{G["hue"](a["name"] if a else "x")}">{extra}</div>'

        def hero(title, sub, a_list):
            # title bands: the title and at most a short fact line ("Label Watch · Melbourne"), no descriptive sentence
            if not re.search(r"\d|·", sub or ""): sub = ""
            u = next((pic(a) for a in a_list if a and pic(a)), "")
            if not u:
                return f'<section class="page-title"><div class="wrap"><h1>{e(title)}</h1>{f"<p>{e(sub)}</p>" if sub else ""}</div></section>'
            return (f'<section class="page-title pb pb-blur"><div class="pbg" aria-hidden="true" style="background-image:url(&quot;{e(u)}&quot;)"></div>'
                    f'<img class="pbsharp" src="{e(u)}" alt="" aria-hidden="true"><div class="wrap"><h1>{e(title)}</h1>{f"<p>{e(sub)}</p>" if sub else ""}</div></section>')

        tabs = [("Overview", "scene/index.html"), ("Ones to Watch", "scene/ones-to-watch.html"), ("Small-room tours", "scene/tours.html"), ("Labels", "scene/labels/index.html")]

        def nav(cur):
            return ""   # the header menu covers these now (Dec 2026 menu overhaul): no tabs on the page

        def sec(h, link=None, ltext=""):
            return f'<div class="scsec"><h2>{h}</h2>{f"<a href=/{link}>{ltext} →</a>" if link else ""}</div>'

        cities_all = sorted({s["city"] for _, sh in self.tours for s in sh}, key=lambda c: (c not in G["MAIN_CITIES"], c))
        main_c = [c for c in G["MAIN_CITIES"] if c in cities_all][:8]

        def cityfilter():
            if len(main_c) < 2:
                return ""
            return ('<div class="sccity" data-scfilter><span>Show me:</span><button type="button" class="on" data-city="">All of Australia</button>' +
                    "".join(f'<button type="button" data-city="{e(c)}">{e(c)}</button>' for c in main_c) + "</div>")

        def tcard(a, sh):
            bd = (self.badges.get(a["slug"]) or [("", "")])[0][1]
            cls = {"Just announced": "r", "Back on the road": "y", "New city": "", "First national tour": "", "Biggest run yet": "y"}.get(bd, "y")
            cs = []
            for s in sh:
                if s["city"] not in cs:
                    cs.append(s["city"])
            return (f'<a class="sctour" href="/artists/{a["slug"]}.html" data-cities="{e("|".join(cs))}">{ph(a, "scimg")}<div class="t">'
                    + (f'<span class="sctag {cls}">{e(bd)}</span>' if bd else "")
                    + f'<b>{e(a["name"])}</b><span class="when">{len(sh)} dates · {e(fmt(sh[0]["date"], True, False))} to {e(fmt(sh[-1]["date"], True, False))}</span>'
                    f'<span class="cities">{"".join(f"<span>{e(c)}</span>" for c in cs[:8])}</span></div></a>')

        def otw_card(p_, i, big=False):
            a = artists.get(slug(p_["artist"])) or {"name": p_["artist"], "slug": slug(p_["artist"]), "shows": []}
            href = f'/artists/{a["slug"]}.html' if artists.get(a["slug"]) else None
            sh = a.get("shows") or []
            nxt = f'<span class="nx"><i class=ic-ticket aria-hidden=true></i> {e(fmt(sh[0]["date"], True, False))} · {e(sh[0]["venue"])}, {e(sh[0]["city"])}</span>' if sh else '<span class="nx">No dates yet</span>'
            tag = "a" if href else "div"
            hr = f' href="{href}"' if href else ""
            if big:
                tags = "".join(f"<span>{e(t)}</span>" for t in p_.get("tags", [])[:4])
                return (f'<{tag} class="scbig"{hr}>{ph(a, "scbigph", f"<b class=n>#{i}</b>" if i else "")}<div class="tx"><span class="ntag">{e(p_.get("_ntag") or "This month\'s top pick")}</span>'
                        f'<h3>{e(p_["artist"])}</h3><span class="g">{e(p_.get("genre", ""))}{" · " + e(p_["from"]) if p_.get("from") else ""}</span>'
                        f'<p><b>Why we\'re watching:</b> {e(p_.get("why", ""))}</p>{f"<div class=sctags>{tags}</div>" if tags else ""}{nxt}</div></{tag}>')
            return (f'<{tag} class="sccard"{hr}>{ph(a, "scph", f"<b class=n>{i}</b>" if i else "")}<div class="bd"><h3>{e(p_["artist"])}</h3>'
                    f'<span class="g">{e(p_.get("genre", ""))}{" · " + e(p_["from"]) if p_.get("from") else ""}</span><p>{e(p_.get("why", ""))}</p>{nxt}</div></{tag}>')

        def label_card(lb, big=False):
            ro = [artists.get(slug(n)) for n in lb.get("roster", [])]
            faces = "".join(f'<img src="{e(pic(a, "120x120"))}" alt="" loading="lazy">' for a in ro if a and pic(a))
            ontour = [a for a in ro if a and a["shows"]]
            names = lb.get("roster", [])[:3]
            return (f'<a class="sclabel" href="/scene/labels/{lb["slug"]}.html"><div class="sctop"><span class="sclogo" style="background:{e(lb.get("colour", "#e2391f"))}">{e(lb.get("short") or re.sub(r"[^A-Za-z]", "", lb["name"])[:2].upper())}</span>'
                    f'<div><h3>{e(lb["name"])}</h3><span class="city">{e(lb.get("city", ""))} · independent label</span></div></div>'
                    + (f'<div class="faces">{faces}</div>' if faces else "")
                    + f'<span class="ro">Home of {", ".join(f"<b>{e(n)}</b>" for n in names)}{" and more" if len(lb.get("roster", [])) > 3 else ""}</span>'
                    f'<span class="ft">{"<i class=ic-ticket aria-hidden=true></i> " + str(len(ontour)) + (" act" if len(ontour) == 1 else " acts") + " on tour" if ontour else "No tours right now"}<span>See the label →</span></span></a>')

        def rise_card(a, b, h):
            why = {"New city": f'First {h.get("newcity", "")} show on Live Louder', "Back on the road": "First dates in a while",
                   "First national tour": "Shows in three or more states", "Biggest run yet": f'{len(a["shows"])} shows coming up'}.get(b, "")
            cs = "|".join(sorted({s["city"] for s in a["shows"]}))
            return (f'<a class="scrise" href="/artists/{a["slug"]}.html" data-cities="{e(cs)}">{ph(a, "scph")}<div class="bd"><span class="sctag">{e(b)}</span>'
                    f'<b>{e(a["name"])}</b><span class="arrow">↗ {e(why)}</span></div></a>')

        def grad_img(a):
            return f'<img src="{e(pic(a, "120x120"))}" alt="">' if pic(a) else ""

        def roster_tile(n, a):
            if not a:
                return f'<div>{ph({"name": n}, "rimg")}<b>{e(n)}</b></div>'
            gigs_ = f'<small><i class=ic-ticket aria-hidden=true></i> {len(a["shows"])} gigs</small>' if a["shows"] else ""
            return (f'<div><a href="/artists/{a["slug"]}.html">{ph(a, "rimg")}<b>{e(n)}</b>{gigs_}</a>'
                    f'<button class="saveartist mini" type="button" data-artist="{e(a["slug"])}" data-name="{e(a["name"])}" aria-pressed="false"><span aria-hidden="true"><i class=ic-heart aria-hidden=true></i></span> Follow</button></div>')

        stories = [s for s in G["stories"] if s.get("scene")]
        stories.sort(key=lambda s: s["date"], reverse=True)

        # ---------- overview
        picks = (self.otw or {}).get("picks", [])
        b = hero("Scene", "Australia's up-and-coming bands, the labels behind them, and the small-room tours worth catching before everyone else does.",
                 [artists.get(slug(p_["artist"])) for p_ in picks] + [a for a, _ in self.tours])
        b += f'<section class="band"><div class="wrap">{nav("scene/index.html")}{cityfilter()}'
        if self.potw:
            b += sec("Pick of the week", "scene/ones-to-watch.html", "All our picks")
            b += otw_card(dict(self.potw, _ntag=f'Pick of the week · {fmt(self.potw["date"], True, False)}'), 0, True)
        if picks:
            b += sec(f'Ones to Watch · {month_label(self.otw["month"])}', "scene/ones-to-watch.html", "The full list")
            if self.otw.get("intro"):
                b += f'<p class="scnote">{e(self.otw["intro"])}</p>'
            b += f'<div class="scotw">{otw_card(picks[0], 1, True)}' + "".join(otw_card(p_, i + 2) for i, p_ in enumerate(picks[1:4])) + "</div>"
        if self.tours:
            b += sec("Small rooms, big tours", "scene/tours.html", f"All {len(self.tours)} tours")
            b += '<p class="scnote">Tours from Australian acts who aren\'t household names yet. This list fills itself from the gig guide every morning.</p>'
            b += '<div class="sctours">' + "".join(tcard(a, sh) for a, sh in self.tours[:8]) + "</div>"
        if self.rise:
            b += sec("On the rise")
            b += '<p class="scnote">Bands moving up: new cities, first national tours, more dates than ever. Spotted automatically from the gig guide.</p>'
            b += '<div class="scrises">' + "".join(rise_card(a, bd, h) for a, bd, h in self.rise[:8]) + "</div>"
        if self.labels:
            b += sec("Label Watch", "scene/labels/index.html", "All labels")
            lb = self.lotm
            b += f'<div class="sclotm">{label_card(lb, True)}<div class="scstock" data-roster="{e(json.dumps(sorted({n for l_ in self.labels for n in l_.get("roster", [])})))}" data-max="4"></div></div>'
        if stories:
            b += sec("Features")
            b += '<div class="scfeat">' + "".join(
                f'<a class="fc" href="/stories/{s["slug"]}.html">{ph(artists.get(slug(s.get("artist", ""))) or {"name": s["title"]}, "scfph")}<span class="ntag">{e(s.get("kind", "Feature"))}</span><b>{e(s["title"])}</b><p>{e(s["dek"])}</p></a>'
                for s in stories[:3]) + "</div>"
        if self.grads:
            b += sec("Graduates")
            b += '<p class="scnote">Past Ones to Watch picks whose following has since taken off.</p><div class="scgrads">' + "".join(
                f'<a href="/artists/{a["slug"]}.html">{grad_img(a)}<span><b>{e(a["name"])}</b>Picked {e(month_label(v["month"]))}</span></a>'
                for a, v in self.grads[:8]) + "</div>"
        b += ('<div class="scmail"><div><h3>Run a label or manage a band?</h3><p>Send us your releases and tour dates and we\'ll get them in front of the right people.</p></div>'
              '<a class="go" href="mailto:hello@livelouder.com.au?subject=Scene%3A%20news%20from%20">Send us your news</a></div>')
        b += "</div></section>"
        js = '<script src="/scene.js" defer></script>'
        page("scene/index.html", "Scene: up-and-coming Australian bands, labels and small-room tours | Live Louder",
             "Australia's up-and-coming bands, independent labels and small-room tours: Ones to Watch, label pages and tours, updated daily.", b, "scene/index.html", js)

        # ---------- ones to watch
        b = hero("Ones to Watch", "Australian artists we reckon you'll be hearing a lot more of. A new pick every week and a fresh list every month.", [artists.get(slug(p_["artist"])) for p_ in picks])
        b += f'<section class="band"><div class="wrap">{nav("scene/ones-to-watch.html")}'
        if self.potw:
            b += sec("Pick of the week")
            b += otw_card(dict(self.potw, _ntag=f'Pick of the week · {fmt(self.potw["date"], True, False)}'), 0, True)
            if self.potw_past[:3]:
                b += '<div class="scgrid">' + "".join(otw_card(dict(w, _ntag=""), 0) for w in self.potw_past[:3]) + "</div>"
        if picks:
            b += sec(month_label(self.otw["month"]))
            if self.otw.get("intro"):
                b += f'<p class="scnote">{e(self.otw["intro"])}</p>'
            b += otw_card(picks[0], 1, True) + '<div class="scgrid">' + "".join(otw_card(p_, i + 2) for i, p_ in enumerate(picks[1:])) + "</div>"
            gigs = sorted([s for p_ in picks for s in (artists.get(slug(p_["artist"])) or {}).get("shows", [])[:6]], key=lambda s: s["date"])[:12]
            if gigs:
                b += sec("Catch them before they blow up") + G["gig_list"](gigs)
        else:
            b += '<p class="scnote">The first list is on its way.</p>'
        for m in self.otw_past[:12]:
            b += sec(month_label(m["month"])) + '<div class="scpast">' + "".join(
                f'<a href="/artists/{slug(p_["artist"])}.html">{e(p_["artist"])}</a>' if artists.get(slug(p_["artist"])) else f"<span>{e(p_['artist'])}</span>"
                for p_ in m.get("picks", [])) + "</div>"
        b += "</div></section>"
        page("scene/ones-to-watch.html", "Ones to Watch: Australian artists to see before they blow up | Live Louder",
             "Our monthly list of up-and-coming Australian artists, with their next gigs.", b, "scene/index.html", js)

        # ---------- tours
        b = hero("Small-room tours", "Tours from Australian acts who aren't household names yet, updated every morning from the gig guide.", [a for a, _ in self.tours])
        b += f'<section class="band"><div class="wrap">{nav("scene/tours.html")}{cityfilter()}'
        b += ('<div class="sctours">' + "".join(tcard(a, sh) for a, sh in self.tours) + "</div>") if self.tours else '<p class="scnote">No small-room tours listed right now. Check back soon.</p>'
        if self.rise:
            b += sec("On the rise") + '<div class="scrises">' + "".join(rise_card(a, bd, h) for a, bd, h in self.rise) + "</div>"
        b += "</div></section>"
        page("scene/tours.html", "Small-room tours: up-and-coming Australian bands on the road | Live Louder",
             "Tours from up-and-coming Australian bands and artists, with dates, venues and tickets. Updated daily.", b, "scene/index.html", js)

        # ---------- labels
        b = hero("Label Watch", "The Australian independent labels behind the music: who's on their roster, who's on the road and what they're putting out.",
                 [artists.get(slug(n)) for lb in self.labels for n in lb.get("roster", [])])
        b += f'<section class="band"><div class="wrap">{nav("scene/labels/index.html")}'
        b += '<div class="sclabels">' + "".join(label_card(lb) for lb in sorted(self.labels, key=lambda x: x["name"].lower())) + "</div>"
        b += ('<div class="scmail"><div><h3>Run a label?</h3><p>Send us your roster, release schedule and tours, and we\'ll add your label.</p></div>'
              '<a class="go" href="mailto:hello@livelouder.com.au?subject=Label%20Watch">Get in touch</a></div>')
        b += "</div></section>"
        page("scene/labels/index.html", "Label Watch: Australian independent record labels | Live Louder",
             "Australian independent record labels: their rosters, tours and new releases.", b, "scene/index.html", js)
        for lb in self.labels:
            ro = [(n, artists.get(slug(n))) for n in lb.get("roster", [])]
            gigs = sorted([s for _, a in ro if a for s in a["shows"]], key=lambda s: s["date"])
            b = hero(lb["name"], f'Label Watch · {lb.get("city", "")}', [a for _, a in ro])
            b += '<section class="band"><div class="wrap">'
            b += (f'<div class="sclhead"><span class="sclogo big" style="background:{e(lb.get("colour", "#e2391f"))}">{e(lb.get("short") or re.sub(r"[^A-Za-z]", "", lb["name"])[:2].upper())}</span>'
                  f'<div><h2>{e(lb["name"])}</h2><span class="g">Independent label · {e(lb.get("city", ""))}{" · since " + str(lb["since"]) if lb.get("since") else ""}</span>'
                  f'<div class="stats"><span><b>{len(ro)}</b>{"act" if len(ro) == 1 else "acts"} on the roster</span><span><b>{len(gigs)}</b>{"gig" if len(gigs) == 1 else "gigs"} coming up</span></div></div>'
                  + (f'<a class="btn ghost" href="{e(lb["website"])}" rel="noopener">Label website ↗</a>' if lb.get("website") else "") + "</div>")
            b += '<div class="split"><div>'
            if lb.get("story"):
                b += f'<h2>The story</h2><div class="scstory">{lb["story"]}</div>'
            b += '<h2>The roster</h2><div class="scroster">' + "".join(roster_tile(n, a) for n, a in ro) + "</div>"
            if lb.get("discogs_id"):
                b += (f'<h2>Releases</h2><div class="scdisc" data-label="{e(str(lb["discogs_id"]))}"><p class="scnote">Loading releases…</p></div>'
                      f'<p class="scnote small">Release data provided by <a href="https://www.discogs.com/label/{e(str(lb["discogs_id"]))}" rel="noopener">Discogs</a>. '
                      'Live Louder isn\'t affiliated with Discogs.</p>')
            b += f'<div class="scstock" data-roster="{e(json.dumps(lb.get("roster", [])))}" data-max="8" data-title="In stock at Heathen Records"></div>'
            b += '</div><aside class="side"><div class="card"><h3>Roster on the road</h3>'
            b += ('<ul class="scdates">' + "".join(
                f'<li><a href="/artists/{slug(s_["artist"])}.html"><span class="d"><b>{d(s_["date"]).day}</b><small>{d(s_["date"]).strftime("%b")}</small></span>'
                f'<span class="t"><b>{e(s_["artist"])}</b><small>{e(s_["venue"])}, {e(s_["city"])}</small></span></a></li>' for s_ in gigs[:12]) + "</ul>") if gigs else '<p class="note">No dates right now. Follow the bands to hear when they announce some.</p>'
            b += '</div>'
            others = [x for x in self.labels if x is not lb][:3]
            if others:
                b += '<div class="card"><h3>More labels</h3>' + "".join(f'<p><a href="/scene/labels/{x["slug"]}.html">{e(x["name"])}</a> · {e(x.get("city", ""))}</p>' for x in others) + "</div>"
            b += "</aside></div></div></section>"
            desc = f'{lb["name"]}, the {lb.get("city", "Australian")} independent label: its roster, upcoming gigs and releases.'
            page(f'scene/labels/{lb["slug"]}.html', f'{lb["name"]}: roster, gigs and releases | Live Louder', desc, b, "scene/index.html", js,
                 next((a.get("photo", "") for _, a in ro if a and a.get("photo")), ""))
        return ["scene/", "scene/ones-to-watch.html", "scene/tours.html", "scene/labels/"] + [f'scene/labels/{lb["slug"]}.html' for lb in self.labels]
