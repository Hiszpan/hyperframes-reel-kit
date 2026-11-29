"""Download Twemoji SVGs to assets/pictures/emoji-<code>.svg (titles never use system emoji).

Code = lowercase hex codepoints joined by '-', without fe0f, e.g. 1f347 (grapes), 1f1ec-1f1ea (GE flag),
1f697 (car), 1f17f (P), 1f447 (pointing down). Or pass the emoji itself.
Usage: python -I tools/fetch_emoji.py 1f347 🇬🇪 ...
"""
import os
import sys
import urllib.request

URL = "https://cdn.jsdelivr.net/gh/jdecked/twemoji@15.1.0/assets/svg/{}.svg"


def code_of(arg):
    if all(c in "0123456789abcdef-" for c in arg.lower()):
        return arg.lower()
    return "-".join(f"{ord(c):x}" for c in arg if ord(c) != 0xFE0F)


def main(args):
    os.makedirs("assets/pictures", exist_ok=True)
    for a in args:
        code = code_of(a)
        dst = f"assets/pictures/emoji-{code}.svg"
        if os.path.exists(dst):
            print("have", dst)
            continue
        urllib.request.urlretrieve(URL.format(code), dst)
        print("got ", dst)


if __name__ == "__main__":
    main(sys.argv[1:])
