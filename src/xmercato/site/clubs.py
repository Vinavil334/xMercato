"""The colours of the clubs, and the flags drawn with them.

On the site colour belongs to the clubs: page, text and controls are neutral, so a coloured
shape always means a team. Plain colours and patterns only: no crests, sponsors or
manufacturers' marks.
"""

from __future__ import annotations

from dataclasses import dataclass

INK, PAPER = "#0d0f12", "#ffffff"


@dataclass(frozen=True)
class Kit:
    """``base`` and ``trim`` colours, ``pattern`` of the flag, ``field`` the flat colour used
    where text has to be read (``base`` if empty)."""

    base: str
    trim: str
    pattern: str = "solid"  # solid, stripes, halves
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


def distance(x: str, y: str) -> float:
    """How far apart two colours are; under about 110 they look alike side by side."""
    return sum((a - b) ** 2 for a, b in zip(rgb(x), rgb(y), strict=True)) ** 0.5


def pair(home: str, away: str) -> tuple[str, str]:
    """One flat colour for each side of a match, never two that look alike."""

    def options(k: Kit) -> list[str]:
        return [c for c in (k.base, k.trim, k.ground) if luminance(c) < 0.85] or [INK]

    first = options(kit(home))[0]
    others = [*options(kit(away)), "#8a8a8a"]
    return first, next((c for c in others if distance(first, c) > 110), others[-1])


def flag(club: str | None) -> str:
    """CSS ``background`` of a club's square: hard-edged bands of its two colours."""
    k = kit(club)
    if k.pattern == "stripes":
        return (
            f"linear-gradient(90deg,{k.base} 0 25%,{k.trim} 25% 50%,{k.base} 50% 75%,{k.trim} 75%)"
        )
    if k.pattern == "halves":
        return f"linear-gradient(90deg,{k.base} 50%,{k.trim} 50%)"
    return f"linear-gradient(90deg,{k.base} 75%,{k.trim} 75%)"


def solid(club: str | None) -> str:
    """One flat colour for a club, dark enough to show on the light page."""
    k = kit(club)
    return next((c for c in (k.base, k.trim, k.ground) if luminance(c) < 0.35), INK)


# How Italian names each Serie A club in a sentence ("l'Inter", "il Milan", "la Roma").
_THE = {
    "l’": {"Atalanta", "Empoli", "Inter", "Udinese"},
    "la ": {"Cremonese", "Fiorentina", "Juventus", "Lazio", "Roma", "Salernitana", "Sampdoria"},
    "lo ": {"Spezia"},
}


def the(club: str) -> str:
    """The club with its Italian article."""
    return next((a for a, names in _THE.items() if club in names), "il ") + club
