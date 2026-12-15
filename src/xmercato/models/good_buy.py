"""Probability that a summer signing turns out a good buy (phase 4 of the roadmap).

The definition (docs/STUDIO.md, decisions of 16/11/2026), applied to summer signings of
Big 5 clubs:

* **expected role** on the day: titolare, rotazione or riserva, from the player's value
  against the club's eleventh most valuable player of the season before;
* **minutes**: over the first two seasons, the share of the buying club's league minutes
  he played must reach a threshold that depends on the role (40% for a starter, lower in
  proportion for the others). Time on loan elsewhere counts as zero;
* **value**: two years later, at least what a player of his age keeps on average.

A logistic regression on what was known on the day (value, age, role, leagues, last
season's minutes and goals plus assists per 90) gives the probability, checked for
calibration on later summers against the base rate.
"""

from __future__ import annotations

from collections.abc import Iterable

import numpy as np
import pandas as pd

from xmercato.evaluation.needs_backtest import arrivals, clubs_of_season
from xmercato.features import national
from xmercato.recommend.slots import slot_of

BIG5 = ["GB1", "ES1", "IT1", "L1", "FR1"]
ROLES = ["titolare", "rotazione", "riserva"]
STARTER_SHARE = 0.40  # minutes threshold for a player bought to start


def _value_on(valuations: pd.DataFrame, ids: pd.Series, day: pd.Timestamp) -> np.ndarray:
    v = valuations[valuations["date"] <= day].sort_values("date").groupby("player_id").last()
    return ids.map(v["market_value_in_eur"]).to_numpy(dtype=float)


LOAN_DAYS = 400


def _loans(transfers: pd.DataFrame, moves: pd.DataFrame) -> pd.Series:
    """True for each move followed by a move back to the selling club within ``LOAN_DAYS``."""
    t = transfers.assign(date=pd.to_datetime(transfers["transfer_date"], errors="coerce"))
    m = moves.assign(date=pd.to_datetime(moves["transfer_date"], errors="coerce")).reset_index(
        drop=True
    )
    back = (
        m[["player_id", "from_club_id", "to_club_id", "date"]]
        .reset_index()
        .merge(
            t[["player_id", "from_club_id", "to_club_id", "date"]],
            left_on=["player_id", "to_club_id", "from_club_id"],
            right_on=["player_id", "from_club_id", "to_club_id"],
            suffixes=("", "_poi"),
        )
    )
    gap = (back["date_poi"] - back["date"]).dt.days
    loans = set(back.loc[(gap > 0) & (gap <= LOAN_DAYS), "index"])
    return pd.Series([i in loans for i in range(len(m))])


