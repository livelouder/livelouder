#!/usr/bin/env python3
"""Read gigs from venue pages that have no structured event data, by finding the page's repeated
"event cards" (a block with one date, a title and usually a link), the way a person scans a gig list.

Used by fetch.py when a page gives no schema.org events. It's deliberately cautious:
  - a page must have at least MIN_CARDS cards that look alike (same kind of block), so a stray date
    in a footer or a news post never becomes a gig;
  - each card must have exactly one date, and a title that isn't a button, a date or a non-music
    event (trivia, markets, comedy...);
  - when the year isn't written, the date is taken as the next one after the page was fetched (only
    if that's within ~10 months), and a list whose dates jump around too much is dropped.
Anything it can't read confidently is left for Claude's venue task, which reads the page copy.
"""
import datetime as dt
import re
from collections import defaultdict

from bs4 import BeautifulSoup, NavigableString

MIN_CARDS = 3
MONTHS = {"jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6, "jul": 7, "aug": 8, "sep": 9, "sept": 9,
          "oct": 10, "nov": 11, "dec": 12}
MON = r"(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
WD = r"(?:mon|tue|tues|wed|thu|thur|thurs|fri|sat|sun)[a-z]*\.?,?"
DATE_RXS = [
    # Sat 5 Dec 2026 / 5th December / 05 DEC
    re.compile(r"(?<![\d/])(\d{1,2})(?:st|nd|rd|th)?(?:\s+of)?[\s.\-/]+" + MON + r"\b\.?,?(?:[\s,]+'?(20\d\d|\d\d)\b)?", re.I),
    # December 5, 2026 / Dec 5th
    re.compile(r"\b" + MON + r"\.?\s+(\d{1,2})(?:st|nd|rd|th)?\b(?!:)(?:,?\s+(20\d\d))?", re.I),
    # 2026-12-05
    re.compile(r"\b(20\d\d)-(\d\d)-(\d\d)\b"),
    # 05/12/2026, 5.12.26 (Australian order: day first)
    re.compile(r"(?<![\d/.])(\d{1,2})[/.](\d{1,2})[/.](20\d\d|\d\d)(?![\d/.])"),
]
TIME_RX = re.compile(r"\b(\d{1,2})(?:[:.](\d\d))?\s*(am|pm)\b|\b([01]?\d|2[0-3]):([0-5]\d)\b(?!\s*(?:am|pm))", re.I)
GENERIC_TITLE = re.compile(r"^(?:buy|book|get|more|view|see|find out|read|learn|click|info|details|tickets?|rsvp|register|"
                           r"add (?:this )?(?:event )?to (?:your )?(?:calendar|cal)|google calendar|ical|more details|full details|event details|cancel+ed|postponed|rescheduled|new date|join (?:the )?wait ?list|wait ?list|selling fast|on sale|"
                           r"few tickets|last tickets|limited|special guests?|support|doors|"
                           r"sold out|free|share|add to|reserve|enquire|menu|home|events?|what'?s on|gig guide|"
                           r"upcoming|calendar|live music|this week|next week|today|tonight|load more|show more|all ages|18\+|"
                           r"lic|licensed|(?:mon|tue|wed|thu|fri|sat|sun)[a-z]*|\d+)"
                           r"(?:\s+\S+){0,2}\s*[!.:>»]*$", re.I)
SKIP_TAGS = ("script", "style", "noscript", "svg", "header", "footer", "nav", "form", "select", "button", "iframe")
BLOCK_TAGS = ("div", "li", "article", "section", "tr", "a", "dl", "figure")


def _text(el):
    return re.sub(r"\s+", " ", el.get_text(" ", strip=True))


