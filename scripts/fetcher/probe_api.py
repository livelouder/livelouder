#!/usr/bin/env python3
"""Probe: Stickytickets search variants (probe mode only)."""
import json, os, sys, time
sys.path.insert(0, os.path.dirname(__file__))
import fetch as F
OUT = sys.argv[2]
os.makedirs(OUT, exist_ok=True)
s = F.sess(); res = {}
hdr = {"x-sticky-tickets": "HmVGgzTMQrvigRe6okICStP11Ls="}
try:
    cats = s.get("https://www.stickytickets.com.au/api/events/categories", timeout=30).json()
    res["cats"] = cats
    music = [c for c in cats if "music" in c.get("name", "").lower() or "concert" in c.get("name", "").lower()]
    base = {"city": "Melbourne", "country": "Australia", "state": "Victoria", "postalCode": "", "showNearMeOnly": "false",
            "keywords": "", "itemsPerPage": 50, "quickFilter": "All", "page": 1}
    for name, extra in [("ids", {"categories": ",".join(str(c["id"]) for c in music)}),
                        ("one", {"categories": str(music[0]["id"]) if music else ""}),
                        ("name", {"categories": music[0]["name"] if music else ""}),
                        ("kw", {"keywords": "live music", "categories": ""}),
                        ("near", {"showNearMeOnly": "true", "categories": str(music[0]["id"]) if music else ""}),
                        ("syd", {"city": "Sydney", "state": "New South Wales", "categories": str(music[0]["id"]) if music else ""})]:
        q = dict(base); q.update(extra)
        r = s.get("https://www.stickytickets.com.au/api/events/search", headers=hdr, params=q, timeout=30)
        try:
            j = r.json(); res[name] = [r.status_code, j.get("totalHitsFound"), [(e.get("name"), e.get("venue"), e.get("startDate")) for e in j.get("events", [])[:6]]]
        except Exception:
            res[name] = [r.status_code, r.text[:300]]
        time.sleep(1)
except Exception as e:
    res["err"] = repr(e)
json.dump(res, open(os.path.join(OUT, "api.json"), "w"), indent=1, ensure_ascii=False)
print(json.dumps(res)[:3000])
