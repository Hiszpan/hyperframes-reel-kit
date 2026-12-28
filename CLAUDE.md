# Reels — working rules

This file applies to every reel in this folder and its subfolders.
The kit sits next to this file: `frame.md`, `assets/fonts/`, `assets/audio/`, `tools/`.
Creative process (concept, hook, script, publishing package): the `ig-buddy` skill. This file: how the reel is built.

## Starting a reel

- Source material is in `references/video`, `references/audio`, `references/pictures` (the folder where the session starts). `references/` is read-only.
- Create the HyperFrames project in `reel/` next to `references/` (`npx hyperframes init reel --skip-skills`). Copy `frame.md`, `assets/fonts/`, `assets/audio/` and `tools/` from the kit into it. Write `index.html` (1080×1920) according to `frame.md › layers`.
- In `reel/package.json` set the `render` script to `… hyperframes@<version> render -q delivery --video-frame-format png` (keep the pinned version), so `npm run render` renders without artefacts (`› Technical`).
- Everything processed or downloaded goes into `reel/assets/<type>/`, flat, with no subdirectories. Nothing loose in `assets/`:

  | Directory          | What                                                          |
  | ------------------ | ------------------------------------------------------------- |
  | `assets/video/`    | proxies, slow-mo pre-renders                                  |
  | `assets/audio/`    | normalised speech, voice-over, music, SFX (trimmed, reversed) |
  | `assets/pictures/` | stickers, emoji, icons, SVGs, freeze frames                   |
  | `assets/fonts/`    | from the kit                                                  |

  `analyze.py` writes to `analysis/` and `transcripts/`; `built_parts.json` and `cache/` belong to the tools.

- Kit sounds (silence trimmed, in `assets/audio/`): `sfx-pop-1.wav`, `sfx-pop-2.wav` (stickers), `sfx-cash-register.wav` (money), `sfx-danger.wav` (warning). Use them for new stickers unless the prompt names other files.
- Kit moment sounds (in `assets/audio/`, placed by `tools/build_sfx.py`, `› Audio`): `sfx-woosh-2.wav` (scene cut), `sfx-cinematic-trailer-impact.wav` (main reveal), `sfx-shock-woman.wav` ("wow" after a reveal), `sfx-record-scratch.wav` (contradiction, twist). `sfx-woosh.wav` is the alternative whoosh.
- Kit extra sounds (placed by `tools/place_extras.py`, `extras.json › sounds`): `sfx-free-woosh.wav` (hook), `sfx-camera-capture.wav`, `sfx-clock-ticking.wav`, `sfx-rewind.wav`, `sfx-sword-cut.wav`, `sfx-laugh.wav` (mischievous), `sfx-choir.wav` (angels), `sfx-yawn.wav`. Propose them in the storyboard where they fit.
- The kit is shared without sound files (`assets/audio/README.md`). A `!` "missing sound" from a tool: tell the user which file to download; the effect is skipped until then.
- A new sound added to the kit has the silence at its start and end cut off.
- Brand = `frame.md` (fixed atoms). Content, hook, titles, stickers, music and SFX = the reel's prompt.
- Whatever the prompt does not specify: propose it in the storyboard, don't guess in the render.

## Workflow

1. Take inventory of the material: `python -I tools/analyze.py [--language pl]` in `reel/` lists the clips, makes a contact sheet of each (a picture every 2 s) and transcribes the speech with word times. Look at every sheet and read all speech; for a moment that decides about the hook or a cut, look at more frames of it. Run it again after new clips come: only they are processed. Proofread the transcript (`› Captions`). Check that the clip the reel ends on does not stop mid-word; if it does, say so before the storyboard.
   - It also lists the music: ask about each `! ASK` line of a track the reel may use (`› Audio`).
   - Ask before editing: **hook with zoom-out and whoosh, or without?** Default: with (`frame.md › hook-zoom`).
