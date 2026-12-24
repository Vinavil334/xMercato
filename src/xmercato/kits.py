"""The shirts: colours of each club and section, and the drawings that use them.

The look of the site is built on football shirts. Each section of the site has its own kit
and every club its own, so a page about a club wears the club's colours. Plain colours and
patterns only: no crests, sponsors or manufacturers' marks.
"""

from __future__ import annotations

from base64 import b64encode
from dataclasses import dataclass
from functools import cache
from html import escape

INK, PAPER = "#111111", "#ffffff"


@dataclass(frozen=True)
class Kit:
    """``base`` and ``trim`` colours, ``pattern`` of the fabric, ``letters`` of the number.

    ``field`` is the flat colour behind the shirt in a page header.
    """

    base: str
    trim: str
    pattern: str = "solid"  # solid, stripes, halves, hoops
    letters: str = PAPER
    field: str = ""

    @property
    def ground(self) -> str:
        return self.field or self.base


def _s(base: str, trim: str = INK, letters: str = PAPER, field: str = "") -> Kit:
    return Kit(base, trim, "stripes", letters, field)


CLUBS: dict[str, Kit] = {
    # Serie A, this season and the recent ones
    "Atalanta": _s("#1e5bb8"),
    "Bologna": _s("#b3202c", "#16294a"),
    "Cagliari": Kit("#b3122d", "#12305f", "halves", field="#12305f"),
    "Como": Kit("#1c62c4", "#ffffff", field="#0c2c5e"),
    "Cremonese": _s("#c8102e", "#a3a7ab"),
    "Empoli": Kit("#0f5fc0", "#ffffff", field="#0a3570"),
    "Fiorentina": Kit("#5b2b8a", "#ffffff", field="#c4a3e6"),
    "Frosinone": Kit("#ffd400", "#0a4ea2", letters="#0a4ea2", field="#0a4ea2"),
    "Genoa": Kit("#b01c2e", "#10284d", "halves", field="#10284d"),
    "Inter": _s("#0b5cc4"),
    "Juventus": _s("#ffffff", INK, "#ffd23f", INK),
    "Lazio": Kit("#8fd0f5", "#ffffff", letters="#0f2747", field="#0f2747"),
    "Lecce": _s("#ffd200", "#cf1530", PAPER, "#ffd200"),
    "Milan": _s("#d3122b"),
    "Monza": Kit("#d5102b", "#ffffff", field="#2a2a2a"),
    "Napoli": Kit("#129ddf", "#ffffff", field="#0b2f6b"),
    "Parma": Kit("#ffffff", "#ffd400", letters=INK, field="#1b3f94"),
    "Pisa": _s("#0b4da2"),
    "Roma": Kit("#8e1f2f", "#f0a51a", letters="#f7b733", field="#f0a51a"),
    "Salernitana": Kit("#7a1a2b", "#ffffff", field="#d9b36c"),
    "Sampdoria": Kit("#1457b0", "#ffffff", field="#c8102e"),
    "Sassuolo": _s("#0b9a4d"),
    "Spezia": Kit("#ffffff", INK, letters=INK, field="#3a3a3a"),
    "Torino": Kit("#7d1f2c", "#ffffff", field="#d8b26a"),
    "Udinese": _s("#ffffff", INK, "#ffd23f", "#4a4a4a"),
    "Venezia": Kit("#161616", "#e8752a", letters="#e8752a", field="#e8752a"),
    "Verona": Kit("#123a8c", "#ffd100", letters="#ffd100", field="#ffd100"),
    # Premier League (names as in football-data.co.uk)
    "Arsenal": Kit("#dc0a17", "#ffffff"),
    "Aston Villa": Kit("#7a1b3d", "#9ccbee"),
    "Bournemouth": _s("#d71a21"),
    "Brentford": _s("#e30613", "#ffffff", INK),
    "Brighton": _s("#1257b8", "#ffffff", "#ffd23f"),
    "Burnley": Kit("#7a1b3d", "#9ccbee"),
    "Chelsea": Kit("#1140a8", "#ffffff"),
    "Coventry": Kit("#7cc3ec", "#ffffff", letters=INK),
    "Crystal Palace": _s("#1b458f", "#c4122e"),
    "Everton": Kit("#174fb5", "#ffffff"),
    "Fulham": Kit("#ffffff", INK, letters=INK),
    "Hull": _s("#f5971d"),
    "Ipswich": Kit("#2355b5", "#ffffff"),
    "Leeds": Kit("#ffffff", "#ffcd00", letters="#1d428a"),
    "Leicester": Kit("#1354bd", "#fdbe11"),
    "Liverpool": Kit("#c8102e", "#ffffff"),
    "Man City": Kit("#7cbde8", "#ffffff", letters="#1c2c5b"),
    "Man United": Kit("#d81920", INK),
    "Middlesbrough": Kit("#d71920", "#ffffff"),
    "Newcastle": _s("#ffffff", INK, "#ffd23f"),
    "Nott'm Forest": Kit("#dd0000", "#ffffff"),
    "Southampton": _s("#d71920", "#ffffff", INK),
    "Sunderland": _s("#dd1a2e", "#ffffff", INK),
    "Tottenham": Kit("#ffffff", "#132257", letters="#132257"),
    "West Ham": Kit("#7a263a", "#8ecdf0"),
    "Wolves": Kit("#fdb913", INK, letters=INK),
    # Liga
    "Alaves": _s("#1256b4", "#ffffff", "#ffd23f"),
    "Ath Bilbao": _s("#e0202a", "#ffffff", INK),
    "Ath Madrid": _s("#cb3524", "#ffffff", "#1d3a8a"),
    "Barcelona": _s("#a50044", "#154a9e", "#ffd23f"),
    "Betis": _s("#0b9a55", "#ffffff", INK),
    "Celta": Kit("#8ac3ee", "#ffffff", letters=INK),
    "Elche": Kit("#ffffff", "#0b8a45", letters="#0b8a45"),
    "Espanol": _s("#1a74c4", "#ffffff", INK),
    "Getafe": Kit("#1a55b5", "#ffffff"),
    "Girona": _s("#d81e2c", "#ffffff", INK),
    "La Coruna": _s("#1f6fc4", "#ffffff", INK),
    "Levante": _s("#a51c3a", "#17479e"),
    "Mallorca": Kit("#d8182a", INK),
    "Osasuna": Kit("#c8142a", "#14295a"),
    "Oviedo": Kit("#1a55b5", "#ffffff"),
    "Real Madrid": Kit("#ffffff", "#c9a44a", letters=INK),
    "Santander": Kit("#ffffff", "#0b8a45", letters=INK),
    "Sevilla": Kit("#ffffff", "#d4021d", letters="#d4021d"),
    "Sociedad": _s("#1a5cb8", "#ffffff", INK),
    "Valencia": Kit("#ffffff", INK, letters=INK),
    "Vallecano": Kit("#ffffff", "#e0202a", letters="#e0202a"),
    "Villarreal": Kit("#ffe14d", "#1b4f9c", letters="#1b4f9c"),
    # Bundesliga
    "Augsburg": Kit("#ffffff", "#ba3733", letters="#ba3733"),
    "Bayern Munich": Kit("#dc052d", "#ffffff"),
    "Dortmund": Kit("#fde100", INK, letters=INK),
    "Ein Frankfurt": Kit("#1a1a1a", "#e1000f"),
    "FC Koln": Kit("#ffffff", "#e8112d", letters="#e8112d"),
    "Freiburg": Kit("#c8102e", INK),
    "Hamburg": Kit("#ffffff", "#d4151f", letters="#0a57a4"),
    "Heidenheim": Kit("#e2001a", "#1f4fa3"),
    "Hoffenheim": Kit("#1c63b7", "#ffffff"),
    "Leverkusen": Kit("#dd2020", INK),
    "M'gladbach": Kit("#ffffff", "#0c8a43", letters=INK),
    "Mainz": Kit("#d5202e", "#ffffff"),
    "RB Leipzig": Kit("#ffffff", "#dd0741", letters="#dd0741"),
    "Schalke 04": Kit("#0b55a5", "#ffffff"),
    "St Pauli": Kit("#5a3a28", "#ffffff"),
    "Stuttgart": Kit("#ffffff", "#e32219", letters="#e32219"),
    "Union Berlin": Kit("#d8101f", "#ffd23f"),
    "Werder Bremen": Kit("#1d9053", "#ffffff"),
    "Wolfsburg": Kit("#65b32e", "#ffffff"),
    # Ligue 1
    "Angers": _s("#ffffff", INK, "#ffd23f"),
    "Auxerre": Kit("#ffffff", "#1c5fb0", letters="#1c5fb0"),
    "Brest": Kit("#e0202a", "#ffffff"),
    "Le Havre": Kit("#7cc3ec", "#14295a", letters="#14295a"),
    "Lens": _s("#dd1a22", "#ffd200", INK),
    "Lille": Kit("#d8202e", "#1f2a5a"),
    "Lorient": Kit("#f58113", INK, letters=INK),
    "Lyon": Kit("#ffffff", "#d8202e", letters="#1b3f94"),
    "Marseille": Kit("#ffffff", "#2faee0", letters="#2faee0"),
    "Metz": Kit("#7a1f33", "#ffffff"),
    "Monaco": Kit("#ffffff", "#e3001b", "halves", letters=INK),
    "Montpellier": Kit("#1d3f7c", "#f26a21"),
    "Nantes": _s("#ffe300", "#0b8a45", INK),
    "Nice": _s("#d5101e"),
    "Paris FC": Kit("#17306b", "#ffffff"),
    "Paris SG": Kit("#12305f", "#da291c"),
    "Reims": Kit("#e0202a", "#ffffff"),
    "Rennes": Kit("#e0202a", INK),
    "St Etienne": Kit("#0b9a4d", "#ffffff"),
    "Strasbourg": Kit("#1d8fdc", "#ffffff"),
    "Toulouse": Kit("#5a2d86", "#ffffff"),
}
UNKNOWN = Kit("#8a8a8a", "#ffffff")

