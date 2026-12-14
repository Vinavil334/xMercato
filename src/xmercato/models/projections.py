"""Marcel-style projections of a player's per-90 output for the next Serie A season.

Marcel (Tango's "monkey" forecast) is the standard baseline for player projections:

* a weighted average of the last three seasons' rates, weights 5/4/3 times the minutes
  played, so recent and long seasons count more;
* regressed towards the average of the player's role, as if he had played ``k`` more
  minutes at that average: short samples move little from the role average;
* adjusted for age: rates rise before ``PEAK_FROM`` and fall after ``PEAK_TO``.

Rates are per 90 minutes: non-penalty xG, xA, and goals plus assists. ``k`` and the
age slope are chosen on early seasons and tested on later ones, against the obvious
alternative "the same as last season".
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

import numpy as np
import pandas as pd

METRICS = {"npxg": "npxG", "xa": "xA", "ga": "gol + assist"}
WEIGHTS = (5.0, 4.0, 3.0)
PEAK_FROM, PEAK_TO = 25.0, 29.0


@dataclass(frozen=True)
class Settings:
    k: float = 900.0  # minutes of role average added to every player
    age_slope: float = 0.0  # change of the rate per year away from the peak (log scale)


# Chosen on 2016-2018 and tested on later seasons (docs/STUDIO.md).
CHOSEN = {
    "npxg": Settings(k=1350, age_slope=0.01),
    "xa": Settings(k=2700, age_slope=0.01),
    "ga": Settings(k=3600, age_slope=0.01),
}


def per90(table: pd.DataFrame) -> pd.DataFrame:
    """Add ``ga`` (goals + assists) and the per-90 rate of every metric."""
    out = table.assign(ga=table["gol"] + table["assist"])
    for metric in [m for m in METRICS if m in out]:
        out[f"{metric}_90"] = 90 * out[metric] / out["minuti"].where(out["minuti"] > 0)
    return out


def _age_factor(age: pd.Series, slope: float) -> pd.Series:
    years = np.where(age < PEAK_FROM, PEAK_FROM - age, np.where(age > PEAK_TO, PEAK_TO - age, 0))
    return pd.Series(np.exp(slope * np.nan_to_num(years)), index=age.index)


def project(table: pd.DataFrame, season: int, metric: str, settings: Settings) -> pd.DataFrame:
    """Projected ``metric`` per 90 in ``season`` for everyone with Serie A minutes before it.

    Uses only seasons ``season - 3`` to ``season - 1``. Returns ``tm_id``, the projection,
    the rate of the last season played (the naive forecast) and the role average.
    """
    past = table[(table["season"] < season) & (table["season"] >= season - len(WEIGHTS))]
    past = past.dropna(subset=[metric])
    past = past[past["minuti"] > 0]
    if past.empty:
        return pd.DataFrame(columns=["tm_id", "proiezione", "ultima", "media_ruolo"])
    weight = past["season"].map({season - 1 - i: w for i, w in enumerate(WEIGHTS)})
    past = past.assign(w=weight * past["minuti"], wm=weight * past[metric])

    last = past[past["season"] == season - 1]
    role_rate = 90 * last.groupby("slot")[metric].sum() / last.groupby("slot")["minuti"].sum()
    overall = 90 * last[metric].sum() / last["minuti"].sum()

    per_player = past.groupby("tm_id").agg(
        w=("w", "sum"), wm=("wm", "sum"), slot=("slot", "last"), eta=("eta", "last")
    )
    # Weighted rate 90 * sum(w * metric) / sum(w * minutes), with ``k`` minutes of role
    # average mixed in (scaled by the mean weight, so k reads as plain minutes).
    mean = per_player["slot"].map(role_rate).fillna(overall)
    k_weighted = settings.k * sum(WEIGHTS) / len(WEIGHTS)
    rate = (90 * per_player["wm"] + k_weighted * mean) / (per_player["w"] + k_weighted)
    age_next = per_player["eta"] + (season - past.groupby("tm_id")["season"].max())
    rate = rate * _age_factor(age_next, settings.age_slope)

    latest = past.sort_values("season").groupby("tm_id").last()
    return pd.DataFrame(
        {
            "tm_id": per_player.index,
            "proiezione": rate.to_numpy(),
            "ultima": (90 * latest[metric] / latest["minuti"]).reindex(per_player.index).to_numpy(),
            "media_ruolo": mean.to_numpy(),
        }
    )


def evaluate(
    table: pd.DataFrame,
    seasons: Iterable[int],
    metric: str,
    settings: Settings,
    min_minutes: float = 900,
) -> pd.DataFrame:
    """Projection, naive forecasts and truth for every player with ``min_minutes`` in a season."""
    rows = []
    for season in seasons:
        actual = table[(table["season"] == season) & (table["minuti"] >= min_minutes)]
        actual = actual.dropna(subset=[metric])
        if actual.empty:
            continue
        guess = project(table, season, metric, settings)
        merged = actual[["tm_id", "minuti", metric]].merge(guess, on="tm_id")
        merged["vero"] = 90 * merged[metric] / merged["minuti"]
        rows.append(merged.assign(season=season))
    if not rows:
        return pd.DataFrame()
    return pd.concat(rows, ignore_index=True)


def errors(evaluated: pd.DataFrame) -> pd.Series:
    """Minutes-weighted mean absolute error of each forecast."""
    w = evaluated["minuti"]
    out = {}
    for column, name in (("proiezione", "Marcel"), ("ultima", "come l'anno scorso"),
                         ("media_ruolo", "media del ruolo")):  # fmt: skip
        err = (evaluated[column] - evaluated["vero"]).abs()
        out[name] = float((err * w).sum() / w.sum())
    return pd.Series(out)


def tune(
    table: pd.DataFrame,
    seasons: Iterable[int],
    metric: str,
    ks: Iterable[float] = (0, 300, 600, 900, 1350, 1800, 2700, 3600, 5400, 7200),
    slopes: Iterable[float] = (0.0, 0.01, 0.02, 0.04),
) -> tuple[Settings, pd.DataFrame]:
    """Grid search of ``k`` and the age slope on ``seasons``; returns the best and the grid."""
    seasons = list(seasons)
    grid = []
    for k in ks:
        for slope in slopes:
            settings = Settings(k=k, age_slope=slope)
            mae = errors(evaluate(table, seasons, metric, settings))["Marcel"]
            grid.append({"k": k, "age_slope": slope, "mae": mae})
    grid = pd.DataFrame(grid).sort_values("mae", ignore_index=True)
    best = grid.iloc[0]
    return Settings(k=float(best["k"]), age_slope=float(best["age_slope"])), grid


def serie_a_table(player_seasons: pd.DataFrame, players: pd.DataFrame) -> pd.DataFrame:
    """Serie A rows of the Transfermarkt player-season table, in the shape ``project`` wants.

    Only goals and assists: the Understat xG stop in 2023/24, too early for current players.
    """
    from xmercato.recommend.slots import slot_of

    it = player_seasons[player_seasons["competition_id"] == "IT1"]
    table = (
        it.groupby(["player_id", "season"])
        .agg(minuti=("minuti", "sum"), gol=("gol", "sum"), assist=("assist", "sum"),
             posizione=("posizione", "last"))
        .reset_index()
        .rename(columns={"player_id": "tm_id"})
    )  # fmt: skip
    info = players.set_index("player_id")
    table["slot"] = slot_of(table["posizione"]).fillna(
        slot_of(table["tm_id"].map(info["sub_position"]))
    )
    born = pd.to_datetime(table["tm_id"].map(info["date_of_birth"]), errors="coerce")
    start = pd.to_datetime(table["season"].astype(str) + "-09-01")
    table["eta"] = ((start - born).dt.days / 365.25).round(1)
    return per90(table)


def current(player_seasons: pd.DataFrame, players: pd.DataFrame, season: int) -> pd.DataFrame:
    """Goals + assists per 90 expected in ``season`` for everyone with recent Serie A minutes."""
    table = serie_a_table(player_seasons, players)
    out = project(table, season, "ga", CHOSEN["ga"])
    past = table[(table["season"] < season) & (table["season"] >= season - len(WEIGHTS))]
    minutes = past.groupby("tm_id")["minuti"].sum()
    out["minuti_base"] = out["tm_id"].map(minutes).astype(int)
    return out.rename(columns={"proiezione": "ga90", "ultima": "ga90_ultima"})[
        ["tm_id", "ga90", "ga90_ultima", "media_ruolo", "minuti_base"]
    ].round(3)
