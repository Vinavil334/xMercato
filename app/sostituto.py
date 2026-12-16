"""xMercato: find a replacement, players who play like a given one, within a budget."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import streamlit as st

from xmercato import app_style
from xmercato.i18n import t, tr_config, tr_frame
from xmercato.recommend import careers, replacement
from xmercato.recommend.slots import LABELS

FOLDER = Path(__file__).resolve().parents[1] / "mercato"
KEY = "sostituto_di"
PLACES = {"tutti": "Ovunque", "serie_a": "In Serie A", "estero": "All'estero"}


@st.cache_data
def load(tag: str) -> pd.DataFrame:
    players, _ = careers.app_players(FOLDER, tag)
    return players.sort_values(["giocatore", "club"], ignore_index=True)


def saving(me: pd.Series, other: pd.Series) -> str:
    if pd.isna(me["valore"]) or pd.isna(other["valore"]):
        return ""
    diff, who = me["valore"] - other["valore"], me["giocatore"].split()[-1]
    if abs(diff) < 0.05:
        return t("come {who}", who=who)
    if diff > 0:
        return t("{x} mln in meno di {who}", x=f"{abs(diff):.1f}", who=who)
    return t("{x} mln in più di {who}", x=f"{abs(diff):.1f}", who=who)


app_style.inject()
app_style.hero(
    t("Trova il sostituto"),
    t(
        "Scegli un giocatore: ecco chi gioca come lui (minuti, gol e assist portati al livello "
        "della Serie A, proiezione, numeri difensivi), con il budget e l'età che decidi tu."
    ),
    kicker=t("xMercato · Giocatori"),
)
tag = careers.latest_tag(FOLDER)
if tag is None:
    st.error(
        t("Mancano le carriere in `mercato/`: arrivano col prossimo aggiornamento del mercato.")
    )
    st.stop()
players = load(tag)
names = dict(
    zip(
        players["tm_id"].astype(int).tolist(),
        players["giocatore"] + " · " + players["club"].fillna(""),
        strict=True,
    )
)
wanted = st.query_params.get("id")
if KEY not in st.session_state:
    first = int(wanted) if wanted and wanted.isdigit() and int(wanted) in names else None
    st.session_state[KEY] = first
tm_id = st.selectbox(
    t("Chi vuoi sostituire"),
    list(names),
    format_func=names.get,
    key=KEY,
    index=None,
    placeholder=t("Scrivi un nome: rose di Serie A e candidati del mercato"),
)
if tm_id is None:
    st.info(t("Per esempio un giocatore che sta per essere ceduto, o uno che costa troppo."))
    st.stop()
st.query_params["id"] = str(tm_id)
me = players.drop_duplicates("tm_id").set_index("tm_id").loc[tm_id]

c1, c2, c3 = st.columns(3)
top = float(max(1.0, me["valore"] if pd.notna(me["valore"]) else 10.0))
steps = sorted({0.5, 1, 2, 3, 5, 8, 10, 15, 20, 30, 40, 60, 80, 100, 150, 200, round(top, 1)})
max_value = c1.select_slider(
    t("Valore massimo (mln)"), steps, value=round(top, 1), format_func="{:g}".format
)
max_age = c2.slider(
    t("Età massima"), 17, 38, 38 if pd.isna(me["eta"]) else max(23, int(me["eta"]) + 2)
)
where = c3.segmented_control(
    t("Dove"),
    list(PLACES),
    format_func=lambda k: t(PLACES[k]),
    default="tutti",
    key="sostituto_dove",
)
found = replacement.find(players, tm_id, max_value, max_age, where or "tutti", n=15)

role = t(LABELS.get(me["slot"], me["slot"]))
st.caption(
    f"**{me['giocatore']}** · {role} · "
    + t("{n} anni", n=f"{me['eta']:.0f}")
    + f" · {me['valore']:.1f} mln · {me['club']}"
)
if found.empty:
    st.warning(t("Nessuno con questi filtri: alza il budget o l'età massima."))
    st.stop()

best = found.iloc[0]
app_style.cards(
    [
        (t("Il più simile"), best["giocatore"], f"{best['club']} · " + t("somiglianza {p}%", p=f"{best['somiglianza']:.0f}"), "bene"),
        (t("Costa"), f"{best['valore']:.1f} mln", saving(me, best), "neutro"),
        (t("Trovati"), f"{len(found)}", t("dello stesso ruolo, fuori dalla sua squadra"), "neutro"),
    ]
)  # fmt: skip

st.dataframe(
    tr_frame(
        pd.DataFrame(
            {
                "Giocatore": found["giocatore"],
                "Club": found["club"],
                "Campionato": found["campionato"],
                "Età": found["eta"],
                "Valore": found["valore"],
                "Somiglianza": found["somiglianza"],
                "Minuti": 100 * found["quota_minuti"],
                "G+A/90 (livello A)": found["gol90_a"].fillna(0) + found["assist90_a"].fillna(0),
                "Scheda": "/giocatori?id=" + found["tm_id"].astype(int).astype(str),
                "Confronta": "/confronto?ids="
                + str(tm_id)
                + ","
                + found["tm_id"].astype(int).astype(str),
            }
        )
    ),
    hide_index=True,
    width="stretch",
    column_config=tr_config(
        {
            "Età": st.column_config.NumberColumn(format="%.0f"),
            "Valore": st.column_config.NumberColumn(format="%.1f mln"),
            "Somiglianza": st.column_config.ProgressColumn(
                format="%.0f%%", min_value=0, max_value=100, help=t("100% = stessi numeri")
            ),
            "Minuti": st.column_config.ProgressColumn(format="%.0f%%", min_value=0, max_value=100),
            "G+A/90 (livello A)": st.column_config.NumberColumn(format="%.2f"),
            "Scheda": st.column_config.LinkColumn(display_text=t("apri")),
            "Confronta": st.column_config.LinkColumn(display_text="radar"),
        }
    ),
)
st.caption(
    t(
        "Somiglianza calcolata sui numeri dell'ultima stagione nello stesso ruolo: quota di "
        "minuti, partite da titolare, gol e assist ogni 90 minuti riportati al livello della Serie "
        "A con i coefficienti di campionato, gol+assist previsti per questa stagione e, dove ci "
        "sono, contrasti, intercetti, duelli e passaggi chiave. Il valore non entra nel "
        "confronto: è solo un filtro. I numeri non vedono tutto (stile di gioco, ruolo tattico, "
        "carattere): è una lista da cui partire a guardare le partite."
    )
)
