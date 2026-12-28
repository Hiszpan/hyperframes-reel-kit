"""Build compositions/stickers.html — stickers with the brand motion presets (frame.md).

Input JSON (reel timeline seconds):
{
  "stickers": [
    {"id": "grapes", "src": "assets/pictures/grapes.png", "start": 5.12, "end": 6.62, "side": "left",
     "sfx": "assets/audio/sfx-cash-register.wav"},
    {"id": "steak", "src": "assets/pictures/sticker-emoji-1f969.png", "start": "F@5.40",
     "level": "under"},
    {"id": "bottle", "src": "assets/pictures/bottle.png", "start": 8.6, "end": 10.0, "preset": "fly-across",
     "x": 0, "y": 1040, "w": 100, "h": 330,
     "sfx": [{"src": "assets/audio/swish.wav", "media_start": 0.3, "fade_out": 0.3}]}
  ]
}

Presets ("preset"). Left out, the preset follows from the screen:
  pop         (default for a sticker alone on screen) centred, scales in place 0→1 with a small turn,
              0.35 s back.out(2.2), sways up to 0.6 s, scales out 0.25 s back.in(2) at its end.
  fly-in      (default when two stickers are on screen together - the first from the left, the other
              from the right - or when "side" left/right / "x" is given) flies in from its side, 0.42 s back.out(1.7) to a slight tilt, sways up to 0.6 s, scales out
              0.25 s back.in(2) at its end. On both, a short sticker gets a shorter sway, never a cut-off exit.
  fly-across  crosses the frame left→right on an arc with 1.5 turns over the whole clip (only when
              the prompt asks).
Position and size (all optional — leave them out for the default). The image is FITTED into the
level's box (keeps its aspect: wide images get wider, tall ones narrower) and never moved up into
the captions (band y 1135–1227; the fly-in tilt and overshoot are allowed for):
  level    default: box 330×320, top y=1260 (just under the captions, chin level)
           "high":  box 330×330, bottom y=1100 (whole box above the captions)
           "low":   box 330×320, bottom y=1580
           "under": box 500×260, top y=1285, under the captions; left x=230 / center / right edge 840
           (high / low / under only when the prompt asks for it)
           Same on every level: a sticker alone on screen is CENTRED; only two on screen together
           take left (first) and right (second).
  side     "left" | "right" | "center"  (default: alone -> "center" (pop); pair -> first "left", other "right").
           Set it only when the prompt names a side or the centre would cover a face.
           default x: left 70, centred on x=540, right edge 888 (right of 888 is the platform icon rail)
  x, y     top-left of the box in px; an explicit y wins over level
  w, h     explicit size (only when asked); one of them alone -> the other from the image aspect
  A box that still reaches into the caption band (explicit x/y/w/h) is reported with "!".
  A sticker on a face for half of its time or more is reported with "!" and the free places (faces.py, Windows only);
  "face_ok": true accepts it.
start, end, at: reel seconds or anchors such as "B@11.50" / "B.end" (tools/timeline_map.py).
end      optional: default start + 1.5 s, or the first cut between start + 1.0 and start + 1.5
         (cuts from timeline_map.json). A fly-in or pop on screen < 1.0 or > 1.6 s is reported with "!".
sfx: every sticker has one. Omitted on a fly-in or pop -> assets/audio/sfx-pop-1.wav, or sfx-pop-2.wav for the
     first of two stickers that are on screen together. fly-across has no default.
     A path (plays at start) or a list of {src, at ("start"|time), media_start, dur, fade_out,
     trim_db, volume}. VOLUME IS AUTOMATIC (tools/sfx_level.py) so all effects sound equally loud;
     "trim_db" nudges one effect, "volume" overrides it - both only when the prompt asks.
     dur defaults to the file length, max 1.0 s (the pre-trimmed kit files cash-register and danger
     play in full). Overlapping SFX get the next audio track.
     Written between <!-- SFX:stickers --> and <!-- /SFX:stickers --> in index.html (markers are
     added before the end of #root if missing).

Usage (from the HyperFrames project root):
  python -I tools/build_stickers.py stickers.json compositions/stickers.html [index.html]
"""
import json
import os
import re
import subprocess
import sys

from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import faces  # noqa: E402
import guard  # noqa: E402
import sfx_level  # noqa: E402
import timeline_map  # noqa: E402

