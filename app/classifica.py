"""xMercato: how the league ends, and what changes if a match goes the way you say."""

from __future__ import annotations

import altair as alt
import pandas as pd
import streamlit as st

from xmercato.i18n import t
from xmercato.ingest import football_data
from xmercato.sim import season
from xmercato.site import clubs, data, ui

RACES = {
    "Scudetto": "p_scudetto",
    "Champions": "p_champions",
    "Retrocessione": "p_retrocessione",
}
SHOWN = 5  # clubs in the chart of a race


def pick_league() -> str:
    keys = list(football_data.LEAGUES)
    asked = st.query_params.get("campionato", keys[0])
    key = st.segmented_control(
        t("Campionato"),
        keys,
        format_func=lambda k: football_data.LEAGUES[k][0],
        default=asked if asked in keys else keys[0],
        key="campionato",
        label_visibility="collapsed",
    )
    key = key or keys[0]
    if key == keys[0]:
        st.query_params.pop("campionato", None)
    else:
        st.query_params["campionato"] = key
    return key


def what_if(todo: pd.DataFrame, code: str) -> tuple[tuple[str, str, int, int], ...]:
    """The results the visitor decides, kept for the session."""
    pins: dict[tuple[str, str], tuple[int, int]] = st.session_state.setdefault(f"pins_{code}", {})
    left = list(zip(todo["home"], todo["away"], strict=True))
    for pair in [p for p in pins if p not in set(left)]:
        del pins[pair]  # played in the meantime
    ui.show(
        ui.section(
            t("E se finisse così?"),
            t("Decidi tu il risultato di una partita: rigiochiamo tutto il resto."),
        )
    )
    with st.form("e_se", clear_on_submit=True):
        match, home, away, go = st.columns([4, 1.2, 1.2, 1.6], vertical_alignment="bottom")
        pair = match.selectbox(
            t("Partita"),
            sorted(p for p in left if p not in pins),
            format_func=" – ".join,
            index=None,
            placeholder=t("Cerca una squadra"),
        )
        goals = (
            home.number_input(t("Gol casa"), 0, 15, 1),
            away.number_input(t("Gol ospiti"), 0, 15, 0),
        )
        if go.form_submit_button(t("Rigioca"), type="primary", width="stretch") and pair:
            pins[pair] = goals
            st.rerun()
    if pins:
        with st.container(horizontal=True, gap="small"):
            for (h, a), (x, y) in list(pins.items()):
                if st.button(
                    f"{h} {x}–{y} {a}", icon=":material/close:", key=f"pin_{h}_{a}",
                    help=t("Togli questo risultato"),
                ):  # fmt: skip
                    del pins[(h, a)]
                    st.rerun()
    return tuple((h, a, x, y) for (h, a), (x, y) in sorted(pins.items()))


def race_chart(history: pd.DataFrame, field: str) -> alt.LayerChart:
    last = history[history["data"] == history["data"].max()]
    names = last.nlargest(SHOWN, field)["squadra"].tolist()
    rows = history[history["squadra"].isin(names)]
    ends = last[last["squadra"].isin(names)].sort_values(field, ascending=False)
    # Labels at the end of the lines, pushed apart when two lines finish together.
    height, gap, spots = 340, 0.075, []
    top = max(float(rows[field].max()), 0.1)
    for value in ends[field] / top:
        spots.append(min(value, spots[-1] - gap) if spots else value)
    lift = max(0.0, -spots[-1])
    ends = ends.assign(
        y=[(s + lift) * top for s in spots],
        nome=[f"{r.squadra} {ui.pct(getattr(r, field))}" for r in ends.itertuples()],
    )
    color = alt.Color(
        "squadra:N",
        scale=alt.Scale(domain=names, range=[clubs.solid(c) for c in names]),
        legend=None,
    )
    scale = alt.Scale(domain=[0, top * (1 + lift)], nice=False)
    x = alt.X("data:T", title=None, axis=alt.Axis(format="%d/%m", grid=False, tickCount=5))
    lines = (
        alt.Chart(rows)
        .mark_line(strokeWidth=4, interpolate="step-after")
        .encode(
            x=x,
            y=alt.Y(
                f"{field}:Q", title=None, scale=scale, axis=alt.Axis(format=".0%", tickCount=4)
            ),
            color=color,
            tooltip=[
                alt.Tooltip("squadra:N", title=t("Squadra")),
                alt.Tooltip("data:T", title=t("Giorno"), format="%d/%m"),
                alt.Tooltip(f"{field}:Q", title=t("Probabilità"), format=".0%"),
            ],
        )
    )
    text = (
        alt.Chart(ends)
        .mark_text(align="left", dx=10, fontSize=15, fontWeight="bold", font="Instrument Sans")
        .encode(x="data:T", y=alt.Y("y:Q", scale=scale), text="nome:N", color=color)
    )
    return (
        (lines + text)
        .properties(height=height, padding={"right": 8, "left": 0, "top": 10, "bottom": 0})
        .configure_view(strokeWidth=0)
        .configure_axis(domain=False, labelFontSize=13, gridColor="#0d0f1220")
    )


