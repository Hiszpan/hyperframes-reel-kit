---
version: 2.0
name: Reels — Frame
description: >
  Brand spec for vertical short-form video (TikTok / Reels / Shorts). Atoms are fixed:
  yellow uppercase headline with heavy black outline near the top, white spoken-word captions
  with a yellow active-word box, white-outlined stickers with fixed motion presets, clean cuts.
  Content, hook and pacing come from each reel's prompt.
unit: the frame — 1080×1920 (9:16) @ 30 fps
principle: atoms are fixed · content comes from the prompt · timings come from the recording

colors:
  title: "#FFD400"
  title-stroke: "#000000"
  caption: "#FFFFFF"
  caption-stroke: "#000000"
  caption-active-box: "#FFEF00"
  caption-active-text: "#111111"
  sticker-outline: "#FFFFFF"

typography:
  title:
    fontFamily: "Montserrat Black"   # assets/fonts/Montserrat-Black.ttf
    weight: 900
    upper: true
    px: 100                          # fixed for every standard title; never shrunk to fit (lines wrap instead)
    lineHeight: 1.08
    color: "title"
    stroke: "8px outside, title-stroke (-webkit-text-stroke 16px + paint-order: stroke fill)"
    shadow: "0 5px 8px rgba(0,0,0,0.40)"
  title-big:
    fontFamily: "Montserrat Black"
    weight: 900
    upper: true
    px: 130                          # fixed for every big title (hook, closing question)
    lineHeight: 1.08
    color: "title"
    stroke: "8px outside, title-stroke"
    shadow: "0 5px 8px rgba(0,0,0,0.40)"
  caption:
    fontFamily: "Montserrat Bold"    # assets/fonts/Montserrat-Bold.ttf
    weight: 700
    px: 64
    lineHeight: 1.15
    color: "caption"
    stroke: "3px outside, caption-stroke (-webkit-text-stroke 6px + paint-order; none on the active word)"
    shadow: "0 3px 12px rgba(0,0,0,0.55), 0 1px 3px rgba(0,0,0,0.45) (none on the active word)"

spacing:
  title-top: "346px (18%) — top edge of the text box; text grows downward"
  title-max-width: "918px (85%), centred on x=540"
  caption-center-y: "1181px (61.5%)"
  caption-band: "x 192–888 (696px), centred on x=540"
  bottom-safe: "nothing important below y=1440 (bottom 25%); stickers may reach ~1580"
  right-rail: "nothing right of x=888 below the titles (platform icons); titles are exempt"

layers:
  order: "footage (.shot) < stickers (z 20) < captions (z 30) < titles (z 31)"
  shots: "one <div class=\"shot\" id=\"w-…\"> per cut (all z-index 1; hand-placed freeze frames / slow-mo shots 2–19), holding a timed <video class=\"clip\"> or still <img class=\"clip\">; zoom/shake animate the wrapper"
  hosts: "full-length sub-compositions in index.html: #stickers (compositions/stickers.html, track 1, data-track-kind=\"graphics\", z 20), #captions (compositions/captions.html, track 6, data-track-kind=\"captions\", z 30), #titles (compositions/titles.html, track 7, data-track-kind=\"graphics\", z 31). Each: <div id=\"stickers\" data-track-kind=\"graphics\" data-composition-id=\"stickers\" data-composition-src=\"compositions/stickers.html\" data-start=\"0\" data-duration=\"…\" data-track-index=\"1\" data-width=\"1080\" data-height=\"1920\" style=\"position: absolute; inset: 0; z-index: 20\"></div>"
  audio: "voice-over track 2, music track 3 (second music track 15), sticker SFX track 4+, title SFX track 8, moment SFX (whoosh, impact, shock, scratch; tools/build_sfx.py) track 10+, hook whoosh and extra sounds (tools/place_extras.py) track 16+"

