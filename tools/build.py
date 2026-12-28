"""Rebuild the whole reel in the right order, refresh the preview page, then run `hyperframes check`.

A step runs when its JSON exists: timeline.json (required), titles.json, stickers.json, captions
(words.json), extras.json, sfx.json. Stops before the first step when something was edited in Studio since the last build
(tools/guard.py), and at the first step that fails. Lines starting with "!" are
collected and repeated at the end.

Usage (from the HyperFrames project root):
  python -I tools/build.py [--force]        # --force overwrites edits made in Studio
"""
import os
import re
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import guard  # noqa: E402

STEPS = [("timeline.json", ["build_timeline.py", "timeline.json"]),
         ("titles.json", ["build_titles.py", "titles.json", "compositions/titles.html", "index.html"]),
         ("stickers.json", ["build_stickers.py", "stickers.json", "compositions/stickers.html", "index.html"]),
         ("words.json", ["build_captions.py", "words.json", "compositions/captions.html"]),
         ("extras.json", ["place_extras.py", "extras.json", "index.html"]),
         ("sfx.json", ["build_sfx.py", "sfx.json", "index.html"])]


def run(cmd, warnings):
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    print(p.stdout.rstrip())
    warnings += [ln for ln in p.stdout.splitlines() if ln.startswith("!")]
    if p.returncode:
        print(p.stderr.rstrip())
        sys.exit(f"FAILED: {' '.join(cmd)}")


def main(argv):
    tools = os.path.dirname(os.path.abspath(__file__))
    if not os.path.exists("timeline.json"):
        sys.exit("timeline.json not found - run from the reel project folder")
    guard.check()
    warnings = []
    for data, (script, *args) in STEPS:
        if os.path.exists(data):
            print(f"== {script}")
            extra = ["--force"] if "--force" in argv else []
            run([sys.executable, "-I", os.path.join(tools, script), *args, *extra], warnings)
    with open("package.json", encoding="utf8") as fh:
        version = re.search(r"hyperframes@([\d.]+)", fh.read())
    print("== preview.py")
    run([sys.executable, "-I", os.path.join(tools, "preview.py")], warnings)
    print("== check")
    run([shutil.which("npx"), "--yes", "hyperframes" + (f"@{version.group(1)}" if version else ""), "check"], warnings)
    if warnings:
        print("== warnings to look at\n" + "\n".join(warnings))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main(sys.argv[1:])
