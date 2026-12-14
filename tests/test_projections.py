import numpy as np
import pandas as pd
import pytest

from xmercato.models import projections


def _table():
    rng = np.random.default_rng(0)
    rows = []
    for player in range(200):
        talent = rng.gamma(2.0, 0.1)  # true npxG per 90
        slot = "ATT" if player < 100 else "CC"
        talent = talent if slot == "ATT" else talent / 4
        for season in range(2015, 2022):
            minutes = int(rng.integers(300, 3000))
            rows.append(
                {"tm_id": player, "season": season, "minuti": minutes, "partite": minutes // 80,
                 "gol": 0, "assist": 0, "npxg": rng.poisson(talent * minutes / 90 * 3) / 3,
                 "xa": 0.0, "slot": slot, "eta": 26.0}
            )  # fmt: skip
    return projections.per90(pd.DataFrame(rows))


def test_regression_beats_last_season():
    table = _table()
    result = projections.evaluate(table, range(2018, 2022), "npxg", projections.Settings(k=900))
    err = projections.errors(result)
    assert err["Marcel"] < err["come l'anno scorso"]
    assert err["Marcel"] < err["media del ruolo"]


def test_huge_k_gives_the_role_average():
    table = _table()
    out = projections.project(table, 2021, "npxg", projections.Settings(k=1e9))
    assert out["proiezione"].to_numpy() == pytest.approx(out["media_ruolo"].to_numpy(), rel=1e-3)


def test_tune_returns_a_setting_from_the_grid():
    best, grid = projections.tune(_table(), range(2018, 2020), "npxg", ks=(0, 900), slopes=(0.0,))
    assert best.k in (0, 900)
    assert len(grid) == 2


def test_current_from_the_player_season_table():
    ps = pd.DataFrame(
        {"player_id": [1, 1, 1, 2], "season": [2023, 2024, 2025, 2025],
         "competition_id": ["IT1", "IT1", "IT1", "GB1"], "minuti": [2000, 2500, 1800, 3000],
         "gol": [10, 12, 8, 20], "assist": [3, 4, 2, 5],
         "posizione": ["Centre-Forward"] * 4}
    )  # fmt: skip
    players = pd.DataFrame(
        {"player_id": [1, 2], "sub_position": ["Centre-Forward"] * 2,
         "date_of_birth": ["1998-01-01", "1999-01-01"]}
    )  # fmt: skip
    out = projections.current(ps, players, 2026)
    assert list(out["tm_id"]) == [1]  # the Premier League player has no Serie A history
    assert out.loc[0, "minuti_base"] == 6300
    assert 0.3 < out.loc[0, "ga90"] < 0.8
