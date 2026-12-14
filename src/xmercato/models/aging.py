"""Age curves by role, and projections two or three seasons ahead.

The "delta method": for every player with two consecutive seasons, the change from one to
the next at each age, averaged by role group and age and smoothed over neighbouring ages.
Three curves:

* ``valore``: log change of the Transfermarkt value at the end of the season;
* ``ga90``: log change of goals + assists per 90 (900+ minutes in the same league both
  seasons, so that a change of league does not count as ageing);
* ``quota``: change of the share of the club's league minutes played.

Only players who play both seasons count, so the curves are a little optimistic for the
oldest ages (who stops playing drops out): the error is known and stated in the app.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from xmercato.recommend.slots import slot_of

GROUPS = {"POR": "POR", "DC": "DIF", "TD": "DIF", "TS": "DIF", "CC": "CEN", "TRQ": "CEN",
          "ALI": "ATT", "ATT": "ATT"}  # fmt: skip
AGES = range(17, 38)
LEAGUES = ["GB1", "ES1", "IT1", "L1", "FR1", "PO1", "NL1", "BE1", "TR1"]
MIN_MINUTES = 900


def _season_rows(player_seasons: pd.DataFrame, players: pd.DataFrame) -> pd.DataFrame:
    ps = player_seasons[player_seasons["competition_id"].isin(LEAGUES)]
    agg = ps.groupby(["player_id", "season"]).agg(
        minuti=("minuti", "sum"),
        ga=("gol", "sum"),
        assist=("assist", "sum"),
        partite_club=("partite_club", "sum"),
        lega=("competition_id", "last"),
        leghe=("competition_id", "nunique"),
        valore=("valore_fine", "last"),
        posizione=("posizione", "last"),
    )
    agg["ga"] = agg["ga"] + agg["assist"]
    agg = agg.reset_index()
    info = players.set_index("player_id")
    born = pd.to_datetime(agg["player_id"].map(info["date_of_birth"]), errors="coerce")
    start = pd.to_datetime(agg["season"].astype(str) + "-09-01")
    agg["eta"] = ((start - born).dt.days / 365.25).round()
    slot = slot_of(agg["posizione"]).fillna(slot_of(agg["player_id"].map(info["sub_position"])))
    agg["gruppo"] = slot.map(GROUPS)
    agg["quota"] = (agg["minuti"] / (90 * agg["partite_club"].where(agg["partite_club"] > 0))).clip(
        0, 1
    )
    return agg.dropna(subset=["eta", "gruppo"])


def deltas(player_seasons: pd.DataFrame, players: pd.DataFrame) -> pd.DataFrame:
    """One row per player and pair of consecutive seasons, with the three changes."""
    rows = _season_rows(player_seasons, players)
    nxt = rows.assign(season=rows["season"] - 1)
    pair = rows.merge(nxt, on=["player_id", "season"], suffixes=("", "_dopo"))
    same = (pair["lega"] == pair["lega_dopo"]) & (pair["leghe"] == 1) & (pair["leghe_dopo"] == 1)
    enough = (pair["minuti"] >= MIN_MINUTES) & (pair["minuti_dopo"] >= MIN_MINUTES)
    rate = np.log((pair["ga"] + 0.5) / pair["minuti"] * 90)
    rate_after = np.log((pair["ga_dopo"] + 0.5) / pair["minuti_dopo"] * 90)
    return pd.DataFrame(
        {
            "gruppo": pair["gruppo"],
            "eta": pair["eta"],
            "valore": np.log(pair["valore_dopo"] / pair["valore"]).where(
                (pair["valore"] > 0) & (pair["valore_dopo"] > 0)
            ),
            "ga90": (rate_after - rate).where(same & enough),
            "quota": (pair["quota_dopo"] - pair["quota"]).where(pair["minuti"] > 0),
        }
    )


def curves(changes: pd.DataFrame, window: int = 1, min_cases: int = 30) -> pd.DataFrame:
    """Mean change by role group and age, averaged over ages within ``window`` (by cases).

    Ages with fewer than ``min_cases`` in the window take the nearest age that has them.
    """
    out = []
    for group, g in changes.groupby("gruppo"):
        for metric in ("valore", "ga90", "quota"):
            by_age = g.dropna(subset=[metric]).groupby("eta")[metric].agg(["sum", "count"])
            by_age = by_age.reindex(list(AGES), fill_value=0)
            sums = by_age["sum"].rolling(2 * window + 1, center=True, min_periods=1).sum()
            counts = by_age["count"].rolling(2 * window + 1, center=True, min_periods=1).sum()
            mean = (sums / counts).where(counts >= min_cases)
            mean = mean.ffill().bfill()
            for age in AGES:
                out.append(
                    {"gruppo": group, "eta": age, "misura": metric,
                     "cambio": round(float(mean[age]), 4), "casi": int(counts[age])}
                )  # fmt: skip
    return pd.DataFrame(out)


def project(
    curve: pd.DataFrame, group: str, age: float, start: dict[str, float], seasons: int = 3
) -> pd.DataFrame:
    """``start`` (``valore``, ``ga90``, ``quota``) carried ``seasons`` ahead along the curves."""
    table = curve[curve["gruppo"] == group].pivot(index="eta", columns="misura", values="cambio")
    rows, now = [], dict(start)
    a = int(round(age))
    for k in range(1, seasons + 1):
        step = table.loc[min(max(a + k - 1, AGES.start), AGES.stop - 1)]
        if pd.notna(now.get("valore")):
            now["valore"] = now["valore"] * float(np.exp(step["valore"]))
        if pd.notna(now.get("ga90")):
            now["ga90"] = now["ga90"] * float(np.exp(step["ga90"]))
        if pd.notna(now.get("quota")):
            now["quota"] = float(np.clip(now["quota"] + step["quota"], 0, 1))
        rows.append({"avanti": k, "eta": a + k, **now})
    return pd.DataFrame(rows)


def evaluate_value(
    player_seasons: pd.DataFrame, players: pd.DataFrame, start: int, ahead: int = 2
) -> dict[str, float]:
    """Value ``ahead`` seasons after ``start``: curves fitted on the seasons before, vs unchanged.

    Typical error as the median absolute log error, turned into a percentage.
    """
    rows = _season_rows(player_seasons, players)
    changes = deltas(
        player_seasons[player_seasons["season"] < start], players
    )  # pairs that end by ``start``
    curve = curves(changes)
    table = {
        g: c.pivot(index="eta", columns="misura", values="cambio")
        for g, c in curve.groupby("gruppo")
    }
    now = rows[(rows["season"] == start) & (rows["valore"] > 0)]
    later = rows[rows["season"] == start + ahead].set_index("player_id")["valore"]
    now = now[now["player_id"].isin(later.index)]
    actual = np.log(now["player_id"].map(later).to_numpy())
    step = np.zeros(len(now))
    for k in range(ahead):
        ages = (now["eta"] + k).clip(AGES.start, AGES.stop - 1).astype(int)
        step += [
            table[g].loc[a, "valore"] if g in table else 0.0
            for g, a in zip(now["gruppo"], ages, strict=True)
        ]
    base = np.log(now["valore"].to_numpy())
    ok = np.isfinite(actual)

    def typical(pred: np.ndarray) -> float:
        return float(100 * (np.exp(np.median(np.abs(pred[ok] - actual[ok]))) - 1))

    return {"giocatori": int(ok.sum()), "curve": typical(base + step), "uguale": typical(base)}
