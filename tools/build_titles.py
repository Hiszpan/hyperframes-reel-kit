"""Build compositions/titles.html — headlines in the brand style (frame.md).

Input JSON (reel timeline seconds):
{
  "titles": [
    {"id": "hook", "lines": ["QUESTION?!"], "type": "big", "start": 0.0, "end": 1.5},
    {"id": "place", "lines": ["CITY, PLACE"], "emoji": ["1f1ec-1f1ea"], "start": 3.4},
    {"id": "fact", "lines": ["FIRST LINE", "SECOND LINE"], "emoji": ["1f347"], "start": 10.35, "end": 13.25,
     "sfx": "assets/audio/sfx-pop-1.wav"}
  ]
}

Size rule (frame.md): fixed sizes, nothing is shrunk to fit.
- standard: 100 px. big (hook, optionally the closing question): 130 px.
- A line wider than 918 px wraps at a space; the text grows downward from y=346. Max 2 lines:
  more is reported with "!" (shorten the text or re-break "lines").
- A single word wider than 918 px is reported with "!" and the px that would fit: ask the user
  for a smaller size for that title or another word. Never decide it yourself.
- "px": 90 on a title overrides the size (only where the prompt or the user asks).
- A second line that is one short word ("I...", "Z", "NA") is reported with "!" and a better break
  ("lines": ["FIRST", "LAST TWO"]): use it, a lone short word reads as a mistake.
Line width counts the text, then for each emoji a space (0.30 em) once + 1.06 em per emoji
(1 em image + 0.06 em margin), exactly as rendered.
--dry-run: print the line breaks, sizes and warnings only (no timeline_map.json needed, nothing written).
Use it for the storyboard.
Emoji: Twemoji codepoints, files assets/pictures/emoji-<code>.svg (tools/fetch_emoji.py), after the last line.
More than 2 emoji on one title is reported with "!".
start, end: reel seconds or anchors such as "B@11.50" / "B.end" (tools/timeline_map.py).
end      optional. A title never runs across a cut (cuts from timeline_map.json).
         standard: 3 s - default start + 3 s, or the first cut after start + 0.5 s, or the next title.
         Under 2.9 s is reported with "!": plan the cut so the shot holds the title for 3 s.
         big (hook, closing question): 1-1.5 s - default start + 1.5 s, or the first cut between
         start + 0.5 and start + 1.5. Outside 1.0-1.6 s is reported with "!".
A title that reaches the eyes of a face for half of its time or more is reported with "!" and a way out (faces.py, Windows only);
"face_ok": true on the title accepts it.
sfx (optional, max 1.0 s): written as <audio> between <!-- SFX:titles --> and <!-- /SFX:titles -->
in index.html (markers are added before the end of #root if missing). Volume is automatic
(tools/sfx_level.py); "sfx_trim_db" nudges it (hook whoosh: 6), "sfx_volume" overrides it.

Usage (from the HyperFrames project root):
  python -I tools/build_titles.py titles.json compositions/titles.html [index.html]
  python -I tools/build_titles.py titles.json --dry-run
"""
import json
import math
import os
import re
import subprocess
import sys

from PIL import ImageFont

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import faces  # noqa: E402
import guard  # noqa: E402
import sfx_level  # noqa: E402
import timeline_map  # noqa: E402

FONT = "assets/fonts/Montserrat-Black.ttf"
STD_PX = 100       # frame.md › typography.title.px
BIG_PX = 130       # frame.md › typography.title-big.px
MAXW, TOP = 918, 346
MAX_LINES = 2
MAX_EMOJI = 2      # frame.md › components.title.emoji
EMOJI_ADV = 1.06   # 1em image + 0.06em margin
DUR, DUR_MIN, DUR_MAX = 1.5, 1.0, 1.6   # big titles: 1-1.5 s (CLAUDE.md › Titles)
STD_DUR, STD_MIN, STD_MAX = 3.0, 2.9, 3.1   # standard titles: 3 s
CUT_MIN = 0.5      # a title never runs across a cut: it ends on the first cut after start + 0.5 s
EYES = -0.15       # titles sit on caps and foreheads by design: only one that reaches the eyes is reported
ORPHAN_CHARS = 2   # a last line of one word with <= 2 letters is a lone short word


def cuts():
    try:
        with open(timeline_map.MAP, encoding="utf8") as fh:
            return json.load(fh).get("cuts", [])
    except (OSError, ValueError):
        return []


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


