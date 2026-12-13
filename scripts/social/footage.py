"""Moving background footage for the daily Reels: free stock video from Pixabay (https://pixabay.com/service/license-summary/)
or Pexels (https://www.pexels.com/license/). Both allow commercial use with no credit needed.

Needs the PIXABAY_API_KEY GitHub secret (free, instant: log in at pixabay.com, the key is on
https://pixabay.com/api/docs/). PEXELS_API_KEY works too (Pexels paused new keys in Dec 2026).
Without a key, or if the service can't be reached, get_clips() returns nothing and the Reel uses
blurred photos as before.

Only generic scenes: crowds, stages, lights, turntables. Never a real artist's footage (that's
someone else's copyright), and never AI video of real people.
"""
import json
import os
import random
import urllib.parse
import urllib.request
from pathlib import Path

KEY = os.environ.get("PEXELS_API_KEY", "")
PIXABAY_KEY = os.environ.get("PIXABAY_API_KEY", "")
API = "https://api.pexels.com/v1/videos/search"
PIXABAY_API = "https://pixabay.com/api/videos/"
CACHE = Path("/tmp/livelouder-footage")

# What to search for. "gig" days (tours, on-sales, this weekend) get live-music footage,
# "vinyl" days (new on vinyl, most wanted, turning 30, this or that) get records and turntables.
QUERIES = {
    "gig": ["concert crowd", "concert stage lights", "rock band live", "crowd hands up concert", "festival crowd night",
            "guitarist on stage", "drummer live concert", "live music pub", "mosh pit", "concert confetti"],
    "vinyl": ["vinyl record player", "turntable needle", "vinyl record spinning", "record store vinyl",
              "vinyl records collection", "dj turntable vinyl", "putting on a record"],
}


def _get(url, headers=None, timeout=30):
    req = urllib.request.Request(url, headers=dict({"User-Agent": "LiveLouder/1.0 +https://livelouder.com.au"}, **(headers or {})))
    return urllib.request.urlopen(req, timeout=timeout)


def _best_file(video):
    """The portrait MP4 closest to 1080x1920 without being bigger than it (smaller download, same quality)."""
    files = [f for f in video.get("video_files", []) if f.get("file_type") == "video/mp4"
             and (f.get("height") or 0) > (f.get("width") or 0) and (f.get("width") or 0) >= 540]
    if not files:
        return None
    fits = [f for f in files if f["height"] <= 1920]
    return max(fits, key=lambda f: f["height"]) if fits else min(files, key=lambda f: f["height"])


def search(query, per_page=20):
    url = f"{API}?{urllib.parse.urlencode({'query': query, 'orientation': 'portrait', 'per_page': per_page, 'size': 'medium'})}"
    with _get(url, {"Authorization": KEY}) as r:
        return json.load(r).get("videos", [])


def search_pixabay(query, per_page=30, music_only=True):
    """Pixabay videos in the Music category only (without it, "vinyl" turned up a record on a lawn).
    Returned as (id, url, duration). Prefers portrait clips; landscape ones get centre-cropped to 9:16,
    so take the biggest size for those."""
    url = f"{PIXABAY_API}?{urllib.parse.urlencode({'key': PIXABAY_KEY, 'q': query, 'video_type': 'film', **({'category': 'music'} if music_only else {}), 'per_page': per_page, 'safesearch': 'true'})}"
    with _get(url) as r:
        hits = json.load(r).get("hits", [])
    out = []
    for h in hits:
        vs = h.get("videos") or {}
        sizes = [v for v in (vs.get(k) or {} for k in ("large", "medium")) if v.get("url")]
        if not sizes:
            continue
        portrait = [v for v in sizes if (v.get("height") or 0) > (v.get("width") or 0)]
        pick = (portrait or sizes)[0]
        out.append({"id": f"pb{h['id']}", "link": pick["url"], "duration": h.get("duration") or 0,
                    "portrait": bool(portrait), "size": pick.get("size") or 0})
    out.sort(key=lambda v: not v["portrait"])  # portrait first
    if music_only and len(out) < 3:  # too few in the Music category: search everything
        return search_pixabay(query, per_page, music_only=False)
    return out


