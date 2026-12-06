"""Count Wednesday's "this or that" votes for Thursday's Live Louder Weekly.

Reads data/vote_link.json (saved when Wednesday's post went out), counts comments that pick
1 or 2 on the Instagram and Facebook posts (one vote per person; the album title counts too),
and adds the totals to vote_link.json as "results". The 7am build puts them in the email.
Run by the "Social post" Action at about 6:30am Thursday (started by Netlify).

    python3 scripts/social/vote_results.py
"""
import json
import re
import sys
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).parent))
from post import GraphError, graph  # noqa: E402

LINK = Path(__file__).resolve().parents[2] / "data" / "vote_link.json"
WORDS = {"one": "1", "two": "2", "first": "1", "second": "2", "left": "1", "right": "2"}


def norm(s):
    return "".join(c for c in (s or "").lower() if c.isalnum())


def pick(text, pair):
    """1, 2 or None for one comment."""
    t = (text or "").lower()
    m = re.search(r"(?<![\d.])([12])(?![\d.,])", t)
    if m:
        return m.group(1)
    for w, v in WORDS.items():
        if re.search(rf"\b{w}\b", t):
            return v
    n = norm(t)
    for side, v in (("a", "1"), ("b", "2")):
        title = norm(((pair or {}).get(side) or {}).get("title"))
        title = title[3:] if title.startswith("the") and len(title) > 7 else title
        if title and len(title) >= 4 and title in n:
            return v
    return None


def comments(obj_id, fields):
    out, after = [], None
    for _ in range(20):  # up to 2,000 comments
        params = {"fields": fields, "limit": "100"}
        if after:
            params["after"] = after
        r = graph(f"{obj_id}/comments", params, "GET")
        out += r.get("data", [])
        after = ((r.get("paging") or {}).get("cursors") or {}).get("after")
        if not after or not (r.get("paging") or {}).get("next"):
            break
    return out


def main():
    if not LINK.exists():
        sys.exit("no vote post saved this week")
    whole = json.loads(LINK.read_text())
    # Thursday's email gives the result of LAST week's vote (a full week of comments), so count that post ("prev").
    d = (datetime.now(ZoneInfo("Australia/Sydney")).date() - timedelta(days=7)).isocalendar()
    lw = f"{d[0]}-W{d[1]:02d}"
    link = whole.get("prev") if (whole.get("prev") or {}).get("week") == lw else (whole if whole.get("week") == lw else None)
    if not link:
        print(f"no vote post saved for last week ({lw}): nothing to count")
        return
    pair, votes, notes = link.get("pair"), {}, []
    if not link.get("ig_id") and link.get("url"):  # older saves only had the link
        try:
            me = graph("me", {"fields": "instagram_business_account"}, "GET")
            ig = (me.get("instagram_business_account") or {}).get("id")
            media = graph(f"{ig}/media", {"fields": "id,permalink", "limit": "10"}, "GET").get("data", [])
            link["ig_id"] = next((m["id"] for m in media if m.get("permalink", "").rstrip("/") == link["url"].rstrip("/")), None)
        except GraphError as e:
            notes.append(f"Couldn't find the Instagram post: {e}")
    if link.get("ig_id"):
        try:
            for c in comments(link["ig_id"], "text,username"):
                v = pick(c.get("text"), pair)
                if v:
                    votes.setdefault("ig:" + (c.get("username") or c.get("id", "")), v)
        except GraphError as e:
            notes.append(f"Instagram comments not counted: {e}")
    if link.get("fb_id"):
        try:
            for c in comments(link["fb_id"], "message,from"):
                v = pick(c.get("message"), pair)
                who = (c.get("from") or {}).get("id") or c.get("id", "")
                if v:
                    votes.setdefault("fb:" + who, v)
        except GraphError as e:
            notes.append(f"Facebook comments not counted: {e}")
    n1 = sum(1 for v in votes.values() if v == "1")
    n2 = sum(1 for v in votes.values() if v == "2")
    link["results"] = {"1": n1, "2": n2, "total": n1 + n2,
                       "counted": datetime.now(ZoneInfo("Australia/Sydney")).isoformat(timespec="minutes")}
    LINK.write_text(json.dumps(whole))
    print(f"Votes: 1 = {n1}, 2 = {n2} (total {n1 + n2})")
    for n in notes:
        print(n)


if __name__ == "__main__":
    main()
