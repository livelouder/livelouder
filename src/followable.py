"""Followable artists: acts people can follow on Live Louder before they have any Australian dates.

They get no page of their own (thousands of empty pages would look thin to Google). They show up in the
Artists A-Z search and the site search with a Follow button, and the moment one of them announces a gig
the normal artist page appears and followers get told (see new_dates() and the alerts feed in build.py).

Where the names come from, best first:
  1. Heathen Records: every artist in the shop's catalogue, in stock or not (read by heathen_stock() in build.py)
  2. Live Louder's own history: artists from the past year's gigs, festival line-ups and tours
  3. Discogs: artists with widely collected records (community "have" counts), worldwide and Australian.
     Discogs is only used to choose names; nothing from Discogs is shown, so its display rules don't apply.
Names from 2 and 3 must match an artist on Deezer with enough fans, which keeps out typos and show names.

Lookups are spread over several builds and kept between builds in data/followable_cache.json
(netlify/plugins/keep-cache), so a build only spends a minute or two on this.
"""
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

UA = "LiveLouder/1.0 (+https://livelouder.com.au)"
DISCOGS_PER_BUILD = 60           # Discogs allows 60 requests a minute with a token
DISCOGS_HAVE_WORLD = 2500        # a release this many Discogs users own = an artist people look for
DISCOGS_HAVE_AU = 200            # lower bar for Australian pressings
FANS_MIN = {"heathen": 0, "history": 300, "discogs": 3000, "discogs_au": 300}
SKIP = re.compile(r"^(various|various artists|soundtrack|original (?:soundtrack|cast|motion picture)|ost|unknown artist|no artist|"
                  r"cast recording|the cast of|studio cast|london symphony orchestra)\b", re.I)
GENRES = ["Rock", "Electronic", "Hip Hop", "Pop", "Funk / Soul", "Jazz", "Folk, World, & Country", "Blues", "Reggae", "Latin", "Stage & Screen"]


def _clean(n):
    n = re.sub(r"\s*\(\d+\)$", "", (n or "").strip()).rstrip("*").strip()
    return re.sub(r"\s+", " ", n)


def _discogs_plan():
    """The Discogs searches to work through, a few each build: top-owned vinyl per genre and year, plus Australian pressings."""
    plan = []
    for y in range(2026, 1959, -1):
        plan.append(("au", y, ""))
        for g in GENRES:
            plan.append(("world", y, g))
    return plan


def discogs_names(cache, budget=DISCOGS_PER_BUILD):
    token = os.environ.get("DISCOGS_TOKEN", "").strip()
    found = cache.setdefault("discogs", {})          # name -> [max have, "au"|"world"]
    done = cache.setdefault("discogs_done", [])      # plan keys already searched
    if not token:
        return found
    auth = {"Authorization": f"Discogs token={token}", "User-Agent": UA, "Accept": "application/json"}
    todo = [p for p in _discogs_plan() if "|".join(map(str, p)) not in set(done)]
    n = 0
    for scope, y, g in todo:
        if n >= budget:
            break
        q = {"type": "release", "format": "Vinyl", "year": y, "per_page": 100, "sort": "have", "sort_order": "desc"}
        if scope == "au":
            q["country"] = "Australia"
        else:
            q["genre"] = g
        try:
            req = urllib.request.Request("https://api.discogs.com/database/search?" + urllib.parse.urlencode(q), headers=auth)
            res = json.loads(urllib.request.urlopen(req, timeout=20).read()).get("results", [])
        except Exception as ex:
            print("followable: discogs stopped:", ex)
            break
        n += 1
        bar = DISCOGS_HAVE_AU if scope == "au" else DISCOGS_HAVE_WORLD
        for r in res:
            have = (r.get("community") or {}).get("have", 0)
            title = r.get("title", "")
            if have < bar or " - " not in title:
                continue
            for name in re.split(r"\s+(?:&|/|,)\s+(?=[A-Z])", _clean(title.split(" - ")[0])):
                name = _clean(name)
                if not name or SKIP.search(name):
                    continue
                prev = found.get(name, [0, scope])
                found[name] = [max(prev[0], have), "au" if "au" in (scope, prev[1]) else "world"]
        done.append("|".join(map(str, (scope, y, g))))
        time.sleep(1.05)
    print(f"followable: discogs searched {n} more ({len(done)} of {len(_discogs_plan())} done), {len(found)} names so far")
    return found


