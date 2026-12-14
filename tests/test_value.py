import numpy as np
import pandas as pd

from xmercato.models import value


def _data(n=600, seed=0):
    rng = np.random.default_rng(seed)
    vals, ps, players = [], [], []
    for p in range(n):
        born = 1990 + rng.integers(0, 12)
        players.append(
            {"player_id": p, "date_of_birth": f"{born}-03-01", "sub_position": "Centre-Forward"}
        )
        v = float(rng.lognormal(14.5, 1.2))
        level = float(rng.uniform(0, 1))  # who plays keeps playing
        for year in range(2014, 2024):
            share = float(
                np.clip(level + rng.normal(0, 0.1), 0, 1)
            )  # share of minutes in season ``year``
            ps.append(
                {"player_id": p, "season": year, "competition_id": "IT1", "minuti": 3000 * share,
                 "gol": 5, "assist": 2, "partite_club": 38, "posizione": "Centre-Forward"}
            )  # fmt: skip
            age = year - born
            # Young players who played gain value by the next summer; older ones lose it.
            v *= np.exp(0.6 * share * (age < 24) - 0.08 * max(age - 28, 0) + rng.normal(0, 0.15))
            vals.append({"player_id": p, "date": f"{year + 1}-06-15", "market_value_in_eur": v})
    return pd.DataFrame(vals), pd.DataFrame(ps), pd.DataFrame(players)


def test_model_beats_age_only_baseline():
    vals, ps, players = _data()
    cases = value.snapshots(vals, ps, players, range(2015, 2023))
    assert len(cases) > 3000
    result = value.evaluate(cases, range(2015, 2020), range(2020, 2023)).set_index(
        ["metodo", "fascia"]
    )
    model = result.loc[("modello", "tutti"), "errore tipico %"]
    base = result.loc[("uguale, corretto per l'età", "tutti"), "errore tipico %"]
    assert model < base
