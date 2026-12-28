"""Build the cut of a talking-head reel from one JSON file.

One run produces, consistently with each other:
  assets/video/<clip>.mp4    1080x1920@30 proxies, crf 10 (only the missing ones)
  assets/audio/voice.wav     speech with pauses removed, -12 LUFS, <= -1 dBTP
  index.html                 shots between <!-- SHOTS --> markers, voice between <!-- VOICE -->,
                             colour grade on every shot, root and host durations
  words.json                 input for build_captions.py (reel time)
  timeline_map.json          lets titles.json / stickers.json use anchors such as "B@11.50"
Music, effects and everything outside the markers is never touched. If the SHOTS or VOICE block was
changed after the last run (e.g. edited in Studio), the tool stops; --force overwrites it.

Input JSON (paths relative to the HyperFrames project root; "in"/"out" are source seconds):
{
  "clips":       {"0498": "../references/video/a.MP4", "0500": "../references/video/b.MP4"},
  "transcripts": {"0498": "transcripts/0498.json"},          # Whisper JSON, --word_timestamps True
  "segments": [
    {"id": "A", "clip": "0498", "in": 6.20, "out": 9.14},
    {"id": "S", "silence": 3.6},                              # picture comes from b-roll
    {"id": "V", "voiceover": "../references/audio/vo-1.wav",  # recorded voice, picture comes from b-roll
     "seconds": 4.0},                                         # holds the place until the file is recorded
    {"id": "D", "clip": "0505", "in": 12.1, "out": 18.65,
     "keep": [[18.2, 18.65]],                                 # never cut here (punchline hold)
     "cut_pauses": true,                                      # default
     "cut": [[14.1, 14.5]],                                   # take this out too, e.g. an "umm" from the Notes column
     "gain_db": 0,                                            # level of this segment against the others
     "words": [["Hello", 12.2, 12.6]]}                        # optional: replaces Whisper for this segment
  ],
  "broll":       [{"id": "ruin", "clip": "0500", "from": "A.start", "to": 1.8, "in": 18.0}],
  "pauses":      {"min": 0.35, "before": 0.10, "after": 0.20, "min_shot": 0.8},   # all optional
  "fix":         {"wrong": "right"},                          # transcript spelling, whole words, in the whole reel;
                                                              # the same key on a segment works in that segment only
  "no_caption":  [["S.start", "S.end"]],
  "face_zoom":   true,                                        # default; false = off, or {"force": [clips], "skip": [shots]}
  "fit":         {"0928": "cover"},                           # clips that are not 9:16: "contain" = whole, black bars (default),
                                                              # "cover" = fills the frame; one word instead of {} = all of them
  "frame":       {"0928": 0.36},                              # optional: middle of the 9:16 part of a wide clip (0-1); means "cover"
  "beat":        true,                                        # default; false = off (also on one b-roll)
  "looks":       ["vivid", "skin-protect"],                   # optional, only on request; "vivid" alone ok
  "grade":       {"adjust": {"vibrance": 0.5}}                # optional raw override
}
A segment or b-roll may carry "description" and "note": free text for the preview table (tools/preview.py).
"from"/"to"/"no_caption" accept reel seconds or anchors (tools/timeline_map.py).

Colour (CLAUDE.md › Colour): every shot gets GRADE (brand auto-enhance). "looks" adds named opt-in
looks from LOOKS, alone or combined: "vivid" (punchy, CapCut-style auto adjust 100 %), "skin-protect"
(calms over-saturated skin). "grade" is a raw override in HyperFrames data-color-grading format applied
last: "adjust" merged key by key, "secondaries" appended, other keys replace.

Face zoom (frame.md › face-zoom): where the same clip runs on after a cut, every second shot with a face is framed
1.12x closer, so the jump reads as a change of framing. It is set in the size and position of the <video>, not animated.
Never in the hook (first 1.1 s) or on a shot with a punch zoom or zoom-out of extras.json. A shot whose face would not
stay whole gets no zoom and its clip a "! ASK" line; when the user wants it anyway: "face_zoom": {"force": ["<clip>"]}.
"skip" lists shot ids that stay wide. Needs Windows (faces.py).

Clips of another shape (16:9 above all) are never stretched. By default the whole clip is shown, with black bars, and
without automatic face zooms; the "! ASK about the shape" line stays until "fit" says "contain" or "cover". "cover" fills the
frame with the 9:16 part around the face seen in the shots that use the clip, or the middle without a face. "frame" sets the
place by hand (0 = left edge, 1 = right). One place per clip: a shot where the face leaves it is reported.

Voice-over: the recording is a segment like any other. Silence and clicks at both ends are cut, pauses are removed, its
loudness is matched to the speech from the camera, the music goes down under it and it gets captions from
"transcripts": {"vo-1": "transcripts/vo-1.json"} (tools/analyze.py makes it). "in"/"out", "keep", "cut", "fix", "words",
"gain_db" and anchors ("V@1.2" = second 1.2 of the recording) work as for a clip. Cover it with b-roll: "from": "V.start",
"to": "V.end".

Beat: a b-roll edge moves by up to 0.25 s onto the nearest beat of the music in extras.json, but only where nobody
speaks between the old and the new place. The voice, its cuts and every edge under speech stay where they are.

Pause removal: silences of at least "min" seconds are cut, leaving "after" seconds of breath after
the last word and "before" seconds before the next. A pause is left in if cutting it would create a
shot shorter than "min_shot". In noisy recordings pauses may not be detected: check the report.
What stays between the words is listed as well: "sound?" = a sound without a word (an umm, a laugh or noise), "pause left" =
a silence kept by "keep" or because a shot would get too short. Nothing of it is cut until "cut" says so.
Every cut pause and every shot longer than 3 s (propose b-roll or a jump cut) is reported.

--dry-run: analyse the pauses and print the reel times (segments, shots, cut pauses, caption groups
with word times) without making proxies or writing anything. Use it for the storyboard.

Usage (from the HyperFrames project root):
  python -I tools/build_timeline.py timeline.json [--force | --dry-run]
"""
import hashlib
import html as htmllib
import json
import os
import re
import subprocess
import sys
import tempfile

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import beats  # noqa: E402
import faces  # noqa: E402
import timeline_map  # noqa: E402
import tracks  # noqa: E402

