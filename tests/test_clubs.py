from pathlib import Path

import pandas as pd

from xmercato.site import clubs

ROSE = Path(__file__).resolve().parents[1] / "rose" / "serie_a_2026_27.csv"


def _contrast(a: str, b: str) -> float:
    x, y = sorted((clubs.luminance(a), clubs.luminance(b)))
    return (y + 0.05) / (x + 0.05)


def test_every_serie_a_club_has_a_kit():
    assert set(pd.read_csv(ROSE)["club"]) <= set(clubs.CLUBS)


def test_header_text_is_readable_on_every_field():
    for color in [k.ground for k in clubs.CLUBS.values()]:
        assert _contrast(color, clubs.text_on(color)) >= 4.5, color


def test_the_two_sides_of_a_match_never_look_alike():
    names = sorted(set(pd.read_csv(ROSE)["club"]))
    for home in names:
        for away in names:
            if home != away:
                a, b = (clubs.rgb(c) for c in clubs.pair(home, away))
                assert sum((x - y) ** 2 for x, y in zip(a, b, strict=True)) ** 0.5 > 90, (
                    home,
                    away,
                )


def test_an_unknown_club_gets_a_plain_flag():
    assert clubs.kit("Nessuno") == clubs.UNKNOWN
    assert "gradient" in clubs.flag("Nessuno")
