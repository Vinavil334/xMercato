"""xMercato game: be the sporting director. A budget, a few moves, a whole season."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import streamlit as st

from xmercato import app_style
from xmercato.games import ds, season_now
from xmercato.models import squad_prior
from xmercato.recommend import careers, market, simulator, watchlist

FOLDER = Path(__file__).resolve().parents[1] / "mercato"


@st.cache_data
def load(tag: str) -> tuple[market.NeedParts, pd.DataFrame, dict]:
    parts = market.NeedParts.load(FOLDER, tag)
    players, _ = careers.app_players(FOLDER, tag)
    info = json.loads((FOLDER / f"info_{tag}.json").read_text())
    return parts, players, info


@st.cache_data(ttl=6 * 3600, show_spinner="Preparo il campionato…")
def strengths_now(season_start: int, squad: pd.DataFrame, usage: pd.DataFrame):
    return season_now.strengths(season_start, squad, usage)


def money(v: float) -> str:
    return f"{v:.1f} mln" if abs(v) < 10 else f"{v:.0f} mln"


app_style.inject()
app_style.hero(
    "Fai il DS",
    "Sei il direttore sportivo: hai un budget, puoi vendere e comprare, poi si gioca un'intera "
    "stagione con la tua squadra. Riesci a centrare l'obiettivo?",
    kicker="xMercato · Gioco",
)
try:
    tag = watchlist.latest_tag(FOLDER)
except FileNotFoundError:
    st.error("Mancano i dati del mercato.")
    st.stop()
parts, players, info = load(tag)
squad, usage = parts.squad, parts.usage
season_start = int(tag.rsplit("_", 1)[1]) - (tag.startswith("gennaio"))
strengths = strengths_now(season_start, squad, usage)
mapping = squad_prior.map_some(set(squad["club"]), set(strengths.teams))
clubs = sorted(c for c in squad["club"].unique() if mapping.get(c) in strengths.teams)

club = st.selectbox("La tua squadra", clubs, key="ds_club")
mine = squad[squad["club"] == club].sort_values("valore", ascending=False)
start_budget = ds.budget(mine["valore"].sum())

base_odds = ds.play(strengths, {}, seed=0, n_sims=ds.N_SIMS).odds_before
expected = ds.expected_position(base_odds, mapping[club])
minimum, dream = ds.targets(expected, len(strengths.teams))
st.markdown(
    f"**Obiettivo:** finire almeno **{minimum}°** (oggi ti danno intorno al {expected:.0f}°). "
    f"**Sogno:** **{dream}°** o meglio."
)

left, right = st.columns(2)
sold = left.multiselect(
    "Vendi",
    [int(i) for i in mine.index],
    format_func=lambda i: (
        f"{mine.at[i, 'giocatore']} · {mine.at[i, 'slot']} · "
        f"incassi {money(ds.SALE * mine.at[i, 'valore'])}"
    ),
    max_selections=ds.MAX_MOVES,
    placeholder="Giocatori della tua rosa",
    key=f"ds_sell_{club}",
)
others = players[~players["tm_id"].isin(mine["tm_id"].dropna().astype(int))].copy()
others = others.dropna(subset=["valore", "slot"]).sort_values("valore", ascending=False)
others = others.drop_duplicates("tm_id").set_index("tm_id")
bought_ids = right.multiselect(
    "Compra",
    [int(t) for t in others.index],
    format_func=lambda t: (
        f"{others.at[t, 'giocatore']} · {others.at[t, 'club']} · "
        f"{others.at[t, 'slot']} · costa {money(ds.PREMIUM * others.at[t, 'valore'])}"
    ),
    max_selections=ds.MAX_MOVES,
    placeholder="Rose di Serie A e candidati del mercato",
    key=f"ds_buy_{club}",
)
bought = others.loc[bought_ids].reset_index()
left_money = ds.balance(start_budget, mine.loc[sold, "valore"], bought["valore"])
app_style.cards(
    [
        ("Budget", money(start_budget), "20% del valore della rosa", "neutro"),
        ("Incassi", money(ds.SALE * mine.loc[sold, "valore"].sum()), "90% del valore", "neutro"),
        ("Spese", money(ds.PREMIUM * bought["valore"].sum()), "valore + 15%", "neutro"),
        ("Restano", money(left_money), "", "bene" if left_money >= 0 else "male"),
    ]
)

over = left_money < 0
if over:
    st.error("Sei oltre il budget: vendi qualcuno o compra di meno.")
if st.button("Gioca la stagione", type="primary", disabled=over, icon=":material/sports_soccer:"):
    st.session_state["ds_seed"] = int(np.random.default_rng().integers(1, 1_000_000))
    st.session_state["ds_for"] = (club, tuple(sold), tuple(bought_ids))

played = st.session_state.get("ds_for")
if not played or played != (club, tuple(sold), tuple(bought_ids)):
    st.caption(
        "Le mosse cambiano il valore dell'undici titolare e da lì i gol fatti e subiti, come "
        "nel Simulatore. Poi si gioca un campionato intero, andata e ritorno, dalla forza di "
        "oggi delle squadre."
    )
    st.stop()

after = simulator.new_squad(squad, club, list(sold), bought.rename(columns={"index": "tm_id"}))
change = simulator.strength_change(squad, after, usage)
factors = {
    mapping[r.club]: (float(r.gol_fatti), float(r.gol_subiti))
    for r in change.itertuples()
    if r.club in mapping
}
outcome = ds.play(strengths, factors, seed=st.session_state["ds_seed"])
me = mapping[club]
pos, pts = int(outcome.yours.at[me, "posizione"]), int(outcome.yours.at[me, "punti"])
pos0, pts0 = int(outcome.without.at[me, "posizione"]), int(outcome.without.at[me, "punti"])
title, line = ds.verdict(pos, minimum, dream)
app_style.hero(f"{title}: {pos}° con {pts} punti", line, kicker="La tua stagione")
exp_after = ds.expected_position(outcome.odds_after, me)
app_style.cards(
    [
        ("Senza le tue mosse", f"{pos0}° · {pts0} pt", "stessa stagione, stesse partite", "neutro"),
        ("Le mosse valgono", f"{pts - pts0:+d} punti", "in questa stagione", "bene" if pts >= pts0 else "male"),
        ("Posizione attesa", f"{exp_after:.1f}°", f"era {expected:.1f}° senza mosse", "neutro"),
        ("Prime 4", f"{100 * outcome.odds_after.loc[me, ['pos_1', 'pos_2', 'pos_3', 'pos_4']].sum():.0f}%", "su 2.000 stagioni", "neutro"),
    ]
)  # fmt: skip
table = outcome.yours.reset_index().rename(columns={"team": "Squadra"})
table.insert(0, "#", table.pop("posizione"))
table = table.rename(columns={"punti": "Punti"})
st.subheader("Classifica finale della tua stagione")
st.dataframe(
    table.style.apply(
        lambda r: (
            ["font-weight: 700; background-color: rgba(63,162,116,.18)"] * len(r)
            if r["Squadra"] == me
            else [""] * len(r)
        ),
        axis=1,
    ),
    hide_index=True,
    width="stretch",
    height=35 * (len(table) + 1) + 3,
)
st.button("Rigioca la stagione", on_click=lambda: st.session_state.update(
    ds_seed=int(np.random.default_rng().integers(1, 1_000_000))), icon=":material/replay:")  # fmt: skip
st.caption(
    f"Gioco del {date.today():%d/%m/%Y}: forza delle squadre dai risultati fino a oggi e dal "
    "valore degli undici; ogni stagione è un'estrazione casuale, rigiocando cambia."
)
