"""Builds the email content that the Netlify functions send through Kit.

Writes two files into the site:
  site/email/weekly.json  - this week's Live Louder Weekly (subject, preview, html, key)
  site/email/alerts.json  - artist alerts for followers (one entry per artist with news)
  site/email/weekly-preview.html - the weekly email as a web page, for checking the design

The functions only send each key once, so a rebuild never sends the same email twice.
Layout uses tables and inline styles because email apps (Gmail, Outlook) ignore most CSS.
"""
import json, html, hashlib, colorsys, re, datetime as dt
from urllib.parse import quote_plus, quote

e = lambda s: html.escape(str(s), quote=True)
RED, INK, MUTED, PAPER, LINE = "#e2391f", "#141414", "#6b6b6b", "#f2f0ec", "#e6e2dc"
FONT = "font-family:Helvetica,Arial,sans-serif"
HEAD = "font-family:Anton,Impact,Arial Narrow Bold,Helvetica Neue,Arial,sans-serif;font-weight:400"
HEATHEN = "https://heathenrecords.com.au/search?type=product&q="


def _short(s):
    return hashlib.md5(s.encode()).hexdigest()[:10]


def _fmt(s):
    x = dt.date.fromisoformat(s[:10])
    return x.strftime("%a ") + f"{x.day} {x.strftime('%b')}"


def _hue(name):
    return int(hashlib.md5(name.encode()).hexdigest()[:4], 16) % 360


def _hex(h, s, l):
    r, g, b = colorsys.hls_to_rgb(h / 360, l, s)
    return "#%02x%02x%02x" % (round(r * 255), round(g * 255), round(b * 255))


def _img(src, alt, w, h, name=""):
    if src and src.startswith("/"):   # site-relative (e.g. a photo resized by Netlify's image service): emails need the full address
        src = "https://livelouder.com.au" + src
    if src:
        return (f'<img src="{e(src)}" alt="{e(alt)}" width="{w}" height="{h}" '
                f'style="display:block;width:{w}px;height:{h}px;object-fit:cover;border-radius:6px;border:0">')
    hue = _hue(name or alt)
    initials = "".join(x[0] for x in (name or alt).split()[:2]).upper()
    return (f'<table role="presentation" width="{w}" height="{h}" cellpadding="0" cellspacing="0" '
            f'style="width:{w}px;height:{h}px;border-radius:6px;background:{_hex(hue, .55, .35)}"><tr>'
            f'<td align="center" valign="middle" style="{HEAD};font-size:{max(18, w // 3)}px;color:#fff">{e(initials)}</td></tr></table>')


def _section(label, title):
    return (f'<tr><td style="padding:34px 32px 6px">'
            f'<div style="{FONT};font-size:12px;font-weight:bold;letter-spacing:2px;text-transform:uppercase;color:{RED}">{e(label)}</div>'
            f'<div style="{HEAD};font-size:30px;line-height:1.1;color:{INK};text-transform:uppercase;margin-top:4px">{e(title)}</div>'
            f'</td></tr>')


def _feature(img, title, href, line1="", line2="", cta="Dates & tickets"):
    """Picture on the left, text on the right."""
    l1 = f'<div style="{FONT};font-size:14px;color:{INK};margin-top:3px">{e(line1)}</div>' if line1 else ""
    l2 = f'<div style="{FONT};font-size:13px;color:{MUTED};margin-top:3px">{e(line2)}</div>' if line2 else ""
    return (f'<tr><td style="padding:10px 32px"><table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr>'
            f'<td width="96" valign="top" style="width:96px;padding-right:16px"><a href="{href}">{img}</a></td>'
            f'<td valign="middle" style="border-bottom:1px solid {LINE};padding-bottom:12px">'
            f'<a href="{href}" style="{HEAD};font-size:21px;line-height:1.15;color:{INK};text-decoration:none;text-transform:uppercase">{e(title)}</a>{l1}{l2}'
            f'<div style="margin-top:6px"><a href="{href}" style="{FONT};font-size:13px;font-weight:bold;color:{RED};text-decoration:none">{e(cta)} →</a></div>'
            f'</td></tr></table></td></tr>')


def _datelist(rows):
    """Ticket-stub style list: date block + name + where."""
    out = ""
    for day, mon, title, where, href in rows:
        out += (f'<tr><td style="padding:5px 32px"><table role="presentation" width="100%" cellpadding="0" cellspacing="0" '
                f'style="border:1px solid {LINE};border-radius:6px"><tr>'
                f'<td width="64" align="center" valign="middle" style="width:64px;background:{INK};border-radius:6px 0 0 6px;padding:8px 0">'
                f'<div style="{HEAD};font-size:26px;line-height:1;color:#fff">{e(day)}</div>'
                f'<div style="{FONT};font-size:11px;font-weight:bold;letter-spacing:1px;color:{RED};text-transform:uppercase">{e(mon)}</div></td>'
                f'<td valign="middle" style="padding:8px 14px"><a href="{href}" style="{FONT};font-size:16px;font-weight:bold;color:{INK};text-decoration:none">{e(title)}</a>'
                f'<div style="{FONT};font-size:13px;color:{MUTED};margin-top:2px">{e(where)}</div></td></tr></table></td></tr>')
    return out


def _button(text, href, dark=False):
    bg = INK if dark else RED
    return (f'<table role="presentation" cellpadding="0" cellspacing="0"><tr><td style="background:{bg};border-radius:999px">'
            f'<a href="{href}" style="{FONT};display:inline-block;padding:14px 26px;font-size:15px;font-weight:bold;color:#fff;text-decoration:none">{e(text)}</a>'
            f'</td></tr></table>')


def _track(h, campaign):
    """Adds tracking tags to Heathen Records links so Shopify can attribute visits and sales to Live Louder emails."""
    def add(m):
        url = m.group(1)
        if "utm_source=" in url:
            return m.group(0)
        return f'href="{url}{"&" if "?" in url else "?"}utm_source=livelouder&utm_medium=email&utm_campaign={campaign}"'
    h = re.sub(r'href="(https://(?:www\.)?heathenrecords\.com\.au[^"]*)"', add, h)
    # Ticketek links go through Live Louder's Impact tracking link (Ticketek affiliate program) so sales earn commission.
    def tkt(m):
        url = html.unescape(m.group(1))
        if "ticketekau.pxf.io" in url or url.startswith("https://marketplace."):
            return m.group(0)
        return ('href="' + html.escape("https://ticketekau.pxf.io/c/8359723/1070554/13713?u=" + quote(url, safe="")
                + "&partnerpropertyid=9249738&subId1=email-" + campaign, quote=True) + '"')
    return re.sub(r'href="(https://(?:[a-z0-9-]+\.)*ticketek\.com\.au[^"]*)"', tkt, h)


