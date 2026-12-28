"""Place everything the other tools do not: hook zoom + whoosh, punch zooms, zoom-outs, stills, extra sounds, music.

Input JSON (extras.json; times = reel seconds or anchors such as "B@11.50" / "C.start", timeline_map.py).
Every key is optional:
{
  "hook": true,                       # default true: zoom-out 1.6 -> 1 (1.1 s) + free whoosh (+6 dB) at 0 s;
                                      # false only when the user chose a hook without it
  "punch": ["C@19.05", {"at": "D@3.2", "scale": 1.16, "origin": "50% 40%"}],     # scale 1 -> 1.15 on that word
  "zoom_out": ["E.start"],            # scale 1.3 -> 1 on the shot playing at that time, from its cut; any shot
  "stills": [{"src": "assets/pictures/photo.jpg", "from": "M@23.25", "to": "M@25.0",
              "zoom": "strong"}],     # "strong" 1.6 -> 1 | "normal" 1.3 -> 1 | omitted: none
  "sounds": [{"src": "assets/audio/sfx-yawn.wav", "at": "F.start",
              "dur": 2.2, "media_start": 0, "fade_out": 0.4, "trim_db": 0, "volume": 1.0}],   # only src + at needed
  "music": "assets/audio/music.mp3",            # or [{"src": ..., "from": 0, "to": "P.start", "start_at": 0}, ...]
  "music_stop": "D@14.2"              # optional: cut the music here (before a punchline)
}

Music: volume is measured per file (integrated loudness -> MUSIC_LUFS), so every track sounds equally loud.
x0.85 where nobody speaks, x0.2 under speech (0.3 s transition); speech = the words in words.json, gaps
shorter than SOLO_GAP stay ducked. Two tracks crossfade over 0.8 s.
"start_at" (second of the track) left out: silence and a lead-in up to 3 s are skipped, so the main part plays at once
(tools/tracks.py). A longer build-up plays from its first sound and prints "! ASK about ...": ask the user, then write
their choice as "start_at" (0 = from the beginning).
Sounds get the same automatic volume as every other effect (tools/sfx_level.py).

Writes between <!-- STILLS -->, <!-- MUSIC -->, <!-- SFX:extras --> and // EXTRAS:zoom markers; re-run after
every build_timeline.py, and before build_sfx.py (its whooshes avoid these sounds).

Usage (from the HyperFrames project root):
  python -I tools/place_extras.py extras.json [index.html]
"""
import json
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import guard  # noqa: E402
import sfx_level  # noqa: E402
import timeline_map  # noqa: E402
import tracks  # noqa: E402
from build_stickers import media_len, write_block  # noqa: E402

HOOK_SFX = "assets/audio/sfx-free-woosh.wav"
HOOK_SCALE, ZOOM_SCALE, ZOOM_DUR = 1.6, 1.3, 1.1     # frame.md › hook-zoom / zoom-out
PUNCH_SCALE, PUNCH_DUR = 1.15, 0.28                  # frame.md › punch-zoom
MUSIC_LUFS, SOLO, UNDER, DUCK = -8.7, 0.85, 0.2, 0.3
SOLO_GAP = 2.0                                       # a silence shorter than this keeps the music ducked
FIRST_TRACK, MUSIC_TRACKS = 16, (3, 15)
SHOT = re.compile(r'<div class="shot" id="(w-[^"]+)"[^>]*><video id="v-[^"]+" class="clip" src="[^"]+" '
                  r'data-start="([\d.]+)" data-duration="([\d.]+)"[^>]*?data-color-grading="([^"]*)"')


def shot_at(shots, t):
    for sid, a, b, grade in shots:
        if a - 0.001 <= t < b:
            return sid, a, grade
    sys.exit(f"no shot at {t:.2f} s")


def block(page, tag, body):
    """Replace (or add after the voice) the block between <!-- tag --> markers."""
    page = re.sub(rf"[ \t]*<!-- {tag} -->.*?<!-- /{tag} -->\n", "", page, flags=re.S)
    if not body:
        return page
    i = page.index("<!-- /VOICE -->") + len("<!-- /VOICE -->")
    return page[:i] + f"\n      <!-- {tag} -->\n{body}\n      <!-- /{tag} -->" + page[i:]


def loudness(path):
    out = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", path, "-map", "0:a:0", "-af",
                          "ebur128=framelog=quiet", "-f", "null", "-"], capture_output=True, text=True,
                         errors="replace", check=True).stderr
    return float(re.findall(r"I:\s+(-?[\d.]+) LUFS", out)[-1])


