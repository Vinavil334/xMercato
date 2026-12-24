"""Images to share, in the site's look: a player's card and a club's transfer window.

Drawn with Pillow, which Streamlit already installs: no browser, no extra service.
"""

from __future__ import annotations

import io
from functools import cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from xmercato.site import clubs

GROUND, INK, MUTE = "#dde1e4", clubs.INK, "#474d55"
FONTS = Path(__file__).with_name("fonts")
SITE = "xmercato.streamlit.app"


@cache
def _display(size: int, width: int = 100) -> ImageFont.FreeTypeFont:
    font = ImageFont.truetype(str(FONTS / "Anybody.ttf"), size)
    font.set_variation_by_axes([width, 800])
    return font


@cache
def _text(size: int, weight: int = 500) -> ImageFont.FreeTypeFont:
    font = ImageFont.truetype(str(FONTS / "InstrumentSans.ttf"), size)
    font.set_variation_by_axes([100, weight])
    return font


def _span(text: str, room: int, tallest: int) -> ImageFont.FreeTypeFont:
    """The font that makes ``text`` as wide as ``room``: first by width, then by size."""
    for width in range(150, 49, -5):
        if _display(tallest, width).getlength(text) <= room:
            return _display(tallest, width)
    size = tallest
    while size > 20 and _display(size, 50).getlength(text) > room:
        size -= 2
    return _display(size, 50)


def _cut(text: str, font: ImageFont.FreeTypeFont, room: int) -> str:
    """``text`` shortened with an ellipsis to fit in ``room`` pixels."""
    if font.getlength(text) <= room:
        return text
    while text and font.getlength(text + "…") > room:
        text = text[:-1]
    return text.rstrip() + "…"


def _flags(draw: ImageDraw.ImageDraw, club: str, box: tuple[int, int, int, int]) -> None:
    """The club's square flag repeated along a band."""
    k = clubs.kit(club)
    left, top, right, bottom = box
    side = bottom - top
    parts = {"stripes": (0.25, 0.5, 0.75), "halves": (0.5,)}.get(k.pattern, (0.75,))
    for x in range(left, right, side):
        edges = [0, *parts, 1]
        for i, (a, b) in enumerate(zip(edges, edges[1:], strict=False)):
            color = k.trim if i % 2 else k.base
            draw.rectangle((x + a * side, top, x + b * side - 1, bottom - 1), fill=color)


def _frame(club: str, title: str, line: str, w: int, h: int, field: int) -> tuple:
    """The page with the club's field on top, the name across it and a band of flags."""
    img = Image.new("RGB", (w, h), GROUND)
    draw = ImageDraw.Draw(img)
    ground = clubs.kit(club).ground
    on = clubs.text_on(ground)
    draw.rectangle((0, 0, w, field), fill=ground)
    font = _span(title, w - 112, int(field * 0.62))
    draw.text((56, int(field * 0.46)), title, font=font, fill=on, anchor="lm")
    draw.text(
        (58, field - 44), _cut(line, _text(27), w - 116), font=_text(27), fill=on, anchor="lm"
    )
    _flags(draw, club, (0, field, w, field + 60))
    return img, draw


def _stats(draw, stats: list[tuple[str, str]], top: int, w: int, size: int) -> None:
    step = (w - 112) // max(len(stats), 1)
    for i, (label, value) in enumerate(stats):
        x = 56 + i * step
        draw.text((x, top), _cut(label, _text(24), step - 20), font=_text(24), fill=MUTE)
        font = _display(size, 100)
        while font.getlength(value) > step - 20 and font.size > 24:
            font = _display(font.size - 4, 75)
        draw.text((x - 2, top + 32), value, font=font, fill=INK)


def _png(img: Image.Image) -> bytes:
    out = io.BytesIO()
    img.save(out, format="PNG")
    return out.getvalue()


def player(name: str, club: str, line: str, stats: list[tuple[str, str]]) -> bytes:
    """A player's card, 1200x630 (what social networks preview). ``stats``: up to four."""
    w, h = 1200, 630
    img, draw = _frame(club, name, line, w, h, 330)
    _stats(draw, stats[:4], 428, w, 66)
    draw.text((56, h - 34), SITE, font=_text(22, 700), fill=INK, anchor="lm")
    return _png(img)


def club(
    name: str,
    line: str,
    stats: list[tuple[str, str]],
    needs: list[tuple[str, list[tuple[str, str]]]],
) -> bytes:
    """A club's window, 1080x1350 portrait. ``needs``: up to three (role, [(name, detail)])."""
    w, h = 1080, 1350
    img, draw = _frame(name, name, line, w, h, 320)
    _stats(draw, stats[:3], 416, w, 66)
    y = 590
    for role, names in needs[:3]:
        draw.rectangle((56, y, w - 56, y + 3), fill=INK)
        draw.text((54, y + 20), role, font=_display(38), fill=INK)
        for k, (who, detail) in enumerate(names[:3]):
            line_y = y + 84 + k * 40
            draw.text((56, line_y), _cut(who, _text(27, 700), 390), font=_text(27, 700), fill=INK)
            draw.text(
                (470, line_y + 2), _cut(detail, _text(24), w - 526), font=_text(24), fill=MUTE
            )
        y += 226
    draw.text((56, h - 44), SITE, font=_text(24, 700), fill=INK, anchor="lm")
    return _png(img)
