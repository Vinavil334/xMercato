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
