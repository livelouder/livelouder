"""Post today's Live Louder social post straight to Instagram and Facebook (no Make.com).

The 7am build makes the post: https://livelouder.com.au/social/today.json (images + caption).
This runs from .github/workflows/social-post.yml every evening.

Needs one GitHub secret: META_PAGE_TOKEN, a long-lived Page access token for the
Live Louder Facebook Page, made with the "Live Louder Publisher" Meta app.
The Page ID and the linked Instagram account are looked up from the token.

    python3 scripts/social/post.py            # post (skips anything already posted today)
    python3 scripts/social/post.py --check    # check the token and today's post, post nothing

Each post also goes up as an Instagram and Facebook Story: the Reel (with a "full list is on Live Louder,
link in bio" end card), or the first slide on carousel days. A Story that fails doesn't fail the run.

Instagram and Facebook are posted separately: if one fails the other still goes out.
The script exits with an error if either failed, so GitHub emails Mick, and the later
scheduled run tries again (anything already posted is skipped, so nothing doubles up).
"""
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

SITE = "https://livelouder.com.au"
VERSION = os.environ.get("META_GRAPH_VERSION", "v23.0")
TOKEN = os.environ.get("META_PAGE_TOKEN", "")
# Meta's "slow down" error codes: worth waiting and trying again later, not a real failure
RATE_LIMIT_CODES = {4, 17, 32, 613, 80001, 80002}


class GraphError(Exception):
    def __init__(self, path, err):
        self.code = err.get("code")
        self.sub = err.get("error_subcode")
        msg = err.get("error_user_msg") or err.get("message") or json.dumps(err)[:300]
        super().__init__(f"{path}: {msg} (code {self.code}{'/' + str(self.sub) if self.sub else ''})")

    @property
    def rate_limited(self):
        return self.code in RATE_LIMIT_CODES


def graph(path, params=None, method="POST"):
    params = dict(params or {}, access_token=TOKEN)
    url = f"https://graph.facebook.com/{VERSION}/{path}"
    data = urllib.parse.urlencode(params).encode()
    if method == "GET":
        req = urllib.request.Request(f"{url}?{data.decode()}")
    else:
        req = urllib.request.Request(url, data=data, method=method)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            body = json.load(r)
    except urllib.error.HTTPError as e:
        try:
            body = json.load(e)
        except Exception:
            raise GraphError(path, {"message": f"HTTP {e.code}"})
    if isinstance(body, dict) and body.get("error"):
        raise GraphError(path, body["error"])
    return body


def upload_video(url, path):
    """Send the video file straight to Meta's upload server (no need to host it anywhere)."""
    data = Path(path).read_bytes()
    req = urllib.request.Request(url, data=data, method="POST", headers={
        "Authorization": f"OAuth {TOKEN}", "offset": "0", "file_size": str(len(data)),
        "Content-Type": "application/octet-stream"})
    try:
        with urllib.request.urlopen(req, timeout=300) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"video upload failed: HTTP {e.code} {e.read()[:300]!r}")


def wait_ready(container_id, label, limit=360):
    """Wait for Instagram to finish processing an upload: check every 5-30s for up to ~6 minutes
    (10 for a video). Make checked over and over without a pause, which hit Meta's request limit."""
    delay, waited = 5, 0
    while waited < limit:
        s = graph(container_id, {"fields": "status_code,status"}, "GET")
        code = s.get("status_code")
        if code in ("FINISHED", "PUBLISHED"):
            return
        if code in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"Instagram couldn't process {label}: {s.get('status') or code}")
        time.sleep(delay)
        waited += delay
        delay = min(delay * 2, 30)
    raise RuntimeError(f"Instagram was still processing {label} after {limit // 60} minutes")


def same_post(text, caption, when=None):
    """True if a recent post (last 24 hours) has exactly today's caption.
    (Posts of the same kind start with the same words, so the whole caption is compared.)"""
    if when:
        try:
            posted = datetime.strptime(when, "%Y-%m-%dT%H:%M:%S%z")
            if (datetime.now(posted.tzinfo) - posted).total_seconds() > 24 * 3600:
                return False
        except ValueError:
            pass
    norm = lambda s: " ".join((s or "").split())
    return norm(text) == norm(caption)


