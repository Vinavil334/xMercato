"""Players whose Transfermarkt value is low for what they do on the pitch.

A "fair value" is fitted on everyone shown in the app (squads and candidates): log value from
role, age, league, minutes and starts share, goals + assists per 90 and contract length.
Each player's fair value comes from a model fitted *without* him (out-of-fold), so a player
cannot pull his own estimate. The gap between fair and listed value is the signal; it says
nothing about what the data cannot see (injuries, wages, attitude, defending).
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from xmercato.recommend.slots import SLOTS

LEAGUES = [
    "Serie A",
    "Premier League",
    "Liga",
    "Bundesliga",
    "Ligue 1",
    "Portogallo",
    "Olanda",
    "Belgio",
    "Turchia",
]
FOLDS, RIDGE, SEED = 5, 3.0, 2026


def design(players: pd.DataFrame, today: pd.Timestamp, performance: bool = True) -> pd.DataFrame:
    """Standardized features; ``performance=False`` keeps role, age, league and contract only."""
    age = players["eta"].fillna(players["eta"].median())
    # The league where last season's numbers were made ("A / B" after a move: the latest).
    league = players.get("campionato_ultima", players["campionato"]).fillna(players["campionato"])
    league = league.astype(str).str.split(" / ").str[-1]
    years = (pd.to_datetime(players["scadenza"], errors="coerce") - today).dt.days / 365.25
    cols = {
        "eta": age,
        "eta2": (age - 26) ** 2,
        "oltre_29": (age - 29).clip(lower=0) ** 2,
        "contratto": years.clip(0, 5).fillna(2),
        **{f"slot_{s}": (players["slot"] == s).astype(float) for s in SLOTS[1:]},
        **{f"lega_{lg}": (league == lg).astype(float) for lg in LEAGUES},
    }
    if performance:
        # Club level: mean log value of the club's other players (leave-one-out).
        logv = np.log(players["valore"].clip(lower=0.1))
        club = players["club"].fillna("?")
        total, count = logv.groupby(club).transform("sum"), logv.groupby(club).transform("count")
        others = ((total - logv) / (count - 1)).where(count > 2)
        cols["livello_club"] = others.fillna(logv.median())
        cols["livello_x_minuti"] = (cols["livello_club"] - logv.median()) * players[
            "quota_minuti"
        ].fillna(0)
        ga = players["ga90"]
        role_mean = ga.groupby(players["slot"]).transform("mean")
        cols |= {
            "minuti": players["quota_minuti"].fillna(0),
            "titolare": players["quota_titolare"].fillna(0),
            "ga90": ga.fillna(role_mean).fillna(0).clip(upper=1.5),
            "ga90_manca": ga.isna().astype(float),
            "ga90_x_att": ga.fillna(0).clip(upper=1.5)
            * players["slot"].isin(["TRQ", "ALI", "ATT"]).astype(float),
        }
    x = pd.DataFrame(cols, index=players.index)
    sd = x.std(ddof=0).replace(0, 1)
    return (x - x.mean()) / sd


def _ridge(x: np.ndarray, y: np.ndarray) -> np.ndarray:
    x1 = np.column_stack([np.ones(len(x)), x])
    penalty = RIDGE * np.eye(x1.shape[1])
    penalty[0, 0] = 0
    return np.linalg.solve(x1.T @ x1 + penalty, x1.T @ y)


def out_of_fold(x: pd.DataFrame, y: pd.Series) -> pd.Series:
    """Prediction for each row from a ridge fitted on the other folds."""
    folds = np.random.default_rng(SEED).integers(0, FOLDS, len(y))
    pred = np.empty(len(y))
    for k in range(FOLDS):
        test = folds == k
        beta = _ridge(x.to_numpy()[~test], y.to_numpy()[~test])
        pred[test] = np.column_stack([np.ones(test.sum()), x.to_numpy()[test]]) @ beta
    return pd.Series(pred, index=y.index)


def fair_values(players: pd.DataFrame, today: pd.Timestamp) -> tuple[pd.DataFrame, dict]:
    """Players with a value, plus ``valore_equo`` and ``rapporto`` (fair / listed); and the check.

    The check compares the typical error (median absolute log error, as a %) of the model with
    and without the performance features: if they are close, the gap is mostly noise.
    """
    known = players[players["valore"] > 0].drop_duplicates("tm_id").copy()
    y = np.log(known["valore"])
    full = out_of_fold(design(known, today), y)
    base = out_of_fold(design(known, today, performance=False), y)
    known["valore_equo"] = np.exp(full).round(1)
    known["rapporto"] = (known["valore_equo"] / known["valore"]).round(2)

    def typical(pred: pd.Series) -> float:
        return float(100 * (np.exp(np.median(np.abs(pred - y))) - 1))

    check = {"errore": typical(full), "errore_senza_rendimento": typical(base), "n": len(known)}
    return known.sort_values("rapporto", ascending=False, ignore_index=True), check
