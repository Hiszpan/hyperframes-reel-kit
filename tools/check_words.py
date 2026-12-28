"""Did a cut swallow a word? Hears the finished voice track again and compares it with the captions.

Run it after every build that changed the cut (from the HyperFrames project root):
  python -I tools/check_words.py [--language pl]      # default: the language of the transcripts

Reads assets/audio/voice.wav and words.json, writes nothing but cache/voice/ (the same voice is heard only once).
"!" = a word that is in the captions but was not heard, or was heard differently, right at a cut: listen to that second.
Whisper is not perfect, so a line is a place to check, not yet a mistake. Differences away from the cuts are listed
without "!": they are about spelling, not about the cut.
"""
import argparse
import difflib
import hashlib
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import analyze  # noqa: E402
import timeline_map  # noqa: E402

VOICE = "assets/audio/voice.wav"
NEAR = 0.35                                # seconds from a cut


def plain(word):
    return re.sub(r"\W", "", word).lower()


def heard(language):
    with open(VOICE, "rb") as fh:
        out = f"cache/voice/{hashlib.sha1(fh.read()).hexdigest()[:16]}.json"
    analyze.hear([(VOICE, out)] if not os.path.exists(out) else [], language)
    with open(out, encoding="utf8") as fh:
        return [w["word"].strip() for s in json.load(fh)["segments"] for w in s.get("words", [])]


def language_of(spec):
    for path in spec.get("transcripts", {}).values():
        if os.path.exists(path):
            with open(path, encoding="utf8") as fh:
                found = json.load(fh).get("language")
            if found:
                return found


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--language")
    a = a.parse_args()
    with open("words.json", encoding="utf8") as fh:
        want = [(t, s, e) for g in json.load(fh)["groups"] for text, s, e in g for t in text.split() if plain(t)]
    with open("timeline.json", encoding="utf8") as fh:
        spec = json.load(fh)
    with open(timeline_map.MAP, encoding="utf8") as fh:
        pieces = json.load(fh)["pieces"]
    edges = sorted({p[k] for p in pieces for k in ("start", "end")})
    got = [w for w in heard(a.language or language_of(spec)) if plain(w)]
    near, far = [], []
    ops = difflib.SequenceMatcher(None, [plain(w[0]) for w in want], [plain(w) for w in got], autojunk=False).get_opcodes()
    for op, i, j, k, m in ops:
        if op == "equal" or i == j:                    # an extra word is no loss
            continue
        text, said = " ".join(w[0] for w in want[i:j]), " ".join(got[k:m])
        if plain(text) == plain(said):                 # only split or joined differently
            continue
        start, end = want[i][1], want[j - 1][2]
        line = f'"{text}" at {start:.2f} s: ' + (f'heard "{said}"' if said else "not heard")
        (near if any(start - NEAR <= x <= end + NEAR for x in edges) else far).append(line)
    for line in near:
        print(f"! {line}, next to a cut - listen")
    for line in far:
        print(f"  {line}")
    print(f"{len(want)} words, {len(near)} to check at the cuts, {len(far)} other differences")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