def posted_this_evening(items, key):
    """Posts made since 5pm Sydney today. The daily post goes out at 6:30pm (retry 8:30pm), so one of these means
    today's post is already up. Needed because Reels don't always come back with their caption exactly as sent
    (13 Dec 2026: the 8:30pm run didn't recognise the 6:30pm Reel by its caption and posted it again)."""
    return [m for m in items if _posted_since(m.get(key), story_cutoff())]


def ig_landed(ig, wait=20):
    """Anything on the Instagram account since 5pm today (after a short wait, as Instagram can be slow to list it)."""
    time.sleep(wait)
    try:
        recent = graph(f"{ig}/media", {"fields": "id,timestamp", "limit": "5"}, "GET").get("data", [])
    except GraphError:
        return None
    return next(iter(posted_this_evening(recent, "timestamp")), None)


def ig_publish(ig, creation):
    """Publish, but check first whether it went up anyway when Instagram says no. On 19 and 20 Dec 2026 Instagram
    answered the publish with its "we restrict certain activity" error (2207051) yet the carousel appeared.
    Treating that as a failure risks posting the same thing twice, so an error with the post up counts as posted."""
    try:
        return graph(f"{ig}/media_publish", {"creation_id": creation})["id"], ""
    except GraphError as e:
        hit = ig_landed(ig)
        if hit:
            print(f"Instagram said '{e}', but the post is up ({hit.get('id')}), so it counts as posted")
            return hit.get("id"), " - Instagram reported an error but the post went up"
        raise


def post_instagram(ig, post, check, reel_path=None):
    recent = graph(f"{ig}/media", {"fields": "id,caption,timestamp,media_type", "limit": "5"}, "GET").get("data", [])
    hits = [m for m in recent if same_post(m.get("caption"), post["caption"], m.get("timestamp"))] or posted_this_evening(recent, "timestamp")
    if hits:
        print(f"Instagram: today's post is already up: {hits[0].get('id')} at {hits[0].get('timestamp')}")
        return "Instagram: already posted today, skipped"
    images = post["images"][:10]
    if check:
        if reel_path:
            return "Instagram: ready to post a Reel"
        return f"Instagram: ready to post {len(images)} image(s)"
    if reel_path:
        try:
            return post_instagram_reel(ig, post, reel_path)
        except Exception as e:
            hit = ig_landed(ig)
            if hit:  # the Reel went up even though something errored: never add a carousel on top
                return f"Instagram: Reel is up ({hit.get('id')}) despite an error: {e}"
            print(f"Instagram: Reel didn't go through ({e}); posting the carousel instead")
    if len(images) == 1:
        creation = graph(f"{ig}/media", {"image_url": images[0], "caption": post["caption"]})["id"]
    else:
        kids = []
        for i, url in enumerate(images, 1):
            kid = graph(f"{ig}/media", {"image_url": url, "is_carousel_item": "true"})["id"]
            wait_ready(kid, f"image {i}")
            kids.append(kid)
        creation = graph(f"{ig}/media", {"media_type": "CAROUSEL", "children": ",".join(kids),
                                         "caption": post["caption"]})["id"]
    wait_ready(creation, "the post")
    pid, note = ig_publish(ig, creation)
    return f"Instagram: posted ({pid}){note}"


# Instagram's own music for the Reel (Instagram Audio API, June 2026): real tracks from Instagram's library
# instead of our backing track, which also links the Reel to that sound's page like a Reel made in the app.
# Searched by mood; with no luck, Instagram's trending music. Only audio Instagram clears for apps comes back.
AUDIO_SEARCH = {
    "gig": ["rock", "indie rock", "garage rock", "punk rock", "alternative rock", "upbeat guitar", "live rock"],
    "vinyl": ["indie", "retro rock", "soul", "vintage", "lo-fi guitar", "classic rock", "indie rock"],
}


# Off: checked 13 Dec 2026, the music Instagram offers business accounts through the API is generic stock music
# (searching "rock" gave a jazz Christmas carol, bossa nova and toy piano), worse than our AI backing tracks.
# Switch on if that changes; check runs still test the search.
USE_INSTAGRAM_MUSIC = False


