import numpy as np
import pandas as pd

from xmercato.models import minutes


def test_model_beats_last_season_on_noisy_minutes():
    rng = np.random.default_rng(1)
    rows = []
    for player in range(400):
        level = rng.uniform(500, 3000)
        for season in range(2012, 2024):
            m = float(np.clip(level + rng.normal(0, 700), 1, 3420))
            rows.append({"tm_id": player, "season": season, "minuti": m, "eta": 20 + season - 2012})
    table = pd.DataFrame(rows)
    coef, errors, n = minutes.evaluate(table, range(2015, 2019), range(2019, 2024))
    assert n > 1000
    assert errors["modello"] < errors["come l'anno scorso"]
    assert 0 < coef[1] < 1  # last season counts, but is regressed
