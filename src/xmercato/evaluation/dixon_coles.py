"""Does the Dixon-Coles correction improve the match predictions?

``rho`` is estimated on the walk-forward predictions of the training seasons (each match
predicted from a fit on earlier matches only), then the test seasons are scored with and
without it. Same protocol as the rest of the backtest: choose on 2015-2019, measure on
2020-2025.
"""

from __future__ import annotations

from collections.abc import Iterable

import numpy as np
import pandas as pd

from xmercato.evaluation import backtest
from xmercato.models import poisson
from xmercato.models.forecast import GOALS, ModelConfig


def predictions(
    history: pd.DataFrame, seasons: Iterable[int], config: ModelConfig = GOALS
) -> pd.DataFrame:
    """Walk-forward predictions (with ``lam_h``, ``lam_a``) for several seasons."""
    frames = [backtest.predict_season(history, s, config.with_(rho=0.0)) for s in seasons]
    return pd.concat(frames, ignore_index=True)


def with_rho(preds: pd.DataFrame, rho: float, name: str) -> pd.DataFrame:
    probs = poisson.outcome_probabilities(
        preds["lam_h"].to_numpy(), preds["lam_a"].to_numpy(), rho=rho
    )
    return preds.assign(p_home=probs[:, 0], p_draw=probs[:, 1], p_away=probs[:, 2], model=name)


def fit(preds: pd.DataFrame) -> float:
    return poisson.fit_rho(preds["lam_h"], preds["lam_a"], preds["home_goals"], preds["away_goals"])


def evaluate(
    history: pd.DataFrame,
    train: Iterable[int],
    test: Iterable[int],
    config: ModelConfig = GOALS,
) -> tuple[float, pd.DataFrame, pd.Series]:
    """(rho from ``train``, scored predictions on ``test``, rho season by season).

    The scored table holds plain Poisson, Dixon-Coles and the bookmakers on the test
    seasons, one row per match and model.
    """
    train, test = list(train), list(test)
    preds = predictions(history, train + test, config)
    rho = fit(preds[preds["season"].isin(train)])
    per_season = pd.Series(
        [fit(preds[preds["season"] == s]) for s in train + test],
        index=pd.Index(train + test, name="season"),
        name="rho",
    )
    held_out = preds[preds["season"].isin(test)]
    books = backtest.bookmaker_probabilities(history[history["season"].isin(test)])
    scored = backtest.score(
        pd.concat(
            [with_rho(held_out, 0.0, "Poisson"), with_rho(held_out, rho, "Dixon-Coles"), books],
            ignore_index=True,
        )
    )
    return rho, scored, per_season


def report(scored: pd.DataFrame, rho: float) -> pd.DataFrame:
    """Mean scores by model, with predicted and actual draws and 0-0."""
    table = backtest.summary(scored)
    table["pareggi previsti"] = scored.groupby("model")["p_draw"].mean()
    table["pareggi veri"] = (
        (scored["home_goals"] == scored["away_goals"]).groupby(scored["model"]).mean()
    )
    models = scored[scored["model"].isin(["Poisson", "Dixon-Coles"])]
    zero = {}
    for name, part in models.groupby("model"):
        r = rho if name == "Dixon-Coles" else 0.0
        m = poisson.score_matrix(part["lam_h"].to_numpy(), part["lam_a"].to_numpy(), r)
        zero[name] = m[:, 0, 0].mean()
    table["0-0 previsti"] = pd.Series(zero)
    table["0-0 veri"] = (
        ((scored["home_goals"] == 0) & (scored["away_goals"] == 0)).groupby(scored["model"]).mean()
    )
    return table.round(4)


def bootstrap_gain(
    scored: pd.DataFrame, n: int = 2000, seed: int = 0
) -> tuple[float, float, float]:
    """Mean log-loss gain of Dixon-Coles over Poisson per match, with a 95% interval."""
    a = scored[scored["model"] == "Poisson"]["log_loss"].to_numpy()
    b = scored[scored["model"] == "Dixon-Coles"]["log_loss"].to_numpy()
    diff = a - b
    rng = np.random.default_rng(seed)
    boots = rng.choice(diff, (n, len(diff))).mean(axis=1)
    return float(diff.mean()), float(np.percentile(boots, 2.5)), float(np.percentile(boots, 97.5))
