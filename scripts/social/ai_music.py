"""Make the Reels' backing tracks with Google's Lyria music model (Gemini API): a library of 30-second
rock, indie and soul instrumentals, saved to scripts/social/music/ and listed in music.json.

Run from the Actions tab ("Social post" > Run workflow > "Make new AI backing tracks"). Needs the
GEMINI_API_KEY secret (a paid Gemini API key). Each clip costs a few US cents; the whole library well
under a dollar. Google doesn't claim ownership of what Lyria makes; every track carries Google's
SynthID watermark. No artist names in the prompts: Lyria is for original music, not sound-alikes.

    python3 scripts/social/ai_music.py            # make any tracks in TRACKS that don't exist yet
    python3 scripts/social/ai_music.py --redo     # make them all again

Instagram Reels use Instagram's own music where they can (post.py); these tracks play on Facebook
Reels, Stories, and on Instagram when no Instagram track is available.
"""
import base64
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).parent
MUSIC = HERE / "music"
KEY = os.environ.get("GEMINI_API_KEY", "")
MODEL = os.environ.get("LYRIA_MODEL", "lyria-3-clip-preview")
URL = "https://generativelanguage.googleapis.com/v1beta/interactions"
TAIL = (" Instrumental only, no vocals. Full energy from the very first second, no slow intro, "
        "steady tempo throughout, mixed loud and punchy for a phone speaker.")

# (name, mood, bpm, prompt). mood: "gig" (tours, on-sales, weekends) or "vinyl" (record days).
TRACKS = [
    ("pub-rock", "gig", 128, "Driving Australian pub rock, crunchy overdriven electric guitars, pounding live drums, big bass, sweaty-room energy, 128 BPM."),
    ("grunge", "gig", 100, "1990s grunge, thick fuzzy distorted guitars, heavy loose drums, brooding then explosive, 100 BPM."),
    ("garage", "gig", 148, "Raw garage rock, scrappy overdriven guitar riff, tambourine, fast four-on-the-floor drums, 148 BPM."),
    ("indie-anthem", "gig", 120, "Upbeat indie rock, jangly bright guitars, driving hi-hats, festival main-stage feel, 120 BPM."),
    ("punk", "gig", 168, "Fast punk rock, buzzing power chords, frantic drums, short and loud, 168 BPM."),
    ("stoner", "gig", 92, "Heavy stoner rock, huge fuzz guitar riff, slow thunderous drums, desert rock groove, 92 BPM."),
    ("post-punk", "gig", 132, "Post-punk, driving melodic bassline, chorus-drenched guitars, tight motorik drums, 132 BPM."),
    ("surf", "gig", 140, "Surf rock, twangy reverb-soaked guitar, galloping drums, sunny and fast, 140 BPM."),
    ("arena", "gig", 116, "Anthemic arena rock, big stacked guitars, stadium drums, uplifting, 116 BPM."),
    ("alt-rock", "gig", 108, "Alternative rock, loud chorus guitars over a steady groove, bright and confident, 108 BPM."),
    ("soul", "vinyl", 96, "Vintage 1960s soul, warm bass, horn stabs, tight drums, analogue warmth like an old record, 96 BPM."),
    ("psych", "vinyl", 104, "1960s psychedelic rock, swirling organ, fuzz guitar, tambourine, 104 BPM."),
    ("funk", "vinyl", 110, "Tight 1970s funk, wah-wah guitar, slap bass, crisp breakbeat drums, 110 BPM."),
    ("lofi-guitar", "vinyl", 84, "Mellow lo-fi indie guitar, warm tape saturation, soft drums, relaxed record-shop vibe, 84 BPM."),
    ("seventies-rock", "vinyl", 118, "Classic 1970s rock, bluesy riffs, warm analogue tones, steady drums, 118 BPM."),
    ("dream-pop", "vinyl", 92, "Dream pop, shimmering reverb guitars, gentle driving drums, hazy and warm, 92 BPM."),
    ("blues-rock", "vinyl", 100, "Gritty blues rock, slide guitar riff, stomping drums, 100 BPM."),
    ("motorik", "vinyl", 126, "Krautrock motorik groove, hypnotic steady drums, droning guitars and synth, 126 BPM."),
    ("nineties-pop", "vinyl", 112, "Mid-1990s British-style guitar pop, chiming guitars, swaggering drums, 112 BPM."),
    ("alt-country", "vinyl", 120, "Alt-country rock, twangy telecaster, shuffling drums, dusty highway feel, 120 BPM."),
]


