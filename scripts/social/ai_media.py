"""Google AI (Gemini API) media for the social posts: voiceovers, a library of AI video clips, and a library
of background images. Needs the GEMINI_API_KEY secret (the same paid key as the backing tracks).

    python3 scripts/social/ai_media.py voices OUTDIR   # voice samples to choose from (mp3s in OUTDIR)
    python3 scripts/social/ai_media.py clips OUTDIR    # make the AI video clips (mp4s in OUTDIR + ai_footage.json)
    python3 scripts/social/ai_media.py images          # make the background images (src/social_bg/)

Run from the Actions tab ("Social post" > Run workflow). The voiceover itself is made each day by reel.py.

Rules for everything made here: no real artists, venues or people (never fake a band's likeness), no logos,
no text in pictures. Every output carries Google's invisible SynthID watermark.
"""
import base64
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

HERE = Path(__file__).parent
ROOT = HERE.parent.parent
KEY = os.environ.get("GEMINI_API_KEY", "")
API = "https://generativelanguage.googleapis.com/v1beta"
VOICE_FILE = HERE / "voice.json"      # which voice the Reels use (set after Mick picks one)
FOOTAGE_FILE = HERE / "ai_footage.json"
BG_DIR = ROOT / "src" / "social_bg"
REPO = os.environ.get("GITHUB_REPOSITORY", "livelouder/livelouder")


# ---------- calling the Gemini API ----------

def call(body, timeout=600):
    req = urllib.request.Request(f"{API}/interactions", data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json", "x-goog-api-key": KEY})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"HTTP {e.code}: {e.read()[:400]!r}")


def parts(resp, kind):
    """All output parts of a type ("audio", "video", "image") anywhere in the response."""
    out = []

    def walk(x):
        if isinstance(x, dict):
            if x.get("type") == kind and (x.get("data") or x.get("uri")):
                out.append(x)
            for v in x.values():
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)
    walk(resp)
    return out


def part_bytes(p):
    if p.get("data"):
        return base64.b64decode(p["data"])
    uri = p["uri"]
    m = re.search(r"files/([^/?:]+)", uri)
    url = f"{API}/files/{m.group(1)}:download?alt=media" if m else uri
    req = urllib.request.Request(url, headers={"x-goog-api-key": KEY})
    with urllib.request.urlopen(req, timeout=300) as r:
        return r.read()


# ---------- voice ----------

TTS_MODEL = os.environ.get("TTS_MODEL", "gemini-3.8-flash-tts")
DEFAULT_VOICE = {"voice": "Puck", "style": "A warm, friendly music radio host. Natural, relaxed and upbeat, not over the top."}


def voice_settings():
    try:
        return dict(DEFAULT_VOICE, **json.loads(VOICE_FILE.read_text()))
    except Exception:
        return dict(DEFAULT_VOICE)


def speak_chirp(text, name):
    """Google Cloud Text-to-Speech (Chirp 3 HD), e.g. en-AU-Chirp3-HD-Autonoe: the same voices with a real
    Australian accent. Needs the Cloud Text-to-Speech API turned on for the key's project."""
    lang = "-".join(name.split("-")[:2])
    body = {"input": {"text": text}, "voice": {"languageCode": lang, "name": name},
            "audioConfig": {"audioEncoding": "LINEAR16", "sampleRateHertz": 24000}}
    req = urllib.request.Request("https://texttospeech.googleapis.com/v1/text:synthesize", data=json.dumps(body).encode(),
                                 method="POST", headers={"Content-Type": "application/json", "x-goog-api-key": KEY})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return base64.b64decode(json.load(r)["audioContent"])  # LINEAR16 comes back as a WAV file
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"Cloud TTS HTTP {e.code}: {e.read()[:300]!r}")


