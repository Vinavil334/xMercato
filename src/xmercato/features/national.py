"""National-team history of every player, as it was known on a given day.

The Transfermarkt dataset has the caps of each player only as they are today, which would
leak the future into a backtest. It does have every game of the major national-team
tournaments (World Cup, Euro, Copa América, Africa Cup, Asian Cup) with line-ups, so
"how many tournament games had he played by then" can be counted on any past day.
"""

from __future__ import annotations

import pandas as pd


def tournament_games(games: pd.DataFrame, competitions: pd.DataFrame) -> pd.DataFrame:
    """Games of national-team competitions (``game_id``, ``date``)."""
    kinds = competitions["type"].astype(str).str.lower()
    national = competitions.loc[kinds.str.contains("national"), "competition_id"]
    out = games.loc[games["competition_id"].isin(national), ["game_id", "date"]]
    return out.assign(date=pd.to_datetime(out["date"]))


def appearances_by_player(appearances: pd.DataFrame, tournaments: pd.DataFrame) -> pd.DataFrame:
    """One row per player and national-team tournament game played (``player_id``, ``date``)."""
    return appearances[["game_id", "player_id"]].merge(tournaments, on="game_id")[
        ["player_id", "date"]
    ]


def before(played: pd.DataFrame, ids: pd.Series, day: pd.Timestamp) -> pd.DataFrame:
    """For each id: tournament games ever played before ``day`` and in the four years before."""
    past = played[played["date"] < day]
    recent = past[past["date"] >= day - pd.DateOffset(years=4)]
    ever = past.groupby("player_id").size()
    last4 = recent.groupby("player_id").size()
    return pd.DataFrame(
        {
            "nazionale": ids.map(ever).fillna(0).to_numpy(),
            "nazionale_4anni": ids.map(last4).fillna(0).to_numpy(),
        }
    )