FPS = 30
LUFS = -12.0
GRADE = {"preset": None, "intensity": 1,
         "adjust": {"contrast": 0.1, "highlights": -0.15, "shadows": 0.1, "vibrance": 0.2, "temperature": 0.04},
         "secondaries": [],
         "colorSpace": "rec709"}          # brand auto-enhance (CLAUDE.md › Colour)
# Opt-in looks (CLAUDE.md › Colour), only when the prompt asks; combine freely, e.g. ["vivid", "skin-protect"].
LOOKS = {
    "vivid": {"adjust": {"contrast": 0.3, "highlights": -0.45, "shadows": 0.25, "whites": 0.1, "blacks": -0.15,
                         "vibrance": 0.5, "saturation": 0.1, "temperature": 0.03}},
    "skin-protect": {"secondaries": [
        {"key": {"hue": {"center": 22, "range": 18, "softness": 12},
                 "saturation": {"min": 0.12, "max": 0.75, "softness": 0.08},
                 "luma": {"min": 0.25, "max": 0.92, "softness": 0.1}},
         "correction": {"hueShift": 4, "saturation": -0.3, "luma": 0.02}}]},
}


def grade_for(spec):
    """GRADE + the reel's "looks" (in order) + its raw "grade" override.

    "adjust" is merged key by key, "secondaries" are appended, any other key replaces."""
    looks = spec.get("looks") or []
    if isinstance(looks, str):                   # "looks": "vivid" = one look
        looks = [looks]
    unknown = [k for k in looks if k not in LOOKS]
    if unknown:
        sys.exit(f"unknown look(s) {unknown}; known: {sorted(LOOKS)}")
    g = {**GRADE, "adjust": dict(GRADE["adjust"]), "secondaries": list(GRADE["secondaries"])}
    for part in [LOOKS[k] for k in looks] + [spec.get("grade") or {}]:
        for key, val in part.items():
            if key == "adjust":
                g["adjust"].update(val or {})
            elif key == "secondaries":
                g["secondaries"] += val or []
            else:
                g[key] = val
    if not g["secondaries"]:
        del g["secondaries"]
    return g


MIN_YYY, WORD_EDGE = 0.25, 0.1             # a sound without a word: at least this long, this far from the words
PAUSES = {"min": 0.35, "before": 0.10, "after": 0.20, "min_shot": 0.8}
# Proxies (CLAUDE.md › Technical): a strong grade shows crf-17 macroblocks on flat areas (sky, canvas,
# walls), so crf 10 + film tune + aq-mode 3, Lanczos with error-diffusion dither from 10-bit sources.
# "-map 0:v:0": phone/drone files often carry a second low-res video stream. Also used by make_ramp.py.
PROXY_SCALE = "scale=1080:1920:flags=lanczos+accurate_rnd+full_chroma_int:sws_dither=ed"
PROXY_X264 = ["-c:v", "libx264", "-preset", "slow", "-crf", "10", "-tune", "film", "-x264-params", "aq-mode=3",
              "-g", "15", "-keyint_min", "15", "-pix_fmt", "yuv420p", "-movflags", "+faststart"]
HOOK_ZOOM = 1.1                           # frame.md › hook-zoom: no face zoom under it
BEAT_MAX, MIN_BEAT_SHOT = 0.25, 1.2          # CLAUDE.md › Editing: cuts on the beat
LEFT = {"yyy": "sound?", "pause": "pause left"}
LONG_SHOT = 3.0                           # CLAUDE.md › Editing: a cut every 1.5-3 s


def frame(t):
    return round(round(t * FPS) / FPS, 4)


def ffmpeg(*args):
    subprocess.run(["ffmpeg", "-v", "error", "-y", *args], check=True)


