"""A player's card as a PNG to share (1200x630, the size social networks preview).

Drawn with Pillow, which Streamlit already installs: no browser, no extra service.
"""

from __future__ import annotations

import io
from functools import cache
from pathlib import Path

import pandas as pd
from PIL import Image, ImageDraw, ImageFont

from xmercato import kits

W, H = 1200, 630
WHITE, SOFT, INK = (255, 255, 255), (208, 208, 208), (17, 17, 17)
YELLOW, RED = (255, 198, 26), (217, 43, 20)
FONTS = Path(__file__).with_name("fonts")


@cache
def _font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    name = "SofiaSansExtraCondensed-Black.ttf" if bold else "SofiaSans-Regular.ttf"
    return ImageFont.truetype(str(FONTS / name), size)


# The shirt of ``kits.BODY``, its curves reduced to a few points.
_SHIRT = [
    (104, 20), (127, 30), (150, 33), (173, 30), (196, 20), (246, 42), (294, 112), (246, 142),
    (230, 120), (232, 302), (150, 308), (68, 302), (70, 120), (54, 142), (6, 112), (54, 42),
]  # fmt: skip


def _shirt(k: kits.Kit, width: int, number: str = "", name: str = "") -> Image.Image:
    """The back of a shirt with a white cut-out edge, on a transparent ground."""
    big = 900  # drawn large, then reduced: smooth edges
    f = big / 316

    def at(points):
        return [((x + 8) * f, (y - 4) * f) for x, y in points]

    fabric = Image.new("RGB", (big, big), k.base)
    draw = ImageDraw.Draw(fabric)
    if k.pattern == "stripes":
        for x in range(0, 300, 54):
            draw.rectangle([*at([(x, 0)])[0], *at([(x + 27, 330)])[0]], fill=k.trim)
    elif k.pattern == "halves":
        draw.rectangle([*at([(150, 0)])[0], big, big], fill=k.trim)
    draw.line(at(_SHIRT[:5]), fill=k.trim, width=int(22 * f), joint="curve")
    mask = Image.new("L", (big, big), 0)
    ImageDraw.Draw(mask).polygon(at(_SHIRT), fill=255)
    out = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    edge = ImageDraw.Draw(out)
    edge.line(at([*_SHIRT, *_SHIRT[:2]]), fill=WHITE, width=int(15 * f), joint="curve")
    out.paste(fabric, (0, 0), mask)
    outline = INK if kits.luminance(k.letters) > 0.18 else kits.PAPER
    stroke = 0 if k.pattern == "solid" else 14
    for text, y, size in ((name.upper(), 78, 110), (number, 178, 470)):
        font = _font(size, True)
        while edge.textlength(text, font=font) > 420 and size > 40:
            size -= 10
            font = _font(size, True)
        edge.text(
            (at([(150, y)])[0]), text, font=font, fill=k.letters, anchor="mm",
            stroke_width=min(stroke, size // 12), stroke_fill=outline,
        )  # fmt: skip
    return out.resize((width, width), Image.LANCZOS)


def _background(club: str, w: int, h: int, top: int) -> tuple[Image.Image, tuple[int, int, int]]:
    """Black page with the club's colour field, ``top`` pixels high; also the text colour."""
    field = kits.kit(club).ground
    on = kits.rgb(kits.text_on(field))
    band = tuple(round(0.85 * a + 0.15 * b) for a, b in zip(kits.rgb(field), on, strict=True))
    img = Image.new("RGB", (w, h), INK)
    draw = ImageDraw.Draw(img)
    draw.rectangle((0, 0, w, top), fill=field)
    slant = top * 0.29
    for left, right in ((w - 400, w - 190), (w - 160, w - 100), (w - 70, w + 200)):
        draw.polygon([(left + slant, 0), (right + slant, 0), (right, top), (left, top)], fill=band)
    return img, on


def _paste(img: Image.Image, shirt: Image.Image, x: int, y: int) -> None:
    turned = shirt.rotate(-4, resample=Image.BICUBIC, expand=True)
    img.paste(turned, (x, y), turned)


def _stats(draw, stats, left: int, top: int, width: int, size: int) -> None:
    """The scoreboard row: label over figure, cells split by a thin rule."""
    for i, (label, value) in enumerate(stats):
        x = left + i * width
        if i:
            draw.line((x - 18, top, x - 18, top + 92), fill=(70, 70, 70), width=2)
        draw.text((x, top), _fit(draw, label, 20, width - 30), font=_font(20), fill=SOFT)
        draw.text((x, top + 28), _fit(draw, value, size, width - 30, True),
                  font=_font(size, True), fill=WHITE)  # fmt: skip


def _bars(draw, box, values, labels, title, fmt) -> None:
    """A small bar chart, values 0..max, with a title and season labels."""
    x0, y0, x1, y1 = box
    draw.text((x0, y0), title, font=_font(20), fill=SOFT)
    top, bottom = y0 + 50, y1 - 28
    vals = [0.0 if pd.isna(v) else float(v) for v in values]
    peak = max(vals) or 1.0
    n = max(len(vals), 1)
    step = (x1 - x0) / n
    for i, (v, lab) in enumerate(zip(vals, labels, strict=True)):
        left = x0 + i * step + step * 0.18
        right = x0 + (i + 1) * step - step * 0.18
        h = (bottom - top) * v / peak
        draw.rectangle((left, bottom - h, right, bottom), fill=YELLOW)
        draw.text(((left + right) / 2, bottom + 6), lab, font=_font(17), fill=SOFT, anchor="ma")
        if i == n - 1:
            draw.text(
                ((left + right) / 2, bottom - h - 6), fmt(v), font=_font(28, True), fill=WHITE,
                anchor="md",
            )  # fmt: skip


def player_card(
    name: str,
    subtitle: str,
    chips: list[str],
    stats: list[tuple[str, str]],
    seasons: pd.DataFrame,
    number: str = "",
) -> bytes:
    """PNG bytes. ``subtitle`` is the club, ``number`` goes on its shirt;
    ``stats``: up to four (label, value); ``seasons`` as ``careers.by_season``."""
    img, on = _background(subtitle, W, H, 270)
    draw = ImageDraw.Draw(img)
    title = _font(118, True)
    while draw.textlength(name.upper(), font=title) > W - 400 and title.size > 44:
        title = _font(title.size - 4, True)
    draw.text((52, 118), name.upper(), font=title, fill=on, anchor="lm")
    draw.text((56, 42), _fit(draw, subtitle, 28, W - 460), font=_font(28), fill=on, anchor="lm")
    draw.text((56, 210), _fit(draw, " · ".join(chips), 24, W - 440), font=_font(24), fill=on,
              anchor="lm")  # fmt: skip
    _paste(img, _shirt(kits.kit(subtitle), 258, number, name.split()[-1]), W - 312, 2)
    _stats(draw, stats[:4], 56, 296, 278, 58)
    recent = seasons.tail(6)
    labels = [f"{int(s) % 100:02d}/{(int(s) + 1) % 100:02d}" for s in recent["stagione"]]
    if len(recent):
        _bars(draw, (56, 418, 560, 600), recent["quota_minuti"] * 100, labels,
              "Quota di minuti", lambda v: f"{v:.0f}%")  # fmt: skip
        _bars(draw, (620, 418, 1144, 600), recent["valore_fine"], labels,
              "Valore a fine stagione (mln)", lambda v: f"{v:.0f}")  # fmt: skip
    draw.text((W - 24, H - 10), "xmercato.streamlit.app", font=_font(16), fill=SOFT, anchor="rb")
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
    img, on = _background(club, RW, RH, 330)
    draw = ImageDraw.Draw(img)
    draw.text((56, 60), "Report di mercato", font=_font(28), fill=on, anchor="lm")
    title = _font(170, True)
    while draw.textlength(club.upper(), font=title) > RW - 440 and title.size > 40:
        title = _font(title.size - 4, True)
    draw.text((52, 162), club.upper(), font=title, fill=on, anchor="lm")
    draw.text((56, 262), _fit(draw, subtitle, 25, RW - 430), font=_font(25), fill=on, anchor="lm")
    _paste(img, _shirt(kits.kit(club), 300, "", club), RW - 350, 10)
    _stats(draw, stats[:4], 56, 364, (RW - 112) // 4, 62)
    y = 492
    draw.text((56, y), "Dove intervenire", font=_font(52, True), fill=WHITE)
    y += 72
    for k, (role, why, candidates) in enumerate(needs[:3], start=1):
        draw.line((56, y, RW - 56, y), fill=WHITE, width=4)
        draw.rectangle((56, y + 18, 108, y + 76), fill=RED)
        draw.text((82, y + 48), str(k), font=_font(48, True), fill=WHITE, anchor="mm")
        draw.text((132, y + 12), role, font=_font(44, True), fill=WHITE)
        draw.text((132, y + 62), _fit(draw, why, 20, RW - 190), font=_font(20), fill=SOFT)
        cy = y + 102
        for name, detail in candidates[:3]:
            draw.text((132, cy), _fit(draw, name, 32, 350, True), font=_font(32, True), fill=YELLOW)
            draw.text((500, cy + 7), _fit(draw, detail, 20, RW - 556), font=_font(20), fill=SOFT)
            cy += 40
        if not candidates:
            draw.text((132, cy), "nessun candidato in lista", font=_font(20), fill=SOFT)
        y += 242
    draw.text((56, RH - 64), _fit(draw, footer, 17, RW - 360), font=_font(17), fill=SOFT)
    draw.text((RW - 56, RH - 64), "xmercato.streamlit.app", font=_font(24, True), fill=WHITE,
              anchor="ra")  # fmt: skip
    out = io.BytesIO()
    img.save(out, format="PNG", optimize=True)
    return out.getvalue()