# Each section of the site: its colour field, its shirt and the number on its back.
SECTIONS: dict[str, tuple[Kit, str]] = {
    "Campionato": (Kit("#ffffff", "#0b50d8", letters="#0b50d8", field="#0b50d8"), "1"),
    "Mercato": (Kit("#ffc61a", INK, letters=INK, field="#d92b14"), "9"),
    "Giocatori": (Kit("#111111", "#ffc61a", letters="#ffc61a", field="#ffc61a"), "10"),
    "Giochi": (Kit("#ff9dbb", INK, "stripes", field="#ff9dbb"), "12"),  # the crowd
}
# The traditional shirt number of each position.
SLOT_NUMBER = {
    "POR": "1", "TD": "2", "TS": "3", "DC": "5", "ALI": "7", "CC": "8", "ATT": "9", "TRQ": "10",
}  # fmt: skip


def kit(club: str | None) -> Kit:
    return CLUBS.get(club or "", UNKNOWN)


def rgb(color: str) -> tuple[int, int, int]:
    return tuple(int(color[i : i + 2], 16) for i in (1, 3, 5))


def luminance(color: str) -> float:
    """Relative luminance, as in the WCAG contrast formula."""
    parts = [c / 255 for c in rgb(color)]
    r, g, b = (c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in parts)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def text_on(color: str) -> str:
    """Black or white, whichever reads better on ``color``."""
    light = luminance(color)
    return PAPER if 1.05 / (light + 0.05) >= (light + 0.05) / 0.0561 else INK


