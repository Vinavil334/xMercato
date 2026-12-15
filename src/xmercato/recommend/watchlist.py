"""Watchlist: one snapshot a week of what can change for a player, and the changes.

Each update of the market page adds (or replaces) the snapshot of its week in
``mercato/osservati_settimane.csv``: for every player shown in the app, whether he is out
and until when, games and goals + assists this season (forwards, from the scorers table),
and how likely the Serie A clubs that need him are to buy him. The *Osservati* page keeps a
list of players in the link and shows what moved since the week before.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from xmercato.recommend import availability

FILE = "osservati_settimane.csv"
COLUMNS = [
    "settimana",
    "tm_id",
    "giocatore",
    "club",
    "indisponibile",
    "rientro",
    "partite",
    "gol_assist",
    "probabilita",
    "club_interessato",
    "club_interessati",
]


def week_of(day: pd.Timestamp) -> pd.Timestamp:
    """Monday of the week of ``day``."""
    day = pd.Timestamp(day).normalize()
    return day - pd.Timedelta(days=day.weekday())


def latest_tag(folder: Path) -> str:
    """Tag of the most recent market update in ``folder`` (by results date, then name)."""
    infos = sorted(folder.glob("info_*.json"))
    if not infos:
        raise FileNotFoundError(f"Nessun info_*.json in {folder}")

    def key(path: Path) -> tuple[str, str]:
        return json.loads(path.read_text()).get("risultati_al", ""), path.stem

    return max(infos, key=key).stem.removeprefix("info_")


def snapshot(
    squad: pd.DataFrame,
    candidates: pd.DataFrame,
    forwards: pd.DataFrame | None,
    absences: pd.DataFrame | None,
    day: pd.Timestamp,
) -> pd.DataFrame:
    """The state of every Serie A player and candidate in the week of ``day``.

    ``squad`` is ``rosa_<tag>.csv``, ``candidates`` ``candidati_<tag>.csv``, ``forwards``
    ``forma_attaccanti_<tag>.csv`` and ``absences`` the injury list (``availability.read``).
    """
    squad = squad.dropna(subset=["tm_id"]).reset_index(drop=True)
    ours = pd.DataFrame(
        {
            "tm_id": squad["tm_id"].astype(int),
            "giocatore": squad["giocatore"],
            "club": squad["club"],
        }
    )
    others = candidates.drop_duplicates("tm_id")
    others = pd.DataFrame(
        {
            "tm_id": others["tm_id"].astype(int),
            "giocatore": others["giocatore"],
            "club": others["club_attuale"],
        }
    )
    out = pd.concat([ours, others[~others["tm_id"].isin(ours["tm_id"])]], ignore_index=True)
    out = out.drop_duplicates("tm_id", ignore_index=True)

    out["indisponibile"] = ""
    out["rientro"] = ""
    if absences is not None and len(absences):
        rows = availability.match(squad, absences).dropna().astype(int)
        listed = absences.loc[rows.index].assign(
            tm_id=squad.loc[rows.to_numpy(), "tm_id"].to_numpy()
        )
        listed = listed.drop_duplicates("tm_id").set_index("tm_id")
        out["indisponibile"] = out["tm_id"].map(listed["problema"]).fillna("")
        back = listed["rientro_stimato"].dt.date.astype("string").fillna(listed["rientro"])
        out["rientro"] = out["tm_id"].map(back).fillna("")
        # Listed but with no reason given: still out.
        out.loc[out["tm_id"].isin(listed.index) & (out["indisponibile"] == ""), "indisponibile"] = (
            "indisponibile"
        )

    out["partite"] = np.nan
    out["gol_assist"] = np.nan
    if forwards is not None and len(forwards):
        named = squad.set_index(["club", "giocatore"])["tm_id"]
        keys = pd.MultiIndex.from_frame(forwards[["club", "giocatore"]])
        ids = pd.Series(named.reindex(keys).to_numpy(), index=forwards.index)
        known = forwards.assign(tm_id=ids).dropna(subset=["tm_id"])
        known = known.drop_duplicates("tm_id").set_index(known["tm_id"].astype(int).rename(None))
        out["partite"] = out["tm_id"].map(known["partite"])
        out["gol_assist"] = out["tm_id"].map(known["gol_assist"])

    best = candidates.sort_values("probabilita", ascending=False).drop_duplicates("tm_id")
    best = best.set_index(best["tm_id"].astype(int).rename(None))
    out["probabilita"] = out["tm_id"].map(best["probabilita"]).round(4)
    out["club_interessato"] = out["tm_id"].map(best["club"]).fillna("")
    count = candidates.groupby(candidates["tm_id"].astype(int))["club"].nunique()
    out["club_interessati"] = out["tm_id"].map(count).fillna(0).astype(int)
    out.insert(0, "settimana", week_of(day).date().isoformat())
    return out[COLUMNS]


def upsert(history: pd.DataFrame | None, week: pd.DataFrame) -> pd.DataFrame:
    """``history`` with the snapshot of ``week``'s week replacing any earlier one."""
    if history is None or history.empty:
        return week.reset_index(drop=True)
    keep = history[~history["settimana"].isin(set(week["settimana"]))]
    out = pd.concat([keep, week], ignore_index=True)
    return out.sort_values(["settimana", "tm_id"], ignore_index=True)


