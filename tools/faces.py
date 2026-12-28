"""Where the faces are in a clip, and a closer framing that keeps them whole (library).

Detection uses the detector built into Windows (faces.ps1: nothing to install, works offline). On another system
available() is False and the tools skip everything that needs faces. Results are cached in cache/faces/.
Boxes and crops are fractions of the 1080x1920 frame: [x, y, w, h], crop = (x, y, size).
A clip of another shape (16:9 above all) is never stretched: window() says which part of it the frame shows, or how much
larger than the clip the frame is (black bars)."""
import hashlib
import json
import os
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import timeline_map  # noqa: E402

RATE = 2                                             # looks per second
SCALE, MIN_SCALE = 1.12, 1.05                        # frame.md › face-zoom
NEAR = .10                                           # a face lower than this share of the frame is a stranger
LONG_SIDE = 1280                                     # frame size for the detector
CAPTION_TOP = 1135 / 1920                            # frame.md › caption band y 1135-1227


def available():
    return sys.platform == "win32"


def size(path, seen={}):
    """(width, height) of a clip as it is played, rotation included."""
    if path not in seen:
        s = json.loads(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                                       "stream=width,height:stream_side_data=rotation", "-of", "json", path],
                                      capture_output=True, text=True, check=True).stdout)["streams"][0]
        turned = any(int(d.get("rotation", 0)) % 180 for d in s.get("side_data_list", []))
        seen[path] = (s["height"], s["width"]) if turned else (s["width"], s["height"])
    return seen[path]


def window(path, spans, centre=None, fit="cover"):
    """[x, y, w, h]: the 9:16 frame in fractions of the clip, or None when the clip is 9:16 itself.

    fit "contain": the whole clip, so the frame is larger than the clip (w or h over 1) and the rest is black.
    fit "cover": a wide clip is framed around the face seen in spans [(from, to)] of source seconds, without one around the
    middle; centre (0 left - 1 right) decides instead. A clip taller than 9:16 loses its top and bottom equally."""
    w, h = size(path)
    share = 9 * h / (16 * w)                                             # width that is shown
    if abs(share - 1) < .015:
        return None
    if fit == "contain":
        return ([round((1 - share) / 2, 4), 0, round(share, 4), 1] if share > 1 else
                [0, round((1 - 1 / share) / 2, 4), 1, round(1 / share, 4)])
    if share > 1:
        return [0, round((1 - 1 / share) / 2, 4), 1, round(1 / share, 4)]
    if centre is None:
        near = main_faces(path, spans) if available() else []
        middles = sorted(f[0] + f[2] / 2 for f in near)
        centre = middles[len(middles) // 2] if middles else .5
    return [round(min(max(centre - share / 2, 0), 1 - share), 4), 0, round(share, 4), 1]


def bars(part):
    """Where the black bars are: "above and below", "left and right", or "" when the clip fills the frame."""
    return "" if not part or max(part[2:]) <= 1 else "above and below" if part[3] > 1 else "left and right"


def main_faces(path, spans, part=None):
    """The largest face of every look inside spans, if somebody is near the camera."""
    found = rows(path, part)
    looks = [r for a, b in spans for r in found[int(a * RATE):int(b * RATE) + 2]]
    return [f for f in (max(r, key=lambda f: f[3], default=None) for r in looks) if f and f[3] >= NEAR]


def leaves(path, a, b, part):
    """True if the face is cut by the edge of the window for a third of source seconds a..b or more."""
    if bars(part):
        return False
    near = main_faces(path, [(a, b)])
    out = [f for f in near if f[0] + .1 * f[2] < part[0] or f[0] + .9 * f[2] > part[0] + part[2]]
    return len(out) * 3 >= max(1, len(near)) and bool(out)


def crop_filter(part):
    """ffmpeg filter (with its comma) that keeps only the window, or adds the black bars."""
    if bars(part):
        return "pad=iw*{2}:ih*{3}:-iw*({0}):-ih*({1}):black,".format(*part)
    return "crop=iw*{2}:ih*{3}:iw*{0}:ih*{1},".format(*part) if part else ""


def rows(path, part=None):
    """Face boxes for every look at a clip: rows(path)[int(t * RATE)] = [[x, y, w, h], ...]; with a window: inside it."""
    if part:
        x0, y0, pw, ph = part
        return [[[(x - x0) / pw, (y - y0) / ph, w / pw, h / ph] for x, y, w, h in r if x0 < x + w / 2 < x0 + pw]
                for r in rows(path)]
    w, h = size(path)
    W, H = (2 * round(v * LONG_SIDE / max(w, h) / 2) for v in (w, h))
    stamp = f"{os.path.abspath(path)}|{os.path.getmtime(path)}|{RATE}" + ("" if (W, H) == (720, 1280) else f"|{W}x{H}")
    out = f"cache/faces/{hashlib.sha1(stamp.encode()).hexdigest()[:16]}.json"
    if not os.path.exists(out):
        os.makedirs(os.path.dirname(out), exist_ok=True)
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run(["ffmpeg", "-v", "error", "-hwaccel", "auto", "-i", path, "-map", "0:v:0", "-vf",
                            f"fps={RATE},scale={W}:{H}", "-q:v", "3", f"{tmp}/%05d.jpg"], check=True)
            ps1 = os.path.join(os.path.dirname(os.path.abspath(__file__)), "faces.ps1")
            p = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", ps1, "-Folder", tmp],
                               capture_output=True, text=True)
            if p.returncode or p.stderr:
                sys.exit("face detection failed: " + p.stderr[:800])
        found = [[[int(v) / k for v, k in zip(b.split(","), (W, H, W, H))] for b in line.split(";")[1:]]
                 for line in p.stdout.split()]
        with open(out, "w", encoding="utf8") as fh:
            json.dump(found, fh)
    with open(out, encoding="utf8") as fh:
        return json.load(fh)


