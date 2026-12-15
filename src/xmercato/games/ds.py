""" "Fai il DS": a transfer budget, a few moves, and a whole season played with the result.

The budget is a share of the squad's value; a player sold brings in his value minus a
discount, a player bought costs his value plus a premium (clubs rarely sell at market
value). The moves change the value of the likely eleven, and with it goals scored and
conceded, as in the market simulator. The season is a full double round robin from the
current team strengths, played many times for the odds and once for "your" season. The
same random numbers are used with and without the moves, so the game can say how many
points the moves were worth in that very season.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from xmercato.models import poisson
from xmercato.sim import season

BUDGET_SHARE = 0.20  # of the squad's market value
MIN_BUDGET = 5.0  # millions
SALE = 0.90  # share of the value a sale brings in
PREMIUM = 1.15  # what a purchase costs, as a multiple of the value
MAX_MOVES = 6
N_SIMS = 2_000


def budget(squad_value: float) -> float:
    return round(max(MIN_BUDGET, BUDGET_SHARE * squad_value), 1)


def balance(start: float, sold: pd.Series, bought: pd.Series) -> float:
    """Money left after the moves (millions); may be negative, which the game forbids."""
    return round(start + SALE * sold.fillna(0).sum() - PREMIUM * bought.fillna(0).sum(), 1)


def empty_season(teams: list[str]) -> pd.DataFrame:
    cols = {"home": str, "away": str, "home_goals": int, "away_goals": int}
    return pd.DataFrame({c: pd.Series(dtype=t) for c, t in cols.items()})


def scaled(
    strengths: poisson.TeamStrengths, factors: dict[str, tuple[float, float]]
) -> poisson.TeamStrengths:
    known = set(strengths.teams)
    return strengths.scaled(
        goals_for={c: f for c, (f, _) in factors.items() if c in known},
        goals_against={c: g for c, (_, g) in factors.items() if c in known},
    )


@dataclass(frozen=True)
class Outcome:
    odds_before: pd.DataFrame  # season.simulate table without the moves
    odds_after: pd.DataFrame
    yours: pd.DataFrame  # one season with the moves: points and position per team
    without: pd.DataFrame  # the same season (same random numbers) without the moves


def _one(strengths: poisson.TeamStrengths, seed: int) -> pd.DataFrame:
    table = season.simulate(strengths, empty_season(list(strengths.teams)), n_sims=1, seed=seed)
    pos = table.filter(like="pos_").to_numpy().argmax(axis=1) + 1
    return pd.DataFrame(
        {"punti": table["exp_points"].round().astype(int).to_numpy(), "posizione": pos},
        index=table.index,
    ).sort_values("posizione")


def play(
    strengths: poisson.TeamStrengths,
    factors: dict[str, tuple[float, float]],
    seed: int,
    n_sims: int = N_SIMS,
) -> Outcome:
    after = scaled(strengths, factors)
    teams = list(strengths.teams)
    return Outcome(
        odds_before=season.simulate(strengths, empty_season(teams), n_sims=n_sims, seed=7),
        odds_after=season.simulate(after, empty_season(teams), n_sims=n_sims, seed=7),
        yours=_one(after, seed),
        without=_one(strengths, seed),
    )


def expected_position(table: pd.DataFrame, club: str) -> float:
    pos = table.loc[club, table.columns[table.columns.str.startswith("pos_")]].to_numpy()
    return float(pos @ np.arange(1, len(pos) + 1))


def targets(expected: float, n_teams: int) -> tuple[int, int]:
    """(minimum, dream) final positions for a club expected to finish ``expected``."""
    minimum = int(min(n_teams, np.ceil(expected)))
    dream = int(max(1, np.floor(expected) - 3))
    return minimum, dream


def verdict(position: int, minimum: int, dream: int) -> tuple[str, str]:
    """A title and a line for the final screen."""
    if position <= dream:
        return "Stagione da sogno", "Hai centrato il sogno: la piazza ti porta in trionfo."
    if position <= minimum:
        return "Obiettivo raggiunto", "Hai fatto quello che ci si aspettava: conferma in arrivo."
    if position <= minimum + 3:
        return "Stagione deludente", "Sotto le attese: il presidente vuole parlarti."
    return "Esonerato", "Troppo lontano dall'obiettivo: è finita qui."
