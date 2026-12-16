"""xMercato: two or three players side by side, on a radar of percentiles within their role."""

from __future__ import annotations

from pathlib import Path

import altair as alt
import numpy as np
import pandas as pd
import streamlit as st

from xmercato import app_style
from xmercato.i18n import t
from xmercato.recommend import careers
from xmercato.recommend.slots import LABELS, SLOTS

FOLDER = Path(__file__).resolve().parents[1] / "mercato"
COLORS = ["#0e8a5a", "#3b82c4", "#d08a17"]  # checked for colour blindness, with a table view
RINGS = (25, 50, 75, 100)


@st.cache_data
def load(tag: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    return careers.app_players(FOLDER, tag)


def radar(long: pd.DataFrame, names: dict[int, str]) -> alt.LayerChart:
    """Polygons on angle = axis, radius = percentile; rings at 25/50/75/100."""
    axes = list(dict.fromkeys(long["asse"]))
    angle = {a: np.pi / 2 - 2 * np.pi * i / len(axes) for i, a in enumerate(axes)}
    data = long.assign(
        Giocatore=long["tm_id"].map(names),
        Misura=long["asse"].map(t),
        r=long["percentile"].fillna(0),
        theta=long["asse"].map(angle),
    )
    data["x"], data["y"] = data["r"] * np.cos(data["theta"]), data["r"] * np.sin(data["theta"])
    data["ordine"] = data["asse"].map({a: i for i, a in enumerate(axes)})
    closing = data[data["ordine"] == 0].assign(ordine=len(axes))
    poly = pd.concat([data, closing], ignore_index=True)

    grid = pd.DataFrame(
        [
            {"ring": r, "ordine": i, "x": r * np.cos(t), "y": r * np.sin(t)}
            for r in RINGS
            for i, t in enumerate(list(angle.values()) + [angle[axes[0]]])
        ]
    )
    spokes = pd.DataFrame(
        [{"asse": a, "x": 0.0, "y": 0.0} for a in axes]
        + [{"asse": a, "x": 100 * np.cos(t), "y": 100 * np.sin(t)} for a, t in angle.items()]
    )
    labels = pd.DataFrame(
        {
            "asse": [t(a) for a in axes],
            "x": [118 * np.cos(angle[a]) for a in axes],
            "y": [112 * np.sin(angle[a]) for a in axes],
        }
    )
    scale = alt.Scale(domain=[-135, 135], nice=False)
    xy = {
        "x": alt.X("x:Q", scale=scale, axis=None),
        "y": alt.Y("y:Q", scale=scale, axis=None),
    }
    who = list(names.values())
    color = alt.Color(
        "Giocatore:N",
        scale=alt.Scale(domain=who, range=COLORS[: len(who)]),
        legend=alt.Legend(title=None, orient="top"),
    )
    rings = (
        alt.Chart(grid)
        .mark_line(color="#cbd5e1", strokeWidth=1)
        .encode(**xy, detail="ring:N", order="ordine:Q")
    )
    lines = (
        alt.Chart(spokes).mark_line(color="#cbd5e1", strokeWidth=1).encode(**xy, detail="asse:N")
    )
    text = alt.Chart(labels).mark_text(fontSize=12, color="#475569").encode(**xy, text="asse:N")
    areas = (
        alt.Chart(poly)
        .mark_line(filled=True, fillOpacity=0.1, strokeOpacity=0)
        .encode(**xy, fill=color, detail="Giocatore:N", order="ordine:Q")
    )
    outlines = (
        alt.Chart(poly)
        .mark_line(strokeWidth=2)
        .encode(**xy, color=color, detail="Giocatore:N", order="ordine:Q")
    )
    dots = (
        alt.Chart(data)
        .mark_point(filled=True, size=60, stroke="white", strokeWidth=2, opacity=1)
        .encode(
            **xy,
            color=color,
            tooltip=[
                alt.Tooltip("Giocatore:N", title=t("Giocatore")),
                alt.Tooltip("Misura:N", title=t("Misura")),
                alt.Tooltip("percentile:Q", title=t("Percentile nel ruolo"), format=".0f"),
            ],
        )
    )
    return (rings + lines + text + areas + outlines + dots).properties(width=350, height=350)


def raw_value(field_label: str, value: float) -> str:
    if pd.isna(value):
        return "n.d."
    if field_label in ("Minuti", "Da titolare"):
        return f"{value:.0%}"
    if field_label == "Valore":
        return f"{value:.1f} mln"
    if field_label == "Giovane":
        return t("{n} anni", n=f"{value:.0f}")
    return f"{value:.2f}"


app_style.inject()
app_style.hero(
    t("Confronto tra giocatori"),
    t(
        "Fino a tre giocatori dello stesso ruolo, sul percentile di ciascuna misura tra tutti i "
        "giocatori di quel ruolo nelle rose di Serie A e tra i candidati."
    ),
    kicker=t("xMercato · Confronto"),
)
tag = careers.latest_tag(FOLDER)
if tag is None:
    st.error(
        t("Mancano le carriere in `mercato/`: arrivano col prossimo aggiornamento del mercato.")
    )
    st.stop()
players, _ = load(tag)
players = players.sort_values(["giocatore", "club"], ignore_index=True)
present = [s for s in SLOTS if s in set(players["slot"])]
asked = [int(t) for t in st.query_params.get("ids", "").split(",") if t.strip().isdigit()]
asked = [t for t in asked if t in set(players["tm_id"].astype(int))][:3]
first_slot = players.set_index("tm_id").loc[asked[0], "slot"] if asked else "ATT"
if isinstance(first_slot, pd.Series):
    first_slot = first_slot.iloc[0]
left, right = st.columns([1, 2])
slot = left.selectbox(
    t("Ruolo"),
    present,
    format_func=lambda s: t(LABELS.get(s, s)),
    index=present.index(first_slot if first_slot in present else "ATT"),
)
pool = players[players["slot"] == slot]
names = dict(
    zip(
        pool["tm_id"].astype(int).tolist(),
        pool["giocatore"] + " · " + pool["club"].fillna(""),
        strict=True,
    )
)
picked = right.multiselect(
    t("Giocatori (fino a tre)"),
    [int(t) for t in names],
    format_func=names.get,
    default=[t for t in asked if t in names],
    max_selections=3,
    placeholder=t("Scrivi un nome"),
)
if not picked:
    st.info(t("Scegli da uno a tre giocatori del ruolo."))
    st.stop()

# Goals and assists at Serie A level, so that players of different leagues compare.
level = players.assign(gol90=players["gol90_a"], assist90=players["assist90_a"])
long = careers.percentiles(level, picked, slot)
short = {t: names[t].split(" · ")[0] for t in picked}
chart_col, table_col = st.columns([3, 2])
chart_col.altair_chart(radar(long, short), width="content")
table = long.assign(Giocatore=long["tm_id"].map(short))
shown = table.pivot(index="asse", columns="Giocatore", values="valore_asse")
pct = table.pivot(index="asse", columns="Giocatore", values="percentile")
order = list(dict.fromkeys(long["asse"]))
cells = pd.DataFrame(
    {
        who: [
            f"{raw_value(a, shown.at[a, who])} · {pct.at[a, who]:.0f}°"
            if pd.notna(pct.at[a, who])
            else raw_value(a, shown.at[a, who])
            for a in order
        ]
        for who in short.values()
    },
    index=[t(a) for a in order],
)
table_col.dataframe(cells, width="stretch")
table_col.caption(
    t(
        "Valore dell'ultima stagione e percentile nel ruolo (50° = a metà). Minuti e Da titolare "
        "sono quote delle partite della squadra; Gol, Assist per 90 minuti riportati al livello "
        "della Serie A con i coefficienti di campionato, vuoti sotto i 270 minuti. "
        "G+A/90 previsti solo per chi ha giocato in Serie A; una misura mancante è disegnata al "
        "centro. Contrasti, intercetti, duelli e passaggi chiave dell'ultima stagione vengono da "
        "API-Football (vuoti sotto i 450 minuti o finché il download non arriva al suo "
        "campionato); non ci sono parate per i portieri."
    )
)
