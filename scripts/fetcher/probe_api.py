#!/usr/bin/env python3
"""Probe the sellers' data feeds directly and save full sample responses (probe mode only)."""
import json, os, sys, time
sys.path.insert(0, os.path.dirname(__file__))
import fetch as F
OUT = sys.argv[2]
os.makedirs(OUT, exist_ok=True)
res = {}

def save(name, obj):
    open(os.path.join(OUT, name), "w").write(obj if isinstance(obj, str) else json.dumps(obj, indent=1, ensure_ascii=False))

s = F.sess()
# Live Nation
for name, url in [("ln1", "https://www.livenation.com.au/__api/search/events?IncludePostponed=true&IncludeCancelled=true&Url=%2Fevent%2Fallevents&PageSize=100&Page=1&culture=en-AU"),
                  ("ln5", "https://www.livenation.com.au/__api/search/events?IncludePostponed=true&IncludeCancelled=true&Url=%2Fevent%2Fallevents&PageSize=100&Page=5&culture=en-AU")]:
    try:
        r = s.get(url, timeout=30); res[name] = [r.status_code, len(r.text)]; save(name + ".json", r.text[:400000])
    except Exception as e:
        res[name] = repr(e)
# Humanitix recommendations
geo_syd = {"slug": "au--nsw--sydney", "countryCode": "au", "name": "Sydney", "address": "Sydney NSW, Australia",
           "latLng": {"lat": -33.8727409, "lng": 151.2057136}, "northeast": {"lat": -33.5781409, "lng": 151.3430209},
           "southwest": {"lat": -34.118347, "lng": 150.5209286}}
geo_au = {"slug": "australia", "countryCode": "au", "name": "Australia", "address": "Australia",
          "latLng": {"lat": -25.27, "lng": 133.77}, "northeast": {"lat": -9.0, "lng": 159.3}, "southwest": {"lat": -44.0, "lng": 112.9}}
for name, geo, page in [("hx_syd0", geo_syd, 0), ("hx_syd1", geo_syd, 1), ("hx_syd5", geo_syd, 5), ("hx_au0", geo_au, 0), ("hx_au3", geo_au, 3)]:
    body = {"query": "", "locationQuery": "", "locationType": "", "types": [], "categories": ["music"], "subcategories": [], "interests": [],
            "prices": "all", "dates": "", "startDate": "", "endDate": "", "accessibility": [], "page": page, "safeSearch": True,
            "category": "music", "geobox": geo}
    try:
        r = s.post("https://humanitix.com/api/recommendations", json=body, timeout=30)
        res[name] = [r.status_code, len(r.text)]
        save(name + ".json", r.text[:400000])
        try:
            res[name].append(len(r.json()))
        except Exception:
            pass
    except Exception as e:
        res[name] = repr(e)
    time.sleep(1)
# Stickytickets
for name, hdr in [("st_hdr", {"x-sticky-tickets": "HmVGgzTMQrvigRe6okICStP11Ls="}), ("st_nohdr", {})]:
    try:
        r = s.get("https://www.stickytickets.com.au/api/events/search?city=Melbourne&country=Australia&state=Victoria&postalCode=&showNearMeOnly=false&keywords=&categories=&itemsPerPage=50&quickFilter=All&page=1",
                  headers=hdr, timeout=30)
        res[name] = [r.status_code, len(r.text)]; save(name + ".json", r.text[:200000])
    except Exception as e:
        res[name] = repr(e)
# Oztix algolia: get the public search key from the page's own request, then one query
try:
    import asyncio
    from playwright.async_api import async_playwright
    found = {}
    async def run():
        async with async_playwright() as p:
            b = await p.chromium.launch(); page = await b.new_page()
            page.on("request", lambda rq: found.setdefault("url", rq.url) if "algolia" in rq.url and "x-algolia-api-key" in rq.url else None)
            await page.goto("https://www.oztix.com.au/search?q=", timeout=30000)
            await page.wait_for_timeout(6000); await b.close()
    asyncio.run(run())
    import urllib.parse as up
    q = dict(up.parse_qsl(up.urlparse(found["url"]).query))
    app, key = q["x-algolia-application-id"], q["x-algolia-api-key"]
    res["oz_app"] = app
    for name, params in [("oz_all", "query=&hitsPerPage=1000&page=0&facets=%5B%22Venue.State%22%2C%22Categories%22%5D&maxValuesPerFacet=200"),
                         ("oz_nsw", "query=&hitsPerPage=1000&page=0&facetFilters=%5B%5B%22Venue.State%3ANSW%22%5D%5D"),
                         ("oz_p2", "query=&hitsPerPage=1000&page=2")]:
        r = s.post(f"https://{app.lower()}-dsn.algolia.net/1/indexes/*/queries",
                   headers={"x-algolia-api-key": key, "x-algolia-application-id": app},
                   data=json.dumps({"requests": [{"indexName": "prod_oztix_eventguide", "params": params}]}), timeout=30)
        j = r.json(); rr = j.get("results", [{}])[0]
        res[name] = [r.status_code, rr.get("nbHits"), rr.get("nbPages"), len(rr.get("hits", [])), rr.get("message")]
        save(name + ".json", {"facets": rr.get("facets"), "hits_sample": rr.get("hits", [])[:5], "keys": sorted({k for h in rr.get("hits", []) for k in h})})
except Exception as e:
    res["oztix"] = repr(e)
save("api.json", res)
print(json.dumps(res, indent=1))
