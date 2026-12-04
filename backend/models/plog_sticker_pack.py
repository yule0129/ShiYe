"""Rich hand-drawn RGBA sticker, torn-paper mat, notebook, and washi tape generator.

Replaces thin 2px geometric polylines with tactile, color-filled, die-cut stickers,
translucent serrated washi tapes, and authentic paper mats for both backend Pillow
rendering and frontend SVG <image> overlays.
"""
from __future__ import annotations

import base64
import io
import math
import random
from functools import lru_cache
from typing import Dict, Tuple

from PIL import Image, ImageDraw, ImageFilter


def _to_data_url(img: Image.Image) -> str:
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


def _add_diecut_border(layer: Image.Image, border_px: int = 5, shadow: bool = True) -> Image.Image:
    """Wrap an RGBA hand-drawn sticker with a crisp white die-cut edge and soft shadow."""
    pad = border_px + 8
    w, h = layer.size
    canvas = Image.new("RGBA", (w + pad * 2, h + pad * 2), (0, 0, 0, 0))
    alpha = Image.new("L", canvas.size, 0)
    alpha.paste(layer.getchannel("A"), (pad, pad))
    outline = alpha.filter(ImageFilter.MaxFilter(border_px * 2 + 1)).filter(ImageFilter.GaussianBlur(0.5))
    white = Image.new("RGBA", canvas.size, (255, 253, 248, 255))
    white.putalpha(outline)
    if shadow:
        sh = Image.new("RGBA", canvas.size, (20, 26, 38, 255))
        sh_a = outline.filter(ImageFilter.GaussianBlur(3.2)).point(lambda a: int(a * 0.22))
        sh.putalpha(sh_a)
        canvas.alpha_composite(sh, (2, 4))
    canvas.alpha_composite(white)
    canvas.alpha_composite(layer, (pad, pad))
    return canvas


