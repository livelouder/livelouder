"""Sorts the names that come in with gigs into real artists, tribute acts and events.

Gig sources often put the show's name where the artist should be ("A Christmas Concert",
"NYE 2026", "Aussietallica Live at The Golden Vine Hotel"). This module:
  - tidies a name ("X live at Y" -> "X", "X || 6 FEB 6:00pm" -> "X", "Harry Manx (Canada)" -> "Harry Manx")
  - decides its kind: "artist", "tribute" or "event"
  - merges spelling variants of the same act ("Björn Again" / "Bjorn Again")

Decisions that have been checked by hand live in data/artist_kinds.json and always win over the rules:
  {"rename": {"old name": "new name"}, "event": [...], "tribute": [...], "artist": [...]}
Names are matched by slug, so case and punctuation don't matter.
Events still appear in the gig guide; they just aren't treated as artists (no A-Z tile, not followable,
not in the sitemap, and their page is hidden from search engines).
"""
import json
import re
import unicodedata
from pathlib import Path


def _slug(s):
    s = unicodedata.normalize("NFKD", s.replace("ı", "i").replace("ø", "o").replace("Ø", "O")).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", s.lower().replace("&", "and").replace("'", "").replace("’", "")).strip("-")


# ---- tidying a name
_PLACE = r"(?:nz|uk|us|usa|jpn|japan|canada|scotland|ireland|iran|melb|melbs|bris|perth|geelong|adelaide|nashville|vic|nsw|qld|sa|wa|nt|tas|act|nz/uk|uk/nz|from the uk|live)"
_TIDY = [
    (re.compile(r"\s*\|\|.*$"), ""),                                         # "LONG WAY TO THE TOP || 4 FEB 6:00pm"
    (re.compile(r"^FREE ENTRY\*\*\s*", re.I), ""),
    (re.compile(r"\s*\(Front Bar\)$", re.I), ""),
    (re.compile(r"^MWIJF\s*-\s*", re.I), ""),                                 # Melbourne Women's Int. Jazz Festival prefix
    (re.compile(r"\s*\(live\)\s*", re.I), " "),
    (re.compile(r"\s+live (?:at|in|@)\s+.*$", re.I), ""),                    # "Monstr live at The Golden Vine Hotel Bendigo"
    (re.compile(r"\s*\(" + _PLACE + r"\)(?=\s|$).*$", re.I), ""),           # "Harry Manx (Canada) Victor Harbor Town Hall"
    (re.compile(r"\s+(?:20\d\d)$"), ""),                                    # "Big Day Shout 2027"
    (re.compile(r"\s+\d+(?:st|nd|rd|th) &?$", re.I), ""),                   # "Lee Asher 29Th &"
    (re.compile(r"\s+(?:presents?|pres\.?)$", re.I), ""),
    (re.compile(r"\s*[,&+]\s*$"), ""),
]

# ---- deciding the kind (only for names not decided by hand)
EVENT_RX = re.compile(
    r"christmas|xmas|\bcarols?\b|\bnye\b|\bnyd\b|new year|\bfundraiser|\bopen mic|\btrivia\b|karaoke|\bbingo\b|talent show|"
    r"\bshowcase\b|\braffle|\bparty\b|\bcelebration\b|\bmix ?tape\b|\bfestival\b|\bfest\b|\bconcert\b(?! band)|sing-?a-?long|\bsip (?:&|and) sing|"
    r"\bsessions?\b|\bjam (?:night|session)|\bblues jam\b|^jam$|\ba night\b|\bnight$|\bnight (?:of|with|out|at)\b|^\w+ night$|\bnights$|\blaunch\b|wrestling|\bline danc|\bdance class|\btakeover\b|\brave\b|\bspecial\b|"
    r"\bseries\b|\bweekender\b|anniversary|birthday|\bannual\b|\brecital\b|\bspectacular\b|\bhappy hour\b|\bcabaret\b|\bdisco\b|"
    r"\bclub classics\b|\bsundays\b|\bmondays\b|\btuesdays\b|\bwednesdays?\b|\bthursdays\b|\bfridays\b|\bsaturdays\b|\bbrunch\b|"
    r"\bdinner\b|\blunch\b|\bpicnic\b|\bgala\b|\bhalloween\b|\bvalentine|\beaster\b|\bmardi gras\b|\bcountdown\b|#\d|\bvol\.? ?\d|"
    r"\bpart [ivx]+$|\b(?:courses?|workshop|class)\b|\bcomp\b|\bawards?\b|\bmarket\b|"
    r"\bend of (?:year|term)\b|\bkids?'? (?:disco|show|concert)|\bfor kids\b|\bschool\b|\bconservatorium\b|\bstudents?\b|\bprom\b|\bproms\b|\bvariety\b|\bmusicals?\b",
    re.I)
