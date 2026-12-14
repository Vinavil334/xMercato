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


def test_absences_enter_as_features():
    import numpy as np
    import pandas as pd

    from xmercato.models import minutes

    rng = np.random.default_rng(0)
    rows, missed = [], []
    for pid in range(400):
        out = rng.uniform(0, 0.6)
        for season in range(2015, 2022):
            m = max(0.0, 2800 * (1 - out) + rng.normal(0, 200))
            rows.append({"tm_id": pid, "season": season, "minuti": m, "eta": 22 + season - 2015})
            missed.append({"tm_id": pid, "season": season, "assente": out})
    table, missed = pd.DataFrame(rows), pd.DataFrame(missed)
    seasons = pd.DataFrame(
        {"player_id": [1, 1], "season": [2020, 2020], "competition_id": ["IT1", "GB1"],
         "convocazioni": [30, 5], "partite_club": [38, 38]}
    )  # fmt: skip
    share = minutes.absences(seasons)
    assert share["assente"].round(3).tolist() == [round(1 - 30 / 38, 3)]
    coef, err, n = minutes.evaluate(table, range(2018, 2020), range(2020, 2022), missed)
    assert len(coef) == 6 and n > 0
    assert err["con le assenze"] < err["modello"]  # here the absences do drive the minutes
