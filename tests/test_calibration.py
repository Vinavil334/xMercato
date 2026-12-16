import numpy as np
import pandas as pd

from xmercato.evaluation import calibration


def test_a_calibrated_forecast_sits_on_the_diagonal():
    rng = np.random.default_rng(0)
    p = rng.dirichlet([2, 1.5, 1.5], size=4000)
    outcome = pd.Series([["1", "X", "2"][rng.choice(3, p=row)] for row in p])
    table = calibration.reliability(p, outcome)
    assert (table["n"] > 0).all()
    assert np.allclose(table["previsto"], table["accaduto"], atol=0.05)


def test_by_matchday_cumulates_the_hits():
    games = pd.DataFrame(
        {
            "utc": ["2026-12-01T15:00Z", "2026-12-02T15:00Z", "2026-12-09T15:00Z"],
            "previsto": ["1", "X", "2"],
            "esito": ["1", "1", "2"],
            "p_home_book": [0.5, 0.5, 0.2],
            "p_draw_book": [0.3, 0.3, 0.3],
            "p_away_book": [0.2, 0.2, 0.5],
        }
    )
    out = calibration.by_matchday(games)
    assert list(out["partite"]) == [2, 3]
    assert out["modello"].tolist() == [0.5, 2 / 3]
    assert out["bookmaker"].tolist() == [1.0, 1.0]
