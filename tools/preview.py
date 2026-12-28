"""Preview page of a reel: the storyboard table next to a player. No HyperFrames render needed.

  Rough cut    the shots and the voice of timeline.json, joined from the raw clips at 540x960 in seconds: right pace,
               b-roll, face zooms and removed pauses, but no captions, titles, stickers, music or colour
  Raw clip     the original file at the second the row uses, with its own sound, playing on past the cut
  Last render  the newest finished file in renders/, found by itself; the page notices a new one

Works from the first version of timeline.json. titles.json, stickers.json, sfx.json and extras.json are shown when
they exist. Writes only to preview/. "description" and "note" on a segment or b-roll of timeline.json fill the columns
Picture and Notes. Open questions stand first in Notes, in yellow: a face zoom that does not fit, music that builds up
slowly, a sticker or a title on a face. They disappear when the JSON files answer them.

Usage (from the HyperFrames project root):
  python -I tools/preview.py            # rebuild the page and the rough cut (after every change)
  python -I tools/preview.py --serve    # keep running: http://localhost:8780 (this computer only)
"""
import hashlib
import json
import mimetypes
import os
import re
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote, urlsplit

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build_sfx  # noqa: E402
import build_stickers  # noqa: E402
import build_timeline  # noqa: E402
import build_titles  # noqa: E402
import faces  # noqa: E402
import timeline_map  # noqa: E402
import tracks  # noqa: E402

PORT, SIZE, FPS = 8780, (540, 960), build_timeline.FPS
OUT, CACHE = "preview", "preview/cache"
ROUGH, PAGE, DATA = f"{OUT}/rough_cut.mp4", f"{OUT}/index.html", f"{OUT}/data.json"


def read(name, default):
    if not os.path.exists(name):
        return default
    with open(name, encoding="utf8") as fh:
        return json.load(fh)


# ---------------------------------------------------------------- rough cut

def picture(job):
    """One shot as a small silent file; cached, so only changed shots are made again."""
    src, start, frames, crop, part = job
    stamp = f"{os.path.abspath(src)}{os.path.getmtime(src)}" if src else "black"
    dst = f"{CACHE}/{hashlib.sha1(f'{stamp}|{start}|{frames}|{SIZE}|{crop}|{part}'.encode()).hexdigest()[:16]}.mp4"
    if not os.path.exists(dst):
        w, h = SIZE
        # same geometry as the proxies of build_timeline.py; the crop is a face zoom
        cut = "crop=iw*{2}:ih*{2}:iw*{0}:ih*{1},".format(*crop) if crop else ""
        cut = faces.crop_filter(part) + cut
        inp = ["-ss", str(start), "-i", src, "-map", "0:v:0", "-vf",
               f"fps={FPS},{cut}scale={w}:{h},setsar=1,format=yuv420p,tpad=stop=-1:stop_mode=clone"] if src else \
              ["-f", "lavfi", "-i", f"color=black:s={w}x{h}:r={FPS},format=yuv420p"]
        build_timeline.ffmpeg(*inp, "-frames:v", str(frames), "-an", "-c:v", "libx264", "-preset", "veryfast",
                              "-crf", "23", "-g", "15", "-video_track_timescale", "15360", dst + ".part.mp4")
        os.replace(dst + ".part.mp4", dst)
    return dst


