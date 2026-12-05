"""How to get into each kind of presale in Australia, matched by the presale's name.

Each entry was checked against the company's own help or sign-up page (December 2026). Used on the
On sale page, the home page sales strip, the presales guide (/presales) and the reminder emails.
Add new kinds here as they turn up: build.py prints presale names that don't match anything.
"""
import re

# match: regex on the presale name (lower case). who: who can get in. how: what to do. url/link: where to sign up.
GUIDE = [
    {"id": "frontier", "match": r"frontier|chugg",
     "title": "Frontier Members", "who": "Free to join",
     "how": "Join Frontier Members. Each member gets their own presale code, shown on the tour page when you're signed in. Covers Frontier Touring and Chugg Entertainment tours.",
     "url": "https://www.frontiertouring.com/help/presaleinformation", "link": "Join Frontier Members"},
    {"id": "livenation", "match": r"live ?nation|my live nation",
     "title": "Live Nation", "who": "Free to join",
     "how": "Make a free My Live Nation account and be signed in when the presale starts. Usually no code needed.",
     "url": "https://www.livenation.com.au/faq", "link": "Sign up with Live Nation"},
    {"id": "secretsounds", "match": r"secret sounds",
     "title": "Secret Sounds", "who": "Free to join",
     "how": "Register for a free Secret Sounds account (or sign up on the tour page) and use the presale link they email you. No code needed.",
     "url": "https://secretsounds.com/register", "link": "Register with Secret Sounds"},
    {"id": "teg", "match": r"\bteg\b|teg live|teg dainty",
     "title": "TEG Live", "who": "Free to join",
     "how": "Join the TEG Live mailing list to get each presale's early-access email.",
     "url": "https://arep.co/m/subscribe-to-teg-live", "link": "Join the TEG Live list"},
    {"id": "dal", "match": r"destroy all lines",
     "title": "Destroy All Lines", "who": "Free to join",
     "how": "Sign up for the presale on the tour's page at Destroy All Lines. If the link doesn't arrive, they'll send it if you contact them.",
     "url": "https://www.destroyalllines.com", "link": "Destroy All Lines tours"},
    {"id": "untitled", "match": r"untitled",
     "title": "Untitled Group", "who": "Free to join",
     "how": "Sign up for the presale on the tour's page at Untitled Group before it starts.",
     "url": "https://www.untitledgroup.com.au", "link": "Untitled Group tours"},
    {"id": "telstra", "match": r"telstra",
     "title": "Telstra Plus", "who": "Telstra customers",
     "how": "For Telstra customers (18+ with an active Telstra service). Join Telstra Plus for free with your Telstra ID, then buy through Telstra Plus Tickets during the presale.",
     "url": "https://www.telstra.com.au/plus/tickets", "link": "Telstra Plus tickets"},
    {"id": "vodafone", "match": r"vodafone",
     "title": "Vodafone", "who": "Vodafone mobile customers",
     "how": "For Vodafone mobile customers. Get your presale code from Vodafone's ticket page, then enter it on the ticket seller's site.",
     "url": "https://www.vodafone.com.au/ticket", "link": "Vodafone presales"},
    {"id": "mastercard", "match": r"mastercard|priceless",
     "title": "Mastercard", "who": "Mastercard holders",
     "how": "For Mastercard holders. Buy during the presale and pay with your Mastercard. Details on Priceless.",
     "url": "https://www.priceless.com/music", "link": "Mastercard presales"},
    {"id": "amex", "match": r"amex|american express",
     "title": "American Express", "who": "Amex Card Members",
     "how": "For American Express Card Members. Buy during the presale and pay with your Amex card.",
     "url": "https://www.americanexpress.com/en-au/credit-cards/membership-benefits/entertainment-experiences/", "link": "Amex presales"},
    {"id": "ticketmaster", "match": r"ticketmaster|verified fan",
     "title": "Ticketmaster", "who": "Ticketmaster account holders",
     "how": "Ticketmaster emails an access link to eligible account holders. Make sure you have a Ticketmaster account and follow the artist there.",
     "url": "https://help.ticketmaster.com.au/hc/en-au/articles/20924656446993", "link": "Ticketmaster presale help"},
    {"id": "artist", "match": r"artist|fan ?club|official|album|pre-?order|mailing list",
     "title": "Artist presale", "who": "The artist's fans",
     "how": "Sign up to the artist's own mailing list or fan club on their official website. Some artists use a presale sign-up on the ticket seller's site instead, and you have to sign up before it closes.",
     "url": "", "link": ""},
    {"id": "venue", "match": r"venue|hall|theatre|hotel|arena|club",
     "title": "Venue presale", "who": "The venue's mailing list",
     "how": "Join the venue's email list on its website. Venues email their presale link to subscribers.",
     "url": "", "link": ""},
]
_RX = [(g, re.compile(g["match"], re.I)) for g in GUIDE]


def help_for(name):
    """The guide entry for a presale name, or None if it isn't one we know."""
    n = (name or "").strip()
    for g, rx in _RX:
        if rx.search(n):
            return g
    return None


def unknown(names):
    """Presale names that don't match any entry (printed by the build, so new kinds can be added)."""
    return sorted({n for n in names if n and n.lower() not in ("presale",) and not help_for(n)})
