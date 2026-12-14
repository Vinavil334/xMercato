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


def features(table: pd.DataFrame, season: int) -> pd.DataFrame:
    """Minutes in the three seasons before ``season`` and age, for players of ``season - 1``."""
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
    return out


def _design(x: pd.DataFrame) -> np.ndarray:
    young = np.clip(25 - x["eta"], 0, None)
    old = np.clip(x["eta"] - 30, 0, None)
    return np.column_stack([np.ones(len(x)), x["m1"], x["m2"], x["m3"], young, old])


def dataset(table: pd.DataFrame, seasons: Iterable[int]) -> pd.DataFrame:
    rows = []
    for season in seasons:
        x = features(table, season)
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


def evaluate(table: pd.DataFrame, train: Iterable[int], test: Iterable[int]) -> tuple:
    """(coefficients, errors on ``test``): mean absolute error in minutes."""
    tr, te = dataset(table, train), dataset(table, test)
    coef = fit(tr)
    pred = predict(te, coef)
    errors = pd.Series(
        {
            "modello": np.abs(pred - te["vero"]).mean(),
            "come l'anno scorso": np.abs(te["m1"] - te["vero"]).mean(),
            "media dei giocatori": np.abs(tr["vero"].mean() - te["vero"]).mean(),
        }
    )
    return coef, errors, len(te)
