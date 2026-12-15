"""Season-by-season record of the players shown in the app, and players alike.

``careers`` is written by ``xmercato mercato suggerisci`` next to the squads and candidates
(the app has no Transfermarkt tables). ``similar`` runs in the app.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from xmercato.recommend.candidates import LEAGUE_GROUPS

COLUMNS = [
    "tm_id", "stagione", "club", "campionato", "partite", "titolare", "minuti",
    "partite_club", "gol", "assist", "valore_inizio", "valore_fine",
]  # fmt: skip


def league_label(ids: pd.Series, competitions: pd.DataFrame | None) -> pd.Series:
    """Name shown for each competition id: the app's groups, else the Transfermarkt name."""
    league = ids.map(LEAGUE_GROUPS)
    if competitions is not None and "name" in competitions:
        named = competitions.set_index("competition_id")["name"].str.replace("-", " ").str.title()
        league = league.fillna(ids.map(named))
    return league.fillna(ids)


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
    league = league_label(rows["competition_id"], competitions)
    out = pd.DataFrame(
        {
            "tm_id": rows["player_id"].astype(int),
            "stagione": rows["season"].astype(int),
            "club": rows["club_id"].map(names).fillna(""),
            "campionato": league,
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
        return career.assign(quota_minuti=[], quota_titolare=[], ga90=[], gol90=[], assist90=[])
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
    agg["quota_titolare"] = (agg["titolare"] / agg["partite_club"]).clip(0, 1)
    enough = agg["minuti"] >= 270
    for name, goals in (
        ("ga90", agg["gol"] + agg["assist"]),
        ("gol90", agg["gol"]),
        ("assist90", agg["assist"]),
    ):
        agg[name] = np.where(enough, 90 * goals / agg["minuti"].clip(lower=1), np.nan)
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


# What the radar shows for each role. Defensive axes come from API-Football when the
# download is there (``mercato/difesa_<tag>.csv``); no saves for goalkeepers.
DEFENSIVE = {
    "recuperi90": "Contrasti+intercetti/90",
    "duelli_vinti_pct": "Duelli vinti %",
}
OUTFIELD = {
    "quota_minuti": "Minuti",
    "quota_titolare": "Da titolare",
    "gol90": "Gol/90",
    "assist90": "Assist/90",
    "ga90_previsti": "G+A/90 previsti",
    "valore": "Valore",
}
RADAR_AXES = {
    "POR": {"quota_minuti": "Minuti", "quota_titolare": "Da titolare", "valore": "Valore",
            "giovane": "Giovane"},
    "DC": {"quota_minuti": "Minuti", "quota_titolare": "Da titolare", "gol90": "Gol/90",
           "assist90": "Assist/90", "valore": "Valore", "giovane": "Giovane"},
}  # fmt: skip
RADAR_AXES["DC"] = {**RADAR_AXES["DC"], **DEFENSIVE}
for _slot in ("TD", "TS"):
    RADAR_AXES[_slot] = {**RADAR_AXES["DC"], "passaggi_chiave90": "Passaggi chiave/90"}
RADAR_AXES["CC"] = {**RADAR_AXES["TD"]}
for _slot in ("TRQ", "ALI", "ATT"):
    RADAR_AXES[_slot] = OUTFIELD


def percentiles(players: pd.DataFrame, ids: list[int], slot: str) -> pd.DataFrame:
    """Percentile (0-100) of each of ``ids`` among the players of ``slot``, on the radar axes.

    Long table: ``tm_id``, ``asse`` (label), ``percentile``, ``valore_asse`` (raw value).
    "Giovane" is the age percentile turned around. Missing values stay missing.
    """
    wanted = RADAR_AXES.get(slot, OUTFIELD)
    axes = {k: v for k, v in wanted.items() if k in players or k == "giovane"}
    pool = players[players["slot"] == slot].drop_duplicates("tm_id").set_index("tm_id")
    pool = pool.assign(giovane=-pool["eta"])
    everyone = players.drop_duplicates("tm_id").set_index("tm_id")
    everyone = everyone.assign(giovane=-everyone["eta"])
    rows = []
    for field, label in axes.items():
        ref = pool[field].dropna().to_numpy()
        for tm_id in ids:
            value = everyone.at[tm_id, field] if tm_id in everyone.index else np.nan
            pct = np.nan
            if len(ref) and pd.notna(value):
                pct = 100 * (np.sum(ref < value) + 0.5 * np.sum(ref == value)) / len(ref)
            raw = -value if field == "giovane" else value
            rows.append({"tm_id": tm_id, "asse": label, "percentile": pct, "valore_asse": raw})
    return pd.DataFrame(rows)


def latest_tag(folder: Path) -> str | None:
    """The most recent window with a ``carriere_<tag>.csv`` file."""
    tags = sorted(
        (p.stem.removeprefix("carriere_") for p in Path(folder).glob("carriere_*.csv")),
        key=lambda t: (t.split("_")[-1], t.startswith("estate")),
    )
    return tags[-1] if tags else None


def app_players(folder: Path, tag: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Everyone shown in the app, one row each, and their seasons."""
    record = pd.read_csv(folder / f"carriere_{tag}.csv")
    squad = pd.read_csv(folder / f"rosa_{tag}.csv").dropna(subset=["tm_id"])
    ours = pd.DataFrame(
        {
            "tm_id": squad["tm_id"].astype(int),
            "giocatore": squad["giocatore"],
            "club": squad["club"],
            "campionato": "Serie A",
            "slot": squad["slot"],
            "eta": squad["eta"],
            "valore": squad["valore"],
            "scadenza": squad["scadenza"],
        }
    )
    path = folder / f"candidati_{tag}.csv"
    others = pd.DataFrame(columns=ours.columns)
    if path.exists():
        cand = pd.read_csv(path).drop_duplicates("tm_id")
        others = pd.DataFrame(
            {
                "tm_id": cand["tm_id"].astype(int),
                "giocatore": cand["giocatore"],
                "club": cand["club_attuale"],
                "campionato": cand["campionato_2025_26"],
                "slot": cand["slot"],
                "eta": cand["eta"],
                "valore": cand["valore_mln"],
                "scadenza": cand["scadenza"],
            }
        )
    players = pd.concat([ours, others[~others["tm_id"].isin(ours["tm_id"])]], ignore_index=True)
    last = by_season(record).groupby("tm_id").tail(1).set_index("tm_id")
    for col in ("quota_minuti", "quota_titolare", "ga90", "gol90", "assist90"):
        players[col] = players["tm_id"].map(last[col]) if len(last) else np.nan
    # League and club of the season those numbers come from (may differ from today's).
    for col, name in (("campionato", "campionato_ultima"), ("club", "club_ultima")):
        players[name] = players["tm_id"].map(last[col]) if len(last) else np.nan
    # Goals + assists turned to Serie A level with the league factors, where there are some.
    coef = folder / f"coefficienti_campionati_{tag}.csv"
    players["fattore_lega"] = np.nan
    if coef.exists():
        factors = pd.read_csv(coef).drop_duplicates("campionato").set_index("campionato")["fattore"]
        league = players["campionato_ultima"].astype("string").str.split(" / ").str[-1]
        players["fattore_lega"] = factors.reindex(league.to_numpy()).to_numpy(dtype=float)
        # A league with no factor is a minor one: the typical factor of the minor leagues.
        big = {"Serie A", "Premier League", "Liga", "Bundesliga", "Ligue 1"}
        minor = factors[~factors.index.isin(big)]
        if len(minor):
            unknown = players["fattore_lega"].isna() & league.notna().to_numpy()
            players.loc[unknown, "fattore_lega"] = float(minor.median())
    scale = players["fattore_lega"].fillna(1.0)
    for col in ("ga90", "gol90", "assist90"):
        players[f"{col}_a"] = players[col] * scale
    proj = folder / f"proiezioni_{tag}.csv"
    if proj.exists():
        players["ga90_previsti"] = players["tm_id"].map(
            pd.read_csv(proj).set_index("tm_id")["ga90"]
        )
    else:
        players["ga90_previsti"] = np.nan
    extra = folder / f"difesa_{tag}.csv"
    if extra.exists():
        stats = pd.read_csv(extra).drop_duplicates("tm_id").set_index("tm_id")
        for col in stats.columns:
            players[col] = players["tm_id"].map(stats[col])
    return players, record
