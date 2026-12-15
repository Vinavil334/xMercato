"""xMercato: one page per club, to read at a glance and download as an image."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import streamlit as st

from xmercato import app_style, share_card
from xmercato.ingest import teams as team_names
from xmercato.recommend import availability, watchlist
from xmercato.recommend.slots import LABELS

ROOT = Path(__file__).resolve().parents[1]
FOLDER = ROOT / "mercato"
RACES = ROOT / "previsioni" / "classifica_prevista.csv"
TOP_NEEDS, PER_NEED = 3, 3


@st.cache_data
def load(tag: str, mtime: float) -> dict:
    info = json.loads((FOLDER / f"info_{tag}.json").read_text())
    absences = None
    path = info.get("indisponibili")
    if path and (ROOT / path).exists():
        absences = availability.read(ROOT / path)
    races = pd.read_csv(RACES) if RACES.exists() else None
    return {
        "info": info,
        "needs": pd.read_csv(FOLDER / f"fabbisogni_{tag}.csv"),
        "candidates": pd.read_csv(FOLDER / f"candidati_{tag}.csv"),
        "squad": pd.read_csv(FOLDER / f"rosa_{tag}.csv"),
        "absences": absences,
        "races": races,
    }


def money(v: float) -> str:
    return "—" if pd.isna(v) else (f"{v:.0f} mln" if v >= 10 else f"{v:.1f} mln")


def candidate_line(row: pd.Series) -> tuple[str, str]:
    bits = [str(row["club_attuale"]), f"{row['eta']:.0f} anni", money(row["valore_mln"])]
    if pd.notna(row.get("punti_in_piu")) and row["punti_in_piu"] > 0:
        bits.append(f"+{row['punti_in_piu']:.1f} punti")
    return str(row["giocatore"]), " · ".join(bits)


def club_race(races: pd.DataFrame | None, club: str) -> pd.Series | None:
    if races is None or races.empty:
        return None
    latest = races[races["data"] == races["data"].max()]
    try:
        mapping = team_names.map_names({club}, set(latest["squadra"]))
    except ValueError:
        return None
    here = latest[latest["squadra"] == mapping.get(club)]
    if here.empty:
        return None
    ranked = latest.sort_values("punti_attesi", ascending=False).reset_index(drop=True)
    row = here.iloc[0].copy()
    row["posizione"] = int(ranked.index[ranked["squadra"] == row["squadra"]][0]) + 1
    return row


def report(data: dict, club: str) -> dict:
    """Everything the page and the image show for ``club``."""
    needs = data["needs"][data["needs"]["club"] == club].sort_values("rango").head(TOP_NEEDS)
    cands = data["candidates"][data["candidates"]["club"] == club]
    blocks = []
    for need in needs.itertuples():
        here = cands[cands["slot"] == need.slot].sort_values("rango").head(PER_NEED)
        blocks.append(
            (
                LABELS.get(need.slot, need.slot),
                str(need.motivo),
                [candidate_line(r) for _, r in here.iterrows()],
                here,
            )
        )
    squad = data["squad"][data["squad"]["club"] == club]
    out = 0
    if data["absences"] is not None:
        out = int(availability.match(squad, data["absences"]).notna().sum())
    race = club_race(data["races"], club)
    stats = []
    if race is not None:
        stats += [
            ("Posizione attesa", f"{race['posizione']}°"),
            ("Punti attesi", f"{race['punti_attesi']:.0f}"),
        ]
        if race["p_retrocessione"] > race["p_champions"]:
            stats.append(("Rischio B", f"{100 * race['p_retrocessione']:.0f}%"))
        else:
            stats.append(("Champions", f"{100 * race['p_champions']:.0f}%"))
    else:
        stats.append(("Valore della rosa", money(squad["valore"].sum())))
    stats.append(("Indisponibili", str(out)))
    return {"stats": stats, "blocks": blocks, "race": race}


app_style.inject()
app_style.hero(
    "Report di squadra",
    "Una squadra in una pagina: come sta andando, dove ha bisogno di rinforzi e chi prendere. "
    "Si scarica come immagine da condividere.",
    kicker="xMercato · Report",
)
try:
    tag = watchlist.latest_tag(FOLDER)
except FileNotFoundError:
    st.error("Mancano i dati del mercato: arrivano col prossimo aggiornamento.")
    st.stop()
data = load(tag, (FOLDER / f"candidati_{tag}.csv").stat().st_mtime)
clubs = sorted(data["squad"]["club"].dropna().unique())
wanted = st.query_params.get("squadra")
club = st.selectbox("Squadra", clubs, index=clubs.index(wanted) if wanted in clubs else 0)
st.query_params["squadra"] = club

rep = report(data, club)
app_style.cards([(label, value, "", "neutro") for label, value in rep["stats"]])
window, year = tag.rsplit("_", 1)
info = data["info"]
updated = pd.Timestamp(info.get("risultati_al") or info["apertura"])
subtitle = f"Mercato di {window} {year} · risultati al {updated:%d/%m/%Y}"
st.caption(subtitle)

for k, (role, why, _, rows) in enumerate(rep["blocks"], start=1):
    st.subheader(f"{k}. {role}")
    st.write(why)
    if rows.empty:
        st.caption("Nessun candidato in lista per questo ruolo.")
        continue
    st.dataframe(
        pd.DataFrame(
            {
                "Giocatore": rows["giocatore"],
                "Club": rows["club_attuale"],
                "Età": rows["eta"].round(0),
                "Valore (mln)": rows["valore_mln"],
                "Probabilità": (100 * rows["probabilita"]).round(1).astype(str) + "%",
                "Punti in più": rows.get("punti_in_piu"),
                "Scheda": "/giocatori?id=" + rows["tm_id"].astype(int).astype(str),
            }
        ),
        hide_index=True,
        width="stretch",
        column_config={
            "Scheda": st.column_config.LinkColumn(display_text="Apri"),
            "Punti in più": st.column_config.NumberColumn(format="%+.1f"),
        },
    )

image = share_card.team_report(
    club,
    subtitle,
    rep["stats"],
    [(role, why, lines) for role, why, lines, _ in rep["blocks"]],
    "Fabbisogni, candidati e punti in più: modelli di xMercato su dati Transfermarkt.",
)
st.download_button(
    "Scarica il report come immagine",
    image,
    file_name=f"report-{club.lower().replace(' ', '-')}.png",
    mime="image/png",
    icon=":material/download:",
)
with st.expander("Anteprima dell'immagine"):
    st.image(image)