def emojis(t):
    e = t.get("emoji") or []
    return [e] if isinstance(e, str) else e


def measure(titles):
    """{id: px, lines after wrapping, warnings, box of the drawn text}"""
    font = ImageFont.truetype(FONT, 1000)
    em = lambda s: font.getlength(s) / 1000.0

    def wrap(t, px):
        """Lines after auto-wrap at MAXW (the emoji stays on the last line) + warnings."""
        tail = (em(" ") + EMOJI_ADV * len(emojis(t))) * px if emojis(t) else 0
        out, warn = [], []
        for ln in t["lines"]:
            cur = []
            for word in ln.upper().split():
                if em(word) * px > MAXW:
                    warn.append(f"word '{word}' is {em(word) * px:.0f}px at {px}px, wider than {MAXW}px - "
                                f"ask the user: \"px\": {math.floor(MAXW / em(word))} for this title, or another word")
                if cur and em(" ".join(cur + [word])) * px > MAXW:
                    out.append(cur)
                    cur = []
                cur.append(word)
            out.append(cur)
        while len(out[-1]) > 1 and em(" ".join(out[-1])) * px + tail > MAXW:   # make room for the emoji
            out.append([out[-1].pop()])
            if len(out) > 1 and out[-2] == []:
                out.pop(-2)
        lines = [" ".join(w) for w in out]
        if tail and em(lines[-1]) * px + tail > MAXW and len(out[-1]) == 1:
            warn.append(f"'{lines[-1]}' + emoji is wider than {MAXW}px - ask the user: a smaller \"px\" or no emoji")
        if len(out) >= 2 and len(out[-1]) == 1 and len(out[-2]) > 1 \
                and len(re.sub(r"\W", "", out[-1][0])) <= ORPHAN_CHARS:
            fix = out[:-2] + [out[-2][:-1], [out[-2][-1], out[-1][0]]]
            if all(em(" ".join(w)) * px <= MAXW for w in fix):
                warn.append(f"lone short word '{lines[-1]}' on the last line - use \"lines\": "
                            f"{json.dumps([' '.join(w) for w in fix], ensure_ascii=False)}")
        if len(lines) > MAX_LINES:
            warn.append(f"{len(lines)} lines (max {MAX_LINES}): {' / '.join(lines)} - shorten the text or ask the user")
        return lines, warn

    out = {}
    for i, t in enumerate(titles):
        tid = "tt-" + t.get("id", str(i + 1))
        big = t.get("type", "standard") == "big"
        px = t.get("px") or (BIG_PX if big else STD_PX)
        lines, warn = wrap(t, px)
        width = max([em(ln) * px for ln in lines[:-1]] + [em(lines[-1]) * px + ((em(" ") + EMOJI_ADV * len(emojis(t))) * px if emojis(t) else 0)])
        # the drawn letters: capitals fill about 0.7 of the line height
        out[tid] = {"px": px, "lines": lines, "warn": warn, "box": (540 - width / 2, TOP + 0.18 * px, width, (1.08 * len(lines) - 0.36) * px)}
    return out


def when(titles, cut_list, tmap=None, total=None):
    """{id: (start, end)} in reel seconds."""
    if total is None:
        try:
            with open(timeline_map.MAP, encoding="utf8") as fh:
                total = max(s["end"] for s in json.load(fh)["shots"])
        except (OSError, KeyError, ValueError):
            total = 1e9
    starts, out = sorted(timeline_map.resolve(t["start"], tmap) for t in titles), {}
    for i, t in enumerate(titles):
        st = timeline_map.resolve(t["start"], tmap)
        if "end" in t:
            en = timeline_map.resolve(t["end"], tmap)
        elif t.get("type", "standard") == "big":
            en = next((c for c in cut_list if st + CUT_MIN < c <= st + DUR), timeline_map.snap(st + DUR))
        else:
            ends = [st + STD_DUR, total] + [c for c in cut_list if c > st + CUT_MIN] + [s for s in starts if s > st]
            en = timeline_map.snap(min(ends))
        out["tt-" + t.get("id", str(i + 1))] = st, en
    return out


