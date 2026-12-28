"""First step of a new reel: read everything in ../references and write the inventory.

Writes, relative to the HyperFrames project root:
  analysis/clips.json            name, path, length, size, frame rate, date of every clip
  analysis/sheets/<clip>.jpg     contact sheet: a picture about every 2 s, with its second
  transcripts/<clip>.json        speech with word times (Whisper format, for "transcripts" in timeline.json),
                                 also of every recorded voice-over references/audio/vo-*.wav
and prints a table of clips and where each music track starts. Finished parts are skipped, so run it again after
adding a clip. A clip is called by the last four digits of its file name (DJI_..._0571_D.MP4 -> 0571), otherwise by the
whole name.

Usage (from the HyperFrames project root):
  python -I tools/analyze.py [--language pl]           # language of the speech; default: detected per clip
  python -I tools/analyze.py --words 0571 [--model medium]     # hear a clip again; result in transcripts/0571.medium.json
"""
import argparse
import glob
import json
import os
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import faces  # noqa: E402
import tracks  # noqa: E402

MODEL = "large-v3-turbo"
EVERY, MOST = 2.0, 24                      # a picture every 2 s, at most 24 on a sheet
TILE = 320                                 # longer side of one picture
VIDEO, AUDIO = (".mp4", ".mov", ".m4v"), (".mp3", ".wav", ".m4a", ".flac", ".ogg")
SHORT = 40                                 # shorter audio is an effect, not music
# what Whisper "hears" in clips without speech
GHOSTS = {"dziękuję za oglądanie", "dziękuje za oglądanie", "dziękuję za uwagę",
          "napisy stworzone przez społeczność amara.org", "thanks for watching", "thank you"}


def names(files, known):
    """{path: clip name}; a name given earlier stays, a doubled short name becomes the whole file name."""
    out = {f: known[f] for f in files if f in known}
    for f in files:
        if f in out:
            continue
        stem = os.path.splitext(os.path.basename(f))[0]
        m = re.search(r"(\d{4})(?:_D)?$", stem)
        full = re.sub(r"\W+", "_", stem)
        out[f] = m[1] if m and m[1] not in out.values() else full
        if list(out.values()).count(out[f]) > 1:
            sys.exit(f"two clips would be called {out[f]}: rename a copy of one of them")
    return out


def probe(path, name):
    d = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration:format_tags=creation_time:"
                                   "stream=codec_type,avg_frame_rate", "-of", "json", path],
                                  capture_output=True, text=True, encoding="utf-8", check=True).stdout)
    video = next(s for s in d["streams"] if s["codec_type"] == "video")
    n, k = map(int, video["avg_frame_rate"].split("/"))
    return {"clip": name, "path": path, "seconds": round(float(d["format"]["duration"]), 1), "size": list(faces.size(path)),
            "fps": round(n / k, 2) if k else None, "audio": any(s["codec_type"] == "audio" for s in d["streams"]),
            "date": d["format"].get("tags", {}).get("creation_time", "")[:16].replace("T", " ")}