def envelope(path, a, b):
    """Level in dB every 10 ms for source range a..b."""
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(a), "-t", str(b - a), "-i", path, "-vn",
                          "-ac", "1", "-ar", "16000", "-f", "f32le", "-"], capture_output=True, check=True).stdout
    x = np.frombuffer(raw, np.float32).astype(float)
    return np.array([20 * np.log10(np.sqrt(np.mean(x[i:i + 320] ** 2)) + 1e-9)
                     for i in range(0, max(1, len(x) - 320), 160)])


def runs(mask):
    i = 0
    while i < len(mask):
        j = i
        while j < len(mask) and mask[j] == mask[i]:
            j += 1
        yield i, j, bool(mask[i])
        i = j


def loud(db):
    """True for every 10 ms with speech or another sound."""
    return db > max(np.percentile(db, 80) - 20, np.percentile(db, 5) + 8)


def voice_name(seg):
    """Name of the sound of a segment: its clip, or the file name of its voice-over; None for silence."""
    if "voiceover" in seg:
        return os.path.splitext(os.path.basename(seg["voiceover"]))[0]
    return seg.get("clip")


def sources(spec):
    """{name: path} of everything that can be played: clips and recorded voice-overs."""
    return {**spec["clips"], **{voice_name(s): s["voiceover"] for s in spec["segments"]
                                if "voiceover" in s and os.path.exists(s["voiceover"])}}


def speech_ends(path):
    """(in, out) of a recording without silence and mouse clicks at its ends: a click is loud, but it does not last."""
    db = envelope(path, 0, clip_len(path))
    on = (db > np.percentile(db, 95) - 28).astype(float)
    lasting = np.flatnonzero((np.convolve(on, np.ones(20) / 20, "same") > .6) & (on > 0))
    if not len(lasting):
        return 0.0, round(clip_len(path), 2)
    return round(max(0.0, lasting[0] / 100 - .1), 2), round(min(clip_len(path), lasting[-1] / 100 + .22), 2)


def loudness(path, a, b):
    """Integrated loudness of a..b, or None when there is too little sound."""
    out = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-ss", str(a), "-t", str(b - a), "-i", path, "-vn", "-af",
                          "ebur128=framelog=quiet", "-f", "null", "-"], capture_output=True, text=True, errors="replace").stderr
    found = re.findall(r"I:\s+(-?[\d.]+) LUFS", out)
    return float(found[-1]) if found and float(found[-1]) > -60 else None


def gains(spec):
    """{segment: dB}: "gain_db", and for a voice-over also what makes it as loud as the speech from the camera."""
    out, files = {s["id"]: s.get("gain_db", 0) for s in spec["segments"]}, sources(spec)
    voices = [s for s in spec["segments"] if "voiceover" in s and "silence" not in s]
    if not voices:
        return out
    level = {s["id"]: loudness(files[voice_name(s)], s["in"], s["out"]) for s in spec["segments"] if "silence" not in s}
    camera = [level[s["id"]] + out[s["id"]] for s in spec["segments"] if "clip" in s and level.get(s["id"]) is not None]
    known = camera or [level[s["id"]] for s in voices if level[s["id"]] is not None]
    for s in voices:
        if known and level[s["id"]] is not None:
            out[s["id"]] = round(out[s["id"]] + float(np.median(known)) - level[s["id"]], 1)
    return out


def split_segment(path, seg, cfg, notes, removed, left):
    """Source pieces [(in, out)] of a segment without its pauses and without its "cut" places."""
    pieces = split_pauses(path, seg, cfg, notes, removed, left)
    for c0, c1 in seg.get("cut", []):
        pieces = [(x, y) for a, b in pieces for x, y in ([(a, min(b, c0)), (max(a, c1), b)] if c0 < b and c1 > a else [(a, b)])
                  if y - x > 0.05]
    return pieces


def split_pauses(path, seg, cfg, notes, removed, left):
    """Source pieces [(in, out)] of a segment with its pauses removed; pauses that stay go to left."""
    a, b = seg["in"], seg["out"]
    if not seg.get("cut_pauses", True):
        return [(a, b)]
    db = envelope(path, a, b)
    on = loud(db)
    for i, j, v in list(runs(on)):
        if v and j - i < 6:                      # ignore clicks under 60 ms
            on[i:j] = False
    if len(on) > 5 and on[-4:].all():
        notes.append(f"{seg['id']}: 'out' {b} cuts through sound - check the segment end")
    keep = seg.get("keep", [])
    pieces, start = [], a
    for i, j, v in runs(on):
        if v or (j - i) / 100 < cfg["min"]:
            continue
        s, e = a + i / 100, a + j / 100
        cut_a = a if i == 0 else s + cfg["after"]
        cut_b = b if j >= len(on) else e - cfg["before"]
        if cut_b - cut_a < 0.1:
            continue
        if any(cut_a < k1 and cut_b > k0 for k0, k1 in keep):
            left.append((seg["id"], cut_a, cut_b))
            continue
        if i == 0:                               # leading silence
            start = cut_b
            continue
        if j >= len(on):                         # trailing silence
            b = cut_a
            continue
        if cut_a - start < cfg["min_shot"] or b - cut_b < cfg["min_shot"]:
            left.append((seg["id"], cut_a, cut_b))
            notes.append(f"{seg['id']}: pause {s:.2f}-{e:.2f} kept (shot would be < {cfg['min_shot']} s)")
            continue
        pieces.append((round(start, 3), round(cut_a, 3)))
        removed.append(f"{seg['id']}: silence {s:.2f}-{e:.2f} ({e - s:.2f} s), cut {cut_a:.2f}-{cut_b:.2f} "
                       f"({cut_b - cut_a:.2f} s, source time)")
        start = cut_b
    pieces.append((round(start, 3), round(b, 3)))
    return pieces


