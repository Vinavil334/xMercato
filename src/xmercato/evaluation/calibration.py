"""Calibration of 1X2 probabilities: when a model says 60%, does it happen 60% of the time?

Every match gives three predictions (home, draw, away), each either right or wrong. They are
grouped by predicted probability; in each group the mean prediction is compared with how
often the outcome happened.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

EDGES = [0.0, 0.15, 0.25, 0.35, 0.45, 0.55, 0.7, 1.0]


def reliability(probs: np.ndarray, outcome: pd.Series, edges: list[float] = EDGES) -> pd.DataFrame:
    """``probs``: n×3 (home, draw, away); ``outcome``: "1", "X" or "2" per match.

    One row per non-empty group: ``previsto`` (mean probability), ``accaduto`` (share that
    happened), ``n`` (predictions in the group).
    """
    probs = np.asarray(probs, dtype=float)
    happened = np.column_stack([(outcome == k).to_numpy() for k in ("1", "X", "2")])
    p, y = probs.ravel(), happened.ravel().astype(float)
    ok = ~np.isnan(p)
    groups = pd.cut(p[ok], edges, include_lowest=True)
    frame = pd.DataFrame({"p": p[ok], "y": y[ok], "gruppo": groups})
    out = frame.groupby("gruppo", observed=True).agg(
        previsto=("p", "mean"), accaduto=("y", "mean"), n=("y", "size")
    )
    return out.reset_index(drop=True)


def by_matchday(games: pd.DataFrame) -> pd.DataFrame:
    """Share of right calls (most likely outcome) per week, model and bookmakers, cumulated."""
    when = pd.to_datetime(games["utc"], utc=True).dt.tz_convert(None)
    week = when.dt.to_period("W-MON").dt.end_time.dt.normalize()
    books = games[["p_home_book", "p_draw_book", "p_away_book"]].to_numpy(dtype=float)
    pick = np.array(["1", "X", "2"])
    book_pick = np.where(
        np.isnan(books).any(axis=1), "", pick[np.nan_to_num(books, nan=-1).argmax(axis=1)]
    )
    frame = pd.DataFrame(
        {
            "settimana": week,
            "modello": (games["previsto"] == games["esito"]).to_numpy(dtype=float),
            "bookmaker": np.where(book_pick == "", np.nan, book_pick == games["esito"]),
        }
    )
    sums = frame.groupby("settimana")[["modello", "bookmaker"]].agg(["sum", "count"]).cumsum()
    return pd.DataFrame(
        {
            "settimana": sums.index,
            "modello": (sums[("modello", "sum")] / sums[("modello", "count")]).to_numpy(),
            "bookmaker": (sums[("bookmaker", "sum")] / sums[("bookmaker", "count")]).to_numpy(),
            "partite": sums[("modello", "count")].to_numpy(),
        }
    )