2. **Storyboard on the preview page**, the only detailed table (time · exact words · what's on screen · title · sticker · SFX). **No render until approved.**
   - In the chat only: the link, the course of the reel in words, differences from the prompt, your proposals and the open questions. Paste the table there only when the user asks (e.g. no computer at hand).
   - Write `timeline.json` and the titles, stickers, extras and SFX files first, all of it from the prompt and your proposals, so that the table is complete. Mark your own ideas in the `"note"` of their row as a proposal, in the user's language.
   - Make the page: `python -I tools/preview.py` (works from the first `timeline.json`), then `--serve` in the background, http://localhost:8780. Give every segment and b-roll a short `"description"` (and a `"note"` where the user has to decide something). Rebuild the page after every change of a JSON file; the open page reloads itself. Open questions stand first in its Notes column, in yellow with ❓ (a face zoom that does not fit, music that builds up slowly, a sticker or a title on a face): ask them in your message too, and write the answer into the JSON, which removes them.
   - SFX column: propose the moment sounds yourself wherever the prompt names none (`› Audio › Moment SFX`): look at the preview frames and the words, list every proposed impact / shock / scratch with its reason, and the scene cuts that get a whoosh (`build_sfx.py sfx.json --dry-run`).
   - Times come from `build_timeline.py timeline.json --dry-run` (real reel times after pause removal, word times, cut pauses), title line breaks from `build_titles.py titles.json --dry-run`. No estimates.
   - Every `!` shot longer than 3 s: propose b-roll or a jump cut. Every `!` title (more than 2 lines, a word wider than 918 px): ask — shorter text, another word, or a smaller `px` for that title.
   - If a time range from the prompt cuts a sentence or thought in half, ask in the storyboard: adjust the range (give the new times and added seconds) or ignore and keep the prompt's range.
3. Build: write `timeline.json`, `titles.json`, `stickers.json`, `extras.json`, `sfx.json` → `python -I tools/build.py` (runs the tools in order, refreshes the preview page, runs `check`) → `--analyze` one shot per clip (`› Colour`) → `check` 0 errors → snapshots of changed spots → preview in Studio.
   - After every build that changed the cut: `python -I tools/check_words.py`. It hears the finished voice again and compares it with the captions. A `!` line is a word lost or clipped at a cut: listen to that second against the clip. Really clipped: protect it with `keep`, or move `in`/`out`, and build again. Only heard differently: no change, but check the spelling of the caption.
   - Lint `timeline_track_too_dense` on `compositions/captions.html` / `stickers.html` is expected (generated files, one element per caption group or sticker): don't report it.
4. Disputed points: report them with numbers, don't change anything without a decision.
5. Render after approval: `npx hyperframes render -q delivery --video-frame-format png` (or `npm run render`). Then measure shot lengths and mix loudness. The preview page offers the new file by itself under “Last render”; a render older than the current files is marked there.

## Tools (from the `reel/` directory)

| Step                                             | Command                                                                                                                                       |
| ------------------------------------------------ | --------------------------------------------------------------------------------------------------------------------------------------------- |
| Inventory: clips, contact sheets, speech, music  | `python -I tools/analyze.py --language pl` (one clip with another model: `--words 0571 --model medium`)                                        |
| Cut: proxies, shots, voice, colour, `words.json` | `python -I tools/build_timeline.py timeline.json` (storyboard: `--dry-run`)                                                                   |
| Captions                                         | `python -I tools/build_captions.py words.json compositions/captions.html`                                                                     |
| Title emoji                                      | `python -I tools/fetch_emoji.py 1f347 🇬🇪` → `assets/pictures/emoji-<code>.svg`                                                                |
| Titles                                           | `python -I tools/build_titles.py titles.json compositions/titles.html index.html` (storyboard: `titles.json --dry-run`)                       |
| Sticker from PNG                                 | `python -I tools/make_sticker.py references/pictures/x.png assets/pictures/x.png` (round: `--circle`)                                         |
| Emoji stickers                                   | `python -I tools/make_emoji_sticker.py 26a0 1f969` → `assets/pictures/sticker-emoji-<code>.png`                                               |
| Rating card                                      | `python -I tools/make_rating_card.py assets/pictures/rating-card.png --rating 5 --count "…" --source "…"` (real figures from the prompt only) |
| Stickers                                         | `python -I tools/build_stickers.py stickers.json compositions/stickers.html index.html`                                                       |
| Moment SFX (whoosh, impact, shock, scratch)      | `python -I tools/build_sfx.py sfx.json index.html` (storyboard: `--dry-run`)                                                                  |
| Where a music track really starts                | `python -I tools/tracks.py ../references/audio/x.mp3`                                                                                         |
| Hook zoom, zooms, stills, extra sounds, music    | `python -I tools/place_extras.py extras.json index.html`                                                                                      |
| All of the above in order + `check`              | `python -I tools/build.py`                                                                                                                    |
| What the user changed in Studio since the last build | `python -I tools/guard.py`                                                                                                                      |
| Did a cut swallow a word?                        | `python -I tools/check_words.py`                                                                                                              |
| Preview page: table, rough cut, raw clips, render | `python -I tools/preview.py`, then `python -I tools/preview.py --serve`                                                                         |
| Speed ramp (only on request)                     | `python -I tools/make_ramp.py references/video/x.MP4 assets/video/xramp.mp4 --src 2 --dur 2.4 --ramp-at 1.3 --ramp-len 0.9 --extra 6.8`       |

JSON formats are in the tools' docstrings. Don't write shots, titles, stickers or captions by hand: a change = edit the JSON + re-run. Order matters (`build.py` keeps it): `build_timeline.py` first (everything anchors to it with `"B@11.50"`), `place_extras.py` before `build_sfx.py`. Music, zooms, stills and extra sounds go in `extras.json`, not by hand in `index.html`. Anything still placed by hand goes outside the markers; re-check its time after the cut changes.
The tools write the cut between `<!-- SHOTS -->` / `<!-- VOICE -->` and SFX between the `<!-- SFX:titles -->` / `<!-- SFX:stickers -->` / `<!-- SFX:moments -->` markers in `index.html` (they add the markers themselves). Don't hand-edit what's between the markers.

## Duplicated values

The same value or rule is often written in more than one place; the tools do not read `frame.md`. Before editing any value or rule (in a `.py` tool or an instruction file), search all the places for it (the number, its name, derived forms) and update every copy:

- `frame.md` (frontmatter and body), `CLAUDE.md`, `NEW-REEL-PROMPT.md`
- `tools/*.py`: constants, docstrings, comments, printed messages, generated CSS and GSAP code

Derived forms count too: e.g. caption centre y=1181 is `top: 1100px` + `top: 81px`, an 8 px outside stroke is `-webkit-text-stroke: 16px`, the caption box padding is `PAD`. After the edit, report which places you changed.

## Technical

- 1080×1920 @ 30 fps. Footage proxies → `assets/video/` (`build_timeline.py`): first video stream only, a clip that is not 9:16 gets black bars or is cropped first (`› Editing`), `scale=1080:1920` Lanczos with error-diffusion dither, libx264 crf 10, `-preset slow -tune film`, `aq-mode=3`, GOP 15. A strong grade shows crf-17 macroblocks on flat areas (sky, canvas, walls).
- **Render with `--video-frame-format png`.** By default the renderer extracts video frames as JPG; the grade then amplifies the JPG blocks into visible artefacts, whatever the export quality. A render without it (e.g. an export from Studio that has no such setting) is not a delivery render.
- No speed-ups unless the prompt asks for one. A speed-up is an eased ramp with motion blur pre-rendered by `tools/make_ramp.py` from the original (never `data-playback-rate`), with a whoosh on its fastest moment (the tool prints the time). Slow-mo only when the prompt asks for it: from a higher-fps original, pre-rendered with interpolation (`setpts`, `minterpolate`), not `data-playback-rate` on a 30 fps proxy.
- Zoom/shake on the `.shot` wrapper, not on `<video class="clip">` (a face zoom is not an animation: it is the size and position of the `<video>`).
- Freeze-frame grabs → `assets/pictures/`: `select='gte(t\,X)'` (not `-ss` + the `fps` filter).
- Freeze frames and slow-mo are not in `timeline.json`: place them by hand in `index.html` outside the markers, as a `.shot` wrapper with z-index 2–19 over the cut. A freeze frame's `<img>` gets the `data-color-grading` copied verbatim from the `<video>` of the shot it freezes (base + looks + override, `› Colour`). The voice from `timeline.json` keeps playing; add a `silence` segment there if the speech must stop.
- Whisper timings are ±0.1–0.3 s: confirm cut boundaries against the loudness envelope.
- The user may be editing in Studio in parallel: check `hyperframes history` and `python -I tools/guard.py` before editing. `build.py` stops before it overwrites anything that was changed there (captions, titles, stickers, sounds, music, zooms, stills, shots, voice) and lists the changes. Move every one of them into its JSON file first (a caption word: `"fix"` in `timeline.json`), tell the user what you moved, and only then build with `--force`. Never use `--force` to get rid of the message.

## Editing

- A cut every 1.5–3 s, no lead-ins. One exception, the default hook: `timeline.json` starts with `{"id": "L0", "silence": 0.7}` and a b-roll window over it (footage just before the first word); its short-shot `!` is expected. A hook without zoom-out and whoosh has no `L0` and `"hook": false` in `extras.json`. Cut out “um”s, long breaths, pauses, repeated content.
- Pauses are removed by `build_timeline.py` but leave a short breath: about 0.1 s before a word and 0.2 s after it, so words are never clipped. No shot under 0.8 s just to remove a pause. Protect a punchline hold with `keep`. Read the tool's `!` notes and fix or report them.
- **Cuts on the beat, only where nobody speaks**: `build_timeline.py` moves a b-roll edge by up to 0.25 s onto the nearest beat of the music in `extras.json` (`on the beat:` lines). Speech, its cuts and b-roll over speech never move. So write `extras.json › music` before the final `--dry-run`; when the user asks for an exact cut, set `"beat": false` on that b-roll.
- **Clips of another shape** (16:9 above all) are never stretched. By default the whole clip is shown, with black bars. The user decides, **once, with the storyboard**: the preview already shows the bars, so they judge what they see.
  - `! ASK about the shape of clip …`: ask in the chat, one question for all such clips: whole with black bars (`contain`), or filling the frame with the sides cut off (`cover`)? Say what `cover` would lose in that shot and which one you recommend. Write the answer into `timeline.json`: `"fit": {"<clip>": "cover"}`, or `"fit": "contain"` for all of them. Until then the clip stays whole and the question stays in the Notes column. An answer already in the prompt is written at once, without asking.
  - `contain`: no automatic face zoom. Captions keep their place, so in a 16:9 clip they lie on the lower edge of the picture.
  - `cover`: the 9:16 part around the face, or the middle. Something important outside: `"frame": {"<clip>": 0.36}` (middle of the part, 0 left - 1 right). `! … the face leaves its 9:16 part`: another part of the clip or another `frame`. Only a third of the width is left, so the picture gets softer: say so when such a clip carries a long shot.
- **Face zoom** (`frame.md › face-zoom`): where a clip runs on after a cut, `build_timeline.py` frames every second shot with a face 1.12x closer, which hides the jump. Nothing to write; the storyboard and the preview page show which shots.
  - `! ASK about clip …`: the face would not stay whole (or would slide under the captions), so the listed shots of that clip **stay wide**. Show the user the shot and ask in those words; turn them on only when they say so (`"face_zoom": {"force": ["<clip>"]}`).
  - One shot should stay wide: `"skip": ["<shot>"]`. The user wants none: `"face_zoom": false`.
- **"sound?" and "pause" in the Notes column** (`sound?` / `pause left` lines of the tool) are still in the reel. "sound?" is a sound without a word: an umm, a laugh or noise; it is never cut by itself. The user listens in the preview (the ✂ button plays it as if cut) and decides; "cut it" = `"cut": [[a, b]]` on that segment. A pause that was cut leaves no trace in the table; to bring one back use `keep`. An umm glued to a word is not found, so still read the transcript.
- Enumerations ("A, B and C") are cut tight, no pauses between the items: split them into separate segments if the tool keeps a pause.
- A `!` "'out' cuts through sound" blocks the render until that segment end is checked and fixed.
- Clean cuts only. Max 2 punch zooms (where the prompt indicates; automatic face zooms do not count). A dynamic zoom-out (`frame.md › zoom-out`) only where the prompt asks for one, on any shot. Freeze frame only on request.
- Ending with no end card or fade-out: footage keeps playing under the last caption until the final frame.

## Titles

- Text, type (`standard` / `big`) and entry moment come from the prompt. `big` = hook, optionally the closing question.
- Fixed sizes from `frame.md`: `standard` 100 px, `big` 130 px. A line wider than 918 px wraps down (max 2 lines). Nothing is shrunk automatically: a title over 2 lines or a word wider than 918 px is a `!` from `build_titles.py` — ask (shorter text, another word, or `px` for that one title). Don't set `px` by hand unless asked.
- Entry on a word or a cut; leave `end` out. A title never runs across a cut. `standard`: 3 s on screen; `big` (hook, closing question): 1–1.5 s.
- **Plan the cuts around the titles**: the shot under a `standard` title must hold it for 3 s from its entry. In the storyboard give each title's shot and its end; where the shot is too short, propose how to get 3 s: enter the title on the cut, `keep` the pause, a longer or later b-roll window, one segment instead of two. A shot longer than 3 s because it carries a title needs no b-roll. Never ship a `!` "on screen under 2.9 s" without the user's consent.
- A title that names a punchline enters on the punchline word (or the cut onto its shot), never before it: it must not give the joke away ahead of the voice.
- No lone short word on the last line (“I...”, “Z”): `build_titles.py` reports it with `!` and a better break; use it.
- A title may sit on a cap or a forehead, but not on the eyes: `build_titles.py` prints `! title …: covers a face` with a way out. Look at the frame, then propose it: one line instead of two, another shot, or no face zoom there. The user may accept it: `"face_ok": true`.

## Stickers

- Motion: leave `preset` out. A sticker alone on screen = `pop` (centred, scales in place); two on screen together = `fly-in`, the first from the left, the other from the right. `fly-in` for a single sticker only when the prompt names a side. `fly-across` (arc fly-by with rotation) only when the prompt asks for it; it has no default sound — use a swish/whoosh from the prompt or `media-use resolve --type sfx`.
- Default position: centred at chin level (just under the captions). A side (`"side": "left"|"right"`) when the prompt names one or the centre would cover a face. `level: high|low` only when the prompt explicitly says “higher”/“lower”. Never over a face or a caption: `build_stickers.py` compares every sticker with the faces under it (face zoom included) and prints `! sticker …: covers a face` with the places that are free. Look at the frame: move it to a free side, or ask when only another level or word is left. The user may accept one as it is: `"face_ok": true`.
- Default shape: background removed + irregular white outline. A round one from a photo without cutting out (`make_sticker.py --circle`) only on request.
- Lands on the word it illustrates. On screen 1–1.5 s: leave `end` out (default start + 1.5 s, or the first cut in 1.0–1.5 s).
- Size: the image is fitted into the level's box (`frame.md › sticker`); don't set `w`/`h` unless asked. Never in the caption band: a `!` from `build_stickers.py` about it must be fixed.
- Emoji stickers: `make_emoji_sticker.py` (same white outline). Under the captions (`"level": "under"`) when the prompt asks for it. Same position rule on every level: one sticker alone on screen = centred (no `side`); only two on screen together = first left, second right.

## Source kit

Source kit = the folder above the reel (`CLAUDE.md`, `frame.md`, `tools/`). Copies in `reel/` are local to that reel.
With every edit that introduces a new decision (a rule, a change to caption or title style, a new sticker animation, a new or fixed tool), ask: “Should I suggest this change to the source kit?”. Change the kit only after consent, as a separate diff for approval.

## Audio

- Speech: **−12 LUFS integrated, ≤ −1 dBTP** (gain + limiter, iterative measurement).
- Music: one track for the whole reel unless the prompt says otherwise (`extras.json › music`). `place_extras.py` measures each file, so don't set its volume by hand: solo (no speech) ×0.85, under speech ×0.2, 0.3 s transition. **A track plays its main part at once**: silence and a lead-in up to 3 s are skipped automatically (`tools/tracks.py`). A `! ASK about "x.mp3": it builds up for 7 s, suggest "start_at": 7.7` line: tell the user in plain words which track builds up, how long and what is on screen there, propose the second, wait for the answer and write it as `start_at` (0 = from the beginning). Until then it plays from its first sound. Cut the music before the punchline if the prompt points to one (`music_stop`).
- **Voice-over**: recorded by the user as `references/audio/vo-1.wav`, `vo-2.wav`… (the numbers from the list in the chat; as many as the reel needs). One way to place it: a segment `{"id": "V", "voiceover": "../references/audio/vo-1.wav", "seconds": 4.0}` in `timeline.json`, covered by b-roll from `V.start` to `V.end`.
  - Before it is recorded, `seconds` keeps its place and the preview shows it as an open question. After it arrives: `analyze.py` (transcript), proofread it, add it to `"transcripts"`, rebuild.
  - The tool cuts silence and clicks at both ends and the pauses inside, matches its loudness to the speech from the camera, lowers the music under it and gives it captions. Don't trim or normalise the file by hand.
  - It never runs over speech from the camera: it has its own place in the cut.
- SFX always below the voice. Exception: the hook whoosh — volume from `sfx_level.py` +6 dB (`trim_db: 6`, or ×2 on the printed volume for a hand-placed `<audio>`).
- **Moment SFX** (`tools/build_sfx.py`, `sfx.json`; the prompt's `MUSIC AND SFX` wins, otherwise propose them in the storyboard and use judgement, never decoration):
  - `woosh`: automatic on every **scene cut** (the clip changes: b-roll in/out, another place), not on jump cuts inside one clip; min 6 s apart, never next to a sticker/title sound. `whoosh_skip` drops one, `"whoosh": "off"` none. Peak lands on the cut.
  - `impact`: the hook (first frame or the big title) or the reveal of the reel's main place. At most **one per reel**, never twice.
  - `shock`: on the cut onto a stunning view, or on a surprising fact/number, when the voice reacts or the picture is the payoff ("wow" beat). Max ~2 per reel.
  - `scratch`: only a real turn: a contradiction, "wait, what?", the cut-off before a punchline. Max 1 per reel. Stops the music if the prompt says so.
  - Never stack a moment sound on a sticker pop at the same instant; move one by a word. Volumes are automatic like all effects (impact has a built-in −6 dB).
  - Times anchor to words/cuts (`"C@4.2"`, `"C.start"`), like titles and stickers, so they follow the cut.
- **Everything that pops in or flies in gets a sound effect**: stickers, emoji, cards and any other animated element (titles only when the prompt asks).
- **One loudness for all of them, measured per reel**: don't set volumes by hand. `build_stickers.py` / `build_titles.py` compute them from each file (`tools/sfx_level.py`); for an `<audio>` you place yourself, run `python -I tools/sfx_level.py <file>` and use the printed volume. Change a single one (`trim_db`) only when asked. Continuous beds (sizzle, rain, street noise) are not pop-in effects: set them by ear, well under the voice.

## Publishing (descriptions, covers)

- Descriptions are a short flowing story about what happens in the reel. No bulleted "what you'll find there" list, even if a skill's template has one.
- A cover is a frame of the reel. If that frame already has a burnt-in title, add no second text; for other cover text use a frame without a title (usually the first). Yellow text, black outline.

## Colour

Fixed brand auto-enhance, the same on all shots and freeze frames (a freeze frame copies `data-color-grading` from the frozen shot's `<video>`, `› Technical`). `build_timeline.py` applies it (`GRADE`):
`contrast +0.1, highlights −0.15, shadows +0.1, vibrance +0.2, temperature +0.04`.

- Source check (workflow step 3, after `build_timeline.py`, before rendering): `npx hyperframes media-treatment --selector '#v-<shot>' --analyze --json` on one shot per source clip. Values are not tuned from it and its `suggestedPatch` is not applied: a clip whose `diagnosis` reports a real problem (too dark, blown out, strong colour cast, clip risk) is reported with the numbers and a proposed per-reel `"grade"` override, applied only after approval.

- **Looks, only when the prompt asks**, via `"looks"` in `timeline.json` — alone or combined (`["vivid", "skin-protect"]`):
  - `vivid` — punchier / "HDR" colour (CapCut-style auto adjust 100 %): stronger contrast, highlights/shadows recovery, vibrance +0.5.
  - `skin-protect` — calms over-saturated, orange/red skin (secondary on skin hue: saturation −0.3). Also slightly mutes warm food and wood.
- Anything else for one reel = raw `"grade"` override in `timeline.json` (see the tool's docstring), never an edit of the tool.
- `tint` in HyperFrames: positive = magenta, negative = green.
- After any grade change: lossless snapshot of one flat area and one face before rendering (a colour key can speckle near-grey surfaces).

## Captions

- **Proofread the transcript before the storyboard**, without being asked:
  1. Read all speech sentence by sentence and compare it with the picture, the place and the topic.
  2. Fix obvious errors: spelling, punctuation, place names, brands, words that make no sense. Check proper names online.
  3. An odd word: transcribe that clip again with another Whisper model (`analyze.py --words <clip> --model medium`) and compare.
  4. Keep slang, jokes and the user's way of speaking. Add nothing that was not said.
  5. Unsure: don't guess. List the clip, the second, what you hear and a suggestion among the open questions.
- Corrections go into `"fix"` in `timeline.json`, never into the generated files. At the top it changes the word in the whole reel: only for a word that is wrong everywhere (a misheard name). A real word in the wrong form goes into `"fix"` of its segment.
- Reel timeline: `t = t_clip − data-media-start + data-start`.
- Groups of max 3 words → `tools/build_captions.py` (splits groups > 696 px, always centred). No captions on a freeze frame (`no_caption`).
