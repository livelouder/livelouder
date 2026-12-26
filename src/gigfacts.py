"""Facts about a gig that people filter by: can under-18s go, is it free, and where to find safe resale.

Age, most reliable first:
  1. what the listing says ("all ages", "18+")
  2. the venue's own rules from our venue guides (data/venue_guides.json)
  3. venue types that are normally all ages for concerts (arenas, theatres, town halls, parks); marked as "usually"
Codes: "a" all ages (listing or venue says), "g" under-18s with a parent or guardian, "u" usually all ages (venue type),
"18" 18+, "" unknown. Anything not from the listing is shown as a guide, with "check the ticket page".

Resale: the official fan-to-fan resale for the ticket seller (checked December 2026). Resale prices are capped by
law in some states, and buying from social media posts is the most common ticket scam in Australia.
"""
import re

ALL_RX = re.compile(r"\ball[ -]ages\b|\bu18s?\b|under[ -]?18s? (?:welcome|allowed|can)|family[ -]friendly|kids welcome", re.I)
ADULT_RX = re.compile(r"\b18 ?\+|\bover 18s?\b|\bR18\b|adults only|strictly 18", re.I)
FREE_RX = re.compile(r"\bfree (?:entry|gig|show|event|admission|concert)\b|\bentry is free\b|\bno cover\b|\bfree$|^free entry|\bFREE ENTRY\b", re.I)
VENUE_ALL_RX = re.compile(r"arena|stadium|entertainment cent|showground|amphitheatre|music bowl|\bbowl\b|\bpark\b|gardens|forecourt|town hall|"
                          r"civic cent|concert hall|opera house|performing arts|arts cent|\bqpac\b|hamer hall|theatre|theater|library|church|cathedral", re.I)
PUB_RX = re.compile(r"hotel|\bpub\b|tavern|\bbar\b|brewing|brewery|\binn\b|club\b|lounge|saloon|wine", re.I)


def guide_age(text):
    t = (text or "").lower()
    if not t:
        return ""
    if re.search(r"\ball ages\b", t) and "most shows are 18" not in t:
        return "a"
    if re.search(r"under-?18s?[^.]*(?:parent|guardian|responsible adult)", t):
        return "g"
    if re.search(r"most shows are 18|18\+ only|strictly 18|over-?18s? only", t):
        return "18"
    return ""


def age_of(s, guide_text=""):
    txt = " ".join(str(s.get(k) or "") for k in ("artist_raw", "artist", "info"))
    if ALL_RX.search(txt):
        return "a"
    if ADULT_RX.search(txt):
        return "18"
    g = guide_age(guide_text)
    if g:
        return g
    v = s.get("venue") or ""
    if VENUE_ALL_RX.search(v) and not PUB_RX.search(v):
        return "u"
    return ""


AGE_LABEL = {"a": "All ages", "g": "Under-18s with a parent", "u": "Usually all ages", "18": "18+"}


def is_free(s):
    txt = " ".join(str(s.get(k) or "") for k in ("artist_raw", "artist", "info"))
    return bool(FREE_RX.search(txt))


# Official fan-to-fan resale by ticket seller (matched on the ticket link's host).
RESALE = [
    (r"ticketek", "Ticketek Marketplace", "https://marketplace.ticketek.com.au",
     "Ticketek's own resale. Tickets are checked, and resale prices are capped at the original price."),
    (r"ticketmaster", "Ticketmaster Resale", "",
     "Look for resale tickets on the show's Ticketmaster page. Ticketmaster checks every resale ticket."),
    (r"oztix", "Tixel", "https://tixel.com/au",
     "Oztix's resale partner. Tickets are checked and prices are capped at 10% above the original price."),
]


def resale_for(url):
    u = (url or "").lower()
    if "ticketek.co.nz" in u:   # the Marketplace link below is Australia's
        return None
    for rx, name, link, how in RESALE:
        if re.search(rx, u):
            return {"name": name, "url": link or url, "how": how}
    return None
