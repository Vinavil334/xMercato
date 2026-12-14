"""How many Serie A minutes a player will play next season, if he stays in Serie A.

A linear model on the minutes of the last three Serie A seasons and age, in the spirit of
Marcel's playing time (0.5 x last season + 0.1 x the one before + a constant), with the
coefficients fitted on early seasons instead of fixed. It is compared with "the same as
last season". Only players with Serie A minutes in both the previous and the target
season are scored: whether a player leaves the league is a different question.
"""

from __future__ import annotations

from collections.abc import Iterable

import numpy as np
import pandas as pd

MAX_MINUTES = 38 * 90


def absences(player_seasons: pd.DataFrame) -> pd.DataFrame:
    """Serie A share of the club's league games a player was not in the matchday squad.

    Not called up is mostly injured, suspended or out of favour: the free data have no
    injury list, so this is the injury history it can see. ``tm_id``, ``season``, ``assente``.
    """
    it = player_seasons[player_seasons["competition_id"] == "IT1"]
    agg = it.groupby(["player_id", "season"])[["convocazioni", "partite_club"]].sum()
    share = (1 - agg["convocazioni"] / agg["partite_club"].where(agg["partite_club"] > 0)).clip(
        0, 1
    )
    return share.rename("assente").reset_index().rename(columns={"player_id": "tm_id"})


def features(table: pd.DataFrame, season: int, missed: pd.DataFrame | None = None) -> pd.DataFrame:
    """Minutes in the three seasons before ``season`` and age, for players of ``season - 1``.

    With ``missed`` (from :func:`absences`): share of games missed last season (``a1``) and
    over the last three (``a3``); a season with no record counts as the league median.
    """
    wide = table.pivot_table(index="tm_id", columns="season", values="minuti", aggfunc="sum")
    last = wide.get(season - 1)
    if last is None:
        return pd.DataFrame()
    out = pd.DataFrame(
        {
            "m1": last,
            "m2": wide.get(season - 2, pd.Series(dtype=float)).reindex(wide.index),
            "m3": wide.get(season - 3, pd.Series(dtype=float)).reindex(wide.index),
        }
    ).fillna(0.0)
    out = out[out["m1"] > 0]
    age = table[table["season"] == season - 1].groupby("tm_id")["eta"].last() + 1
    out["eta"] = age.reindex(out.index)
    out["eta"] = out["eta"].fillna(out["eta"].median())
    if missed is not None:
        wide_a = missed.pivot_table(index="tm_id", columns="season", values="assente")
        median = float(missed["assente"].median())
        cols = [
            wide_a.get(season - k, pd.Series(dtype=float)).reindex(out.index) for k in (1, 2, 3)
        ]
        out["a1"] = cols[0].fillna(median)
        out["a3"] = pd.concat(cols, axis=1).mean(axis=1).fillna(median)
    return out


def _design(x: pd.DataFrame) -> np.ndarray:
    young = np.clip(25 - x["eta"], 0, None)
    old = np.clip(x["eta"] - 30, 0, None)
    cols = [np.ones(len(x)), x["m1"], x["m2"], x["m3"], young, old]
    if "a1" in x:
        cols += [x["a1"] * 1000, x["a3"] * 1000]  # per 100% missed, scaled like the minutes
    return np.column_stack(cols)


def dataset(
    table: pd.DataFrame, seasons: Iterable[int], missed: pd.DataFrame | None = None
) -> pd.DataFrame:
    rows = []
    for season in seasons:
        x = features(table, season, missed)
        if x.empty:
            continue
        actual = table[table["season"] == season].groupby("tm_id")["minuti"].sum()
        x = x.join(actual.rename("vero"), how="inner")
        x = x[x["vero"] > 0]
        rows.append(x.assign(season=season))
    return pd.concat(rows) if rows else pd.DataFrame()


def fit(train: pd.DataFrame) -> np.ndarray:
    coef, *_ = np.linalg.lstsq(_design(train), train["vero"].to_numpy(), rcond=None)
    return coef


def predict(x: pd.DataFrame, coef: np.ndarray) -> np.ndarray:
    return np.clip(_design(x) @ coef, 0, MAX_MINUTES)


def evaluate(
    table: pd.DataFrame,
    train: Iterable[int],
    test: Iterable[int],
    missed: pd.DataFrame | None = None,
) -> tuple:
    """(coefficients, errors on ``test``, cases): mean absolute error in minutes.

    With ``missed``, the errors add the line of the model with the absences, on the same
    players (they did not help, so the coefficients stay those of the model without).
    """
    train, test = list(train), list(test)
    tr, te = dataset(table, train, missed), dataset(table, test, missed)
    plain_cols = [c for c in te.columns if c not in ("a1", "a3")]
    coef = fit(tr[plain_cols])
    pred = predict(te[plain_cols], coef)
    extra = {}
    if missed is not None:
        full = fit(tr)
        extra["con le assenze"] = np.abs(predict(te, full) - te["vero"]).mean()
    errors = pd.Series(
        {
            "modello": np.abs(pred - te["vero"]).mean(),
            **extra,
            "come l'anno scorso": np.abs(te["m1"] - te["vero"]).mean(),
            "media dei giocatori": np.abs(tr["vero"].mean() - te["vero"]).mean(),
        }
    )
    return coef, errors, len(te)
