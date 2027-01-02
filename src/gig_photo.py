"""Add a picture Mick has approved for an act on the site (tasks/email/gig_emails.md, step 4).

  python3 src/gig_photo.py <picture file> "<act, as listed on the site>" "<photographer, or empty>"

Saves a resized JPEG in src/img/gigs/ with no hidden data (location, phone, author) and lists it in data/gig_photos.json.
The act's page, gig pages and lists then use it. Running it again for the same act replaces the picture."""
import datetime as dt
import hashlib
import json
import pathlib
import re
import sys
from zoneinfo import ZoneInfo

from PIL import Image, ImageOps

ROOT = pathlib.Path(__file__).resolve().parent.parent
MAX = 1000


def slug_of(name):   # the same as slug() in build.py
    return re.sub(r"[^a-z0-9]+", "-", name.lower().replace("&", "and").replace("'", "")).strip("-") or "x"


def main(src, artist, credit=""):
    im = ImageOps.exif_transpose(Image.open(src))
    if min(im.size) < 300:
        sys.exit(f"Too small to look good ({im.size[0]}x{im.size[1]}): ask for a bigger one")
    if im.mode in ("RGBA", "LA", "P"):   # see-through parts go white, not black
        im = im.convert("RGBA")
        bg = Image.new("RGB", im.size, "white")
        bg.paste(im, mask=im.getchannel("A"))
        im = bg
    im = im.convert("RGB")
    im.thumbnail((MAX, MAX), Image.LANCZOS)
    clean = Image.new("RGB", im.size)
    clean.paste(im)   # pixels only: nothing hidden comes along
    folder = ROOT / "src/img/gigs"
    folder.mkdir(parents=True, exist_ok=True)
    tmp = folder / "_new.jpg"
    clean.save(tmp, "JPEG", quality=82, optimize=True, progressive=True)
    # The name changes with the picture, so browsers never keep showing an old one
    name = f"{slug_of(artist)}-{hashlib.sha256(tmp.read_bytes()).hexdigest()[:8]}.jpg"
    tmp.rename(folder / name)
    listing = ROOT / "data/gig_photos.json"
    rows = json.loads(listing.read_text()) if listing.exists() else []
    for old in [x for x in rows if slug_of(x["artist"]) == slug_of(artist)]:
        rows.remove(old)
        if old["photo"] != name:
            (folder / old["photo"]).unlink(missing_ok=True)
    rows.append({"artist": artist, "photo": name, "credit": credit.strip(),
                 "added": dt.datetime.now(ZoneInfo("Australia/Sydney")).date().isoformat()})
    listing.write_text(json.dumps(rows, indent=1, ensure_ascii=False) + "\n")
    print(f"saved src/img/gigs/{name} ({clean.size[0]}x{clean.size[1]}, {(folder / name).stat().st_size // 1024} KB)")


if __name__ == "__main__":
    if len(sys.argv) not in (3, 4):
        sys.exit(__doc__)
    main(*sys.argv[1:])
