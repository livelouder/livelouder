"""Make the Reels' backing tracks: three short original instrumentals, written in code.

Nothing is sampled or licensed, so they're free to use anywhere. Run once (needs numpy and ffmpeg):
    python3 scripts/social/make_music.py
Writes scripts/social/music/*.m4a and music.json (file name + tempo, which the Reel cuts to).
To use your own tracks instead, drop royalty-free .m4a/.mp3 files in that folder and list them
in music.json with their BPM.
"""
import json
import subprocess
from pathlib import Path

import numpy as np

SR = 48000
OUT = Path(__file__).parent / "music"
rng = np.random.default_rng(7)

NOTE = {n: i for i, n in enumerate(["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"])}


def hz(name, octave):
    return 440.0 * 2 ** ((NOTE[name] + 12 * (octave + 1) - 69) / 12)


def env(n, a=0.005, d=0.2, s=0.0, r=0.05):
    t = np.arange(n) / SR
    e = np.where(t < a, t / a, np.exp(-(t - a) / max(d, 1e-4)) * (1 - s) + s)
    rel = int(r * SR)
    if rel and n > rel:
        e[-rel:] *= np.linspace(1, 0, rel)
    return e


def lowpass(x, cutoff):
    # simple one-pole low-pass, run twice for a smoother roll-off
    a = np.exp(-2 * np.pi * cutoff / SR)
    for _ in range(2):
        y = np.empty_like(x)
        acc = 0.0
        b = 1 - a
        for i in range(len(x)):
            acc = b * x[i] + a * acc
            y[i] = acc
        x = y
    return x


def saw(f, n, detune=0.0):
    t = np.arange(n) / SR
    out = np.zeros(n)
    for dt in (-detune, 0, detune) if detune else (0,):
        ph = (t * f * (1 + dt)) % 1.0
        out += 2 * ph - 1
    return out / (3 if detune else 1)


def kick(n):
    t = np.arange(n) / SR
    f = 50 + 110 * np.exp(-t * 35)
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * env(n, 0.001, 0.18)


def snare(n):
    t = np.arange(n) / SR
    body = np.sin(2 * np.pi * 190 * t) * env(n, 0.001, 0.06)
    noise = rng.standard_normal(n) * env(n, 0.001, 0.12)
    noise = noise - lowpass(noise, 1500)  # keep the crack, lose the rumble
    return 0.5 * body + 0.8 * noise


def hat(n, open_=False):
    noise = rng.standard_normal(n)
    noise = noise - lowpass(noise, 6000)
    return noise * env(n, 0.001, 0.12 if open_ else 0.03) * 0.5


def guitar(root, n, fifth=True, drive=6.0, bright=2200, chug=False):
    """Distorted power chord: root + fifth + octave, clipped, then rolled off like a guitar amp."""
    tone = saw(hz(*root), n, 0.003)
    if fifth:
        name, octv = root
        fi = (NOTE[name] + 7) % 12
        fo = octv + (NOTE[name] + 7) // 12
        tone += 0.8 * saw(hz(list(NOTE)[fi], fo), n, 0.003)
        tone += 0.5 * saw(hz(name, octv + 1), n, 0.002)
    e = env(n, 0.004, 0.09 if chug else 0.9, 0.0 if chug else 0.55, 0.03)
    return lowpass(np.tanh(drive * tone * e), bright) * 0.6


def bass(root, n):
    name, octv = root
    tone = saw(hz(name, octv - 1), n) + 0.5 * np.sin(2 * np.pi * hz(name, octv - 2) * np.arange(n) / SR)
    return lowpass(np.tanh(1.5 * tone), 500) * env(n, 0.005, 0.5, 0.6, 0.03) * 0.7


def place(track, sound, at):
    i = int(at * SR)
    j = min(len(track), i + len(sound))
    track[i:j] += sound[: j - i]


def song(bpm, bars, prog, style):
    beat = 60 / bpm
    n = int(bars * 4 * beat * SR) + SR
    drums, gtr, bs = np.zeros(n), np.zeros(n), np.zeros(n)
    for bar in range(bars):
        root = prog[bar % len(prog)]
        t0 = bar * 4 * beat
        for b in range(4):
            tb = t0 + b * beat
            if style == "drive":
                if b in (0, 2) or (b == 3 and bar % 2):
                    place(drums, kick(int(0.3 * SR)), tb if b != 3 else tb + beat / 2)
                if b in (1, 3):
                    place(drums, snare(int(0.25 * SR)), tb)
                for e8 in (0, 0.5):
                    place(drums, hat(int(0.1 * SR)), tb + e8 * beat)
                for e8 in (0, 0.5):  # eighth-note chugs
                    place(gtr, guitar(root, int(beat / 2 * SR), chug=True), tb + e8 * beat)
            elif style == "moody":
                if b == 0 or (b == 2 and bar % 2 == 0):
                    place(drums, kick(int(0.3 * SR)), tb)
                if b == 2:
                    place(drums, snare(int(0.25 * SR)), tb)
                place(drums, hat(int(0.1 * SR), open_=(b == 3)), tb + beat / 2)
                if b == 0:  # one ringing chord per bar
                    place(gtr, guitar(root, int(4 * beat * SR), drive=3.0, bright=1600), tb)
            else:  # garage: driving four-on-the-floor with stabs
                place(drums, kick(int(0.25 * SR)), tb)
                if b in (1, 3):
                    place(drums, snare(int(0.25 * SR)), tb)
                for e8 in (0.5,):
                    place(drums, hat(int(0.12 * SR), open_=True), tb + e8 * beat)
                if b in (0, 1, 3):
                    place(gtr, guitar(root, int(beat * 0.9 * SR), drive=9.0, bright=2600, chug=b != 0), tb)
            if b == 0:
                place(bs, bass(root, int(4 * beat * SR)), tb)
    mix = 0.9 * drums + 0.55 * gtr + 0.6 * bs
    mix /= np.max(np.abs(mix)) + 1e-9
    fade = int(0.02 * SR)
    mix[:fade] *= np.linspace(0, 1, fade)
    return (mix * 0.89).astype(np.float32)


TRACKS = [
    ("drive", 120, 16, [("A", 2), ("F", 2), ("C", 3), ("G", 2)]),
    ("moody", 96, 12, [("E", 2), ("C", 3), ("G", 2), ("D", 3)]),
    ("garage", 138, 18, [("E", 2), ("E", 2), ("G", 2), ("A", 2)]),
]

if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    manifest = []
    for name, bpm, bars, prog in TRACKS:
        audio = song(bpm, bars, prog, name)
        stereo = np.stack([audio, audio], axis=1)
        f = OUT / f"{name}.m4a"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "f32le", "-ar", str(SR), "-ac", "2", "-i", "-",
                        "-af", "loudnorm=I=-14:TP=-1.5:LRA=7", "-ar", str(SR), "-c:a", "aac", "-b:a", "160k", str(f)],
                       input=stereo.tobytes(), check=True)
        manifest.append({"file": f.name, "bpm": bpm, "name": name})
        print(f"{f.name}: {bpm} bpm, {len(audio) / SR:.0f}s")
    (OUT / "music.json").write_text(json.dumps(manifest, indent=1))
