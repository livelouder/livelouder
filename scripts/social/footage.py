"""Moving background footage for the daily Reels, from Pexels (free stock video, commercial use allowed,
no credit needed: https://www.pexels.com/license/).

Needs the PEXELS_API_KEY GitHub secret (free key from https://www.pexels.com/api/). Without it, or if
Pexels can't be reached, get_clips() returns nothing and the Reel uses blurred photos as before.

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
API = "https://api.pexels.com/v1/videos/search"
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


def get_clips(mood, n, day, log=print):
    """Download n different portrait clips for today's Reel. Same day = same clips (so a retry matches).
    Returns a list of local file paths (may be shorter than n, or empty)."""
    if not KEY or n <= 0:
        return []
    rng = random.Random(f"{day.isoformat()}-{mood}")
    queries = QUERIES.get(mood, QUERIES["gig"])[:]
    rng.shuffle(queries)
    found, seen = [], set()
    for q in queries[:4]:
        try:
            vids = search(q)
        except Exception as e:
            log(f"Pexels search '{q}' failed: {e}")
            continue
        vids = [v for v in vids if v.get("id") not in seen and (v.get("duration") or 0) >= 4]
        rng.shuffle(vids)
        for v in vids[:3]:
            f = _best_file(v)
            if f:
                seen.add(v["id"])
                found.append((v["id"], f["link"]))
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
            log(f"Pexels download {vid} failed: {e}")
    log(f"Footage: {len(paths)} {mood} clip(s) from Pexels")
    return paths
