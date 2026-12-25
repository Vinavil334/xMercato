"""The title, European and relegation races, simulated every day and kept as a history.

Each snapshot fits the league-table model (``forecast.MARKET``) on the results before a day
and simulates the rest of the season. The daily workflow appends one snapshot per day to
``previsioni/classifica_prevista.csv``; the first time it also rebuilds one per week of the
season so far, from the results known then.

European places are the plain league ones: Champions League 1st-4th, Europa League 5th,
Conference League 6th. The Coppa Italia winner and any extra UEFA place move them in May:
that is left out.
"""

from __future__ import annotations

import pandas as pd

from xmercato.models import forecast, market
from xmercato.sim import season

ZONES = {
    "p_scudetto": (1, 1),
    "p_champions": (1, 4),
    "p_europa": (5, 5),
    "p_conference": (6, 6),
}
RELEGATED = 3
COLUMNS = ["data", "squadra", "punti", "punti_attesi", *ZONES, "p_retrocessione"]
N_SIMS, SEED = 10_000, 2026


def zones(table: pd.DataFrame) -> pd.DataFrame:
    """Per team: current and expected points and the probability of each zone."""
    pos = table.filter(like="pos_")
    n = pos.shape[1]
    out = pd.DataFrame(
        {
            "squadra": table.index,
            "punti": table["points"].to_numpy(),
            "punti_attesi": table["exp_points"].round(1).to_numpy(),
        }
    )
    for name, (first, last) in ZONES.items():
        out[name] = pos.iloc[:, first - 1 : last].sum(axis=1).round(4).to_numpy()
    out["p_retrocessione"] = pos.iloc[:, n - RELEGATED :].sum(axis=1).round(4).to_numpy()
    return out


def snapshot(history: pd.DataFrame, season_start: int, day: pd.Timestamp) -> pd.DataFrame:
    """The races as they looked on ``day`` (results of earlier days only)."""
    day = pd.Timestamp(day).normalize()
    current = history[history["season"] == season_start]
    teams = sorted(set(current["home"]) | set(current["away"]))
    played = current[current["date"] < day].reset_index(drop=True)
    strengths = forecast.fit_as_of(history, season_start, day, forecast.MARKET, teams)
    table = season.simulate(strengths, played, n_sims=N_SIMS, seed=SEED)
    return zones(table).assign(data=day.date().isoformat())[COLUMNS]


def update(
    existing: pd.DataFrame | None, history: pd.DataFrame, season_start: int, today: pd.Timestamp
) -> pd.DataFrame:
    """``existing`` with today's snapshot (replacing one of the same day).

    With no rows for this season yet, first rebuilds one snapshot per week (Tuesdays,
    after the weekend matches) since the season's first match.
    """
    today = pd.Timestamp(today).normalize()
    current = history[history["season"] == season_start]
    first = current["date"].min()
    if existing is not None and len(existing):
        existing = existing[pd.to_datetime(existing["data"]) >= first]
    days = [today]
    if existing is None or existing.empty:
        weekly = pd.date_range(first + pd.Timedelta(days=1), today, freq="W-TUE")
        days = [*weekly[weekly < today], today]
        existing = pd.DataFrame(columns=COLUMNS)
    history = market.with_rates(history, forecast.MARKET.rho)  # once for every day
    fresh = [snapshot(history, season_start, d) for d in days]
    keep = existing[~existing["data"].isin({d.date().isoformat() for d in days})]
    frames = [f for f in [keep, *fresh] if len(f)]
    return pd.concat(frames, ignore_index=True).sort_values(["data", "squadra"], ignore_index=True)