def speak(text, voice=None, style=None):
    """WAV bytes (24 kHz mono) of `text` read in the chosen voice. "chirp:<name>" voices go to Cloud Text-to-Speech."""
    v = voice_settings()
    voice, style = voice or v["voice"], style or v["style"]
    if voice.startswith("chirp:"):
        return speak_chirp(text, voice[6:])
    item = {"type": "text", "text": text}
    body = {"model": TTS_MODEL, "input": [{"type": "user_input", "content": [dict(item, annotations=[{"type": "speech_metadata", "style": style}])]}],
            "response_format": {"type": "audio", "mime_type": "audio/wav"},
            "generation_config": {"speech_config": [{"voice": voice}]}}
    try:
        resp = call(body, 120)
    except RuntimeError:
        body["input"] = [{"type": "user_input", "content": [item]}]  # without the style note, if that's refused
        resp = call(body, 120)
    found = parts(resp, "audio")
    if not found:
        raise RuntimeError(f"no audio: {json.dumps(resp)[:300]}")
    return part_bytes(found[-1])


def say_url(text):
    """How addresses and the name should sound. "Live Louder" is said like "live your life louder" (liv, rhymes
    with give), not like live music (rhymes with five), so the voice is given "Liv"."""
    t = (text.replace("livelouder.com.au", "Live Louder dot com dot A U").replace("@livelouderau", "at Live Louder A U")
         .replace("→", ",").replace("&", "and"))
    return re.sub(r"\bLive(\s*)Louder\b", r"Liv\1Louder", t, flags=re.I)


SAMPLE_LINE = ("Five tours just dropped this week, and one of them is coming to a country pub near you. "
               "Which one are you buying tickets for? Every gig in Australia, at livelouder.com.au.")


def voices(outdir):
    """Australian voice samples: Google Cloud's Chirp 3 HD voices in their en-AU (Australian) versions, and any
    Australian female voices in the Gemini extended voice library. voices.txt says what worked and what didn't."""
    out = Path(outdir)
    out.mkdir(parents=True, exist_ok=True)
    picks, notes = [], []
    # 1. Chirp 3 HD, Australian English: the same voices as before, with an Australian accent
    for n, desc in [("Autonoe", "bright"), ("Aoede", "breezy"), ("Callirrhoe", "easy-going"), ("Despina", "smooth"),
                    ("Leda", "youthful"), ("Sulafat", "warm"), ("Achernar", "soft"), ("Zephyr", "bright")]:
        picks.append((f"chirp:en-AU-Chirp3-HD-{n}", f"{n}, Australian (Chirp 3 HD), {desc}"))
    # 2. the Gemini extended library, filtered to Australian English, female
    try:
        q = urllib.parse.urlencode({"language_code": "en-AU", "gender": "female", "page_size": 50})
        req = urllib.request.Request(f"{API}/voices?{q}", headers={"x-goog-api-key": KEY})
        with urllib.request.urlopen(req, timeout=60) as r:
            lib = json.load(r)
        found = lib.get("voices") or lib.get("data") or []
        notes.append(f"Gemini library: {len(found)} Australian female voice(s)")
        for v in found[:8]:
            vid = v.get("id") or v.get("name") or v.get("voice")
            if vid:
                picks.append((vid, f"{v.get('display_name') or vid}, Gemini library, {v.get('accent') or ''} {v.get('description') or ''}".strip()))
    except urllib.error.HTTPError as e:
        notes.append(f"Gemini library: HTTP {e.code} {e.read()[:200]!r}")
    except Exception as e:
        notes.append(f"Gemini library: {e}")
    made = []
    for vid, desc in picks:
        try:
            wav = speak(say_url(SAMPLE_LINE), voice=vid)
            label = re.sub(r"[^A-Za-z0-9-]+", "-", desc.split(",")[0] + ("-AU" if vid.startswith("chirp:") else "-lib"))
            mp3 = out / f"voice-{label}.mp3"
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", "pipe:0", "-b:a", "160k", str(mp3)], input=wav, check=True)
            made.append(f"{mp3.name}: {desc}  [voice.json value: {vid}]")
            print(f"  made {desc}")
        except Exception as e:
            notes.append(f"{desc} failed: {str(e)[:300]}")
            print(f"  {desc} failed: {e}")
    (out / "voices.txt").write_text("Australian voice samples for the Live Louder Reels:\n" + "\n".join(made)
                                    + "\n\nNotes:\n" + "\n".join(notes) + "\n")
    if not made:
        sys.exit("no voice samples made")