def _wrap(rows, preview, site, kicker):
    return (f'<div style="display:none;max-height:0;overflow:hidden;opacity:0">{e(preview)}&#847;&zwnj;&nbsp;&#847;&zwnj;&nbsp;</div>'
            f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:{PAPER}"><tr><td align="center" style="padding:18px 8px">'
            f'<table role="presentation" width="600" cellpadding="0" cellspacing="0" style="width:100%;max-width:600px;background:#fff;border-radius:10px;overflow:hidden">'
            # header
            f'<tr><td style="background:{INK};padding:22px 32px;border-bottom:5px solid {RED}">'
            f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr>'
            f'<td><a href="{site}" style="{HEAD};font-size:34px;line-height:1;text-decoration:none;letter-spacing:1px"><span style="color:#fff">LIVE</span> <span style="color:{RED}">LOUDER</span></a></td>'
            f'<td align="right" style="{FONT};font-size:12px;font-weight:bold;letter-spacing:1.5px;text-transform:uppercase;color:#bdbdbd">{e(kicker)}</td>'
            f'</tr></table></td></tr>'
            + rows +
            # footer
            f'<tr><td style="padding:34px 32px 0"></td></tr>'
            f'<tr><td style="background:{INK};padding:26px 32px">'
            f'<div style="{HEAD};font-size:22px;letter-spacing:1px"><span style="color:#fff">LIVE</span> <span style="color:{RED}">LOUDER</span></div>'
            f'<div style="{FONT};font-size:13px;line-height:1.6;color:#bdbdbd;margin-top:8px">Australian music news, gigs, tours, festivals and new vinyl.<br>'
            f'<a href="{site}/gigs/index.html" style="color:#fff">Gig guide</a> · <a href="{site}/tours.html" style="color:#fff">Tours</a> · '
            f'<a href="{site}/out-soon.html" style="color:#fff">Vinyl</a> · <a href="{site}/news/index.html" style="color:#fff">News</a></div>'
            f'<div style="{FONT};font-size:12px;color:#8a8a8a;margin-top:14px">You signed up at livelouder.com.au. '
            f'<a href="{{{{ unsubscribe_url }}}}" style="color:#8a8a8a">Unsubscribe</a></div>'
            f'</td></tr></table></td></tr></table>')


def _names(xs):
    xs = list(dict.fromkeys(xs))[:3]
    if not xs:
        return ""
    return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " and " + xs[-1]


def _sale_label(x):
    if x["kind"] != "Presale":
        return "General on-sale"
    n = x.get("name") or "Presale"
    return n if "presale" in n.lower() else n + " presale"


def _how(x):
    """' · Free to join: Join Frontier Members…' for a presale we know how to get into (src/presales.py)."""
    if x["kind"] != "Presale":
        return ""
    import presales
    h = presales.help_for(x.get("name", ""))
    return f' · {h["who"]}: {h["how"]}' if h else " · Most presales need a sign-up first: see livelouder.com.au/presales"

def _sale_when(x):
    t = x["when"].strftime("%-I:%M%p").lower().replace(":00", "")
    return f'{x["when"].strftime("%a %-d %b")}, {t} Sydney time'