def pair(home: str, away: str) -> tuple[str, str]:
    """One flat colour for each side of a match, never two that look alike."""

    def options(k: Kit) -> list[str]:
        return [c for c in (k.base, k.trim, k.ground) if luminance(c) < 0.85] or [INK]

    def far(x: str, y: str) -> float:
        return sum((a - b) ** 2 for a, b in zip(rgb(x), rgb(y), strict=True)) ** 0.5

    first = options(kit(home))[0]
    others = [*options(kit(away)), "#8a8a8a"]
    return first, next((c for c in others if far(first, c) > 110), others[-1])


BODY = (
    "M104 20 Q150 46 196 20 L246 42 L294 112 L246 142 L230 120 L232 302 Q150 314 68 302 "
    "L70 120 L54 142 L6 112 L54 42 Z"
)


def _fabric(k: Kit) -> str:
    fill = f'<rect width="300" height="320" fill="{k.base}"/>'
    if k.pattern == "stripes":
        fill += "".join(
            f'<rect x="{x}" width="27" height="320" fill="{k.trim}"/>' for x in range(0, 300, 54)
        )
    elif k.pattern == "halves":
        fill += f'<rect x="150" width="150" height="320" fill="{k.trim}"/>'
    elif k.pattern == "hoops":
        fill += "".join(
            f'<rect y="{y}" width="300" height="32" fill="{k.trim}"/>' for y in range(32, 320, 64)
        )
    return fill