# ---------- video clips ----------

CLIP_MODEL = os.environ.get("CLIP_MODEL", "gemini-omni-1.1-flash")
CLIP_RULES = (" Vertical 9:16 video, filmed like real handheld phone footage, natural colour, slight motion. "
              "No text, no captions, no logos, no brand names, no recognizable faces or famous people. No speech.")
REDO = {"sleeve-pull"}  # clips to make again; the rest are kept as they are (Dec 2026: the record looked CD-sized)
CLIPS = [
    ("pub-band", "gig", "A packed small Australian pub at night, a rock band playing on a low stage under red and blue lights, the crowd's raised hands and silhouettes in the foreground, haze in the air."),
    ("crowd-hands", "gig", "Looking over a festival crowd at night from inside it, hundreds of raised hands bouncing to the music, coloured stage lights sweeping through haze."),
    ("guitar-closeup", "gig", "Close-up of a guitarist's hands strumming an electric guitar on stage, sweat and stage lights flaring, shot from the side of the stage."),
    ("drums", "gig", "A drummer's sticks hitting cymbals and snare in slow motion under hot white stage lights, sweat drops flying, dark venue behind."),
    ("mosh", "gig", "A small room punk gig, the crowd jumping together in front of the stage, a handheld phone shot from the middle of the crowd, energetic and blurry."),
    ("neon-sign", "gig", "A glowing abstract neon sign (shapes only, no words) on the brick wall of an old pub at night, people walking past in the rain."),
    ("queue", "gig", "A line of people outside an old Australian music venue at dusk, warm street lights, excited chatter, ticket scanning at the door."),
    ("confetti", "gig", "Confetti cannons firing over a big concert crowd, paper drifting down through bright stage lights, slow motion."),
    ("amp-glow", "gig", "Slow push-in on a stack of guitar amplifiers glowing on a dark stage, a cable swinging, haze and a red light."),
    ("regional-stage", "gig", "A country town showground music stage at golden hour, families and young people on picnic blankets and dancing, gum trees behind."),
    ("needle-drop", "vinyl", "Extreme close-up of a turntable needle dropping onto a spinning black vinyl record, warm lamp light, dust in the air."),
    ("crate-dig", "vinyl", "Hands flipping through records in a wooden crate at a record shop, record sleeves with no readable text, warm light."),
    ("spinning-record", "vinyl", "A vinyl record spinning on a turntable seen from above, the tonearm resting on it, soft warm light, slow."),
    ("shop-shelves", "vinyl", "Slow tracking shot along record shop shelves full of colourful vinyl sleeves with no readable text, afternoon sun through the window."),
    ("sleeve-pull", "vinyl", "Two hands sliding a full-size 12-inch vinyl LP record out of its large square cardboard album sleeve. The record is big, about 30 centimetres across, wider than both hands together, and fills most of the frame. Coloured vinyl catching warm light. It is clearly a large LP record, not a CD or a small 7-inch single. Hands only."),
    ("home-listening", "vinyl", "A cosy lounge room in the evening, a record playing on a turntable, a person's feet up on a couch, only their legs visible, warm lamps."),
]


