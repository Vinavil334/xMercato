"""xMercato: the transfer window as it happens, every official deal judged by the models."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import streamlit as st

from xmercato import app_style
from xmercato.i18n import t
from xmercato.recommend import careers, deals

ROOT = Path(__file__).resolve().parents[1]
FOLDER = ROOT / "mercato"
ALL = t("Tutte le squadre")
SHOWN = 30  # deals listed before "Mostra tutte"
FORMULA = {
    "definitivo": "definitivo",
    "prestito": "prestito",
    "prestito_diritto": t("prestito con diritto"),
    "prestito_obbligo": t("prestito con obbligo"),
    "svincolato": "svincolato",
}


@st.cache_data
def load(tag: str) -> tuple[pd.DataFrame | None, dict]:
    info_path = FOLDER / f"info_{tag}.json"
    info = json.loads(info_path.read_text()) if info_path.exists() else {}
    path = FOLDER / f"operazioni_{tag}.csv"
    return (pd.read_csv(path) if path.exists() else None), info


app_style.inject()
app_style.hero(
    t("Mercato live"),
    t(
        "Ogni operazione ufficiale delle squadre di Serie A, valutata appena arriva: prezzo "
        "rispetto al valore, probabilità che sia un buon acquisto e punti che porta (o toglie) "
        "entro fine stagione."
    ),
    kicker=t("xMercato · Mercato"),
)
tag = careers.latest_tag(FOLDER)
table, info = load(tag) if tag else (None, {})
opens = pd.Timestamp(info.get("apertura", "2027-01-02"))

if table is None or table.empty:
    st.info(
        t(
            "La finestra apre il {opens}. Qui compariranno le operazioni ufficiali "
            "man mano che vengono annunciate, ognuna con il suo giudizio.",
            opens=f"{opens:%d/%m/%Y}",
        )
    )
    st.caption(
        t(
            "Le operazioni vengono raccolte ogni giorno dai comunicati e dai riepiloghi dei "
            "trasferimenti, poi valutate con gli stessi modelli del resto del sito."
        )
    )
    st.stop()

clubs = sorted(pd.read_csv(FOLDER / f"rosa_{tag}.csv")["club"].unique())
club = st.selectbox(t("Squadra"), [ALL, *clubs])
shown = table if club == ALL else table[(table["a"] == club) | (table["da"] == club)]

arrivals = shown[shown["a"].isin(clubs)] if club == ALL else shown[shown["a"] == club]
best = arrivals.dropna(subset=["punti_a"]).sort_values("punti_a", ascending=False).head(1)
app_style.cards(
    [
        (t("Operazioni"), f"{len(shown)}", t("ultima il {x}", x=f"{pd.Timestamp(shown['data'].max()):%d/%m}") if len(shown) else "", "neutro"),
        (t("Spesa"), t("{x} mln", x=f"{arrivals['costo_mln'].fillna(0).sum():.0f}"), t("solo le cifre ufficiali o riportate"), "attenzione"),
        (
            t("Colpo che porta più punti"),
            best["giocatore"].iloc[0] if len(best) else "—",
            t("+{x} punti · {x2}", x=f"{best['punti_a'].iloc[0]:.1f}", x2=f"{best['a'].iloc[0]}") if len(best) else "",
            "bene",
        ),
    ]
)  # fmt: skip

if club == ALL:
    summary = deals.club_summary(table, clubs)
    st.subheader(t("Chi si è rinforzato"))
    st.dataframe(
        summary.rename(
            columns={
                "club": t("Squadra"),
                "arrivi": t("Arrivi"),
                "partenze": t("Partenze"),
                "spesa_mln": t("Spesa"),
                "incassi_mln": t("Incassi"),
                "punti": t("Punti"),
            }
        ),
        hide_index=True,
        width="stretch",
        column_config={
            t("Spesa"): st.column_config.NumberColumn(format="%.1f mln"),
            t("Incassi"): st.column_config.NumberColumn(format="%.1f mln"),
            t("Punti"): st.column_config.NumberColumn(
                format="%+.1f", help=t("Punti attesi in più (o in meno) a fine stagione")
            ),
        },
    )

st.subheader(t("Operazioni"))
points = shown["punti_a"].where(shown["a"].isin(clubs)).fillna(0) + shown["punti_da"].where(
    shown["da"].isin(clubs)
).fillna(0)
if club != ALL:
    points = shown["punti_a"].where(shown["a"] == club, shown["punti_da"])
every = st.toggle(t("Mostra tutte"), value=False) if len(shown) > SHOWN else True
for (_, deal), pts in list(zip(shown.iterrows(), points, strict=True))[: None if every else SHOWN]:
    box = st.container(border=True)
    left, mid, right = box.columns([5, 3, 2])
    role = f" · {deal['posizione']}" if isinstance(deal["posizione"], str) else ""
    left.markdown(f"**{deal['giocatore']}**{role}")
    formula = FORMULA.get(deal["tipo"], deal["tipo"])
    left.caption(
        f"{pd.Timestamp(deal['data']):%d/%m} · {deal['da'] or '?'} → {deal['a']} · {formula}"
    )
    cost = (
        t("{x} mln", x=f"{deal['costo_mln']:.1f}")
        if pd.notna(deal["costo_mln"])
        else t("non dichiarato")
    )
    value = t("{x} mln", x=f"{deal['valore_mln']:.1f}") if pd.notna(deal["valore_mln"]) else "—"
    mid.markdown(t("Costo **{cost}**  \nValore **{value}**", cost=cost, value=value))
    if isinstance(deal["fascia_riuscita"], str) and deal["fascia_riuscita"]:
        mid.caption(t("Buon acquisto: probabilità {x}", x=f"{deal['fascia_riuscita']}"))
    if pd.notna(deal["valore_mln"]) and pd.notna(pts):
        right.metric(
            t("Punti"), f"{pts:+.1f}", help=t("Punti attesi in più o in meno a fine stagione")
        )
    tm = pd.to_numeric(deal["tm_id"], errors="coerce")
    link = t(" [Scheda](/giocatori?id={x})", x=f"{int(tm)}") if pd.notna(tm) else ""
    box.caption(f"{deal['giudizio']}{link}")
st.caption(
    t(
        "I punti vengono dal valore dell'undici più probabile, con le stesse elasticità del "
        "Simulatore: un acquisto che non entra nell'undici più forte vale zero anche se allunga la "
        "panchina. Un prestito è valutato come un acquisto al valore di mercato. Chi arriva da "
        "campionati non coperti dai dati non ha valutazione."
    )
)
