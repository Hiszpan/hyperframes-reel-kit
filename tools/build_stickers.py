"""Build compositions/stickers.html — stickers with the brand motion presets (frame.md).

Input JSON (reel timeline seconds):
{
  "stickers": [
    {"id": "grapes", "src": "assets/pictures/grapes.png", "start": 5.12, "end": 6.62, "side": "left",
     "sfx": "assets/audio/boing.mp3"},
    {"id": "pom", "src": "assets/pictures/pomegranate.png", "start": 6.05, "end": 7.55,
     "sfx": [{"src": "assets/audio/pop.mp3", "at": 6.13, "volume": 2.5}]},
    {"id": "bottle", "src": "assets/pictures/bottle.png", "start": 8.6, "end": 10.0, "preset": "fly-across",
     "x": 0, "y": 1040, "w": 100, "h": 330,
     "sfx": [{"src": "assets/audio/swish.mp3", "media_start": 0.3, "volume": 3.5, "fade_out": 0.3}]}
  ]
}

Presets ("preset"):
  fly-in      (default) flies in from its side, 0.42 s back.out(1.7) to a slight tilt, sways 0.6 s,
              scales out 0.25 s back.in(2) at its end.
  fly-across  crosses the frame left→right on an arc with 1.5 turns over the whole clip.
Position (all optional — leave them out for the default):
  side   "left" | "right"  (default: from x, else "left")
  x, y   top-left of the sticker box in px. Defaults: left x=70, right x=558, y=1236 (chin level).
  level  "high" (whole box above the captions, bottom at y=1110) | "low" (y +150, bottom kept above
         y=1580) — only when the prompt explicitly says higher/lower. An explicit y wins over level.
  w, h   box size; w default 330, h default from the image aspect.
sfx: a path (plays at start) or a list of {src, at ("start"|seconds), volume, media_start, dur, fade_out};
     dur defaults to the file length, max 1.0 s. Overlapping SFX get the next audio track.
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

SFX_MAX = 1.0
DEF_X = {"left": 70, "right": 558}
DEF_Y = 1236
HIGH_BOTTOM = 1110   # "high": whole box above the caption band (1135–1226)
LOW_SHIFT = 150
BOTTOM = 1580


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
    data = json.load(open(src, encoding="utf8"))
    css, blocks, js, sfx = [], [], [], []

    for i, s in enumerate(data["stickers"]):
        sid = s.get("id", str(i + 1))
        box, art = f"stk-{sid}", f"{sid}-art"
        st, en = round(s["start"], 2), round(s["end"], 2)
        preset = s.get("preset", "fly-in")
        w = s.get("w", 330)
        h = s.get("h")
        if h is None:
            h = w
            if os.path.exists(s["src"]):
                iw, ih = Image.open(s["src"]).size
                h = round(w * ih / iw)
        side = s.get("side") or ("right" if "x" in s and s["x"] + w / 2 > 540 else "left")
        x = s.get("x", DEF_X[side])
        level = s.get("level")
        if "y" in s:
            y = s["y"]
        elif level == "high":
            y = HIGH_BOTTOM - h
        elif level == "low":
            y = min(DEF_Y + LOW_SHIFT, BOTTOM - h)
        else:
            y = DEF_Y
        css.append(f'    #{box} {{ left: {x}px; top: {y}px; width: {w}px; height: {h}px; }}')
        blocks.append(
            f'    <div id="{box}" class="stk clip" data-start="{st}" data-duration="{round(en - st, 2)}" data-layout-ignore>\n'
            f'      <div id="{art}" class="art"><img src="{s["src"]}" alt="" /></div>\n    </div>')

        a = f"#{art}"
        if preset == "fly-in":
            d = -1 if side == "left" else 1
            js += [f"    // {sid}: fly-in from the {'left' if d < 0 else 'right'}",
                   f'    tl.fromTo("{a}", {{ x: {460 * d}, rotation: {35 * d}, scale: 0.8 }}, {{ x: 0, rotation: {6 * d}, scale: 1, duration: 0.42, ease: "back.out(1.7)" }}, {st});',
                   f'    tl.to("{a}", {{ rotation: {-4 * d}, duration: 0.6, ease: "sine.inOut" }}, {round(st + 0.42, 2)});',
                   f'    tl.to("{a}", {{ scale: 0, rotation: {-20 * d}, duration: 0.25, ease: "back.in(2)" }}, {round(en - 0.29, 2)});']
        elif preset == "fly-across":
            dur = round(max(0.6, en - st - 0.1), 2)
            js += [f"    // {sid}: fly-across on an arc with rotation",
                   f'    tl.fromTo("{a}", {{ x: -200, rotation: -30 }}, {{ x: 1180, rotation: 510, duration: {dur}, ease: "power1.inOut" }}, {st});',
                   f'    tl.fromTo("{a}", {{ y: 60 }}, {{ y: -120, duration: {round(dur / 2, 2)}, ease: "sine.out" }}, {st});',
                   f'    tl.to("{a}", {{ y: 40, duration: {round(dur / 2, 2)}, ease: "sine.in" }}, {round(st + dur / 2, 2)});']
        else:
            sys.exit(f"unknown preset {preset!r} (fly-in | fly-across)")

        items = s.get("sfx") or []
        if isinstance(items, str):
            items = [{"src": items}]
        for k, it in enumerate(items):
            at = it.get("at", "start")
            t = st if at == "start" else float(at)
            ms = it.get("media_start", 0)
            dur = round(it.get("dur", min(SFX_MAX, max(0.05, media_len(it["src"]) - ms))), 2)
            attrs = f' data-media-start="{ms}"' if ms else ""
            if it.get("fade_out"):
                attrs += f' data-fade-out="{it["fade_out"]}"'
            sfx.append((round(t, 2), dur, f'      <audio id="sfx-{sid}-{k + 1}" class="clip" src="{it["src"]}" data-start="{round(t, 2)}" '
                        f'data-duration="{dur}"{attrs} data-track-index="{{lane}}" data-volume="{it.get("volume", 1)}"></audio>'))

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


if __name__ == "__main__":
    main(*sys.argv[1:4])
