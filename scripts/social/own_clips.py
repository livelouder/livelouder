"""Mick's own footage for the Reels, from the Google Drive folder "Live Louder clips"
(https://drive.google.com/drive/folders/14muiYqcSRMXuCx6qzh0NVG8a9VQ_AYnH):

    Records/  record shop, shed, unboxings, needle drops   -> used on record days
    Gigs/     gigs, crowds, venues, stages                  -> used on gig days
    (videos straight in the main folder are used on any day)

    python3 scripts/social/own_clips.py sync    # pick up new clips (run by the Social post workflow)

New videos are cut to an upright 1080x1920 clip of up to 20 seconds with no sound (phone audio at gigs is
someone else's music), uploaded to the repo's "own-footage" release, and listed in own_footage.json.
Videos deleted from Drive stop being used. Nothing is ever deleted from Drive.

Access, private (only this login can see the folder): the folder is shared as a Viewer with the service account
livelouder-reels@live-louder.iam.gserviceaccount.com. GitHub signs in as it without any key file (Workload
Identity Federation: the GCP_WIF_PROVIDER secret; the organisation blocks key files). A GOOGLE_SA_JSON key
secret would also work, if keys were ever allowed.
"""
import json
import os
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from datetime import date, datetime, timezone
from pathlib import Path

HERE = Path(__file__).parent
FOLDER = "14muiYqcSRMXuCx6qzh0NVG8a9VQ_AYnH"
SUBFOLDERS = {"Records": "vinyl", "Gigs": "gig"}
MANIFEST = HERE / "own_footage.json"
REPO = os.environ.get("GITHUB_REPOSITORY", "livelouder/livelouder")
DRIVE = "https://www.googleapis.com/drive/v3"


def token():
    # Normal route: GitHub signs in to Google as the livelouder-reels service account with no key file
    # (Workload Identity Federation, set up in the workflow), which hands us a read-only Drive token.
    if os.environ.get("DRIVE_TOKEN"):
        return os.environ["DRIVE_TOKEN"]
    sa = os.environ.get("GOOGLE_SA_JSON", "")
    if not sa:
        return None
    from google.oauth2 import service_account
    from google.auth.transport.requests import Request
    creds = service_account.Credentials.from_service_account_info(
        json.loads(sa), scopes=["https://www.googleapis.com/auth/drive.readonly"])
    creds.refresh(Request())
    return creds.token


def get(url, tok, timeout=60):
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {tok}"})
    return urllib.request.urlopen(req, timeout=timeout)


def children(folder, tok):
    out, page = [], None
    while True:
        q = {"q": f"'{folder}' in parents and trashed = false", "pageSize": 1000,
             "fields": "nextPageToken, files(id, name, mimeType, size, createdTime, videoMediaMetadata)",
             "supportsAllDrives": "true", "includeItemsFromAllDrives": "true"}
        if page:
            q["pageToken"] = page
        with get(f"{DRIVE}/files?{urllib.parse.urlencode(q)}", tok) as r:
            d = json.load(r)
        out += d.get("files", [])
        page = d.get("nextPageToken")
        if not page:
            return out


def drive_videos(tok):
    """[(file, mood)] for every video in the folder and its Records/Gigs subfolders (mood "any" in the main folder)."""
    vids = []
    for f in children(FOLDER, tok):
        if f["mimeType"] == "application/vnd.google-apps.folder":
            mood = SUBFOLDERS.get(f["name"].strip().title())
            if mood:
                vids += [(g, mood) for g in children(f["id"], tok) if g["mimeType"].startswith("video/")]
        elif f["mimeType"].startswith("video/"):
            vids.append((f, "any"))
    return vids


def prepare(src, dst):
    """Upright 1080x1920, up to 20 seconds from just after the start, no sound, small file."""
    vf = "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,fps=30"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", "0.5", "-i", str(src), "-t", "20", "-vf", vf, "-an",
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p",
                    "-movflags", "+faststart", str(dst)], check=True, timeout=600)


def sync():
    tok = token()
    if not tok:
        print("No Google sign-in for Drive yet: skipping Mick's clips")
        return
    try:
        lib = json.loads(MANIFEST.read_text())
    except Exception:
        lib = {}
    vids = drive_videos(tok)
    print(f"Drive: {len(vids)} video(s) in Live Louder clips")
    seen = set()
    work = Path("/tmp/own-clips")
    work.mkdir(exist_ok=True)
    new = []
    for f, mood in vids:
        seen.add(f["id"])
        if f["id"] in lib:
            lib[f["id"]]["mood"] = mood  # moved between Records/Gigs
            continue
        if int(f.get("size") or 0) > 2_000_000_000:
            print(f"  skipping {f['name']}: over 2 GB")
            continue
        try:
            raw = work / f"raw-{f['id']}"
            with get(f"{DRIVE}/files/{f['id']}?alt=media&supportsAllDrives=true", tok, timeout=900) as r, open(raw, "wb") as fh:
                while True:
                    chunk = r.read(1 << 20)
                    if not chunk:
                        break
                    fh.write(chunk)
            out = work / f"own-{f['id']}.mp4"
            prepare(raw, out)
            raw.unlink()
            new.append(out)
            lib[f["id"]] = {"name": f["name"], "mood": mood, "file": out.name, "added": date.today().isoformat(),
                            "url": f"https://github.com/{REPO}/releases/download/own-footage/{out.name}"}
            print(f"  added {f['name']} ({mood})")
        except Exception as e:
            print(f"  {f['name']} failed: {e}")
    gone = [k for k in lib if k not in seen]
    for k in gone:
        print(f"  {lib[k]['name']} is no longer in Drive: not using it")
        del lib[k]
    if new:
        subprocess.run("gh release view own-footage >/dev/null 2>&1 || gh release create own-footage "
                       "--title \"Mick's footage for the Reels\" --notes \"Copied from the Live Louder clips Drive folder by "
                       "scripts/social/own_clips.py.\"", shell=True, check=True)
        subprocess.run(["gh", "release", "upload", "own-footage", *map(str, new), "--clobber"], check=True)
    MANIFEST.write_text(json.dumps(lib, indent=1))
    print(f"{len(new)} new, {len(gone)} removed, {len(lib)} clips in use")


def pick(mood, day, k):
    """Up to k of Mick's clips for today: clips added in the last 3 days first, then the rest in rotation, so every
    clip gets used and comes round again. Returns entries from own_footage.json."""
    try:
        lib = list(json.loads(MANIFEST.read_text()).values())
    except Exception:
        return []
    fit = sorted([c for c in lib if c["mood"] in (mood, "any")], key=lambda c: c["file"])
    if not fit or k <= 0:
        return []
    fresh = [c for c in fit if (day - date.fromisoformat(c["added"])).days <= 3]
    rest = [c for c in fit if c not in fresh]
    start = (day.toordinal() * k) % len(rest) if rest else 0
    rot = rest[start:] + rest[:start]
    fresh.sort(key=lambda c: c["added"], reverse=True)
    return (fresh + rot)[:k]


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "sync":
        sync()
    else:
        sys.exit(__doc__)
