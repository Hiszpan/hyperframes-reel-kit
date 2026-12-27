"""Where the main part of a music track begins, and which part of the reel each track plays in.

A track plays its main part at once: silence and a lead-in up to 3 s are skipped. A track that builds up for longer
plays from its first sound and prints a "! ASK" line with a suggested "start_at" (CLAUDE.md > Audio).

Check tracks before the storyboard (from the HyperFrames project root):
  python -I tools/tracks.py ../references/audio/*.mp3
"""
import glob
import hashlib
import json
import os
import subprocess
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import timeline_map  # noqa: E402

RATE = 48000
INTRO = 3.0                                          # a lead-in up to this long is skipped without asking
MAIN_BELOW, SILENCE_BELOW = 4.5, 20                  # dB under the typical level of the track
BEFORE_ATTACK = 0.05
XFADE = 0.8                                          # crossfade of two tracks


def level(x, sr, win, hop):
    """RMS in dB for windows of win seconds every hop seconds."""
    p = np.concatenate([[0], np.cumsum((x.astype(np.float64) ** 2).mean(axis=1))])
    n, h = max(1, int(win * sr)), max(1, int(hop * sr))
    i = np.arange(0, max(1, len(x) - n), h)
    return 10 * np.log10((p[np.minimum(i + n, len(x))] - p[i]) / n + 1e-10)


def music_start(x, sr):
    """(start, slow): the second to start from, and the second where the main part begins when the intro is long.

    Silence is always skipped. A short lead-in (up to INTRO) is skipped too, so the main part plays at once.
    A longer build-up is a musical decision: play it from its first sound and let the caller ask."""
    hop = .05
    v = level(x, sr, .4, hop)
    body = np.median(v[v > v.max() - 25])
    run = np.convolve(v, np.ones(20) / 20)[19:]                 # mean of the next second
    main = int(np.flatnonzero((run >= body - MAIN_BELOW) & (v[:len(run)] >= body - MAIN_BELOW))[0])
    first = int(np.flatnonzero(v >= body - SILENCE_BELOW)[0])

    fine = level(x, sr, .05, .01)

    def attack(k, db):                                          # the exact moment the level is reached, a hair early
        hit = np.flatnonzero(fine[int(k * hop * 100):] >= db)
        return round(float(max(0., k * hop + (hit[0] if len(hit) else 0) / 100 + .03 - BEFORE_ATTACK)), 2)
    if (main - first) * hop <= INTRO:
        return attack(main, body - 3), None
    return attack(0, body - SILENCE_BELOW), round(attack(main, body - 3), 1)


def load(path):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-map", "0:a:0", "-ac", "2", "-ar", str(RATE),
                          "-f", "f32le", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32).reshape(-1, 2)


def cached(path, name, fn):
    """fn(samples) as JSON in cache/music/, made again when the file or its rule changes."""
    key = f"{os.path.abspath(path)}|{os.path.getmtime(path)}|{name}|{INTRO}|{MAIN_BELOW}|{SILENCE_BELOW}|{BEFORE_ATTACK}"
    out = f"cache/music/{hashlib.sha1(key.encode()).hexdigest()[:16]}.json"
    if not os.path.exists(out):
        data = json.dumps(fn(load(path)))
        os.makedirs(os.path.dirname(out), exist_ok=True)
        with open(out, "w", encoding="utf8") as fh:
            fh.write(data)
    with open(out, encoding="utf8") as fh:
        return json.load(fh)


def start_of(path):
    """(second to start from, None or the "ASK" line)."""
    if not os.path.exists(path):
        print(f"! music {path} not found")
        return 0.0, None
    start, slow = cached(path, "start", lambda x: music_start(x, RATE))
    ask = slow and (f'ASK about "{os.path.basename(path)}": it builds up for {slow - start:.0f} s, '
                    f'suggest "start_at": {slow}')
    return start, ask or None


def parts(spec, tmap, total):
    """[{src, start, end, offset, ask, last}] - where each track of extras.json plays, in reel seconds."""
    music = spec.get("music")
    if not music:
        return []
    tracks = [{"src": music}] if isinstance(music, str) else music
    stop = timeline_map.resolve(spec["music_stop"], tmap) if "music_stop" in spec else total
    out = []
    for i, m in enumerate(tracks):
        a = timeline_map.resolve(m.get("from", 0), tmap)
        b = timeline_map.resolve(m["to"], tmap) if "to" in m else total
        start = round(max(0.0, a - XFADE / 2) if i else a, 3)
        last = i == len(tracks) - 1
        end = round(min(b if last else b + XFADE / 2, stop, total), 3)
        if end <= start:
            continue
        offset, ask = (m["start_at"], None) if "start_at" in m else start_of(m["src"])
        offset = round(max(0.0, offset - (a - start)), 3)             # the main part lands on "from", not on the fade
        out.append({"i": i, "src": m["src"], "start": start, "end": end, "offset": offset, "ask": ask, "last": last,
                    "cut": end == round(stop, 3) and stop < total})
    return out


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    for arg in sys.argv[1:]:
        for f in sorted(glob.glob(arg)) or [arg]:
            first, question = start_of(f)
            print(f"{os.path.basename(f)}: plays from {first} s")
            if question:
                print("!", question)
