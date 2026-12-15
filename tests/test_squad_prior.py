import numpy as np
import pandas as pd
import pytest

from xmercato.models import forecast, squad_prior


def test_values_as_of_uses_only_earlier_games():
    values = pd.DataFrame(
        {
            "date": pd.to_datetime(["2024-08-20", "2024-08-27", "2024-09-03", "2024-08-20"]),
            "team": ["Inter", "Inter", "Inter", "Lecce"],
            "valore": [600.0, 500.0, 50.0, 60.0],
        }
    )
    known = squad_prior.values_as_of(values, pd.Timestamp("2024-09-01"))
    assert known["Inter"] == 550 and known["Lecce"] == 60


def test_prior_is_relative_to_the_median():
    values = pd.Series({"Inter": 400.0, "Torino": 100.0, "Lecce": 25.0})
    prior = squad_prior.prior(values, ["Inter", "Torino", "Lecce", "Pisa"], beta=0.2)
    assert prior["Torino"] == (0.0, 0.0)
    assert prior["Inter"][0] == pytest.approx(0.2 * np.log(4))
    assert prior["Lecce"][1] == pytest.approx(0.2 * np.log(0.25))
    assert "Pisa" not in prior
    assert squad_prior.prior(values, ["Inter"], beta=0) == {}


def test_value_prior_moves_teams_with_no_games():
    history = pd.DataFrame(
        {
            "season": 2024,
            "date": pd.to_datetime(["2024-08-20"]),
            "home": ["Torino"],
            "away": ["Lecce"],
            "home_goals": [1],
            "away_goals": [1],
        }
    )
    teams = ["Inter", "Torino", "Lecce"]
    values = pd.Series({"Inter": 400.0, "Torino": 100.0, "Lecce": 25.0})
    day = pd.Timestamp("2024-08-25")
    config = forecast.BASELINE.with_(value_prior=0.3)
    plain = forecast.fit_as_of(history, 2024, day, forecast.BASELINE, teams, values)
    rich = forecast.fit_as_of(history, 2024, day, config, teams, values)
    att = dict(zip(rich.teams, rich.attack, strict=True))
    dfn = dict(zip(rich.teams, rich.defence, strict=True))
    assert dict(zip(plain.teams, plain.attack, strict=True))["Inter"] == pytest.approx(0, abs=1e-3)
    assert att["Inter"] > att["Torino"] > att["Lecce"]
    assert dfn["Inter"] > dfn["Lecce"]
