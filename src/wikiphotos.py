"""Free-licence artist photos from Wikidata and Wikimedia Commons, for acts with no photo of their own.

For each act with gigs but no photo, we look the name up on Wikidata and only accept an entry that is clearly a music
act: its Deezer artist ID matches ours, or it is a band/musician entry with a music ID (MusicBrainz, Discogs, Spotify,
Deezer, Apple Music) and the same name. If two music acts share the name we take the Australian one, otherwise none.
The photo is the entry's main image on Commons, used only under CC BY, CC BY-SA, CC0 or public domain, and always
shown with its credit (photographer, licence, link). Results are kept in data/wiki_photos.json between builds;
"no photo" answers are asked again after 60 days. Each build looks up at most `limit` new names.
"""
import datetime as dt
import html
import json
import re
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

UA = "LiveLouder/1.0 (https://livelouder.com.au; hello@livelouder.com.au)"
WD = "https://www.wikidata.org/w/api.php?format=json&"
CM = "https://commons.wikimedia.org/w/api.php?format=json&"
GROUPS = {"Q215380", "Q5741069", "Q2088357", "Q9212979", "Q56816954", "Q281643", "Q1975471", "Q105543609", "Q641066"}
MUSIC_IDS = ("P434", "P1953", "P1902", "P2722", "P2850", "P3192")   # MusicBrainz, Discogs, Spotify, Deezer, Apple Music, Last.fm
OK_LICENCE = re.compile(r"^(CC BY(-SA)? [\d.]+|CC0|Public domain|PD\b)", re.I)
AUSTRALIA = "Q408"


def _get(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.loads(r.read())


def _norm(s):
    s = html.unescape(str(s or "")).lower().replace("&", "and")
    s = re.sub(r"^the\s+", "", s)
    return re.sub(r"[^a-z0-9]", "", s)


def _vals(claims, p):
    out = []
    for c in claims.get(p, []):
        v = (c.get("mainsnak") or {}).get("datavalue", {}).get("value")
        out.append(v.get("id") if isinstance(v, dict) else v)
    return [x for x in out if x]


def _strip(h):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", h or ""))).strip()


def lookup(name, deezer_id=None):
    """The best Commons photo for this act, or None."""
    s = _get(WD + "action=wbsearchentities&language=en&type=item&limit=7&search=" + urllib.parse.quote(name))
    ids = [x["id"] for x in s.get("search", [])]
    if not ids:
        return None
    ents = _get(WD + "action=wbgetentities&props=claims|labels|aliases&languages=en&ids=" + "|".join(ids)).get("entities", {})
    want, cands = _norm(name), []
    for qid in ids:
        e = ents.get(qid) or {}
        cl = e.get("claims") or {}
        names = [((e.get("labels") or {}).get("en") or {}).get("value", "")] + [a.get("value", "") for a in (e.get("aliases") or {}).get("en", [])]
        img = _vals(cl, "P18")
        if deezer_id and str(deezer_id) in [str(x) for x in _vals(cl, "P2722")]:
            return _photo(img[0]) if img else None   # exact match on our Deezer ID: this is them, photo or not
        if want not in {_norm(n) for n in names if n}:
            continue
        is_act = bool(set(_vals(cl, "P31")) & GROUPS) or any(cl.get(p) for p in MUSIC_IDS)
        if not is_act:
            continue
        cands.append({"img": img, "au": AUSTRALIA in (_vals(cl, "P495") + _vals(cl, "P27") + _vals(cl, "P740"))})
    if len(cands) > 1:
        cands = [c for c in cands if c["au"]]
    if len(cands) != 1 or not cands[0]["img"]:
        return None
    return _photo(cands[0]["img"][0])


def _photo(filename):
    q = CM + "action=query&prop=imageinfo&iiprop=url|extmetadata|size&iiurlwidth=1000&iiextmetadatafilter=LicenseShortName|Artist|LicenseUrl&titles=" \
        + urllib.parse.quote("File:" + filename)
    pages = (_get(q).get("query") or {}).get("pages") or {}
    for p in pages.values():
        ii = (p.get("imageinfo") or [{}])[0]
        m = ii.get("extmetadata") or {}
        lic = (m.get("LicenseShortName") or {}).get("value", "")
        if not ii.get("thumburl") or not OK_LICENCE.match(lic) or re.search(r"\b(NC|ND)\b", lic):
            return None
        if (ii.get("width") or 0) < 300 or (ii.get("height") or 0) < 250:
            return None
        by = _strip((m.get("Artist") or {}).get("value", ""))[:80] or "Unknown photographer"
        return {"img": ii["thumburl"].split("?")[0], "by": by, "lic": lic, "lurl": (m.get("LicenseUrl") or {}).get("value", ""),
                "page": ii.get("descriptionurl", ""), "w": ii.get("width"), "h": ii.get("height")}
    return None


def fetch(acts, path, today, limit=250, offline=False):
    """acts: [(slug, name, deezer_id)] most important first. Returns {slug: photo} for every act we have a photo for."""
    try:
        cache = json.loads(path.read_text())
    except Exception:
        cache = {}
    again = (dt.date.fromisoformat(today) - dt.timedelta(days=60)).isoformat()
    todo = [a for a in acts if a[0] not in cache or (not cache[a[0]].get("img") and cache[a[0]].get("checked", "") < again)][:limit]
    if todo and not offline:
        def one(a):
            try:
                return a[0], lookup(a[1], a[2]) or {}
            except Exception:
                return a[0], None
        with ThreadPoolExecutor(4) as ex:
            res = list(ex.map(one, todo))
        found = 0
        for sl, ph in res:
            if ph is None:
                continue   # lookup failed (network); try again next build
            cache[sl] = dict(ph, checked=today)
            found += bool(ph.get("img"))
        path.write_text(json.dumps(cache, separators=(",", ":"), ensure_ascii=False))
        print(f"wiki photos: looked up {len(todo)}, found {found}")
    return {k: v for k, v in cache.items() if v.get("img")}
