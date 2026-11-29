# reel-kit

Intended setup: the contents of this folder go into your reels folder, e.g. `Reels/` (CLAUDE.md must sit in the parent folder of the reels).

| File | Who reads it | Role |
|---|---|---|
| `CLAUDE.md` | Claude Code, automatically at session start | Working rules: setup, workflow, tools, technical, editing, audio, colour, captions |
| `frame.md` | HyperFrames, automatically from the project directory | Brand: colours, typography, zones, layers and hosts, components, sticker presets |
| `NEW-REEL-PROMPT.md` | You | Prompt template: reel content only (hook, script, stickers, cuts, music) |
| `tools/build_captions.py` | Claude | Captions in the brand style |
| `tools/build_titles.py` | Claude | Titles: shared size, emoji, pop |
| `tools/build_stickers.py` | Claude | Stickers: fly-in / fly-across, default or higher/lower position, SFX |
| `tools/make_sticker.py` | Claude | Sticker with a white outline: cut-out (default) or round |
| `tools/fetch_emoji.py` | Claude | Twemoji SVGs into `assets/pictures/` |
| `assets/fonts/` | Claude | Montserrat Black + Bold |

New reel: `Reels/<reel>/references/{video,audio,pictures}` → Claude Code session in `<reel>` → paste the prompt.
Requirements: Python 3 + Pillow + numpy, ffmpeg, Node.
