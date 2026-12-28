"""Build compositions/captions.html in the brand caption style (see frame.md).

Input JSON (reel timeline seconds), groups already chosen by meaning (max 3 words):
{
  "groups": [[["word", 0.10, 0.58], ["word", 0.58, 0.86], ["word", 0.86, 1.54]], ...],
  "no_caption": [[start, end]]          # optional, e.g. a freeze frame
}
Groups wider than 696 px (Montserrat Bold 64 + box padding) are split into fewer words,
so captions always stay centred and clear of the TikTok icon rail.
A word longer than 0.7 s is reported with "!" (usually a stretched Whisper timing).

Usage (from the HyperFrames project root):
  python -I tools/build_captions.py words.json compositions/captions.html [--force]
"""
import json
import os
import sys

from PIL import ImageFont

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import guard  # noqa: E402

FONT = "assets/fonts/Montserrat-Bold.ttf"
SIZE = 64
MAXW = 696           # caption band 192..888, centred on x=540
PAD = 32             # .w padding 14+14 + margin 2+2
TAIL = 0.35          # hold after last word
LONG_WORD = 0.7      # longer words are usually a Whisper timing error
SH = "0 3px 12px rgba(0,0,0,0.55), 0 1px 3px rgba(0,0,0,0.45)"


def main(src, dst):
    guard.check("captions")
    data = json.load(open(src, encoding="utf8"))
    font = ImageFont.truetype(FONT, SIZE)
    width = lambda ws: sum(font.getlength(w[0]) + PAD for w in ws)

    for g in data["groups"]:
        for w in g:
            if w[2] - w[1] > LONG_WORD:
                print(f"! word '{w[0]}' at {w[1]:.2f} s lasts {w[2] - w[1]:.2f} s - check it against the speech "
                      f"(Whisper may have stretched it; fix with \"words\" in the segment of timeline.json)")
    groups = []
    for g in data["groups"]:
        cur = []
        for w in g:
            if cur and width(cur + [w]) > MAXW:
                groups.append(cur)
                cur = []
            cur.append(w)
        groups.append(cur)

    blocks, js = [], []
    for gi, g in enumerate(groups):
        st = round(g[0][1], 2)
        nxt = groups[gi + 1][0][1] if gi + 1 < len(groups) else 1e9
        end = min(nxt, g[-1][2] + TAIL)
        for a, _b in data.get("no_caption", []):
            if st < a < end:
                end = a
        words = "".join(
            f'<span id="cw{gi}-{wi}" class="w"><span class="bx"></span><span class="t">{w[0]}</span></span>'
            for wi, w in enumerate(g)
        )
        blocks.append(
            f'    <div id="cg{gi}" class="cg clip" data-start="{st}" data-duration="{round(end - st, 2)}" '
            f'data-layout-allow-safe-zone><div class="row" id="cr{gi}">{words}</div></div>'
        )
        js.append(f'    pop("#cr{gi}", {st});')
        for wi, w in enumerate(g):
            we = g[wi + 1][1] if wi + 1 < len(g) else min(w[2] + 0.2, end - 0.01)
            js.append(f'    on("#cw{gi}-{wi}", {w[1]:.2f}, {we:.2f});')

    html = f"""<template>
  <style>
    @font-face {{ font-family: "Montserrat Bold HF"; src: url("assets/fonts/Montserrat-Bold.ttf") format("truetype"); font-weight: 700; }}
    #root {{ position: absolute; inset: 0; pointer-events: none; }}
    /* centred on x=540; groups max 696 px (192-888) */
    .cg {{ position: absolute; left: 192px; top: 1100px; width: 696px; height: 170px; overflow: visible; }}
    .row {{
      position: absolute; left: 0; width: 696px; top: 81px;
      text-align: center; overflow: visible; white-space: nowrap;
      font-family: "Montserrat Bold HF", "Montserrat", sans-serif; font-weight: 700; font-size: 64px; line-height: 1.15; color: #fff;
    }}
    .w {{ position: relative; display: inline-block; padding: 4px 14px 14px; margin: 0 2px; }}
    .w .bx {{ position: absolute; inset: 0; background: var(--color-caption-box, #ffef00); border-radius: 8px; opacity: 0; }}
    .w .t {{ position: relative; -webkit-text-stroke: 6px #000000; paint-order: stroke fill; text-shadow: {SH}; }}
  </style>
  <div id="root" data-composition-id="captions" data-width="1080" data-height="1920" data-layout-allow-overflow>
{chr(10).join(blocks)}
  </div>
  <script>
    const tl = gsap.timeline({{ paused: true }});
    const SH = "{SH}";
    function pop(sel, t) {{
      tl.fromTo(sel, {{ opacity: 0, scale: 0.88, yPercent: -50 }}, {{ opacity: 1, scale: 1, yPercent: -50, duration: 0.1, ease: "back.out(2)" }}, t);
    }}
    function on(sel, a, b) {{
      tl.fromTo(sel + " .bx", {{ opacity: 0 }}, {{ opacity: 1, duration: 0.01 }}, a);
      tl.fromTo(sel + " .t", {{ color: "#ffffff", textShadow: SH, webkitTextStrokeWidth: "6px" }}, {{ color: "#111111", textShadow: "0 0px 0px rgba(0,0,0,0)", webkitTextStrokeWidth: "0px", duration: 0.01 }}, a);
      tl.to(sel + " .bx", {{ opacity: 0, duration: 0.01 }}, b);
      tl.to(sel + " .t", {{ color: "#ffffff", textShadow: SH, webkitTextStrokeWidth: "6px", duration: 0.01 }}, b);
    }}
{chr(10).join(js)}
    window.__timelines["captions"] = tl;
  </script>
</template>
"""
    os.makedirs(os.path.dirname(dst) or ".", exist_ok=True)
    open(dst, "w", encoding="utf8").write(html)
    guard.record("captions")
    print(f"{len(groups)} groups ->", " | ".join(" ".join(w[0] for w in g) for g in groups))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")   # Polish words readable in any console
    main(*[a for a in sys.argv[1:] if not a.startswith("--")][:2])
