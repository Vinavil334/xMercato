"""Market value in twelve months (phase 3 of the roadmap).

Every 1 July from 2015, each player with a recent Transfermarkt value is a case: what will
his value be on the next 1 July? The model predicts the change in log value from what is
known on the day: current value, age, role, league, last season's share of minutes and
goals plus assists per 90, and how the value moved in the previous twelve months.
It is a median (least absolute deviation) regression on hand-built features: easy to
read, and with only numpy.

The reference to beat is the one named in the roadmap: "stays the same, corrected for
age", the median change in log value of players of the same age in the training years.
"""

from __future__ import annotations

from collections.abc import Iterable

import numpy as np
import pandas as pd

from xmercato.features import national
from xmercato.recommend.slots import slot_of

LEAGUES = ["IT1", "GB1", "ES1", "L1", "FR1", "PO1", "NL1", "BE1", "TR1"]
SLOTS = ["POR", "DC", "TD", "TS", "CC", "TRQ", "ALI", "ATT"]
AGES = list(range(17, 37))
BANDS = [0, 2e6, 10e6, 30e6, np.inf]
BAND_LABELS = ["sotto 2 mln", "2-10 mln", "10-30 mln", "oltre 30 mln"]
MAX_AGE_OF_VALUE = 270  # days: older values are not "current"


def _value_on(valuations: pd.DataFrame, players: pd.Index, day: pd.Timestamp) -> pd.DataFrame:
    """Latest value of each player on or before ``day``, with its date."""
    v = valuations[valuations["date"] <= day]
    last = v.sort_values("date").groupby("player_id").last()
    return last.reindex(players)[["market_value_in_eur", "date"]]