def pick_audio(ig, post, min_ms):
    """Today's Instagram track: (audio_id, "Title - Artist") or (None, reason). Same track all day, so a retry matches."""
    mood = (post.get("reel") or {}).get("footage", "gig")
    queries = AUDIO_SEARCH.get(mood, AUDIO_SEARCH["gig"])
    day = date.fromisoformat(post["date"]).toordinal()
    tries = [queries[day % len(queries)], queries[(day + 3) % len(queries)], queries[(day + 5) % len(queries)]]
    last = "no tracks found"
    for q in tries:
        params = {"audio_type": "music", "user_id": ig}
        if q:
            params["search_query"] = q
        try:
            raw = graph("ig_audio", params, "GET")
            tracks = raw.get("audio") or raw.get("data") or []  # Instagram sends "audio" (the docs say "data")
        except GraphError as e:
            return None, f"Instagram audio search not available ({e})"
        tracks = [t for t in tracks if t.get("audio_id") and (t.get("duration_in_ms") or 0) >= min_ms]
        if tracks:
            t = tracks[day % min(len(tracks), 8)]  # one of the top few, varied by day
            name = " - ".join(x for x in (t.get("title"), t.get("display_artist")) if x)
            return t["audio_id"], f"{name} ({'search: ' + q if q else 'trending'})"
        last = f"no tracks for '{q or 'trending'}'"
    return None, last


def reel_length_ms(path):
    try:
        import subprocess
        out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                             capture_output=True, text=True, timeout=30).stdout
        return int(float(out.strip()) * 1000)
    except Exception:
        return 15000


def post_instagram_reel(ig, post, reel_path):
    base = {"media_type": "REELS", "upload_type": "resumable", "caption": post["caption"],
            "share_to_feed": "true", "thumb_offset": "0"}
    audio_id, audio_note = pick_audio(ig, post, reel_length_ms(reel_path)) if USE_INSTAGRAM_MUSIC else (None, "off for now: our AI backing track")
    print(f"Instagram music: {audio_note}")
    attempts = []
    if audio_id:  # Instagram's track at full volume, our backing track muted
        attempts.append(dict(base, audio_configuration=json.dumps({"audio_id": audio_id, "audio_volume": 100, "video_volume": 0})))
    attempts.append(base)  # fallback: the Reel with its own backing track
    for i, params in enumerate(attempts):
        try:
            c = None
            for go in range(3):  # Instagram's upload server sometimes refuses a good video once ("ProcessingFailedError",
                try:             # 24 Dec 2026: Facebook took the same file): try a fresh upload twice more first
                    c = graph(f"{ig}/media", params)
                    upload_video(c["uri"], reel_path)
                    break
                except RuntimeError as e:
                    if go == 2:
                        raise
                    print(f"Instagram: Reel upload refused ({e}); trying a fresh upload in {30 * (go + 1)}s")
                    time.sleep(30 * (go + 1))
            wait_ready(c["id"], "the Reel", limit=600)
            pid, note = ig_publish(ig, c["id"])
            music = f", music: {audio_note}" if "audio_configuration" in params else ", with its own backing track"
            return f"Instagram: posted Reel ({pid}{music}){note}"
        except Exception as e:
            if i == len(attempts) - 1:
                raise
            print(f"Instagram: Reel with Instagram music didn't go through ({e}); trying with its own backing track")


def post_facebook(page, post, check, reel_path=None):
    msg = post.get("fb_message") or post["caption"]
    recent = graph(f"{page}/posts", {"fields": "id,message,created_time", "limit": "5"}, "GET").get("data", [])
    try:  # Reels don't always show in /posts
        recent += [{"id": v.get("id"), "message": v.get("description"), "created_time": v.get("created_time") or v.get("updated_time")}
                   for v in graph(f"{page}/video_reels", {"fields": "id,description,created_time,updated_time", "limit": "5"}, "GET").get("data", [])]
    except GraphError:
        pass
    if any(same_post(p.get("message"), msg, p.get("created_time")) for p in recent) or posted_this_evening(recent, "created_time"):
        return "Facebook: already posted today, skipped"
    images = post["images"][:10]
    if check:
        return f"Facebook: ready to post " + ("a Reel" if reel_path else f"{len(images)} image(s)")
    if reel_path:
        try:
            start = graph(f"{page}/video_reels", {"upload_phase": "start"})
            upload_video(start.get("upload_url") or f"https://rupload.facebook.com/video-upload/{VERSION}/{start['video_id']}", reel_path)
            graph(f"{page}/video_reels", {"upload_phase": "finish", "video_id": start["video_id"],
                                          "video_state": "PUBLISHED", "description": msg})
            return f"Facebook: posted Reel ({start['video_id']})"
        except Exception as e:
            print(f"Facebook: Reel didn't go through ({e}); posting the photos instead")
    if len(images) == 1:
        r = graph(f"{page}/photos", {"url": images[0], "message": msg})
        return f"Facebook: posted ({r.get('post_id') or r.get('id')})"
    params = {"message": msg}
    for i, url in enumerate(images):
        pid = graph(f"{page}/photos", {"url": url, "published": "false"})["id"]
        params[f"attached_media[{i}]"] = json.dumps({"media_fbid": pid})
    r = graph(f"{page}/feed", params)
    return f"Facebook: posted ({r['id']})"