def read(path: Path) -> pd.DataFrame | None:
    if not path.exists():
        return None
    return pd.read_csv(path, dtype={"indisponibile": str, "rientro": str, "club_interessato": str})


def changes(history: pd.DataFrame, ids: list[int]) -> pd.DataFrame:
    """For each of ``ids``: this week and the week before, side by side, and what changed.

    Columns: the snapshot columns of the latest week, the same with ``_prima`` for the week
    before (NaN when there is none) and ``novita``, a short Italian text.
    """
    weeks = sorted(history["settimana"].unique())
    now = history[history["settimana"] == weeks[-1]].set_index("tm_id")
    before = (
        history[history["settimana"] == weeks[-2]].set_index("tm_id")
        if len(weeks) > 1
        else now.iloc[:0]
    )
    rows = []
    for tm_id in ids:
        if tm_id not in now.index:
            continue
        row = now.loc[tm_id].to_dict()
        prev = before.loc[tm_id].to_dict() if tm_id in before.index else {}
        row.update({f"{k}_prima": v for k, v in prev.items()})
        row["tm_id"] = tm_id
        row["novita"] = describe(now.loc[tm_id], before.loc[tm_id] if prev else None)
        rows.append(row)
    out = pd.DataFrame(rows)
    for col in COLUMNS:
        if f"{col}_prima" not in out:
            out[f"{col}_prima"] = np.nan
    return out


def _text(value) -> str:
    return "" if pd.isna(value) else str(value)


def when(back: str) -> str:
    """An ISO return date as 22/12, anything else as it is."""
    day = pd.to_datetime(back, errors="coerce", format="%Y-%m-%d")
    return back if pd.isna(day) else day.strftime("%d/%m")


def describe(now: pd.Series, before: pd.Series | None) -> str:
    """What changed for one player since the week before, in a few words."""
    if before is None:
        return "nuovo nella lista della settimana"
    notes = []
    out_now, out_before = _text(now["indisponibile"]), _text(before["indisponibile"])
    if out_now and not out_before:
        back = when(_text(now["rientro"]))
        notes.append("ora indisponibile" + (f" fino al {back}" if back else ""))
    elif out_before and not out_now:
        notes.append("di nuovo disponibile")
    elif out_now and _text(now["rientro"]) != _text(before["rientro"]):
        notes.append(f"rientro spostato a {when(_text(now['rientro'])) or 'data da definire'}")
    if pd.notna(now["gol_assist"]) and pd.notna(before["gol_assist"]):
        games = now["partite"] - before["partite"]
        ga = now["gol_assist"] - before["gol_assist"]
        if games > 0 or ga > 0:
            notes.append(
                f"{ga:+.0f} gol+assist in {games:.0f} " + ("partita" if games == 1 else "partite")
            )
    p_now, p_before = now["probabilita"], before["probabilita"]
    if pd.notna(p_now) and pd.notna(p_before) and abs(p_now - p_before) >= 0.005:
        notes.append(f"probabilità d'acquisto {100 * p_before:.1f}% → {100 * p_now:.1f}%")
    elif pd.notna(p_now) and pd.isna(p_before):
        notes.append(f"ora candidato per {now['club_interessato']}")
    elif pd.isna(p_now) and pd.notna(p_before):
        notes.append("non più tra i candidati")
    if _text(now["club"]) != _text(before["club"]):
        notes.append(f"cambiato club: {before['club']} → {now['club']}")
    return "; ".join(notes) or "nessuna novità"
