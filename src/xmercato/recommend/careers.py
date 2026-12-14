"""Season-by-season record of the players shown in the app, and players alike.

``careers`` is written by ``xmercato mercato suggerisci`` next to the squads and candidates
(the app has no Transfermarkt tables). ``similar`` runs in the app.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from xmercato.recommend.candidates import LEAGUE_GROUPS

COLUMNS = [
    "tm_id", "stagione", "club", "campionato", "partite", "titolare", "minuti",
    "partite_club", "gol", "assist", "valore_inizio", "valore_fine",
]  # fmt: skip


def careers(
    player_seasons: pd.DataFrame,
    clubs: pd.DataFrame,
    competitions: pd.DataFrame | None,
    ids: pd.Series,
    since: int,
) -> pd.DataFrame:
    """League rows of ``ids`` from ``since``: one per player, season and club; values in mln."""
    rows = player_seasons[
        player_seasons["player_id"].isin(set(ids.dropna().astype(int)))
        & (player_seasons["season"] >= since)
    ]
    names = clubs.set_index("club_id")["name"]
    league = rows["competition_id"].map(LEAGUE_GROUPS)
    if competitions is not None and "name" in competitions:
        named = competitions.set_index("competition_id")["name"].str.replace("-", " ").str.title()
        league = league.fillna(rows["competition_id"].map(named))
    out = pd.DataFrame(
        {
            "tm_id": rows["player_id"].astype(int),
            "stagione": rows["season"].astype(int),
            "club": rows["club_id"].map(names).fillna(""),
            "campionato": league.fillna(rows["competition_id"]),
            **{
                c: rows[c]
                for c in ("partite", "titolare", "minuti", "partite_club", "gol", "assist")
            },
            "valore_inizio": rows["valore_inizio"] / 1e6,
            "valore_fine": rows["valore_fine"] / 1e6,
        }
    )
    return out.sort_values(["tm_id", "stagione", "minuti"], ignore_index=True)[COLUMNS].round(2)


def by_season(career: pd.DataFrame) -> pd.DataFrame:
    """One row per player and season (clubs added up), with minutes share and per-90s."""
    if career.empty:
        return career.assign(quota_minuti=[], ga90=[])
    agg = career.groupby(["tm_id", "stagione"]).agg(
        club=("club", lambda s: " / ".join(dict.fromkeys(s))),
        campionato=("campionato", lambda s: " / ".join(dict.fromkeys(s))),
        partite=("partite", "sum"),
        titolare=("titolare", "sum"),
        minuti=("minuti", "sum"),
        partite_club=("partite_club", "sum"),
        gol=("gol", "sum"),
        assist=("assist", "sum"),
        valore_fine=("valore_fine", "last"),
    )
    agg["quota_minuti"] = (agg["minuti"] / (90 * agg["partite_club"])).clip(0, 1)
    agg["ga90"] = np.where(
        agg["minuti"] >= 270,
        90 * (agg["gol"] + agg["assist"]) / agg["minuti"].clip(lower=1),
        np.nan,
    )
    return agg.reset_index()


FEATURES = {"eta": 1.0, "log_valore": 1.5, "quota_minuti": 1.0, "ga90": 1.0}


def similar(players: pd.DataFrame, tm_id: int, n: int = 8) -> pd.DataFrame:
    """The ``n`` players of the same slot nearest to ``tm_id``.

    ``players`` has one row per player with ``slot``, ``eta``, ``valore`` (mln),
    ``quota_minuti`` and ``ga90`` of the last season. Distance on standardized features
    (value on a log scale and weighted more); a missing feature is left out of the
    comparison, not imputed.
    """
    players = players.drop_duplicates("tm_id").set_index("tm_id")
    if tm_id not in players.index:
        return players.iloc[:0].reset_index()
    me = players.loc[tm_id]
    pool = players[(players["slot"] == me["slot"]) & (players.index != tm_id)].copy()
    feats = pd.DataFrame(
        {
            "eta": players["eta"],
            "log_valore": np.log(players["valore"].clip(lower=0.1)),
            "quota_minuti": players["quota_minuti"],
            "ga90": players["ga90"],
        }
    )
    z = (feats - feats.mean()) / feats.std(ddof=0).replace(0, 1)
    diff = (z.loc[pool.index] - z.loc[tm_id]) ** 2 * pd.Series(FEATURES)
    pool["distanza"] = np.sqrt(diff.mean(axis=1, skipna=True))
    return pool.dropna(subset=["distanza"]).nsmallest(n, "distanza").reset_index()