def _img(svg: str, css: str, alt: str = "") -> str:
    """An SVG as an ``<img>``: Streamlit strips inline SVG from ``st.html``."""
    code = b64encode(svg.replace("<svg ", '<svg xmlns="http://www.w3.org/2000/svg" ', 1).encode())
    return (
        f'<img class="{css}" alt="{escape(alt)}" src="data:image/svg+xml;base64,{code.decode()}">'
    )


def shirt(k: Kit, name: str = "", number: str = "") -> str:
    """The back of a shirt, cut out like a sticker, with ``name`` and ``number`` on it."""
    svg = (
        f'<svg viewBox="-8 4 316 320"><defs><clipPath id="b"><path d="{BODY}"/></clipPath></defs>'
        f'<path d="{BODY}" fill="#fff" stroke="#fff" stroke-width="16" stroke-linejoin="round"/>'
        f'<g clip-path="url(#b)">{_fabric(k)}'
        f'<path d="M0 86 L60 158 L30 170 L-20 120Z M300 86 L240 158 L270 170 L320 120Z" fill="{k.trim}"/>'
        '<path d="M70 120 Q92 210 70 320 L40 320 V120Z M230 120 Q214 210 226 320 L260 320 V120Z '
        'M150 262 Q190 286 232 268 V320 H120Z" fill="#000" opacity=".14"/></g>'
        f'<path d="M104 20 Q150 46 196 20" fill="none" stroke="{k.trim}" stroke-width="11"/>'
        f'<path d="{BODY}" fill="none" stroke="#111" stroke-width="2.5" stroke-linejoin="round"/></svg>'
    )
    # On two-colour fabric the letters get an outline in whichever colour contrasts with them.
    outline = "transparent"
    if k.pattern != "solid":
        light = luminance(k.letters) > 0.18
        outline = min((k.base, k.trim, INK), key=luminance) if light else PAPER
    size = min(11.5, 100 / max(len(name), 1))  # in hundredths of the shirt's width
    style = f"color:{k.letters};--xm-edge:{outline}"
    return (
        f'<div class="xm-shirt" style="{style}">{_img(svg, "xm-cloth")}'
        f'<span class="xm-name" style="font-size:{size:.1f}cqw">{escape(name)}</span>'
        f'<span class="xm-number{" long" if len(number) > 2 else ""}">{escape(number)}</span></div>'
    )


@cache
def mini(club: str) -> str:
    """A thumbnail shirt, used next to the club's name in lists."""
    k = kit(club)
    if k.pattern == "stripes":
        extra = "".join(f'<path d="M{x} 3v19h2.4V3z" fill="{k.trim}"/>' for x in (6, 10.8, 15.6))
    elif k.pattern == "halves":
        extra = f'<path d="M12 4v18h6V9l3 1 2-4-6-4z" fill="{k.trim}"/>'
    else:
        extra = f'<path d="M8 2q4 3 8 0l-1.5 4h-5z" fill="{k.trim}"/>'
    edge = "M8 2q4 3 8 0l5 2.5 2 4.5-4 2-1-1v12H6V10l-1 1-4-2 2-4.5z"
    return _img(
        f'<svg viewBox="0 0 24 24"><path d="{edge}" fill="{k.base}"/>{extra}'
        f'<path d="{edge}" fill="none" stroke="#777" stroke-width=".9"/></svg>',
        "xm-mini",
    )


def plain(k: Kit) -> str:
    """A small shirt for the pitch drawing, with room for a number."""
    return _img(
        f'<svg viewBox="-8 4 316 320"><path d="{BODY}" fill="{k.base}" stroke="#fff" '
        f'stroke-width="16"/><path d="M104 20 Q150 46 196 20" fill="none" stroke="{k.trim}" '
        'stroke-width="24"/></svg>',
        "xm-cloth",
    )
