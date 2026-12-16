"""Everything one match's expected goals say: 1X2, scorelines, over/under, both teams to score."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from xmercato.models import poisson

MAX_GOALS = 10


@dataclass(frozen=True)
class MatchOdds:
    gol_casa: float
    gol_trasferta: float
    p_home: float
    p_draw: float
    p_away: float
    over_25: float
    both_score: float
    scores: pd.DataFrame  # casa, trasferta, probabilita: every scoreline up to MAX_GOALS


def odds(lam_home: float, lam_away: float, rho: float = 0.0) -> MatchOdds:
    """Probabilities of a match whose expected goals are ``lam_home`` and ``lam_away``,
    with the Dixon-Coles correction ``rho`` of the fitted model."""
    grid = poisson.score_matrix(lam_home, lam_away, rho=rho, max_goals=MAX_GOALS)[0]
    grid = grid / grid.sum()
    home, away = np.indices(grid.shape)
    return MatchOdds(
        gol_casa=float(lam_home),
        gol_trasferta=float(lam_away),
        p_home=float(grid[home > away].sum()),
        p_draw=float(grid[home == away].sum()),
        p_away=float(grid[home < away].sum()),
        over_25=float(grid[home + away > 2].sum()),
        both_score=float(grid[(home > 0) & (away > 0)].sum()),
        scores=pd.DataFrame(
            {"casa": home.ravel(), "trasferta": away.ravel(), "probabilita": grid.ravel()}
        ),
    )


def most_likely(result: MatchOdds, n: int = 5) -> pd.DataFrame:
    return result.scores.nlargest(n, "probabilita").reset_index(drop=True)
