"""Pre-render an eased speed ramp ("whip" / fast-forward) with natural motion blur.

Only when the prompt asks for a speed-up (CLAUDE.md › Technical). Each output frame averages every
source frame inside its time slice, so the fast middle smears like a real whip and the slow ends stay
sharp. Decoded in 16 bit (keeps 10-bit sources clean), encoded with the proxy settings from
build_timeline.py. Best from a high-fps original (60 fps or more).

Timing (output seconds):
  0 .. ramp_at                    normal speed from source second --src
  ramp_at .. ramp_at + ramp_len   easeInOutCubic acceleration that skips --extra seconds of source
  then                            normal speed until --dur
The source lands at  src + dur + extra.  Peak speed = 1 + 1.5 * extra / ramp_len.

Output: assets/video/<name>.mp4 (30 fps, 1080x1920). Use it as an ordinary clip in timeline.json
("clips": {"0478ramp": "assets/video/0478ramp.mp4"}, "in": 0). Put a whoosh on the fastest moment
(ramp_at + ramp_len/2, volume from sfx_level.py) - it is a pop-in sound like any other.

Usage (from the HyperFrames project root):
  python -I tools/make_ramp.py SRC assets/video/NAME.mp4 --src 2.0 --dur 2.4 --ramp-at 1.3 --ramp-len 0.9 --extra 6.8
"""
import argparse
import os
import subprocess
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import faces  # noqa: E402
from build_timeline import FPS, PROXY_SCALE, PROXY_X264  # noqa: E402

W, H = 1080, 1920


def ease(u):
    u = min(max(u, 0.0), 1.0)
    return 4 * u ** 3 if u < 0.5 else 1 - (-2 * u + 2) ** 3 / 2


def source_fps(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=r_frame_rate",
                          "-of", "csv=p=0", path], capture_output=True, text=True).stdout.strip()
    num, den = (out.split("/") + ["1"])[:2]
    return max(FPS, round(float(num) / float(den)))


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("src_file")
    ap.add_argument("dst")
    ap.add_argument("--src", type=float, required=True, help="source second where the output starts")
    ap.add_argument("--dur", type=float, required=True, help="output length in seconds")
    ap.add_argument("--ramp-at", type=float, required=True, help="output second where the ramp starts")
    ap.add_argument("--ramp-len", type=float, required=True, help="ramp length in output seconds")
    ap.add_argument("--extra", type=float, required=True, help="source seconds skipped by the ramp")
    ap.add_argument("--frame", type=float, help="wide clip: middle of the 9:16 part, 0-1 (default: the face); means --fit cover")
    ap.add_argument("--fit", choices=["contain", "cover"], help="a clip that is not 9:16: whole with black bars (default) or "
                    "filling the frame; the same as \"fit\" in timeline.json")
    a = ap.parse_args()

    fps_in = source_fps(a.src_file)

    def src_t(t):
        return a.src + t + a.extra * ease((t - a.ramp_at) / a.ramp_len)

    n = round(a.dur * FPS)
    edges = [src_t(k / FPS) for k in range(n + 1)]
    fit = a.fit or ("contain" if a.frame is None else "cover")
    scale = faces.crop_filter(faces.window(a.src_file, [(a.src, edges[-1])], a.frame, fit)) + PROXY_SCALE.replace(":sws_dither=ed", "")      # dither happens on the 16->8 bit encode below
    dec = subprocess.Popen(["ffmpeg", "-v", "error", "-ss", str(a.src), "-t", str(edges[-1] + 0.05 - a.src),
                            "-i", a.src_file, "-map", "0:v:0", "-vf", f"{scale},fps={fps_in}",
                            "-f", "rawvideo", "-pix_fmt", "rgb48le", "-"], stdout=subprocess.PIPE)
    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb48le",
                            "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                            "-vf", "scale=sws_dither=ed:sws_flags=accurate_rnd+full_chroma_int", *PROXY_X264, a.dst],
                           stdin=subprocess.PIPE)
    size = W * H * 3 * 2
    acc, cnt, last, k, j = np.zeros((H, W, 3), np.float64), 0, None, 0, 0

    def emit():
        nonlocal acc, cnt, last, k
        out = acc / cnt if cnt else last
        enc.stdin.write(np.round(out).astype("<u2").tobytes())
        last, k, cnt = out, k + 1, 0
        acc = np.zeros_like(acc)

    while k < n:
        buf = dec.stdout.read(size)
        if len(buf) < size:
            break
        t = a.src + j / fps_in
        j += 1
        f = np.frombuffer(buf, "<u2").reshape(H, W, 3).astype(np.float64)
        while k < n and t >= edges[k + 1]:
            emit()
        if k < n and t >= edges[k]:
            acc += f
            cnt += 1
        if cnt == 0:
            last = f
    if last is None:
        sys.exit(f"no frames decoded from {a.src_file} at {a.src} s")
    while k < n:
        emit()
    enc.stdin.close()
    enc.wait()
    dec.kill()
    print(f"{a.dst}: {n} frames, source {a.src}-{edges[-1]:.2f} s ({fps_in} fps in), "
          f"peak speed {1 + 1.5 * a.extra / a.ramp_len:.1f}x, whoosh at {a.ramp_at + a.ramp_len / 2:.2f} s")


if __name__ == "__main__":
    main()
