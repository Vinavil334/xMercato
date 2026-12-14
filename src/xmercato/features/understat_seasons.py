"""Serie A player-season table with Understat xG next to Transfermarkt minutes.

One row per Transfermarkt player and Serie A season: minutes, goals and assists from the
Transfermarkt match data, shots, xG, non-penalty xG and xA from the Understat archive
(through the links of :mod:`xmercato.features.player_ids`), role and age.

xA is the xG of the shots a player set up. The archive names the passer but gives no id,
so the name is matched to the players of the same match and side. The archive is complete
up to 2023/24; later seasons get no xG (left empty, not zero).
"""

from __future__ import annotations

import pandas as pd

from xmercato.features.player_ids import fix_text
from xmercato.recommend.slots import slot_of

LAST_FULL_SEASON = 2023  # last season the Understat archive covers in full

COLUMNS = [
    "tm_id", "season", "minuti", "partite", "gol", "assist", "tiri", "xg", "npxg", "xa",
    "slot", "eta",
]  # fmt: skip


def season_of(dates: pd.Series) -> pd.Series:
    """Start year of the season of each date (seasons start in July)."""
    dates = pd.to_datetime(dates)
    return dates.dt.year - (dates.dt.month < 7).astype(int)


def serie_a_minutes(appearances: pd.DataFrame, games: pd.DataFrame) -> pd.DataFrame:
    """Minutes, matches, goals and assists of every player in every Serie A season."""
    league = games.loc[games["competition_id"] == "IT1", ["game_id", "season"]]
    apps = appearances.merge(league, on="game_id")
    return (
        apps.groupby(["player_id", "season"])
        .agg(
            minuti=("minutes_played", "sum"),
            partite=("game_id", "nunique"),
            gol=("goals", "sum"),
            assist=("assists", "sum"),
        )
        .reset_index()
        .rename(columns={"player_id": "tm_id"})
    )


def understat_stats(shots: pd.DataFrame, links: pd.DataFrame) -> pd.DataFrame:
    """Shots, xG, npxG and xA of every linked player and season."""
    to_tm = links.dropna(subset=["tm_id"]).set_index("understat_id")["tm_id"].astype(int)
    s = pd.DataFrame(
        {
            "understat_id": pd.to_numeric(shots["player_id"]).astype(int),
            "nome": shots["player"].map(fix_text),
            "assist_da": shots["player_assisted"].map(fix_text),
            "match_id": shots["match_id"],
            "lato": shots["h_a"].fillna(shots.get("home_away")).astype(str).str[0].str.lower(),
            "season": season_of(shots["date"].astype(str).str.slice(0, 10)),
            "xg": pd.to_numeric(shots["xG"], errors="coerce").fillna(0.0),
            "rigore": shots["situation"].astype(str) == "Penalty",
        }
    )
    s["tm_id"] = s["understat_id"].map(to_tm)
    s["npxg"] = s["xg"].where(~s["rigore"], 0.0)

    shooting = (
        s.dropna(subset=["tm_id"])
        .groupby(["tm_id", "season"])
        .agg(tiri=("xg", "size"), xg=("xg", "sum"), npxg=("npxg", "sum"))
    )

    # The passer, by name among the players who shot for the same side that season.
    names = (
        s.dropna(subset=["tm_id"])
        .groupby(["season", "match_id", "lato", "nome"])["tm_id"]
        .first()
        .reset_index()
    )
    team_names = s.dropna(subset=["tm_id"])[["season", "nome", "tm_id"]].drop_duplicates(
        ["season", "nome"]
    )
    assisted = s.dropna(subset=["assist_da"])
    assisted = assisted[assisted["assist_da"].astype(str).str.len() > 0]
    found = assisted[["season", "match_id", "lato", "assist_da", "xg"]].merge(
        names.rename(columns={"nome": "assist_da", "tm_id": "passatore"}),
        on=["season", "match_id", "lato", "assist_da"],
        how="left",
    )
    missing = found["passatore"].isna()
    found.loc[missing, "passatore"] = (
        found.loc[missing, ["season", "assist_da"]]
        .merge(
            team_names.rename(columns={"nome": "assist_da", "tm_id": "passatore"}),
            on=["season", "assist_da"],
            how="left",
        )["passatore"]
        .to_numpy()
    )
    passing = (
        found.dropna(subset=["passatore"])
        .groupby(["passatore", "season"])["xg"]
        .sum()
        .rename("xa")
        .rename_axis(["tm_id", "season"])
    )
    out = shooting.join(passing, how="outer").fillna(0.0).reset_index()
    out["tm_id"] = out["tm_id"].astype(int)
    out.attrs["xa_trovato"] = float(found["passatore"].notna().mean()) if len(found) else 1.0
    return out


def build(
    shots: pd.DataFrame,
    links: pd.DataFrame,
    appearances: pd.DataFrame,
    games: pd.DataFrame,
    players: pd.DataFrame,
) -> pd.DataFrame:
    minutes = serie_a_minutes(appearances, games)
    stats = understat_stats(shots, links)
    table = minutes.merge(stats, on=["tm_id", "season"], how="left")
    covered = table["season"] <= LAST_FULL_SEASON
    for column in ("tiri", "xg", "npxg", "xa"):
        table.loc[covered, column] = table.loc[covered, column].fillna(0.0)
        table.loc[~covered, column] = float("nan")
    info = players.set_index("player_id")
    table["slot"] = slot_of(table["tm_id"].map(info["sub_position"]))
    table["slot"] = table["slot"].fillna(slot_of(table["tm_id"].map(info["position"])))
    born = pd.to_datetime(table["tm_id"].map(info["date_of_birth"]), errors="coerce")
    start = pd.to_datetime(table["season"].astype(str) + "-09-01")
    table["eta"] = ((start - born).dt.days / 365.25).round(1)
    table.attrs = stats.attrs
    return table[COLUMNS].sort_values(["season", "tm_id"], ignore_index=True)