def build(out, site, today, tours, shows, tm, artists, news, stories, fests, rels, slug, rel_dg=None, pick=None, sales=None, scene=None, cities=None,
          wanted=None, vote_link=None, weekly_picks=None, vote_pair=None, curated=(), new_dates=None):
    sales = sales or []
    rel_dg = rel_dg or {}
    today_s = today.isoformat()
    week_ago = (today - dt.timedelta(days=7)).isoformat()
    week_end = (today + dt.timedelta(days=7)).isoformat()
    link = lambda p: f"{site}/{p}"
    photo = lambda name: (artists.get(slug(name)) or {}).get("photo", "")

    # ------------------------------------------------ weekly (a national edition, plus one per city)
    def make_weekly(city=None):
        fresh = [t for t in tours if t.get("added", "") >= week_ago]
        fresh = sorted(fresh or tours, key=lambda t: t.get("added", ""), reverse=True)
        if city:  # tours coming to this city first
            fresh = [t for t in fresh if any(x[1] == city for x in t["dates"])] + [t for t in fresh if not any(x[1] == city for x in t["dates"])]
        fresh = fresh[:5]
        week = []
        for s_ in shows:
            if s_["date"] < week_end and (not city or s_["city"] == city) and s_["artist"] not in [w["artist"] for w in week]:
                week.append(s_)
        week = week[:12 if city else 8]
        onsale = {}
        for s_ in tm:
            if s_.get("onsale") and today_s < s_["onsale"][:10] <= week_end and (not city or s_["city"] == city):
                onsale.setdefault(s_["artist"], s_)
        recent_news = [n for n in news if n["date"] >= week_ago][:4] or news[:3]
        rel_end = (today + dt.timedelta(days=10)).isoformat()
        vinyl = [i for i in rels["items"] if today_s <= i[0] <= rel_end][:6]
        read = sorted(stories, key=lambda s_: s_["date"], reverse=True)[:1]

        rows = (f'<tr><td style="padding:28px 32px 0;{FONT};font-size:17px;line-height:1.55;color:{INK}">' +
                (f'Here\'s your week in live music in {e(city)}: what\'s on this week, the tours just announced for {e(city)}, and the records worth owning.</td></tr>' if city else
                 f'Here\'s your week in live music: the tours just announced, the gigs worth leaving the house for, and the records worth owning.</td></tr>'))
        if pick:
            g_, r_ = pick.get("gig") or {}, pick.get("record") or {}
            rows += _section("From Mick", "This week's picks")
            if g_:
                rows += _feature(_img(photo(g_["artist"]), g_["artist"], 96, 96, g_["artist"]), g_["artist"], link(f"artists/{slug(g_['artist'])}.html"),
                                 "Gig pick" + (f" · {_fmt(g_['date'])}, {g_.get('venue', '')}, {g_.get('city', '')}" if g_.get("date") else ""), "", "Dates & tickets")
                rows += f'<tr><td style="padding:0 32px 6px 144px;{FONT};font-size:15px;line-height:1.55;color:{INK}">{e(g_["text"])}</td></tr>'
            if r_:
                hit = (rel_dg.get(f"{r_['artist']}|{r_['title']}") or {}).get("hit") or {}
                rows += _feature(_img(hit.get("cover", ""), r_["title"], 96, 96, r_["artist"]), f"{r_['artist']} – {r_['title']}",
                                 HEATHEN + quote_plus(f"{r_['artist']} {r_['title']}"), "Record pick", "", "Find it on vinyl")
                rows += f'<tr><td style="padding:0 32px 6px 144px;{FONT};font-size:15px;line-height:1.55;color:{INK}">{e(r_["text"])}</td></tr>'
            rows += f'<tr><td style="padding:4px 32px 0 144px;{FONT};font-size:15px;font-weight:bold;color:{RED}">— Mick</td></tr>'
        if fresh:
            rows += _section("Just announced", "New tours")
            for t in fresh:
                cities = ", ".join(sorted({x[1] for x in t["dates"]}))
                first = f"From {_fmt(t['dates'][0][0])}" if t["dates"] else ""
                rows += _feature(_img(photo(t["artist"]), t["artist"], 96, 96, t["artist"]), t["artist"],
                                 link(f"artists/{slug(t['artist'])}.html"), t["tour"], " · ".join(x for x in (first, cities) if x))
        if recent_news:
            rows += _section("In the news", "What you missed")
            for n in recent_news:
                rows += (f'<tr><td style="padding:8px 32px"><span style="{FONT};display:inline-block;background:{RED};color:#fff;font-size:10px;font-weight:bold;'
                         f'letter-spacing:1px;text-transform:uppercase;padding:3px 7px;border-radius:3px">{e(n.get("tag", "News"))}</span>'
                         f'<div style="margin-top:5px"><a href="{link("news/" + n["slug"] + ".html")}" style="{FONT};font-size:16px;font-weight:bold;line-height:1.35;color:{INK};text-decoration:none">{e(n["title"])}</a></div></td></tr>')
        if week:
            rows += _section("On this week", f"Gigs in {city} this week" if city else "Gigs worth leaving the house for")
            rows += _datelist([(str(dt.date.fromisoformat(s_["date"]).day), dt.date.fromisoformat(s_["date"]).strftime("%b"), s_["artist"],
                                f"{s_['venue']}, {s_['city']}", link(f"artists/{slug(s_['artist'])}.html")) for s_ in week])
            if city:
                rows += f'<tr><td style="padding:6px 32px"><a href="{link("gigs/" + slug(city) + "-this-weekend.html")}" style="{FONT};font-size:13px;font-weight:bold;color:{RED};text-decoration:none">Everything on in {e(city)} this weekend →</a></td></tr>'
        wk_sales = [x for x in sales if x["when"].date() <= today + dt.timedelta(days=7) and (not city or city in x["cities"])]
        if wk_sales:
            wk_sales = sorted(wk_sales, key=lambda x: (x["kind"] != "Presale", x["when"]))[:8]
            rows += _section("Set a reminder", "Presales and on-sales this week")
            rows += _datelist([(str(x["when"].day), x["when"].strftime("%b"), f'{x["artist"]}: {_sale_label(x)}',
                                f'{_sale_when(x)} · {", ".join(x["cities"][:4])}', link("on-sale.html")) for x in sorted(wk_sales, key=lambda x: x["when"])])
        elif onsale:
            rows += _section("Set a reminder", "Tickets on sale this week")
            rows += _datelist([(str(dt.date.fromisoformat(s_["onsale"][:10]).day), dt.date.fromisoformat(s_["onsale"][:10]).strftime("%b"), s_["artist"],
                                f"{s_['city']} · show {_fmt(s_['date'])}", link(f"artists/{slug(s_['artist'])}.html"))
                               for s_ in sorted(onsale.values(), key=lambda x: x["onsale"])[:6]])
        sc_ = scene or {}
        if sc_.get("potw"):
            w_ = sc_["potw"]
            rows += _section("Scene", "Pick of the week")
            rows += _feature(_img(photo(w_["artist"]), w_["artist"], 96, 96, w_["artist"]), w_["artist"], link(f"artists/{w_['slug']}.html"), w_["why"], "")
        if sc_.get("otw"):
            o = sc_["otw"]
            rows += _section("Scene", f"Ones to Watch: {o['month']}")
            for p_ in o["picks"]:
                rows += _feature(_img(photo(p_["artist"]), p_["artist"], 96, 96, p_["artist"]), p_["artist"], link(f"artists/{p_['slug']}.html"), p_["why"], "")
            rows += f'<tr><td style="padding:6px 32px"><a href="{link("scene/ones-to-watch.html")}" style="{FONT};font-size:13px;font-weight:bold;color:{RED};text-decoration:none">The full list →</a></td></tr>'
        if sc_.get("tours"):
            rows += _section("Scene", "Small rooms, big tours")
            rows += _datelist([(str(dt.date.fromisoformat(t["first"]).day), dt.date.fromisoformat(t["first"]).strftime("%b"), t["artist"],
                                (t["badge"] + " · " if t["badge"] else "") + f'{t["n"]} dates · ' + ", ".join(t["cities"]), link(f"artists/{t['slug']}.html")) for t in sc_["tours"]])
            rows += f'<tr><td style="padding:6px 32px"><a href="{link("scene/index.html")}" style="{FONT};font-size:13px;font-weight:bold;color:{RED};text-decoration:none">More on Scene →</a></td></tr>'
        if fests:
            rows += _section("Festival watch", "Plan ahead")
            for f in fests:
                places = ", ".join(x[1] for x in f["dates"])
                rows += (f'<tr><td style="padding:6px 32px"><table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:{INK};border-radius:8px"><tr>'
                         f'<td style="padding:16px 18px"><a href="{link("festivals/" + f["slug"] + ".html")}" style="{HEAD};font-size:22px;color:#fff;text-decoration:none;text-transform:uppercase">{e(f["name"])}</a>'
                         f'<div style="{FONT};font-size:13px;color:#ffb3a6;margin-top:4px;font-weight:bold">{e(f["when"])} · {e(places)}</div>'
                         f'<div style="{FONT};font-size:13px;color:#d6d6d6;margin-top:4px">{e(", ".join(f["headliners"][:4]))} and more</div></td></tr></table></td></tr>')
        if vinyl:
            rows += _section("Out on vinyl", "New records coming")
            cells = []
            for dd, a, t, fm in vinyl:
                hit = (rel_dg.get(f"{a}|{t}") or {}).get("hit") or {}
                href = HEATHEN + quote_plus(f"{a} {t}")
                cells.append(f'<td width="33%" valign="top" style="padding:6px"><a href="{href}">{_img(hit.get("cover", ""), a + " " + t, 164, 164, a)}</a>'
                             f'<div style="{FONT};font-size:11px;font-weight:bold;color:{RED};text-transform:uppercase;letter-spacing:1px;margin-top:8px">{e(_fmt(dd))}</div>'
                             f'<div style="{FONT};font-size:14px;font-weight:bold;color:{INK};margin-top:2px">{e(a)}</div>'
                             f'<div style="{FONT};font-size:13px;color:{MUTED}">{e(t)}</div></td>')
            grid = ""
            for i in range(0, len(cells), 3):
                row = cells[i:i + 3] + ['<td width="33%"></td>'] * (3 - len(cells[i:i + 3]))
                grid += "<tr>" + "".join(row) + "</tr>"
            rows += f'<tr><td style="padding:4px 26px"><table role="presentation" width="100%" cellpadding="0" cellspacing="0">{grid}</table></td></tr>'
            rows += f'<tr><td style="padding:6px 32px"><a href="{link("out-soon.html")}" style="{FONT};font-size:13px;font-weight:bold;color:{RED};text-decoration:none">All upcoming vinyl →</a></td></tr>'
        if read:
            r = read[0]
            rows += _section("One good read", "This week's story")
            href = link("stories/" + r["slug"] + ".html")
            rows += (f'<tr><td style="padding:8px 32px"><table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:{PAPER};border-radius:8px"><tr>'
                     f'<td width="150" valign="top" style="width:150px;padding:16px 0 16px 16px"><a href="{href}">{_img(photo(r.get("artist", "")), r["title"], 150, 150, r.get("artist") or r["title"])}</a></td>'
                     f'<td valign="middle" style="padding:16px 18px">'
                     f'<a href="{href}" style="{HEAD};font-size:22px;line-height:1.15;color:{INK};text-decoration:none;text-transform:uppercase">{e(r["title"])}</a>'
                     f'<div style="{FONT};font-size:14px;line-height:1.5;color:{MUTED};margin-top:6px">{e(r["dek"])}</div>'
                     f'<div style="margin-top:8px"><a href="{href}" style="{FONT};font-size:13px;font-weight:bold;color:{RED};text-decoration:none">Read it →</a></div>'
                     f'</td></tr></table></td></tr>')
        rows += (f'<tr><td align="center" style="padding:34px 32px 6px;background:#fff">'
                 f'<div style="{HEAD};font-size:28px;color:{INK};text-transform:uppercase;margin-bottom:14px">What\'s on near you?</div>'
                 f'{_button(f"All gigs in {city}" if city else "Find a gig near you", link("gigs/" + slug(city) + ".html") if city else link("gigs/index.html"))}</td></tr>')

        headline = [t["artist"] for t in fresh] or [s_["artist"] for s_ in week]
        if city:
            def _pop(s_):
                a_ = artists.get(slug(s_["artist"])) or {}
                return (bool(a_.get("photo")), len(a_.get("shows", [])))
            clean_ = [s_ for s_ in week if not re.search(r"\b(fuck|shit|cunt)", s_["artist"], re.I)]
            here = [s_["artist"] for s_ in sorted(clean_, key=_pop, reverse=True)][:3] or headline
            subject = f"{city} this week: {_names(here)}" if here else f"This week in {city}"
        else:
            subject = f"This week: {_names(headline)} hit the road" if headline else "This week on Live Louder"
        preview = (f"What's on in {city} this week, new tours, on-sales and what's out on vinyl." if city else "New tours, the week's big gigs, festival news and what's out on vinyl.")
        iso = today.isocalendar()
        kicker = f"Week of {today.day} {today.strftime('%b')}"
        return {"key": f"weekly-{iso[0]}-W{iso[1]:02d}" + (f"-{slug(city)}" if city else ""), "subject": subject, "preview": preview,
                "html": _track(_wrap(rows, preview, site, (city + " · " + kicker) if city else kicker), "weekly-" + slug(city) if city else "weekly"), "built": today_s, "city": city or ""}

    v2 = lambda c=None: build_weekly_v2(site, today, shows, tours, artists, slug, sales, pick, rel_dg, wanted, vote_link, weekly_picks, c, vote_pair, curated, (scene or {}).get("potw"))
    weekly = v2()
    weekly["editions"] = [v2(c) for c in (cities or [])]


    # ------------------------------------------------ artist alerts
    alerts = {}
    soon = (today - dt.timedelta(days=3)).isoformat()

    def add(name, item_id, row):
        a = alerts.setdefault(name, {"artist": name, "tag": f"Artist: {name}", "items": [], "rows": []})
        a["items"].append(_short(item_id))
        a["rows"].append(row)

    for t in tours:
        if t.get("added", "") >= soon and t["dates"]:
            where = ", ".join(sorted({x[1] for x in t["dates"]}))
            add(t["artist"], f"tour:{slug(t['artist'])}:{t['added']}",
                _datelist([(str(dt.date.fromisoformat(x[0]).day), dt.date.fromisoformat(x[0]).strftime("%b"), x[2], x[1],
                            link(f"artists/{slug(t['artist'])}.html")) for x in t["dates"][:10]]))
    # Artists who had no dates and now do (including artists people followed before they had a page).
    for x in new_dates or []:
        add(x["artist"], f"dates:{slug(x['artist'])}:{x['added']}",
            _datelist([(str(dt.date.fromisoformat(s_["date"]).day), dt.date.fromisoformat(s_["date"]).strftime("%b"), s_["venue"], s_["city"],
                        link(f"artists/{slug(x['artist'])}.html")) for s_ in x["shows"][:10]]))
    for n in news:
        if n["date"] >= soon and n.get("artist"):
            add(n["artist"], f"news:{n['slug']}",
                f'<tr><td style="padding:8px 32px"><a href="{link("news/" + n["slug"] + ".html")}" style="{FONT};font-size:16px;font-weight:bold;color:{INK};text-decoration:none">{e(n["title"])}</a>'
                f'<div style="margin-top:4px"><a href="{link("news/" + n["slug"] + ".html")}" style="{FONT};font-size:13px;font-weight:bold;color:{RED};text-decoration:none">Read more →</a></div></td></tr>')
    # Presales and on-sales in the next 3 days (Ticketmaster and the tour data), one alert row per sale.
    for x in sales:
        if x["when"].date() <= today + dt.timedelta(days=3):
            alerts.setdefault(x["artist"], {"artist": x["artist"], "tag": f"Artist: {x['artist']}", "items": [], "rows": []}).setdefault(
                "sale", f'{_sale_label(x)} starts {x["when"].strftime("%a %-d %b")}')
            add(x["artist"], f"sale:{slug(x['artist'])}:{x['kind']}:{x.get('name', '')}:{x['when'].isoformat()}",
                _datelist([(str(x["when"].day), x["when"].strftime("%b"), f"{_sale_label(x)}: {_sale_when(x)}",
                            ", ".join(x["cities"][:6]) + _how(x), x["url"] or link(f"artists/{slug(x['artist'])}.html"))]))
    if not sales:
        for s_ in tm:
            if s_.get("onsale") and today_s <= s_["onsale"][:10] <= (today + dt.timedelta(days=3)).isoformat():
                add(s_["artist"], f"onsale:{s_['id']}",
                    _datelist([(str(dt.date.fromisoformat(s_["onsale"][:10]).day), dt.date.fromisoformat(s_["onsale"][:10]).strftime("%b"),
                                f"Tickets on sale: {s_['city']}", f"Show {_fmt(s_['date'])} · {s_['venue']}", s_["url"] or link(f"artists/{slug(s_['artist'])}.html"))]))
    alert_list = []
    for name, a in alerts.items():
        pv = f"New {name} news on Live Louder."
        pic = photo(name)
        hero = (f'<tr><td style="padding:0"><img src="{e(pic)}" alt="{e(name)}" width="600" style="display:block;width:100%;max-width:600px;height:auto;border:0"></td></tr>' if pic else "")
        rows = (hero + f'<tr><td style="padding:26px 32px 4px"><div style="{FONT};font-size:12px;font-weight:bold;letter-spacing:2px;text-transform:uppercase;color:{RED}">You follow</div>'
                f'<div style="{HEAD};font-size:40px;line-height:1.05;color:{INK};text-transform:uppercase">{e(name)}</div>'
                f'<div style="{FONT};font-size:16px;line-height:1.5;color:{INK};margin-top:8px">There\'s news. Here\'s what\'s new:</div></td></tr>'
                + "".join(a["rows"][:6])
                + f'<tr><td style="padding:24px 32px 4px">{_button(f"See {name} dates and tickets", link(f"artists/{slug(name)}.html"))}</td></tr>')
        alert_list.append({"artist": name, "tag": a["tag"], "items": a["items"],
                           "subject": f"{name} tickets: {a['sale']}" if a.get("sale") else f"{name}: new on Live Louder",
                           "preview": (f"{name} tickets: {a['sale']}. Set a reminder." if a.get("sale") else pv), "html": _track(_wrap(rows, pv, site, "Artist alert"), "artist-alert")})

    d = out / "email"
    d.mkdir(parents=True, exist_ok=True)
    (d / "weekly.json").write_text(json.dumps(weekly))
    (d / "alerts.json").write_text(json.dumps({"built": today_s, "alerts": alert_list}))
    page = lambda h: f'<!doctype html><html><head><meta charset="utf-8"><meta name="robots" content="noindex"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Email preview</title></head><body style="margin:0">{h}</body></html>'
    (d / "weekly-preview.html").write_text(page(weekly["html"]))
    for ed in weekly.get("editions", []):
        (d / f"weekly-preview-{slug(ed['city'])}.html").write_text(page(ed["html"]))
    if alert_list:
        (d / "alert-preview.html").write_text(page(alert_list[0]["html"]))
    return weekly, alert_list