# Not gigs at all (Dec 2026: "Happy Hour", a kids' disco, expos and a leadership breakfast were getting into the guide).
# These are dropped from the gig guide whatever source they came from. Kept narrow on purpose: whole phrases only, so acts
# like Swimming Paul, The Milk Carton Kids or Eric Church are never caught. Names can also be listed by hand in
# data/artist_kinds.json under "not_gig".
NOT_GIG_RX = re.compile(
    r"\bhappy hours?\b|\bkid'?s'? disco\b|\bkids? (?:party|club|craft)\b|\bexpo\b|\bconference\b|\bseminar\b|\bnetworking\b|"
    r"\b(?:leadership|business|networking|networking) breakfast\b|\bpro[- ]?wrestling\b|\bwrestling (?:league|live|show)\b|"
    r"\b(?:beginners?'?|ukulele|guitar|piano|dance|line danc\w*|singing|drum(?:ming)?|salsa|swing dance) (?:course|class|classes|lessons?|workshop)s?\b|"
    r"^[a-z0-9]+(?:_[a-z0-9]+)+$|\bheader_no_text\b|\.(?:jpe?g|png|webp)$|\bsuper bowl\b|^start your own business$|\bhyrox\b|^the big meet$|^national media$|\bcareers? expo\b|\bjobs? fair\b|^(?:to be announced|tba|tbc|tbd)$|\bcocktail (?:trail|masterclass|class)\b|\bplate race\b|\brace (?:day|weekend|meeting)\b|\btrivia\b|\bkaraoke\b|\bbingo\b|\bquiz night\b|"
    r"\bmeat tray\b|\bmembers'? (?:draw|raffle)\b|\braffle\b|\bsound bath\b|\byoga\b|\bmeditation\b|\bbook club\b|\bopen day\b|\bAGM\b|"
    r"\bfranchis(?:e|ing)\b|\bspeed dating\b|\b(?:paint|sip) (?:and|&|n'?) (?:sip|paint)\b|\bcomedy (?:night|show|gala|debate)\b|"
    r"\bstand-?up comedy\b|\bmagic show\b|\bstory ?time\b|^gallery bar$|^front bar$|^beer garden$|\bpokies\b|\bkeno\b|"
    r"\bink (?:&|and|n) drink\b|\bflash day\b|\bon canvas\b|\blibrary\b|\((?:intermediate|beginners?|advanced)\)|\bterm (?:one|two|three|four|[1-4])\b|"
    r"\bdance (?:&|and) cheer\b|\btattoo (?:expo|convention|festival)\b|\bhorror con\b|\bcomic con\b|\bconversations #\d",
    re.I)


def not_a_gig(name, by_hand=()):
    n = re.sub(r"\s+", " ", (name or "").strip())
    return bool(NOT_GIG_RX.search(n)) or _slug(n) in by_hand


TRIBUTE_RX = re.compile(
    r"tribute|\bexperience\b|\b(?:the )?(?:music|songs|hits) of\b|\bplays the songs\b|\bstory\b|\bperforms?\b|\bplays\b|"
    r"\bforever\b|\brevival\b|\brevivial\b|\blegends? of\b|\bgreatest hits\b|\bsalute\b|\bhonou?ring\b|\bremembering\b|"
    r"\bcelebrating\b|\bsings\b|\bthe \w+ show$|^the australian |^australian \w+ show$|\bshow$|\bvs\.? |\breborn\b|\bultimate\b|"
    r"\bgunfighter ballads\b|\bsongbook\b|\bcollection\b|\breimagined\b",
    re.I)


class Sorter:
    def __init__(self, root):
        p = Path(root) / "data" / "artist_kinds.json"
        d = json.loads(p.read_text()) if p.exists() else {}
        self.rename = {_slug(k): v for k, v in d.get("rename", {}).items()}
        self.kind = {}
        for k in ("event", "tribute", "artist"):
            for n in d.get(k, []):
                self.kind[_slug(n)] = k
        self.counts = {"renamed": 0, "event": 0, "tribute": 0, "merged": 0}

    def tidy(self, name):
        n = re.sub(r"\s+", " ", (name or "").strip())
        if _slug(n) in self.rename:
            return self.rename[_slug(n)]
        for rx, rep in _TIDY:
            m = rx.sub(rep, n).strip()
            if m and len(m) >= 2:
                n = m
        return self.rename.get(_slug(n), n)

    def kind_of(self, name):
        k = self.kind.get(_slug(name))
        if k:
            return k
        if EVENT_RX.search(name):
            return "tribute" if TRIBUTE_RX.search(name) and not re.search(r"christmas|xmas|\bnye\b|new year|fundraiser", name, re.I) else "event"
        if TRIBUTE_RX.search(name):
            return "tribute"
        return "artist"

    @staticmethod
    def key(name):
        """Two names with the same key are the same act."""
        s = _slug(name)
        s = re.sub(r"^the-", "", s)
        s = re.sub(r"-(?:show|experience|tribute-show|tribute)$", "", s)
        return s.replace("-", "")

    def apply(self, shows, slug_fn=None):
        """Tidies every show's artist name in place, merges variants, and returns {slug: kind}
        (keyed with the site's own slug function, so the build can look kinds up by artist slug)."""
        slug_fn = slug_fn or _slug
        for s in shows:
            new = self.tidy(s["artist"])
            if new != s["artist"]:
                s["artist_raw"] = s["artist"]
                s["artist"] = new
                self.counts["renamed"] += 1
        # merge variants: the most-used spelling wins
        by_key = {}
        for s in shows:
            by_key.setdefault(self.key(s["artist"]), {}).setdefault(s["artist"], 0)
            by_key[self.key(s["artist"])][s["artist"]] += 1
        best = {k: max(v.items(), key=lambda x: (x[1], -len(x[0])))[0] for k, v in by_key.items()}
        for s in shows:
            b = best[self.key(s["artist"])]
            if b != s["artist"]:
                s["artist"] = b
                self.counts["merged"] += 1
        kinds = {}
        for s in shows:
            k = slug_fn(s["artist"])
            if k not in kinds:
                kinds[k] = self.kind_of(s["artist"])
                if kinds[k] in self.counts:
                    self.counts[kinds[k]] += 1
        return kinds
