#!/usr/bin/env python3
"""Probe mode: download candidate seller listing pages (plain + in a browser) and save
copies plus a summary, so we can see which ticket sellers can be swept and how.
Usage: python3 scripts/fetcher/probe.py <repo> <out dir>"""
import json, os, re, sys, urllib.parse
from collections import Counter
from bs4 import BeautifulSoup
sys.path.insert(0, os.path.dirname(__file__))
import fetch as F

REPO, OUT = sys.argv[1], sys.argv[2]
urls = [l.strip() for l in open(os.path.join(REPO, "scripts/fetcher/probe_urls.txt")) if l.strip() and not l.startswith("#")]
os.makedirs(OUT, exist_ok=True)

def stats(html, base):
    s = BeautifulSoup(html, "lxml")
    ld = [d for b in F.jsonld_blocks(s) for d in F._walk(b) if isinstance(d, dict) and F.is_event(d)]
    app = F.appdata_events(BeautifulSoup(html, "lxml"))
    links = Counter()
    for a in s.find_all("a", href=True):
        u = urllib.parse.urljoin(base, a["href"])
        p = urllib.parse.urlparse(u)
        links[p.netloc + re.sub(r"/[^/]*\d[^/]*", "/#", p.path)[:60]] += 1
    apis = sorted(set(re.findall(r"https?://[a-z0-9.-]*(?:api|algolia|graphql)[a-z0-9./_-]*", html, re.I)))[:30]
    return {"bytes": len(html), "jsonld_events": len(ld), "app_events": len(app),
            "sample": [{"name": d.get("name"), "start": d.get("startDate"), "loc": F.names(d.get("location"))[:1], "url": d.get("url")} for d in (ld or app)[:3]],
            "top_links": links.most_common(12), "api_hints": apis}

report = {}
plain = {}
for u in urls:
    code, final, html, err = F.get(u)
    plain[u] = (code, final, html, err)
rendered = F.render_pages(urls)
for i, u in enumerate(urls):
    code, final, html, err = plain[u]
    r = {"http": code, "final": final, "error": err}
    if html:
        r["plain"] = stats(html, final)
    rh = rendered.get(u)
    if rh:
        r["rendered"] = stats(rh, u)
    best = rh if rh and len(rh) > len(html or "") else html
    if best:
        name = f"{i:02d}-{F.slugify(F.host(u) + urllib.parse.urlparse(u).path + urllib.parse.urlparse(u).query)[:70]}"
        open(os.path.join(OUT, name + ".html"), "w").write(best[:600_000])
        open(os.path.join(OUT, name + ".txt"), "w").write(F.page_text(BeautifulSoup(best, "lxml"), u))
        r["file"] = name
    report[u] = r
    print(u, code, err, r.get("plain", {}).get("jsonld_events"), r.get("rendered", {}).get("jsonld_events"))
json.dump(report, open(os.path.join(OUT, "probe.json"), "w"), indent=1, ensure_ascii=False)

# ---- network capture: which data feeds (XHR / fetch) do the seller pages call?
NET = [l.strip()[4:] for l in open(os.path.join(REPO, "scripts/fetcher/probe_urls.txt")) if l.startswith("#net ")]
if NET:
    import asyncio
    from playwright.async_api import async_playwright
    calls = {}

    async def run():
        async with async_playwright() as p:
            b = await p.chromium.launch()
            ctx = await b.new_context(user_agent=F.UA, locale="en-AU", timezone_id="Australia/Sydney",
                                      geolocation={"latitude": -33.8688, "longitude": 151.2093}, permissions=["geolocation"])
            for u in NET:
                page = await ctx.new_page()
                got = []

                async def on_resp(resp, got=got):
                    try:
                        if resp.request.resource_type in ("xhr", "fetch"):
                            ct = resp.headers.get("content-type", "")
                            body = ""
                            if "json" in ct:
                                body = (await resp.text())[:1500]
                            got.append({"url": resp.url, "method": resp.request.method, "status": resp.status, "type": ct[:40],
                                        "post": (resp.request.post_data or "")[:800], "headers": {k: v for k, v in resp.request.headers.items() if k.lower().startswith(("x-", "authorization", "api"))}, "body": body})
                    except Exception as e:
                        got.append({"url": resp.url, "error": repr(e)})
                page.on("response", lambda r, got=got: asyncio.ensure_future(on_resp(r, got)))
                try:
                    await page.goto(u, timeout=30000, wait_until="domcontentloaded")
                    try:
                        await page.wait_for_load_state("networkidle", timeout=12000)
                    except Exception:
                        pass
                    # scroll to trigger "load more"
                    for _ in range(3):
                        await page.mouse.wheel(0, 6000)
                        await page.wait_for_timeout(1500)
                except Exception as e:
                    got.append({"error": repr(e)})
                await page.wait_for_timeout(1000)
                calls[u] = got
                await page.close()
            await b.close()
    asyncio.run(run())
    json.dump(calls, open(os.path.join(OUT, "network.json"), "w"), indent=1, ensure_ascii=False)
    for u, g in calls.items():
        print("NET", u, len(g))
