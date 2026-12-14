"""Link Understat players to Transfermarkt players (phase 2: one identity per player).

Understat shots carry Understat's own player id and name; Transfermarkt match data carry
Transfermarkt's. Names alone are not enough (spellings, nicknames, namesakes), so a link
needs two things:

* **the same matches**: a player who took a shot in a Serie A match on a given day must
  appear in the Transfermarkt line-ups of a Serie A match that day. Candidates are the
  Transfermarkt players who played on most of the days the Understat player shot;
* **a similar name**, among those candidates (teammates, mostly).

The best candidate is kept when its name is close enough and clearly ahead of the second.
Cases the rule cannot settle go in a hand-kept corrections file (``understat_id,tm_id``),
which always wins.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from xmercato.rose_sync import similarity

MIN_SHARE = 0.6  # share of the Understat player's match days the candidate must have played
MIN_NAME = 0.75  # name similarity needed for an automatic link
MARGIN = 0.1  # the best name must beat the second best by this much

COLUMNS = [
    "understat_id", "understat_nome", "tm_id", "tm_nome", "giornate", "in_comune",
    "somiglianza", "metodo", "tiri", "xg",
]  # fmt: skip


def fix_text(value: object) -> object:
    """Undo UTF-8 read as Latin-1 ('LÃ³pez' -> 'López'); leave anything else as it is."""
    if not isinstance(value, str):
        return value
    try:
        return value.encode("latin1").decode("utf8")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return value


def understat_days(shots: pd.DataFrame) -> pd.DataFrame:
    """One row per Understat player and match day, with shots and xG."""
    out = pd.DataFrame(
        {
            "understat_id": pd.to_numeric(shots["player_id"]).astype(int),
            "understat_nome": shots["player"].map(fix_text),
            "date": pd.to_datetime(shots["date"].astype(str).str.slice(0, 10)),
            "xg": pd.to_numeric(shots["xG"], errors="coerce").fillna(0.0),
        }
    )
    return (
        out.groupby(["understat_id", "date"])
        .agg(understat_nome=("understat_nome", "first"), tiri=("xg", "size"), xg=("xg", "sum"))
        .reset_index()
    )


def tm_days(
    appearances: pd.DataFrame, games: pd.DataFrame, competition: str = "IT1"
) -> pd.DataFrame:
    """One row per Transfermarkt player and day he played in ``competition``."""
    league = games.loc[games["competition_id"] == competition, ["game_id", "date"]]
    days = appearances[["game_id", "player_id"]].merge(league, on="game_id")
    days = days.assign(date=pd.to_datetime(days["date"]))
    return days[["player_id", "date"]].drop_duplicates().rename(columns={"player_id": "tm_id"})


def read_corrections(path: str | Path | None) -> pd.DataFrame:
    if path is None or not Path(path).exists():
        return pd.DataFrame({"understat_id": pd.Series(dtype=int), "tm_id": pd.Series(dtype=int)})
    table = pd.read_csv(path, comment="#")
    return table[["understat_id", "tm_id"]].astype(int)


def link(
    shots: pd.DataFrame,
    appearances: pd.DataFrame,
    games: pd.DataFrame,
    players: pd.DataFrame,
    corrections: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """One row per Understat player: the linked Transfermarkt player, or none.

    ``metodo`` is "automatico", "correzione" or "" (not linked); ``in_comune`` counts the
    Understat match days on which the Transfermarkt player also played.
    """
    us = understat_days(shots)
    tm = tm_days(appearances, games)
    per_player = us.groupby("understat_id").agg(
        understat_nome=("understat_nome", "first"),
        giornate=("date", "nunique"),
        tiri=("tiri", "sum"),
        xg=("xg", "sum"),
    )
    overlap = (
        us[["understat_id", "date"]]
        .merge(tm, on="date")
        .groupby(["understat_id", "tm_id"])
        .size()
        .rename("in_comune")
        .reset_index()
    )
    overlap = overlap.join(per_player["giornate"], on="understat_id")
    overlap = overlap[overlap["in_comune"] >= MIN_SHARE * overlap["giornate"]]
    names = players.set_index("player_id")["name"]
    overlap = overlap.assign(
        tm_nome=overlap["tm_id"].map(names).fillna(""),
        understat_nome=overlap["understat_id"].map(per_player["understat_nome"]),
    )
    overlap["somiglianza"] = [
        similarity(a, b) for a, b in zip(overlap["understat_nome"], overlap["tm_nome"], strict=True)
    ]
    ranked = overlap.sort_values(
        ["understat_id", "somiglianza", "in_comune"], ascending=[True, False, False]
    )
    rank = ranked.groupby("understat_id").cumcount()
    best = ranked[rank == 0].set_index("understat_id")
    second = ranked[rank == 1].set_index("understat_id")["somiglianza"]
    gap = best["somiglianza"] - second.reindex(best.index).fillna(0.0)
    ok = (best["somiglianza"] >= MIN_NAME) & (gap >= MARGIN)

    out = per_player.copy()
    out["tm_id"] = best["tm_id"].where(ok)
    out["tm_nome"] = best["tm_nome"].where(ok)
    out["in_comune"] = best["in_comune"].where(ok)
    out["somiglianza"] = best["somiglianza"].where(ok)
    out["metodo"] = ok.reindex(out.index, fill_value=False).map({True: "automatico", False: ""})

    if corrections is not None and len(corrections):
        fixed = corrections.set_index("understat_id")["tm_id"]
        fixed = fixed[fixed.index.isin(out.index)]
        out.loc[fixed.index, "tm_id"] = fixed
        out.loc[fixed.index, "tm_nome"] = fixed.map(names)
        out.loc[fixed.index, "metodo"] = "correzione"
        out.loc[fixed.index, ["in_comune", "somiglianza"]] = None

    out = out.reset_index()
    out["tm_id"] = out["tm_id"].astype("Int64")
    out["in_comune"] = out["in_comune"].astype("Int64")
    out["xg"] = out["xg"].round(3)
    return out[COLUMNS].sort_values("xg", ascending=False, ignore_index=True)


def coverage(links: pd.DataFrame) -> pd.Series:
    """Share of players, shots and xG whose shooter is linked."""
    done = links["tm_id"].notna()
    return pd.Series(
        {
            "giocatori": done.mean(),
            "tiri": links.loc[done, "tiri"].sum() / links["tiri"].sum(),
            "xg": links.loc[done, "xg"].sum() / links["xg"].sum(),
        }
    )


def duplicates(links: pd.DataFrame) -> pd.DataFrame:
    """Transfermarkt players linked to more than one Understat id (to check by hand)."""
    linked = links[links["tm_id"].notna()]
    return linked[linked["tm_id"].duplicated(keep=False)].sort_values("tm_id")