def build(root, out, artists, slug, sorter, deezer_lookup, heathen, history, deezer_budget=1000, discogs_budget=None):
    """Writes out/data/followable.json: [[name, slug, fans, source], ...] for followable acts with no dates right now."""
    root = Path(root)
    cp = root / "data" / "followable_cache.json"
    try:
        cache = json.loads(cp.read_text())
    except Exception:
        cache = {}
    dg = discogs_names(cache) if discogs_budget is None else discogs_names(cache, budget=discogs_budget)
    cand = {}   # slug -> [name, source]
    def add(n, src):
        n = sorter.tidy(_clean(n))
        if not n or len(n) > 60 or SKIP.search(n) or sorter.kind_of(n) == "event":
            return
        k = slug(n)
        if k and k not in cand:
            cand[k] = [n, src]
    for n in sorted(heathen, key=lambda x: -heathen[x]):
        add(n, "heathen")
    for n in history:
        add(n, "history")
    for n, (have, scope) in sorted(dg.items(), key=lambda kv: -kv[1][0]):
        add(n, "discogs_au" if scope == "au" else "discogs")
    # Deezer check (cached; new names are spread over builds)
    need = [v[0] for k, v in cand.items() if v[1] != "heathen" and k not in artists]
    dz = deezer_lookup([v[0] for v in cand.values() if v[1] == "heathen"] + need, root, limit=deezer_budget, after_cap=bool(os.environ.get("LL_CAPPED")) and not os.environ.get("LL_QUICK"))
    rows = []
    for k, (n, src) in cand.items():
        if k in artists and artists[k].get("shows"):
            continue     # already has a page with dates
        hit = dz.get(n)
        fans = (hit or {}).get("fans", 0) if hit else 0
        if src != "heathen":
            if n not in dz:
                continue                  # not checked yet: comes in on a later build
            if not hit or fans < FANS_MIN[src]:
                continue
        rows.append([n, k, fans, {"heathen": "H", "history": "L", "discogs": "D", "discogs_au": "A"}[src]])
    rows.sort(key=lambda r: -r[2])
    cp.write_text(json.dumps(cache, ensure_ascii=False, separators=(",", ":")))
    (Path(out) / "data").mkdir(parents=True, exist_ok=True)
    (Path(out) / "data" / "followable.json").write_text(json.dumps(rows, ensure_ascii=False, separators=(",", ":")))
    by = {}
    for r in rows:
        by[r[3]] = by.get(r[3], 0) + 1
    print(f"followable: {len(rows)} artists to follow without dates (Heathen {by.get('H', 0)}, past gigs and festivals {by.get('L', 0)}, "
          f"Discogs {by.get('D', 0) + by.get('A', 0)}); {sum(1 for v in cand.values() if v[0] not in dz)} names still to check on Deezer")
    return rows, dz


def deezer_albums(ids, root, budget=600, max_age_days=60):
    """Each artist's albums on Deezer (title, cover, year, type, Deezer link), for the no-dates artist pages.
    Cached in data/deezer_albums.json (kept between builds); new and stale ones are looked up a few hundred a build."""
    import datetime as dt
    import threading
    from concurrent.futures import ThreadPoolExecutor
    p = Path(root) / "data" / "deezer_albums.json"
    try:
        cache = json.loads(p.read_text())
    except Exception:
        cache = {}
    cut = (dt.date.today() - dt.timedelta(days=max_age_days)).isoformat()
    todo = [str(i) for i in ids if i and (str(i) not in cache or cache[str(i)].get("c", "") < cut)][:budget]
    gate, last, stop = threading.Lock(), [0.0], threading.Event()

    def one(i):
        if os.environ.get("NO_GEOCODE") and not os.environ.get("LL_CAPPED"):  # offline; past the 5-minute cap the caller passes a small budget instead
            return
        if stop.is_set():
            return
        with gate:   # ~8 requests a second, under Deezer's limit
            w = last[0] + 0.13 - time.time()
            if w > 0:
                time.sleep(w)
            last[0] = time.time()
        try:
            req = urllib.request.Request(f"https://api.deezer.com/artist/{i}/albums?limit=60", headers={"User-Agent": UA})
            body = json.loads(urllib.request.urlopen(req, timeout=15).read().decode())
            if "error" in body:
                time.sleep(5)
                return
            out, seen = [], set()
            for a in body.get("data", []):
                t = re.sub(r"\s*[\(\[](?:deluxe|remaster|expanded|anniversary|bonus|live|edition|version)[^\)\]]*[\)\]]", "", a.get("title", ""), flags=re.I).strip()
                k = t.lower()
                if not t or k in seen:
                    continue
                seen.add(k)
                out.append([t, a.get("cover_medium", ""), (a.get("release_date") or "")[:4], a.get("record_type", ""), a.get("link", "")])
            cache[i] = {"c": dt.date.today().isoformat(), "a": out}
        except Exception as ex:
            print("deezer albums: stopped", ex)
            stop.set()

    if todo:
        with ThreadPoolExecutor(6) as ex:
            list(ex.map(one, todo))
        p.write_text(json.dumps(cache, ensure_ascii=False, separators=(",", ":")))
        print(f"deezer albums: looked up {sum(1 for i in todo if i in cache)} of {len(todo)}")
    return cache


