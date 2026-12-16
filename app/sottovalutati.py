"""xMercato: players whose Transfermarkt value is low for what they do on the pitch."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import streamlit as st

from xmercato import app_style
from xmercato.i18n import t
from xmercato.recommend import careers, undervalued
from xmercato.recommend.slots import LABELS as SLOT_LABELS
from xmercato.recommend.slots import SLOTS

LABELS = {k: t(v) for k, v in SLOT_LABELS.items()}  # position names, translated

FOLDER = Path(__file__).resolve().parents[1] / "mercato"
NOISE = 1.6  # ratios below this are within the model's typical error


@st.cache_data
def load(tag: str, today: str) -> tuple[pd.DataFrame, dict]:
    players, _ = careers.app_players(FOLDER, tag)
    return undervalued.fair_values(players, pd.Timestamp(today))


app_style.inject()
app_style.hero(
    t("Giocatori sottovalutati"),
    t(
        "Chi vale poco su Transfermarkt per quello che fa in campo: un valore equo stimato da ruolo, "
        "età, campionato, livello della squadra, minuti, gol e assist e contratto, confrontato con "
        "quello di Transfermarkt."
    ),
    kicker=t("xMercato · Occasioni"),
)
tag = careers.latest_tag(FOLDER)
if tag is None:
    st.error(
        t("Mancano le carriere in `mercato/`: arrivano col prossimo aggiornamento del mercato.")
    )
    st.stop()
table, check = load(tag, pd.Timestamp.today().date().isoformat())

c1, c2, c3, c4 = st.columns(4)
slots = c1.multiselect(t("Ruolo"), list(SLOTS), format_func=LABELS.get, placeholder=t("Tutti"))
max_age = c2.slider(t("Età massima"), 17, 38, 29)
max_value = c3.select_slider(t("Valore massimo (mln)"), [1, 2, 5, 10, 20, 40, 80, 200], value=20)
min_minutes = c4.slider(t("Minuti minimi (quota della squadra)"), 0, 100, 40, step=5, format="%d%%")
only_a = st.toggle(t("Solo chi gioca già in Serie A"), value=False)

shown = table[
    (table["eta"] <= max_age)
    & (table["valore"] <= max_value)
    & (table["quota_minuti"].fillna(0) * 100 >= min_minutes)
    & (table["rapporto"] >= NOISE)
]
if slots:
    shown = shown[shown["slot"].isin(slots)]
if only_a:
    shown = shown[shown["campionato"] == "Serie A"]

app_style.cards(
    [
        (t("Giocatori valutati"), f"{check['n']}", t("rose di Serie A e candidati"), "neutro"),
        (t("Errore tipico del valore equo"), f"{check['errore']:.0f}%", t("senza i dati di rendimento {x}%", x=f"{check['errore_senza_rendimento']:.0f}"), "attenzione"),
        (t("In lista con questi filtri"), f"{len(shown)}", t("valore equo almeno {x} volte quello di Transfermarkt", x=f"{NOISE:.1f}"), "bene"),
    ]
)  # fmt: skip

st.dataframe(
    pd.DataFrame(
        {
            t("Giocatore"): shown["giocatore"],
            t("Club"): shown["club"],
            t("Ruolo"): shown["slot"].map(LABELS),
            t("Età"): shown["eta"].round(0),
            t("Valore TM"): shown["valore"],
            t("Valore equo"): shown["valore_equo"],
            t("Rapporto"): shown["rapporto"],
            t("Minuti"): 100 * shown["quota_minuti"],
            "G+A/90": shown["ga90"],
            t("Stagione giocata in"): shown["campionato_ultima"],
            t("Scheda"): "/giocatori?id=" + shown["tm_id"].astype(int).astype(str),
        }
    ).head(60),
    hide_index=True,
    width="stretch",
    column_config={
        t("Età"): st.column_config.NumberColumn(format="%d"),
        t("Valore TM"): st.column_config.NumberColumn(format="%.1f mln"),
        t("Valore equo"): st.column_config.NumberColumn(format="%.1f mln"),
        t("Rapporto"): st.column_config.NumberColumn(format="%.1f×", help=t("Valore equo diviso valore Transfermarkt")),
        t("Minuti"): st.column_config.ProgressColumn(format="%.0f%%", min_value=0, max_value=100),
        "G+A/90": st.column_config.NumberColumn(format="%.2f"),
        t("Scheda"): st.column_config.LinkColumn(display_text="apri"),
    },
)  # fmt: skip
st.caption(
    t(
        "Numeri dell'ultima stagione di campionato. Il valore equo di ogni "
        "giocatore viene da un modello stimato senza di lui. L'errore tipico è "
        "del {x}%: la lista è un punto di partenza per guardare le partite, "
        "non un verdetto. Il modello non vede infortuni, stipendi, carattere, "
        "qualità difensive: un rapporto alto può avere un motivo che qui non "
        "c'è (età, campionato minore, un'annata fortunata).",
        x=f"{check['errore']:.0f}",
    )
)
