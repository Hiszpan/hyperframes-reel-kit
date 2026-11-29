"""Turn a picture into a brand sticker with a round white outline (14 px at 680 px source size).
The drop shadow is added in CSS by build_stickers.py, never baked in.

Default (cut-out): transparent PNG → trim to alpha → fit 680×680 → irregular outline following the shape
(same as the ImageMagick recipe `-morphology Dilate Disk:14`).
  python -I tools/make_sticker.py references/pictures/in.png assets/pictures/name.png
  No alpha? Cut the object out first (npx hyperframes remove-background). A product on a white
  surface cuts badly (reflections, white pockets): prefer a clean cut-out or a generated image.

--circle (only when the prompt asks for a round sticker without background removal):
any photo → square crop (centre, or --crop X,Y,SIZE in source px) → circle 680 px → same outline.
  python -I tools/make_sticker.py references/pictures/photo.jpg assets/pictures/name.png --circle [--crop 400,200,900]

Option: --outline N (default 14).
"""
import argparse
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

SIZE = 680


def disk_dilate(mask, r):
    """Binary dilation with a round (disk) kernel of radius r."""
    h, w = mask.shape
    out = np.zeros_like(mask)
    pad = np.pad(mask, r)
    for dy in range(-r, r + 1):
        span = int((r * r - dy * dy) ** 0.5)
        for dx in range(-span, span + 1):
            out |= pad[r + dy:r + dy + h, r + dx:r + dx + w]
    return out


def cutout(src):
    im = Image.open(src).convert("RGBA")
    a = np.asarray(im.getchannel("A"))
    ys, xs = np.nonzero(a > 51)                      # alpha threshold 20 %
    if not len(xs):
        sys.exit("image has no visible pixels (no alpha?) — cut it out first, or use --circle")
    im = im.crop((xs.min(), ys.min(), xs.max() + 1, ys.max() + 1))
    s = SIZE / max(im.size)
    return im.resize((max(1, round(im.width * s)), max(1, round(im.height * s))), Image.LANCZOS)


def circle(src, crop=None):
    im = Image.open(src).convert("RGBA")
    if crop:
        x, y, n = crop
    else:
        n = min(im.size)
        x, y = (im.width - n) // 2, (im.height - n) // 2
    im = im.crop((x, y, x + n, y + n)).resize((SIZE, SIZE), Image.LANCZOS)
    big = Image.new("L", (SIZE * 4, SIZE * 4), 0)
    ImageDraw.Draw(big).ellipse((0, 0, SIZE * 4 - 1, SIZE * 4 - 1), fill=255)
    im.putalpha(big.resize((SIZE, SIZE), Image.LANCZOS))
    return im


def outline(im, r):
    pad = r + 16
    canvas = Image.new("RGBA", (im.width + 2 * pad, im.height + 2 * pad), (0, 0, 0, 0))
    canvas.alpha_composite(im, (pad, pad))
    mask = np.asarray(canvas.getchannel("A")) > 38   # alpha threshold 15 %
    ring = disk_dilate(mask, r)
    white = Image.new("RGBA", canvas.size, (255, 255, 255, 0))
    white.putalpha(Image.fromarray((ring * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.8)))
    white.alpha_composite(canvas)
    return white.crop(white.getchannel("A").getbbox())


def main():
    p = argparse.ArgumentParser()
    p.add_argument("src")
    p.add_argument("dst")
    p.add_argument("--circle", action="store_true")
    p.add_argument("--crop", help="X,Y,SIZE square crop in source px (with --circle)")
    p.add_argument("--outline", type=int, default=14)
    a = p.parse_args()
    crop = tuple(int(v) for v in a.crop.split(",")) if a.crop else None
    im = circle(a.src, crop) if a.circle else cutout(a.src)
    out = outline(im, a.outline)
    os.makedirs(os.path.dirname(a.dst) or ".", exist_ok=True)
    out.save(a.dst)
    print(a.dst, out.size)


if __name__ == "__main__":
    main()
