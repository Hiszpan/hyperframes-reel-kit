"""Build the moment sound effects: whoosh on scene cuts, impact, shock, record scratch.

Sticker pops and title sounds are made by build_stickers.py / build_titles.py. This tool places the
other kit effects, the ones tied to a moment of the story or to a cut:

  woosh    a cut that changes the scene (the clip differs from the previous shot: b-roll in/out, another
           clip, another place). Placed AUTOMATICALLY from timeline_map.json - not on jump cuts inside one clip.
           Its peak lands on the cut (sfx-woosh-2.wav).
  impact   cinematic trailer hit: the hook (first frame / first big title), the reveal of the main place.
           At most once per reel. Plays 2.5 s with a 1.5 s fade (the file is 4.9 s long).
  shock    "wow" reaction (woman gasp): right after a reveal - a stunning view, a surprising number.
  scratch  record scratch: a contradiction, "wait, what?", the turn of a joke. Its onset lands on "at".

Input JSON (sfx.json, times = reel seconds or anchors such as "B@11.50" / "C.start", timeline_map.py):
{
  "whoosh": "scene",                 # "scene" (default) | "all" (every cut) | "off"
  "whoosh_gap": 6.0,                 # min seconds between two automatic whooshes (default 6.0)
  "whoosh_skip": [12.4],             # cuts (reel s, +-0.05) that get no whoosh
  "moments": [
    {"kind": "impact",  "at": 0},
    {"kind": "shock",   "at": "C.start"},
    {"kind": "scratch", "at": "D@14.20"},
    {"kind": "woosh",   "at": 5.2},                       # hand-placed whoosh (peak at 5.2)
    {"kind": "shock",   "at": 8.0, "trim_db": 2, "dur": 0.8, "fade_out": 0.2,
     "src": "assets/audio/other.wav", "onset": 0.1}       # all optional
  ]
}

Automatic whooshes are skipped when they would land within 0.3 s of a sticker / title sound already in
index.html (SFX:stickers / SFX:titles / SFX:extras blocks - run those tools first), within
whoosh_gap of the previous whoosh, within 1.5 s after an impact, or in the first 0.5 s (1.5 s after the hook whoosh) / last 0.3 s.
Volume is automatic (tools/sfx_level.py), the same measurement as every other effect; the impact has a
built-in -6 dB because its body stays loud for seconds (the others 0). "trim_db" / "volume" only when asked.
Written between <!-- SFX:moments --> and <!-- /SFX:moments --> in index.html, audio tracks 10+
(a second track only where two overlap).

Reported with "!": a second impact or scratch, a third shock, a moment within 0.3 s of a sticker sound.

--dry-run prints the whooshes and moments with their reel times and writes nothing (use it for the storyboard).

Usage (from the HyperFrames project root, after build_timeline.py):
  python -I tools/build_sfx.py sfx.json [index.html] [--dry-run]
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import guard  # noqa: E402
import sfx_level  # noqa: E402
import timeline_map  # noqa: E402
from build_stickers import media_len, write_block  # noqa: E402

AUDIO = "assets/audio/"
# onset: where the sound "happens" inside the file (s); it is put on the moment. dur: played length (s).
KINDS = {
    "woosh":   {"src": AUDIO + "sfx-woosh-2.wav", "onset": 0.085, "dur": 0.29, "trim_db": 0},
    "impact":  {"src": AUDIO + "sfx-cinematic-trailer-impact.wav", "onset": 0.01, "dur": 2.5, "fade_out": 1.5,
                "trim_db": -6},
    "shock":   {"src": AUDIO + "sfx-shock-woman.wav", "onset": 0.01, "dur": 0.54, "trim_db": 0},
    "scratch": {"src": AUDIO + "sfx-record-scratch.wav", "onset": 0.0, "dur": 1.3, "fade_out": 0.25, "trim_db": 0},
}
GAP, NEAR_OTHER, AFTER_IMPACT, HEAD, TAIL = 6.0, 0.3, 1.5, 0.5, 0.3
HOOK_HEAD = 1.5
MAX_PER_REEL = {"impact": 1, "shock": 2, "scratch": 1}   # CLAUDE.md › Audio › Moment SFX
FIRST_TRACK = 10


def other_sfx_times(index, tags=("stickers", "titles", "extras")):
    """Start times of sticker, title and extra sounds already written to index.html."""
    try:
        html = open(index, encoding="utf8").read()
    except OSError:
        return []
    out = []
    for tag in tags:
        m = re.search(rf"<!-- SFX:{tag} -->(.*?)<!-- /SFX:{tag} -->", html, flags=re.S)
        out += [float(x) for x in re.findall(r'data-start="([\d.]+)"', m.group(1))] if m else []
    return out


def scene_cuts(spec, tmap, moments, busy, hooked):
    """[(time, previous shot, next shot, None or why it gets no whoosh)] for every cut the "whoosh" mode covers."""
    mode = spec.get("whoosh", "scene")
    if mode not in ("scene", "all", "off"):
        sys.exit(f"whoosh: {mode!r} (scene | all | off)")
    gap = spec.get("whoosh_gap", GAP)
    skip = [timeline_map.resolve(x, tmap) for x in spec.get("whoosh_skip", [])]
    shots = sorted(tmap["shots"], key=lambda s: s["start"])
    total = max(s["end"] for s in shots)
    impacts = [t for t, k, _ in moments if k == "impact"]
    busy = busy + [t for t, k, _ in moments if k != "woosh"]
    placed = [t for t, k, _ in moments if k == "woosh"]
    head = HOOK_HEAD if hooked else HEAD
    out = []
    for prev, nxt in zip(shots, shots[1:]):
        t = nxt["start"]
        if mode == "off" or (mode == "scene" and prev["clip"] == nxt["clip"]):
            continue
        why = ("skipped (listed)" if any(abs(t - s) <= 0.05 for s in skip)
               else "skipped (edge of the reel)" if t < head or t > total - TAIL
               else "skipped (next to a sticker/title/moment sound)" if any(abs(t - b) < NEAR_OTHER for b in busy)
               else "skipped (right after the impact)" if any(0 <= t - i < AFTER_IMPACT for i in impacts)
               else f"skipped (< {gap} s after another whoosh)" if any(abs(t - p) < gap for p in placed)
               else None)
        if why is None:
            placed.append(t)
        out.append((t, prev, nxt, why))
    return out


def main(argv):
    dry = "--dry-run" in argv
    if not dry:
        guard.check("moment sounds")
    args = [a for a in argv if not a.startswith("--")]
    spec = json.load(open(args[0], encoding="utf8"))
    index = args[1] if len(args) > 1 else "index.html"
    with open(timeline_map.MAP, encoding="utf8") as fh:
        tmap = json.load(fh)
    if "shots" not in tmap:
        sys.exit("timeline_map.json has no shots - run build_timeline.py again")
    total = max(s["end"] for s in tmap["shots"])

    moments = []                                       # (time, kind, options)
    for m in spec.get("moments", []):
        if m["kind"] not in KINDS:
            sys.exit(f"unknown kind {m['kind']!r} ({' | '.join(KINDS)})")
        moments.append((timeline_map.resolve(m["at"], tmap), m["kind"], m))
    for kind, most in MAX_PER_REEL.items():
        n = sum(k == kind for _, k, _ in moments)
        if n > most:
            print(f"! {n} x {kind} - max {most} per reel")
    pops = other_sfx_times(index, ("stickers",))
    for t, kind, _ in moments:
        if any(abs(t - p) < NEAR_OTHER for p in pops):
            print(f"! {kind} at {t:.2f} s lands on a sticker sound - move one by a word")

    hooked = os.path.exists(index) and 'id="sfx-x-hook"' in open(index, encoding="utf8").read()
    auto = []
    for t, prev, nxt, why in scene_cuts(spec, tmap, moments, other_sfx_times(index), hooked):
        print(f"  cut {t:6.2f}  {prev['id']} -> {nxt['id']}  ({prev['clip']} -> {nxt['clip']})  {why or 'whoosh'}")
        if why is None:
            auto.append(t)
    moments += [(t, "woosh", {}) for t in auto]
    moments.sort(key=lambda m: m[0])

    items = []
    for t, kind, o in moments:
        k = {**KINDS[kind], **{x: o[x] for x in ("src", "dur", "fade_out", "trim_db", "onset") if x in o}}
        if sfx_level.missing(k["src"]):
            continue
        start = round(max(0.0, t - k["onset"]), 2)
        ms = round(max(0.0, k["onset"] - t), 2)        # moment too close to 0: skip the front of the file
        dur = round(min(k["dur"], max(0.05, media_len(k["src"]) - ms)), 2)
        if start + dur > total:
            dur = round(total - start, 2)
        print(f"  {kind:8s} at {t:6.2f} -> starts {start:6.2f}, {dur:.2f} s")
        if dry:
            continue
        vol = o["volume"] if "volume" in o else sfx_level.volume(k["src"], ms, dur, k["trim_db"])
        attrs = (f' data-media-start="{ms}"' if ms else "") + (f' data-fade-out="{k["fade_out"]}"' if k.get("fade_out") else "")
        items.append((start, dur, f'      <audio id="sfx-m-{kind}-{len(items) + 1}" class="clip" src="{k["src"]}" '
                      f'data-start="{start}" data-duration="{dur}"{attrs} data-track-index="{{lane}}" '
                      f'data-volume="{vol}"></audio>'))
    print(f"{len(moments)} moment sfx ({len(auto)} automatic whoosh)" + (" - DRY RUN, nothing written" if dry else ""))
    if dry:
        return
    ends, lines = [], []
    for t, dur, tag in sorted(items):                  # lanes: track 10, the next one only where two overlap
        lane = next((i for i, e in enumerate(ends) if e <= t), len(ends))
        if lane == len(ends):
            ends.append(t + dur)
        else:
            ends[lane] = t + dur
        lines.append(tag.replace("{lane}", str(FIRST_TRACK + lane)))
    write_block(index, "moments", "\n".join(lines))
    guard.record("moment sounds")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main(sys.argv[1:])
