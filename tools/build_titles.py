"""Build compositions/titles.html — headlines in the brand style (frame.md).

Input JSON (reel timeline seconds):
{
  "titles": [
    {"id": "hook", "lines": ["QUESTION?!"], "type": "big", "start": 0.0, "end": 3.1},
    {"id": "place", "lines": ["CITY, PLACE"], "emoji": ["1f1ec-1f1ea"], "start": 3.4, "end": 7.6},
    {"id": "fact", "lines": ["FIRST LINE", "SECOND LINE"], "emoji": ["1f347"], "start": 10.35, "end": 13.25,
     "sfx": "assets/audio/sfx-pop-1.wav"}
  ]
}

Size rule (frame.md):
- standard: ALL standard titles share one size = min(100, floor(918 / widest line of any standard title)).
- big (hook, optionally the closing question): its own size, longest line = 918 px.
- "px": 90 on a title overrides it (only where the prompt asks).
Line width counts the text, then for each emoji a space (0.30 em) once + 1.06 em per emoji
(1 em image + 0.06 em margin), exactly as rendered.
Emoji: Twemoji codepoints, files assets/pictures/emoji-<code>.svg (tools/fetch_emoji.py), after the last line.
A warning names any standard title that shrinks all the others (and the size they would have without it).
start, end: reel seconds or anchors such as "B@11.50" / "B.end" (tools/timeline_map.py).
sfx (optional, max 1.0 s): written as <audio> between <!-- SFX:titles --> and <!-- /SFX:titles -->
in index.html (markers are added before the end of #root if missing). Volume is automatic
(tools/sfx_level.py); "sfx_trim_db" nudges it (hook whoosh: 6), "sfx_volume" overrides it.

Usage (from the HyperFrames project root):
  python -I tools/build_titles.py titles.json compositions/titles.html [index.html]
"""
import json
import math
import os
import re
import subprocess
import sys

from PIL import ImageFont

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sfx_level  # noqa: E402
import timeline_map  # noqa: E402

FONT = "assets/fonts/Montserrat-Black.ttf"
BASE = 100
MAXW = 918
SHRINK_WARN = 0.85   # warn when one title makes the shared size < 85 % of what the next one allows
EMOJI_ADV = 1.06   # 1em image + 0.06em margin


def media_len(path, default=1.0):
    try:
        out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                             capture_output=True, text=True, timeout=20).stdout.strip()
        return round(float(out), 2)
    except Exception:
        return default


def write_sfx(index, tag, items):
    """Replace the block between <!-- SFX:tag --> markers; add the markers before #root closes if missing."""
    html = open(index, encoding="utf8").read()
    body = "\n".join(
        f'      <audio id="{aid}" class="clip" src="{src}" data-start="{st}" data-duration="{min(1.0, media_len(src))}" '
        f'data-track-index="8" data-volume="{vol}"></audio>' for aid, src, st, vol in items)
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
    print(f"{len(items)} sfx -> {index}")


def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def main(src, dst, index=None):
    data = json.load(open(src, encoding="utf8"))
    font = ImageFont.truetype(FONT, 1000)
    em = lambda s: font.getlength(s) / 1000.0

    def emojis(t):
        e = t.get("emoji") or []
        return [e] if isinstance(e, str) else e

    def widest(t):
        lines = [ln.upper() for ln in t["lines"]]
        ws = []
        for k, ln in enumerate(lines):
            w = em(ln)
            if k == len(lines) - 1 and emojis(t):
                w += em(" ") + EMOJI_ADV * len(emojis(t))
            ws.append(w)
        return max(ws)

    titles = data["titles"]
    std = [widest(t) for t in titles if t.get("type", "standard") != "big"]
    std_px = min([BASE] + [math.floor(MAXW / w) for w in std])
    sized = sorted(((min(BASE, math.floor(MAXW / widest(t))), str(t.get("id", "?")), t)
                    for t in titles if t.get("type", "standard") != "big"), key=lambda x: x[0])
    for k in range(1, len(sized)):                 # outliers that pull the shared size down
        if sized[k - 1][0] < SHRINK_WARN * sized[k][0]:
            names = ", ".join(f"'{i}' ({' / '.join(t['lines'])}) allows {px}px" for px, i, t in sized[:k])
            print(f"! long title(s) shrink all standard titles to {std_px}px: {names}; "
                  f"without them the size would be {sized[k][0]}px - shorten or re-break the lines")
            break

    blocks, js, sfx = [], [], []
    for i, t in enumerate(titles):
        tid = "tt-" + t.get("id", str(i + 1))
        if t.get("px"):
            px = t["px"]
        elif t.get("type", "standard") == "big":
            px = round(MAXW / widest(t), 1)
        else:
            px = std_px
        lines = [esc(ln.upper()) for ln in t["lines"]]
        if emojis(t):
            lines[-1] += " " + "".join(f'<img class="em" src="assets/pictures/emoji-{c}.svg" alt="" />' for c in emojis(t))
        inner = "<br />".join(f'<span class="ln">{ln}</span>' for ln in lines)
        st, en = timeline_map.resolve(t["start"]), timeline_map.resolve(t["end"])
        blocks.append(
            f'    <div id="{tid}" class="tt clip" data-start="{st}" data-duration="{round(en - st, 2)}">'
            f'<div id="{tid}-in" class="tt-in" data-layout-allow-safe-zone style="font-size: {px}px">{inner}</div></div>')
        js.append(f'    tl.fromTo("#{tid}-in", {{ scale: 0, opacity: 0 }}, {{ scale: 1, opacity: 1, duration: 0.2, ease: "back.out(2.2)" }}, {st});')
        if t.get("sfx"):
            vol = t.get("sfx_volume") or sfx_level.volume(
                t["sfx"], 0, min(1.0, media_len(t["sfx"])), t.get("sfx_trim_db", 0))
            sfx.append((f"sfx-{tid}", t["sfx"], st, vol))

    html = f"""<template>
  <style>
    @font-face {{ font-family: "Montserrat Black HF"; src: url("assets/fonts/Montserrat-Black.ttf") format("truetype"); font-weight: 900; }}
    #root {{ position: absolute; inset: 0; pointer-events: none; }}
    .tt {{ position: absolute; left: 0; top: 346px; width: 1080px; height: 400px; overflow: visible; }}
    .tt-in {{
      width: 1080px; text-align: center; transform-origin: 50% 30%;
      font-family: "Montserrat Black HF", "Montserrat", sans-serif; font-weight: 900; text-transform: uppercase;
      line-height: 1.08; color: var(--color-title, #FFD400);
      -webkit-text-stroke: 16px var(--color-title-stroke, #000000); paint-order: stroke fill;
      text-shadow: 0 5px 8px rgba(0, 0, 0, 0.4);
    }}
    .ln {{ white-space: nowrap; }}
    .em {{ height: 1em; width: 1em; vertical-align: -0.12em; margin-left: 0.06em; filter: drop-shadow(0 5px 4px rgba(0, 0, 0, 0.4)); }}
  </style>
  <div id="root" data-composition-id="titles" data-width="1080" data-height="1920" data-layout-allow-overflow>
{chr(10).join(blocks)}
  </div>
  <script>
    const tl = gsap.timeline({{ paused: true }});
{chr(10).join(js)}
    window.__timelines["titles"] = tl;
  </script>
</template>
"""
    open(dst, "w", encoding="utf8").write(html)
    print(f"{len(titles)} titles, standard {std_px}px -> {dst}")
    if index:
        write_sfx(index, "titles", sfx)


if __name__ == "__main__":
    main(*sys.argv[1:4])