def clips(outdir):
    out = Path(outdir)
    out.mkdir(parents=True, exist_ok=True)
    made, errors = [], []
    try:
        have = {c["name"] for c in json.loads(FOOTAGE_FILE.read_text())}
    except Exception:
        have = set()
    for name, mood, prompt in CLIPS:
        if name in have and name not in REDO:
            continue  # already made
        p = out / f"ai-{name}.mp4"
        try:
            body = {"model": CLIP_MODEL, "input": prompt + CLIP_RULES, "background": False, "store": False, "stream": False,
                    "response_format": {"type": "video", "aspect_ratio": "9:16", "resolution": "720p"}}  # comes back inline
            # (asking for a link instead needs store=true, which keeps the video on Google's side)
            resp = call(body, 900)
            found = parts(resp, "video")
            if not found:
                raise RuntimeError(f"no video: {json.dumps(resp)[:300]}")
            raw = out / f"raw-{name}.mp4"
            raw.write_bytes(part_bytes(found[0]))
            # no sound (the Reel has its own music), smaller file
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(raw), "-an", "-c:v", "libx264", "-preset", "veryfast",
                            "-crf", "22", "-movflags", "+faststart", str(p)], check=True)
            raw.unlink()
            made.append({"name": name, "mood": mood, "file": p.name,
                         "url": f"https://github.com/{REPO}/releases/download/ai-footage/{p.name}"})
            print(f"  made {name}")
        except Exception as e:
            print(f"  {name} failed: {e}")
            errors.append(str(e)[:120])
            if len(errors) >= 2 and not made and errors[0] == errors[1]:
                print("  stopping: the first two failed the same way, so the rest would too")
                break
        time.sleep(2)
    old = []
    try:
        old = json.loads(FOOTAGE_FILE.read_text())
    except Exception:
        pass
    keep = {c["name"]: c for c in old}
    keep.update({c["name"]: c for c in made})
    FOOTAGE_FILE.write_text(json.dumps(list(keep.values()), indent=1))
    print(f"Made {len(made)} clip(s)")
    if not made:
        sys.exit("no clips made")


# ---------- background images ----------

IMAGE_MODEL = os.environ.get("IMAGE_MODEL", "gemini-3.1-flash-image")
IMAGE_RULES = (" Photographic, moody and atmospheric, shallow depth of field. Portrait 4:5 framing. No text, no letters, "
               "no logos, no brand names, no recognizable faces or famous people.")
IMAGES = [
    ("pub-stage", "An empty small pub stage just before a gig, a microphone stand and guitar amps under warm red light, haze."),
    ("crowd-lights", "Silhouettes of a gig crowd with hands up in front of bright stage lights, seen from behind."),
    ("guitar", "An electric guitar leaning against a guitar amp backstage, a set list taped to the floor (blank), moody light."),
    ("drum-kit", "A drum kit on a dark stage lit by a single spotlight, haze."),
    ("festival-dusk", "A music festival at dusk in the Australian countryside, a lit stage in the distance, gum trees and a pink sky."),
    ("venue-door", "The door of an old brick music venue at night, posters with no readable text, warm light spilling out."),
    ("turntable", "A turntable playing a black vinyl record, close-up on the needle, warm lamp light."),
    ("record-crates", "Wooden crates full of vinyl records at a record shop, sleeves with no readable text, warm light."),
    ("vinyl-stack", "A stack of vinyl records and sleeves on a wooden floor beside a record player, afternoon sun."),
    ("headphones", "Old studio headphones resting on a stack of records, dark moody light."),
    ("mic", "A vintage microphone on a stand in front of a dark crowd, a single beam of light."),
    ("tickets", "A crumpled pile of gig ticket stubs with no readable text and a wristband on a bar top, warm light."),
]


def images():
    BG_DIR.mkdir(parents=True, exist_ok=True)
    from PIL import Image, ImageOps
    import io
    made = 0
    for name, prompt in IMAGES:
        p = BG_DIR / f"bg-{name}.jpg"
        try:
            body = {"model": IMAGE_MODEL, "input": prompt + IMAGE_RULES, "response_format": {"type": "image", "aspect_ratio": "4:5"}}
            try:
                resp = call(body, 300)
            except RuntimeError:
                body.pop("response_format")
                resp = call(body, 300)
            found = parts(resp, "image")
            if not found:
                raise RuntimeError(f"no image: {json.dumps(resp)[:300]}")
            im = Image.open(io.BytesIO(part_bytes(found[0]))).convert("RGB")
            ImageOps.fit(im, (1080, 1350), Image.LANCZOS).save(p, "JPEG", quality=84, optimize=True)
            made += 1
            print(f"  made {name}")
        except Exception as e:
            print(f"  {name} failed: {e}")
        time.sleep(1)
    print(f"Made {made} of {len(IMAGES)} images")
    if not made:
        sys.exit("no images made")


if __name__ == "__main__":
    if not KEY:
        sys.exit("GEMINI_API_KEY isn't set")
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "voices":
        voices(sys.argv[2])
    elif cmd == "clips":
        clips(sys.argv[2])
    elif cmd == "images":
        images()
    else:
        sys.exit(__doc__)
