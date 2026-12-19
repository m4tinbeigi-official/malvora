#!/usr/bin/env python3
"""Derive raster assets from docs/malvora-logo.png (no external tools, no downloads).

  python3 tools/make_assets.py
Outputs: assets/mark.png (transparent, trimmed), assets/icon-{32,180,192,512}.png, assets/og.png
"""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
A = ROOT / "assets"
NAVY = (14, 26, 51, 255)
INK = (30, 33, 36, 255)
CANVAS = (255, 255, 255, 255)


def mark():
    im = Image.open(ROOT / "docs/malvora-logo.png").convert("RGBA")
    px = im.load()
    w, h = im.size
    for y in range(h):
        for x in range(w):
            r, g, b, a = px[x, y]
            if abs(r - 14) < 26 and abs(g - 26) < 26 and abs(b - 51) < 30:
                px[x, y] = (r, g, b, 0)
    box = im.getbbox() or (0, 0, w, h)
    im = im.crop(box)
    return im


def square(m, size, bg=None, pad=0.16):
    out = Image.new("RGBA", (size, size), bg or (0, 0, 0, 0))
    inner = int(size * (1 - 2 * pad))
    r = m.copy()
    r.thumbnail((inner, inner), Image.LANCZOS)
    out.alpha_composite(r, ((size - r.width) // 2, (size - r.height) // 2))
    return out


def og(m):
    W, H = 1200, 630
    im = Image.new("RGB", (W, H), CANVAS)
    d = ImageDraw.Draw(im)
    mm = m.copy()
    mm.thumbnail((300, 300), Image.LANCZOS)
    im.paste(mm, (96, (H - mm.height) // 2), mm)
    try:
        font = ImageFont.truetype(str(A / "fonts/Vazirmatn-var.woff2"), 78)
    except Exception:
        font = ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial.ttf", 78)
    d.text((470, 236), "MALVORA", fill=INK, font=font)
    try:
        sf = ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial.ttf", 30)
    except Exception:
        sf = font
    d.text((472, 336), "Persian-language mobile malware, under review", fill=(118, 118, 118), font=sf)
    d.line([(472, 400), (1128, 400)], fill=(228, 228, 228), width=1)
    return im


def main():
    m = mark()
    m.save(A / "mark.png")
    for s in (32, 180, 192, 512):
        square(m, s).save(A / f"icon-{s}.png")
        square(m, s, bg=NAVY).save(A / f"app-{s}.png")
    og(m).save(A / "og.png")
    print("assets:", sorted(p.name for p in A.iterdir() if p.is_file()))


if __name__ == "__main__":
    main()