ui.start()
top = st.container()
key = pick_league()
name, code, relegated = football_data.LEAGUES[key]
italy = code == "I1"
played, fresh = data.results(code)
if played.empty:
    with top:
        ui.show(
            ui.head(
                name, t("I risultati non sono disponibili in questo momento: riprova tra poco.")
            )
        )
    st.stop()

past = data.previous(code)
teams = sorted(set(played["home"]) | set(played["away"]))
todo = season.remaining_fixtures(played, teams)
injuries = data.injury_factors(str(pd.Timestamp.today().date())) if italy else ()
with st.spinner(t("Gioco il resto del campionato…")):
    base = data.simulate(code, played, past, injuries).sort_values("exp_points", ascending=False)

first = base["pos_1"].idxmax()
with top:
    ui.show(
        ui.head(
            t(
                "{squadra}, {n} volte su 100",
                squadra=first,
                n=f"{100 * base.at[first, 'pos_1']:.0f}",
            ),
            t(
                "Abbiamo giocato {volte} volte le {n} partite che mancano. Più scuro è il quadrato, "
                "più spesso la squadra chiude in quella posizione. I nomi sono larghi quanto i punti "
                "che ci aspettiamo.",
                volte=ui.num(data.N_SIMS),
                n=len(todo),
            ),
        )
    )
    if not fresh:
        st.info(t("La fonte dei risultati non risponde: qui può mancare qualche partita recente."))
board = st.container()
fixed = what_if(todo, code)
now = (
    data.simulate(code, played, past, injuries, fixed).sort_values("exp_points", ascending=False)
    if fixed
    else base
)
if fixed:
    moved = now["exp_points"] - base["exp_points"]
    most = moved.abs().sort_values(ascending=False)
    most = most[most >= 0.05].index[:4]
    ui.show(
        ui.facts(
            [
                (
                    club,
                    ui.num(moved[club], 1, sign=True),
                    t(
                        "punti: ora {x}, titolo {p}",
                        x=ui.num(now.at[club, "exp_points"]),
                        p=ui.pct(now.at[club, "pos_1"]),
                    ),
                )
                for club in most
            ]
        )
    )
with board:
    ui.show(ui.league(now, relegated, base if fixed else None, linked=italy))
    ui.show(
        ui.note(
            t("Risultati fino al {data}.", data=ui.day(played["date"].max(), year=True))
            + (" " + t("Conta anche chi è infortunato oggi.") if injuries else "")
        )
    )

if italy:
    history = data.race()
    if len(history) and history["data"].nunique() > 1:
        ui.show(ui.section(t("Come è cambiata la corsa")))
        race = st.segmented_control(
            t("Corsa"), list(RACES), format_func=t, default="Scudetto", label_visibility="collapsed"
        )
        st.altair_chart(race_chart(history, RACES[race or "Scudetto"]), width="stretch", theme=None)
