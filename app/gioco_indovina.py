"""xMercato game: guess the Serie A player from a few clues."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import streamlit as st

from xmercato import app_style
from xmercato.games import guess
from xmercato.i18n import t
from xmercato.recommend import careers

FOLDER = Path(__file__).resolve().parents[1] / "mercato"


@st.cache_data
def load(tag: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    players, record = careers.app_players(FOLDER, tag)
    return guess.pool(players), record


def start(seed: int, daily: bool) -> None:
    st.session_state.update(
        g_round=guess.new_round(pool, seed), g_seen=1, g_wrong=[], g_done=False, g_daily=daily
    )


app_style.inject()
app_style.hero(
    t("Indovina il giocatore"),
    t(
        "Un giocatore della Serie A, qualche indizio alla volta. Più indovini presto, più punti fai: "
        "5 al primo indizio, poi 3, 2 e 1."
    ),
    kicker=t("xMercato · Gioco"),
    name="",
    number="?",
)
tag = careers.latest_tag(FOLDER)
if tag is None:
    st.error(t("Mancano i dati dei giocatori."))
    st.stop()
pool, record = load(tag)
names = pool.set_index("tm_id")["giocatore"]
today = date.today()
daily_seed = int(today.strftime("%Y%m%d"))

if "g_round" not in st.session_state:
    st.session_state.update(g_score=0, g_streak=0, g_played=0)
    start(daily_seed, daily=True)

c1, c2 = st.columns(2)
if c1.button(t("Giocatore del giorno"), icon=":material/today:", width="stretch"):
    start(daily_seed, daily=True)
if c2.button(t("Nuovo giocatore"), icon=":material/casino:", width="stretch"):
    start(int(np.random.default_rng().integers(1, 1 << 31)), daily=False)

rnd: guess.Round = st.session_state["g_round"]
player = pool.set_index("tm_id").loc[rnd.answer]
career = careers.by_season(record[record["tm_id"] == rnd.answer])
clues = guess.clues(player, career)
app_style.cards(
    [
        (t("Punti"), str(st.session_state["g_score"]), t("{x} giocatori", x=f"{st.session_state['g_played']}"), "bene"),
        (t("Serie"), str(st.session_state["g_streak"]), t("indovinati di fila"), "neutro"),
        (t("Indizi"), f"{st.session_state['g_seen']}/{len(clues)}", t("visti finora"), "neutro"),
    ]
)  # fmt: skip
st.caption(
    t("Giocatore del giorno, {today}", today=f"{today:%d/%m/%Y}")
    if st.session_state["g_daily"]
    else t("Partita libera")
)

for title, text in clues[: st.session_state["g_seen"]]:
    st.markdown(f"**{title}.** {text}")

if st.session_state["g_done"]:
    won = rnd.answer not in st.session_state["g_wrong"] and st.session_state.get("g_won")
    if won:
        st.success(t("Giusto: è **{x}** ({x2}).", x=f"{names[rnd.answer]}", x2=f"{player['club']}"))
    else:
        st.error(t("Era **{x}** ({x2}).", x=f"{names[rnd.answer]}", x2=f"{player['club']}"))
    st.markdown(t("[Apri la sua scheda](/giocatori?id={x})", x=f"{rnd.answer}"))
    st.stop()

st.subheader(t("Chi è?"))
cols = st.columns(2)
for k, option in enumerate(rnd.options):
    wrong = option in st.session_state["g_wrong"]
    if cols[k % 2].button(
        names[option], key=f"g_opt_{option}", disabled=wrong, width="stretch",
        icon=":material/close:" if wrong else None,
    ):  # fmt: skip
        if option == rnd.answer:
            st.session_state["g_score"] += guess.score(st.session_state["g_seen"])
            st.session_state["g_streak"] += 1
            st.session_state.update(g_done=True, g_won=True)
        else:
            st.session_state["g_wrong"].append(option)
            if st.session_state["g_seen"] < len(clues):
                st.session_state["g_seen"] += 1
            if len(st.session_state["g_wrong"]) >= guess.OPTIONS - 1:
                st.session_state.update(g_done=True, g_won=False, g_streak=0)
        if st.session_state["g_done"]:
            st.session_state["g_played"] += 1
        st.rerun()
if st.session_state["g_seen"] < len(clues) and st.button(
    t("Un altro indizio"), icon=":material/lightbulb:"
):
    st.session_state["g_seen"] += 1
    st.rerun()