def rough_cut(spec, tmap, shots, total):
    os.makedirs(CACHE, exist_ok=True)
    clips, jobs, t = spec["clips"], [], 0
    crops = {s["id"]: s["crop"] for s in tmap["shots"]}
    for sid, clip, a, b, ms in shots:
        a, b = round(a * FPS), round(b * FPS)
        if a > t:                                        # a hole without picture
            jobs.append((None, 0, a - t, None, None))
        if b > max(a, t):
            jobs.append((clips[clip], round(ms + max(0, t - a) / FPS, 4), b - max(a, t), crops[sid], tmap["frames"][clip]))
            t = b
    if round(total * FPS) > t:
        jobs.append((None, 0, round(total * FPS) - t, None, None))
    with ThreadPoolExecutor(3) as ex:
        files = list(ex.map(picture, jobs))
    inputs, chain = [], []
    gains, files_of = build_timeline.gains(spec), build_timeline.sources(spec)
    for k, p in enumerate(tmap["pieces"]):
        d = round(p["end"] - p["start"], 4)
        inputs += ["-ss", str(p["in"]), "-t", str(d), "-i", files_of[p["sound"]]] if p["sound"] else \
                  ["-f", "lavfi", "-t", str(d), "-i", "anullsrc=r=48000:cl=stereo"]
        chain.append(f"[{k + 1}:a]aresample=48000,aformat=channel_layouts=stereo,apad,atrim=0:{d},asetpts=PTS-STARTPTS,"
                     f"volume={gains[p['seg']]}dB,afade=t=in:d=0.015,afade=t=out:st={max(0, round(d - .02, 4))}:d=0.02[a{k}]")
    n = len(chain)
    graph = ";".join(chain) + ";" + "".join(f"[a{k}]" for k in range(n)) + f"concat=n={n}:v=0:a=1,loudnorm=I=-14:TP=-1.5[o]"
    with tempfile.TemporaryDirectory() as tmp:
        lst = os.path.join(tmp, "list.txt")
        with open(lst, "w", encoding="utf8") as fh:
            for f in files:
                path = os.path.abspath(f).replace(os.sep, "/").replace("'", "'\\''")
                fh.write(f"file '{path}'\n")
        build_timeline.ffmpeg("-f", "concat", "-safe", "0", "-i", lst, *inputs, "-filter_complex", graph, "-map", "0:v",
                              "-map", "[o]", "-c:v", "copy", "-c:a", "aac", "-ar", "48000", "-b:a", "160k",
                              "-movflags", "+faststart", ROUGH + ".part.mp4")
    for _ in range(20):
        try:
            os.replace(ROUGH + ".part.mp4", ROUGH)
            break
        except PermissionError:                          # the player is reading the old one
            time.sleep(.25)
    else:
        sys.exit(f"{ROUGH} is open in another program")
    keep = {os.path.basename(f) for f in files}
    for f in os.listdir(CACHE):
        if f not in keep and time.time() - os.path.getmtime(f"{CACHE}/{f}") > 86400:
            os.remove(f"{CACHE}/{f}")


# ---------------------------------------------------------------- table

def short(name):
    """sfx-cash-register.wav -> cash-register"""
    return re.sub(r"^sfx-|\.\w{3,4}$", "", name)


def questions(spec, tmap, notes, titles, stickers, extras, total):
    """[(reel second, text)] - what the user still has to decide."""
    out, start = [], {s["id"]: s["start"] for s in tmap["shots"]}
    for x in notes:
        m = re.match(r"ASK about clip .+?, shots (.+?): (.+?) when zoomed in", x)
        out += [(start[sid], f"Stays wide: {m[2]} when zoomed in. Zoom in anyway?") for sid in m[1].split(", ")] if m else []
    for x in notes:
        m = re.match(r"ASK about the shape of clip (.+?): it (.+\?)", x)
        out += [(min(s["start"] for s in tmap["shots"] if s["clip"] == m[1]), f"Clip {m[1]} {m[2]}")] if m else []
    for x in notes:
        m = re.match(r"(\w+): voice-over (\S+) is not recorded yet", x)
        out += [(tmap["segments"][m[1]]["start"], f"Voice-over {m[2]} is not recorded yet.")] if m else []
    for p in tracks.parts(extras, tmap, total):
        m = re.search(r"builds up for (\d+) s, suggest \"start_at\": ([\d.]+)", p["ask"] or "")
        if m:
            out.append((p["start"] + (tracks.XFADE / 2 if p["i"] else 0),
                        f"Music {os.path.splitext(os.path.basename(p['src']))[0]} builds up for {m[1]} s. Start it from second {m[2]}?"))
    if not faces.available():
        return out
    build_stickers.place(stickers, tmap["cuts"], tmap)
    for s in stickers:
        way = build_stickers.on_face(s, tmap["shots"], spec["clips"])
        if way:
            out.append((s["start"], f"Sticker {s.get('id', short(os.path.basename(s['src'])))} covers a face. Move it? ({way})"))
    if titles and os.path.exists(build_titles.FONT):
        looks, times = build_titles.measure(titles), build_titles.when(titles, tmap["cuts"], tmap, total)
        for t, (tid, look) in zip(titles, looks.items()):
            way = build_titles.on_face(t, look, *times[tid], tmap["shots"], spec["clips"])
            if way:
                out.append((times[tid][0], f"Title “{' '.join(t['lines'])}” covers a face. Change it? ({way})"))
    return out


