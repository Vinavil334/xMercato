"""A player's card as a PNG to share (1200x630, the size social networks preview).

Drawn with Pillow, which Streamlit already installs: no browser, no extra service.
"""

from __future__ import annotations

import io

import numpy as np
import pandas as pd
from PIL import Image, ImageDraw, ImageFont

W, H = 1200, 630
NAVY, TEAL, GREEN = (15, 42, 61), (15, 75, 69), (14, 138, 90)
WHITE, SOFT, MINT = (255, 255, 255), (211, 228, 222), (143, 227, 189)


def _font(size: int, bold: bool = False) -> ImageFont.ImageFont:
    for name in (
        "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
        if bold
        else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default(size=size)


def _background() -> Image.Image:
    x = np.linspace(0, 1, W)[None, :, None]
    y = np.linspace(0, 1, H)[:, None, None]
    t = np.clip(0.75 * x + 0.25 * y, 0, 1)
    stops = np.array([NAVY, TEAL, GREEN], dtype=float)
    first = stops[0] + (stops[1] - stops[0]) * np.clip(t / 0.55, 0, 1)
    second = stops[1] + (stops[2] - stops[1]) * np.clip((t - 0.55) / 0.45, 0, 1)
    rgb = np.where(t < 0.55, first, second).astype(np.uint8)
    img = Image.fromarray(rgb, "RGB")
    draw = ImageDraw.Draw(img)
    draw.ellipse((W - 330, -170, W + 90, 250), outline=(64, 120, 108), width=3)
    draw.line((W - 120, 0, W - 120, H), fill=(60, 120, 100), width=2)
    return img


def _bars(draw, box, values, labels, title, fmt) -> None:
    """A small bar chart, values 0..max, with a title and season labels."""
    x0, y0, x1, y1 = box
    draw.text((x0, y0), title, font=_font(20, True), fill=WHITE)
    top, bottom = y0 + 40, y1 - 28
    vals = [0.0 if pd.isna(v) else float(v) for v in values]
    peak = max(vals) or 1.0
    n = max(len(vals), 1)
    step = (x1 - x0) / n
    for i, (v, lab) in enumerate(zip(vals, labels, strict=True)):
        left = x0 + i * step + step * 0.18
        right = x0 + (i + 1) * step - step * 0.18
        h = (bottom - top) * v / peak
        draw.rounded_rectangle((left, bottom - h, right, bottom), radius=4, fill=MINT)
        draw.text(((left + right) / 2, bottom + 6), lab, font=_font(14), fill=SOFT, anchor="ma")
        if i == n - 1:
            draw.text(
                ((left + right) / 2, bottom - h - 6), fmt(v), font=_font(15, True), fill=WHITE,
                anchor="md",
            )  # fmt: skip


def player_card(
    name: str,
    subtitle: str,
    chips: list[str],
    stats: list[tuple[str, str]],
    seasons: pd.DataFrame,
) -> bytes:
    """PNG bytes. ``stats``: up to four (label, value); ``seasons`` as ``careers.by_season``."""
    img = _background()
    draw = ImageDraw.Draw(img)
    draw.text((56, 44), "XMERCATO · GIOCATORI", font=_font(18, True), fill=MINT)
    title = _font(64, True)
    while draw.textlength(name, font=title) > W - 140 and title.size > 36:
        title = _font(title.size - 4, True)
    draw.text((56, 74), name, font=title, fill=WHITE)
    draw.text((58, 152), subtitle, font=_font(26), fill=SOFT)
    x = 56
    for chip in chips:
        width = draw.textlength(chip, font=_font(18)) + 28
        draw.rounded_rectangle((x, 198, x + width, 232), radius=17, fill=(40, 90, 80))
        draw.text((x + 14, 205), chip, font=_font(18), fill=WHITE)
        x += width + 10
    for i, (label, value) in enumerate(stats[:4]):
        left = 56 + i * 272
        draw.rounded_rectangle((left, 262, left + 255, 362), radius=14, fill=(28, 72, 70))
        draw.rectangle((left, 262, left + 5, 362), fill=MINT)
        draw.text((left + 20, 274), label.upper(), font=_font(15, True), fill=SOFT)
        draw.text((left + 20, 300), value, font=_font(38, True), fill=WHITE)
    recent = seasons.tail(6)
    labels = [f"{int(s) % 100:02d}/{(int(s) + 1) % 100:02d}" for s in recent["stagione"]]
    if len(recent):
        _bars(draw, (56, 390, 560, 590), recent["quota_minuti"] * 100, labels,
              "Quota di minuti", lambda v: f"{v:.0f}%")  # fmt: skip
        _bars(draw, (620, 390, 1144, 590), recent["valore_fine"], labels,
              "Valore a fine stagione (mln)", lambda v: f"{v:.0f}")  # fmt: skip
    draw.text((W - 150, 50), "xmercato.streamlit.app", font=_font(16), fill=SOFT, anchor="rt")
    out = io.BytesIO()
    img.save(out, format="PNG", optimize=True)
    return out.getvalue()