def _posted_since(when, cutoff):
    """True if a Graph timestamp (ISO string or unix seconds) is at or after cutoff (an aware datetime)."""
    if not when:
        return False
    try:
        t = datetime.fromtimestamp(int(when), cutoff.tzinfo) if str(when).isdigit() else datetime.strptime(when, "%Y-%m-%dT%H:%M:%S%z")
    except (ValueError, TypeError):
        return False
    return t >= cutoff


def story_cutoff():
    """Stories made by this job count from 5pm Sydney today (the runs are 6:30pm and 8:30pm), so the retry
    doesn't double up, and a Story Mick posts by hand earlier in the day doesn't stop the evening one."""
    now = datetime.now(ZoneInfo("Australia/Sydney"))
    return now.replace(hour=17, minute=0, second=0, microsecond=0)


def post_instagram_story(ig, check, story_path=None, image_url=None):
    """Today's Reel (or, on carousel days, the first slide) as an Instagram Story."""
    recent = graph(f"{ig}/stories", {"fields": "id,timestamp", "limit": "10"}, "GET").get("data", [])
    if any(_posted_since(s.get("timestamp"), story_cutoff()) for s in recent):
        return "Instagram Story: already posted today, skipped"
    if check:
        return "Instagram Story: ready to post " + ("the Reel" if story_path else "the first slide")
    if story_path:
        c = graph(f"{ig}/media", {"media_type": "STORIES", "upload_type": "resumable"})
        upload_video(c["uri"], story_path)
        wait_ready(c["id"], "the Story", limit=600)
    else:
        c = graph(f"{ig}/media", {"media_type": "STORIES", "image_url": image_url})
        wait_ready(c["id"], "the Story")
    pub = graph(f"{ig}/media_publish", {"creation_id": c["id"]})
    return f"Instagram Story: posted ({pub['id']})"


def post_facebook_story(page, check, story_path=None, image_url=None):
    """Today's Reel (or, on carousel days, the first slide) as a Facebook Page Story."""
    try:
        recent = graph(f"{page}/stories", {"limit": "10"}, "GET").get("data", [])
    except GraphError:
        recent = []
    if any(_posted_since(s.get("creation_time"), story_cutoff()) for s in recent):
        return "Facebook Story: already posted today, skipped"
    if check:
        return "Facebook Story: ready to post " + ("the Reel" if story_path else "the first slide")
    if story_path:
        start = graph(f"{page}/video_stories", {"upload_phase": "start"})
        upload_video(start.get("upload_url") or f"https://rupload.facebook.com/video-upload/{VERSION}/{start['video_id']}", story_path)
        r = graph(f"{page}/video_stories", {"upload_phase": "finish", "video_id": start["video_id"]})
    else:
        pid = graph(f"{page}/photos", {"url": image_url, "published": "false"})["id"]
        r = graph(f"{page}/photo_stories", {"photo_id": pid})
    return f"Facebook Story: posted ({r.get('post_id') or r.get('id') or 'ok'})"


def make_story_video(post, reel_path, today):
    """The Story is the Reel with a different last card ("The full list is on Live Louder / Tap @livelouderau →
    link in bio"), since Stories made through the API can't have a link sticker. Falls back to the Reel itself."""
    story_cta = (post.get("reel") or {}).get("story_cta")
    if not story_cta:
        return reel_path
    try:
        from reel import make_reel
        path = "/tmp/livelouder-story.mp4"
        make_reel(dict(post["reel"], cta=story_cta), path, date.fromisoformat(today))
        return path
    except Exception as e:
        print(f"Couldn't make the Story version ({e}); using the Reel as the Story")
        return reel_path


PAUSE_FILE = Path(__file__).parent / "ig_pause.json"