def table(spec, tmap, shots, groups, notes, total):
    at = lambda v: timeline_map.resolve(v, tmap)
    titles = read("titles.json", {"titles": []})["titles"]
    stickers = read("stickers.json", {"stickers": []})["stickers"]
    sfx, extras = read("sfx.json", None), read("extras.json", {})
    hook = bool(extras) and extras.get("hook", True)
    moments = [(at(m["at"]), m["kind"], m) for m in (sfx or {}).get("moments", [])]
    sounds = [(t, k) for t, k, _ in moments]
    busy = [at(s["start"]) for s in stickers] + [at(t["start"]) for t in titles if t.get("sfx")] + \
           [at(s["at"]) for s in extras.get("sounds", [])]
    if sfx is not None:
        sounds += [(t, "whoosh") for t, _p, _n, why in build_sfx.scene_cuts(sfx, tmap, moments, busy, hook) if why is None]
    sounds += [(at(s["at"]), os.path.basename(s["src"])) for s in extras.get("sounds", [])]
    sounds += [(0.0, "hook whoosh")] if hook else []
    for s in stickers:
        own = s.get("sfx") or "pop"
        for it in own if isinstance(own, list) else [own]:
            src = it["src"] if isinstance(it, dict) else it
            when = it.get("at", "start") if isinstance(it, dict) else "start"
            sounds.append((at(s["start"]) if when == "start" else at(when), os.path.basename(src)))
    sounds += [(at(t["start"]), os.path.basename(t["sfx"])) for t in titles if t.get("sfx")]
    broll, segs = {b["id"]: b for b in spec.get("broll", [])}, {s["id"]: s for s in spec["segments"]}
    words = [w for g in groups for w in g]
    open_ = questions(spec, tmap, notes, titles, stickers, extras, total)
    crops, rows = {s["id"]: s["crop"] for s in tmap["shots"]}, []
    for n, (sid, clip, a, b, ms) in enumerate(shots, 1):
        here = lambda t: a - .001 <= t < b - .001
        seg = next(p["seg"] for p in tmap["pieces"] if p["start"] - .001 <= a < p["end"])
        owner = broll.get(sid) or segs[seg]
        rows.append({
            "n": n, "id": sid, "a": a, "b": b, "clip": clip, "in": round(ms, 2), "out": round(ms + b - a, 2),
            "broll": sid in broll, "asks": [q for t, q in open_ if here(t)],
            "picture": owner.get("description", ""), "words": " ".join(w[0] for w in words if here(w[1])),
            "title": "\n".join(" ".join(t["lines"]) for t in titles if here(at(t["start"]))),
            "sticker": "\n".join(os.path.splitext(os.path.basename(s["src"]))[0] for s in stickers if here(at(s["start"]))),
            "sfx": "\n".join(f"{short(k)} @{t:.2f}" for t, k in sorted(sounds) if here(t)),
            "note": "\n".join([owner.get("note", "")] * bool(owner.get("note"))
                              + [f"voice-over {build_timeline.voice_name(segs[seg])}"] * ("voiceover" in segs[seg])
                              + [build_timeline.closer_text(crops[sid]).strip()] * bool(crops[sid])
                              + ([build_timeline.part_text(tmap["frames"][clip])] if tmap["frames"][clip] and build_timeline.fit_of(spec, clip) else [])
                              + [x.split(" - ")[-1] for x in notes if x.startswith(f"shot {sid} ")]),
            # sounds without a word and pauses that are still in this row: [clip, from, to, kind] in source seconds
            "left": [[q["clip"], q["from"], q["to"], q["kind"]] for q in tmap["left"] if here(q["at"])]})
    return rows