def fix_word(fix, text):
    """Apply "fix" to a whole word; punctuation around it ("teh," "(teh") is kept."""
    if text in fix:
        return fix[text]
    lead, core, tail = re.match(r"^(\W*)(.*?)(\W*)$", text).groups()
    return lead + fix[core] + tail if core in fix else text


def spoken(spec, seg, cache={}):
    """[[word, start, end]] around a segment in source seconds, or None without a transcript."""
    if seg.get("words") is not None:
        return seg["words"]
    path = spec.get("transcripts", {}).get(voice_name(seg))
    if path and path not in cache:
        with open(path, encoding="utf8") as fh:
            cache[path] = [[w["word"].strip(), w["start"], w["end"]]
                           for s in json.load(fh)["segments"] for w in s.get("words", [])]
        if not cache[path]:
            raise SystemExit(f"{path} has no word timestamps (whisper --word_timestamps True)")
    return cache.get(path)


def leftovers(spec, tmap, left):
    """[{clip, from, to, kind, at}] - what is still in the reel between the words: "yyy" (sound without a word), "pause".

    from / to are source seconds, at is the reel second."""
    segs, out = {s["id"]: s for s in spec["segments"]}, []
    for sid, seg in segs.items():
        words = spoken(spec, seg) if "silence" not in seg else None
        if words is None:
            continue
        on = loud(envelope(sources(spec)[voice_name(seg)], seg["in"], seg["out"]))
        for p in (p for p in tmap["pieces"] if p["seg"] == sid):
            a, b = p["in"], p["in"] + p["end"] - p["start"]
            inside = sorted((w[1], w[2]) for w in words if w[2] > a and w[1] < b)
            for (_, w0), (w1, _) in zip([(a, a)] + inside, inside + [(b, b)]):
                lo, hi = w0 + (WORD_EDGE if w0 > a else 0), w1 - (WORD_EDGE if w1 < b else 0)
                if hi - lo < MIN_YYY:
                    continue
                k = int((lo - seg["in"]) * 100)
                out += [(p, lo + i / 100, lo + j / 100, "yyy") for i, j, v in runs(on[k:int((hi - seg["in"]) * 100)])
                        if v and (j - i) / 100 >= MIN_YYY]
            out += [(p, x, y, "pause") for s, x, y in left if s == sid and a <= x < b]
    return sorted(({"clip": p["sound"], "from": round(x, 2), "to": round(y, 2), "kind": kind,
                    "at": round(p["start"] + x - p["in"], 2)} for p, x, y, kind in out), key=lambda q: q["at"])


def captions(spec, tmap, quiet=False):
    """Groups of max 3 words in reel time, broken at punctuation, cuts of 0.5 s and segment edges."""
    fix = spec.get("fix", {})
    groups = []
    for seg in spec["segments"]:
        if "silence" in seg:
            continue
        words = spoken(spec, seg)
        if words is None:
            if not quiet:
                print(f"! {seg['id']}: no transcript for {voice_name(seg)} - no captions"
                      + (", and the music does not go down under it" if "voiceover" in seg else ""))
            continue
        if seg.get("words") is None:
            if "voiceover" in seg:                 # Whisper stretches the first word into the silence that was cut off
                words = [[w[0], max(w[1], seg["in"]), min(w[2], seg["out"])] for w in words
                         if w[2] > seg["in"] and w[1] < seg["out"]]
            words = [w for w in words if seg["in"] <= (w[1] + w[2]) / 2 <= seg["out"]]
        cur = []
        for text, s, e in words:
            text = fix_word({**fix, **seg.get("fix", {})}, text)
            rs = frame(timeline_map.to_reel(tmap, seg["id"], s))
            re_ = frame(max(rs + 0.05, timeline_map.to_reel(tmap, seg["id"], e)))
            if cur and rs - cur[-1][2] > 0.5:
                groups.append(cur)
                cur = []
            cur.append([text, rs, re_])
            if len(cur) == 3 or text.endswith((".", ",", "?", "!", "…")):
                groups.append(cur)
                cur = []
        if cur:
            groups.append(cur)
    return groups