def deezer_related(ids, root, budget=600, max_age_days=60):
    """Each artist's related artists on Deezer (names, most similar first), for "you might like" ranking.
    Cached in data/deezer_related.json (kept between builds) and looked up a few hundred a build."""
    import datetime as dt
    import threading
    from concurrent.futures import ThreadPoolExecutor
    p = Path(root) / "data" / "deezer_related.json"
    try:
        cache = json.loads(p.read_text())
    except Exception:
        cache = {}
    cut = (dt.date.today() - dt.timedelta(days=max_age_days)).isoformat()
    todo = [str(i) for i in dict.fromkeys(ids) if i and (str(i) not in cache or cache[str(i)].get("c", "") < cut)][:budget]
    gate, last, stop = threading.Lock(), [0.0], threading.Event()

    def one(i):
        if os.environ.get("NO_GEOCODE") and not os.environ.get("LL_CAPPED"):  # offline; past the 5-minute cap the caller passes a small budget instead
            return
        if stop.is_set():
            return
        with gate:
            w = last[0] + 0.13 - time.time()
            if w > 0:
                time.sleep(w)
            last[0] = time.time()
        try:
            req = urllib.request.Request(f"https://api.deezer.com/artist/{i}/related?limit=25", headers={"User-Agent": UA})
            body = json.loads(urllib.request.urlopen(req, timeout=15).read().decode())
            if "error" in body:
                time.sleep(5)
                return
            cache[i] = {"c": dt.date.today().isoformat(), "r": [a.get("name", "") for a in body.get("data", []) if a.get("name")]}
        except Exception as ex:
            print("deezer related: stopped", ex)
            stop.set()

    if todo:
        with ThreadPoolExecutor(6) as ex:
            list(ex.map(one, todo))
        p.write_text(json.dumps(cache, ensure_ascii=False, separators=(",", ":")))
        print(f"deezer related: looked up {sum(1 for i in todo if i in cache)} of {len(todo)}")
    return cache


