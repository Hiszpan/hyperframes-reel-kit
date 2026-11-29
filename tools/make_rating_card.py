"""Rating card sticker: big score, five stars filled to the score, review count, source line.

Use only real figures taken from the reel's prompt. It is a plain card of our own, not a copy of the
review site's interface. All texts are passed in, in the reel's language.

Usage (from the HyperFrames project root):
  python -I tools/make_rating_card.py assets/pictures/rating-card.png \\
      --rating 4.6 --count "ALMOST 700 REVIEWS" --source "on Google" [--decimal ,]
"""
import argparse
import math
import os

from PIL import Image, ImageDraw, ImageFont

W, H = 660, 330
BOLD = "assets/fonts/Montserrat-Bold.ttf"
BLACK = "assets/fonts/Montserrat-Black.ttf"
INK, GREY, EMPTY, GOLD = (25, 25, 25), (95, 99, 104), (214, 214, 214), (251, 188, 4)


def fit(draw, text, font, px, maxw):
    while px > 20 and draw.textlength(text, font=ImageFont.truetype(font, px)) > maxw:
        px -= 2
    return ImageFont.truetype(font, px)


def star(cx, cy, r):
    pts = []
    for k in range(10):
        rad = r if k % 2 == 0 else r * 0.45
        angle = -math.pi / 2 + k * math.pi / 5
        pts.append((cx + rad * math.cos(angle), cy + rad * math.sin(angle)))
    return pts


def main():
    p = argparse.ArgumentParser()
    p.add_argument("dst")
    p.add_argument("--rating", type=float, required=True)
    p.add_argument("--count", required=True)
    p.add_argument("--source", required=True)
    p.add_argument("--decimal", default=".", help="decimal separator shown on the card")
    a = p.parse_args()
    if not 0 <= a.rating <= 5:
        p.error("--rating must be between 0 and 5")

    card = Image.new("RGBA", (W * 2, H * 2), (0, 0, 0, 0))     # drawn at 2x, then downscaled
    d = ImageDraw.Draw(card)
    d.rounded_rectangle([0, 0, W * 2 - 1, H * 2 - 1], radius=90, fill="white")
    score = f"{a.rating:.1f}".replace(".", a.decimal)
    d.text((90, 175), score, font=ImageFont.truetype(BLACK, 250), fill=INK, anchor="lm")
    x0, r, step, cy = 640, 62, 128, 180
    for k in range(5):
        cx = x0 + k * step
        d.polygon(star(cx, cy, r), fill=EMPTY)
        part = max(0.0, min(1.0, a.rating - k))
        if part:
            mask = Image.new("L", card.size, 0)
            m = ImageDraw.Draw(mask)
            m.polygon(star(cx, cy, r), fill=255)
            half = r * 0.951
            m.rectangle([cx - half + 2 * half * part, 0, card.width, card.height], fill=0)
            card.paste(GOLD + (255,), (0, 0), mask)
    d = ImageDraw.Draw(card)
    d.text((W, 400), a.count, font=fit(d, a.count, BLACK, 92, W * 2 - 120), fill=INK, anchor="mm")
    d.text((W, 540), a.source, font=fit(d, a.source, BOLD, 76, W * 2 - 120), fill=GREY, anchor="mm")
    os.makedirs(os.path.dirname(a.dst) or ".", exist_ok=True)
    card.resize((W, H), Image.LANCZOS).save(a.dst)
    print(a.dst, (W, H))


if __name__ == "__main__":
    main()
