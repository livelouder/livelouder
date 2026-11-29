#!/usr/bin/env python3
"""Probe: save the raw HTML (plain and browser-rendered) of every venue page the fetcher couldn't read
gigs from, so new page readers can be built and tested against real pages (probe mode only)."""
import concurrent.futures as cf, gzip, json, os, sys
sys.path.insert(0, os.path.dirname(__file__))
import fetch as F
REPO, OUT = sys.argv[1], sys.argv[2]
os.makedirs(os.path.join(OUT, "venues"), exist_ok=True)
V = json.load(open(os.path.join(REPO, "data/venue_sources.json")))
todo = [(i, v) for i, v in enumerate(V) if v.get("status") != "closed" and (v.get("auto") or {}).get("result") == "no-gigs-read" and v.get("url")]
F.pace_hosts([v["url"] for _, v in todo])
idx = {}
def one(item):
    i, v = item
    code, final, html, err = F.get(v["url"])
    return i, v, code, final, html, err
with cf.ThreadPoolExecutor(16) as ex:
    res = list(ex.map(one, todo))
urls = [v["url"] for i, v, c, f, h, e in res]
rendered = F.render_pages(urls)
for i, v, code, final, html, err in res:
    key = f"{i:04d}"
    with gzip.open(os.path.join(OUT, "venues", key + ".plain.html.gz"), "wt") as f:
        f.write(html or "")
    r = rendered.get(v["url"]) or ""
    with gzip.open(os.path.join(OUT, "venues", key + ".rendered.html.gz"), "wt") as f:
        f.write(r)
    idx[key] = {"index": i, "venue": v["venue"], "city": v["city"], "state": v.get("state"), "url": v["url"], "final": final,
                "http": code, "plain": len(html or ""), "rendered": len(r)}
json.dump(idx, open(os.path.join(OUT, "venues.json"), "w"), indent=1, ensure_ascii=False)
print(len(idx), "venue pages saved")