components:
  title:
    typography: "{typography.title}, or {typography.title-big} for the hook (and the closing question if the prompt says)"
    layout: "centred, max 2 lines; a line wider than 918px (incl. emoji) wraps at a space (build_titles.py), the text grows down from y=346; a single word wider than 918px is not shrunk automatically: ask for a smaller px for that title or another word"
    entry: "pop 0.2s — scale 0→1, opacity 0→1, back.out(2.2), transform-origin 50% 30%"
    exit: "none — hard; never across a cut. standard: 3s (the cut is planned so the shot holds it). big: 1–1.5s (default end: start + 1.5s, or the first cut after +0.5s)"
    emoji: "Twemoji SVG <img> after the last line: one space, then 1em × 1em, margin-left 0.06em, vertical-align −0.12em, drop-shadow 0 5px 4px rgba(0,0,0,.4); never system emoji; max 2"
  caption-group:
    typography: "{typography.caption}"
    layout: "centred on x=540 at {spacing.caption-center-y}; group width ≤ 696px"
    words: "max 3; if wider than 696px show fewer words — never shift sideways, never shrink the font"
    entry: "pop 0.1s — scale 0.88→1, back.out(2), exactly on the first word's start"
    exit: "on the next group's start, or last word end + 0.35s"
    active-word: "{colors.caption-active-box} box, radius 8px, padding 4px 14px 14px (extra bottom room for descenders/diacritics), text {colors.caption-active-text}"
  sticker:
    source: "PNG in assets/pictures/"
    shapes:
      cutout: "default — background removed, trim to alpha, fit 680×680, irregular round-joined white outline 14px baked in (tools/make_sticker.py)"
      circle: "only when the prompt asks — photo kept with its background, square crop, circle 680px, same 14px outline (make_sticker.py --circle)"
    shadow: "CSS drop-shadow 0 10px 14px rgba(0,0,0,.35)"
    emoji: "Twemoji rasterised and given the same 14px outline (tools/make_emoji_sticker.py); rating card: tools/make_rating_card.py"
    size: "image fitted into the level's box, aspect kept (wide images wider, tall ones narrower): default and low 330×320, high 330×330, under 500×260; explicit w/h only on request"
    timing: "lands on the word it illustrates; on screen 1–1.5s (default end: start + 1.5s, or the first cut between +1.0 and +1.5s)"
    placement: "caption band y 1135–1227 is never entered, including the fly-in tilt and overshoot (a too-tall image is fitted smaller, never moved up). default box top y=1260 (chin level), centred on x=540 for a sticker alone on screen; left x=70 / right edge x=888 for a pair (first left, other right) or when the prompt names a side or the centre would cover a face; higher (box bottom y=1100) or lower (box bottom y=1580) only when the prompt explicitly says so; never over a face (checked by build_stickers.py). under the captions (level under, only when the prompt asks): top y=1285, centred on x=540 for a sticker alone on screen (default, same as every level); only two at once use left x=230 (first) and right edge x=840 (other), or a side the prompt names"
    sound: "every pop-in or fly-in has a sound effect, all at one automatically measured loudness; default sfx-pop-1, first of a simultaneous pair sfx-pop-2"
    motion:
      pop: "default for a sticker alone on screen — in place: scale 0→1, rot −12°→4°, 0.35s back.out(2.2); sway to −4° up to 0.6s sine.inOut (shorter on a short sticker); exit scale 0, rot 12° 0.25s back.in(2) ending at the clip end"
      fly-in: "default for two stickers on screen together, or a single one when the prompt names a side — from its side: x ∓460, rot ∓35°, scale 0.8 → x 0, rot ∓6°, scale 1, 0.42s back.out(1.7); sway to ±4° up to 0.6s sine.inOut (shorter on a short sticker); exit scale 0, rot ±20° 0.25s back.in(2) ending at the clip end"
      fly-across: "only when the prompt asks — crosses the frame x −200→1180 with 1.5 turns (rot −30°→510°) over the whole clip, power1.inOut, on an arc (y 60 → −120 → 40, sine)"
  punch-zoom:
    values: "scale 1→1.15–1.16, 0.25–0.3s, power3.out, origin on the face (≈50% 38–45%), on the .shot wrapper"
    rule: "max 2 per reel, only where the prompt places emphasis; face zooms do not count"
  face-zoom:
    values: "1.12x closer for the whole shot (1.05x at least, if the head needs the room), not animated: size and position of the <video> inside the .shot"
    rule: "automatic (tools/build_timeline.py) on every second of consecutive shots cut from one clip, when it has a face; the whole head stays in the picture and out of the caption band; never in the hook or on a shot with another zoom; off in a shot whose face would not fit, unless the user asks"
  hook-zoom:
    values: "scale 1.6→1, 1.1s, expo.out, from 0s, origin ≈50% 35%, on the .shot wrapper(s) of the first 1.1s; with sfx-free-woosh.wav (+6 dB) and the big title from 0s; 0.7s without speech before the first word"
    rule: "default; asked before editing, off only when the user says so (tools/place_extras.py)"
  zoom-out:
    values: "scale 1.3→1, 1.1s, expo.out (fast start, soft landing), from the cut onto the shot, origin ≈50% 35%, on the .shot wrapper"
    rule: "only where the prompt asks; on any shot, not only wide views"
  speed-ramp:
    values: "pre-rendered by tools/make_ramp.py: normal speed, easeInOutCubic acceleration with frame-averaged motion blur, normal speed again; whoosh on the fastest moment"
    rule: "only where the prompt asks for a speed-up; never data-playback-rate"
  freeze:
    values: "1.0s still from the source frame, holds the punch-zoom scale with a slow push (+0.04), no captions, data-color-grading copied from the frozen shot's <video>"
    rule: "only where the prompt asks (punchline)"
---

# Reels — Frame

## Overview

Bold, readable, social-native look on real footage: naturally enhanced colour, clean hard cuts,
a loud yellow headline at the top, white captions with the spoken word highlighted in yellow,
cut-out stickers with a white border that pop in (alone) or fly in (in pairs) on the word they illustrate.

## Do

- Keep every standard title identical in style and size; only the text changes.
- Anchor titles and stickers to events (a cut, a word, an animation), not to fixed seconds.
- Keep captions centred; too wide → fewer words.
- Let jump cuts inside one clip alternate wide and closer (face zoom).
- Use only the sticker motion presets (pop, fly-in, fly-across); give every sticker a sound.

## Don't

- No speed-ups unless the prompt asks (then a make_ramp.py ramp). Slow motion only when the prompt asks for it.
- No cube/spin transitions, no fades to black, no static end card.
- Nothing over faces, right of the icon rail (except titles) or in the bottom 25%.
- No CSS filters on footage.