def place(crop):
    """CSS place of a shot's <video>; a crop makes it larger than the frame."""
    if not crop:
        return "left: 0; top: 0; width: 1080px; height: 1920px"
    x, y, size = crop
    return (f"left: {-x * 1080 / size:.1f}px; top: {-y * 1920 / size:.1f}px; "
            f"width: {1080 / size:.1f}px; height: {1920 / size:.1f}px")


def closer_text(crop):
    return f"  face zoom {1 / crop[2]:.2f}x" if crop else ""


def digest(block):
    """Hash of a generated block, ignoring ids Studio adds and whitespace."""
    clean = re.sub(r'\sdata-hf-id="[^"]*"', "", block)
    return hashlib.sha1(re.sub(r"\s+", " ", clean).strip().encode("utf8")).hexdigest()


def put_block(page, tag, body, old_hash, force):
    start, end = f"<!-- {tag} -->", f"<!-- /{tag} -->"
    if start not in page:
        host = page.find("data-composition-src=")
        cut = page.rfind("<", 0, host) if host >= 0 else page.rfind("</div>", 0, page.rfind("</body>"))
        if cut < 0:
            raise SystemExit(f"cannot place {tag} markers in index.html")
        page = page[:cut] + f"{start}\n      {end}\n      " + page[cut:]
    m = re.search(rf"{re.escape(start)}(.*?){re.escape(end)}", page, flags=re.S)
    if old_hash and digest(m.group(1)) != old_hash and not force:
        raise SystemExit(f"the {tag} block in index.html was edited after the last build (Studio?). "
                         f"Move those edits into timeline.json, or run again with --force to overwrite them.")
    return page[:m.start(1)] + "\n" + body + "\n      " + page[m.end(1):]


def extras():
    if not os.path.exists("extras.json"):
        return {}
    with open("extras.json", encoding="utf8") as fh:
        return json.load(fh)


def on_beat(spec, tmap, windows, total, moved):
    """Move b-roll edges [[start, end, b-roll]] onto beats where nobody speaks; lists the changes in moved."""
    if spec.get("beat", True) is False or not windows:
        return
    marks = []
    for m in tracks.parts(extras(), tmap, total):
        if os.path.exists(m["src"]):
            found = tracks.cached(m["src"], "beats", lambda x: [round(float(b), 3) for b in beats.beats(x)])
            marks += [m["start"] + b - m["offset"] for b in found if m["start"] <= m["start"] + b - m["offset"] <= m["end"]]
    if not marks:
        return
    talk = [(g[0][1] - 0.1, g[-1][2] + 0.15) for g in captions(spec, tmap, quiet=True)]
    known = {s["id"] for s in spec["segments"] if "silence" in s or "words" in s
             or spec.get("transcripts", {}).get(voice_name(s))}
    talk += [(p["start"], p["end"]) for p in tmap["pieces"] if p["seg"] not in known]       # nobody knows: leave it
    edges = {}
    for w in windows:
        for side in (0, 1):
            edges.setdefault(w[side], []).append((w, side))
    for t in sorted(edges):
        users = edges[t]
        if t <= 0 or t >= total or any(w[2].get("beat", True) is False for w, _ in users):
            continue
        for x in sorted((frame(m) for m in marks if abs(m - t) <= BEAT_MAX), key=lambda m: abs(m - t)):
            lo, hi = min(t, x), max(t, x)
            if any(lo < e and hi > s for s, e in talk):
                continue
            # the picture under the moved part: a camera shot, or two b-rolls that share this edge
            bare = any(p["clip"] is None and p["start"] < hi and p["end"] > lo for p in tmap["pieces"])
            shared = {side for _, side in users} == {0, 1}
            grows = all((x > t) == (side == 1) for _, side in users)
            if bare and not shared and not grows:
                continue
            new = [(x, w[1]) if side == 0 else (w[0], x) for w, side in users]
            if any(b - a < min(MIN_BEAT_SHOT, w[1] - w[0]) for (a, b), (w, _) in zip(new, users)):
                continue
            if any(w is not o and a < o[1] and b > o[0] and all(o is not u for u, _ in users)
                   for (a, b), (w, _) in zip(new, users) for o in windows):
                continue                         # would run over another b-roll
            if any(b - a > clip_len(spec["clips"][w[2]["clip"]]) - w[2]["in"] for (a, b), (w, _) in zip(new, users)):
                continue
            if x != t:
                moved.append(f"{' / '.join(w[2]['id'] + (' end' if side else ' start') for w, side in users)}: "
                             f"{t:.2f} -> {x:.2f}")
                for w, side in users:
                    w[side] = x
            break


def clip_len(path, seen={}):
    if path not in seen:
        seen[path] = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                           path], capture_output=True, text=True, check=True).stdout)
    return seen[path]


