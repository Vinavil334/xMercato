"""xMercato game: the best eleven you can build within a budget, and its season."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import streamlit as st

from xmercato import app_style
from xmercato.games import budget_xi, season_now
from xmercato.i18n import t
from xmercato.models import squad_prior
from xmercato.recommend import careers, market, undervalued, watchlist
from xmercato.recommend.slots import LABELS as SLOT_LABELS

LABELS = {k: t(v) for k, v in SLOT_LABELS.items()}  # position names, translated

FOLDER = Path(__file__).resolve().parents[1] / "mercato"


@st.cache_data
def load(tag: str, today: str) -> tuple[pd.DataFrame, market.NeedParts]:
    players, _ = careers.app_players(FOLDER, tag)
    table, _ = undervalued.fair_values(players, pd.Timestamp(today))
    table = table.dropna(subset=["valore", "valore_equo", "slot"])
    return table.drop_duplicates("tm_id").set_index("tm_id"), market.NeedParts.load(FOLDER, tag)


@st.cache_data(ttl=6 * 3600, show_spinner=t("Preparo il campionato…"))
def league(season_start: int, squad: pd.DataFrame, usage: pd.DataFrame):
    strengths = season_now.strengths(season_start, squad, usage)
    values = squad_prior.current_values(squad, usage, set(strengths.teams))
    line = budget_xi.fit_line(strengths, values)
    return strengths, line, budget_xi.weakest(strengths)


def money(v: float) -> str:
    return t("{v} mln", v=f"{v:.1f}") if abs(v) < 10 else t("{v} mln", v=f"{v:.0f}")


app_style.inject()
app_style.hero(
    t("Squadra ideale a budget"),
    t(
        "Costruisci un undici (4-3-3) senza superare il budget. Paghi il valore di Transfermarkt, "
        "ma in campo conta quello che il giocatore fa davvero: il valore equo stimato dal suo "
        "rendimento. Chi trova le occasioni vince."
    ),
    kicker=t("xMercato · Gioco"),
    number="11",
)
tag = watchlist.latest_tag(FOLDER)
players, parts = load(tag, pd.Timestamp.today().date().isoformat())
season_start = int(tag.rsplit("_", 1)[1]) - tag.startswith("gennaio")
strengths, line, out = league(season_start, parts.squad, parts.usage)

cap = st.select_slider(
    t("Budget"), budget_xi.BUDGETS, value=100, format_func=lambda v: t("{v} milioni", v=v)
)
picks: dict[str, list[int | None]] = {}
chosen: list[int] = []
for slot, n in budget_xi.FORMATION.items():
    pool = players[players["slot"] == slot].sort_values("valore_equo", ascending=False)
    pool = pool[pool["valore"] <= cap]
    options = [int(i) for i in pool.index]
    cols = st.columns(n)
    picks[slot] = []
    for k in range(n):
        pick = cols[k].selectbox(
            LABELS.get(slot, slot) + (f" {k + 1}" if n > 1 else ""),
            [i for i in options if i not in chosen],
            index=None,
            format_func=lambda i: t(
                "{x} · costa {x2} · rende {x3}",
                x=f"{players.at[i, 'giocatore']}",
                x2=f"{money(players.at[i, 'valore'])}",
                x3=f"{money(players.at[i, 'valore_equo'])}",
            ),
            placeholder=t("Scegli…"),
            key=f"xi_{slot}_{k}",
        )
        picks[slot].append(pick)
        if pick is not None:
            chosen.append(pick)

spent = float(players.loc[chosen, "valore"].sum()) if chosen else 0.0
worth = float(players.loc[chosen, "valore_equo"].sum()) if chosen else 0.0
app_style.cards(
    [
        (t("Giocatori"), f"{len(chosen)}/11", "", "neutro"),
        (
            t("Speso"),
            money(spent),
            t("su {cap} milioni", cap=cap),
            "bene" if spent <= cap else "male",
        ),
        (t("Valore in campo"), money(worth), t("somma dei valori equi"), "neutro"),
        (
            t("Affare"),
            f"{worth / spent:.2f}×" if spent else "—",
            t("valore in campo / speso"),
            "neutro",
        ),
    ]
)
if spent > cap:
    st.error(t("Hai superato il budget."))
    st.stop()
if not budget_xi.complete(picks):
    st.caption(
        t(
            "Completa l'undici per giocare la stagione. Nelle liste solo chi costa meno del budget, "
            "in ordine di valore equo."
        )
    )
    st.stop()

table = budget_xi.play(budget_xi.with_team(strengths, line, worth, out))
me = table.loc[budget_xi.NAME]
top4 = 100 * me[["pos_1", "pos_2", "pos_3", "pos_4"]].sum()
down = 100 * me[[f"pos_{k}" for k in range(len(table) - 2, len(table) + 1)]].sum()
app_style.hero(
    t(
        "{x} punti attesi, intorno al {x2}° posto",
        x=f"{me['exp_points']:.0f}",
        x2=f"{me['pos_media']:.0f}",
    ),
    t(
        "Prime quattro nel {top4}% delle stagioni, retrocessione nel {down}%. "
        "La tua squadra prende il posto del {out}.",
        top4=f"{top4:.0f}",
        down=f"{down:.0f}",
        out=out,
    ),
    kicker=t("La tua stagione, giocata 2.000 volte"),
)
st.subheader(t("Classifica attesa"))
shown = table.reset_index().rename(columns={"team": t("Squadra")})
st.dataframe(
    pd.DataFrame(
        {
            t("Squadra"): shown[t("Squadra")],
            t("Punti attesi"): shown["exp_points"].round(1),
            t("Posizione media"): shown["pos_media"].round(1),
            t("Prime 4"): (100 * shown[["pos_1", "pos_2", "pos_3", "pos_4"]].sum(axis=1)).round(0),
        }
    ).style.apply(
        lambda r: (
            ["font-weight: 700; background-color: rgba(63,162,116,.18)"] * len(r)
            if r[t("Squadra")] == budget_xi.NAME
            else [""] * len(r)
        ),
        axis=1,
    ),
    hide_index=True,
    width="stretch",
    height=35 * (len(shown) + 1) + 3,
)
st.caption(
    t(
        "Forza della squadra dal valore in campo dell'undici, con la stessa relazione che lega oggi "
        "il valore degli undici di Serie A alla loro forza. Niente panchina, infortuni o intesa."
    )
)