@lru_cache(maxsize=64)
def make_washi_tape(color_hex: str = "#f3d58d", pattern: str = "stripe", width: int = 92, height: int = 26) -> Image.Image:
    """Generate a translucent serrated-edge washi tape RGBA image."""
    r = int(color_hex[1:3], 16)
    g = int(color_hex[3:5], 16)
    b = int(color_hex[5:7], 16)
    img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    pts = []
    # Jagged torn left & right ends
    for y in range(0, height + 1, 4):
        pts.append((3 if (y // 4) % 2 else 0, min(height - 1, y)))
    for y in range(height, -1, -4):
        pts.append((width - (4 if (y // 4) % 2 else 1), min(height - 1, y)))
    draw.polygon(pts, fill=(r, g, b, 178))
    if pattern == "stripe":
        for x in range(-height, width, 12):
            draw.line([(x, height), (x + height, 0)], fill=(255, 255, 255, 78), width=3)
    elif pattern == "dots":
        for y in range(6, height - 3, 9):
            for x in range(8, width - 6, 12):
                draw.ellipse((x - 2, y - 2, x + 2, y + 2), fill=(255, 255, 255, 95))
    elif pattern == "grid":
        for x in range(8, width - 6, 10):
            draw.line([(x, 1), (x, height - 2)], fill=(255, 255, 255, 72), width=1)
        for y in range(6, height - 4, 8):
            draw.line([(3, y), (width - 4, y)], fill=(255, 255, 255, 72), width=1)
    return img


@lru_cache(maxsize=64)
def make_sticker(motif: str, primary: str = "#f7c96e", accent: str = "#e67e6e", size: int = 72) -> Image.Image:
    """Create a rich, filled, hand-painted die-cut sticker (zero thin wireframe polylines)."""
    s = size
    layer = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    cx, cy = s / 2, s / 2

    if motif == "flower":
        for k in range(5):
            a = k * (2 * math.pi / 5) - math.pi / 2
            px, py = cx + math.cos(a) * s * 0.23, cy + math.sin(a) * s * 0.23
            r = s * 0.19
            d.ellipse((px - r, py - r, px + r, py + r), fill=primary)
        d.ellipse((cx - s * 0.14, cy - s * 0.14, cx + s * 0.14, cy + s * 0.14), fill=accent)
    elif motif == "star":
        pts = []
        for k in range(10):
            a = k * math.pi / 5 - math.pi / 2
            rad = s * (0.40 if k % 2 == 0 else 0.19)
            pts.append((cx + math.cos(a) * rad, cy + math.sin(a) * rad))
        d.polygon(pts, fill=primary)
        d.ellipse((cx - s * 0.07, cy - s * 0.07, cx + s * 0.07, cy + s * 0.07), fill="#fff9e8")
    elif motif == "heart":
        r = s * 0.21
        d.ellipse((cx - r * 1.45, cy - r * 1.1, cx + r * 0.35, cy + r * 0.7), fill=accent)
        d.ellipse((cx - r * 0.35, cy - r * 1.1, cx + r * 1.45, cy + r * 0.7), fill=accent)
        d.polygon([(cx - r * 1.38, cy + r * 0.05), (cx + r * 1.38, cy + r * 0.05), (cx, cy + r * 1.65)], fill=accent)
        d.ellipse((cx - r * 0.9, cy - r * 0.65, cx - r * 0.45, cy - r * 0.25), fill="#fff8f0")
    elif motif == "sparkle":
        pts = [
            (cx, s * 0.08), (cx + s * 0.09, cy - s * 0.09), (s * 0.92, cy),
            (cx + s * 0.09, cy + s * 0.09), (cx, s * 0.92), (cx - s * 0.09, cy + s * 0.09),
            (s * 0.08, cy), (cx - s * 0.09, cy - s * 0.09),
        ]
        d.polygon(pts, fill=primary)
    elif motif == "curl":
        # Thick-thin marker loopy curl ➰ instead of hairline polyline
        pts = []
        for i in range(42):
            t = i / 41.0
            x = s * (0.10 + 0.80 * t) + s * 0.08 * math.sin(t * 2.5 * math.pi)
            y = cy + s * 0.20 * math.sin(t * 2.2 * math.pi) - s * 0.14 * math.cos(t * 3.1 * math.pi)
            pts.append((x, y))
        for i in range(len(pts) - 1):
            w = max(3, int(5.5 - abs(i - 20) * 0.12))
            d.line([pts[i], pts[i + 1]], fill=primary, width=w)
        return layer  # Marker curl doesn't need heavy white die-cut
    elif motif == "arrow":
        pts = [(s * 0.14, s * 0.78), (s * 0.30, s * 0.42), (s * 0.60, s * 0.26), (s * 0.84, s * 0.24)]
        d.line(pts, fill=primary, width=5, joint="curve")
        d.line([(s * 0.68, s * 0.12), (s * 0.84, s * 0.24), (s * 0.70, s * 0.38)], fill=primary, width=5)
        return layer
    else:
        d.ellipse((s * 0.14, s * 0.14, s * 0.86, s * 0.86), fill=primary)

    return _add_diecut_border(layer, border_px=4, shadow=True)


@lru_cache(maxsize=16)
def make_torn_paper_mat(width: int = 620, height: int = 760, paper_hex: str = "#faf4e6", grid: bool = True) -> Image.Image:
    """Generate a tactile torn-edge cream/grid scrapbook mat with soft shadow."""
    rng = random.Random(42)
    img = Image.new("RGBA", (width + 16, height + 16), (0, 0, 0, 0))
    pts = []
    for x in range(8, width + 8, 12):
        pts.append((x, 8 + rng.randint(0, 5)))
    for y in range(8, height + 8, 14):
        pts.append((width + 8 - rng.randint(0, 5), y))
    for x in range(width + 8, 8, -12):
        pts.append((x, height + 8 - rng.randint(0, 5)))
    for y in range(height + 8, 8, -14):
        pts.append((8 + rng.randint(0, 5), y))

    sh = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).polygon(pts, fill=(28, 24, 18, 46))
    sh = sh.filter(ImageFilter.GaussianBlur(5))
    img.alpha_composite(sh, (3, 5))

    sheet = Image.new("RGBA", img.size, (0, 0, 0, 0))
    sd = ImageDraw.Draw(sheet)
    sd.polygon(pts, fill=paper_hex)
    if grid:
        for x in range(28, width - 8, 28):
            sd.line([(x, 16), (x, height - 4)], fill=(185, 174, 158, 52), width=1)
        for y in range(28, height - 8, 28):
            sd.line([(16, y), (width - 4, y)], fill=(185, 174, 158, 52), width=1)
    # Clip grid strictly to torn polygon
    mask = Image.new("L", img.size, 0)
    ImageDraw.Draw(mask).polygon(pts, fill=255)
    sheet.putalpha(mask)
    img.alpha_composite(sheet)
    return img


def sticker_data_url(motif: str, primary: str = "#f7c96e", accent: str = "#e67e6e", size: int = 72) -> str:
    return _to_data_url(make_sticker(motif, primary, accent, size))


def tape_data_url(color_hex: str = "#f3d58d", pattern: str = "stripe") -> str:
    return _to_data_url(make_washi_tape(color_hex, pattern))