def face_zooms(spec, shots, tmap, seamless, notes, windows):
    """{shot id: crop} - alternates wide / closer over consecutive shots of one clip."""
    opt = spec.get("face_zoom", True)
    if opt is False:
        return {}
    if not faces.available():
        notes.append("no face zooms: face detection needs Windows")
        return {}
    opt = opt if isinstance(opt, dict) else {}
    more = extras()
    moving = [timeline_map.resolve(p["at"] if isinstance(p, dict) else p, tmap)
              for p in more.get("punch", []) + more.get("zoom_out", [])]
    crops, asked, closer = {}, {}, False
    for prev, (sid, clip, a, b, ms) in zip([None] + shots, shots):
        if prev is None or prev[1] != clip or a - prev[3] > 0.04:
            closer = False
        elif a in seamless:                      # the same framing runs on
            if prev[0] in crops:
                crops[sid] = crops[prev[0]]
            continue
        else:
            closer = not closer
        if not closer:
            continue
        crop, problem = None, None
        if a >= HOOK_ZOOM and sid not in opt.get("skip", []) and not any(a - 0.001 <= t < b for t in moving):
            crop, problem = faces.closer(spec["clips"][clip], ms, ms + b - a, clip in opt.get("force", []),
                                           windows[clip])
        if crop:
            crops[sid] = crop
        else:
            closer = False
        if problem:
            asked.setdefault((clip, problem), []).append(sid)
    for (clip, problem), sids in asked.items():
        notes.append(f"ASK about clip {clip}, shots {', '.join(sids)}: {problem} when zoomed in, so they stay wide - "
                     f'keep it so, or zoom anyway with "face_zoom": {{"force": ["{clip}"]}}?')
    return crops


def fit_of(spec, clip):
    """"contain" | "cover" | None when nobody has decided yet (shown whole until then)."""
    fit = spec.get("fit", {})
    fit = fit if isinstance(fit, str) else fit.get(clip) or ("cover" if clip in spec.get("frame", {}) else None)
    if fit not in (None, "contain", "cover"):
        sys.exit(f'"fit" of clip {clip}: "{fit}" is not "contain" or "cover"')
    return fit


def part_text(part):
    return f"shown whole, black bars {faces.bars(part)}" if faces.bars(part) else \
        f"fills the frame, {min(part[2:]):.0%} of its {'width' if part[2] < 1 else 'height'} is shown"


def shape_question(path, part):
    """What the user has to decide about a clip that is not 9:16."""
    w, h = faces.size(path)
    name = "horizontal" if w > h else "square" if w == h else "not 9:16"
    side, left = ("width", 9 * h / (16 * w)) if part[3] > 1 else ("height", 16 * w / (9 * h))
    return (f"is {name} ({w}x{h}), so it is shown whole, with black bars {faces.bars(part)}. "
            f"Keep it so, or fill the frame and see only {left:.0%} of its {side}?")