def closer(path, t0, t1, force=False, part=None):
    """(crop, problem) for source seconds t0..t1. crop None + problem None = no face to zoom on.

    The whole head (hair, cap, beard) of everyone near the camera stays in the picture and no face slides under the
    captions; if that is impossible crop is None and problem says why. force: zoom on the faces anyway.
    A clip shown whole, with black bars, is zoomed only by force."""
    if bars(part) and not force:
        return None, None
    looks = rows(path, part)[int(t0 * RATE):int(t1 * RATE) + 2]
    seen = [[f for f in r if f[3] >= NEAR] for r in looks]
    near = [f for r in seen for f in r]
    if not looks or sum(map(bool, seen)) < .7 * len(looks):
        return None, None
    x0, x1 = max(0, min(f[0] - .15 * f[2] for f in near)), min(1, max(f[0] + 1.15 * f[2] for f in near))
    y0, y1 = max(0, min(f[1] - .3 * f[3] for f in near)), min(1, max(f[1] + 1.35 * f[3] for f in near))
    size = max(1 / SCALE, x1 - x0, y1 - y0)
    problem = None
    if size > 1 / MIN_SCALE:
        problem = "the face does not fit whole"
        size = 1 / SCALE

    def put(lo, hi, mid):                                                # keep lo..hi inside, else centre on it
        if hi - lo > size:
            return min(max(mid - size / 2, 0), 1 - size)
        return min(max(mid - size / 2, hi - size, 0), lo, 1 - size)
    x, y = put(x0, x1, (x0 + x1) / 2), put(y0, y1, (y0 + y1) / 2)
    chin = max(f[1] + f[3] for f in near)
    if chin <= CAPTION_TOP and (chin - y) / size > CAPTION_TOP:           # lift the picture until the chin is clear
        y = chin - CAPTION_TOP * size
        if y > min(y0, 1 - size) + 1e-6:
            problem = problem or "the face would slide under the captions"
            y = min(y, 1 - size)
    if problem and not force:
        return None, problem
    return (round(x, 4), round(y, 4), round(size, 4)), None


def covers(box, t0, t1, shots, clips, forehead=.1):
    """True if box (x, y, w, h in px) lies on a face for at least half of reel seconds t0..t1; a brush is fine.

    forehead: how far above the detector's box (eyebrows) the face starts, in face heights; negative = lower, at the eyes.

    shots: timeline_map.json > shots (with their face zoom), clips: timeline.json > clips."""
    bx0, by0, bx1, by1 = box[0] / 1080, box[1] / 1920, (box[0] + box[2]) / 1080, (box[1] + box[3]) / 1920
    looks = max(2, round((t1 - t0) * 4))
    hits = 0
    for k in range(looks):
        t = t0 + (k + .5) * (t1 - t0) / looks
        s = next((s for s in shots if s["start"] <= t < s["end"]), None)
        if s is None:
            continue
        found = rows(clips[s["clip"]], s.get("window"))
        i = round((s["in"] + t - s["start"]) * RATE)
        cx, cy, size = s.get("crop") or (0, 0, 1)
        for x, y, w, h in found[min(i, len(found) - 1)] if found else []:
            x, y, w, h = (x - cx) / size, (y - cy) / size, w / size, h / size
            # the detector's box ends at the eyebrows: 0.1 more for the forehead; 0.1 at the other edges may be touched
            if h > .08 and x + .1 * w < bx1 and x + .9 * w > bx0 and y - forehead * h < by1 and y + .9 * h > by0:
                hits += 1
                break
    return hits >= looks / 2


def footage():
    """(shots, clips) of the reel for the face check, or None when it cannot be made."""
    try:
        with open(timeline_map.MAP, encoding="utf8") as fh:
            shots = json.load(fh)["shots"]
        with open("timeline.json", encoding="utf8") as fh:
            clips = json.load(fh)["clips"]
    except (OSError, KeyError, ValueError):
        return None
    return (shots, clips) if available() and all("in" in s for s in shots) else None
