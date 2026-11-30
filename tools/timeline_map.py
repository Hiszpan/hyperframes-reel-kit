"""Resolve time anchors against timeline_map.json (written by build_timeline.py).

Anything that takes a reel time in titles.json / stickers.json may use:
  12.5            reel seconds
  "B@11.50"       the reel moment of source time 11.50 s inside segment B (e.g. a word start from Whisper)
  "B.start"       start / end of segment B
  "B.end-1.0"     any of the above with an offset
Anchors keep titles and stickers on their words when the cuts change.
"""
import json
import re

MAP = "timeline_map.json"
_PAT = re.compile(r"^(\w+?)(?:@(\d+(?:\.\d+)?)|\.(start|end))([+-]\d+(?:\.\d+)?)?$")


def to_reel(tmap, seg, src_t):
    """Source time -> reel time; a time inside a removed pause snaps to the cut."""
    pieces = [p for p in tmap["pieces"] if p["seg"] == seg]
    for p in pieces:
        if src_t < p["in"] + (p["end"] - p["start"]):
            return max(p["start"], p["start"] + src_t - p["in"])
    return pieces[-1]["end"]


FPS = 30


def snap(t):
    """Round to the nearest frame, so an exit on a cut never shows one frame of the next shot."""
    return round(round(float(t) * FPS) / FPS, 4)


def resolve(value, tmap=None):
    """Reel seconds, snapped to a frame."""
    if isinstance(value, (int, float)):
        return snap(value)
    m = _PAT.match(str(value).strip())
    if not m:
        raise SystemExit(f"bad time anchor {value!r} (use 12.5, \"B@11.5\", \"B.start\", \"B.end-1\")")
    if tmap is None:
        with open(MAP, encoding="utf8") as fh:
            tmap = json.load(fh)
    seg, src_t, edge, off = m.groups()
    if seg not in tmap["segments"]:
        raise SystemExit(f"unknown segment {seg!r} in anchor {value!r}")
    t = to_reel(tmap, seg, float(src_t)) if src_t else tmap["segments"][seg][edge]
    return snap(t + float(off or 0))
