"""Keeps edits made in Studio (or by hand) from being overwritten by a rebuild (library).

Every tool remembers what it wrote in built_parts.json. Before it writes again, it compares: a part that somebody has
changed since then stops the tool, with the list of changes. Move them into the JSON file named in the message, then build
again with --force. Ids that Studio adds, whitespace and the order of attributes do not count as a change.
The SHOTS and VOICE blocks have the same check in build_timeline.py.

Show the changes without building (from the HyperFrames project root):
  python -I tools/guard.py
"""
import difflib
import json
import os
import re
import sys
from html.parser import HTMLParser

STATE = "built_parts.json"
# part: (file, block in it or None for the whole file, where its content comes from)
PARTS = {
    "captions": ("compositions/captions.html", None, 'timeline.json ("fix" for a word, "words" for its times)'),
    "titles": ("compositions/titles.html", None, "titles.json"),
    "stickers": ("compositions/stickers.html", None, "stickers.json"),
    "title sounds": ("index.html", "SFX:titles", "titles.json"),
    "sticker sounds": ("index.html", "SFX:stickers", "stickers.json"),
    "stills": ("index.html", "STILLS", "extras.json"),
    "music": ("index.html", "MUSIC", "extras.json"),
    "zooms": ("index.html", "EXTRAS:zoom", "extras.json"),
    "extra sounds": ("index.html", "SFX:extras", "extras.json"),
    "moment sounds": ("index.html", "SFX:moments", "sfx.json"),
}
VOID = {"img", "br", "hr", "input", "link", "meta", "source", "track", "wbr", "col", "area", "base", "embed"}
SHOWN = 12


class Tokens(HTMLParser):
    """A page as a list of facts: "<element> <attribute> = <value>" and its text, line by line."""

    def __init__(self):
        super().__init__()
        self.out, self.names = [], []

    def name(self):
        return next((n for n in reversed(self.names) if "#" in n), self.names[-1] if self.names else "page")

    def handle_starttag(self, tag, attrs):
        attrs = {k: " ".join((v or "").split()) for k, v in attrs if k != "data-hf-id"}
        self.names.append(f"{tag}#{attrs['id']}" if attrs.get("id") else tag)
        self.out.append(f"{self.name()} <{tag}>")
        self.out += [f"{self.name()} {k} = {v}" for k, v in sorted(attrs.items()) if k != "id"]
        if tag in VOID:
            self.names.pop()

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID:
            self.names.pop()

    def handle_endtag(self, tag):
        for i in range(len(self.names) - 1, -1, -1):
            if self.names[i].split("#")[0] == tag:
                del self.names[i:]
                break

    def handle_data(self, data):
        self.out += [f"{self.name()}: {' '.join(line.split())}" for line in data.splitlines() if line.strip()]


def now(part):
    """What a part looks like at the moment, or None when its file is not there."""
    file, tag, _ = PARTS[part]
    if not os.path.exists(file):
        return None
    with open(file, encoding="utf8") as fh:
        text = fh.read()
    if tag == "EXTRAS:zoom":
        m = re.search(r"// EXTRAS:zoom\n(.*?)// /EXTRAS:zoom", text, flags=re.S)
        return [" ".join(line.split()) for line in m[1].splitlines() if line.strip()] if m else []
    if tag:
        m = re.search(rf"<!-- {re.escape(tag)} -->(.*?)<!-- /{re.escape(tag)} -->", text, flags=re.S)
        text = m[1] if m else ""
    p = Tokens()
    p.feed(text)
    p.close()
    return p.out


def state():
    if not os.path.exists(STATE):
        return {}
    with open(STATE, encoding="utf8") as fh:
        return json.load(fh)


def edits(parts=None):
    """{part: [(was, is)]} for every part changed since it was built."""
    built, out = state(), {}
    for part in parts or PARTS:
        is_ = now(part)
        if part not in built or is_ is None or is_ == built[part]:
            continue
        was, out[part] = built[part], []
        for op, a, b, c, d in difflib.SequenceMatcher(None, was, is_, autojunk=False).get_opcodes():
            if op != "equal":
                out[part] += [(was[a + k] if a + k < b else "", is_[c + k] if c + k < d else "") for k in range(max(b - a, d - c))]
    return out


def report(found):
    lines = []
    for part, changes in found.items():
        lines.append(f"! {part} in {PARTS[part][0]} changed after the last build (Studio?), belongs in {PARTS[part][2]}:")
        lines += [f"    was: {was or '(nothing)'}\n    is:  {is_ or '(removed)'}" for was, is_ in changes[:SHOWN]]
        lines += [f"    ... and {len(changes) - SHOWN} more"] * (len(changes) > SHOWN)
    return "\n".join(lines)


def check(*parts):
    """Stop before writing if somebody changed one of these parts (all of them without names); --force goes on."""
    found = {} if "--force" in sys.argv else edits(parts)
    if found:
        sys.stderr.reconfigure(encoding="utf-8")
        sys.exit(report(found) + "\nNothing was overwritten. Move these changes into the JSON files, then build again with --force.")


def record(*parts):
    """Remember what was just written."""
    built = state()
    built.update({p: now(p) for p in parts})
    with open(STATE, "w", encoding="utf8") as fh:
        json.dump(built, fh, ensure_ascii=False)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    print(report(edits()) or "no changes since the last build")
