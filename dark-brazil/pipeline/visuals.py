"""Procedural visuals: atmospheric backgrounds, chapter cards, quote cards and thumbnails.

These are the zero-cost default. Drop real images (public-domain archive photos, your own
footage stills, licensed stock) in episodes/<ep>/images/NN-*.jpg, where NN is the section
index, and the renderer uses them instead.
"""
from __future__ import annotations

import random
import textwrap
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

from common import FONTS

PALETTES = [
    ((6, 10, 12), (38, 62, 66)),    # drowned teal
    ((10, 6, 6), (78, 22, 20)),     # dried blood
    ((10, 9, 6), (70, 58, 36)),     # old sepia
    ((5, 7, 12), (30, 40, 70)),     # night blue
    ((8, 10, 6), (40, 56, 30)),     # jungle
]
RED = (200, 38, 38)
BONE = (232, 226, 214)


def font(key: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(FONTS[key], size)


def _fog(w: int, h: int, rng: random.Random) -> Image.Image:
    acc = None
    for octave, weight in ((6, 1.0), (14, 0.35), (40, 0.15)):
        small = Image.new("L", (octave, max(2, int(octave * h / w))))
        small.putdata([rng.randint(0, 255) for _ in range(small.width * small.height)])
        layer = small.resize((w, h), Image.BICUBIC).filter(ImageFilter.GaussianBlur(w / octave / 3))
        acc = layer if acc is None else Image.blend(acc, layer, weight)
    return acc


def _vignette(img: Image.Image, strength: float = 0.85) -> Image.Image:
    w, h = img.size
    mask = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(mask)
    d.ellipse((-w * 0.25, -h * 0.35, w * 1.25, h * 1.35), fill=255)
    mask = mask.filter(ImageFilter.GaussianBlur(min(w, h) / 5))
    dark = Image.new("RGB", (w, h), (0, 0, 0))
    return Image.composite(img, Image.blend(img, dark, strength), mask)


def background(w: int, h: int, seed: str, ghost_text: str = "", palette: int | None = None) -> Image.Image:
    rng = random.Random(seed)
    lo, hi = PALETTES[palette if palette is not None else rng.randrange(len(PALETTES))]
    fog = _fog(w, h, rng)
    img = Image.merge("RGB", [fog.point(lambda v, a=lo[i], b=hi[i]: int(a + (b - a) * min(1.0, (v / 210)) ** 1.25)) for i in range(3)])
    d = ImageDraw.Draw(img, "RGBA")
    # faint survey grid, like a case-file map
    step = w // 16
    for x in range(0, w, step):
        d.line([(x, 0), (x, h)], fill=(255, 255, 255, 9), width=1)
    for y in range(0, h, step):
        d.line([(0, y), (w, y)], fill=(255, 255, 255, 9), width=1)
    # contour-ish arcs
    cx, cy = rng.uniform(0.2, 0.8) * w, rng.uniform(0.2, 0.8) * h
    for r in range(step, w, step // 2):
        d.ellipse((cx - r, cy - r * 0.6, cx + r, cy + r * 0.6), outline=(255, 255, 255, 7), width=2)
    if ghost_text:
        # Pillow ignores alpha when drawing text, so draw on a mask and composite.
        f = font("serif_bold", int(min(w, h) * 0.42))
        mask = Image.new("L", (w, h), 0)
        md = ImageDraw.Draw(mask)
        tw = md.textlength(ghost_text, font=f)
        md.text((w - tw - w * 0.05, h - min(w, h) * 0.62), ghost_text, font=f, fill=22)
        img = Image.composite(Image.new("RGB", (w, h), BONE), img, mask)
    img = _vignette(img)
    grain = Image.effect_noise((w, h), 18).convert("RGB")
    return ImageChops.overlay(img, Image.blend(Image.new("RGB", (w, h), (128, 128, 128)), grain, 0.25))


def chapter_card(w: int, h: int, number: str, title: str, subtitle: str) -> Image.Image:
    # soft dark scrim on the left so the title reads over bright photos
    row = Image.new("L", (256, 1))
    row.putdata([int(200 * max(0.0, 1 - x / 180) ** 1.3) for x in range(256)])  # dark left, clear by ~70% width
    col = Image.new("L", (1, 256))
    col.putdata([int(255 * min(1.0, max(0.0, (y / 255 - 0.25) / 0.35))) for y in range(256)])  # lower part only
    alpha = ImageChops.multiply(row.resize((w, h), Image.BILINEAR), col.resize((w, h), Image.BILINEAR))
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    img.putalpha(alpha)
    d = ImageDraw.Draw(img)
    s = min(w, h) / 1080
    x = int(120 * s)
    y = int(h * 0.58)
    d.rectangle((x, y - int(70 * s), x + int(64 * s), y - int(64 * s)), fill=RED + (255,))
    if number:
        d.text((x, y - int(56 * s)), number.upper(), font=font("mono", int(26 * s)), fill=BONE + (200,))
    tf = font("serif_bold", int(76 * s))
    lines = textwrap.wrap(title, 28)
    for i, line in enumerate(lines):
        d.text((x + 3, y + i * int(88 * s) + 3), line, font=tf, fill=(0, 0, 0, 160))
        d.text((x, y + i * int(88 * s)), line, font=tf, fill=BONE + (255,))
    if subtitle:
        d.text((x, y + len(lines) * int(88 * s) + int(14 * s)), subtitle.upper(),
               font=font("mono", int(28 * s)), fill=(210, 200, 185, 220))
    return img


def quote_card(w: int, h: int, text: str) -> Image.Image:
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    s = min(w, h) / 1080
    f = font("mono", int(40 * s))
    lines = []
    for para in text.split(" / "):
        lines += textwrap.wrap(para, 46) or [""]
    lh = int(58 * s)
    bw = int(max(d.textlength(l, font=f) for l in lines) + 120 * s)
    bh = int(len(lines) * lh + 100 * s)
    bx, by = (w - bw) // 2, (h - bh) // 2
    d.rectangle((bx, by, bx + bw, by + bh), fill=(236, 228, 210, 236))
    d.rectangle((bx, by, bx + int(10 * s), by + bh), fill=RED + (255,))
    for i, l in enumerate(lines):
        d.text((bx + int(60 * s), by + int(50 * s) + i * lh), l, font=f, fill=(25, 22, 20, 255))
    return img


def title_card(w: int, h: int, title: str, kicker: str) -> Image.Image:
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    s = min(w, h) / 1080
    tf = font("serif_bold", int(96 * s))
    lines = textwrap.wrap(title, 22 if w >= h else 14)
    total = len(lines) * int(110 * s)
    y0 = (h - total) // 2
    kf = font("mono", int(28 * s))
    kw = d.textlength(kicker.upper(), font=kf)
    d.text(((w - kw) / 2, y0 - int(70 * s)), kicker.upper(), font=kf, fill=RED + (255,))
    for i, line in enumerate(lines):
        lw = d.textlength(line, font=tf)
        d.text(((w - lw) / 2, y0 + i * int(110 * s)), line, font=tf, fill=BONE + (255,))
    return img


def thumbnail(bg: Image.Image, text: str, accent: str, tag: str, out: Path) -> None:
    W, H = 1280, 720
    img = bg.resize((W, H)).convert("RGB")
    img = _vignette(img, 0.6)
    d = ImageDraw.Draw(img, "RGBA")
    d.rectangle((0, 0, W, 12), fill=RED)
    tag_f = font("mono", 30)
    d.rectangle((48, 52, 48 + d.textlength(tag.upper(), font=tag_f) + 32, 102), fill=(0, 0, 0, 190))
    d.text((64, 58), tag.upper(), font=tag_f, fill=BONE)
    words = text.upper().split()
    size = 150 if len(text) <= 14 else 124 if len(text) <= 22 else 104
    f = font("sans_bold", size)
    lines, cur = [], ""
    for wd in words:
        trial = f"{cur} {wd}".strip()
        if d.textlength(trial, font=f) > W - 120 and cur:
            lines.append(cur)
            cur = wd
        else:
            cur = trial
    lines.append(cur)
    y = H - 60 - len(lines) * int(size * 1.02)
    for line in lines:
        x = 56
        for wd in line.split():
            col = RED if accent and wd.strip(",.!?").lower() == accent.lower() else (255, 255, 255)
            for dx, dy in ((6, 6), (3, 3)):
                d.text((x + dx, y + dy), wd, font=f, fill=(0, 0, 0, 220))
            d.text((x, y), wd, font=f, fill=col)
            x += d.textlength(wd + " ", font=f)
        y += int(size * 1.02)
    img.save(out, quality=92)