SFX_MAX = 1.0
KIT_DUR = {"sfx-cash-register.wav": 1.11, "sfx-danger.wav": 1.16}
POP, POP_PAIR = "assets/audio/sfx-pop-1.wav", "assets/audio/sfx-pop-2.wav"
CAP_TOP, CAP_BOTTOM, CAP_LEFT, CAP_RIGHT = 1135, 1227, 192, 888   # caption row incl. the active-word box
LEVELS = {                      # max box (w, h) and vertical anchor
    None:    {"box": (330, 320), "top": 1260},
    "high":  {"box": (330, 330), "bottom": 1100},
    "low":   {"box": (330, 320), "bottom": 1580},
    "under": {"box": (500, 260), "top": 1285},
}
DEF_LEFT, DEF_RIGHT_EDGE = 70, 888
UNDER_LEFT, UNDER_RIGHT_EDGE = 230, 840
DUR, DUR_MIN, DUR_MAX = 1.5, 1.0, 1.6
SWAY, EXIT_LEAD = 0.6, 0.29    # the 0.25 s exit starts this long before the clip ends


def rise(w, h):
    """How far a fly-in or pop reaches past its box: up to 6° tilt + back.out scale overshoot (~1.02)."""
    return 0.06 * w + 0.015 * h


def settle(a, st, en, entry, sway_rot, exit_rot):
    """Sway after the entry, then scale out. The sway gives way so the exit ends inside the clip."""
    out = round(max(en - EXIT_LEAD, st + entry), 4)
    sway = round(min(SWAY, out - st - entry), 4)
    lines = []
    if sway > 0:
        lines.append(f'    tl.to("{a}", {{ rotation: {sway_rot}, duration: {sway}, ease: "sine.inOut" }}, {round(st + entry, 4)});')
    lines.append(f'    tl.to("{a}", {{ scale: 0, rotation: {exit_rot}, duration: 0.25, ease: "back.in(2)" }}, {out});')
    return lines


def cuts():
    try:
        with open(timeline_map.MAP, encoding="utf8") as fh:
            return json.load(fh).get("cuts", [])
    except (OSError, ValueError):
        return []


def place(stk, cut_list, tmap=None):
    """Fill in when, how and where every sticker shows: start, end, preset, "box" (x, y, w, h), "from" (side)."""
    for s in stk:
        s["start"] = timeline_map.resolve(s["start"], tmap)
        if "end" in s:
            s["end"] = timeline_map.resolve(s["end"], tmap)
        else:
            s["end"] = next((c for c in cut_list if s["start"] + DUR_MIN <= c <= s["start"] + DUR),
                            timeline_map.snap(s["start"] + DUR))
    for i, s in enumerate(stk):                      # default preset: alone on screen -> pop, centred
        if "preset" not in s:
            shared = any(s["start"] < o["end"] and o["start"] < s["end"] for j, o in enumerate(stk) if j != i)
            sided = s.get("side") in ("left", "right") or "x" in s
            s["preset"] = "fly-in" if shared or sided else "pop"
            if shared and not sided:                 # two at once: the first from the left, the other from the right
                first = all(s["start"] < o["start"] or (s["start"] == o["start"] and i < j)
                            for j, o in enumerate(stk) if j != i and s["start"] < o["end"] and o["start"] < s["end"])
                s.setdefault("side", "left" if first else "right")
    for i, s in enumerate(stk):
        level = s.get("level")
        if level not in LEVELS:
            sys.exit(f"sticker {s.get('id', i + 1)}: unknown level {level!r} (high | low | under)")
        lv = LEVELS[level]
        iw, ih = Image.open(s["src"]).size if os.path.exists(s["src"]) else (1, 1)
        if "w" in s and "h" in s:
            w, h = s["w"], s["h"]
        elif "w" in s:
            w, h = s["w"], round(s["w"] * ih / iw)
        elif "h" in s:
            w, h = round(s["h"] * iw / ih), s["h"]
        else:                                        # fit into the level's box
            k = min(lv["box"][0] / iw, lv["box"][1] / ih)
            w, h = round(iw * k), round(ih * k)
        side = s.get("side") or ("center" if s["preset"] == "pop" and "x" not in s
                                 else "right" if "x" in s and s["x"] + w / 2 > 540 else "left")
        if level == "under":
            x = s.get("x", {"left": UNDER_LEFT, "center": round(540 - w / 2),
                            "right": UNDER_RIGHT_EDGE - w}[side])
        else:
            x = s.get("x", {"left": DEF_LEFT, "center": round(540 - w / 2), "right": DEF_RIGHT_EDGE - w}[side])
        y = s["y"] if "y" in s else (lv["top"] if "top" in lv else lv["bottom"] - h)
        s["box"], s["from"] = (x, y, w, h), side


