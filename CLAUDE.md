# Reels — working rules

This file applies to every reel in this folder and its subfolders.
The kit sits next to this file: `frame.md`, `assets/fonts/`, `tools/`.

## Starting a reel

- Source material is in `references/video`, `references/audio`, `references/pictures` (the folder where the session starts). `references/` is read-only.
- Create the HyperFrames project in `reel/` next to `references/` (`npx hyperframes init reel --skip-skills`). Copy `frame.md`, `assets/fonts/` and `tools/` from the kit into it. Write `index.html` (1080×1920) according to `frame.md › layers`.
- Everything processed or downloaded goes into `reel/assets/<type>/`, flat, with no subdirectories. Nothing loose in `assets/`:

  | Directory | What |
  |---|---|
  | `assets/video/` | proxies, slow-mo pre-renders |
  | `assets/audio/` | normalised speech, voice-over, music, SFX (trimmed, reversed) |
  | `assets/pictures/` | stickers, emoji, icons, SVGs, freeze frames |
  | `assets/fonts/` | from the kit |
- Brand = `frame.md` (fixed atoms). Content, hook, titles, stickers, music and SFX = the reel's prompt.
- Whatever the prompt does not specify: propose it in the storyboard, don't guess in the render.

## Workflow

1. Take inventory of the material (`ffprobe`), Whisper transcription with word timings, preview frames.
2. **Storyboard as a table** (time · exact words · what's on screen · title · sticker + preset · SFX) + differences from the prompt. **No render until approved.**
3. Build: proxy → cuts in `index.html` → `tools/` (below) → `check` (0 errors) → snapshots of changed spots → preview in Studio.
4. Disputed points: report them with numbers, don't change anything without a decision.
5. Render after approval. Then measure shot lengths and mix loudness.

## Tools (from the `reel/` directory)

| Step | Command |
|---|---|
| Captions | `python -I tools/build_captions.py words.json compositions/captions.html` |
| Title emoji | `python -I tools/fetch_emoji.py 1f347 🇬🇪` → `assets/pictures/emoji-<code>.svg` |
| Titles | `python -I tools/build_titles.py titles.json compositions/titles.html index.html` |
| Sticker from PNG | `python -I tools/make_sticker.py references/pictures/x.png assets/pictures/x.png` (round: `--circle`) |
| Stickers | `python -I tools/build_stickers.py stickers.json compositions/stickers.html index.html` |

JSON formats are in the tools' docstrings. Don't write titles, stickers or captions by hand: a change = edit the JSON + re-run.
The tools write SFX between the `<!-- SFX:titles -->` / `<!-- SFX:stickers -->` markers in `index.html` (they add the markers themselves). Don't hand-edit what's between the markers.

## Technical

- 1080×1920 @ 30 fps. Footage proxies → `assets/video/`: `scale=1080:1920,fps=30`, libx264 crf 17, GOP 15.
- No speed-ups. Slow-mo only when the prompt asks for it: from a higher-fps original, pre-rendered with interpolation (`setpts`, `minterpolate`), not `data-playback-rate` on a 30 fps proxy.
- Zoom/shake on the `.shot` wrapper, not on `<video class="clip">`.
- Freeze-frame grabs → `assets/pictures/`: `select='gte(t\,X)'` (not `-ss` + the `fps` filter).
- Whisper timings are ±0.1–0.3 s: confirm cut boundaries against the loudness envelope.
- Check `hyperframes history` before editing, because the user may be editing in Studio in parallel.

## Editing

- A cut every 1.5–3 s, no lead-ins. Cut out breaths, “um”s, pauses, repeated content.
- Clean cuts only. Max 2 punch zooms (where the prompt indicates). Freeze frame only on request.
- Ending with no end card or fade-out: footage keeps playing under the last caption until the final frame.

## Titles

- Text, type (`standard` / `big`) and entry moment come from the prompt. `big` = hook, optionally the closing question.
- All `standard` titles share one size calculated by `build_titles.py` (widest line incl. emoji ≤ 918 px). Don't set `px` by hand unless asked.
- Entry on a word or a cut, hard exit on the nearest cut.

## Stickers

- Motion: `fly-in` (default, flies in from the side). `fly-across` (arc fly-by with rotation) only when the prompt asks for it.
- Default position: beside the face, at chin level, left or right side depending on the framing. `level: high|low` only when the prompt explicitly says “higher”/“lower”. Never over a face or a caption.
- Default shape: background removed + irregular white outline. A round one from a photo without cutting out (`make_sticker.py --circle`) only on request.
- Lands on the word it illustrates. On screen 1–1.5 s. Every sticker has a sound (`fly-in` → boing/pop, `fly-across` → swish).

## Source kit

Source kit = the folder above the reel (`CLAUDE.md`, `frame.md`, `tools/`). Copies in `reel/` are local to that reel.
With every edit that introduces a new decision (a rule, a change to caption or title style, a new sticker animation, a new or fixed tool), ask: “Should I suggest this change to the source kit?”. Change the kit only after consent, as a separate diff for approval.

## Audio

- Speech: **−12 LUFS integrated, ≤ −1 dBTP** (gain + limiter, iterative measurement).
- Music: solo (hook without speech) approx. ×0.85, under speech approx. ×0.2, 0.3 s transition (`data-automation` automation). Cut the music before the punchline if the prompt points to one.
- SFX always below the voice. Exception: the hook whoosh.

## Colour

Auto-enhance via `media-treatment`, the same on all shots and freeze frames (run `--analyze` first):
`contrast +0.1, highlights −0.15, shadows +0.1, vibrance +0.2, temperature +0.04`.

## Captions

- Transcription: fix Whisper's spelling, keep slang. Reel timeline: `t = t_clip − data-media-start + data-start`.
- Groups of max 3 words → `tools/build_captions.py` (splits groups > 696 px, always centred). No captions on a freeze frame (`no_caption`).
