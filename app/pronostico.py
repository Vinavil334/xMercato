"""xMercato: the prediction of any match between two teams of the same league."""

from __future__ import annotations

from datetime import date

import altair as alt
import pandas as pd
import streamlit as st
from streamlit_app import (
    SAMPLE_START,
    current_season_start,
    load_online,
    load_previous,
    load_sample,
)

from xmercato import app_style
from xmercato.i18n import t
from xmercato.ingest import football_data
from xmercato.models import forecast, match_odds, poisson

SHOWN_GOALS = 5  # the score grid goes 0-5 each side


@st.cache_data(show_spinner=False)
def strengths_for(code: str) -> tuple[poisson.TeamStrengths, pd.Timestamp, int]:
    """Strengths fitted on the current season and the two before it, as for the table."""
    start = current_season_start(date.today())
    try:
        results = load_online(start, code)
    except Exception:  # network down: Serie A falls back to the bundled season
        results = None
    if results is None or results.empty:
        if code != "I1":
            raise LookupError(code)
        results, start = load_sample(), SAMPLE_START
    config = forecast.CONFIGS["gol"]
    past = forecast.stack({**load_previous(start, config.history_seasons, code), start: results})
    teams = sorted(set(results["home"]) | set(results["away"]))
    as_of = results["date"].max() + pd.Timedelta(days=1)
    return forecast.fit_as_of(past, start, as_of, config, teams), results["date"].max(), start


def grid_chart(scores: pd.DataFrame, home: str, away: str) -> alt.Chart:
    shown = scores[(scores["casa"] <= SHOWN_GOALS) & (scores["trasferta"] <= SHOWN_GOALS)]
    shown = shown.assign(pct=100 * shown["probabilita"])
    dark = getattr(st.context.theme, "type", "light") == "dark"
    ramp = app_style.RAMP_DARK[:4] if dark else app_style.RAMP[:4]
    peak = shown["pct"].max()
    base = alt.Chart(shown).encode(
        x=alt.X("trasferta:O", title=t("Gol {team}", team=away), axis=alt.Axis(labelAngle=0)),
        y=alt.Y("casa:O", title=t("Gol {team}", team=home)),
    )
    cells = base.mark_rect().encode(
        color=alt.Color("pct:Q", scale=alt.Scale(range=ramp, domainMin=0), legend=None),
        tooltip=[
            alt.Tooltip("casa:O", title=home),
            alt.Tooltip("trasferta:O", title=away),
            alt.Tooltip("pct:Q", title=t("Probabilità (%)"), format=".1f"),
        ],
    )
    text = base.mark_text(fontSize=12).encode(
        text=alt.Text("pct:Q", format=".0f"),
        color=alt.condition(
            f"datum.pct > {0.55 * peak:.2f}",
            alt.value("#111111" if dark else "white"),
            alt.value("white" if dark else "#111111"),
        ),
    )
    return (cells + text).properties(height=300)


app_style.inject()
header = st.container()
keys = list(football_data.LEAGUES)
asked = st.query_params.get("campionato", "serie-a")
key = (
    st.segmented_control(
        t("Campionato"),
        keys,
        format_func=lambda k: football_data.LEAGUES[k][0],
        default=asked if asked in keys else "serie-a",
        key="pronostico_campionato",
    )
    or "serie-a"
)
league, code, _ = football_data.LEAGUES[key]
try:
    with st.spinner(t("Stimo la forza delle squadre…")):
        strengths, last_result, _ = strengths_for(code)
except LookupError:
    app_style.hero(t("Pronostico di una partita"), kicker=f"xMercato · {league}")
    st.error(t("Non riesco a scaricare la {league}: riprova tra poco.", league=league))
    st.stop()

teams = list(strengths.teams)
want_home = st.query_params.get("casa", teams[0])
want_away = st.query_params.get("trasferta", teams[1])
left, right = st.columns(2)
home = left.selectbox(
    t("In casa"), teams, index=teams.index(want_home) if want_home in teams else 0
)
others = [x for x in teams if x != home]
away = right.selectbox(
    t("In trasferta"), others, index=others.index(want_away) if want_away in others else 0
)
st.query_params.update({"casa": home, "trasferta": away})
if key == "serie-a":
    st.query_params.pop("campionato", None)
else:
    st.query_params["campionato"] = key

result = match_odds.odds(*strengths.expected_goals(home, away), rho=strengths.rho)
with header:
    app_style.hero(
        f"{home} – {away}",
        t(
            "Come finirebbe giocata oggi, con la forza delle squadre stimata sui risultati di "
            "questa stagione e delle due precedenti."
        ),
        kicker=t("xMercato · Pronostico · {league}", league=league),
        chips=[
            t("Risultati al {data}", data=f"{last_result:%d/%m/%Y}"),
            t("Gol attesi {x} – {y}", x=f"{result.gol_casa:.1f}", y=f"{result.gol_trasferta:.1f}"),
        ],
        club=max((result.p_home, home), (result.p_away, away))[1],
        number=f"{100 * max(result.p_home, result.p_away):.0f}",
        note=t("La più probabile, con la sua percentuale"),
        wear=False,
    )
app_style.cards(
    [
        (t("1 · vince {team}", team=home), f"{result.p_home:.0%}", "", "neutro"),
        (t("X · pareggio"), f"{result.p_draw:.0%}", "", "neutro"),
        (t("2 · vince {team}", team=away), f"{result.p_away:.0%}", "", "neutro"),
        (
            t("Più di 2,5 gol"),
            f"{result.over_25:.0%}",
            t("Segnano entrambe: {p}", p=f"{result.both_score:.0%}"),
            "attenzione",
        ),
    ]
)

chart_col, list_col = st.columns([3, 2])
with chart_col:
    st.subheader(t("Probabilità di ogni risultato (%)"))
    st.altair_chart(grid_chart(result.scores, home, away), width="stretch")
with list_col:
    st.subheader(t("I risultati più probabili"))
    top = match_odds.most_likely(result, 6)
    st.dataframe(
        pd.DataFrame(
            {
                t("Risultato"): top["casa"].astype(str) + " – " + top["trasferta"].astype(str),
                t("Probabilità"): 100 * top["probabilita"],
            }
        ),
        hide_index=True,
        width="stretch",
        column_config={
            t("Probabilità"): st.column_config.ProgressColumn(
                format="%.1f%%", min_value=0, max_value=100 * float(top["probabilita"].max())
            )
        },
    )

st.caption(
    t(
        "Stesso modello della classifica simulata: forza in attacco e in difesa di ogni "
        "squadra con un modello di Poisson, partite recenti più pesanti, vantaggio del campo e "
        "correzione di Dixon-Coles per 0-0 e 1-1. Non tiene conto di infortuni, turnover e "
        "motivazioni: per la prossima giornata di Serie A, con gli assenti, vedi la pagina "
        "Classifica."
    )
)