def find_dates(text, fetched):
    """All distinct dates in a piece of text, as (date, has_year)."""
    out = []
    for i, rx in enumerate(DATE_RXS):
        for m in rx.finditer(text):
            try:
                if i == 0:
                    d, mon, y = int(m.group(1)), MONTHS[m.group(2).lower()[:4] if m.group(2).lower()[:4] == "sept" else m.group(2).lower()[:3]], m.group(3)
                elif i == 1:
                    mon, d, y = MONTHS[m.group(1).lower()[:3]], int(m.group(2)), m.group(3)
                elif i == 2:
                    y, mon, d = m.group(1), int(m.group(2)), int(m.group(3))
                else:
                    d, mon, y = int(m.group(1)), int(m.group(2)), m.group(3)
                if y and len(y) == 2:
                    y = "20" + y
                if y:
                    day = dt.date(int(y), mon, d)
                else:
                    day = dt.date(fetched.year, mon, d)
                    if day < fetched - dt.timedelta(days=2):
                        day = dt.date(fetched.year + 1, mon, d)
                out.append((day, bool(y), m.start(), m.end()))
            except (ValueError, KeyError):
                continue
    seen, uniq = set(), []
    for d in sorted(out, key=lambda x: x[2]):
        if d[0] not in seen:
            seen.add(d[0])
            uniq.append(d)
    return uniq


def _sig(el):
    cls = " ".join(sorted(c for c in (el.get("class") or []) if not re.search(r"\d", c)))
    return f"{el.name}.{cls}"


def _ok_title(c):
    c = re.sub(r"\s+", " ", c).strip(" -–|:•,>")
    if not (3 <= len(c) <= 120) or not re.search(r"[A-Za-z]{3}", c):
        return ""
    if GENERIC_TITLE.match(c) or c.startswith("@") or re.match(r"^\$|^from \$|^\d+(\.\d+)?\s*(am|pm)", c, re.I):
        return ""
    if TIME_RX.fullmatch(c.strip()) or re.fullmatch(r"(doors|show|start)s?.*\d.*", c, re.I):
        return ""
    if find_dates(c, dt.date.today()):
        stripped = c
        for rx in DATE_RXS:
            stripped = rx.sub(" ", stripped)
        stripped = TIME_RX.sub(" ", stripped)
        stripped = re.sub(r"(?i)\b" + WD.rstrip(r"\.?,?") + r"\b\.?,?", " ", stripped)
        stripped = re.sub(r"\s+", " ", stripped).strip(" -–|:•,>")
        if stripped == c or not (3 <= len(stripped) <= 120) or GENERIC_TITLE.match(stripped) or not re.search(r"[A-Za-z]{3}", stripped):
            return ""
        return stripped
    return c


def _title(card, date_spans, text):
    """The act / event name: a heading, then a 'title'-ish element, then link text, then the first
    sensible line of the card's text."""
    strong = [_text(h) for h in card.find_all(["h1", "h2", "h3", "h4", "h5", "h6"])]
    strong += [_text(el) for el in card.find_all(attrs={"class": re.compile(r"title|name|heading|headline|artist|\bh[1-6]\b", re.I)})
               if el.name != "img"]
    weak = sorted((_text(a) for a in card.find_all("a")), key=len, reverse=True)
    weak += [re.sub(r"\.(png|jpe?g|gif|webp)$", "", img.get("alt", ""), flags=re.I) for img in card.find_all("img")
             if len(img.get("alt", "")) > 3 and not re.search(r"\.(png|jpe?g|gif|webp)$", img.get("alt", ""), re.I)]
    weak += [l for l in card.get_text("\n").split("\n")]
    for c in strong:
        t = _ok_title(c)
        if t:
            return t
    for c in weak:
        t = _ok_title(c)
        # a sentence from a description isn't a title
        if t and not (len(t) > 60 and len(re.findall(r"\b[a-z]{3,}\b", t)) >= 6):
            return t
    return ""


def _time(text, date_end):
    after = text[date_end:date_end + 80]
    for chunk in (after, text):
        m = re.search(r"(?:doors|show|starts?|from|@|at)?\s*" + TIME_RX.pattern, chunk, re.I)
        if m:
            g = m.groups()[-5:]
            if g[0]:
                h = int(g[0]) % 12 + (12 if g[2].lower() == "pm" else 0)
                return f"{h:02d}:{g[1] or '00'}"
            if g[3]:
                return f"{int(g[3]):02d}:{g[4]}"
    return ""


