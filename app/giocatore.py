"""xMercato: one player at a time. Seasons, value, projection and players alike.

Reads the files of ``xmercato mercato suggerisci`` (folder ``mercato/``): the squads, the
candidates, the projections and ``carriere_<tag>.csv``, the season-by-season record of
everyone in the first two.
"""

from __future__ import annotations

from pathlib import Path

import altair as alt
import numpy as np
import pandas as pd
import streamlit as st

from xmercato import app_style
from xmercato.recommend import careers
from xmercato.recommend.slots import LABELS

FOLDER = Path(__file__).resolve().parents[1] / "mercato"
TM_URL = "https://www.transfermarkt.it/-/profil/spieler/{}"
GREEN = app_style.ACCENTS["bene"]
KEY = "giocatore_id"


def latest_tag() -> str | None:
    tags = sorted(
        (p.stem.removeprefix("carriere_") for p in FOLDER.glob("carriere_*.csv")),
        key=lambda t: (t.split("_")[-1], t.startswith("estate")),
    )
    return tags[-1] if tags else None


@st.cache_data
def load(tag: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Everyone shown in the app, one row each, and their seasons."""
    record = pd.read_csv(FOLDER / f"carriere_{tag}.csv")
    squad = pd.read_csv(FOLDER / f"rosa_{tag}.csv").dropna(subset=["tm_id"])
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
    path = FOLDER / f"candidati_{tag}.csv"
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
    last = careers.by_season(record).groupby("tm_id").tail(1).set_index("tm_id")
    for col in ("quota_minuti", "ga90"):
        players[col] = players["tm_id"].map(last[col]) if len(last) else np.nan
    proj = FOLDER / f"proiezioni_{tag}.csv"
    if proj.exists():
        players["ga90_previsti"] = players["tm_id"].map(
            pd.read_csv(proj).set_index("tm_id")["ga90"]
        )
    else:
        players["ga90_previsti"] = np.nan
    return players, record


def season_label(year: int) -> str:
    return f"{year}/{str(year + 1)[-2:]}"


def small_chart(seasons: pd.DataFrame, field: str, title: str, fmt: str, kind: str) -> alt.Chart:
    data = seasons.assign(Stagione=seasons["stagione"].map(season_label))
    base = alt.Chart(data).encode(
        x=alt.X("Stagione:O", title=None, axis=alt.Axis(labelAngle=0)),
        y=alt.Y(f"{field}:Q", title=None, axis=alt.Axis(format=fmt, tickCount=4)),
        tooltip=[
            alt.Tooltip("Stagione:O"),
            alt.Tooltip("club:N", title="Club"),
            alt.Tooltip(f"{field}:Q", title=title, format=fmt),
            alt.Tooltip("minuti:Q", title="Minuti"),
        ],
    )
    if kind == "bar":
        mark = base.mark_bar(color=GREEN, cornerRadiusTopLeft=4, cornerRadiusTopRight=4, size=26)
    else:
        mark = base.mark_line(color=GREEN, strokeWidth=2) + base.mark_point(
            color=GREEN, filled=True, size=70
        )
    return mark.properties(title=alt.Title(title, anchor="start", fontSize=14), height=200)


def open_similar() -> None:
    picked = st.session_state["simili"].selection.rows
    if picked:
        st.session_state[KEY] = st.session_state["simili_ids"][picked[0]]


app_style.inject()
tag = latest_tag()
if tag is None:
    st.error("Mancano le carriere in `mercato/`: arrivano col prossimo aggiornamento del mercato.")
    st.stop()
players, record = load(tag)
players = players.sort_values(["giocatore", "club"], ignore_index=True)
label = (
    players["giocatore"] + " · " + players["club"].fillna("") + " · " + players["slot"].fillna("")
)
names = dict(zip(players["tm_id"], label, strict=True))

wanted = st.query_params.get("id")
if KEY not in st.session_state:
    first = int(wanted) if wanted and wanted.isdigit() and int(wanted) in names else None
    st.session_state[KEY] = first
tm_id = st.selectbox(
    "Cerca un giocatore",
    list(names),
    format_func=names.get,
    key=KEY,
    index=None,
    placeholder="Scrivi un nome: rose di Serie A e candidati del mercato",
)
if tm_id is None:
    app_style.hero(
        "Scheda giocatore",
        "Minuti, gol e assist, valore stagione per stagione, la proiezione per la Serie A e i "
        "giocatori più simili per ruolo, età, valore e rendimento.",
        kicker="xMercato · Giocatori",
    )
    st.stop()
st.query_params["id"] = str(tm_id)

me = players.set_index("tm_id").loc[tm_id]
seasons = careers.by_season(record[record["tm_id"] == tm_id])
chips = [LABELS.get(me["slot"], me["slot"] or ""), f"{me['eta']:.0f} anni", str(me["campionato"])]
expiry = str(me["scadenza"])[:4] if pd.notna(me["scadenza"]) else ""
if expiry:
    chips.append(f"contratto fino al {expiry}")
app_style.hero(me["giocatore"], str(me["club"]), kicker="xMercato · Giocatori", chips=chips)

last = seasons.iloc[-1] if len(seasons) else None
app_style.cards(
    [
        ("Valore", f"{me['valore']:.1f} mln" if pd.notna(me["valore"]) else "n.d.", "Transfermarkt", "neutro"),
        ("G+A/90 previsti", f"{me['ga90_previsti']:.2f}" if pd.notna(me["ga90_previsti"]) else "n.d.", "in Serie A, questa stagione" if pd.notna(me["ga90_previsti"]) else "solo per chi ha giocato in Serie A", "bene"),
        ("Minuti", f"{last['minuti']:,.0f}".replace(",", ".") if last is not None else "n.d.", f"{season_label(int(last['stagione']))}, {last['quota_minuti']:.0%} di quelli della squadra" if last is not None else "", "neutro"),
        ("Gol + assist", f"{last['gol']:.0f} + {last['assist']:.0f}" if last is not None else "n.d.", f"{season_label(int(last['stagione']))}, in campionato" if last is not None else "", "neutro"),
    ]
)  # fmt: skip

if seasons.empty:
    st.info("Nessuna stagione di campionato nei dati per questo giocatore.")
else:
    cols = st.columns(3)
    charts = [
        ("quota_minuti", "Quota dei minuti della squadra", ".0%", "bar"),
        ("ga90", "Gol + assist ogni 90 minuti", ".2f", "bar"),
        ("valore_fine", "Valore a fine stagione (mln)", ".1f", "line"),
    ]
    for col, (field, title, fmt, kind) in zip(cols, charts, strict=True):
        col.altair_chart(small_chart(seasons, field, title, fmt, kind), width="stretch")
    st.caption(
        "Solo campionato, con tutte le squadre della stagione sommate. Gol + assist ogni 90 è "
        "vuoto sotto i 270 minuti. Gli xG per giocatore non ci sono: l'archivio gratuito che li "
        "ha si ferma al 2023/24."
    )
    with st.expander("Stagione per stagione"):
        st.dataframe(
            pd.DataFrame(
                {
                    "Stagione": seasons["stagione"].map(season_label),
                    "Club": seasons["club"],
                    "Campionato": seasons["campionato"],
                    "Presenze": seasons["partite"].astype(int),
                    "Da titolare": seasons["titolare"].astype(int),
                    "Minuti": seasons["minuti"].astype(int),
                    "Gol": seasons["gol"].astype(int),
                    "Assist": seasons["assist"].astype(int),
                    "Valore a fine stagione": seasons["valore_fine"],
                }
            ).iloc[::-1],
            hide_index=True,
            width="stretch",
            column_config={
                "Valore a fine stagione": st.column_config.NumberColumn(format="%.1f mln")
            },
        )
    st.link_button("Profilo su Transfermarkt", TM_URL.format(tm_id))

st.subheader("Giocatori simili")
alike = careers.similar(players, tm_id)
if alike.empty:
    st.write("Nessun giocatore dello stesso ruolo da confrontare.")
else:
    st.session_state["simili_ids"] = alike["tm_id"].tolist()
    st.dataframe(
        pd.DataFrame(
            {
                "Giocatore": alike["giocatore"],
                "Club": alike["club"],
                "Campionato": alike["campionato"],
                "Età": alike["eta"].round(0),
                "Valore": alike["valore"],
                "Quota minuti": 100 * alike["quota_minuti"],
                "G+A/90": alike["ga90"],
            }
        ),
        hide_index=True,
        width="stretch",
        key="simili",
        on_select=open_similar,
        selection_mode="single-row",
        column_config={
            "Età": st.column_config.NumberColumn(format="%d"),
            "Valore": st.column_config.NumberColumn(format="%.1f mln"),
            "Quota minuti": st.column_config.ProgressColumn(
                format="%.0f%%", min_value=0, max_value=100
            ),
            "G+A/90": st.column_config.NumberColumn(format="%.2f"),
        },
    )
    st.caption(
        "Stesso ruolo; vicini per età, valore (conta di più), quota di minuti e gol + assist "
        "ogni 90 nell'ultima stagione. Seleziona una riga per aprire la sua scheda."
    )
