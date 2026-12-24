"""xMercato: be the sporting director. A budget, a few moves, a whole season."""

from __future__ import annotations

import numpy as np
import pandas as pd
import streamlit as st

from xmercato.games import ds, season_now
from xmercato.i18n import t
from xmercato.models import squad_prior
from xmercato.recommend import market, simulator
from xmercato.site import data, ui


@st.cache_data
def parts_of(tag: str) -> market.NeedParts:
    return market.NeedParts.load(data.MARKET, tag)


@st.cache_data(ttl=6 * 3600, show_spinner=False)
def strengths_now(season_start: int, squad: pd.DataFrame, usage: pd.DataFrame):
    return season_now.strengths(season_start, squad, usage)


@st.cache_data(show_spinner=False)
def expected_place(_strengths, club: str, day: str) -> float:
    return ds.expected_position(ds.play(_strengths, {}, seed=0).odds_before, club)


def new_season() -> None:
    st.session_state["ds_seed"] = int(np.random.default_rng().integers(1, 1_000_000))


def market_moves(
    club: str, mine: pd.DataFrame, players: pd.DataFrame
) -> tuple[list, list, pd.DataFrame]:
    left, right = st.columns(2, gap="large")
    sold = left.multiselect(
        t("Vendi"),
        [int(i) for i in mine.index],
        format_func=lambda i: (
            f"{mine.at[i, 'giocatore']}, {ui.slot(mine.at[i, 'slot']).lower()}, "
            + t("incassi {x}", x=ui.money(ds.SALE * mine.at[i, "valore"]))
        ),
        max_selections=ds.MAX_MOVES,
        placeholder=t("Dalla tua rosa"),
        key=f"ds_sell_{club}",
    )
    others = players[~players["tm_id"].isin(mine["tm_id"].dropna().astype(int))]
    others = others.dropna(subset=["valore", "slot"]).sort_values("valore", ascending=False)
    others = others.drop_duplicates("tm_id").set_index("tm_id")
    bought = right.multiselect(
        t("Compra"),
        [int(i) for i in others.index],
        format_func=lambda i: (
            f"{others.at[i, 'giocatore']}, {others.at[i, 'club']}, "
            f"{ui.slot(others.at[i, 'slot']).lower()}, "
            + t("costa {x}", x=ui.money(ds.PREMIUM * others.at[i, "valore"]))
        ),
        max_selections=ds.MAX_MOVES,
        placeholder=t("Scrivi un nome"),
        key=f"ds_buy_{club}",
    )
    return sold, bought, others.loc[bought].reset_index()


def result(outcome: ds.Outcome, me: str, minimum: int, dream: int) -> str:
    pos, points = (int(outcome.yours.at[me, c]) for c in ("posizione", "punti"))
    pos0, points0 = (int(outcome.without.at[me, c]) for c in ("posizione", "punti"))
    title, line = ds.verdict(pos, minimum, dream)
    top4 = outcome.odds_after.loc[me, ["pos_1", "pos_2", "pos_3", "pos_4"]].sum()
    table = outcome.yours.sort_values("posizione")
    return (
        ui.section(t(title), t(line))
        + ui.facts(
            [
                (t("Hai chiuso"), ui.place(pos), t("con {n} punti", n=points)),
                (t("Senza le tue mosse"), ui.place(pos0), t("con {n} punti", n=points0)),
                (t("Le mosse valgono"), ui.num(points - points0, sign=True), t("punti in questa stagione")),
                (t("In Champions"), ui.pct(top4), t("rigiocandola {n} volte", n=ui.num(ds.N_SIMS))),
            ]
        )
        + ui.table(
            [("", "n"), (t("Squadra"), ""), (t("Punti"), "n")],
            [[str(r.posizione), ui.who(c, club=c), str(r.punti)] for c, r in zip(table.index, table.itertuples(), strict=True)],
            mine=list(table.index).index(me),
        )
    )  # fmt: skip


ui.start()
tag = data.market_tag()
if tag is None:
    ui.show(ui.head(t("Fai il direttore sportivo"), t("I dati arrivano a breve.")))
    st.stop()
squad, usage = parts_of(tag).squad, parts_of(tag).usage
start = int(tag.rsplit("_", 1)[1]) - tag.startswith("gennaio")
with st.spinner(t("Preparo il campionato…")):
    strengths = strengths_now(start, squad, usage)
mapping = squad_prior.map_some(set(squad["club"]), set(strengths.teams))
clubs = sorted(c for c in squad["club"].unique() if mapping.get(c) in strengths.teams)
top = st.container()
club = st.selectbox(t("La tua squadra"), clubs, key="ds_club", width=420)
me = mapping[club]
mine = squad[squad["club"] == club].sort_values("valore", ascending=False)
budget = ds.budget(mine["valore"].sum())
expected = expected_place(strengths, me, str(pd.Timestamp.today().date()))
minimum, dream = ds.targets(expected, len(strengths.teams))
with top:
    ui.show(
        ui.head(
            t("Fai il direttore sportivo"),
            t(
                "Hai un budget, fino a sei cessioni e sei acquisti, poi si gioca un campionato intero. Comprare costa il 15% "
                "più del valore, vendere rende il 10% in meno."
            ),
        )
    )
goal = st.container()
sold, bought_ids, bought = market_moves(club, mine, data.players(tag)[0])
left = ds.balance(budget, mine.loc[sold, "valore"], bought["valore"])
with goal:
    ui.show(
        ui.facts(
            [
                (t("Devi arrivare almeno"), ui.place(minimum), t("è il posto che ti danno")),
                (t("Il sogno"), ui.place(dream) if dream == 1 else t("{n}° o meglio", n=dream), t("e la piazza ti porta in trionfo")),
                (t("Ti restano"), ui.money(left), t("su {x}", x=ui.money(budget))),
            ]
        )
    )  # fmt: skip
moves = (club, tuple(sold), tuple(bought_ids))
if left < 0:
    st.error(t("Sei fuori budget: vendi qualcuno o compra di meno."))
again = st.session_state.get("ds_for") == moves
if st.button(
    t("Rigioca la stagione") if again else t("Gioca la stagione"),
    type="primary",
    disabled=left < 0,
    key="ds_play",
):
    new_season()
    st.session_state["ds_for"] = moves
    again = True
if again and left >= 0:
    after = simulator.new_squad(squad, club, list(sold), bought)
    change = simulator.strength_change(squad, after, usage)
    factors = {
        mapping[r.club]: (float(r.gol_fatti), float(r.gol_subiti))
        for r in change.itertuples()
        if r.club in mapping
    }
    outcome = ds.play(strengths, factors, seed=st.session_state["ds_seed"])
    ui.show(result(outcome, me, minimum, dream))
