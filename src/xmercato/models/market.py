"""What the bookmakers expected from matches already played.

A result says little about how strong two teams are: one goal decides a match. The odds of
the same match say much more, because they sum up line-ups, injuries and form. Turned into
expected goals they are a far less noisy measure of strength than the score, so the league
model learns from them too (``ModelConfig.market_share``).

Only matches of the past are used: the odds of the match being predicted never are. They
come from the results files of football-data.co.uk, for the five leagues of the site.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from xmercato.models import poisson

ODDS = ["odds_home", "odds_draw", "odds_away"]
RATES = ["market_home", "market_away"]
LOG_RATE_RANGE = (-4.0, 2.0)  # 0.02 to 7.4 expected goals: wider than any league match


def implied_rates(p_home: np.ndarray, p_away: np.ndarray, rho: float = 0.0) -> np.ndarray:
    """Expected goals (home, away) whose home-win and away-win chances are the given ones.

    Missing where no sensible pair of rates gives those chances.
    """
    target = np.column_stack([p_home, p_away]).astype(float)
    # Log rates. The start leans towards the favourite, or Newton overshoots on one-sided games.
    lean = 0.4 * np.log(target[:, 0] / target[:, 1])
    x = np.column_stack([0.2 + lean, 0.2 - lean])
    step = 1e-5

    def chances(x: np.ndarray) -> np.ndarray:
        return poisson.outcome_probabilities(np.exp(x[:, 0]), np.exp(x[:, 1]), rho=rho)[:, [0, 2]]

    for _ in range(50):  # all matches at once
        now = chances(x)
        gap = now - target
        if not len(gap) or np.abs(gap).max() < 1e-9:
            break
        by_home = (chances(x + [step, 0]) - now) / step
        by_away = (chances(x + [0, step]) - now) / step
        slope = np.stack([by_home, by_away], axis=2)
        move = np.linalg.solve(slope, gap[:, :, None])[:, :, 0]
        x = np.clip(x - np.clip(move, -0.3, 0.3), *LOG_RATE_RANGE)
    solved = np.abs(chances(x) - target).max(axis=1) < 1e-6 if len(x) else np.empty(0, bool)
    return np.where(solved[:, None], np.exp(x), np.nan)


def with_rates(matches: pd.DataFrame, rho: float = 0.0) -> pd.DataFrame:
    """``matches`` with the bookmakers' expected goals (``RATES``), missing without odds.

    The margin is removed proportionally. A table that already has them comes back as it is,
    so callers that fit many times can add them once.
    """
    if set(RATES) <= set(matches.columns):
        return matches
    rates = pd.DataFrame(np.nan, index=range(len(matches)), columns=RATES)
    if set(ODDS) <= set(matches.columns):
        odds = matches[ODDS].to_numpy(dtype=float)
        known = np.isfinite(odds).all(axis=1) & (odds > 1).all(axis=1)
        chances = 1 / odds[known]
        chances /= chances.sum(axis=1, keepdims=True)
        rates.loc[known, RATES] = implied_rates(chances[:, 0], chances[:, 2], rho)
    return matches.assign(**{c: rates[c].to_numpy() for c in RATES})
