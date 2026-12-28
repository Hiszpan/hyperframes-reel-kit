# reel-kit

Intended setup: the contents of this folder go into your reels folder, e.g. `Reels/` (CLAUDE.md must sit in the parent folder of the reels).

| File | Who reads it | Role |
|---|---|---|
| `CLAUDE.md` | Claude Code, automatically at session start | Working rules: setup, workflow, tools, technical, editing, audio, colour, captions |
| `frame.md` | HyperFrames, automatically from the project directory | Brand: colours, typography, zones, layers and hosts, components, sticker presets |
| `NEW-REEL-PROMPT.md` | You | Prompt template, starts with `/ig-buddy`: reel content only (hook, script, stickers, cuts, music) |
| `.claude/skills/ig-buddy` | Claude | Director: concepts, hooks, script, publishing package. Copy the hidden `.claude` folder too |
| `tools/analyze.py` | Claude | Inventory of a new reel: clip list, contact sheets, speech with word times, where the music starts |
| `tools/build_timeline.py` | Claude | The cut from one JSON: proxies (horizontal clips whole with black bars, or filling the frame around the face), shots, pause removal, face zooms on jump cuts, b-roll cuts on the beat where nobody speaks, voice loudness, colour (brand grade, opt-in `"looks"`: vivid, skin-protect; raw `"grade"` override), caption timings |
| `tools/beats.py` | (library) | Beat times of a music track |
| `tools/faces.py`, `faces.ps1` | (library) | Where the faces are (detector built into Windows), and a closer framing that keeps them whole |
| `tools/timeline_map.py` | (library) | Time anchors (`"B@11.50"`) for titles and stickers |
| `tools/build_captions.py` | Claude | Captions in the brand style |
| `tools/build_titles.py` | Claude | Titles: fixed sizes, emoji, pop, `standard` 3 s / `big` 1–1.5 s on screen, lone-short-word check |
| `tools/build_stickers.py` | Claude | Stickers: pop (alone, centred) / fly-in (pairs, sides) / fly-across, default, higher/lower or under-captions position, SFX, warning when one covers a face |
| `tools/make_ramp.py` | Claude | Speed ramp (only on request): eased acceleration with motion blur, pre-rendered from the original |
| `tools/make_sticker.py` | Claude | Sticker with a white outline: cut-out (default) or round |
| `tools/fetch_emoji.py` | Claude | Twemoji SVGs into `assets/pictures/` |
| `tools/make_emoji_sticker.py` | Claude | Emoji as a sticker with the white outline |
| `tools/make_rating_card.py` | Claude | Rating card sticker (score, stars, review count) |
| `tools/build_sfx.py` | Claude | Moment SFX: automatic whoosh on scene cuts, trailer impact (hook), shock (reveal), record scratch (twist) |
| `tools/place_extras.py` | Claude | Hook zoom + whoosh, punch zooms, zoom-outs, stills, extra sounds, music (measured volume, ducked under speech) |
| `tools/tracks.py` | Claude | Finds where the main part of a music track begins; asks about one that builds up slowly |
| `tools/check_words.py` | Claude | Hears the finished voice again and reports words lost at a cut |
| `tools/guard.py` | Claude | Stops a rebuild that would overwrite your edits made in Studio, and lists them |
| `tools/build.py` | Claude | Rebuilds the whole reel in the right order, refreshes the preview and runs `check` |
| `tools/preview.py`, `preview.html` | You and Claude | Preview page before any render: the storyboard (the only detailed table, not repeated in the chat) next to a player with the rough cut, the raw clips and the newest render; open questions in yellow in the Notes column; umms and pauses that are still in the reel can be played with and without them |
| `tools/sfx_level.py` | (library) | Same loudness for every pop-in sound effect |
| `assets/audio/` | Claude | Your sound effects; names, required and optional ones in [assets/audio/README.md](assets/audio/README.md) |
| `assets/fonts/` | Claude | Montserrat Black + Bold |

**Sounds are not included.** After you download the kit, put your own into `assets/audio/` (for example from [Pixabay](https://pixabay.com/sound-effects/)): 4 are required, 13 optional, listed in [assets/audio/README.md](assets/audio/README.md).

**Preview page:** `python -I tools/preview.py`, then `python -I tools/preview.py --serve` in `reel/` and open http://localhost:8780. Rough cut = raw clips joined in seconds (no captions, titles, stickers, music or colour). Raw clip = the original file. Last render = the newest file in `renders/`, found by itself. One reel at a time.

New reel: `Reels/<reel>/references/{video,audio,pictures}` → Claude Code session in `<reel>` → paste the prompt.
Requirements: Python 3 + Pillow + numpy + openai-whisper, ffmpeg, Node. An NVIDIA card makes the transcription much faster. Face zooms also need Windows; elsewhere they are skipped with a note.
