import numpy as np
import pandas as pd
import pytest

from xmercato.models import forecast, market, poisson


def _league(seed=3, with_odds=True):
    """Two seasons of six teams whose odds are the true chances and whose goals are noisy."""
    rng = np.random.default_rng(seed)
    teams = list("ABCDEF")
    force = dict(zip(teams, np.linspace(0.5, -0.5, 6), strict=True))
    rows = []
    for season, start in ((2024, "2024-08-20"), (2025, "2025-08-20")):
        day = pd.Timestamp(start)
        for h in teams:
            for a in teams:
                if h == a:
                    continue
                lam = np.exp([0.35 + force[h] - force[a], 0.1 + force[a] - force[h]])
                p = poisson.outcome_probabilities(lam[:1], lam[1:], rho=forecast.GOALS.rho)[0]
                odds = 1 / (p * 1.05) if with_odds else [np.nan] * 3
                rows.append((season, day, h, a, *rng.poisson(lam), *odds))
                day += pd.Timedelta(days=5)
    columns = ["season", "date", "home", "away", "home_goals", "away_goals", *market.ODDS]
    return pd.DataFrame(rows, columns=columns), force


def test_rates_from_odds():
    lam = np.array([[1.9, 0.7], [0.6, 2.4], [3.6, 0.5]])
    p = poisson.outcome_probabilities(lam[:, 0], lam[:, 1], rho=-0.058)
    games = pd.DataFrame(1 / (p * 1.06), columns=market.ODDS, index=[4, 9, 9])
    games.iloc[1, 0] = np.nan
    out = market.with_rates(games, rho=-0.058)
    assert out[market.RATES].to_numpy()[[0, 2]] == pytest.approx(lam[[0, 2]], abs=1e-5)
    assert out[market.RATES].iloc[1].isna().all()
    assert market.with_rates(out) is out
    assert market.with_rates(games.iloc[:0])[market.RATES].empty
    assert market.with_rates(games[["odds_home"]])[market.RATES].isna().all(axis=None)


def test_odds_bring_the_strengths_closer_to_the_truth():
    games, force = _league()
    day = games["date"].max() + pd.Timedelta(days=1)
    error = {}
    for config in (forecast.GOALS, forecast.MARKET):
        fitted = forecast.fit_as_of(games, 2025, day, config, list(force))
        error[config.name] = np.abs(fitted.attack - list(force.values())).mean()
    assert error[forecast.MARKET.name] < error[forecast.GOALS.name] / 2


def test_odds_of_later_matches_are_not_used():
    games, force = _league()
    day = games["date"].iloc[-10]
    changed = games.copy()
    changed.loc[changed["date"] >= day, market.ODDS] = [1.01, 20.0, 50.0]
    fits = [
        forecast.fit_as_of(g, 2025, day, forecast.MARKET, list(force)).attack
        for g in (games, changed)
    ]
    assert np.array_equal(*fits)


@pytest.mark.parametrize("drop", [False, True])
def test_without_odds_the_goals_model_takes_over(drop):
    games, force = _league(with_odds=False)
    if drop:
        games = games.drop(columns=market.ODDS)
    day = games["date"].max() + pd.Timedelta(days=1)
    got = forecast.fit_as_of(games, 2025, day, forecast.MARKET, list(force))
    want = forecast.fit_as_of(games, 2025, day, forecast.GOALS, list(force))
    assert np.array_equal(got.attack, want.attack)