# ------------------------------------------------ Live Louder Weekly, v2 (Dec 2026): short, picked, visual
# One edition per city plus a national one. Top to bottom: photo strip + "Your week, sorted.", a short note in Mick's
# voice, 3 gigs worth your night (picked by taste in data/weekly_picks.json, written by the Wednesday weekly-picks task;
# picked from the data if that's missing), "Get in early" on-sales, the week's biggest new tour, the record pick,
# the Instagram vote (same pair as Wednesday's post), and one button to the city's weekend page.
def _crop(site, u, w, h):
    """Deezer photos are square; Netlify's image service crops them to a banner so every email app shows them right."""
    if not u: return ""
    if "dzcdn.net" in u:
        from urllib.parse import quote
        return f"{site}/.netlify/images?url={quote(u, safe='')}&w={w}&h={h}&fit=cover&position=top&fm=jpg&q=75"
    return u


def _btn(text, href, bg=None, fg="#fff"):
    return (f'<a href="{e(href)}" style="display:inline-block;background:{bg or RED};color:{fg};{FONT};font-size:15px;font-weight:bold;'
            f'text-decoration:none;padding:12px 20px;border-radius:6px">{e(text)}</a>')


def _kick(t, c=None):
    return f'<div style="{FONT};font-size:12px;font-weight:bold;letter-spacing:1.5px;text-transform:uppercase;color:{c or RED};margin-bottom:6px">{t}</div>'