def mb_tags(names, root, budget=40, max_age_days=90, miss_retry_days=30, max_secs=90):
    """MusicBrainz tags for each artist (free, replaced Last.fm in Dec 2026 when Last.fm made API keys Pro-only).
    One search per artist; the search result already carries the artist's tags. MusicBrainz asks for no more than
    one request a second, and often answers "busy" (503), so a build looks up `budget` names, for `max_secs` at most,
    and the rest wait for later builds.
    Same shape as the old Last.fm cache ({name: {"c": date, "t": [[tag, count], ...]}}), kept in data/mb_tags.json
    between builds. Acts MusicBrainz doesn't know are tried again after `miss_retry_days`."""
    import datetime as dt
    p = Path(root) / "data" / "mb_tags.json"
    try:
        cache = json.loads(p.read_text())
    except Exception:
        cache = {}
    today = dt.date.today()
    cut = (today - dt.timedelta(days=max_age_days)).isoformat()
    miss_cut = (today - dt.timedelta(days=miss_retry_days)).isoformat()

    def stale(n):
        x = cache.get(n)
        if not x:
            return True
        return x.get("c", "") < (cut if x.get("t") else miss_cut)

    todo = [n for n in dict.fromkeys(names) if n and stale(n)][:budget]
    if not todo:
        return cache
    norm = lambda s: re.sub(r"[^a-z0-9]", "", re.sub(r"^the\s+", "", (s or "").lower()).replace("&", "and"))
    done = errors = found = 0
    began = time.time()
    for n in todo:
        t0 = time.time()
        if t0 - began > max_secs:
            break
        try:
            q = urllib.parse.urlencode({"query": f'artist:"{n}"', "fmt": "json", "limit": 5})
            req = urllib.request.Request("https://musicbrainz.org/ws/2/artist?" + q,
                                         headers={"User-Agent": "LiveLouder/1.0 (+https://livelouder.com.au; hello@livelouder.com.au)", "Accept": "application/json"})
            try:
                body = json.loads(urllib.request.urlopen(req, timeout=12).read())
            except urllib.error.HTTPError as ex:
                if ex.code != 503:   # 503 = "server busy": wait and try this name once more
                    raise
                time.sleep(2.5)
                body = json.loads(urllib.request.urlopen(req, timeout=12).read())
            hits = [h for h in body.get("artists", []) if norm(h.get("name")) == norm(n) and int(h.get("score", 0)) >= 90]
            # several acts can share a name: prefer the Australian one, then the one with the most tags
            hits.sort(key=lambda h: (h.get("country") != "AU", -sum(int(t.get("count", 0) or 0) for t in h.get("tags") or [])))
            tags = [[t.get("name", ""), int(t.get("count", 0) or 0)] for t in (hits[0].get("tags") or [])][:10] if hits else []
            tags.sort(key=lambda t: -t[1])
            cache[n] = {"c": today.isoformat(), "t": tags}
            done += 1
            found += bool(tags)
            errors = 0
        except Exception as ex:
            errors += 1
            if errors >= 5:   # 5 failures in a row = MusicBrainz down or refusing us: the rest wait for the next build
                print("musicbrainz tags: stopped", ex)
                break
        time.sleep(max(0, 1.1 - (time.time() - t0)))
    p.write_text(json.dumps(cache, ensure_ascii=False, separators=(",", ":")))
    print(f"musicbrainz tags: looked up {done} of {len(todo)}, {found} with tags")
    return cache


def lastfm_tags(names, root, budget=800, max_age_days=90):
    """Last.fm's top tags for each artist (used to work out a genre when the gig data has none).
    Needs LASTFM_API_KEY (Netlify). Cached in data/lastfm_tags.json (kept between builds), a few hundred a build."""
    import datetime as dt
    import threading
    from concurrent.futures import ThreadPoolExecutor
    key = re.sub(r"[^A-Za-z0-9]", "", os.environ.get("LASTFM_API_KEY", ""))
    p = Path(root) / "data" / "lastfm_tags.json"
    try:
        cache = json.loads(p.read_text())
    except Exception:
        cache = {}
    if not key:
        return cache
    cut = (dt.date.today() - dt.timedelta(days=max_age_days)).isoformat()
    todo = [n for n in dict.fromkeys(names) if n and (n not in cache or cache[n].get("c", "") < cut)][:budget]
    gate, last, stop = threading.Lock(), [0.0], threading.Event()

    def one(n):
        if stop.is_set():
            return
        with gate:   # Last.fm asks for no more than about 5 a second
            w = last[0] + 0.22 - time.time()
            if w > 0:
                time.sleep(w)
            last[0] = time.time()
        try:
            q = urllib.parse.urlencode({"method": "artist.gettoptags", "artist": n, "autocorrect": 1, "api_key": key, "format": "json"})
            body = json.loads(urllib.request.urlopen(urllib.request.Request("https://ws.audioscrobbler.com/2.0/?" + q, headers={"User-Agent": UA}), timeout=15).read().decode())
            tags = [[t.get("name", ""), int(t.get("count", 0) or 0)] for t in (body.get("toptags") or {}).get("tag", [])[:10]]
            cache[n] = {"c": dt.date.today().isoformat(), "t": tags}
        except Exception as ex:
            print("lastfm tags: stopped", ex)
            stop.set()

    if todo:
        with ThreadPoolExecutor(4) as ex:
            list(ex.map(one, todo))
        p.write_text(json.dumps(cache, ensure_ascii=False, separators=(",", ":")))
        print(f"lastfm tags: looked up {sum(1 for n in todo if n in cache)} of {len(todo)}")
    return cache
