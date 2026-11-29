"""Emoji stickers: Twemoji SVG -> transparent PNG -> brand white outline.

Output: assets/pictures/sticker-emoji-<code>.png (use it as "src" in stickers.json).
Codes or the emoji itself, as in fetch_emoji.py. Rasterised with headless Chrome: the one
HyperFrames downloads (npx hyperframes browser ensure), or the path in the CHROME_PATH variable.

Usage (from the HyperFrames project root):
  python -I tools/make_emoji_sticker.py 26a0 1f969 ...
"""
import glob
import os
import pathlib
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from fetch_emoji import code_of  # noqa: E402

SIZE = 680


def chrome():
    if os.environ.get("CHROME_PATH"):
        return os.environ["CHROME_PATH"]
    root = os.path.join(os.path.expanduser("~"), ".cache", "hyperframes", "chrome")
    found = []
    for name in ("chrome-headless-shell.exe", "chrome-headless-shell"):
        found += [p for p in glob.glob(os.path.join(root, "**", name), recursive=True) if os.path.isfile(p)]
    if not found:
        sys.exit("headless Chrome not found: run 'npx hyperframes browser ensure' or set CHROME_PATH")
    return sorted(found)[-1]


def main(args):
    if not args:
        sys.exit(__doc__)
    codes = [code_of(a) for a in args]
    subprocess.run([sys.executable, "-I", os.path.join(HERE, "fetch_emoji.py"), *codes], check=True)
    exe = chrome()
    with tempfile.TemporaryDirectory() as tmp:
        for c in codes:
            svg = pathlib.Path(f"assets/pictures/emoji-{c}.svg").resolve().as_uri()
            page = pathlib.Path(tmp, f"{c}.html")
            page.write_text('<html><body style="margin:0;background:transparent">'
                            f'<img src="{svg}" style="width:{SIZE}px;height:{SIZE}px;display:block"></body></html>',
                            encoding="utf8")
            raw = str(pathlib.Path(tmp, f"{c}.png"))
            subprocess.run([exe, "--headless", "--disable-gpu", "--allow-file-access-from-files",
                            "--hide-scrollbars", "--default-background-color=00000000",
                            f"--window-size={SIZE},{SIZE}", f"--screenshot={raw}", page.as_uri()],
                           check=True, capture_output=True, timeout=60)
            subprocess.run([sys.executable, "-I", os.path.join(HERE, "make_sticker.py"), raw,
                            f"assets/pictures/sticker-emoji-{c}.png"], check=True)


if __name__ == "__main__":
    main(sys.argv[1:])