def build_weekly_v2(site, today, shows, tours, artists, slug, sales, pick, rel_dg, wanted, vote_link, picks_file, city=None, vote_pair=None, curated=(), potw=None):
    link = lambda p: f"{site}/{p}"
    a_of = lambda n: artists.get(slug(n)) or {}
    photo = lambda n: a_of(n).get("photo", "")
    week_end = (today + dt.timedelta(days=7)).isoformat()
    today_s = today.isoformat()
    week_ago = (today - dt.timedelta(days=7)).isoformat()
    iso = today.isocalendar()
    wkey = f"{iso[0]}-W{iso[1]:02d}"
    mine = [s for s in shows if today_s <= s["date"] < week_end and (not city or s["city"] == city)]
    written = {}
    if (picks_file or {}).get("week") == wkey:
        written = (picks_file.get("cities") or {}).get(city or "national") or {}

    # --- 3 gigs: the written picks if they match real gigs this week, else picked from the data
    gigs = []
    for p_ in written.get("picks", [])[:3]:
        s_ = next((s for s in (mine if city else [s for s in shows if today_s <= s["date"] < week_end])
                   if slug(s["artist"]) == slug(p_.get("artist", "")) and s["date"] == p_.get("date")), None)
        if s_: gigs.append((s_, p_.get("line", "")))
    if len(gigs) < 3:
        used = {slug(g[0]["artist"]) for g in gigs}
        pool = [s for s in (mine if city else [s for s in shows if today_s <= s["date"] < week_end]) if slug(s["artist"]) not in used]
        pool.sort(key=lambda s: (not photo(s["artist"]), slug(s["artist"]) not in curated, -len(a_of(s["artist"]).get("shows", [])), s["date"]))
        for s_ in pool:
            if len(gigs) >= 3: break
            if slug(s_["artist"]) in {slug(g[0]["artist"]) for g in gigs}: continue
            bio = (a_of(s_["artist"]).get("bio") or "").split(". ")[0].strip()
            gigs.append((s_, (bio + ".") if bio and len(bio) < 160 else ""))
    # --- on-sales this week for this city (general on-sale first, one per act)
    ons, seen = [], set()
    for x in sorted([x for x in sales if x["when"].date() <= today + dt.timedelta(days=7) and (not city or city in x["cities"])],
                    key=lambda x: (x["kind"] == "Presale", x["when"])):
        if x["artist"] in seen: continue
        seen.add(x["artist"]); ons.append(x)
    ons = sorted(ons[:3], key=lambda x: x["when"])
    # --- the big one: the biggest tour announced in the last week (coming to this city, if there's one)
    fresh = [t for t in tours if t.get("added", "") >= week_ago and t["dates"] and photo(t["artist"])]
    if city and any(any(d[1] == city for d in t["dates"]) for t in fresh):
        fresh = [t for t in fresh if any(d[1] == city for d in t["dates"])]
    fresh.sort(key=lambda t: (-len(t["dates"]), slug(t["artist"]) not in curated))
    big = fresh[0] if fresh else None
    if big and ons and len(ons) > 1 and big["artist"] == ons[0]["artist"]: pass

    where = city or "Australia"
    hdr_pics = [photo(g[0]["artist"]) for g in gigs][:3]
    rows = ""
    if len(hdr_pics) == 3:
        rows += ('<tr><td style="padding:0"><table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr>'
                 + "".join(f'<td width="33%" style="padding:0"><img src="{e(_crop(site, u, 400, 380))}" alt="" width="200" style="display:block;width:100%;height:auto;border:0"></td>' for u in hdr_pics)
                 + '</tr></table></td></tr>')
    bits = [f"{len(gigs)} gigs worth your night"] + ([f"{len(ons)} on-sale{'s' if len(ons) != 1 else ''} to beat the queue"] if ons else []) + (["1 record"] if (pick or {}).get("record") else [])
    rows += (f'<tr><td style="background:{INK};padding:20px 24px 24px"><div style="{HEAD};font-size:44px;line-height:1;color:#fff">Your week, <span style="color:{RED}">sorted.</span></div>'
             f'<div style="{FONT};font-size:15px;color:#c9c5bd;margin-top:8px">{" · ".join(bits)}</div></td></tr>')
    if written.get("note"):
        rows += (f'<tr><td style="padding:26px 24px 4px"><div style="{FONT};font-size:17px;line-height:1.6;color:{INK}">{e(written["note"])}</div>'
                 f'<div style="{FONT};font-size:16px;font-weight:bold;color:{RED};margin-top:10px">— Mick</div></td></tr>')
    if gigs:
        rows += f'<tr><td style="padding:26px 24px 4px">{_kick("Worth your night")}<div style="{HEAD};font-size:30px;color:{INK}">{len(gigs)} gigs this week</div></td></tr>'
        for i, (s_, line) in enumerate(gigs, 1):
            d0 = dt.date.fromisoformat(s_["date"])
            when = d0.strftime("%a %-d %b") + (f", {dt.datetime.strptime(s_['time'], '%H:%M').strftime('%-I:%M%p').lower().replace(':00', '')}" if s_.get("time") else "")
            href = link(f"gig/{slug(s_['id'])}.html") if s_.get("id") else link(f"artists/{slug(s_['artist'])}.html")
            tix = s_.get("url") or href
            img = _crop(site, photo(s_["artist"]), 1104, 560)
            rows += (f'<tr><td style="padding:14px 24px 10px"><table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:{INK};border-radius:10px;overflow:hidden">'
                     + (f'<tr><td style="padding:0"><a href="{e(href)}"><img src="{e(img)}" alt="{e(s_["artist"])}" width="552" style="display:block;width:100%;height:auto;border:0;border-radius:10px 10px 0 0"></a></td></tr>' if img else "")
                     + f'<tr><td style="padding:18px 20px 20px"><div style="{FONT};font-size:12px;font-weight:bold;letter-spacing:1.5px;text-transform:uppercase;color:#ff8f7a">{i:02d} · {e(when)}</div>'
                     f'<a href="{e(href)}" style="{HEAD};font-size:34px;line-height:1.05;color:#fff;text-decoration:none;display:block;margin:6px 0 4px">{e(s_["artist"])}</a>'
                     f'<div style="{FONT};font-size:14px;color:#c9c5bd;margin-bottom:10px">{e(s_["venue"])}{", " + e(s_.get("suburb") or s_["city"]) if (s_.get("suburb") or s_["city"]) not in s_["venue"] else ""}</div>'
                     + (f'<div style="{FONT};font-size:16px;line-height:1.5;color:#f6f5f2;margin-bottom:16px">{e(line)}</div>' if line else "")
                     + f'{_btn("Tickets", tix)}</td></tr></table></td></tr>')
        n_all = len(mine) if city else len([s for s in shows if today_s <= s["date"] < week_end])
        rows += (f'<tr><td align="center" style="padding:8px 24px 26px"><a href="{link("gigs/" + slug(city) + ".html" if city else "gigs/index.html")}" '
                 f'style="{FONT};font-size:15px;font-weight:bold;color:{RED};text-decoration:none">All {n_all:,} gigs {"in " + e(city) if city else "around Australia"} this week →</a></td></tr>')
    if ons:
        when0 = ons[0]["when"]
        same = all(x["when"] == when0 for x in ons)
        head = (f'Set your alarm: {when0.strftime("%A")}, {when0.strftime("%-I:%M%p").lower().replace(":00", "")}' if same else "Set your alarms")
        lines = ""
        for x in ons:
            t_ = x["when"].strftime("%a %-I:%M%p").lower().replace(":00", "")
            t_ = t_[0].upper() + t_[1:]
            lines += (f'<tr><td style="padding:9px 0;border-top:1px solid #f2dc8f"><a href="{e(x.get("url") or link("on-sale.html"))}" style="color:{INK};text-decoration:none"><b>{e(x["artist"])}</b></a>'
                      f'<br><span style="color:#6b5a1e">{e(_sale_label(x))}</span></td><td align="right" style="padding:9px 0;border-top:1px solid #f2dc8f;white-space:nowrap"><b>{e(t_)}</b></td></tr>')
        rows += (f'<tr><td style="padding:0 24px 26px"><table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#fff3cd;border-radius:10px;border:2px solid #f2c94c"><tr><td style="padding:18px 20px">'
                 f'{_kick("⏰ Get in early", "#8a6100")}<div style="{HEAD};font-size:26px;color:{INK};margin:0 0 10px">{e(head)}</div>'
                 f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="{FONT};font-size:15px;color:{INK}">{lines}</table>'
                 f'<div style="margin-top:12px">{_btn("Set reminders", link("on-sale.html"), INK)}</div><div style="{FONT};font-size:12px;color:#6b5a1e;margin-top:8px">Times are Sydney time.</div></td></tr></table></td></tr>')
    if big:
        ds = [d for d in big["dates"] if not city or d[1] == city] or big["dates"]
        d0 = ds[0]
        line = (f'{e(big.get("tour") or "Australian tour")}. {len(big["dates"])} {"date" if len(big["dates"]) == 1 else "dates"} around the country, '
                f'{"including " + e(d0[2]) + " on " + dt.date.fromisoformat(d0[0]).strftime("%-d %B %Y") if city else "starting " + dt.date.fromisoformat(big["dates"][0][0]).strftime("%-d %B %Y")}.')
        rows += (f'<tr><td style="padding:0 24px 26px">{_kick("The big one")}<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr>'
                 f'<td width="44%" valign="top" style="padding-right:14px"><a href="{link("artists/" + slug(big["artist"]) + ".html")}"><img src="{e(_crop(site, photo(big["artist"]), 480, 440))}" alt="{e(big["artist"])}" width="230" style="display:block;width:100%;height:auto;border-radius:10px;border:0"></a></td>'
                 f'<td valign="top"><div style="{HEAD};font-size:30px;line-height:1.05;color:{INK}">{e(big["artist"])} {"is coming to " + e(city) if city else "is touring"}</div>'
                 f'<div style="{FONT};font-size:15px;line-height:1.5;color:{INK};margin:8px 0 12px">{line}</div>'
                 f'<a href="{link("artists/" + slug(big["artist"]) + ".html")}" style="{FONT};font-size:15px;font-weight:bold;color:{RED};text-decoration:none">All the dates →</a></td></tr></table></td></tr>')
    # Scene's Pick of the week: one up-and-coming Australian act, the same in every edition
    if potw:
        nx = next((s for s in sorted(a_of(potw["artist"]).get("shows", []), key=lambda s: (s["city"] != city, s["date"]))), None)
        rows += (f'<tr><td style="padding:0 24px 26px">{_kick("Scene · Pick of the week")}<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr>'
                 f'<td width="120" valign="top" style="padding-right:14px"><a href="{link("artists/" + potw["slug"] + ".html")}">{_img(photo(potw["artist"]), potw["artist"], 110, 110, potw["artist"])}</a></td>'
                 f'<td valign="top"><div style="{HEAD};font-size:26px;line-height:1.05;color:{INK}">{e(potw["artist"])}</div>'
                 f'<div style="{FONT};font-size:14px;line-height:1.5;color:{INK};margin:6px 0 10px">{e(potw["why"])}'
                 + (f' Next up: {e(nx["venue"])}, {e(nx["city"])}, {dt.date.fromisoformat(nx["date"]).strftime("%-d %b")}.' if nx else "") + '</div>'
                 f'<a href="{link("artists/" + potw["slug"] + ".html")}" style="{FONT};font-size:14px;font-weight:bold;color:{RED};text-decoration:none">Have a listen →</a></td></tr></table></td></tr>')
    r_ = (pick or {}).get("record") or {}
    if r_:
        hit = (rel_dg.get(f"{r_['artist']}|{r_['title']}") or {}).get("hit") or {}
        href = HEATHEN + quote_plus(f"{r_['artist']} {r_['title']}")
        txt = r_.get("text", "")
        txt = txt if len(txt) < 180 else txt[:170].rsplit(" ", 1)[0] + "…"
        rows += (f'<tr><td style="padding:0 24px 26px"><table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:{PAPER};border-radius:10px"><tr>'
                 f'<td width="140" valign="top" style="padding:16px"><a href="{href}">{_img(hit.get("cover", ""), r_["title"], 120, 120, r_["artist"])}</a></td>'
                 f'<td valign="top" style="padding:16px 18px 16px 0">{_kick("One for the record player")}'
                 f'<div style="{HEAD};font-size:24px;line-height:1.05;color:{INK}">{e(r_["artist"])} – {e(r_["title"])}</div>'
                 f'<div style="{FONT};font-size:14px;line-height:1.5;color:{INK};margin:6px 0 10px">{e(txt)}</div>'
                 f'<a href="{href}" style="{FONT};font-size:14px;font-weight:bold;color:{RED};text-decoration:none">Find it on vinyl →</a></td></tr></table></td></tr>')
    # This or that, a week-long loop: last week's result (a full week of comments, counted Thursday morning),
    # then this week's vote (posted last night) with the button to go and vote.
    vl = vote_link or {}
    _p = (today - dt.timedelta(days=7)).isocalendar()
    lwkey = f"{_p[0]}-W{_p[1]:02d}"
    cur = vl if vl.get("week") == wkey else {}
    prev = vl.get("prev") if (vl.get("prev") or {}).get("week") == lwkey else ({} if vl.get("week") != lwkey else vl)
    def _pair_of(saved, day):
        sp = (saved or {}).get("pair") or {}
        if sp.get("a") and sp.get("b"): return sp["a"], sp["b"]   # exactly what the post asked people to vote on
        return vote_pair(wanted, day) if (vote_pair and wanted) else None
    cell = lambda n, x, bg: (f'<td width="48%" align="center" valign="top" style="background:{bg};border-radius:8px;padding:14px 8px">'
                             + (f'<img src="{e(x["thumb"])}" alt="" width="110" height="110" style="display:block;margin:0 auto 10px;width:110px;height:110px;border-radius:6px;border:0">' if x.get("thumb") else "")
                             + f'<div style="{HEAD};font-size:20px;line-height:1.1;color:#fff">{n} · {e(x["title"])}</div><div style="{FONT};font-size:13px;color:#f1ddd8">{e(x["artist"])} · {x["year"]}</div></td>')
    result_html, LASTWK = "", "Last week's result"
    res, lpair = prev.get("results"), (_pair_of(prev, today - dt.timedelta(days=7)) if prev else None)
    if res and lpair and res.get("total", 0) >= 3:
        a, b = lpair
        n1, n2, tot = res["1"], res["2"], res["total"]
        p1 = round(100 * n1 / tot)
        win, wp = (a, p1) if n1 >= n2 else (b, 100 - p1)
        head = f"{wp}% picked {e(win['title'])}" if n1 != n2 else "Dead heat. You lot can't decide"
        bar = (f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="margin:6px 0 4px"><tr>'
               + (f'<td width="{p1}%" style="background:{RED};height:12px;border-radius:6px 0 0 6px;font-size:0;line-height:0">&nbsp;</td>' if p1 else "")
               + (f'<td width="{100 - p1}%" style="background:#5a5a5a;height:12px;border-radius:0 6px 6px 0;font-size:0;line-height:0">&nbsp;</td>' if p1 < 100 else "")
               + '</tr></table>')
        legend = (f'<div style="{FONT};font-size:13px;color:#c9c5bd">1 · {e(a["title"])} ({e(a["artist"])}): {p1}%'
                  f' &nbsp;·&nbsp; 2 · {e(b["title"])} ({e(b["artist"])}): {100 - p1}%</div>')   # percentages only, no vote count
        result_html = (f'{_kick(LASTWK, "#ff8f7a")}<div style="{HEAD};font-size:26px;line-height:1.1;color:#fff;margin:0 0 8px">{head}</div>{bar}{legend}'
                       + (f'<div style="margin-top:10px"><a href="{e(prev["url"])}" style="{FONT};font-size:13px;font-weight:bold;color:#ff8f7a;text-decoration:none">See the comments →</a></div>' if prev.get("url") else ""))
    pair = _pair_of(cur, today)
    vote_html = ""
    if pair:
        a, b = pair
        vurl = cur.get("url") or "https://www.instagram.com/livelouderau/"
        vote_html = (f'{_kick("This week: this or that", "#ff8f7a")}<div style="{HEAD};font-size:26px;color:#fff;margin:0 0 12px">Only one goes on the turntable</div>'
                     f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr>{cell(1, a, RED)}<td width="4%"></td>{cell(2, b, "#2a2a2a")}</tr></table>'
                     f'<div style="margin-top:14px" align="center">{_btn("Vote on Instagram →", vurl, "#fff", INK)}</div>'
                     f'<div align="center" style="{FONT};font-size:13px;color:#c9c5bd;margin-top:8px">Comment 1 or 2 on our post. Results in next week\'s email.</div>')
    if result_html or vote_html:
        sep = '<div style="border-top:1px solid #333;margin:18px 0 16px"></div>' if (result_html and vote_html) else ""
        rows += (f'<tr><td style="padding:0 24px 26px"><table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:{INK};border-radius:10px"><tr><td style="padding:18px 20px">'
                 f'{result_html}{sep}{vote_html}</td></tr></table></td></tr>')
    wk_href = link(f"gigs/{slug(city)}-this-weekend.html") if city else link("this-weekend.html")
    rows += f'<tr><td align="center" style="padding:4px 24px 30px">{_btn(f"Everything on in {where} this weekend" if city else "Everything on this weekend", wk_href)}</td></tr>'
    if city:
        rows += (f'<tr><td align="center" style="padding:0 24px 6px;{FONT};font-size:12px;color:{MUTED}">You\'re getting the {e(city)} edition. '
                 f'<a href="{link("weekly.html")}" style="color:{MUTED}">Change city</a></td></tr>')

    lead = [g[0]["artist"] for g in gigs][:2]
    if city:
        subject = f"{city} this week: " + (" and ".join(lead) if lead else "your gigs") + (f", plus {ons[0]['artist']} tickets" if ons else "")
    else:
        subject = "This week: " + (" and ".join(lead) if lead else "your gigs") + (f", plus {big['artist']} is touring" if big else "")
    preview = (written.get("note") or " · ".join(bits))[:140]
    kicker = f"{city + ' · ' if city else ''}Week of {today.day} {today.strftime('%b')}"
    return {"key": f"weekly-{wkey}" + (f"-{slug(city)}" if city else ""), "subject": subject, "preview": preview,
            "html": _track(_wrap(rows, preview, site, kicker), "weekly-" + slug(city) if city else "weekly"), "built": today_s, "city": city or ""}
