"""Defensive numbers per 90 minutes, from API-Football, joined to the Transfermarkt players.

The two sources share no id. A player is the same when the date of birth is the same and
the names are close enough (``rose_sync.similarity`` on the full name, or on the surname
alone, since one source often gives two surnames or a nickname).
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from xmercato.rose_sync import similarity

MIN_MINUTES = 450  # five full games: below this the per-90s are noise
NAME_MATCH = 0.75

COLUMNS = [
    "tm_id",
    "minuti_dif",
    "contrasti90",
    "intercetti90",
    "recuperi90",
    "duelli_vinti_pct",
    "passaggi_chiave90",
    "dribbling90",
]


def per_player(stats: pd.DataFrame) -> pd.DataFrame:
    """One row per API-Football player: the season's totals over his teams and per-90s."""
    num = ["minuti", "contrasti", "intercetti", "blocchi", "duelli", "duelli_vinti",
           "passaggi_chiave", "dribbling_riusciti"]  # fmt: skip
    stats = stats.assign(**{c: pd.to_numeric(stats[c], errors="coerce") for c in num})
    keys = ["api_id", "giocatore", "nome", "cognome", "nascita"]
    totals = stats.groupby("api_id", as_index=False).agg(
        **{k: (k, "first") for k in keys[1:]}, **{c: (c, "sum") for c in num}
    )
    minutes = totals["minuti"].where(totals["minuti"] >= MIN_MINUTES)
    per90 = 90 / minutes
    return totals.assign(
        contrasti90=totals["contrasti"] * per90,
        intercetti90=totals["intercetti"] * per90,
        recuperi90=(totals["contrasti"] + totals["intercetti"]) * per90,
        duelli_vinti_pct=np.where(
            minutes.notna() & (totals["duelli"] > 0),
            100 * totals["duelli_vinti"] / totals["duelli"].where(totals["duelli"] > 0),
            np.nan,
        ),
        passaggi_chiave90=totals["passaggi_chiave"] * per90,
        dribbling90=totals["dribbling_riusciti"] * per90,
    )


def match(api: pd.DataFrame, tm: pd.DataFrame) -> pd.Series:
    """For each row of ``api`` (from :func:`per_player`), the Transfermarkt id or NaN.

    ``tm`` needs ``player_id``, ``name``, ``last_name`` and ``date_of_birth``.
    """
    born = pd.to_datetime(tm["date_of_birth"].astype(str).str[:10], errors="coerce")
    born = born.dt.date.astype("string")
    by_birth = tm.assign(nascita=born).dropna(subset=["nascita"]).groupby("nascita")
    groups = {day: rows for day, rows in by_birth}
    out = pd.Series(np.nan, index=api.index)
    full = (api["nome"].fillna("") + " " + api["cognome"].fillna("")).str.strip()
    for i, day, name, first_last, last in zip(
        api.index,
        api["nascita"].astype("string"),
        api["giocatore"],
        full,
        api["cognome"],
        strict=True,
    ):
        same_day = groups.get(day)
        if same_day is None:
            continue
        best, best_id = 0.0, None
        for pid, tm_name, tm_last in zip(
            same_day["player_id"], same_day["name"], same_day["last_name"], strict=True
        ):
            score = max(
                similarity(str(name), str(tm_name)),
                similarity(str(first_last), str(tm_name)),
                similarity(str(last), str(tm_last)) if pd.notna(last) and pd.notna(tm_last) else 0,
            )
            if score > best:
                best, best_id = score, pid
        if best >= NAME_MATCH or (len(same_day) == 1 and best >= 0.5):
            out[i] = best_id
    return out


def for_app(stats: pd.DataFrame, tm: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Per-90 defensive numbers by Transfermarkt id, and how many players were matched."""
    api = per_player(stats)
    api["tm_id"] = match(api, tm)
    found = api.dropna(subset=["tm_id"]).copy()
    found["tm_id"] = found["tm_id"].astype(int)
    found = found.sort_values("minuti", ascending=False).drop_duplicates("tm_id")
    out = found.rename(columns={"minuti": "minuti_dif"})[COLUMNS].round(3)
    return out.reset_index(drop=True), {"giocatori": len(api), "abbinati": len(found)}
