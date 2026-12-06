"""Post today's Live Louder social post straight to Instagram and Facebook (no Make.com).

The 7am build makes the post: https://livelouder.com.au/social/today.json (images + caption).
This runs from .github/workflows/social-post.yml every evening.

Needs one GitHub secret: META_PAGE_TOKEN, a long-lived Page access token for the
Live Louder Facebook Page, made with the "Live Louder Publisher" Meta app.
The Page ID and the linked Instagram account are looked up from the token.

    python3 scripts/social/post.py            # post (skips anything already posted today)
    python3 scripts/social/post.py --check    # check the token and today's post, post nothing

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
from datetime import date, datetime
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


def post_instagram(ig, post, check, reel_path=None):
    recent = graph(f"{ig}/media", {"fields": "id,caption,timestamp", "limit": "5"}, "GET").get("data", [])
    hits = [m for m in recent if same_post(m.get("caption"), post["caption"], m.get("timestamp"))]
    if hits:
        print(f"Instagram: found today's caption on post {hits[0].get('id')} at {hits[0].get('timestamp')}")
        return "Instagram: already posted today, skipped"
    images = post["images"][:10]
    if check:
        return f"Instagram: ready to post " + ("a Reel" if reel_path else f"{len(images)} image(s)")
    if reel_path:
        try:
            return post_instagram_reel(ig, post, reel_path)
        except Exception as e:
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
    pub = graph(f"{ig}/media_publish", {"creation_id": creation})
    return f"Instagram: posted ({pub['id']})"


def post_instagram_reel(ig, post, reel_path):
    c = graph(f"{ig}/media", {"media_type": "REELS", "upload_type": "resumable", "caption": post["caption"],
                              "share_to_feed": "true", "thumb_offset": "0"})
    upload_video(c["uri"], reel_path)
    wait_ready(c["id"], "the Reel", limit=600)
    pub = graph(f"{ig}/media_publish", {"creation_id": c["id"]})
    return f"Instagram: posted Reel ({pub['id']})"


def post_facebook(page, post, check, reel_path=None):
    msg = post.get("fb_message") or post["caption"]
    recent = graph(f"{page}/posts", {"fields": "message,created_time", "limit": "5"}, "GET").get("data", [])
    try:  # Reels don't always show in /posts
        recent += [{"message": v.get("description"), "created_time": v.get("created_time")} for v in
                   graph(f"{page}/video_reels", {"fields": "description,created_time", "limit": "5"}, "GET").get("data", [])]
    except GraphError:
        pass
    if any(same_post(p.get("message"), msg, p.get("created_time")) for p in recent):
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

    # Photo-led days go out as a Reel; if the video can't be made, post the carousel instead
    reel_path = None
    if post.get("format") == "reel" and post.get("reel"):
        try:
            sys.path.insert(0, str(Path(__file__).parent))
            from reel import make_reel
            reel_path = "/tmp/livelouder-reel.mp4"
            secs = make_reel(post["reel"], reel_path, date.fromisoformat(today))
            print(f"Made the Reel ({secs:.0f}s)")
        except Exception as e:
            reel_path = None
            print(f"Couldn't make the Reel ({e}); posting the carousel instead")

    results, failed, slowed = [], False, False
    jobs = [("Instagram", lambda: post_instagram(ig, post, check, reel_path) if ig else "Instagram: no account linked to the Page"),
            ("Facebook", lambda: post_facebook(page, post, check, reel_path))]
    for name, job in jobs:
        try:
            results.append(job())
        except GraphError as e:
            failed = True
            slowed |= e.rate_limited
            note = ""
            if e.sub == 2207051:
                note = (" (Instagram has temporarily restricted posting from this account, usually after a burst of"
                        " posts or deletions. It normally lifts within a day or two; the next run will try again)")
            elif e.rate_limited:
                note = " (Meta says slow down; the next run will try again)"
            results.append(f"{name}: FAILED - {e}{note}")
        except Exception as e:
            failed = True
            results.append(f"{name}: FAILED - {e}")

    # Wednesday's "this or that" vote: save the Instagram post's address so Thursday's email can link to it
    if post.get("kind") == "this-or-that" and ig and not check:
        try:
            recent = graph(f"{ig}/media", {"fields": "id,caption,timestamp,permalink", "limit": "5"}, "GET").get("data", [])
            hit = next((m for m in recent if same_post(m.get("caption"), post["caption"], m.get("timestamp"))), None)
            if hit and hit.get("permalink"):
                d = date.fromisoformat(today).isocalendar()
                link = {"week": f"{d[0]}-W{d[1]:02d}", "date": today, "url": hit["permalink"], "ig_id": hit["id"], "pair": post.get("vote")}
                try:  # the Facebook post too, so its comments count as votes
                    msg = post.get("fb_message") or post["caption"]
                    fb = graph(f"{page}/posts", {"fields": "id,message,created_time", "limit": "5"}, "GET").get("data", [])
                    fb += graph(f"{page}/video_reels", {"fields": "id,description,created_time", "limit": "5"}, "GET").get("data", [])
                    fhit = next((p for p in fb if same_post(p.get("message") or p.get("description"), msg, p.get("created_time"))), None)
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
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a") as f:
            f.write(f"### Live Louder social post, {today}\n\n" + "\n".join(f"- {r}" for r in results) + "\n")
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()
