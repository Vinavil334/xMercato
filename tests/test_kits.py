from pathlib import Path

import pandas as pd

from xmercato import kits

ROSE = Path(__file__).resolve().parents[1] / "rose" / "serie_a_2026_27.csv"


def _contrast(a: str, b: str) -> float:
    x, y = sorted((kits.luminance(a), kits.luminance(b)))
    return (y + 0.05) / (x + 0.05)


def test_every_serie_a_club_has_a_kit():
    assert set(pd.read_csv(ROSE)["club"]) <= set(kits.CLUBS)


def test_header_text_is_readable_on_every_field():
    grounds = [k.ground for k in kits.CLUBS.values()]
    grounds += [k.ground for k, _ in kits.SECTIONS.values()]
    for color in grounds:
        assert _contrast(color, kits.text_on(color)) >= 4.5, color


def test_the_two_sides_of_a_match_never_look_alike():
    clubs = sorted(set(pd.read_csv(ROSE)["club"]))
    for home in clubs:
        for away in clubs:
            if home != away:
                a, b = (kits.rgb(c) for c in kits.pair(home, away))
                assert sum((x - y) ** 2 for x, y in zip(a, b, strict=True)) ** 0.5 > 90, (
                    home,
                    away,
                )


def test_shirt_escapes_the_name_and_unknown_clubs_get_a_plain_kit():
    assert "<b>" not in kits.shirt(kits.kit("Nessuno"), "<b>", "1")
    assert kits.kit("Nessuno") == kits.UNKNOWN
