"""Find a replacement: the players who do on the pitch what a given player does.

Unlike :func:`xmercato.recommend.careers.similar`, which also matches value and age (players
*like* him), this matches only how he plays: minutes, starts, goals and assists at Serie A
level, the projection for this season and, where there are, the defensive numbers. Price and
age are left as filters, so that the question "who plays like him for less?" has an answer.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from xmercato.recommend import careers

# Field -> weight. Goals and assists are at Serie A level (``*_a`` columns of app_players).
PROFILE = {
    "quota_minuti": 1.0,
    "quota_titolare": 1.0,
    "gol90_a": 1.5,
    "assist90_a": 1.5,
    "ga90_previsti": 1.0,
    "recuperi90": 1.5,
    "duelli_vinti_pct": 1.0,
    "passaggi_chiave90": 1.0,
}
NO_GOALS = {"POR"}  # goalkeepers: only minutes and starts
MIN_SHARED = 2  # fields both players must have to be compared
WHERE = {"tutti": None, "serie_a": True, "estero": False}


def profile_fields(slot: str, players: pd.DataFrame) -> list[str]:
    fields = ["quota_minuti", "quota_titolare"]
    if slot not in NO_GOALS:
        fields += [f for f in PROFILE if f not in fields]
    return [f for f in fields if f in players]


def find(
    players: pd.DataFrame,
    tm_id: int,
    max_value: float | None = None,
    max_age: float | None = None,
    where: str = "tutti",
    n: int = 15,
) -> pd.DataFrame:
    """Players of ``tm_id``'s slot ranked by how closely they play like him.

    ``players``: :func:`xmercato.recommend.careers.app_players`. ``where``: "tutti",
    "serie_a" (in a Serie A squad now) or "estero". Teammates are left out. Adds
    ``distanza`` and ``somiglianza`` (0-100, 100 = same numbers).
    """
    players = players.drop_duplicates("tm_id").set_index("tm_id")
    if tm_id not in players.index:
        return players.iloc[:0].reset_index()
    me = players.loc[tm_id]
    same = players[players["slot"] == me["slot"]]
    fields = profile_fields(me["slot"], players)
    weights = pd.Series({f: PROFILE[f] for f in fields})
    feats = same[fields].astype(float)
    z = (feats - feats.mean()) / feats.std(ddof=0).replace(0, 1)
    diff = (z - z.loc[tm_id]) ** 2 * weights
    shared = diff.notna().sum(axis=1)
    distance = np.sqrt(diff.sum(axis=1, min_count=1) / (diff.notna() * weights).sum(axis=1))
    out = same.assign(distanza=distance.where(shared >= MIN_SHARED))
    out = out[(out.index != tm_id) & (out["club"] != me["club"])].dropna(subset=["distanza"])
    if max_value is not None:
        out = out[out["valore"] <= max_value]
    if max_age is not None:
        out = out[out["eta"] <= max_age]
    in_italy = WHERE.get(where)
    if in_italy is not None:
        out = out[(out["campionato"] == "Serie A") == in_italy]
    out = out.assign(somiglianza=(100 * np.exp(-out["distanza"])).round(0))
    return out.nsmallest(n, "distanza").reset_index()


def compare(players: pd.DataFrame, tm_id: int, others: list[int]) -> pd.DataFrame:
    """Percentiles of ``tm_id`` and ``others`` on his role's radar axes (for a chart)."""
    slot = players.drop_duplicates("tm_id").set_index("tm_id").at[tm_id, "slot"]
    level = players.assign(gol90=players["gol90_a"], assist90=players["assist90_a"])
    return careers.percentiles(level, [tm_id, *others], slot)