def snapshots(
    valuations: pd.DataFrame,
    player_seasons: pd.DataFrame,
    players: pd.DataFrame,
    years: Iterable[int],
    national_games: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """One row per player and 1 July: features known that day and the value a year later."""
    valuations = valuations.assign(date=pd.to_datetime(valuations["date"]))
    info = players.set_index("player_id")
    born = pd.to_datetime(info["date_of_birth"], errors="coerce")
    rows = []
    for year in years:
        day, later, before = (pd.Timestamp(f"{y}-07-01") for y in (year, year + 1, year - 1))
        season = player_seasons[player_seasons["season"] == year - 1]
        if season.empty:
            continue
        # The league where he played most; totals over all his first-tier clubs.
        main = season.sort_values("minuti").groupby("player_id").last()
        tot = season.groupby("player_id")[["minuti", "gol", "assist", "partite_club"]].sum()
        ids = tot.index
        now = _value_on(valuations, ids, day)
        nxt = _value_on(valuations, ids, later)
        old = _value_on(valuations, ids, before)
        frame = pd.DataFrame(
            {
                "player_id": ids,
                "anno": year,
                "valore": now["market_value_in_eur"].to_numpy(),
                "valore_dopo": nxt["market_value_in_eur"].to_numpy(),
                "valore_prima": old["market_value_in_eur"].to_numpy(),
                "eta": ((day - born.reindex(ids)).dt.days / 365.25).to_numpy(),
                "campionato": main["competition_id"].reindex(ids).to_numpy(),
                "posizione": main["posizione"].reindex(ids).to_numpy(),
                "quota_minuti": (tot["minuti"] / (90 * tot["partite_club"])).clip(0, 1).to_numpy(),
                "ga90": (
                    90 * (tot["gol"] + tot["assist"]) / tot["minuti"].where(tot["minuti"] >= 450)
                )
                .fillna(0)
                .clip(0, 1.5)
                .to_numpy(),
            }
        )
        if national_games is not None:
            caps = national.before(national_games, pd.Series(ids), day)
            frame["nazionale"] = caps["nazionale"].to_numpy()
            frame["nazionale_4anni"] = caps["nazionale_4anni"].to_numpy()
        fresh = (day - now["date"]).dt.days.to_numpy() <= MAX_AGE_OF_VALUE
        updated = (nxt["date"] > day + pd.Timedelta(days=180)).to_numpy()
        frame = frame[fresh & updated & (frame["valore"] > 0) & (frame["valore_dopo"] > 0)]
        rows.append(frame)
    out = pd.concat(rows, ignore_index=True)
    out["slot"] = slot_of(out["posizione"]).fillna(
        slot_of(out["player_id"].map(info["sub_position"]))
    )
    return out.dropna(subset=["eta"])


def _design(df: pd.DataFrame) -> np.ndarray:
    age = df["eta"].clip(AGES[0], AGES[-1]).round().astype(int)
    log_v = np.log(df["valore"])
    momentum = (log_v - np.log(df["valore_prima"])).fillna(0).clip(-2, 2)
    cols = [
        np.ones(len(df)),
        log_v - 15,  # centred near 3 mln
        momentum,
        df["quota_minuti"].fillna(0),
        df["ga90"],
        df["ga90"] * df["slot"].isin(["DC", "TD", "TS", "POR"]),
    ]
    cols += [(age == a).astype(float) for a in AGES[1:]]
    cols += [(df["slot"] == s).astype(float) for s in SLOTS[1:]]
    league = df["campionato"].where(df["campionato"].isin(LEAGUES), "altro")
    cols += [(league == lg).astype(float) for lg in LEAGUES]
    # Minutes matter more for the young: a 19-year-old who plays is a different asset.
    cols.append(df["quota_minuti"].fillna(0) * (df["eta"] < 23))
    if "nazionale" in df:
        cols.append(np.log1p(df["nazionale"]))
        cols.append(np.log1p(df["nazionale_4anni"]))
    return np.column_stack(cols)


def fit(train: pd.DataFrame, ridge: float = 1.0, iterations: int = 40) -> np.ndarray:
    """Median (least absolute deviation) ridge regression, by reweighted least squares.

    The median rather than the mean: many values do not move at all in a year, and the
    error that matters is the typical one, not the squared one that outliers dominate.
    """
    x = _design(train)
    y = np.log(train["valore_dopo"] / train["valore"]).to_numpy()
    penalty = ridge * np.eye(x.shape[1])
    penalty[0, 0] = 0
    w = np.ones(len(y))
    for _ in range(iterations):
        xw = x * w[:, None]
        coef = np.linalg.solve(xw.T @ x + penalty, xw.T @ y)
        w = 1 / np.maximum(np.abs(y - x @ coef), 0.02)
    return coef


def predict(df: pd.DataFrame, coef: np.ndarray) -> np.ndarray:
    """Predicted value in twelve months, in euros."""
    return df["valore"].to_numpy() * np.exp(_design(df) @ coef)


def age_baseline(train: pd.DataFrame) -> pd.Series:
    """Median change in log value by age: "stays the same, corrected for age"."""
    age = train["eta"].clip(AGES[0], AGES[-1]).round().astype(int)
    return np.log(train["valore_dopo"] / train["valore"]).groupby(age).median()


def evaluate(
    cases: pd.DataFrame, train_years: Iterable[int], test_years: Iterable[int]
) -> pd.DataFrame:
    """Error by value band on ``test_years``: median absolute error in percent, and in mln."""
    train = cases[cases["anno"].isin(list(train_years))]
    test = cases[cases["anno"].isin(list(test_years))].copy()
    coef = fit(train)
    by_age = age_baseline(train)
    age = test["eta"].clip(AGES[0], AGES[-1]).round().astype(int)
    guesses = {
        "modello": predict(test, coef),
        "uguale, corretto per l'età": test["valore"] * np.exp(age.map(by_age).fillna(0)),
        "uguale": test["valore"].to_numpy(),
    }
    test["fascia"] = pd.cut(test["valore"], BANDS, labels=BAND_LABELS, right=False)
    rows = []
    for name, guess in guesses.items():
        guess = np.asarray(guess, dtype=float)
        err_log = np.abs(np.log(guess) - np.log(test["valore_dopo"]))
        err_abs = np.abs(guess - test["valore_dopo"]) / 1e6
        frame = pd.DataFrame({"fascia": test["fascia"], "log": err_log, "mln": err_abs})
        for band, part in [("tutti", frame), *frame.groupby("fascia", observed=True)]:
            rows.append(
                {
                    "metodo": name,
                    "fascia": band,
                    "giocatori": len(part),
                    "errore tipico %": 100 * (np.exp(part["log"].median()) - 1),
                    "errore medio mln": part["mln"].mean(),
                }
            )
    return pd.DataFrame(rows)