def main(argv):
    if "--serve" in argv:
        return serve()
    spec = read("timeline.json", None) or sys.exit("timeline.json not found - run from the reel project folder")
    missing = [p for p in spec["clips"].values() if not os.path.exists(p)]
    if missing:
        sys.exit("clips not found: " + ", ".join(missing))
    tmap, shots, notes, _removed, total = build_timeline.plan(spec)
    rows = table(spec, tmap, shots, build_timeline.captions(spec, tmap), notes, total)
    rough_cut(spec, tmap, shots, total)
    data = {"rows": rows, "total": total, "built": time.time(), "clips": build_timeline.sources(spec)}
    with open(DATA, "w", encoding="utf8") as fh:
        json.dump(data, fh, ensure_ascii=False)
    with open(os.path.join(HERE, "preview.html"), encoding="utf8") as fh:
        page = fh.read()
    shown = json.dumps({k: v for k, v in data.items() if k != "clips"}, ensure_ascii=False).replace("</", "<\\/")
    with open(PAGE, "w", encoding="utf8") as fh:
        fh.write(page.replace("__DATA__", shown))
    print(f"{len(rows)} shots, {total:.2f} s -> {PAGE} (python -I tools/preview.py --serve, http://localhost:{PORT})")


# ---------------------------------------------------------------- server

SOURCES = ("timeline.json", "titles.json", "stickers.json", "sfx.json", "extras.json", "index.html")


def last_render(seen={}):
    """Newest complete video in renders/: {file, mtime, old} or None. A file still being written does not count."""
    if not os.path.isdir("renders"):
        return None
    files = [f for f in os.listdir("renders") if f.lower().endswith((".mp4", ".mov", ".webm"))]
    for f in sorted(files, key=lambda f: -os.path.getmtime(f"renders/{f}")):
        p = f"renders/{f}"
        m = os.path.getmtime(p)
        if (f, m) not in seen:
            if time.time() - m < 2:
                continue
            seen[(f, m)] = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", p],
                                          capture_output=True).returncode == 0
        if seen[(f, m)]:
            newest = max((os.path.getmtime(s) for s in SOURCES if os.path.exists(s)), default=0)
            return {"file": f, "mtime": m, "old": m < newest}
    return None


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        path = unquote(urlsplit(self.path).path)
        if path == "/":
            return self.send_file(PAGE)
        if path == "/rough_cut.mp4":
            return self.send_file(ROUGH)
        if path == "/state":
            body = json.dumps({"built": read(DATA, {}).get("built"), "render": last_render()}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            return self.wfile.write(body)
        if path.startswith("/clip/"):                    # only the clips named in timeline.json
            return self.send_file(read(DATA, {}).get("clips", {}).get(path[6:]))
        if re.fullmatch(r"/renders/[^/\\:]+\.(mp4|mov|webm)", path, re.I):
            return self.send_file(path[1:])
        self.send_error(404)

    def send_file(self, file):
        if not file or not os.path.isfile(file):
            return self.send_error(404)
        size = os.path.getsize(file)
        start, end = 0, size - 1
        m = re.match(r"bytes=(\d*)-(\d*)", self.headers.get("Range", ""))
        if m and (m[1] or m[2]):
            start, end = (int(m[1]), min(int(m[2] or end), end)) if m[1] else (max(size - int(m[2]), 0), end)
            if start > end:
                return self.send_error(416)
            self.send_response(206)
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        else:
            self.send_response(200)
        kind = "text/html; charset=utf-8" if file == PAGE else \
               "video/mp4" if file.lower().endswith((".mp4", ".mov", ".m4v")) else mimetypes.guess_type(file)[0]
        self.send_header("Content-Type", kind or "application/octet-stream")
        self.send_header("Content-Length", str(end - start + 1))
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Cache-Control", "no-store" if file == PAGE else "no-cache")
        self.end_headers()
        try:
            stamp = os.stat(file).st_mtime_ns
            while start <= end:                          # reopened per chunk: a paused player never locks the file
                if os.stat(file).st_mtime_ns != stamp:
                    self.close_connection = True
                    return
                with open(file, "rb") as fh:
                    fh.seek(start)
                    chunk = fh.read(min(end - start + 1, 1 << 20))
                self.wfile.write(chunk)
                start += len(chunk)
        except (ConnectionError, FileNotFoundError):
            pass                                         # the player cancels requests while seeking

    def log_message(self, *args):
        pass


class Server(ThreadingHTTPServer):
    allow_reuse_address = os.name != "nt"                # Windows would let two reels share the port in silence


def serve():
    if not os.path.exists(PAGE):
        sys.exit("first run: python -I tools/preview.py")
    try:
        server = Server(("127.0.0.1", PORT), Handler)
    except OSError:
        sys.exit(f"port {PORT} is taken: stop the preview of the other reel first")
    print(f"http://localhost:{PORT}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main(sys.argv[1:])