def on_face(s, shots, clips):
    """None, or the places that are free, for a placed sticker that covers a face. "face_ok": true accepts it."""
    x, y, w, h = s["box"]
    if s["preset"] == "fly-across" or s.get("face_ok") or not faces.covers(s["box"], s["start"], s["end"], shots, clips):
        return None
    free = [name for name, fx, fy in (("side left", DEF_LEFT, y), ("side right", DEF_RIGHT_EDGE - w, y),
                                      ("level low", x, LEVELS["low"]["bottom"] - h))
            if not faces.covers((fx, fy, w, h), s["start"], s["end"], shots, clips)]
    return f"free there: {', '.join(free)}" if free else "no free place, show it on another word"


def media_len(path, default=1.0):
    try:
        out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                             capture_output=True, text=True, timeout=20).stdout.strip()
        return float(out)
    except Exception:
        return default


def write_block(index, tag, body):
    """Replace the block between <!-- SFX:tag --> markers; add the markers before #root closes if missing."""
    html = open(index, encoding="utf8").read()
    start, end = f"<!-- SFX:{tag} -->", f"<!-- /SFX:{tag} -->"
    if start not in html:
        cut = html.rfind("</div>", 0, html.rfind("</body>"))
        if cut < 0:
            print(f"cannot place SFX markers in {index}")
            return
        html = html[:cut] + f"  {start}\n      {end}\n    " + html[cut:]
    pat = rf"({re.escape(start)})(.*?)(\s*{re.escape(end)})"
    html = re.sub(pat, lambda m: m.group(1) + ("\n" + body if body else "") + m.group(3), html, count=1, flags=re.S)
    open(index, "w", encoding="utf8").write(html)
    print(f"{body.count('<audio')} sfx -> {index}")