def generate(prompt):
    body = json.dumps({"model": MODEL, "input": prompt + TAIL}).encode()
    req = urllib.request.Request(URL, data=body, method="POST",
                                 headers={"Content-Type": "application/json", "x-goog-api-key": KEY})
    with urllib.request.urlopen(req, timeout=300) as r:
        resp = json.load(r)
    # the audio comes back base64-encoded in a content block of type "audio"; look for it anywhere
    found = []

    def walk(x):
        if isinstance(x, dict):
            if x.get("type") == "audio" and isinstance(x.get("data"), str):
                found.append(x["data"])
            for v in x.values():
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)
    walk(resp)
    if not found:
        raise RuntimeError(f"no audio in the response: {json.dumps(resp)[:400]}")
    return base64.b64decode(found[0])


def estimate_bpm(path, hint):
    """Check the tempo actually played (Lyria treats the BPM in the prompt as a guide), searching near the
    asked-for BPM. The Reel cuts to this, so the cuts land on the beat."""
    try:
        import numpy as np
        raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-ac", "1", "-ar", "11025", "-f", "f32le", "-"],
                             capture_output=True, timeout=60).stdout
        x = np.frombuffer(raw, dtype=np.float32)
        hop = 64
        frames = len(x) // hop
        energy = np.log1p(100 * np.sqrt(np.add.reduceat(x[: frames * hop] ** 2, np.arange(0, frames * hop, hop)) / hop))
        onset = np.maximum(0, np.diff(energy))
        onset -= onset.mean()
        ac = np.correlate(onset, onset, "full")[len(onset) - 1:]
        fps = 11025 / hop
        at = lambda lag: np.interp(lag, np.arange(len(ac)), ac)  # fractional lags, so the tempo isn't rounded
        best, score = float(hint), -1e18
        for bpm in np.arange(hint * 0.85, hint * 1.15, 0.25):
            lag = fps * 60 / bpm
            s = sum(at(k * lag) / k ** 0.5 for k in range(1, 9) if k * lag < len(ac))  # several beats ahead
            if s > score:
                best, score = float(bpm), s
        if abs(best - hint) / hint > 0.06:  # a long way from the asked-for tempo: more likely a misreading
            return float(hint)
        return round(best, 1)
    except Exception as e:
        print(f"  couldn't measure the tempo ({e}); using {hint}")
        return hint


def main():
    if not KEY:
        sys.exit("GEMINI_API_KEY isn't set (add it under the repo's Settings > Secrets and variables > Actions)")
    redo = "--redo" in sys.argv
    MUSIC.mkdir(exist_ok=True)
    made, failed = [], []
    for name, mood, bpm, prompt in TRACKS:
        out = MUSIC / f"ai-{name}.m4a"
        if out.exists() and not redo:
            continue
        print(f"Making {name}...")
        try:
            mp3 = MUSIC / f"ai-{name}.mp3"
            mp3.write_bytes(generate(prompt))
            # loudness-matched AAC, like the other tracks
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(mp3), "-af", "loudnorm=I=-12:TP=-1:LRA=9",
                            "-c:a", "aac", "-b:a", "160k", "-ar", "48000", str(out)], check=True, timeout=120)
            mp3.unlink()
            made.append(name)
        except (urllib.error.HTTPError, urllib.error.URLError, RuntimeError, subprocess.SubprocessError) as e:
            detail = e.read()[:300] if isinstance(e, urllib.error.HTTPError) else ""
            print(f"  failed: {e} {detail!r}")
            failed.append(name)
        time.sleep(2)

    # music.json: the AI tracks (with their measured tempo); the old code-written tracks are only kept if no AI track exists
    entries = []
    for name, mood, bpm, _ in TRACKS:
        f = MUSIC / f"ai-{name}.m4a"
        if f.exists():
            entries.append({"file": f.name, "bpm": estimate_bpm(f, bpm), "name": name, "mood": mood})
    if entries:
        for old in ("drive.m4a", "moody.m4a", "garage.m4a"):
            (MUSIC / old).unlink(missing_ok=True)
        (MUSIC / "music.json").write_text(json.dumps(entries, indent=1))
    print(f"Made {len(made)} track(s); {len(entries)} AI tracks in the library" + (f"; failed: {', '.join(failed)}" if failed else ""))
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a") as fh:
            fh.write(f"### AI backing tracks\n\nMade {len(made)}; library now {len(entries)} tracks."
                     + (f" Failed: {', '.join(failed)}." if failed else "") + "\n")
    if failed and not made:
        sys.exit(1)


if __name__ == "__main__":
    main()
