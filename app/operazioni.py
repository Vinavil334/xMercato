"""xMercato: the transfer window as it happens, every official deal judged by the models."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import streamlit as st

from xmercato import app_style
from xmercato.recommend import careers, deals

ROOT = Path(__file__).resolve().parents[1]
FOLDER = ROOT / "mercato"
ALL = "Tutte le squadre"
SHOWN = 30  # deals listed before "Mostra tutte"
FORMULA = {
    "definitivo": "definitivo",
    "prestito": "prestito",
    "prestito_diritto": "prestito con diritto",
    "prestito_obbligo": "prestito con obbligo",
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
    "Mercato live",
    "Ogni operazione ufficiale delle squadre di Serie A, valutata appena arriva: prezzo "
    "rispetto al valore, probabilità che sia un buon acquisto e punti che porta (o toglie) "
    "entro fine stagione.",
    kicker="xMercato · Mercato",
)
tag = careers.latest_tag(FOLDER)
table, info = load(tag) if tag else (None, {})
opens = pd.Timestamp(info.get("apertura", "2027-01-02"))

if table is None or table.empty:
    st.info(
        f"La finestra apre il {opens:%d/%m/%Y}. Qui compariranno le operazioni ufficiali man "
        "mano che vengono annunciate, ognuna con il suo giudizio."
    )
    st.caption(
        "Le operazioni vengono raccolte ogni giorno dai comunicati e dai riepiloghi dei "
        "trasferimenti, poi valutate con gli stessi modelli del resto del sito."
    )
    st.stop()

clubs = sorted(pd.read_csv(FOLDER / f"rosa_{tag}.csv")["club"].unique())
club = st.selectbox("Squadra", [ALL, *clubs])
shown = table if club == ALL else table[(table["a"] == club) | (table["da"] == club)]

arrivals = shown[shown["a"].isin(clubs)] if club == ALL else shown[shown["a"] == club]
best = arrivals.dropna(subset=["punti_a"]).sort_values("punti_a", ascending=False).head(1)
app_style.cards(
    [
        ("Operazioni", f"{len(shown)}", f"ultima il {pd.Timestamp(shown['data'].max()):%d/%m}" if len(shown) else "", "neutro"),
        ("Spesa", f"{arrivals['costo_mln'].fillna(0).sum():.0f} mln", "solo le cifre ufficiali o riportate", "attenzione"),
        (
            "Colpo che porta più punti",
            best["giocatore"].iloc[0] if len(best) else "—",
            f"+{best['punti_a'].iloc[0]:.1f} punti · {best['a'].iloc[0]}" if len(best) else "",
            "bene",
        ),
    ]
)  # fmt: skip

if club == ALL:
    summary = deals.club_summary(table, clubs)
    st.subheader("Chi si è rinforzato")
    st.dataframe(
        summary.rename(
            columns={
                "club": "Squadra",
                "arrivi": "Arrivi",
                "partenze": "Partenze",
                "spesa_mln": "Spesa",
                "incassi_mln": "Incassi",
                "punti": "Punti",
            }
        ),
        hide_index=True,
        width="stretch",
        column_config={
            "Spesa": st.column_config.NumberColumn(format="%.1f mln"),
            "Incassi": st.column_config.NumberColumn(format="%.1f mln"),
            "Punti": st.column_config.NumberColumn(
                format="%+.1f", help="Punti attesi in più (o in meno) a fine stagione"
            ),
        },
    )

st.subheader("Operazioni")
points = shown["punti_a"].where(shown["a"].isin(clubs)).fillna(0) + shown["punti_da"].where(
    shown["da"].isin(clubs)
).fillna(0)
if club != ALL:
    points = shown["punti_a"].where(shown["a"] == club, shown["punti_da"])
every = st.toggle("Mostra tutte", value=False) if len(shown) > SHOWN else True
for (_, deal), pts in list(zip(shown.iterrows(), points, strict=True))[: None if every else SHOWN]:
    box = st.container(border=True)
    left, mid, right = box.columns([5, 3, 2])
    role = f" · {deal['posizione']}" if isinstance(deal["posizione"], str) else ""
    left.markdown(f"**{deal['giocatore']}**{role}")
    formula = FORMULA.get(deal["tipo"], deal["tipo"])
    left.caption(
        f"{pd.Timestamp(deal['data']):%d/%m} · {deal['da'] or '?'} → {deal['a']} · {formula}"
    )
    cost = f"{deal['costo_mln']:.1f} mln" if pd.notna(deal["costo_mln"]) else "non dichiarato"
    value = f"{deal['valore_mln']:.1f} mln" if pd.notna(deal["valore_mln"]) else "—"
    mid.markdown(f"Costo **{cost}**  \nValore **{value}**")
    if isinstance(deal["fascia_riuscita"], str) and deal["fascia_riuscita"]:
        mid.caption(f"Buon acquisto: probabilità {deal['fascia_riuscita']}")
    if pd.notna(deal["valore_mln"]) and pd.notna(pts):
        right.metric("Punti", f"{pts:+.1f}", help="Punti attesi in più o in meno a fine stagione")
    tm = pd.to_numeric(deal["tm_id"], errors="coerce")
    link = f" [Scheda](/giocatori?id={int(tm)})" if pd.notna(tm) else ""
    box.caption(f"{deal['giudizio']}{link}")
st.caption(
    "I punti vengono dal valore dell'undici più probabile, con le stesse elasticità del "
    "Simulatore: un acquisto che non entra nell'undici più forte vale zero anche se allunga la "
    "panchina. Un prestito è valutato come un acquisto al valore di mercato. Chi arriva da "
    "campionati non coperti dai dati non ha valutazione."
)