def on_face(t, look, st, en, shots, clips):
    """None, or a way out, for a title that covers a face. "face_ok": true accepts it."""
    if t.get("face_ok") or not faces.covers(look["box"], st, en, shots, clips, EYES):
        return None
    ways, (x, y, w, h) = [], look["box"]
    zoomed = [s["id"] for s in shots if s.get("crop") and s["start"] < en and s["end"] > st]
    if zoomed and not faces.covers(look["box"], st, en, [{**s, "crop": None} for s in shots], clips, EYES):
        ways.append(f"leave shot {', '.join(zoomed)} wide (\"face_zoom\" skip)")
    if len(look["lines"]) > 1 and not faces.covers((x, y, w, 0.72 * look["px"]), st, en, shots, clips, EYES):
        ways.append("shorten it to one line")
    return " or ".join(ways) or "show it on another shot or shorten it"


def main(src, dst=None, index=None, dry=False):
    data = json.load(open(src, encoding="utf8"))
    titles = data["titles"]
    layout = measure(titles)
    for i, t in enumerate(titles):
        tid = "tt-" + t.get("id", str(i + 1))
        big = t.get("type", "standard") == "big"
        px, lines, warn = (layout[tid][k] for k in ("px", "lines", "warn"))
        print(f"  {tid}: {'big' if big else 'standard'} {px}px  {' / '.join(lines)}")
        for w in warn:
            print(f"! title {tid}: {w}")
        if len(emojis(t)) > MAX_EMOJI:
            print(f"! title {tid}: {len(emojis(t))} emoji (max {MAX_EMOJI})")
    if dry:
        return

    blocks, js, sfx = [], [], []
    cut_list = cuts()
    times, film = when(titles, cut_list), faces.footage()
    for i, t in enumerate(titles):
        tid = "tt-" + t.get("id", str(i + 1))
        px, lines = layout[tid]["px"], layout[tid]["lines"]
        lines = [esc(ln) for ln in lines]
        if emojis(t):
            lines[-1] += " " + "".join(f'<img class="em" src="assets/pictures/emoji-{c}.svg" alt="" />' for c in emojis(t))
        inner = "<br />".join(f'<span class="ln">{ln}</span>' for ln in lines)
        st, en = times[tid]
        big = t.get("type", "standard") == "big"
        shortest, longest = (DUR_MIN, DUR_MAX) if big else (STD_MIN, STD_MAX)
        crossed = [c for c in cut_list if st + 0.02 < c < en - 0.02]
        if crossed:
            print(f"! title {tid}: runs across the cut at {crossed[0]:.2f} s - end it there or move the cut")
        if not shortest <= round(en - st, 2) <= longest:
            print(f"! title {tid}: on screen {en - st:.2f} s (rule {shortest}-{longest} s)"
                  + ("" if big else " - move the cut or the title so the shot holds it for 3 s"))
        problem = film and on_face(t, layout[tid], st, en, *film)
        if problem:
            print(f"! title {tid}: covers a face at {st:.2f} s - {problem}")
        blocks.append(
            f'    <div id="{tid}" class="tt clip" data-start="{st}" data-duration="{round(en - st, 4)}">'
            f'<div id="{tid}-in" class="tt-in" data-layout-allow-safe-zone style="font-size: {px}px">{inner}</div></div>')
        js.append(f'    tl.fromTo("#{tid}-in", {{ scale: 0, opacity: 0 }}, {{ scale: 1, opacity: 1, duration: 0.2, ease: "back.out(2.2)" }}, {st});')
        if t.get("sfx") and not sfx_level.missing(t["sfx"]):
            vol = t["sfx_volume"] if "sfx_volume" in t else sfx_level.volume(
                t["sfx"], 0, min(1.0, media_len(t["sfx"])), t.get("sfx_trim_db", 0))
            sfx.append((f"sfx-{tid}", t["sfx"], st, vol))

    html = f"""<template>
  <style>
    @font-face {{ font-family: "Montserrat Black HF"; src: url("assets/fonts/Montserrat-Black.ttf") format("truetype"); font-weight: 900; }}
    #root {{ position: absolute; inset: 0; pointer-events: none; }}
    .tt {{ position: absolute; left: 0; top: {TOP}px; width: 1080px; height: 400px; overflow: visible; }}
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
    guard.check("titles", "title sounds")
    os.makedirs(os.path.dirname(dst) or ".", exist_ok=True)
    open(dst, "w", encoding="utf8").write(html)
    print(f"{len(titles)} titles -> {dst}")
    if index:
        write_sfx(index, "titles", sfx)
    guard.record("titles", *["title sounds"] * bool(index))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")   # Polish words readable in any console
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    main(*args[:3], dry="--dry-run" in sys.argv)
