import numpy as np
import pandas as pd

from xmercato.models import aging


def _data(n=600, seed=0):
    """Values peak at 27: +10% a year before, -15% a year after."""
    rng = np.random.default_rng(seed)
    rows, players = [], []
    for pid in range(n):
        born = rng.integers(1985, 2004)
        players.append({"player_id": pid, "date_of_birth": f"{born}-03-01",
                        "sub_position": "Centre-Forward"})  # fmt: skip
        value = rng.uniform(1e6, 2e7)
        for season in range(2016, 2024):
            age = season - born
            value *= np.exp(0.10 if age < 27 else -0.15)
            rows.append({"player_id": pid, "season": season, "competition_id": "IT1",
                         "minuti": 2000, "gol": 5, "assist": 2, "partite_club": 38,
                         "valore_fine": value, "posizione": "Centre-Forward"})  # fmt: skip
    return pd.DataFrame(rows), pd.DataFrame(players)


def test_curves_find_the_peak_and_projection_follows():
    seasons, players = _data()
    curve = aging.curves(aging.deltas(seasons, players))
    att = curve[(curve["gruppo"] == "ATT") & (curve["misura"] == "valore")].set_index("eta")
    assert att.loc[22, "cambio"] > 0.05
    assert att.loc[31, "cambio"] < -0.1
    ahead = aging.project(curve, "ATT", 30, {"valore": 10.0, "ga90": 0.4, "quota": 0.6})
    assert list(ahead["avanti"]) == [1, 2, 3]
    assert ahead["valore"].is_monotonic_decreasing
    assert 0 <= ahead["quota"].min() <= ahead["quota"].max() <= 1


def test_curves_beat_unchanged_value_two_seasons_ahead():
    seasons, players = _data()
    check = aging.evaluate_value(seasons, players, 2021)
    assert check["giocatori"] > 100
    assert check["curve"] < check["uguale"]