def envelope(total):
    """[(reel t, level)] of the music: SOLO without speech, UNDER with it."""
    try:
        with open("words.json", encoding="utf8") as fh:
            groups = json.load(fh)["groups"]
    except OSError:
        sys.exit("words.json missing - run build_timeline.py first")
    speech = []
    for s, e in sorted((g[0][1], g[-1][2]) for g in groups):
        if speech and s - speech[-1][1] < SOLO_GAP:
            speech[-1][1] = max(speech[-1][1], e)
        else:
            speech.append([s, e])
    if not speech:
        return [(0.0, SOLO)]
    pts = [(0.0, UNDER if speech[0][0] < DUCK else SOLO)]
    for s, e in speech:
        if s >= DUCK:
            pts += [(s - DUCK, SOLO), (s, UNDER)]
        if total - e >= SOLO_GAP:
            pts += [(e, UNDER), (e + DUCK, SOLO)]
        else:
            pts.append((total, UNDER))
    return pts


def level_at(pts, t):
    if t <= pts[0][0]:
        return pts[0][1]
    for (a, va), (b, vb) in zip(pts, pts[1:]):
        if a <= t <= b:
            return vb if b == a else va + (vb - va) * (t - a) / (b - a)
    return pts[-1][1]


def music_block(spec, tmap, total):
    pts, out = envelope(total) if spec.get("music") else [], []
    for m in tracks.parts(spec, tmap, total):
        i, start, end, offset = m["i"], m["start"], m["end"], m["offset"]
        if m["ask"]:
            print("!", m["ask"])
        if media_len(m["src"]) - offset < end - start:
            print(f"! music {m['src']} is shorter than its part of the reel")
        vol = round(min(sfx_level.MAX_VOL, 10 ** ((MUSIC_LUFS - loudness(m["src"])) / 20)), 3)
        inside = [(t, v) for t, v in pts if start < t < end]
        lane = [(start, level_at(pts, start)), *inside, (end, level_at(pts, end))]
        data = json.dumps({"version": 1, "lanes": [{"target": "volume", "points": [
            {"t": round(t - start, 3), "v": round(v, 3)} for t, v in lane]}]}, separators=(",", ":"))
        fade_in = f' data-fade-in="{tracks.XFADE}"' if i else ""
        fade_out = 0.1 if m["cut"] else 0.4 if m["last"] else tracks.XFADE
        attrs = f' data-media-start="{offset}"' if offset else ""
        out.append(f'      <audio id="music-{i + 1}" class="clip" src="{m["src"]}" data-start="{start}" '
                   f'data-duration="{round(end - start, 3)}"{attrs}{fade_in} data-fade-out="{fade_out}" '
                   f'data-track-index="{MUSIC_TRACKS[i % 2]}" data-volume="{vol}" '
                   f'data-automation="{data.replace(chr(34), "&quot;")}"></audio>')
        print(f"  music {m['src']}: {start:.2f}-{end:.2f}, from second {offset} of the track, volume {vol}")
    return "\n".join(out)


