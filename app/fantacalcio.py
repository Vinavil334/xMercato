"""xMercato: fantacalcio. Whom to field this matchday and what to pay at the auction."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from xmercato.games import fanta
from xmercato.i18n import t
from xmercato.site import data, ui

ROLES = {"P": "Portieri", "D": "Difensori", "C": "Centrocampisti", "A": "Attaccanti"}


def opponent(text: str) -> str:
    """ "Roma (c)" as "in casa con la Roma": here just the club and where."""
    club, _, place = str(text).rpartition(" (")
    return f"{club}, {t('in casa') if place.startswith('c') else t('fuori casa')}"


def players(rows: pd.DataFrame, usual: bool = False) -> str:
    heads = [
        (t("Giocatore"), ""), (t("Contro"), "wide"), (t("Gioca"), ""), (t("Fantapunti"), "n"),
    ]  # fmt: skip
    if usual:
        heads.append((t("Rispetto al solito"), "n"))
    return ui.table(
        heads,
        [
            [
                ui.who(r.giocatore, r.club, r.club, r.tm_id),
                ui.esc(opponent(r.avversario)),
                ui.meter(r.p_gioca),
                f"<b>{ui.num(r.fantapunti, 1)}</b>",
                *([ui.num(r.differenza, 1, sign=True)] if usual else []),
            ]
            for r in rows.itertuples()
        ],
    )


def lineup(table: pd.DataFrame, points: pd.DataFrame) -> None:
    names = dict(
        zip(table["tm_id"].astype(int), table["giocatore"] + ", " + table["club"], strict=True)
    )
    saved = [int(p) for p in st.query_params.get("rosa", "").split(",") if p.strip().isdigit()]
    mine = st.multiselect(
        t("La tua rosa"),
        sorted(names, key=names.get),
        default=[p for p in saved if p in names],
        format_func=names.get,
        placeholder=t("Scrivi i nomi dei tuoi giocatori"),
        help=t("La rosa resta nel link della pagina: salvalo per ritrovarla."),
    )
    if not mine:
        st.query_params.pop("rosa", None)
        return
    st.query_params["rosa"] = ",".join(str(i) for i in mine)
    module, eleven = fanta.best_eleven(points, mine)
    title = t("Schiera il {modulo}", modulo=module) if module else t("Per ora schiera loro")
    ui.show(f'<h3 class="x-h3" style="margin-top:1.4rem">{title}</h3>' + players(eleven))
    bench = points[points["tm_id"].isin(mine) & ~points["tm_id"].isin(eleven["tm_id"])]
    if len(bench):
        ui.show(
            f'<h3 class="x-h3" style="margin-top:2rem">{t("In panchina, in quest’ordine")}</h3>'
            + players(bench)
        )


def advice(points: pd.DataFrame) -> None:
    ui.show(ui.section(t("Consigli per la giornata")))
    role = st.segmented_control(
        t("Ruolo"), list(ROLES), format_func=lambda r: t(ROLES[r]), default="A",
        key="ruolo_consigli", label_visibility="collapsed",
    )  # fmt: skip
    tips = fanta.tips(points[points["ruolo_fanta"] == (role or "A")], n=5)
    for column, kind, title in zip(
        st.columns(3, gap="large"),
        ("schiera", "sorpresa", "evita"),
        (t("Da schierare"), t("Le sorprese"), t("Da evitare")),
        strict=True,
    ):
        rows = tips[tips["consiglio"] == kind]
        items = "".join(
            f"<div><span><b>{ui.esc(r.giocatore)}</b><small>{ui.esc(r.club)}, "
            + (
                t("indisponibile")
                if r.indisponibile
                else t("contro {x}", x=ui.esc(str(r.avversario).rpartition(" (")[0]))
            )
            + f"</small></span><em>{ui.num(r.atteso, 1)}</em></div>"
            for r in rows.itertuples()
        )
        with column:
            ui.show(
                f'<h3 class="x-h3" style="margin:1rem 0 0.8rem">{title}</h3>'
                f'<div class="x-list">{items or t("Nessuno questa settimana.")}</div>'
            )
    ui.show(
        ui.note(
            t(
                "Fantapunti attesi: 6 di voto più i bonus probabili, per la probabilità di giocare. "
                "Le sorprese hanno una partita più facile del solito; chi è da evitare ne ha una "
                "più difficile, o non c'è."
            )
        )
    )


def auction(table: pd.DataFrame, teams: pd.DataFrame | None) -> None:
    ui.show(
        ui.section(
            t("Quanto pagarli all'asta"),
            t("Crediti consigliati per le partite che restano, anche per l'asta di riparazione."),
        )
    )
    a, b, c = st.columns(3)
    role = a.selectbox(t("Ruolo"), list(ROLES), index=3, format_func=lambda r: t(ROLES[r]))
    n_teams = b.slider(t("Partecipanti"), 6, 14, 10)
    credits = c.select_slider(t("Crediti a testa"), [250, 300, 500, 1000], value=500)
    left = 38 - teams["partite"] if teams is not None else pd.Series(dtype=float)
    conceded = teams["gol_subiti"] / teams["partite"] if teams is not None else left
    prices = fanta.auction(table, left, conceded, n_teams, credits)
    ui.show(
        ui.table(
            [(t("Giocatore"), ""), (t("Presenze attese"), "n wide"), (t("Bonus attesi"), "n"),
             (t("Crediti"), "n")],
            [
                [
                    ui.who(r.giocatore, r.club, r.club, r.tm_id), ui.num(r.presenze_attese),
                    ui.num(r.bonus_stagione, 1, sign=True), f"<b>{ui.num(r.crediti)}</b>",
                ]
                for r in prices[prices["ruolo_fanta"] == role].head(25).itertuples()
            ],
        )
        + ui.note(
            t(
                "I ruoli vengono dalla posizione in campo e possono non coincidere con il listone. "
                "Il voto è uguale per tutti: la differenza la fanno gol, assist e porta inviolata."
            )
        )
    )  # fmt: skip


ui.start()
tag = data.market_tag()
week = data.week(tag) if tag else None
ui.show(
    ui.head(
        t("Chi metti in campo?"),
        t(
            "Scrivi la tua rosa: scegliamo modulo e undici con le partite della giornata, gli "
            "infortuni e i gol che ci aspettiamo."
        ),
    )
)
if week is None:
    st.stop()
if week.points is None:
    st.info(t("Il calendario della prossima giornata esce a breve."))
else:
    lineup(week.table, week.points)
    advice(week.points)
auction(week.table, week.teams)
