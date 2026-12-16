import numpy as np
import pandas as pd

from xmercato.recommend import replacement

PLAYERS = pd.DataFrame(
    {
        "tm_id": [1, 2, 3, 4, 5],
        "giocatore": ["Bomber", "Gemello", "Diverso", "Compagno", "Caro"],
        "club": ["A", "B", "C", "A", "D"],
        "campionato": ["Serie A", "Liga", "Serie A", "Serie A", "Serie A"],
        "slot": ["ATT"] * 5,
        "eta": [27.0, 24.0, 30.0, 26.0, 25.0],
        "valore": [60.0, 12.0, 8.0, 20.0, 70.0],
        "quota_minuti": [0.9, 0.85, 0.3, 0.88, 0.9],
        "quota_titolare": [0.9, 0.8, 0.2, 0.85, 0.88],
        "gol90_a": [0.7, 0.65, 0.1, 0.68, 0.69],
        "assist90_a": [0.2, 0.18, 0.05, 0.2, 0.2],
        "ga90_previsti": [0.8, 0.75, 0.2, 0.8, 0.8],
    }
)


def test_the_twin_comes_first_and_teammates_are_left_out():
    out = replacement.find(PLAYERS, 1)
    assert out["tm_id"].iloc[0] in (2, 5)
    assert 4 not in set(out["tm_id"])  # same club
    assert out["tm_id"].iloc[-1] == 3


def test_budget_age_and_place_filter():
    out = replacement.find(PLAYERS, 1, max_value=30)
    assert list(out["tm_id"]) == [2, 3]
    assert list(replacement.find(PLAYERS, 1, max_value=30, where="serie_a")["tm_id"]) == [3]
    assert replacement.find(PLAYERS, 1, max_age=23).empty
    assert (out["somiglianza"] <= 100).all() and out["somiglianza"].iloc[0] > 50


def test_missing_numbers_are_left_out_not_imputed():
    players = PLAYERS.copy()
    players.loc[1, ["gol90_a", "assist90_a", "ga90_previsti"]] = np.nan
    out = replacement.find(players, 1)
    assert 2 in set(out["tm_id"])  # compared on minutes and starts only
