""" "Squadra ideale a budget": an eleven bought within a spending cap, and its season.

What a player costs is his Transfermarkt value. What he is worth on the pitch is his fair
value from the undervalued-players model (role, age, league, minutes, goals and assists):
so the game rewards finding players who do more than their price says. The strength of a
team is read off a straight line, fitted on today's Serie A, from the log value of the
eleven to the attack and defence of the goals model. The new team takes the place of the
club expected to finish last and plays a whole season against the others.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

import numpy as np
import pandas as pd

from xmercato.games import ds
from xmercato.models import poisson
from xmercato.sim import season

FORMATION = {"POR": 1, "DC": 2, "TD": 1, "TS": 1, "CC": 2, "TRQ": 1, "ALI": 2, "ATT": 1}
BUDGETS = [50, 100, 200, 400]
NAME = "La tua squadra"


@dataclass(frozen=True)
class Line:
    """attack = a + b·log(value), defence = c + d·log(value)."""

    a: float
    b: float
    c: float
    d: float

    def at(self, value: float) -> tuple[float, float]:
        x = np.log(max(value, 1.0))
        return self.a + self.b * x, self.c + self.d * x


def fit_line(strengths: poisson.TeamStrengths, values: pd.Series) -> Line:
    """Least squares over the clubs with a value."""
    here = values.reindex(list(strengths.teams))
    ok = here.notna().to_numpy() & (here.fillna(0).to_numpy() > 0)
    x = np.log(here.to_numpy(dtype=float)[ok])
    design = np.column_stack([np.ones(ok.sum()), x])
    (a, b), *_ = np.linalg.lstsq(design, strengths.attack[ok], rcond=None)
    (c, d), *_ = np.linalg.lstsq(design, strengths.defence[ok], rcond=None)
    return Line(float(a), float(b), float(c), float(d))


def weakest(strengths: poisson.TeamStrengths, n_sims: int = 1_000) -> str:
    teams = list(strengths.teams)
    table = season.simulate(strengths, ds.empty_season(teams), n_sims=n_sims, seed=3)
    return str(table.index[-1])


def with_team(strengths: poisson.TeamStrengths, line: Line, value: float, out: str):
    """``strengths`` with ``out`` replaced by a new team worth ``value`` (millions)."""
    teams = [NAME if t == out else t for t in strengths.teams]
    k = list(strengths.teams).index(out)
    attack, defence = strengths.attack.copy(), strengths.defence.copy()
    attack[k], defence[k] = line.at(value)
    return replace(strengths, teams=tuple(teams), attack=attack, defence=defence)


def complete(picks: dict[str, list[int]]) -> bool:
    return all(
        len([p for p in picks.get(s, []) if p is not None]) == n for s, n in FORMATION.items()
    )


def play(strengths: poisson.TeamStrengths, n_sims: int = ds.N_SIMS) -> pd.DataFrame:
    teams = list(strengths.teams)
    table = season.simulate(strengths, ds.empty_season(teams), n_sims=n_sims, seed=11)
    pos = table.filter(like="pos_")
    table["pos_media"] = pos.to_numpy() @ np.arange(1, pos.shape[1] + 1)
    return table
