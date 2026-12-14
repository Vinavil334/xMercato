"""How much a league's goals + assists per 90 are worth in Serie A.

From players who moved between a league and Serie A in consecutive seasons (900+ league
minutes in both): the ratio of their G+A per 90 after and before the move. Players change
from one season to the next even without moving (age, regression to the mean after a good
year, which is often when a club buys), so the movers' ratio is divided by the same ratio
for players who stayed in Serie A. Moves out of Serie A count too, turned around. Each
factor is shrunk towards 1 by how many moves back it (``PRIOR`` moves' worth of weight).

``evaluate`` checks the factors on later seasons: Serie A G+A/90 of the players who arrived,
predicted from their previous league with and without the factor.
"""

from __future__ import annotations

from collections.abc import Iterable

import numpy as np
import pandas as pd

MIN_MINUTES = 900
PRIOR = 15
SERIE_A = "IT1"


def league_rows(player_seasons: pd.DataFrame) -> pd.DataFrame:
    """One row per player, season and league: minutes and goals + assists."""
    agg = (
        player_seasons.groupby(["player_id", "season", "competition_id"])[
            ["minuti", "gol", "assist"]
        ]
        .sum()
        .reset_index()
    )
    agg["ga"] = agg["gol"] + agg["assist"]
    return agg[agg["minuti"] >= MIN_MINUTES]


def pairs(player_seasons: pd.DataFrame, seasons: Iterable[int]) -> pd.DataFrame:
    """Consecutive seasons of the same player: league and G+A/90 before and after.

    ``seasons`` are the "after" seasons. A player with two leagues in a season is left out
    of that season (moved in January).
    """
    rows = league_rows(player_seasons)
    single = rows.groupby(["player_id", "season"])["competition_id"].transform("count") == 1
    rows = rows[single]
    before = rows.assign(season=rows["season"] + 1)
    out = before.merge(rows, on=["player_id", "season"], suffixes=("_prima", "_dopo"))
    out = out[out["season"].isin(set(seasons))]
    return out.rename(columns={"competition_id_prima": "da", "competition_id_dopo": "a"})


def _log_rate(ga: pd.Series, minutes: pd.Series) -> pd.Series:
    return np.log((ga + 0.5) / minutes * 90)  # +0.5: a season with no G+A is not -infinity


def fit(player_seasons: pd.DataFrame, seasons: Iterable[int]) -> pd.DataFrame:
    """``competition_id``, ``spostamenti`` (moves) and ``fattore`` (Serie A G+A per league G+A)."""
    p = pairs(player_seasons, seasons)
    change = _log_rate(p["ga_dopo"], p["minuti_dopo"]) - _log_rate(p["ga_prima"], p["minuti_prima"])
    p = p.assign(cambio=change)
    stay = p[(p["da"] == SERIE_A) & (p["a"] == SERIE_A)]["cambio"].mean()
    inbound = p[(p["a"] == SERIE_A) & (p["da"] != SERIE_A)]
    outbound = p[(p["da"] == SERIE_A) & (p["a"] != SERIE_A)]
    moves = pd.concat(
        [
            pd.DataFrame({"lega": inbound["da"], "log_fattore": inbound["cambio"] - stay}),
            pd.DataFrame({"lega": outbound["a"], "log_fattore": -(outbound["cambio"] - stay)}),
        ]
    )
    by = moves.groupby("lega")["log_fattore"].agg(["sum", "count"])
    out = pd.DataFrame(
        {
            "competition_id": by.index,
            "spostamenti": by["count"].to_numpy(),
            "fattore": np.exp(by["sum"] / (by["count"] + PRIOR)).to_numpy(),
        }
    )
    serie_a = pd.DataFrame({"competition_id": [SERIE_A], "spostamenti": [len(p)], "fattore": [1.0]})
    return pd.concat([serie_a, out], ignore_index=True).round(3)


def evaluate(
    player_seasons: pd.DataFrame, train: Iterable[int], test: Iterable[int]
) -> dict[str, float]:
    """Mean absolute error on Serie A G+A/90 of arrivals in ``test``, with and without factors."""
    factors = fit(player_seasons, train).set_index("competition_id")["fattore"]
    p = pairs(player_seasons, test)
    p = p[(p["a"] == SERIE_A) & (p["da"] != SERIE_A)]
    actual = 90 * p["ga_dopo"] / p["minuti_dopo"]
    raw = 90 * p["ga_prima"] / p["minuti_prima"]
    scaled = raw * np.nan_to_num(factors.reindex(p["da"]).to_numpy(dtype=float), nan=1.0)
    return {
        "arrivi": len(p),
        "errore_senza": float((raw - actual).abs().mean()),
        "errore_con": float((scaled - actual).abs().mean()),
    }
