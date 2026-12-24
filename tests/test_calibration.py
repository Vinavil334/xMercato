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