def squarespace(soup, base, urljoin):
    """Squarespace event lists (class "eventlist-event"): the page states the exact date and time."""
    out = []
    for ev in soup.select("article.eventlist-event"):
        if "eventlist-event--past" in (ev.get("class") or []):
            continue
        t = ev.select_one(".eventlist-title")
        d = ev.select_one("time.event-date[datetime]")
        if not t or not d:
            continue
        try:
            day = dt.date.fromisoformat(d["datetime"][:10])
        except ValueError:
            continue
        tm = ev.select_one("time.event-time-24hr") or ev.select_one("time.event-time-12hr") or ev.select_one(".event-time-localized-start")
        hhmm = ""
        if tm:
            m = re.search(r"(\d{1,2}):(\d\d)\s*(am|pm)?", _text(tm), re.I)
            if m:
                h = int(m.group(1))
                if m.group(3):
                    h = h % 12 + (12 if m.group(3).lower() == "pm" else 0)
                hhmm = f"{h:02d}:{m.group(2)}"
        links = []
        a = ev.select_one("a.eventlist-title-link") or ev.find("a", href=True)
        if a and a.get("href"):
            links.append(urljoin(base, a["href"]))
        for x in ev.find_all("a", href=True):
            u = urljoin(base, x["href"]).split("#")[0]
            if u.startswith("http") and u not in links:
                links.append(u)
        out.append({"title": _text(t), "date": day, "has_year": True, "time": hhmm, "links": links, "text": _text(ev)[:300]})
    return out


def cards_from(html, base, fetched, link_kind, urljoin):
    """[{artist_title, date, time, links: [...], text}] for the page's event cards, or [] if it doesn't look like a gig list."""
    soup = BeautifulSoup(html, "lxml")
    sq = squarespace(soup, base, urljoin)
    if sq:
        return sq
    for t in soup(SKIP_TAGS):
        t.decompose()
    body = soup.body or soup
    # smallest blocks holding exactly one date
    minimal = []
    for el in body.find_all(BLOCK_TAGS):
        txt = _text(el)
        if not (6 <= len(txt) <= 700):
            continue
        ds = find_dates(txt, fetched)
        if len(ds) != 1:
            continue
        if any(len(find_dates(_text(ch), fetched)) == 1 for ch in el.find_all(BLOCK_TAGS, recursive=False)):
            continue  # a child already holds it
        minimal.append((el, ds[0]))
    # grow each to the biggest block that still holds only that one date (the "card")
    cards = []
    for el, d in minimal:
        card = el
        while card.parent is not None and card.parent.name in BLOCK_TAGS:
            ptxt = _text(card.parent)
            if len(ptxt) > 900 or len(find_dates(ptxt, fetched)) != 1:
                break
            card = card.parent
        cards.append((card, d))
    # de-duplicate (two minimal blocks can grow into the same card)
    uniq, seen = [], set()
    for card, d in cards:
        if id(card) not in seen:
            seen.add(id(card))
            uniq.append((card, d))
    groups = defaultdict(list)
    for card, d in uniq:
        groups[_sig(card)].append((card, d))
    best = max(groups.values(), key=len) if groups else []
    if len(best) < MIN_CARDS:
        return []
    out = []
    for card, (day, has_year, s, e) in best:
        txt = _text(card)
        if re.search(r"\b(cancel+ed|postponed)\b", txt, re.I):
            continue
        title = _title(card, (s, e), txt)
        links = []
        if card.name == "a" and card.get("href"):
            links.append(urljoin(base, card["href"]))
        for a in card.find_all("a", href=True):
            u = urljoin(base, a["href"]).split("#")[0]
            if u.startswith("http") and u not in links:
                links.append(u)
        out.append({"title": title, "date": day, "has_year": has_year, "time": _time(txt, e), "links": links, "text": txt[:300]})
    # sanity: a gig list runs forward in time (allow a few out of order, e.g. featured shows first)
    days = [c["date"] for c in out]
    backwards = sum(1 for a, b in zip(days, days[1:]) if b < a - dt.timedelta(days=1))
    if backwards > max(1, len(days) // 4):
        return []
    return out