def sheet(c):
    """Contact sheet with the second of every picture."""
    out = f"analysis/sheets/{c['clip']}.jpg"
    if os.path.exists(out):
        return
    from PIL import Image, ImageDraw
    w, h = (max(2, round(v * TILE / max(c["size"]) / 2) * 2) for v in c["size"])
    n = min(MOST, max(4, round(c["seconds"] / EVERY)))
    cols = min(n, 8 if h > w else 5)
    img = Image.new("RGB", (cols * w, -(-n // cols) * h + 22), "black")
    draw = ImageDraw.Draw(img)
    draw.text((6, 5), f"{c['clip']}   {c['seconds']} s   {c['size'][0]}x{c['size'][1]}", fill="yellow")
    for k in range(n):
        t = (k + .5) * c["seconds"] / n
        raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t:.2f}", "-i", c["path"], "-map", "0:v:0", "-frames:v", "1",
                              "-vf", f"scale={w}:{h}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True).stdout
        if len(raw) == w * h * 3:
            x, y = k % cols * w, k // cols * h + 22
            img.paste(Image.frombytes("RGB", (w, h), raw), (x, y))
            draw.rectangle([x, y, x + 40, y + 14], fill="black")
            draw.text((x + 3, y + 1), f"{t:.1f}s", fill="yellow")
    img.save(out, quality=82)


def hear(jobs, language, model=MODEL):
    """Transcribe [(audio or video, transcript to write)] with word times."""
    if not jobs:
        return
    import torch
    import whisper
    m = whisper.load_model(model, device="cuda" if torch.cuda.is_available() else "cpu")
    for path, out in jobs:
        r = m.transcribe(path, language=language, condition_on_previous_text=False, word_timestamps=True)
        segments = [s for s in r["segments"] if s["no_speech_prob"] < .6]
        if " ".join(s["text"] for s in segments).lower().strip(" .!") in GHOSTS:
            segments = []
        os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
        with open(out, "w", encoding="utf8") as fh:              # after every clip, so a stop loses nothing
            json.dump({"text": " ".join(s["text"].strip() for s in segments), "segments": segments,
                       "language": r["language"]}, fh, ensure_ascii=False, indent=1, default=float)
        print(f"  heard {os.path.basename(out)}", flush=True)


def is_voice(path):
    return bool(re.match(r"vo-\w+\.\w+$", os.path.basename(path)))


def text_of(clip):
    path = f"transcripts/{clip}.json"
    if not os.path.exists(path):
        return ""
    with open(path, encoding="utf8") as fh:
        return " ".join(s["text"].strip() for s in json.load(fh)["segments"])


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--references", default="../references")
    a.add_argument("--language", help="en, pl, ...")
    a.add_argument("--words", nargs="+", default=[], metavar="CLIP", help="only hear these clips again")
    a.add_argument("--model", default=MODEL, help="Whisper model")
    a = a.parse_args()
    ref = a.references.replace(os.sep, "/").rstrip("/")
    files = sorted(f.replace(os.sep, "/") for f in glob.glob(f"{ref}/video/*") if f.lower().endswith(VIDEO))
    if not files:
        sys.exit(f"no clips in {ref}/video")
    known = {}
    if os.path.exists("analysis/clips.json"):
        with open("analysis/clips.json", encoding="utf8") as fh:
            known = {c["path"]: c["clip"] for c in json.load(fh)}
    named = names(files, known)

    if a.words:
        paths = {n: f for f, n in named.items()}
        unknown = [w for w in a.words if w not in paths]
        if unknown:
            sys.exit(f"no clip {', '.join(unknown)}; there are: {', '.join(paths)}")
        again = [(paths[w], f"transcripts/{w}.{a.model}.json") for w in a.words]
        hear(again, a.language, a.model)
        for w, (_, out) in zip(a.words, again):
            with open(out, encoding="utf8") as fh:
                print(f"\n{w}, before: {text_of(w)}\n{w}, {a.model}: {json.load(fh)['text']}")
        return

    os.makedirs("analysis/sheets", exist_ok=True)
    with ThreadPoolExecutor(4) as ex:
        clips = sorted(ex.map(lambda f: probe(f, named[f]), files), key=lambda c: (c["date"], c["clip"]))
        with open("analysis/clips.json", "w", encoding="utf8") as fh:
            json.dump(clips, fh, ensure_ascii=False, indent=1)
        list(ex.map(sheet, clips))
    print(f"{len(clips)} clips, {sum(c['seconds'] for c in clips):.0f} s, contact sheets in analysis/sheets", flush=True)
    sounds = sorted(f.replace(os.sep, "/") for f in glob.glob(f"{ref}/audio/*") if f.lower().endswith(AUDIO))
    voices = [(f, os.path.splitext(os.path.basename(f))[0]) for f in sounds if is_voice(f)]
    jobs = [(c["path"], f"transcripts/{c['clip']}.json") for c in clips if c["audio"]]
    jobs += [(f, f"transcripts/{name}.json") for f, name in voices]
    # a voice-over recorded again under the same name is heard again
    hear([(f, out) for f, out in jobs if not os.path.exists(out) or
          is_voice(f) and os.path.getmtime(f) > os.path.getmtime(out)], a.language, a.model)

    print("\nclip | date | length | size | speech")
    for c in clips:
        wide = " wide" if c["size"][0] > c["size"][1] else ""
        print(f"{c['clip']} | {c['date']} | {c['seconds']} s | {c['size'][0]}x{c['size'][1]}{wide} {c['fps']} fps | "
              f"{text_of(c['clip']) or '-'}")
    for f, name in voices:
        print(f"{name} | voice-over | {text_of(name) or '-'}")
    print("\nmusic and sounds:")
    for f in [f for f in sounds if not is_voice(f)]:
        long = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", f],
                                    capture_output=True, text=True, check=True).stdout)
        if long < SHORT:
            print(f"  {os.path.basename(f)}: {long:.1f} s, a sound")
            continue
        first, question = tracks.start_of(f)
        print(f"  {os.path.basename(f)}: {long:.0f} s, music, plays from {first} s")
        if question:
            print("!", question)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
