"""Team strengths for a season, using earlier seasons too.

The plain fit in :mod:`xmercato.models.poisson` only sees what it is given. Here we decide
*what* it sees: how many past seasons, how much older matches count (time decay), goals or
expected goals (xG) or what the bookmakers expected, and where newly promoted teams start.
The settings in ``GOALS``, ``XG_MIX`` and ``MARKET`` were chosen by the backtest in
:mod:`xmercato.evaluation.backtest`.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace

import numpy as np
import pandas as pd

from xmercato.models import market, poisson, squad_prior


@dataclass(frozen=True)
class ModelConfig:
    """How the model is fitted. The default is the original one: this season's goals only."""

    name: str = "solo stagione, gol"
    history_seasons: int = 0  # previous seasons used besides the current one
    half_life_days: float | None = None  # None: all matches weigh the same
    shrinkage: float = 2.0
    xg_share: float = 0.0  # 0: fit on goals, 1: on xG, in between: a mix
    market_share: float = 0.0  # weight of the bookmakers' expected goals of past matches
    promoted_prior: tuple[float, float] | None = None  # (attack, defence) of new teams
    rho: float = 0.0  # Dixon-Coles low-score correction, estimated once on past seasons
    value_prior: float = 0.0  # 0: shrink to the average; >0: to the eleven's value (squad_prior)

    def with_(self, **changes) -> ModelConfig:
        return replace(self, **changes)


# Chosen on the 2015-2019 seasons and tested on 2020-2025: see docs/STUDIO.md.
BASELINE = ModelConfig()
GOALS = ModelConfig(
    name="storico, gol",
    history_seasons=2,
    half_life_days=270,
    shrinkage=4.0,
    promoted_prior=(-0.45, -0.45),
    rho=-0.058,  # Dixon-Coles, estimated on 2015-2019 (docs/STUDIO.md)
    # Start from the eleven's value when one is given (chosen on 2015-2019, docs/STUDIO.md).
    value_prior=0.4,
)
XG_MIX = GOALS.with_(name="storico, gol + xG", xg_share=0.5)
# Goals and the odds of the matches already played (models/market.py). Odds are much less
# noisy than goals, so recent matches can count more and the pull to the average less.
MARKET = GOALS.with_(
    name="storico, gol + quote", market_share=0.9, half_life_days=45, shrinkage=0.3
)
CONFIGS = {"base": BASELINE, "gol": GOALS, "xg": XG_MIX, "quote": MARKET}
MIN_ODDS_COVERAGE = 0.8  # below this weighted share of matches with odds, goals only


def stack(seasons: Mapping[int, pd.DataFrame]) -> pd.DataFrame:
    """Results of several seasons in one table, with a ``season`` column (start year)."""
    frames = [df.assign(season=s) for s, df in sorted(seasons.items()) if df is not None]
    return pd.concat(frames, ignore_index=True)


def targets(matches: pd.DataFrame, xg_share: float) -> pd.DataFrame:
    """Fit targets: goals, xG or a mix; matches without xG fall back to goals."""
    if xg_share == 0 or "home_xg" not in matches:
        return matches.assign(t_home=matches["home_goals"], t_away=matches["away_goals"])
    hx = matches["home_xg"].fillna(matches["home_goals"])
    ax = matches["away_xg"].fillna(matches["away_goals"])
    return matches.assign(
        t_home=xg_share * hx + (1 - xg_share) * matches["home_goals"],
        t_away=xg_share * ax + (1 - xg_share) * matches["away_goals"],
    )


def add_market(matches: pd.DataFrame, share: float) -> pd.DataFrame:
    """Mix the bookmakers' expected goals into the targets, where a match has odds."""
    matches = market.with_rates(matches, GOALS.rho)
    out = {}
    for side in ("home", "away"):
        own = matches[f"t_{side}"]
        out[f"t_{side}"] = share * matches[f"market_{side}"].fillna(own) + (1 - share) * own
    return matches.assign(**out)


def odds_coverage(matches: pd.DataFrame, as_of: pd.Timestamp, half_life_days: float) -> float:
    """Share of ``matches`` with odds, each weighted as in the fit."""
    if matches.empty or not set(market.ODDS) <= set(matches.columns):
        return 0.0
    weights = poisson.decay_weights(matches["date"], as_of, half_life_days)
    return float(np.average(matches[market.ODDS].notna().all(axis=1), weights=weights))


def promoted_teams(history: pd.DataFrame, season: int) -> set[str]:
    """Teams in ``season`` that did not play the previous season in this league."""
    before = set(history.loc[history["season"] == season - 1, "home"])
    if not before:
        return set()
    return set(history.loc[history["season"] == season, "home"]) - before


def fit_as_of(
    history: pd.DataFrame,
    season: int,
    as_of: pd.Timestamp,
    config: ModelConfig,
    teams: Iterable[str],
    values: pd.Series | None = None,
) -> poisson.TeamStrengths:
    """Strengths of ``teams`` from matches played before ``as_of``.

    ``values`` (value of each team's usual eleven, see :mod:`xmercato.models.squad_prior`)
    sets where the teams start when ``config.value_prior`` is above zero.

    Uses ``season`` and the ``config.history_seasons`` before it. Teams of earlier
    seasons enter the fit (their matches tell us about the others) but are left out
    of the result. If too few matches have odds, a ``market_share`` model gives way to the
    goals one: its short memory only makes sense with the odds.
    """
    teams = sorted(set(teams))
    window = history[
        (history["date"] < as_of)
        & (history["season"] <= season)
        & (history["season"] >= season - config.history_seasons)
    ]
    if config.market_share:
        coverage = odds_coverage(window, as_of, config.half_life_days or GOALS.half_life_days)
        if coverage < MIN_ODDS_COVERAGE:
            config = GOALS.with_(
                history_seasons=config.history_seasons, value_prior=config.value_prior
            )
    window = targets(window, config.xg_share)
    if config.market_share:
        window = add_market(window, config.market_share)
    everyone = sorted(set(teams) | set(window["home"]) | set(window["away"]))
    weights = (
        poisson.decay_weights(window["date"], as_of, config.half_life_days)
        if config.half_life_days
        else None
    )
    prior = None
    if config.promoted_prior is not None:
        new = promoted_teams(history, season) | (set(teams) - set(window["home"]))
        prior = dict.fromkeys(new & set(teams), config.promoted_prior) if window.size else None
    if config.value_prior and values is not None:
        prior = {**(prior or {}), **squad_prior.prior(values, teams, config.value_prior)}
    fitted = poisson.fit(
        window,
        teams=everyone,
        shrinkage=config.shrinkage,
        weights=weights,
        target=("t_home", "t_away"),
        prior=prior,
    )
    idx = [fitted.teams.index(t) for t in teams]
    return replace(
        fitted,
        teams=tuple(teams),
        attack=fitted.attack[idx],
        defence=fitted.defence[idx],
        rho=config.rho,
    )
