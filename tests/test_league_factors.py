import numpy as np
import pandas as pd

from xmercato.models import league_factors


def _seasons(n=400, seed=0):
    """Players with a true rate; the Dutch league inflates G+A by 1.6, plus noise."""
    rng = np.random.default_rng(seed)
    rows = []
    for pid in range(n):
        rate = rng.uniform(0.1, 0.6)
        path = rng.choice(["stay", "in", "out", "nl"])
        leagues = {
            "stay": ["IT1"] * 4,
            "in": ["NL1", "NL1", "IT1", "IT1"],
            "out": ["IT1", "IT1", "NL1", "NL1"],
            "nl": ["NL1"] * 4,
        }[path]
        for k, lg in enumerate(leagues):
            minutes = 2000
            mult = 1.6 if lg == "NL1" else 1.0
            ga = rng.poisson(rate * mult * minutes / 90)
            rows.append((pid, 2018 + k, lg, minutes, ga, 0))
    return pd.DataFrame(
        rows, columns=["player_id", "season", "competition_id", "minuti", "gol", "assist"]
    )


def test_recovers_the_league_factor():
    factors = league_factors.fit(_seasons(), range(2019, 2022)).set_index("competition_id")
    assert factors.loc["IT1", "fattore"] == 1.0
    assert 1 / 1.6 * 0.85 < factors.loc["NL1", "fattore"] < 1 / 1.6 * 1.25
    assert factors.loc["NL1", "spostamenti"] > 50


def test_factors_help_out_of_sample():
    later = _seasons(seed=2)
    later = later.assign(player_id=later["player_id"] + 10_000, season=later["season"] + 3)
    data = pd.concat([_seasons(seed=1), later], ignore_index=True)
    check = league_factors.evaluate(data, range(2019, 2022), [2023])
    assert check["arrivi"] > 50
    assert check["errore_con"] < check["errore_senza"]
