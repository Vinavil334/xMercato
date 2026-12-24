"""xMercato: the coming matchday, who may score in it, and any other match you can think of."""

from __future__ import annotations

import streamlit as st

from xmercato.games import fanta
from xmercato.i18n import t
from xmercato.ingest import football_data
from xmercato.models import match_odds
from xmercato.site import data, ui

SCORERS = 3  # names shown for each side


def side(club: str, goals: float, scorers, out) -> str:
    """Under a match: expected goals, likely scorers and who is missing, for one side."""
    names = scorers[(scorers["club"] == club) & (scorers["p_gol"] > 0)].head(SCORERS)
    listed = ", ".join(f"{ui.esc(r.giocatore)} {ui.pct(r.p_gol)}" for r in names.itertuples())
    lines = [t("{x} gol attesi", x=ui.num(goals, 1))]
    lines += [f"{t('Può segnare')}: <b>{listed}</b>"] if listed else []
    if isinstance(out, str) and out:
        lines.append(f'<span class="x-mute">{t("Fuori")}: {ui.esc(out)}</span>')
    return "<br>".join(lines)


def next_round() -> None:
    tag = data.market_tag()
    week = data.week(tag) if tag else None
    if week is None or week.points is None:
        ui.show(
            ui.head(
                t("Le prossime partite"), t("Il calendario della prossima giornata esce a breve.")
            )
        )
        return
    scorers = fanta.scorers(week.points)
    top = scorers.iloc[0]
    ui.show(
        ui.head(
            t("{n}ª giornata, partita per partita", n=int(week.games["giornata"].iloc[0])),
            t(
                "Quante volte su 100 vince la squadra di casa, finisce pari o vince quella ospite. "
                "Il giocatore più vicino al gol è {nome}, {club}: segna {n} volte su 100.",
                nome=top["giocatore"],
                club=top["club"],
                n=f"{100 * top['p_gol']:.0f}",
            ),
        )
        + ui.games(
            [
                {
                    "home": g.home,
                    "away": g.away,
                    "odds": (g.p_home, g.p_draw, g.p_away),
                    "when": ui.kickoff(g.utc),
                    "sides": (
                        side(g.home, g.gol_casa, scorers, g.assenti_casa),
                        side(g.away, g.gol_trasferta, scorers, g.assenti_trasferta),
                    ),
                }
                for g in week.games.itertuples()
            ]
        )
    )


def any_match() -> None:
    ui.show(
        ui.section(
            t("Metti contro due squadre"),
            t("Una partita qualsiasi dei cinque grandi campionati, come se si giocasse oggi."),
        )
    )
    keys = list(football_data.LEAGUES)
    asked = st.query_params.get("campionato", keys[0])
    league, left, right = st.columns([1, 1.5, 1.5])
    key = league.selectbox(
        t("Campionato"),
        keys,
        index=keys.index(asked) if asked in keys else 0,
        format_func=lambda k: football_data.LEAGUES[k][0],
        key="partita_campionato",
    )
    code = football_data.LEAGUES[key][1]
    played, _ = data.results(code)
    if played.empty:
        st.info(t("I risultati non sono disponibili in questo momento: riprova tra poco."))
        return
    model = data.strengths(code, played, data.previous(code))
    teams = list(model.teams)

    def pick(column, label: str, param: str, options: list[str], default: int) -> str:
        wanted = st.query_params.get(param)
        index = options.index(wanted) if wanted in options else default
        return column.selectbox(label, options, index=index, key=f"partita_{param}_{key}")

    home = pick(left, t("In casa"), "casa", teams, 0)
    away = pick(right, t("Ospiti"), "trasferta", [x for x in teams if x != home], 0)
    odds = match_odds.odds(*model.expected_goals(home, away), rho=model.rho)
    ui.show(
        ui.games([{"home": home, "away": away, "odds": (odds.p_home, odds.p_draw, odds.p_away)}])
        + ui.facts(
            [
                (t("Il risultato più probabile") if not k else "", f"{r.casa}–{r.trasferta}",
                 t("{n} volte su 100", n=f"{100 * r.probabilita:.0f}"))
                for k, r in enumerate(match_odds.most_likely(odds, 4).itertuples())
            ]
        )
    )  # fmt: skip


ui.start()
next_round()
any_match()