def plan(spec):
    """The cut without writing anything: (tmap, shots, notes, removed pauses, total). Also used by preview.py.

    shots = [(id, clip, reel start, reel end, source second)] in reel order."""
    cfg = {**PAUSES, **spec.get("pauses", {})}
    clips, notes, removed, left = spec["clips"], [], [], []

    # pieces on the reel timeline
    tmap, t = {"segments": {}, "pieces": []}, 0.0
    for seg in spec["segments"]:
        sid, first = seg["id"], t
        if "voiceover" in seg and "silence" not in seg:
            if os.path.exists(seg["voiceover"]):
                a, b = speech_ends(seg["voiceover"])
                seg.setdefault("in", a)
                seg.setdefault("out", b)
            else:
                seg["silence"] = seg.get("seconds", 3.0)
                notes.append(f"{sid}: voice-over {voice_name(seg)} is not recorded yet, {seg['silence']:.1f} s of silence "
                             "holds its place")
        clip, sound = seg.get("clip"), None if "silence" in seg else voice_name(seg)
        if sound is None:
            parts = [(0.0, seg["silence"])]
        else:
            parts = split_segment(sources(spec)[sound], seg, cfg, notes, removed, left)
        for a, b in parts:
            d = frame(b - a)
            tmap["pieces"].append({"seg": sid, "clip": clip, "sound": sound, "in": a, "start": frame(t), "end": frame(t + d)})
            t = frame(t + d)
        tmap["segments"][sid] = {"start": frame(first), "end": t}
    tmap["left"] = leftovers(spec, tmap, left)
    total = t

    # shots, then b-roll windows cut into them
    shots, per_seg = [], {}                      # ids count within a segment: a0, a1, b0 ...
    for p in tmap["pieces"]:
        if p["clip"]:
            k = per_seg.get(p["seg"], 0)
            per_seg[p["seg"]] = k + 1
            shots.append((f"{p['seg'].lower()}{k}", p["clip"], p["start"], p["end"], p["in"]))
    broll = [[*(frame(timeline_map.resolve(br[k], tmap)) for k in ("from", "to")), br] for br in spec.get("broll", [])]
    tmap["beat"] = []
    on_beat(spec, tmap, broll, total, tmap["beat"])
    for st, en, br in broll:
        cut = []
        for sid, clip, a, b, ms in shots:
            if b <= st or a >= en:
                cut.append((sid, clip, a, b, ms))
                continue
            if a < st:
                cut.append((sid, clip, a, st, ms))
            if b > en:
                cut.append((sid + "x", clip, en, b, round(ms + en - a, 3)))
        shots = cut + [(br["id"], br["clip"], st, en, br["in"])]
    shots.sort(key=lambda s: s[2])
    covered = 0.0
    for sid, _, a, b, _ms in shots:
        if a - covered > 0.04:
            notes.append(f"no picture from {covered:.2f} to {a:.2f} s - add b-roll")
        covered = max(covered, b)
        if b - a < cfg["min_shot"]:
            notes.append(f"shot {sid} at {a:.2f} s lasts only {b - a:.2f} s")
        if b - a > LONG_SHOT:
            notes.append(f"shot {sid} at {a:.2f} s lasts {b - a:.2f} s (> {LONG_SHOT:.0f} s) - "
                         f"propose b-roll or a jump cut in the storyboard")
    if total - covered > 0.04:
        notes.append(f"no picture from {covered:.2f} to {total:.2f} s - add b-roll")
    # a join where the same footage simply runs on (hook lead -> first words) is not a visible cut
    seamless = {b[2] for a, b in zip(shots, shots[1:]) if a[1] == b[1] and abs(a[4] + a[3] - a[2] - b[4]) < 0.05}
    tmap["cuts"] = sorted({a for _sid, _c, a, _b, _ms in shots if a > 0} - seamless)
    windows = {}                                 # the 9:16 frame on clips that have another shape
    for clip in dict.fromkeys(s[1] for s in shots):
        spans = [(ms, ms + b - a) for _sid, c, a, b, ms in shots if c == clip]
        fit = fit_of(spec, clip)
        windows[clip] = faces.window(clips[clip], spans, spec.get("frame", {}).get(clip), fit or "contain")
        if windows[clip] and not fit:
            notes.append(f"ASK about the shape of clip {clip}: it {shape_question(clips[clip], windows[clip])} "
                         f'"fit": {{"{clip}": "contain"}} or "cover"')
    for sid, clip, a, b, ms in shots:
        if windows[clip] and faces.available() and faces.leaves(clips[clip], ms, ms + b - a, windows[clip]):
            notes.append(f"shot {sid} at {a:.2f} s: wide clip {clip} - the face leaves its 9:16 part: "
                         'take another part of the clip or set "frame"')
    tmap["frames"] = windows
    crops = face_zooms(spec, shots, tmap, seamless, notes, windows)
    tmap["shots"] = [{"id": sid, "clip": clip, "start": a, "end": b, "in": ms, "crop": crops.get(sid),
                      "window": windows[clip]}
                     for sid, clip, a, b, ms in shots]                    # build_sfx.py, build_stickers.py, preview.py
    return tmap, shots, notes, removed, total


