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


def _background(w: int = W, h: int = H) -> Image.Image:
    x = np.linspace(0, 1, w)[None, :, None]
    y = np.linspace(0, 1, h)[:, None, None]
    t = np.clip(0.75 * x + 0.25 * y, 0, 1)
    stops = np.array([NAVY, TEAL, GREEN], dtype=float)
    first = stops[0] + (stops[1] - stops[0]) * np.clip(t / 0.55, 0, 1)
    second = stops[1] + (stops[2] - stops[1]) * np.clip((t - 0.55) / 0.45, 0, 1)
    rgb = np.where(t < 0.55, first, second).astype(np.uint8)
    img = Image.fromarray(rgb, "RGB")
    draw = ImageDraw.Draw(img)
    draw.ellipse((w - 330, -170, w + 90, 250), outline=(64, 120, 108), width=3)
    draw.line((w - 120, 0, w - 120, h), fill=(60, 120, 100), width=2)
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


RW, RH = 1080, 1350  # portrait, the size social feeds show whole


def _fit(draw, text: str, size: int, width: int, bold: bool = False) -> str:
    """``text`` cut with an ellipsis so that it fits in ``width`` pixels."""
    font = _font(size, bold)
    if draw.textlength(text, font=font) <= width:
        return text
    while text and draw.textlength(text + "…", font=font) > width:
        text = text[:-1]
    return text.rstrip() + "…"


def team_report(
    club: str,
    subtitle: str,
    stats: list[tuple[str, str]],
    needs: list[tuple[str, str, list[tuple[str, str]]]],
    footer: str,
) -> bytes:
    """A club's market report as a PNG (1080x1350).

    ``stats``: up to four (label, value). ``needs``: up to three (role, why, candidates),
    each candidate a (name, detail) pair, up to three.
    """
    img = _background(RW, RH)
    draw = ImageDraw.Draw(img)
    draw.text((56, 48), "XMERCATO · REPORT DI MERCATO", font=_font(20, True), fill=MINT)
    title = _font(72, True)
    while draw.textlength(club, font=title) > RW - 200 and title.size > 40:
        title = _font(title.size - 4, True)
    draw.text((56, 82), club, font=title, fill=WHITE)
    draw.text((58, 172), _fit(draw, subtitle, 26, RW - 200), font=_font(26), fill=SOFT)
    width = (RW - 112 - 3 * 16) // 4
    for i, (label, value) in enumerate(stats[:4]):
        left = 56 + i * (width + 16)
        draw.rounded_rectangle((left, 226, left + width, 330), radius=14, fill=(28, 72, 70))
        draw.rectangle((left, 226, left + 5, 330), fill=MINT)
        draw.text((left + 18, 240), label.upper(), font=_font(14, True), fill=SOFT)
        draw.text((left + 18, 268), _fit(draw, value, 34, width - 30, True), font=_font(34, True),
                  fill=WHITE)  # fmt: skip
    y = 366
    draw.text((56, y), "Dove intervenire", font=_font(30, True), fill=WHITE)
    y += 52
    for k, (role, why, candidates) in enumerate(needs[:3], start=1):
        box_h = 92 + 44 * max(len(candidates[:3]), 1)
        draw.rounded_rectangle((56, y, RW - 56, y + box_h), radius=16, fill=(22, 60, 62))
        draw.ellipse((76, y + 20, 116, y + 60), fill=MINT)
        draw.text((96, y + 40), str(k), font=_font(22, True), fill=NAVY, anchor="mm")
        draw.text((134, y + 18), role, font=_font(28, True), fill=WHITE)
        draw.text((134, y + 56), _fit(draw, why, 18, RW - 230), font=_font(18), fill=SOFT)
        cy = y + 96
        for name, detail in candidates[:3]:
            draw.text((134, cy), _fit(draw, name, 22, 360, True), font=_font(22, True), fill=MINT)
            draw.text((510, cy + 2), _fit(draw, detail, 19, RW - 600), font=_font(19), fill=SOFT)
            cy += 44
        if not candidates:
            draw.text((134, cy), "nessun candidato in lista", font=_font(20), fill=SOFT)
        y += box_h + 22
    draw.text((56, RH - 64), _fit(draw, footer, 17, RW - 360), font=_font(17), fill=SOFT)
    draw.text((RW - 56, RH - 64), "xmercato.streamlit.app", font=_font(18, True), fill=MINT,
              anchor="ra")  # fmt: skip
    out = io.BytesIO()
    img.save(out, format="PNG", optimize=True)
    return out.getvalue()
