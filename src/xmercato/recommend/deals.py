"""The transfer window as it happens: every official deal of a Serie A club, judged.

The list of deals is kept by hand (``rose/mercato_<finestra>_<anno>.csv``), one row per
official move, from the clubs' announcements or a transfer summary. For each deal this
module says, with the models the rest of the app already uses:

* **price**: the fee against the player's Transfermarkt value;
* **chance of a good buy**: the model of :mod:`xmercato.models.good_buy`, with the real fee
  when it is known (a loan is judged as if he had been bought at his value);
* **points**: how many points the move adds to the buying club, and takes from the selling
  one when it is in Serie A, by the end of the season (:mod:`xmercato.recommend.points`).

A player the Transfermarkt snapshot does not know (no value) gets no judgement, only the
row: the page says so instead of guessing.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from xmercato import rose_sync
from xmercato.models import good_buy
from xmercato.recommend import candidates as cand
from xmercato.recommend import simulator
from xmercato.recommend.data import age
from xmercato.recommend.market import expected_role
from xmercato.recommend.slots import LABELS

COLUMNS = ["data", "giocatore", "tm_id", "da", "a", "tipo", "costo_mln", "fonte"]
TYPES = ["definitivo", "prestito", "prestito_diritto", "prestito_obbligo", "svincolato"]
OUT_COLUMNS = [
    "data", "giocatore", "tm_id", "da", "a", "tipo", "costo_mln", "valore_mln", "premio",
    "prezzo", "eta", "slot", "posizione", "ruolo_previsto", "buon_acquisto",
    "fascia_riuscita", "punti_a", "punti_da", "giudizio", "fonte",
]  # fmt: skip
CHEAP, DEAR = -0.15, 0.25  # fee against value: below is a bargain, above is paid dear


def read(path) -> pd.DataFrame:
    """The hand-kept list, checked: known columns and types, dates as dates."""
    text = {c: "string" for c in ("giocatore", "tm_id", "da", "a", "tipo", "fonte")}
    table = pd.read_csv(path, dtype=text, keep_default_na=False, na_values={"costo_mln": [""]})
    missing = [c for c in COLUMNS if c not in table.columns]
    if missing:
        raise ValueError(f"{path}: mancano le colonne {missing}")
    wrong = sorted(set(table["tipo"].dropna()) - set(TYPES))
    if wrong:
        raise ValueError(f"{path}: tipo sconosciuto {wrong}; ammessi {TYPES}")
    table["data"] = pd.to_datetime(table["data"], errors="raise")
    table["tm_id"] = pd.to_numeric(table["tm_id"], errors="coerce").astype("Int64")
    table["costo_mln"] = pd.to_numeric(table["costo_mln"], errors="coerce")
    return table[COLUMNS]


def resolve_ids(deals: pd.DataFrame, squad: pd.DataFrame, pool: pd.DataFrame) -> pd.Series:
    """Transfermarkt id of each deal: given, else the one player of that name in a Serie A
    squad, else the one player of that name seen last season (most valuable when several)."""
    by_squad: dict[str, list[int]] = {}
    for name, tm in zip(squad["giocatore"], squad["tm_id"], strict=True):
        if pd.notna(tm):
            by_squad.setdefault(rose_sync.normalise(name), []).append(int(tm))
    ranked = pool.sort_values("valore", ascending=False)
    by_pool: dict[str, int] = {}
    for name, tm in zip(ranked["giocatore"], ranked["player_id"], strict=True):
        by_pool.setdefault(rose_sync.normalise(name), int(tm))
    out = []
    for name, tm in zip(deals["giocatore"], deals["tm_id"], strict=True):
        if pd.notna(tm):
            out.append(int(tm))
            continue
        key = rose_sync.normalise(name)
        here = sorted(set(by_squad.get(key, [])))
        out.append(here[0] if len(here) == 1 else by_pool.get(key, pd.NA))
    return pd.Series(out, index=deals.index, dtype="Int64")


def price_label(premium: float) -> str:
    if pd.isna(premium):
        return ""
    if premium < CHEAP:
        return "a sconto"
    if premium > DEAR:
        return "pagato caro"
    return "prezzo giusto"


def verdict(row: pd.Series) -> str:
    """One line for the page, from points, chance of a good buy and price."""
    if pd.isna(row["valore_mln"]):
        return "Giocatore non presente nei dati: nessuna valutazione."
    bits = []
    if row["a_in_serie_a"]:
        pts = row["punti_a"]
        if pts >= 0.5:
            bits.append(f"alza l'undici: +{pts:.1f} punti attesi a fine stagione")
        elif pts > 0.05:
            bits.append(f"piccolo ritocco all'undici (+{pts:.1f} punti)")
        else:
            bits.append("non entra nell'undici più forte: è un rinforzo per la panchina")
    if row["da_in_serie_a"] and row["punti_da"] < -0.05:
        bits.append(f"{row['da']} perde {-row['punti_da']:.1f} punti")
    if row["fascia_riuscita"]:
        bits.append(f"probabilità di buon acquisto {row['fascia_riuscita']}")
    if row["prezzo"] and row["a_in_serie_a"]:
        bits.append(row["prezzo"])
    elif row["prezzo"]:
        sold = {"a sconto": "ceduto sotto il valore", "pagato caro": "ceduto bene"}
        bits.append(sold.get(row["prezzo"], "ceduto al prezzo giusto"))
    text = "; ".join(bits)
    return text[:1].upper() + text[1:] + "." if text else ""


def _row_for(player: pd.Series, club: str, squad_columns) -> dict:
    row = {c: pd.NA for c in squad_columns}
    row.update(
        club=club,
        giocatore=player["giocatore"],
        ruolo=simulator.ROLE_OF_SLOT.get(player["slot"], pd.NA),
        slot=player["slot"],
        eta=player["eta"],
        valore=player["valore_mln"],
        tipo=simulator.BOUGHT,
        in_scadenza=False,
        tm_id=player["tm_id"],
    )
    return row


def _points(
    squad: pd.DataFrame, usage: pd.DataFrame, slope: pd.Series, player: pd.Series
) -> tuple[float, float]:
    """Points the move adds to ``a`` and to ``da`` (negative when it loses him)."""
    clubs = set(squad["club"])
    same = squad["giocatore"].map(rose_sync.normalise) == rose_sync.normalise(player["giocatore"])
    mine = squad["tm_id"].eq(player["tm_id"]).fillna(False) if pd.notna(player["tm_id"]) else same
    base = squad[~(mine | (same & squad["club"].isin([player["da"], player["a"]])))]
    cols = list(squad.columns)

    def with_him(club: str) -> pd.DataFrame:
        if club not in clubs:
            return base
        return pd.concat([base, pd.DataFrame([_row_for(player, club, cols)])], ignore_index=True)

    change = simulator.strength_change(with_him(player["da"]), with_him(player["a"]), usage)
    change = change.set_index("club")["cambio"]
    fallback = float(slope.median()) if len(slope) else 0.0

    def pts(club: str) -> float:
        if club not in clubs:
            return 0.0
        return float(change.get(club, 0.0)) * float(slope.get(club, fallback))

    return round(pts(player["a"]), 2), round(pts(player["da"]), 2)


def evaluate(
    deals: pd.DataFrame,
    squad: pd.DataFrame,
    usage: pd.DataFrame,
    pool: pd.DataFrame,
    as_of: pd.Timestamp,
    slope: pd.Series,
    beta: np.ndarray | None = None,
    eleventh: pd.Series | None = None,
    starters: pd.Series | None = None,
) -> pd.DataFrame:
    """Every deal with price, chance of a good buy and points (see the module doc).

    ``squad`` and ``usage`` as in :class:`xmercato.recommend.market.NeedParts`; ``pool`` from
    :func:`xmercato.recommend.market.player_pool`; ``slope``: points per unit change of the
    log eleven value of each club (:func:`xmercato.recommend.points.club_slopes`).
    ``beta``/``eleventh`` are the good-buy model and the value of each club's eleventh best
    player; without them no chance is given. ``starters``: value of the current starters per
    (club, slot), for the expected role.
    """
    if deals.empty:
        return pd.DataFrame(columns=OUT_COLUMNS)
    out = deals.copy()
    out["tm_id"] = resolve_ids(deals, squad, pool)
    out["costo_mln"] = pd.to_numeric(out["costo_mln"], errors="coerce").astype(float)
    info = pool.drop_duplicates("player_id").set_index("player_id")
    known = out["tm_id"].isin(info.index)
    pick = out["tm_id"].where(known)

    def field(name: str, numeric: bool = True) -> pd.Series:
        values = pick.map(info[name]) if known.any() else pd.Series(np.nan, index=out.index)
        return pd.to_numeric(values, errors="coerce").astype(float) if numeric else values

    def listed(name: str, numeric: bool = True) -> pd.Series:
        values = out["tm_id"].map(in_squad[name]).astype(object)
        return pd.to_numeric(values, errors="coerce").astype(float) if numeric else values

    in_squad = squad.dropna(subset=["tm_id"]).drop_duplicates("tm_id").set_index("tm_id")
    out["valore_mln"] = field("valore").fillna(listed("valore"))
    slot = field("slot", numeric=False).astype(object)
    out["slot"] = slot.where(slot.notna(), listed("slot", numeric=False)).fillna("")
    born = pd.to_datetime(field("nascita", numeric=False), errors="coerce")
    out["eta"] = age(born, as_of).astype(float).fillna(listed("eta")).round(1)
    out["premio"] = (out["costo_mln"] / out["valore_mln"] - 1).where(out["costo_mln"] > 0)
    out["premio"] = out["premio"].round(2)
    out["prezzo"] = out["premio"].map(price_label)
    out["posizione"] = out["slot"].map(LABELS).fillna("")
    clubs = set(squad["club"])
    out["a_in_serie_a"] = out["a"].isin(clubs)
    out["da_in_serie_a"] = out["da"].isin(clubs)

    ref = float(squad["valore"].dropna().nlargest(220).median()) if len(squad) else 1.0
    starter_value = [
        float(starters.get((c, s), ref)) if starters is not None else ref
        for c, s in zip(out["a"], out["slot"], strict=True)
    ]
    out["ruolo_previsto"] = [
        expected_role(pd.Series([v]), sv).iloc[0] if pd.notna(v) else ""
        for v, sv in zip(out["valore_mln"], starter_value, strict=True)
    ]

    points = [
        _points(squad, usage, slope, row)
        if pd.notna(row["valore_mln"]) and row["slot"]
        else (np.nan, np.nan)
        for _, row in out.iterrows()
    ]
    out["punti_a"] = [p[0] for p in points]
    out["punti_da"] = [p[1] for p in points]

    out["buon_acquisto"] = np.nan
    out["fascia_riuscita"] = ""
    ok = out["a_in_serie_a"] & out["valore_mln"].notna() & out["eta"].notna() & known
    if beta is not None and eleventh is not None and ok.any():
        rows = out[ok]
        shaped = pd.DataFrame(
            {
                "club": rows["a"],
                "valore_mln": rows["valore_mln"],
                "eta": rows["eta"],
                "minuti_quota": field("minuti_quota")[ok],
                "gol": field("gol")[ok],
                "assist": field("assist")[ok],
                "campionato_2025_26": field("competition_id", numeric=False)[ok].map(
                    cand.LEAGUE_GROUPS
                ),
                "ruolo_previsto": rows["ruolo_previsto"],
                "slot": rows["slot"],
            }
        )
        leagues = {name: code for code, name in cand.LEAGUE_GROUPS.items()}
        frame = good_buy.candidate_cases(shaped, eleventh, leagues)
        paid = rows["costo_mln"].where(rows["tipo"] == "definitivo") * 1e6
        frame["costo"] = paid.where(paid > 0, frame["valore"])
        valid = frame[["valore", "eta", "rapporto_rosa"]].notna().all(axis=1)
        p = good_buy.predict(good_buy.design(frame[valid]), beta)
        out.loc[valid[valid].index, "buon_acquisto"] = np.round(p, 3)
        out.loc[valid[valid].index, "fascia_riuscita"] = good_buy.band(p)

    out["giudizio"] = out.apply(verdict, axis=1)
    out["data"] = pd.to_datetime(out["data"]).dt.date.astype(str)
    return out.sort_values("data", ascending=False, kind="stable")[OUT_COLUMNS].reset_index(
        drop=True
    )


def club_summary(table: pd.DataFrame, clubs) -> pd.DataFrame:
    """Per Serie A club (``clubs``): arrivals, departures, money spent and net points."""
    rows = []
    for club in sorted((set(table["a"]) | set(table["da"])) & set(clubs)):
        arrive = table[table["a"] == club]
        leave = table[table["da"] == club]
        if arrive.empty and leave.empty:
            continue
        rows.append(
            {
                "club": club,
                "arrivi": len(arrive),
                "partenze": len(leave),
                "spesa_mln": round(float(arrive["costo_mln"].fillna(0).sum()), 1),
                "incassi_mln": round(float(leave["costo_mln"].fillna(0).sum()), 1),
                "punti": round(
                    float(arrive["punti_a"].fillna(0).sum() + leave["punti_da"].fillna(0).sum()),
                    1,
                ),
            }
        )
    columns = ["club", "arrivi", "partenze", "spesa_mln", "incassi_mln", "punti"]
    return pd.DataFrame(rows, columns=columns).sort_values("punti", ascending=False)