def main(src, dst, index=None):
    guard.check("stickers", "sticker sounds")
    data = json.load(open(src, encoding="utf8"))
    css, blocks, js, sfx = [], [], [], []

    cut_list, film = cuts(), faces.footage()
    stk = data["stickers"]
    place(stk, cut_list)
    for i, s in enumerate(stk):                      # default sound
        if s.get("sfx") or s["preset"] not in ("fly-in", "pop"):
            continue
        # first of two on screen together; with equal starts the earlier one in the list
        first_of_pair = any(s["start"] < o["start"] < s["end"] or (o["start"] == s["start"] and j > i)
                            for j, o in enumerate(stk) if j != i)
        s["sfx"] = POP_PAIR if first_of_pair else POP

    for i, s in enumerate(data["stickers"]):
        sid = s.get("id", str(i + 1))
        box, art = f"stk-{sid}", f"{sid}-art"
        st, en = s["start"], s["end"]
        preset = s["preset"]
        (x, y, w, h), side = s["box"], s["from"]
        if preset in ("fly-in", "pop"):
            r = rise(w, h)
            if x < CAP_RIGHT and x + w > CAP_LEFT and y - r < CAP_BOTTOM and y + h + r > CAP_TOP:
                print(f"! sticker {sid}: box {x},{y} {w}x{h} reaches into the caption band (y {CAP_TOP}-{CAP_BOTTOM})")
            if not DUR_MIN <= en - st <= DUR_MAX:
                print(f"! sticker {sid}: on screen {en - st:.2f} s (rule 1-1.5 s)")
            problem = film and on_face(s, *film)
            if problem:
                print(f"! sticker {sid}: covers a face at {st:.2f} s - {problem}")
        css.append(f'    #{box} {{ left: {x}px; top: {y}px; width: {w}px; height: {h}px; }}')
        blocks.append(
            f'    <div id="{box}" class="stk clip" data-start="{st}" data-duration="{round(en - st, 4)}" data-layout-ignore>\n'
            f'      <div id="{art}" class="art"><img src="{s["src"]}" alt="" /></div>\n    </div>')

        a = f"#{art}"
        if preset == "fly-in":
            d = 1 if side == "right" else -1
            js += [f"    // {sid}: fly-in from the {'left' if d < 0 else 'right'}",
                   f'    tl.fromTo("{a}", {{ x: {460 * d}, rotation: {35 * d}, scale: 0.8 }}, {{ x: 0, rotation: {6 * d}, scale: 1, duration: 0.42, ease: "back.out(1.7)" }}, {st});',
                   *settle(a, st, en, 0.42, -4 * d, -20 * d)]
        elif preset == "fly-across":
            dur = round(max(0.6, en - st - 0.1), 2)
            js += [f"    // {sid}: fly-across on an arc with rotation",
                   f'    tl.fromTo("{a}", {{ x: -200, rotation: -30 }}, {{ x: 1180, rotation: 510, duration: {dur}, ease: "power1.inOut" }}, {st});',
                   f'    tl.fromTo("{a}", {{ y: 60 }}, {{ y: -120, duration: {round(dur / 2, 2)}, ease: "sine.out" }}, {st});',
                   f'    tl.to("{a}", {{ y: 40, duration: {round(dur / 2, 2)}, ease: "sine.in" }}, {round(st + dur / 2, 4)});']
        elif preset == "pop":
            js += [f"    // {sid}: pop in place",
                   f'    tl.fromTo("{a}", {{ scale: 0, rotation: -12 }}, {{ scale: 1, rotation: 4, duration: 0.35, ease: "back.out(2.2)" }}, {st});',
                   *settle(a, st, en, 0.35, -4, 12)]
        else:
            sys.exit(f"unknown preset {preset!r} (pop | fly-in | fly-across)")

        items = s.get("sfx") or []
        if not items:
            print(f"! sticker {sid} has no sound - every pop-in needs one")
        if isinstance(items, str):
            items = [{"src": items}]
        for k, it in enumerate(items):
            if sfx_level.missing(it["src"]):
                continue
            at = it.get("at", "start")
            t = st if at == "start" else timeline_map.resolve(at)
            ms = it.get("media_start", 0)
            longest = KIT_DUR.get(os.path.basename(it["src"]), SFX_MAX)
            dur = round(it.get("dur", min(longest, max(0.05, media_len(it["src"]) - ms))), 2)
            vol = it["volume"] if "volume" in it else sfx_level.volume(it["src"], ms, dur, it.get("trim_db", 0))
            attrs = f' data-media-start="{ms}"' if ms else ""
            if it.get("fade_out"):
                attrs += f' data-fade-out="{it["fade_out"]}"'
            sfx.append((round(t, 2), dur, f'      <audio id="sfx-{sid}-{k + 1}" class="clip" src="{it["src"]}" data-start="{round(t, 2)}" '
                        f'data-duration="{dur}"{attrs} data-track-index="{{lane}}" data-volume="{vol}"></audio>'))

    html = f"""<template>
  <style>
    #root {{ position: absolute; inset: 0; pointer-events: none; }}
    .stk {{ position: absolute; }}
    .stk .art {{ position: absolute; inset: 0; filter: drop-shadow(0 10px 14px rgba(0, 0, 0, 0.35)); }}
    .stk .art img {{ width: 100%; height: 100%; object-fit: contain; display: block; }}
{chr(10).join(css)}
  </style>
  <div id="root" data-composition-id="stickers" data-width="1080" data-height="1920" data-layout-allow-overflow data-layout-allow-overlap>
{chr(10).join(blocks)}
  </div>
  <script>
    const tl = gsap.timeline({{ paused: true }});
{chr(10).join(js)}
    window.__timelines["stickers"] = tl;
  </script>
</template>
"""
    os.makedirs(os.path.dirname(dst) or ".", exist_ok=True)
    open(dst, "w", encoding="utf8").write(html)
    print(f"{len(data['stickers'])} stickers -> {dst}")

    # lanes: SFX on track 4, the next track only where two overlap
    ends, lines = [], []
    for t, dur, tag in sorted(sfx):
        lane = next((k for k, e in enumerate(ends) if e <= t), len(ends))
        if lane == len(ends):
            ends.append(t + dur)
        else:
            ends[lane] = t + dur
        lines.append(tag.replace("{lane}", str(4 + lane)))
    if index:
        write_block(index, "stickers", "\n".join(lines))
    guard.record("stickers", *["sticker sounds"] * bool(index))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")   # Polish words readable in any console
    main(*[a for a in sys.argv[1:] if not a.startswith("--")][:3])
