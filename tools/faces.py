"""Where the faces are in a clip, and a closer framing that keeps them whole (library).

Detection uses the detector built into Windows (faces.ps1: nothing to install, works offline). On another system
available() is False and the tools skip everything that needs faces. Results are cached in cache/faces/.
Boxes and crops are fractions of the 1080x1920 frame: [x, y, w, h], crop = (x, y, size)."""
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
W, H = 720, 1280
CAPTION_TOP = 1135 / 1920                            # frame.md › caption band y 1135-1227


def available():
    return sys.platform == "win32"


def rows(path):
    """Face boxes for every look at a clip: rows(path)[int(t * RATE)] = [[x, y, w, h], ...]."""
    stamp = f"{os.path.abspath(path)}|{os.path.getmtime(path)}|{RATE}"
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


def closer(path, t0, t1, force=False):
    """(crop, problem) for source seconds t0..t1. crop None + problem None = no face to zoom on.

    The whole head (hair, cap, beard) of everyone near the camera stays in the picture and no face slides under the
    captions; if that is impossible crop is None and problem says why. force: zoom on the faces anyway."""
    part = rows(path)[int(t0 * RATE):int(t1 * RATE) + 2]
    seen = [[f for f in r if f[3] >= NEAR] for r in part]
    near = [f for r in seen for f in r]
    if not part or sum(map(bool, seen)) < .7 * len(part):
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
        found = rows(clips[s["clip"]])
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