def main(argv):
    guard.check("stills", "music", "zooms", "extra sounds")
    argv = [a for a in argv if not a.startswith("--")]
    spec = json.load(open(argv[0], encoding="utf8"))
    index = argv[1] if len(argv) > 1 else "index.html"
    with open(timeline_map.MAP, encoding="utf8") as fh:
        tmap = json.load(fh)
    page = open(index, encoding="utf8").read()
    total = max(s["end"] for s in tmap["shots"])
    shots = [(sid, float(a), float(a) + float(d), g) for sid, a, d, g in SHOT.findall(page)]
    if not shots:
        sys.exit(f"no shots in {index} - run build_timeline.py first")
    zooms = []

    def zoom(sel, scale_from, scale_to, origin, dur, ease, at, immediate=False):
        later = "" if immediate else ", immediateRender: false"
        zooms.append(f'      TL.fromTo("{sel}", {{ scale: {scale_from}, transformOrigin: "{origin}" }}, '
                     f'{{ scale: {scale_to}, duration: {dur}, ease: "{ease}"{later} }}, {at});')

    hook = spec.get("hook", True)
    if hook:
        first = ", ".join("#" + sid for sid, a, _b, _g in sorted(shots, key=lambda s: s[1]) if a < ZOOM_DUR)
        zoom(first, HOOK_SCALE, 1, "50% 35%", ZOOM_DUR, "expo.out", 0, immediate=True)
    for p in spec.get("punch", []):
        o = p if isinstance(p, dict) else {"at": p}
        t = timeline_map.resolve(o["at"], tmap)
        zoom("#" + shot_at(shots, t)[0], 1, o.get("scale", PUNCH_SCALE), o.get("origin", "50% 42%"),
             PUNCH_DUR, "power3.out", t)
    if len(spec.get("punch", [])) > 2:
        print("! more than 2 punch zooms - the rule is max 2 per reel (automatic face zooms do not count)")
    for z in spec.get("zoom_out", []):
        sid, a, _g = shot_at(shots, timeline_map.resolve(z, tmap))
        zoom("#" + sid, ZOOM_SCALE, 1, "50% 35%", ZOOM_DUR, "expo.out", a)

    stills = []
    for i, s in enumerate(spec.get("stills", [])):
        a, b = (timeline_map.resolve(s[k], tmap) for k in ("from", "to"))
        grade = shot_at(shots, a)[2]
        stills.append(f'      <div class="shot" id="w-still{i + 1}" style="position: absolute; inset: 0; z-index: 2">'
                      f'<img id="v-still{i + 1}" class="clip" src="{s["src"]}" data-start="{a}" '
                      f'data-duration="{round(b - a, 3)}" data-track-index="0" data-color-grading="{grade}" '
                      f'style="position: absolute; left: 0; top: 0; width: 1080px; height: 1920px; object-fit: cover">'
                      f'</div>')
        if s.get("zoom"):
            zoom(f"#w-still{i + 1}", HOOK_SCALE if s["zoom"] == "strong" else ZOOM_SCALE, 1, "50% 35%",
                 ZOOM_DUR, "expo.out", a)

    sounds = [{**s, "at": timeline_map.resolve(s["at"], tmap)} for s in spec.get("sounds", [])]
    if hook:
        sounds.insert(0, {"id": "hook", "src": HOOK_SFX, "at": 0.0, "dur": 1.1, "fade_out": 0.45, "trim_db": 6})
    sounds = [s for s in sounds if not sfx_level.missing(s["src"])]
    ends, lines = [], []
    for i, s in enumerate(sorted(sounds, key=lambda s: s["at"])):
        ms = s.get("media_start", 0)
        dur = round(min(s.get("dur", 60), media_len(s["src"]) - ms, total - s["at"]), 2)
        vol = s["volume"] if "volume" in s else sfx_level.volume(s["src"], ms, dur, s.get("trim_db", 0))
        lane = next((k for k, e in enumerate(ends) if e <= s["at"]), len(ends))
        if lane == len(ends):
            ends.append(0)
        ends[lane] = s["at"] + dur
        attrs = (f' data-media-start="{ms}"' if ms else "") + (f' data-fade-out="{s["fade_out"]}"' if s.get("fade_out") else "")
        lines.append(f'      <audio id="sfx-x-{s.get("id", i + 1)}" class="clip" src="{s["src"]}" data-start="{s["at"]}" '
                     f'data-duration="{dur}"{attrs} data-track-index="{FIRST_TRACK + lane}" data-volume="{vol}"></audio>')
        print(f"  sound {s['src']}: {s['at']:.2f}, {dur:.2f} s, volume {vol}")

    page = block(page, "STILLS", "\n".join(stills))
    page = block(page, "MUSIC", music_block(spec, tmap, total))
    page = re.sub(r"[ \t]*// EXTRAS:zoom\n.*?// /EXTRAS:zoom\n", "", page, flags=re.S)
    if zooms:
        m = re.search(r'^[ \t]*window\.__timelines\[["\']main["\']\]\s*=\s*(\w+);', page, flags=re.M)
        if not m:
            sys.exit(f'{index}: line window.__timelines["main"] = <timeline>; not found')
        body = "      // EXTRAS:zoom\n" + "\n".join(z.replace("TL.", m.group(1) + ".") for z in zooms) + \
               "\n      // /EXTRAS:zoom\n"
        page = page[:m.start()] + body + page[m.start():]
    open(index, "w", encoding="utf8").write(page)
    write_block(index, "extras", "\n".join(lines))
    guard.record("stills", "music", "zooms", "extra sounds")
    print(f"{len(zooms)} zooms, {len(stills)} stills, {len(lines)} sounds -> {index}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main(sys.argv[1:])
