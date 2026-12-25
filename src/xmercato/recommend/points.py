"""Points a signing would add to the buying club by the end of the season.

Two pieces, both already used elsewhere in the app:

* how much the signing raises the value of the club's likely eleven: he takes the place of
  the weakest starter of his slot when he is worth more, otherwise he adds nothing
  (:func:`xmercato.models.lineups.eleven_value`);
* how many points a change of the eleven is worth: the club's goals scored and conceded
  move with the elasticities estimated from the bookmakers, and the expected points of
  every match still to play are recomputed with the fitted team strengths. With no match
  left (the summer window) the slope is that of a whole season, home and away.

The answer is an expected value over the rest of the season, not a promise: a signing
who replaces nobody in the eleven adds zero, even if he would help as a substitute.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from xmercato.models import forecast, lineups, poisson
from xmercato.sim import season

STEP = 0.1  # change of log eleven value used to measure the slope


def expected_points(strengths: poisson.TeamStrengths, fixtures: pd.DataFrame) -> pd.Series:
    """Expected points of each team over ``fixtures`` (columns ``home``, ``away``)."""
    teams = list(strengths.teams)
    index = {team: k for k, team in enumerate(teams)}
    h = fixtures["home"].map(index).to_numpy(dtype=int)
    a = fixtures["away"].map(index).to_numpy(dtype=int)
    lam_h = np.exp(strengths.mu + strengths.home_adv + strengths.attack[h] - strengths.defence[a])
    lam_a = np.exp(strengths.mu + strengths.attack[a] - strengths.defence[h])
    p = poisson.outcome_probabilities(lam_h, lam_a, rho=strengths.rho)
    points = np.zeros(len(teams))
    np.add.at(points, h, 3 * p[:, 0] + p[:, 1])
    np.add.at(points, a, 3 * p[:, 2] + p[:, 1])
    return pd.Series(points, index=teams)


def slopes(
    strengths: poisson.TeamStrengths,
    fixtures: pd.DataFrame,
    effect: lineups.Effect = lineups.BOOKMAKERS,
) -> pd.Series:
    """Expected points per unit change of each team's log eleven value, over ``fixtures``."""
    base = expected_points(strengths, fixtures)
    out = {}
    for team in strengths.teams:
        better = strengths.scaled(
            goals_for={team: float(np.exp(effect.own * STEP))},
            goals_against={team: float(np.exp(effect.opponent * STEP))},
        )
        out[team] = (expected_points(better, fixtures)[team] - base[team]) / STEP
    return pd.Series(out, name="punti_per_cambio")


def club_slopes(history: pd.DataFrame, season_start: int) -> tuple[pd.Series, int]:
    """Slopes over the rest of ``season_start`` and the number of matches left per team.

    When the season is over, a whole season (every team at home and away against every
    other) is used instead.
    """
    current = history[history["season"] == season_start]
    teams = sorted(set(current["home"]) | set(current["away"]))
    as_of = current["date"].max() + pd.Timedelta(days=1)
    strengths = forecast.fit_as_of(history, season_start, as_of, forecast.MARKET, teams)
    todo = season.remaining_fixtures(current, teams)
    if todo.empty:
        todo = season.remaining_fixtures(current.iloc[:0], teams)
    left = len(todo) * 2 // len(teams) if teams else 0
    return slopes(strengths, todo), left


def eleven_gain(candidates: pd.DataFrame, squad: pd.DataFrame, usage: pd.DataFrame) -> pd.Series:
    """Log change of the buying club's eleven value if each candidate joins it.

    ``candidates`` needs ``club``, ``slot`` and ``valore_mln``; ``squad`` and ``usage`` as
    in :func:`xmercato.models.lineups.eleven_value`.
    """
    squad = squad.dropna(subset=["slot"])
    eleven = lineups.eleven_value(squad, usage)
    starters = usage.set_index(["club", "slot"])["titolari"]
    gains = []
    for club, slot, value in zip(
        candidates["club"], candidates["slot"], candidates["valore_mln"].fillna(0), strict=True
    ):
        n = int(round(float(starters.get((club, slot), 0.0))))
        if n == 0:
            gains.append(0.0)
            continue
        here = squad.loc[(squad["club"] == club) & (squad["slot"] == slot), "valore"].fillna(0)
        top = here.nlargest(n)
        weakest = float(top.min()) if len(top) == n else 0.0
        before = float(eleven.get(club, 0.0))
        after = before + max(0.0, float(value) - weakest)
        gains.append(float(np.log(max(after, 0.5) / max(before, 0.5))))
    return pd.Series(gains, index=candidates.index, name="cambio_undici")


def candidate_points(
    candidates: pd.DataFrame, squad: pd.DataFrame, usage: pd.DataFrame, slope: pd.Series
) -> pd.Series:
    """Expected extra points by the end of the season for each candidate at his new club.

    Clubs with no slope (not in the fitted table, e.g. just promoted) get the median.
    """
    per_club = candidates["club"].map(slope).astype(float).fillna(float(slope.median()))
    return (eleven_gain(candidates, squad, usage) * per_club).round(2).rename("punti_in_piu")