def ai_clips(mood, day, k, log=print):
    """Up to k of our own AI-made clips (ai_media.py, kept as files on the repo's "ai-footage" release) for this mood."""
    try:
        lib = [c for c in json.loads((Path(__file__).parent / "ai_footage.json").read_text()) if c.get("mood") == mood]
    except Exception:
        return []
    rng = random.Random(f"ai-{day.isoformat()}-{mood}")
    rng.shuffle(lib)
    CACHE.mkdir(parents=True, exist_ok=True)
    out = []
    for c in lib[:k]:
        p = CACHE / c["file"]
        try:
            if not p.exists() or p.stat().st_size < 10000:
                with _get(c["url"], timeout=120) as r:
                    p.write_bytes(r.read())
            out.append(str(p))
        except Exception as e:
            log(f"AI clip {c['name']} failed: {e}")
    if out:
        log(f"Footage: {len(out)} AI clip(s)")
    return out


def own_clips(mood, day, k, log=print):
    """Up to k of Mick's own clips (from the Live Louder clips Drive folder, see own_clips.py)."""
    try:
        from own_clips import pick
        chosen = pick(mood, day, k)
    except Exception as e:
        log(f"Mick's clips: {e}")
        return []
    CACHE.mkdir(parents=True, exist_ok=True)
    out = []
    for c in chosen:
        p = CACHE / c["file"]
        try:
            if not p.exists() or p.stat().st_size < 10000:
                with _get(c["url"], timeout=180) as r:
                    p.write_bytes(r.read())
            out.append(str(p))
        except Exception as e:
            log(f"Mick's clip {c['name']} failed: {e}")
    if out:
        log(f"Footage: {len(out)} of Mick's own clip(s)")
    return out


def get_clips(mood, n, day, log=print, ai_max=2):
    """Mick's own clips first (the real thing: they go on the opening and the end card), then AI clips,
    then stock footage for the rest."""
    own = own_clips(mood, day, min(3, n), log)
    mine = ai_clips(mood, day, max(0, min(ai_max, n - len(own))), log)
    return own + mine + get_stock_clips(mood, n - len(own) - len(mine), day, log)


def get_stock_clips(mood, n, day, log=print):
    """Download n different portrait clips for today's Reel. Same day = same clips (so a retry matches).
    Returns a list of local file paths (may be shorter than n, or empty)."""
    if not (KEY or PIXABAY_KEY) or n <= 0:
        return []
    rng = random.Random(f"{day.isoformat()}-{mood}")
    queries = QUERIES.get(mood, QUERIES["gig"])[:]
    rng.shuffle(queries)
    found, seen = [], set()
    for q in queries[:4]:
        try:
            if PIXABAY_KEY:
                vids = [v for v in search_pixabay(q) if v["duration"] >= 4 and v["size"] < 40 * 1024 * 1024]
                top = vids[:12]  # portrait ones first, then the rest
                rng.shuffle(top)
                cands = [(v["id"], v["link"]) for v in top]
            else:
                vids = [v for v in search(q) if (v.get("duration") or 0) >= 4]
                rng.shuffle(vids)
                cands = [(v["id"], f["link"]) for v in vids for f in [_best_file(v)] if f]
        except Exception as e:
            log(f"Footage search '{q}' failed: {e}")
            continue
        for vid, link in [c for c in cands if c[0] not in seen][:3]:
            seen.add(vid)
            found.append((vid, link))
        if len(found) >= n * 2:
            break
    rng.shuffle(found)
    CACHE.mkdir(parents=True, exist_ok=True)
    paths = []
    for vid, link in found:
        if len(paths) >= n:
            break
        p = CACHE / f"{vid}.mp4"
        try:
            if not p.exists() or p.stat().st_size < 10000:
                with _get(link, timeout=120) as r:
                    data = r.read()
                if len(data) > 40 * 1024 * 1024:  # skip huge files
                    continue
                p.write_bytes(data)
            paths.append(str(p))
        except Exception as e:
            log(f"Footage download {vid} failed: {e}")
    log(f"Footage: {len(paths)} {mood} clip(s) from {'Pixabay' if PIXABAY_KEY else 'Pexels'}")
    return paths