def main(argv):
    force, dry = "--force" in argv, "--dry-run" in argv
    src = next(a for a in argv if not a.startswith("--"))
    with open(src, encoding="utf8") as fh:
        spec = json.load(fh)
    clips, old = spec["clips"], {}
    if os.path.exists(timeline_map.MAP):
        with open(timeline_map.MAP, encoding="utf8") as fh:
            old = json.load(fh)
    tmap, shots, notes, removed, total = plan(spec)

    crops = {s["id"]: s["crop"] for s in tmap["shots"]}

    if dry:
        print(f"DRY RUN - nothing written. {len(shots)} shots, {total:.2f} s")
        for sid, v in tmap["segments"].items():
            print(f"  segment {sid}: {v['start']:.2f}-{v['end']:.2f}")
        for sid, clip, a, b, ms in shots:
            print(f"  shot {sid:6s} {clip} @{ms:<7} {a:6.2f}-{b:6.2f}  {b - a:.2f} s" + closer_text(crops[sid])
                  + (f"  {part_text(tmap['frames'][clip])}" if tmap["frames"][clip] else ""))
        for r in removed or ["no pauses cut"]:
            print("  pause", r)
        for q in tmap["left"]:
            print(f"  {LEFT[q['kind']]} {q['clip']} {q['from']:.2f}-{q['to']:.2f}, in the reel at {q['at']:.2f}")
        for m in tmap["beat"]:
            print("  on the beat:", m)
        for g in captions(spec, tmap):
            print("  " + "  ".join(f"{w[0]} {w[1]:.2f}" for w in g))
        for note in notes:
            print("!", note)
        return

    # proxies
    os.makedirs("assets/video", exist_ok=True)
    os.makedirs("assets/audio", exist_ok=True)
    for clip in sorted({s[1] for s in shots}):
        dst = f"assets/video/{clip}.mp4"
        part = tmap["frames"][clip]
        known = clip in old.get("frames", {})
        if part and os.path.exists(dst) and not known:
            print(f"! {dst} was made before wide clips were framed: delete it to have it made again, unless you cropped it by hand")
        if not os.path.exists(dst) or (known and old["frames"][clip] != part):
            print("proxy", dst)
            ffmpeg("-i", clips[clip], "-map", "0:v:0", "-vf", f"{faces.crop_filter(part)}{PROXY_SCALE},setsar=1,fps={FPS}",
                   "-an", *PROXY_X264, dst)

    # index.html blocks (checked before the slow audio work)
    with open("index.html", encoding="utf8") as fh:
        page = fh.read()
    grade = htmllib.escape(json.dumps(grade_for(spec), separators=(",", ":")), quote=True)
    video = "\n".join(
        f'      <div class="shot" id="w-{sid}" style="position: absolute; inset: 0; z-index: 1">'
        f'<video id="v-{sid}" class="clip" src="assets/video/{clip}.mp4" data-start="{a}" '
        f'data-duration="{round(b - a, 4)}" data-media-start="{ms}" data-track-index="0" muted playsinline '
        f'data-color-grading="{grade}" '
        f'style="position: absolute; {place(crops[sid])}; object-fit: cover">'
        f'</video></div>' for sid, clip, a, b, ms in shots)
    voice = (f'      <audio id="voice" class="clip" src="assets/audio/voice.wav" data-start="0" '
             f'data-duration="{total}" data-track-index="2" data-volume="1"></audio>')
    hashes = old.get("hashes", {})
    page = put_block(page, "SHOTS", video, hashes.get("SHOTS"), force)
    page = put_block(page, "VOICE", voice, hashes.get("VOICE"), force)
    page = re.sub(r"<[^<>]*(?:data-composition-id=\"main\"|data-composition-src=)[^<>]*>",
                  lambda m: re.sub(r'data-duration="[^"]*"', f'data-duration="{total}"', m.group(0)), page)
    tmap["hashes"] = {"SHOTS": digest(video), "VOICE": digest(voice)}

    # voice track
    with tempfile.TemporaryDirectory() as tmp:
        inputs, chain = [], []
        seg_gain, files = gains(spec), sources(spec)
        for k, p in enumerate(tmap["pieces"]):
            d = round(p["end"] - p["start"], 4)
            if p["sound"]:
                inputs += ["-ss", str(p["in"]), "-t", str(d), "-i", files[p["sound"]]]
            else:
                inputs += ["-f", "lavfi", "-t", str(d), "-i", "anullsrc=r=48000:cl=stereo"]
            chain.append(f"[{k}:a]aresample=48000,aformat=channel_layouts=stereo,apad,atrim=0:{d},"
                         f"asetpts=PTS-STARTPTS,volume={seg_gain[p['seg']]}dB,afade=t=in:d=0.015,afade=t=out:st={max(0, round(d - 0.02, 4))}:d=0.02[a{k}]")
        n = len(chain)
        graph = ";".join(chain) + ";" + "".join(f"[a{k}]" for k in range(n)) + f"concat=n={n}:v=0:a=1[o]"
        raw = os.path.join(tmp, "raw.wav")
        ffmpeg(*inputs, "-filter_complex", graph, "-map", "[o]", "-ar", "48000", raw)
        gain = 0.0
        for _ in range(8):
            ffmpeg("-i", raw, "-af", f"highpass=f=70,volume={gain}dB,aresample=192000,"
                   "alimiter=limit=0.84:attack=3:release=60:level=false,aresample=48000", "assets/audio/voice.wav")
            out = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", "assets/audio/voice.wav", "-af",
                                  "ebur128=peak=true:framelog=quiet", "-f", "null", "-"],
                                 capture_output=True, text=True, errors="replace").stderr
            level = float(re.findall(r"I:\s+(-?[\d.]+) LUFS", out)[-1])
            peak = float(re.findall(r"Peak:\s+(-?[\d.]+) dBFS", out)[-1])
            if abs(level - LUFS) <= 0.3:
                break
            gain += LUFS - level

    with open("index.html", "w", encoding="utf8") as fh:
        fh.write(page)
    groups = captions(spec, tmap)
    quiet = [[timeline_map.resolve(x, tmap) for x in pair] for pair in spec.get("no_caption", [])]
    with open("words.json", "w", encoding="utf8") as fh:
        json.dump({"groups": groups, "no_caption": quiet}, fh, ensure_ascii=False, indent=1)
    with open(timeline_map.MAP, "w", encoding="utf8") as fh:
        json.dump(tmap, fh, indent=1)

    print(f"{len(shots)} shots, {total:.2f} s, voice {level} LUFS / {peak} dBTP, {len(groups)} caption groups")
    for sid, v in tmap["segments"].items():
        print(f"  {sid}: {v['start']:.2f}-{v['end']:.2f}")
    for r in removed or ["no pauses cut"]:
        print("  pause", r)
    for q in tmap["left"]:
        print(f"  {LEFT[q['kind']]} {q['clip']} {q['from']:.2f}-{q['to']:.2f}, in the reel at {q['at']:.2f}")
    for m in tmap["beat"]:
        print("  on the beat:", m)
    for sid, crop in crops.items():
        if crop:
            print(f"  shot {sid}{closer_text(crop)}")
    for note in notes:
        print("!", note)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")   # Polish words readable in any console
    main(sys.argv[1:])
