"""Market "what if": a club buys or sells players; what changes in its needs and strength.

The squad change goes through the same pieces as the rest of the app: the needs table
(:func:`xmercato.recommend.market.needs_from_parts`) and the value of the likely eleven,
turned into factors on goals scored and conceded with the elasticities estimated from the
bookmakers (:mod:`xmercato.models.lineups`). A player bought from another Serie A club
leaves that club's squad too.
"""

from __future__ import annotations

from dataclasses import replace

import numpy as np
import pandas as pd

from xmercato.models import lineups
from xmercato.recommend import market

ROLE_OF_SLOT = {
    "POR": "POR", "DC": "DIF", "TD": "DIF", "TS": "DIF",
    "CC": "CEN", "TRQ": "CEN", "ALI": "ATT", "ATT": "ATT",
}  # fmt: skip
BOUGHT = "acquisto simulato"


def new_squad(
    squad: pd.DataFrame, club: str, sold: list[int], bought: pd.DataFrame
) -> pd.DataFrame:
    """``squad`` after ``club`` sells the rows ``sold`` and buys the players in ``bought``.

    ``bought`` has ``tm_id``, ``giocatore``, ``slot``, ``eta``, ``valore`` and ``scadenza``
    (as in :func:`xmercato.recommend.careers.app_players`). A bought player who is in another
    club's squad is removed from it.
    """
    ids = set(bought["tm_id"].astype(int))
    elsewhere = squad["tm_id"].isin(ids) & (squad["club"] != club)
    keep = squad.drop(index=[i for i in sold if i in squad.index])
    keep = keep[~(keep["tm_id"].isin(ids) & (keep["club"] != club))]
    already = set(keep.loc[keep["club"] == club, "tm_id"].dropna().astype(int))
    bought = bought[~bought["tm_id"].isin(already)]
    rows = pd.DataFrame(
        {
            "club": club,
            "giocatore": bought["giocatore"].to_numpy(),
            "ruolo": bought["slot"].map(ROLE_OF_SLOT).to_numpy(),
            "slot": bought["slot"].to_numpy(),
            "eta": bought["eta"].to_numpy(),
            "valore": bought["valore"].to_numpy(),
            "scadenza": bought["scadenza"].to_numpy(),
            "tipo": BOUGHT,
            "in_scadenza": False,
            "tm_id": bought["tm_id"].astype(int).to_numpy(),
        }
    )
    out = pd.concat([keep, rows.reindex(columns=squad.columns)], ignore_index=True)
    out.attrs["sellers"] = sorted(set(squad.loc[elsewhere, "club"]))
    return out


def strength_change(
    before: pd.DataFrame,
    after: pd.DataFrame,
    usage: pd.DataFrame,
    effect: lineups.Effect = lineups.BOOKMAKERS,
) -> pd.DataFrame:
    """Per club whose eleven changes: values before and after, and the factors on its goals."""
    old = lineups.eleven_value(before.dropna(subset=["slot"]), usage)
    new = lineups.eleven_value(after.dropna(subset=["slot"]), usage).reindex(old.index).fillna(0)
    change = np.log(new.clip(lower=0.5) / old.clip(lower=0.5))
    out = pd.DataFrame(
        {
            "club": old.index,
            "undici_prima": old.to_numpy(),
            "undici_dopo": new.to_numpy(),
            "cambio": change.to_numpy(),
            "gol_fatti": np.exp(effect.own * change.to_numpy()),
            "gol_subiti": np.exp(effect.opponent * change.to_numpy()),
        }
    )
    return out[out["cambio"].abs() > 1e-9].reset_index(drop=True)


def follow_absences(
    absences: pd.DataFrame | None, after: pd.DataFrame, club: str
) -> pd.DataFrame | None:
    """The injury list after the moves: a bought player's injury goes with him to ``club``,
    a player who left Serie A takes his off the list."""
    if absences is None or absences.empty:
        return absences
    here = set(zip(after["club"], after["giocatore"], strict=True))
    bought = set(after.loc[after["tipo"] == BOUGHT, "giocatore"])
    out = absences.copy()
    gone = [(c, g) not in here for c, g in zip(out["club"], out["giocatore"], strict=True)]
    gone = pd.Series(gone, index=out.index)
    follows = gone & out["giocatore"].isin(bought)
    out.loc[follows, "club"] = club
    return out[~gone | follows].reset_index(drop=True)


def needs_change(
    parts: market.NeedParts,
    after: pd.DataFrame,
    club: str,
    window: str,
    opens: pd.Timestamp,
    absences: pd.DataFrame | None = None,
    today: pd.Timestamp | None = None,
) -> pd.DataFrame:
    """The club's needs per slot before and after: ``punteggio``/``rango`` and ``_dopo``."""
    before, _ = market.needs_from_parts(parts, window, opens, absences, today)
    moved = follow_absences(absences, after, club)
    later, _ = market.needs_from_parts(replace(parts, squad=after), window, opens, moved, today)
    cols = ["slot", "titolari", "giocatori", "valore_titolari", "punteggio", "rango", "motivo"]
    mine = before[before["club"] == club][cols]
    then = later[later["club"] == club][cols].set_index("slot").add_suffix("_dopo")
    return mine.join(then, on="slot").sort_values("rango_dopo", ignore_index=True)