def instagram_paused():
    """Until when Instagram posting is paused (an aware datetime), or None. Set after Instagram restricts the account
    (error 2207051): trying again and again while restricted can make it last longer, so the runs leave Instagram
    alone until 5pm the next day, then try once."""
    try:
        until = datetime.fromisoformat(json.loads(PAUSE_FILE.read_text())["until"])
        return until if datetime.now(until.tzinfo) < until else None
    except Exception:
        return None


def pause_instagram():
    now = datetime.now(ZoneInfo("Australia/Sydney"))
    until = (now + timedelta(days=1)).replace(hour=17, minute=0, second=0, microsecond=0)
    Path("/tmp/ig_pause.json").write_text(json.dumps({"until": until.isoformat(), "reason": "Instagram restricted posting (2207051)",
                                                       "set": now.isoformat(timespec="minutes")}))
    return until


def main():
    check = "--check" in sys.argv
    if not TOKEN:
        sys.exit("META_PAGE_TOKEN isn't set (add it under the repo's Settings > Secrets and variables > Actions)")

    me = graph("me", {"fields": "id,name,instagram_business_account{id,username}"}, "GET")
    page = me["id"]
    ig = (me.get("instagram_business_account") or {}).get("id")
    print(f"Page: {me.get('name')} ({page}); Instagram: "
          f"@{(me.get('instagram_business_account') or {}).get('username', 'not linked')}")

    with urllib.request.urlopen(f"{SITE}/social/today.json?v={int(time.time())}", timeout=60) as r:
        post = json.load(r)
    today = datetime.now(ZoneInfo("Australia/Sydney")).date().isoformat()
    if post.get("date") != today:
        print(f"today.json is for {post.get('date')}, not {today}: nothing to post")
        return
    print(f"Today's post ({post.get('kind', 'post')}): {len(post['images'])} image(s)")

    # A one-off change for today (scripts/social/override.json), e.g. turning the day's carousel into a Reel
    try:
        ov = json.loads((Path(__file__).parent / "override.json").read_text()).get(today)
    except Exception:
        ov = None
    if ov and ov.get("reel"):
        sys.path.insert(0, str(Path(__file__).parent))
        from reel import deezer_cover
        rl = json.loads(json.dumps(ov["reel"]))
        for sc in rl["scenes"]:
            if sc.get("deezer") and not sc.get("photo"):
                sc["photo"] = deezer_cover(*sc["deezer"])
        rl["scenes"] = [sc for sc in rl["scenes"] if sc.get("photo")]
        rl["hook"].setdefault("photos", [sc["photo"] for sc in rl["scenes"]][:4])
        post["format"], post["reel"] = "reel", rl
        print(f"Today's override: {ov.get('note', '')} ({len(rl['scenes'])} pictures found)")

    # Photo-led days go out as a Reel; if the video can't be made, post the carousel instead
    reel_path = None
    if post.get("format") == "reel" and post.get("reel"):
        try:
            sys.path.insert(0, str(Path(__file__).parent))
            from reel import make_reel, resolve_pictures
            n = resolve_pictures(post["reel"])
            print(f"Reel pictures: {n} found")
            if n < post["reel"].get("min", 3):
                raise RuntimeError(f"only {n} pictures found")
            reel_path = "/tmp/livelouder-reel.mp4"
            secs = make_reel(post["reel"], reel_path, date.fromisoformat(today))
            print(f"Made the Reel ({secs:.0f}s)")
        except Exception as e:
            reel_path = None
            print(f"Couldn't make the Reel ({e}); posting the carousel instead")

    # A check on a carousel day still makes a Reel to look at (the sample one), so there's always a video to check
    if check and not reel_path:
        try:
            sys.path.insert(0, str(Path(__file__).parent))
            from reel import make_reel, sample_storyboard
            make_reel(sample_storyboard(), "/tmp/livelouder-reel.mp4", date.fromisoformat(today))
            print("Carousel day: made the sample Reel instead, to check")
        except Exception as e:
            print(f"Couldn't make a sample Reel ({e})")

    results, failed, slowed = [], False, False
    paused = instagram_paused()
    if paused and ig:
        results.append(f"Instagram: paused until {paused:%a %d %b %I:%M%p} after Instagram restricted the account; Facebook carries on")
        ig = None
    # (Instagram music is off, so check runs no longer test its search: fewer calls to Instagram, Dec 2026)
    jobs = [("Instagram", lambda: post_instagram(ig, post, check, reel_path) if ig else ("" if paused else "Instagram: no account linked to the Page")),
            ("Facebook", lambda: post_facebook(page, post, check, reel_path))]
    for name, job in jobs:
        try:
            r = job()
            if r:
                results.append(r)
        except GraphError as e:
            failed = True
            slowed |= e.rate_limited
            note = ""
            if e.sub == 2207051:
                until = pause_instagram() if not check else None
                failed = False if until else failed  # handled: no error email, Instagram just waits
                note = (" (Instagram has temporarily restricted posting from this account, usually after a burst of"
                        " posts or deletions. It normally lifts within a day or two"
                        + (f"; Instagram is paused until {until:%a %d %b %I:%M%p}, then it tries once)" if until else ")"))
            elif e.rate_limited:
                note = " (Meta says slow down; the next run will try again)"
            results.append(f"{name}: FAILED - {e}{note}")
        except Exception as e:
            failed = True
            results.append(f"{name}: FAILED - {e}")

    # The same post as a Story on Instagram and Facebook. A Story that fails doesn't fail the run (the feed post
    # is what matters); the 8:30pm run tries it again, since it only skips a Story that's already up.
    story_path = None
    if reel_path and not check:
        story_path = make_story_video(post, reel_path, today)
    elif reel_path:
        story_path = reel_path
    first_image = (post.get("images") or [None])[0]
    for name, job in [("Instagram Story", lambda: post_instagram_story(ig, check, story_path, first_image) if ig else ("Instagram Story: paused" if paused else "Instagram Story: no account linked")),
                      ("Facebook Story", lambda: post_facebook_story(page, check, story_path, first_image))]:
        if not story_path and not first_image:
            break
        try:
            results.append(job())
        except Exception as e:
            note = " (Meta says slow down; the 8:30pm run will try again)" if isinstance(e, GraphError) and e.rate_limited else " (the 8:30pm run will try again)"
            results.append(f"{name}: didn't go up - {e}{note}")

    # Wednesday's "this or that" vote: save the Instagram post's address so Thursday's email can link to it
    if post.get("kind") == "this-or-that" and ig and not check:
        try:
            recent = graph(f"{ig}/media", {"fields": "id,caption,timestamp,permalink", "limit": "5"}, "GET").get("data", [])
            hit = next((m for m in recent if same_post(m.get("caption"), post["caption"], m.get("timestamp"))), None) \
                or next(iter(posted_this_evening(recent, "timestamp")), None)
            if hit and hit.get("permalink"):
                d = date.fromisoformat(today).isocalendar()
                link = {"week": f"{d[0]}-W{d[1]:02d}", "date": today, "url": hit["permalink"], "ig_id": hit["id"], "pair": post.get("vote")}
                try:  # the Facebook post too, so its comments count as votes
                    msg = post.get("fb_message") or post["caption"]
                    fb = graph(f"{page}/posts", {"fields": "id,message,created_time", "limit": "5"}, "GET").get("data", [])
                    fb += graph(f"{page}/video_reels", {"fields": "id,description,created_time", "limit": "5"}, "GET").get("data", [])
                    fhit = next((p for p in fb if same_post(p.get("message") or p.get("description"), msg, p.get("created_time"))), None) \
                        or next(iter(posted_this_evening(fb, "created_time")), None)
                    if fhit:
                        link["fb_id"] = fhit["id"]
                except GraphError:
                    pass
                Path("/tmp/vote_link.json").write_text(json.dumps(link))
                results.append(f"Vote post link saved for Thursday's email: {hit['permalink']}")
        except Exception as e:
            results.append(f"Vote post link not saved ({e}); the email will link to the profile instead")

    report = "\n".join(results)
    print(report)
    if check:  # the check run also saves its report (and today's Reel) to the reel-sample branch, to look at
        Path("/tmp/check-report.txt").write_text(f"Check run {datetime.now(ZoneInfo('Australia/Sydney')):%Y-%m-%d %H:%M} Sydney\n"
                                                 f"Today's post: {post.get('kind')} ({post.get('format')})\n\n{report}\n")
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a") as f:
            f.write(f"### Live Louder social post, {today}\n\n" + "\n".join(f"- {r}" for r in results) + "\n")
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()
