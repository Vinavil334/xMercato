import io

import pandas as pd
from PIL import Image

from xmercato import share_card


def test_player_card_is_a_1200x630_png():
    seasons = pd.DataFrame(
        {"stagione": [2023, 2024, 2025], "quota_minuti": [0.5, float("nan"), 0.7],
         "valore_fine": [10.0, 12.0, 15.0]}
    )  # fmt: skip
    png = share_card.player_card(
        "Un Nome Molto Lungo Per Vedere Se Si Restringe Bene",
        "Club",
        ["Centravanti", "24 anni"],
        [("Valore", "15 mln"), ("Minuti", "2.000")],
        seasons,
    )
    img = Image.open(io.BytesIO(png))
    assert img.format == "PNG" and img.size == (1200, 630)
    empty = share_card.player_card("X", "Y", [], [], seasons.iloc[:0])
    assert Image.open(io.BytesIO(empty)).size == (1200, 630)


def test_team_report_is_a_portrait_png():
    import io

    from PIL import Image

    from xmercato import share_card

    png = share_card.team_report(
        "Juventus",
        "Mercato di gennaio 2027",
        [
            ("Posizione attesa", "4°"),
            ("Punti attesi", "68"),
            ("Champions", "55%"),
            ("Indisponibili", "3"),
        ],
        [
            (
                "Terzino destro",
                "un solo titolare " * 20,
                [("Nome Lunghissimo " * 4, "Club · 24 anni")],
            )
        ],
        "nota",
    )
    assert Image.open(io.BytesIO(png)).size == (1080, 1350)