def signings(
    transfers: pd.DataFrame,
    player_seasons: pd.DataFrame,
    valuations: pd.DataFrame,
    players: pd.DataFrame,
    years: Iterable[int],
    national_games: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """Summer signings of Big 5 clubs, with what was known then and what happened after."""
    valuations = valuations.assign(date=pd.to_datetime(valuations["date"]))
    info = players.set_index("player_id")
    born = pd.to_datetime(info["date_of_birth"], errors="coerce")
    club_games = player_seasons.groupby(["club_id", "season"])["partite_club"].max()
    rows = []
    for year in years:
        clubs = set().union(*(clubs_of_season(player_seasons, year, lg) for lg in BIG5))
        moves = arrivals(transfers, clubs, year, "estate")
        moves = moves.drop_duplicates("player_id", keep="last")
        if moves.empty:
            continue
        day = pd.Timestamp(f"{year}-07-01")
        ids = moves["player_id"].reset_index(drop=True)
        buyer = moves["to_club_id"].reset_index(drop=True)
        frame = pd.DataFrame({"player_id": ids, "club_id": buyer, "anno": year})
        # Known on the day: the fee, and whether it is a loan (he went back to the seller
        # within about a season, which the clubs agreed when they signed).
        fee = (
            pd.to_numeric(moves["transfer_fee"], errors="coerce")
            if "transfer_fee" in moves
            else None
        )
        frame["costo"] = fee.to_numpy(dtype=float) if fee is not None else np.nan
        frame["prestito"] = _loans(transfers, moves).to_numpy()
        frame["valore"] = _value_on(valuations, ids, day + pd.Timedelta(days=60))
        frame["valore_dopo"] = _value_on(valuations, ids, pd.Timestamp(f"{year + 2}-07-01"))
        frame["eta"] = ((day - ids.map(born)).dt.days / 365.25).to_numpy()
        # Trend before the move: value a year earlier, and minutes two seasons before.
        earlier = _value_on(valuations, ids, day - pd.Timedelta(days=305))
        frame["tendenza_valore"] = np.log(
            np.clip(frame["valore"].to_numpy(), 25_000, None) / np.clip(earlier, 25_000, None)
        )
        two = player_seasons[player_seasons["season"] == year - 2]
        tot2 = two.groupby("player_id")[["minuti", "partite_club"]].sum()
        frame["quota_due_prima"] = (
            ids.map(tot2["minuti"] / (90 * tot2["partite_club"])).fillna(0).clip(0, 1).to_numpy()
        )
        if national_games is not None:
            caps = national.before(national_games, ids, day)
            frame["nazionale"] = caps["nazionale"].to_numpy()
            frame["nazionale_4anni"] = caps["nazionale_4anni"].to_numpy()

        # Last season, wherever he played.
        last = player_seasons[player_seasons["season"] == year - 1]
        tot = last.groupby("player_id")[["minuti", "gol", "assist", "partite_club"]].sum()
        main = last.sort_values("minuti").groupby("player_id").last()
        frame["campionato_prima"] = ids.map(main["competition_id"]).fillna("altro").to_numpy()
        frame["quota_prima"] = (
            ids.map(tot["minuti"] / (90 * tot["partite_club"])).fillna(0).clip(0, 1).to_numpy()
        )
        ga = 90 * (tot["gol"] + tot["assist"]) / tot["minuti"].where(tot["minuti"] >= 450)
        frame["ga90_prima"] = ids.map(ga).fillna(0).clip(0, 1.5).to_numpy()
        frame["slot"] = (
            slot_of(ids.map(main["posizione"]))
            .fillna(slot_of(ids.map(info["sub_position"])))
            .to_numpy()
        )

        # Expected role: value against the club's eleventh most valuable player.
        squad = last[last["club_id"].isin(set(buyer))][["player_id", "club_id"]].drop_duplicates()
        squad = squad.assign(v=_value_on(valuations, squad["player_id"], day))
        eleventh = squad.groupby("club_id")["v"].apply(
            lambda v: v.nlargest(11).iloc[-1] if len(v.dropna()) >= 11 else np.nan
        )
        frame["rapporto_rosa"] = (frame["valore"] / buyer.map(eleventh)).to_numpy()
        frame["campionato_club"] = buyer.map(
            player_seasons[player_seasons["season"] == year]
            .groupby("club_id")["competition_id"]
            .first()
        ).to_numpy()

        # What happened: share of the buyer's league minutes over two seasons.
        after = player_seasons[
            player_seasons["season"].isin([year, year + 1])
            & player_seasons["competition_id"].isin(BIG5)
        ]
        played = after.groupby(["player_id", "club_id"])["minuti"].sum()
        # A season the club spent outside the first tier (relegated) is left out.
        games = sum(
            buyer.map(lambda c, s=s: club_games.get((c, s), 0)).astype(float)
            for s in (year, year + 1)
        )
        mins = [played.get((p, c), 0.0) for p, c in zip(ids, buyer, strict=True)]
        share = np.asarray(mins) / (90 * games.where(games > 0))
        frame["quota_dopo"] = pd.Series(share).clip(0, 1).to_numpy()
        rows.append(frame)
    out = pd.concat(rows, ignore_index=True)
    out = out.dropna(subset=["valore", "eta", "rapporto_rosa", "quota_dopo"])
    out["ruolo"] = np.select(
        [out["rapporto_rosa"] >= 1, out["rapporto_rosa"] >= 0.5], ROLES[:2], ROLES[2]
    )
    return out


def label(cases: pd.DataFrame, train: pd.DataFrame, age_change: pd.Series) -> pd.Series:
    """1 if the signing met both criteria. Thresholds come from ``train`` only.

    Minutes: 40% for a starter; for the other roles, 40% scaled by their median share
    against the starters' median share. Value: two years of the median change by age.
    """
    median_share = train.groupby("ruolo")["quota_dopo"].median()
    threshold = STARTER_SHARE * median_share / median_share["titolare"]
    minutes_ok = cases["quota_dopo"] >= cases["ruolo"].map(threshold)
    a = cases["eta"].round().clip(age_change.index.min(), age_change.index.max()).astype(int)
    a1 = (a + 1).clip(upper=age_change.index.max())
    expected = cases["valore"] * np.exp(a.map(age_change).fillna(0) + a1.map(age_change).fillna(0))
    value_ok = cases["valore_dopo"].fillna(0) >= expected
    return (minutes_ok & value_ok).astype(int)


def design(df: pd.DataFrame) -> np.ndarray:
    log_v = np.log(df["valore"].clip(lower=25_000)) - 15
    age = df["eta"]
    cols = [
        np.ones(len(df)),
        log_v,
        (age - 24) / 4,
        ((age - 24) / 4) ** 2,
        np.log(df["rapporto_rosa"].clip(0.05, 20)),
        df["quota_prima"],
        df["ga90_prima"],
        (df["campionato_prima"] == df["campionato_club"]).astype(float),
        df["campionato_prima"].isin(BIG5).astype(float),
    ]
    cols += [(df["ruolo"] == r).astype(float) for r in ROLES[1:]]
    cols += [
        (df["slot"] == s).astype(float) for s in ["POR", "DC", "TD", "TS", "TRQ", "ALI", "ATT"]
    ]
    cols += [(df["campionato_club"] == lg).astype(float) for lg in BIG5[1:]]
    if "costo" in df:
        fee = df["costo"].fillna(0)
        cols.append((fee > 0).astype(float))
        cols.append(np.log((fee + 25_000) / df["valore"].clip(lower=25_000)) * (fee > 0))
    if "tendenza_valore" in df:
        cols.append(df["tendenza_valore"].fillna(0).clip(-2, 2))
        cols.append(df["quota_due_prima"])
    if "nazionale" in df:
        cols.append(np.log1p(df["nazionale"]))
        cols.append(np.log1p(df["nazionale_4anni"]))
    return np.column_stack(cols)


def fit(x: np.ndarray, y: np.ndarray, ridge: float = 1.0, steps: int = 30) -> np.ndarray:
    """Ridge logistic regression by Newton's method."""
    b = np.zeros(x.shape[1])
    penalty = ridge * np.eye(x.shape[1])
    penalty[0, 0] = 0
    for _ in range(steps):
        p = 1 / (1 + np.exp(-(x @ b)))
        grad = x.T @ (p - y) + penalty @ b
        hess = (x * (p * (1 - p))[:, None]).T @ x + penalty
        b -= np.linalg.solve(hess, grad)
    return b


def predict(x: np.ndarray, b: np.ndarray) -> np.ndarray:
    return 1 / (1 + np.exp(-(x @ b)))


def evaluate(
    cases: pd.DataFrame,
    age_change: pd.Series,
    train_years: Iterable[int],
    test_years: Iterable[int],
) -> tuple[pd.DataFrame, pd.DataFrame, pd.Series]:
    """(scores, calibration table, base rate by role) on ``test_years``."""
    train = cases[cases["anno"].isin(list(train_years))].copy()
    test = cases[cases["anno"].isin(list(test_years))].copy()
    train["buono"] = label(train, train, age_change)
    test["buono"] = label(test, train, age_change)
    b = fit(design(train), train["buono"].to_numpy())
    p = predict(design(test), b)
    y = test["buono"].to_numpy()
    base = np.full(len(y), train["buono"].mean())
    by_role = test["ruolo"].map(train.groupby("ruolo")["buono"].mean()).to_numpy()

    def scores(q: np.ndarray) -> dict:
        q = np.clip(q, 1e-6, 1 - 1e-6)
        order = np.argsort(q)
        ranks = np.empty(len(q))
        ranks[order] = np.arange(1, len(q) + 1)
        pos = y == 1
        auc = (ranks[pos].sum() - pos.sum() * (pos.sum() + 1) / 2) / (pos.sum() * (~pos).sum())
        return {
            "Brier": float(np.mean((q - y) ** 2)),
            "log loss": float(-np.mean(y * np.log(q) + (1 - y) * np.log(1 - q))),
            "AUC": float(auc),
        }

    table = pd.DataFrame(
        {
            "modello": scores(p),
            "frequenza per ruolo": scores(by_role),
            "frequenza di base": scores(base),
        }
    ).T
    bins = pd.cut(p, [0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 1.0])
    calib = (
        pd.DataFrame({"fascia": bins, "prevista": p, "vera": y})
        .groupby("fascia", observed=True)
        .agg(acquisti=("vera", "size"), prevista=("prevista", "mean"), vera=("vera", "mean"))
    )
    rates = test.groupby("ruolo")["buono"].agg(["size", "mean"])
    return table, calib, rates


# Bands shown in the app. On the 2021-2024 check (permanent signings, with the fee) the
# signings the model put under 35% succeeded about 29% of the time, 35-50% about 38%,
# over 50% about 53%: wide bands, because the model only tells them apart so much.
BANDS = [(0.0, "bassa"), (0.35, "media"), (0.5, "alta")]


def final_model(cases: pd.DataFrame, age_change: pd.Series) -> np.ndarray:
    """Coefficients from every permanent signing with a known outcome (the chosen variant)."""
    signed = cases[~cases["prestito"]].drop(
        columns=["nazionale", "nazionale_4anni", "tendenza_valore", "quota_due_prima"],
        errors="ignore",
    )
    y = label(signed, signed, age_change).to_numpy()
    return fit(design(signed), y)


def band(p: np.ndarray) -> np.ndarray:
    labels = np.full(len(p), BANDS[0][1], dtype=object)
    for low, name in BANDS[1:]:
        labels[p >= low] = name
    return labels


def candidate_cases(candidates: pd.DataFrame, eleventh: pd.Series, leagues: dict) -> pd.DataFrame:
    """The app's candidates in the shape of ``signings``, as if bought at market value.

    ``eleventh``: value (euro) of each buying club's eleventh most valuable player.
    ``leagues``: league label -> Transfermarkt competition id.
    """
    value = candidates["valore_mln"] * 1e6
    minutes = candidates["minuti_quota"].fillna(0) * 38 * 90
    ga = 90 * (candidates["gol"].fillna(0) + candidates["assist"].fillna(0))
    return pd.DataFrame(
        {
            "valore": value,
            "eta": candidates["eta"],
            "rapporto_rosa": value / candidates["club"].map(eleventh),
            "quota_prima": candidates["minuti_quota"].fillna(0).clip(0, 1),
            "ga90_prima": (ga / minutes.where(minutes >= 450)).fillna(0).clip(0, 1.5),
            "campionato_prima": candidates["campionato_2025_26"].map(leagues).fillna("altro"),
            "campionato_club": "IT1",
            "ruolo": candidates["ruolo_previsto"],
            "slot": candidates["slot"],
            "costo": value,
        },
        index=candidates.index,
    )
