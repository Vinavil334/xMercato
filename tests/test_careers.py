import numpy as np
import pandas as pd

from xmercato.recommend import careers


def _seasons():
    rows = [
        # player 1: two seasons in Serie A, then moves mid-season
        (1, 2023, 10, "IT1", 30, 25, 2200, 38, 8, 3, 5e6, 8e6),
        (1, 2024, 10, "IT1", 15, 12, 1100, 19, 3, 1, 8e6, 12e6),
        (1, 2024, 20, "GB1", 15, 14, 1250, 19, 4, 2, 12e6, 15e6),
        (2, 2024, 30, "XX9", 5, 1, 200, 30, 0, 0, 1e6, 1e6),
        (3, 2015, 10, "IT1", 30, 30, 2700, 38, 1, 1, 1e6, 1e6),  # too old
    ]
    cols = ["player_id", "season", "club_id", "competition_id", "partite", "titolare", "minuti",
            "partite_club", "gol", "assist", "valore_inizio", "valore_fine"]  # fmt: skip
    return pd.DataFrame(rows, columns=cols)


CLUBS = pd.DataFrame({"club_id": [10, 20, 30], "name": ["Atalanta", "Arsenal", "Altro"]})
COMPS = pd.DataFrame({"competition_id": ["XX9"], "name": ["super-league"]})


def test_careers_rows_and_names():
    out = careers.careers(_seasons(), CLUBS, COMPS, pd.Series([1, 2, 3, np.nan]), since=2019)
    assert list(out.columns) == careers.COLUMNS
    assert len(out) == 4
    assert set(out["campionato"]) == {"Serie A", "Premier League", "Super League"}
    assert out.loc[out["tm_id"] == 1, "valore_fine"].tolist() == [8.0, 12.0, 15.0]


def test_by_season_adds_up_clubs():
    out = careers.careers(_seasons(), CLUBS, None, pd.Series([1]), since=2019)
    season = careers.by_season(out).set_index("stagione")
    assert season.loc[2024, "minuti"] == 2350
    assert season.loc[2024, "club"] == "Atalanta / Arsenal"
    assert season.loc[2024, "valore_fine"] == 15.0
    assert season.loc[2024, "ga90"] == 90 * 10 / 2350
    assert 0 < season.loc[2024, "quota_minuti"] <= 1


def test_similar_same_slot_nearest_first():
    players = pd.DataFrame(
        {
            "tm_id": [1, 2, 3, 4, 5],
            "slot": ["ATT", "ATT", "ATT", "ATT", "DC"],
            "eta": [24, 25, 33, 24, 24],
            "valore": [20, 22, 2, 20, 20],
            "quota_minuti": [0.7, 0.65, 0.2, np.nan, 0.7],
            "ga90": [0.5, 0.45, 0.1, 0.5, 0.05],
        }
    )
    out = careers.similar(players, 1, n=3)
    assert 5 not in set(out["tm_id"])
    assert out["tm_id"].tolist()[-1] == 3
    assert set(out["tm_id"].tolist()[:2]) == {2, 4}
    assert careers.similar(players, 99).empty
