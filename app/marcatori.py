"""xMercato: who scores in the next matchday, player by player."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import streamlit as st

from xmercato import app_style
from xmercato.games import fanta, fanta_inputs
from xmercato.i18n import t, tr_config, tr_frame
from xmercato.recommend import careers

ROOT = Path(__file__).resolve().parents[1]


@st.cache_data(ttl=3600)
def load_week(tag: str) -> fanta_inputs.Week:
    return fanta_inputs.week(ROOT, tag)


def frame(rows: pd.DataFrame, match: bool = True) -> pd.DataFrame:
    out = {"Giocatore": rows["giocatore"], "Squadra": rows["club"]}
    if match:
        out["Avversario"] = rows["avversario"]
    return pd.DataFrame(
        {
            **out,
            "Segna": 100 * rows["p_gol"],
            "Gol o assist": 100 * rows["p_gol_assist"],
            "Assist": 100 * rows["p_assist"],
            "Titolare": 100 * rows["p_gioca"],
        }
    )


def share(help_text: str) -> st.column_config.ProgressColumn:
    return st.column_config.ProgressColumn(
        format="%.0f%%", min_value=0, max_value=100, help=t(help_text)
    )


COLUMNS = {
    "Segna": share("Probabilità di segnare almeno un gol"),
    "Gol o assist": share("Probabilità di segnare o fare almeno un assist"),
    "Assist": share("Probabilità di fare almeno un assist"),
    "Titolare": share("Probabilità di partire titolare: zero se infortunato o squalificato"),
}

app_style.inject()
tag = careers.latest_tag(ROOT / "mercato")
week = load_week(tag) if tag else None
if week is None or week.points is None:
    app_style.hero(t("Chi segna nella prossima giornata"), kicker=t("xMercato · Marcatori"))
    st.info(t("La prossima giornata non è ancora in calendario: torna tra qualche giorno."))
    st.stop()

odds = fanta.scorers(week.points)
games = week.games
round_no = int(games["giornata"].iloc[0])
top = odds.head(3)
best = top.iloc[0]
app_style.hero(
    t("Chi segna nella prossima giornata"),
    t(
        "La probabilità che ogni giocatore segni o faccia un assist, dai gol attesi della sua "
        "squadra in quella partita e dal suo rendimento, tenendo conto di chi è infortunato."
    ),
    kicker=t("xMercato · Marcatori"),
    chips=[t("Giornata {n}", n=round_no), t("{n} partite", n=len(games))],
    club=best["club"],
    name=str(best["giocatore"]).split()[-1],
    number=f"{100 * best['p_gol']:.0f}",
    note=t("Il più probabile, con la sua percentuale"),
    wear=False,
)

app_style.cards(
    [
        (
            t("Il più probabile") if k == 0 else t("{n}° più probabile", n=k + 1),
            f"{row['giocatore']} · {row['p_gol']:.0%}",
            t("{team} contro {x}", team=row["club"], x=row["avversario"]),
            ["bene", "neutro", "neutro"][k],
        )
        for k, (_, row) in enumerate(top.iterrows())
    ]
)

labels = [t("Tutte le partite")] + [
    f"{h} – {a}" for h, a in zip(games["home"], games["away"], strict=True)
]
picked = st.selectbox(t("Partita"), range(len(labels)), format_func=labels.__getitem__)

if not picked:
    shown = odds[odds["p_gol"] > 0].head(40)
    st.dataframe(
        tr_frame(frame(shown)),
        hide_index=True,
        width="stretch",
        height=36 * (len(shown) + 1) + 4,
        column_config=tr_config(COLUMNS),
    )
else:
    game = games.iloc[picked - 1]
    home, away = game["home"], game["away"]
    for col, club, goals in zip(
        st.columns(2), (home, away), (game["gol_casa"], game["gol_trasferta"]), strict=True
    ):
        col.markdown(f"**{club}**")
        col.caption(t("{x} gol attesi", x=f"{goals:.1f}"))
        rows = odds[odds["club"] == club].head(8)
        col.dataframe(
            tr_frame(frame(rows, match=False).drop(columns=["Squadra"])),
            hide_index=True,
            width="stretch",
            height=36 * (len(rows) + 1) + 4,
            column_config=tr_config(COLUMNS),
        )

st.caption(
    t(
        "Gol e assist ogni 90 minuti vengono dalla proiezione del giocatore (le sue stagioni in "
        "Serie A, corrette per l'età) unita ai gol e assist di questa stagione, e si alzano o "
        "si abbassano con i gol che la sua squadra dovrebbe segnare in quella partita rispetto "
        "al solito. Chi entra dalla panchina segna anche lui ogni tanto: per le riserve i "
        "numeri sono un po' bassi. I portieri non ci sono."
    )
)
