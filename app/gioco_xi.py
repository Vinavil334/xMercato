"""xMercato game: the best eleven you can build within a budget, and its season."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import streamlit as st

from xmercato import app_style
from xmercato.games import budget_xi, season_now
from xmercato.models import squad_prior
from xmercato.recommend import careers, market, undervalued, watchlist
from xmercato.recommend.slots import LABELS

FOLDER = Path(__file__).resolve().parents[1] / "mercato"


@st.cache_data
def load(tag: str, today: str) -> tuple[pd.DataFrame, market.NeedParts]:
    players, _ = careers.app_players(FOLDER, tag)
    table, _ = undervalued.fair_values(players, pd.Timestamp(today))
    table = table.dropna(subset=["valore", "valore_equo", "slot"])
    return table.drop_duplicates("tm_id").set_index("tm_id"), market.NeedParts.load(FOLDER, tag)


@st.cache_data(ttl=6 * 3600, show_spinner="Preparo il campionato…")
def league(season_start: int, squad: pd.DataFrame, usage: pd.DataFrame):
    strengths = season_now.strengths(season_start, squad, usage)
    values = squad_prior.current_values(squad, usage, set(strengths.teams))
    line = budget_xi.fit_line(strengths, values)
    return strengths, line, budget_xi.weakest(strengths)


def money(v: float) -> str:
    return f"{v:.1f} mln" if abs(v) < 10 else f"{v:.0f} mln"


app_style.inject()
app_style.hero(
    "Squadra ideale a budget",
    "Costruisci un undici (4-3-3) senza superare il budget. Paghi il valore di Transfermarkt, "
    "ma in campo conta quello che il giocatore fa davvero: il valore equo stimato dal suo "
    "rendimento. Chi trova le occasioni vince.",
    kicker="xMercato · Gioco",
)
tag = watchlist.latest_tag(FOLDER)
players, parts = load(tag, pd.Timestamp.today().date().isoformat())
season_start = int(tag.rsplit("_", 1)[1]) - tag.startswith("gennaio")
strengths, line, out = league(season_start, parts.squad, parts.usage)

cap = st.select_slider("Budget", budget_xi.BUDGETS, value=100, format_func=lambda v: f"{v} milioni")
picks: dict[str, list[int | None]] = {}
chosen: list[int] = []
for slot, n in budget_xi.FORMATION.items():
    pool = players[players["slot"] == slot].sort_values("valore_equo", ascending=False)
    pool = pool[pool["valore"] <= cap]
    options = [int(t) for t in pool.index]
    cols = st.columns(n)
    picks[slot] = []
    for k in range(n):
        pick = cols[k].selectbox(
            LABELS.get(slot, slot) + (f" {k + 1}" if n > 1 else ""),
            [t for t in options if t not in chosen],
            index=None,
            format_func=lambda t: (
                f"{players.at[t, 'giocatore']} · costa "
                f"{money(players.at[t, 'valore'])} · rende {money(players.at[t, 'valore_equo'])}"
            ),
            placeholder="Scegli…",
            key=f"xi_{slot}_{k}",
        )
        picks[slot].append(pick)
        if pick is not None:
            chosen.append(pick)

spent = float(players.loc[chosen, "valore"].sum()) if chosen else 0.0
worth = float(players.loc[chosen, "valore_equo"].sum()) if chosen else 0.0
app_style.cards(
    [
        ("Giocatori", f"{len(chosen)}/11", "", "neutro"),
        ("Speso", money(spent), f"su {cap} milioni", "bene" if spent <= cap else "male"),
        ("Valore in campo", money(worth), "somma dei valori equi", "neutro"),
        ("Affare", f"{worth / spent:.2f}×" if spent else "—", "valore in campo / speso", "neutro"),
    ]
)
if spent > cap:
    st.error("Hai superato il budget.")
    st.stop()
if not budget_xi.complete(picks):
    st.caption(
        "Completa l'undici per giocare la stagione. Nelle liste solo chi costa meno del budget, "
        "in ordine di valore equo."
    )
    st.stop()

table = budget_xi.play(budget_xi.with_team(strengths, line, worth, out))
me = table.loc[budget_xi.NAME]
top4 = 100 * me[["pos_1", "pos_2", "pos_3", "pos_4"]].sum()
down = 100 * me[[f"pos_{k}" for k in range(len(table) - 2, len(table) + 1)]].sum()
app_style.hero(
    f"{me['exp_points']:.0f} punti attesi, intorno al {me['pos_media']:.0f}° posto",
    f"Prime quattro nel {top4:.0f}% delle stagioni, retrocessione nel {down:.0f}%. "
    f"La tua squadra prende il posto del {out}.",
    kicker="La tua stagione, giocata 2.000 volte",
)
st.subheader("Classifica attesa")
shown = table.reset_index().rename(columns={"team": "Squadra"})
st.dataframe(
    pd.DataFrame(
        {
            "Squadra": shown["Squadra"],
            "Punti attesi": shown["exp_points"].round(1),
            "Posizione media": shown["pos_media"].round(1),
            "Prime 4": (100 * shown[["pos_1", "pos_2", "pos_3", "pos_4"]].sum(axis=1)).round(0),
        }
    ).style.apply(
        lambda r: (
            ["font-weight: 700; background-color: rgba(63,162,116,.18)"] * len(r)
            if r["Squadra"] == budget_xi.NAME
            else [""] * len(r)
        ),
        axis=1,
    ),
    hide_index=True,
    width="stretch",
    height=35 * (len(shown) + 1) + 3,
)
st.caption(
    "Forza della squadra dal valore in campo dell'undici, con la stessa relazione che lega oggi "
    "il valore degli undici di Serie A alla loro forza. Niente panchina, infortuni o intesa."
)
