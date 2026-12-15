"""A starting point for each team's strength from the market value of its eleven.

The goals model shrinks every team towards the league average. Early in a season that
average says little: a team that spent heavily in the summer and one that sold its best
players start in the same place. Here each team is shrunk instead towards a point set by
how much its usual eleven is worth against the others: ``beta`` times the log of the ratio
to the league median, the same for attack and defence.

The value of a team's usual eleven is the median, over its last ten league games before
the day of the prediction, of the market value of its starters on the day of each game
(``features.lineup_strength``). For the live app, where this season's line-ups are not in
the data, the eleven is rebuilt from the current squads (``models.lineups.eleven_value``).
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from xmercato.ingest import teams as team_names

LAST_GAMES = 10


def team_values(
    elevens: pd.DataFrame, club_names: dict[int, str], history: pd.DataFrame
) -> pd.DataFrame:
    """``date``, ``team`` (named as in ``history``) and ``valore`` of each eleven."""
    elevens = elevens.assign(valore=elevens["value_attack"] + elevens["value_defence"])
    named = []
    for season, rows in elevens.groupby("season"):
        names = {c: club_names.get(c, str(c)) for c in set(rows["club_id"])}
        known = set(history.loc[history["season"] == season, "home"])
        if not known:
            continue
        mapping = team_names.map_names(set(names.values()), known)
        named.append(rows.assign(team=rows["club_id"].map(names).map(mapping)))
    out = pd.concat(named, ignore_index=True).dropna(subset=["team"])
    out["date"] = pd.to_datetime(out["date"])
    return out[["date", "team", "valore"]].sort_values("date", ignore_index=True)


def values_as_of(values: pd.DataFrame, as_of: pd.Timestamp, n: int = LAST_GAMES) -> pd.Series:
    """Median value of each team's last ``n`` elevens before ``as_of``."""
    before = values[(values["date"] < as_of) & (values["valore"] > 0)]
    return before.groupby("team")["valore"].apply(lambda v: v.tail(n).median())


def prior(values: pd.Series, teams, beta: float) -> dict[str, tuple[float, float]]:
    """(attack, defence) starting points for the teams of ``teams`` that have a value."""
    here = values.reindex(sorted(set(teams))).dropna()
    here = here[here > 0]
    if here.empty or beta == 0:
        return {}
    z = np.log(here / here.median())
    return {team: (beta * float(v), beta * float(v)) for team, v in z.items()}


def current_values(squad: pd.DataFrame, usage: pd.DataFrame, canonical: set[str]) -> pd.Series:
    """Value of each club's likely eleven today, from the squad lists, named as ``canonical``.

    ``squad`` and ``usage`` are ``rosa_<tag>.csv`` and ``utilizzo_<tag>.csv`` of the market
    page. Clubs whose name cannot be matched are left out.
    """
    from xmercato.models import lineups  # here: lineups needs the market code

    eleven = lineups.eleven_value(squad.dropna(subset=["slot"]), usage)
    mapping = map_some(set(eleven.index), canonical)
    return eleven.rename(index=mapping)[lambda v: v.index.isin(canonical)]


def map_some(names: set[str], canonical: set[str]) -> dict[str, str]:
    """``teams.map_names`` one name at a time, leaving out the names it cannot place."""
    out = {}
    for name in names:
        try:
            out.update(team_names.map_names({name}, canonical))
        except ValueError:
            continue
    return out
