"""xMercato: league table simulator (level 1) and January market page.

Run with ``uv run streamlit run app/streamlit_app.py``.

The app only orchestrates: all the modelling lives in the ``xmercato`` package.
"""

from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path

PACKAGE = Path(__file__).resolve().parents[1] / "src" / "xmercato"


def fresh_package() -> bool:
    """Drop the ``xmercato`` modules from memory when their source files changed.

    The deployed app pulls new commits without restarting. Streamlit re-runs the page
    scripts but keeps the package modules it imported first, so a page could call a
    function that no longer has the arguments it expects. Comparing the newest source
    file time with the one seen last makes the next imports read the new code (also on
    the first run of a process, which costs one import). Returns True if it dropped them.
    """
    files = list(PACKAGE.rglob("*.py")) if PACKAGE.is_dir() else []
    stamp = max((p.stat().st_mtime for p in files), default=0.0)
    if getattr(sys, "_xmercato_stamp", None) == stamp:
        return False
    # ``streamlit_app`` too: some pages import it as a module, which holds the old package.
    stale = {"xmercato", "streamlit_app"} - {__name__}
    for name in [n for n in sys.modules if n in stale or n.startswith("xmercato.")]:
        del sys.modules[name]
    sys._xmercato_stamp = stamp
    return True


fresh_package()
try:
    import xmercato  # noqa: F401
except ModuleNotFoundError:  # running from a checkout where the package is not installed
    sys.path.insert(0, str(PACKAGE.parent))

import altair as alt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from xmercato import app_style, i18n  # noqa: E402
from xmercato.i18n import t, tr_config, tr_frame  # noqa: E402
from xmercato.i18n_en import HOW_IT_WORKS as HOW_IT_WORKS_EN  # noqa: E402
from xmercato.ingest import football_data  # noqa: E402
from xmercato.models import forecast, lineups, poisson  # noqa: E402
from xmercato.recommend import availability  # noqa: E402
from xmercato.recommend.market import NeedParts  # noqa: E402
from xmercato.sim import season  # noqa: E402

SEED = 2026
SAMPLE_LABEL = "2025/26 (completa, inclusa nell'app)"
SAMPLE_START = 2025
MODELS = {
    "Anche le due stagioni precedenti (consigliato)": "gol",
    "Solo la stagione scelta": "base",
}

# One-hue sequential ramp, light to dark. On a dark page it is reversed, so that
# "close to zero" always recedes into the background.
HEATMAP_ROW = 26  # pixels per team
MARKET = Path(__file__).resolve().parents[1] / "mercato"
PREDICTIONS = Path(__file__).resolve().parents[1] / "previsioni"


# ----------------------------------------------------------------------------- data


def current_season_start(today: date) -> int:
    """Serie A seasons start in August: before that, the 'current' one began last year."""
    return today.year if today.month >= 8 else today.year - 1


@st.cache_data(ttl=3600, show_spinner="Scarico i risultati…")
def load_online(season_start: int, code: str = "I1") -> pd.DataFrame:
    return football_data.load_results(football_data.league_url(code, season_start))


@st.cache_data(ttl=3600, show_spinner=False)
def load_fixtures(code: str) -> pd.DataFrame:
    try:
        return football_data.load_fixtures(football_data.FIXTURES_URL, code)
    except Exception:  # network down or file changed: no upcoming matches shown
        return pd.DataFrame(columns=["date", "home", "away", "time"])


@st.cache_data(show_spinner=False)
def upcoming(
    results: pd.DataFrame,
    previous: tuple[tuple[int, pd.DataFrame], ...],
    season_start: int,
    model: str,
    teams: tuple[str, ...],
    fixtures: pd.DataFrame,
) -> pd.DataFrame:
    """1X2 of the fixtures, from the same fitted strengths as the simulation."""
    past = forecast.stack({**dict(previous), season_start: results})
    as_of = results["date"].max() + pd.Timedelta(days=1)
    strengths = forecast.fit_as_of(past, season_start, as_of, forecast.CONFIGS[model], teams)
    known = set(strengths.teams)
    games = fixtures[fixtures["home"].isin(known) & fixtures["away"].isin(known)]
    if games.empty:
        return games
    lam = np.array(
        [strengths.expected_goals(h, a) for h, a in zip(games["home"], games["away"], strict=True)]
    )
    p = poisson.outcome_probabilities(lam[:, 0], lam[:, 1], rho=strengths.rho)
    return games.assign(
        p_home=p[:, 0], p_draw=p[:, 1], p_away=p[:, 2], gol_casa=lam[:, 0], gol_trasferta=lam[:, 1]
    )


def show_matches(games: pd.DataFrame, when: pd.Series) -> None:
    """The matches with their 1X2 split, expected goals and missing starters."""
    rows = []
    for (_, g), kickoff in zip(games.iterrows(), when, strict=True):
        missing = [
            f"{g[side]}: {g[column]}"
            for side, column in (("home", "assenti_casa"), ("away", "assenti_trasferta"))
            if isinstance(g.get(column), str) and g[column]
        ]
        rows.append(
            {
                "when": kickoff,
                "home": g["home"],
                "away": g["away"],
                "odds": (g["p_home"], g["p_draw"], g["p_away"]),
                "goals": t(
                    "{x} – {y} gol", x=f"{g['gol_casa']:.1f}", y=f"{g['gol_trasferta']:.1f}"
                ),
                "out": t("Senza {nomi}", nomi=" · ".join(missing)) if missing else "",
            }
        )
    app_style.matches(rows)


def show_upcoming(games: pd.DataFrame) -> None:
    """Next matches of a league other than Serie A, computed in the page."""
    if games.empty:
        return
    when = (games["date"].dt.strftime("%d/%m") + " " + games["time"].fillna("")).str.strip()
    st.subheader(t("Prossime partite"))
    show_matches(games, when)
    st.caption(
        t(
            "Probabilità calcolate qui con la stessa forza delle squadre usata per la classifica. "
            "Orari del Regno Unito, come nel calendario di football-data.co.uk."
        )
    )


@st.cache_data
def load_sample() -> pd.DataFrame:
    return football_data.load_results(football_data.SAMPLE_SEASON)


def load_previous(season_start: int, n: int, code: str = "I1") -> dict[int, pd.DataFrame]:
    """The ``n`` seasons before ``season_start``; empty if they cannot be downloaded."""
    try:
        return {s: load_online(s, code) for s in range(season_start - n, season_start)}
    except Exception:  # network down or file moved: the model falls back to one season
        return {}


@st.cache_data(show_spinner="Simulo il campionato…")
def market_tag(season_start: int) -> str | None:
    """The saved market files (squads, slots) of a season, if any: the latest window."""
    found = []
    for path in MARKET.glob("info_*.json"):
        tag = path.stem.removeprefix("info_")
        window, year = tag.rsplit("_", 1)
        if (
            int(year) - (window == "gennaio") == season_start
            and (MARKET / f"rosa_{tag}.csv").exists()
        ):
            found.append(tag)
    return max(found, key=lambda t: t.rsplit("_", 1)[1], default=None)


@st.cache_data
def injury_effect(tag: str, absences: pd.DataFrame, start: str, season_start: int) -> pd.DataFrame:
    parts = NeedParts.load(MARKET, tag)
    return lineups.absence_effect(
        parts.squad, parts.usage, absences, pd.Timestamp(start), lineups.season_end(season_start)
    )


def absences_for(tag: str) -> pd.DataFrame | None:
    """The injury list: as edited in the market page in this session, else the saved file."""
    edited = st.session_state.get(f"assenze_{tag}")
    if edited is not None:
        return edited
    info = json.loads((MARKET / f"info_{tag}.json").read_text())
    path = info.get("indisponibili")
    root = MARKET.parent
    return availability.read(root / path) if path and (root / path).exists() else None


def run(
    results: pd.DataFrame,
    previous: tuple[tuple[int, pd.DataFrame], ...],
    season_start: int,
    model: str,
    teams: tuple[str, ...],
    injuries: tuple[tuple[str, float, float], ...],
    goals_for: tuple[tuple[str, float], ...],
    goals_against: tuple[tuple[str, float], ...],
    fixed: tuple[tuple[str, str, int, int], ...],
    n_sims: int,
) -> pd.DataFrame:
    """Fit on the real results, apply the scenario, simulate. Cached on every input."""
    past = forecast.stack({**dict(previous), season_start: results})
    as_of = results["date"].max() + pd.Timedelta(days=1) if len(results) else past["date"].max()
    strengths = forecast.fit_as_of(past, season_start, as_of, forecast.CONFIGS[model], teams)
    known = set(strengths.teams)
    strengths = strengths.scaled(
        goals_for={t: f for t, f, _ in injuries if t in known},
        goals_against={t: g for t, _, g in injuries if t in known},
    )
    strengths = strengths.scaled(goals_for=dict(goals_for), goals_against=dict(goals_against))
    fixed_df = pd.DataFrame(fixed, columns=["home", "away", "home_goals", "away_goals"])
    return season.simulate(strengths, results, n_sims=n_sims, seed=SEED, fixed=fixed_df)


# ------------------------------------------------------------------------- scenario


def reset_scenario() -> None:
    st.session_state["mod_teams"] = []
    st.session_state["fixed"] = {}
    for key in list(st.session_state):
        if key.startswith(("gf_", "ga_")):
            del st.session_state[key]


def remove_fixed(pair: tuple[str, str]) -> None:
    st.session_state["fixed"].pop(pair, None)


def strength_controls(teams: list[str]) -> tuple[dict[str, float], dict[str, float]]:
    st.markdown(f"**{t('Forza delle squadre')}**")
    chosen = st.multiselect(
        t("Squadre da modificare"),
        teams,
        key="mod_teams",
        placeholder=t("Scegli una o più squadre"),
        label_visibility="collapsed",
    )
    goals_for, goals_against = {}, {}
    for team in chosen:
        left, right = st.columns(2)
        up = left.slider(
            f"{team}: {t('gol fatti')}", -50, 50, 0, 5, format="%+d%%", key=f"gf_{team}"
        )
        down = right.slider(
            f"{team}: {t('gol subiti')}", -50, 50, 0, 5, format="%+d%%", key=f"ga_{team}"
        )
        if up:
            goals_for[team] = 1 + up / 100
        if down:
            goals_against[team] = 1 + down / 100
    if not chosen:
        st.caption(
            t(
                "Esempio: +10% di gol fatti equivale a un attacco che segna un gol in più ogni dieci."
            )
        )
    return goals_for, goals_against


def fixed_controls(todo: pd.DataFrame) -> dict[tuple[str, str], tuple[int, int]]:
    st.markdown(f"**{t('Risultati fissati')}**")
    fixed: dict[tuple[str, str], tuple[int, int]] = st.session_state.setdefault("fixed", {})
    # Drop pins that no longer apply (the date moved and the match has now been played).
    left_to_play = set(zip(todo["home"], todo["away"], strict=True))
    for pair in [p for p in fixed if p not in left_to_play]:
        del fixed[pair]

    options = [pair for pair in zip(todo["home"], todo["away"], strict=True) if pair not in fixed]
    with st.form("fix_result", clear_on_submit=True, border=False):
        match = st.selectbox(
            t("Partita ancora da giocare"),
            options,
            format_func=lambda pair: f"{pair[0]} – {pair[1]}",
            index=None,
            placeholder=t("Scegli una partita (casa – trasferta)"),
            label_visibility="collapsed",
        )
        left, right, button = st.columns([1, 1, 1.4], vertical_alignment="bottom")
        home_goals = left.number_input(t("Gol casa"), 0, 15, 0)
        away_goals = right.number_input(t("Gol trasferta"), 0, 15, 0)
        if button.form_submit_button(t("Fissa il risultato"), width="stretch") and match:
            fixed[match] = (int(home_goals), int(away_goals))

    for (home, away), (hg, ag) in fixed.items():
        text, button = st.columns([4, 1], vertical_alignment="center")
        text.write(f"{home} – {away} **{hg}-{ag}**")
        button.button(
            t("Togli"), key=f"rm_{home}_{away}", on_click=remove_fixed, args=((home, away),)
        )
    return fixed


# -------------------------------------------------------------------------- display


def league_table(summary: pd.DataFrame) -> pd.DataFrame:
    table = pd.DataFrame(
        {
            "#": range(1, len(summary) + 1),
            "Squadra": summary.index,
            "PG": summary["played"].to_numpy(),
            "Punti": summary["points"].to_numpy(),
            "Punti attesi": summary["exp_points"].to_numpy(),
            "Scudetto": 100 * summary["p_title"].to_numpy(),
            "Prime 4": 100 * summary["p_top4"].to_numpy(),
            "Europa (5°)": 100 * summary["p_europa"].to_numpy(),
            "Conference (6°)": 100 * summary["p_conference"].to_numpy(),
            "Retrocessione": 100 * summary["p_relegation"].to_numpy(),
        }
    )
    return table.set_index("#")


def show_table(summary: pd.DataFrame, title: str = "Scudetto", relegated: int = 3) -> None:
    def share(help_text: str) -> st.column_config.ProgressColumn:
        return st.column_config.ProgressColumn(
            format="%.1f%%", min_value=0, max_value=100, help=help_text
        )

    last = {2: t("ultime due"), 3: t("ultime tre")}.get(relegated, str(relegated))
    st.dataframe(
        tr_frame(league_table(summary).rename(columns={"Scudetto": title})),
        width="stretch",
        height=35 * (len(summary) + 1) + 3,
        column_config=tr_config(
            {
                "#": st.column_config.NumberColumn(width=40),
                "Squadra": st.column_config.TextColumn(width=140),
                "PG": st.column_config.NumberColumn(width=60, help=t("Partite giocate")),
                "Punti": st.column_config.NumberColumn(
                    width=70, help=t("Punti reali alla data scelta")
                ),
                "Punti attesi": st.column_config.NumberColumn(
                    width=110,
                    format="%.1f",
                    help=t("Media dei punti finali nelle stagioni simulate"),
                ),
                title: share(t("Probabilità di finire al primo posto")),
                "Prime 4": share(
                    t("Probabilità di finire tra le prime quattro (Champions League)")
                ),
                "Europa (5°)": share(
                    t(
                        "Probabilità di finire quinta. Senza contare la Coppa Italia e un eventuale "
                        "posto in più dato dall'UEFA, che a maggio possono spostare i posti europei"
                    )
                ),
                "Conference (6°)": share(t("Probabilità di finire sesta (vedi Europa)")),
                "Retrocessione": share(t("Probabilità di finire tra le {last}", last=last)),
            }
        ),
    )


def show_league(summary: pd.DataFrame, title: str, relegated: int) -> None:
    """The league table as drawn on the page; ``show_table`` has the sortable version."""
    zones = {1: "champions", 2: "champions", 3: "champions", 4: "champions"}
    zones |= {5: "europa", 6: "conference"}
    app_style.league(
        [
            {
                "team": team,
                "played": int(row["played"]),
                "points": int(row["points"]),
                "expected": float(row["exp_points"]),
                "odds": (row["p_title"], row["p_top4"], row["p_relegation"]),
                "zone": "giu" if k > len(summary) - relegated else zones.get(k, ""),
            }
            for k, (team, row) in enumerate(summary.iterrows(), start=1)
        ],
        {
            "team": t("Squadra"),
            "played": t("PG"),
            "points": t("Punti"),
            "expected": t("Punti attesi"),
            "odds": [t(title), t("Prime 4"), t("Retrocessione")],
        },
        [
            ("champions", t("Champions League")),
            ("europa", t("Europa League (5°)")),
            ("conference", t("Conference League (6°)")),
            ("giu", t("Retrocessione")),
            ("", t("Barra: punti di oggi in pieno, punti attesi in chiaro")),
        ],
    )


def show_changes(summary: pd.DataFrame, baseline: pd.DataFrame) -> None:
    base = baseline.reindex(summary.index)
    delta = pd.DataFrame(
        {
            "Squadra": summary.index,
            "Punti attesi": (summary["exp_points"] - base["exp_points"]).to_numpy(),
            "Scudetto": 100 * (summary["p_title"] - base["p_title"]).to_numpy(),
            "Prime 4": 100 * (summary["p_top4"] - base["p_top4"]).to_numpy(),
            "Retrocessione": 100 * (summary["p_relegation"] - base["p_relegation"]).to_numpy(),
        }
    )
    # Every opponent of a modified team moves a little: keep only the changes worth reading.
    moved = (delta["Punti attesi"].abs() >= 0.5) | (delta.iloc[:, 2:].abs() >= 1.0).any(axis=1)
    delta = delta[moved].sort_values("Punti attesi", ascending=False, key=abs)
    if delta.empty:
        st.caption(t("Con questo scenario non cambia nulla di apprezzabile."))
        return
    numbers = delta.columns[1:]
    delta[numbers] = delta[numbers].round(1) + 0.0  # the sum turns -0.0 into 0.0
    points = st.column_config.NumberColumn(format="%+.1f")
    pp = t("Punti percentuali")
    st.dataframe(
        tr_frame(delta.set_index("Squadra")),
        width="stretch",
        column_config=tr_config(
            {
                "Punti attesi": points,
                "Scudetto": st.column_config.NumberColumn(format="%+.1f", help=pp),
                "Prime 4": st.column_config.NumberColumn(format="%+.1f", help=pp),
                "Retrocessione": st.column_config.NumberColumn(format="%+.1f", help=pp),
            }
        ),
    )
    st.caption(
        t(
            "Differenze rispetto alla simulazione senza modifiche: punti attesi in punti, le "
            "altre colonne in punti percentuali. Sono elencate solo le squadre che si spostano "
            "di almeno mezzo punto o di un punto percentuale."
        )
    )


def position_heatmap(table: pd.DataFrame) -> alt.Chart:
    pos_cols = [c for c in table.columns if c.startswith("pos_")]
    long = (
        table[pos_cols]
        .rename(columns=lambda c: int(c.removeprefix("pos_")))
        .rename_axis(columns="Posizione")
        .stack()
        .rename("Probabilità")
        .reset_index()
        .rename(columns={"team": "Squadra"})
    )
    long = long[long["Probabilità"] >= 0.001]  # cells that would show as 0.0% stay empty

    dark = getattr(st.context.theme, "type", "light") == "dark"
    ramp = app_style.RAMP_DARK if dark else app_style.RAMP
    return (
        alt.Chart(long)
        .mark_rect()
        .encode(
            x=alt.X(
                "Posizione:O",
                title=t("Posizione finale"),
                axis=alt.Axis(
                    orient="top", labelAngle=0, ticks=False, domain=False, labelOverlap=False
                ),
                scale=alt.Scale(domain=list(range(1, len(table) + 1)), paddingInner=0.1),
            ),
            y=alt.Y(
                "Squadra:N",
                sort=list(table.index),
                title=None,
                axis=alt.Axis(ticks=False, domain=False, labelOverlap=False, labelLimit=120),
                scale=alt.Scale(paddingInner=0.1),
            ),
            color=alt.Color(
                "Probabilità:Q",
                scale=alt.Scale(range=ramp, domainMin=0),
                legend=alt.Legend(title=t("Probabilità"), format=".0%", orient="bottom"),
            ),
            tooltip=[
                alt.Tooltip("Squadra:N", title=t("Squadra")),
                alt.Tooltip("Posizione:O", title=t("Posizione finale")),
                alt.Tooltip("Probabilità:Q", title=t("Probabilità"), format=".1%"),
            ],
        )
        .properties(height=HEATMAP_ROW * len(table))
        .configure_view(strokeWidth=0)
    )


# ----------------------------------------------------------------------------- page


def headline(
    summary: pd.DataFrame, played: int, todo: int, as_of: date, league: str = "Serie A"
) -> None:
    """Hero and stat cards at the top of the page: the shirt is the favourite's."""
    first = summary["p_title"].idxmax()
    app_style.hero(
        t("Simulatore della classifica"),
        t(
            "Come può finire la {league}, giocando migliaia di volte le partite che mancano. "
            "Cambia la forza di una squadra o fissa un risultato e guarda cosa succede.",
            league=league,
        ),
        kicker=f"xMercato · {league}",
        chips=[
            t("Risultati al {data}", data=f"{as_of:%d/%m/%Y}"),
            t("{n} partite giocate", n=played),
            t("{n} da simulare", n=todo),
        ],
        club=first,
        number=f"{summary.loc[first, 'exp_points']:.0f}",
        note=t("{team}: favorita, con i punti attesi", team=first),
        wear=False,
    )
    by_title = summary.sort_values("p_title", ascending=False)
    second = by_title.index.drop(first)[0]
    # The Champions League race: the team whose top-four odds are closest to a coin toss.
    race = (summary["p_top4"] - 0.5).abs().idxmin()
    danger = summary["p_relegation"].idxmax()
    app_style.cards(
        [
            (
                t("Favorita per lo scudetto" if league == "Serie A" else "Favorita per il titolo"),
                f"{first} · {summary.loc[first, 'p_title']:.0%}",
                t("poi {team} al {p}", team=second, p=f"{summary.loc[second, 'p_title']:.0%}"),
                "bene",
            ),
            (
                t("In bilico per la Champions"),
                f"{race} · {summary.loc[race, 'p_top4']:.0%}",
                t("probabilità di chiudere tra le prime quattro"),
                "neutro",
            ),
            (
                t("Più a rischio"),
                f"{danger} · {summary.loc[danger, 'p_relegation']:.0%}",
                t("probabilità di retrocedere"),
                "male",
            ),
            (
                t("Punti attesi della prima"),
                f"{summary['exp_points'].max():.0f}",
                t("oggi ne ha {n}", n=int(summary.loc[summary["exp_points"].idxmax(), "points"])),
                "attenzione",
            ),
        ]
    )


def classifica() -> None:
    app_style.inject()
    top = st.container()
    keys = list(football_data.LEAGUES)
    asked = st.query_params.get("campionato", "serie-a")
    key = (
        st.segmented_control(
            t("Campionato"),
            keys,
            format_func=lambda k: football_data.LEAGUES[k][0],
            default=asked if asked in keys else "serie-a",
            key="campionato",
        )
        or "serie-a"
    )
    if key == "serie-a":
        st.query_params.pop("campionato", None)
    else:
        st.query_params["campionato"] = key
    league, code, relegated = football_data.LEAGUES[key]
    italy = key == "serie-a"

    live_start = current_season_start(date.today())
    live_label = f"{live_start}/{(live_start + 1) % 100:02d} (in corso)"

    def season_name(label: str) -> str:
        return label.replace("(in corso)", t("(in corso)")).replace(
            "(completa, inclusa nell'app)", t("(completa, inclusa nell'app)")
        )

    with st.sidebar:
        st.header(t("Dati"))
        choice = st.radio(
            t("Stagione"),
            [live_label, SAMPLE_LABEL] if italy else [live_label],
            format_func=season_name,
        )
        results, season_start = None, SAMPLE_START
        if choice == live_label:
            try:
                results = load_online(live_start, code)
            except Exception as error:  # network down, file not published yet, format changed
                if not italy:
                    st.error(
                        t(
                            "Non riesco a scaricare la {league} da football-data.co.uk "
                            "({error}). Riprova tra poco.",
                            league=league,
                            error=type(error).__name__,
                        )
                    )
                    st.stop()
                st.warning(
                    t(
                        "Non riesco a scaricare la stagione in corso da football-data.co.uk "
                        "({error}). Uso la stagione 2025/26 inclusa nell'app.",
                        error=type(error).__name__,
                    )
                )
            else:
                season_start = live_start
        if (results is None or results.empty) and not italy:
            st.info(
                t("La {league} non ha ancora partite giocate in questa stagione.", league=league)
            )
            st.stop()
        if results is None or results.empty:
            results, season_start = load_sample(), SAMPLE_START

        teams = sorted(set(results["home"]) | set(results["away"]))
        first, last = results["date"].min().date(), results["date"].max().date()
        complete = len(season.remaining_fixtures(results, teams)) == 0
        # A finished season is only interesting from an earlier point: start at the halfway mark.
        default = results["date"].iloc[len(results) // 2].date() if complete else last
        as_of = st.slider(
            t("Usa i risultati fino al"), first, last, default, format="DD/MM/YYYY",
            help=t("Sposta indietro la data per vedere come appariva il campionato in quel momento."),
        )  # fmt: skip
        n_sims = st.select_slider(t("Stagioni simulate"), [2_000, 10_000, 20_000], value=10_000)
        model_label = st.radio(
            t("Da quali partite stimare la forza"),
            list(MODELS),
            format_func=t,
            help=t(
                "Con le stagioni precedenti le previsioni sono più precise, soprattutto nelle "
                "prime giornate: vedi il backtest in docs/STUDIO.md."
            ),
        )
        model = MODELS[model_label]
        previous = load_previous(season_start, forecast.CONFIGS[model].history_seasons, code)
        if forecast.CONFIGS[model].history_seasons and not previous:
            st.warning(t("Non riesco a scaricare le stagioni precedenti: uso solo quella scelta."))
            model = "base"

        # Injuries: only for the season in progress, seen from its latest results.
        tag = market_tag(season_start) if italy else None
        absences = absences_for(tag) if tag else None
        use_injuries = False
        if absences is not None and as_of == last and not complete:
            use_injuries = st.toggle(
                t("Conta gli infortuni"),
                value=True,
                help=t(
                    "Le partite rimanenti si giocano senza gli infortunati, finché non rientrano. "
                    "Elenco nella pagina Mercato, scheda Rosa e infortuni."
                ),
            )

    played = results[results["date"].dt.date <= as_of].reset_index(drop=True)
    effect = None
    if use_injuries:
        start = max(pd.Timestamp(as_of) + pd.Timedelta(days=1), pd.Timestamp.today().normalize())
        effect = injury_effect(tag, absences, start.date().isoformat(), season_start)
    injuries = (
        tuple((r.club, float(r.gol_fatti), float(r.gol_subiti)) for r in effect.itertuples())
        if effect is not None
        else ()
    )
    todo = season.remaining_fixtures(played, teams)
    expected_teams = 18 if relegated == 2 else 20
    if len(teams) != expected_teams:
        st.warning(
            t(
                "Nei risultati compaiono {n} squadre invece di {m}: a inizio stagione le squadre "
                "che non hanno ancora giocato mancano dalla simulazione.",
                n=len(teams),
                m=expected_teams,
            )
        )

    with st.container(border=True):
        head, reset = st.columns([5, 1], vertical_alignment="center")
        head.subheader(t("Scenario: e se…"))
        reset.button(t("Azzera"), on_click=reset_scenario, width="stretch")
        left, right = st.columns(2, gap="large")
        with left:
            goals_for, goals_against = strength_controls(teams)
        with right:
            fixed = fixed_controls(todo)

    args = (played, tuple(sorted(previous.items())), season_start, model, tuple(teams), injuries)
    scenario = (
        tuple(sorted(goals_for.items())),
        tuple(sorted(goals_against.items())),
        tuple((h, a, hg, ag) for (h, a), (hg, ag) in sorted(fixed.items())),
    )
    table = run(*args, *scenario, n_sims)
    summary = season.summarise(table, relegated=relegated)
    summary["p_europa"], summary["p_conference"] = table["pos_5"], table["pos_6"]
    has_scenario = any(scenario)
    with top:
        headline(
            season.summarise(run(*args, (), (), (), n_sims), relegated=relegated),
            len(played),
            len(todo),
            as_of,
            league,
        )

    if has_scenario:
        st.subheader(t("Cosa cambia"))
        baseline = season.summarise(run(*args, (), (), (), n_sims), relegated=relegated)
        show_changes(summary, baseline)

    if season_start == live_start and italy:
        show_next_round()
    elif season_start == live_start:
        fixtures = load_fixtures(code)
        soon = (
            fixtures[
                (fixtures["date"] >= pd.Timestamp(as_of))
                & (fixtures["date"] <= fixtures["date"].min() + pd.Timedelta(days=6))
            ]
            if len(fixtures)
            else fixtures
        )
        show_upcoming(upcoming(*args[:5], soon))

    st.subheader(t("Classifica finale prevista"))
    title = "Scudetto" if italy else "Titolo"
    show_league(summary, title, relegated)
    with st.expander(t("Tutti i numeri, ordinabili")):
        show_table(summary, title, relegated)

    if season_start == live_start and italy:
        show_races()

    st.subheader(t("Dove può finire ogni squadra"))
    st.altair_chart(position_heatmap(table), width="stretch", height=HEATMAP_ROW * len(table) + 110)
    with st.expander(t("Le stesse probabilità in tabella")):
        grid = table.filter(like="pos_").rename(columns=lambda c: c.removeprefix("pos_"))
        st.dataframe((100 * grid).round(1), width="stretch")

    if effect is not None:
        show_injuries(effect, summary, season.summarise(run(*args[:-1], (), *scenario, n_sims)))

    with st.expander(t("Come funziona, e cosa non fa")):
        st.markdown(HOW_IT_WORKS_EN if i18n.english() else HOW_IT_WORKS)
    st.caption(
        t(
            "Dati: [football-data.co.uk](https://www.football-data.co.uk). "
            "Codice: [github.com/Vinavil334/xMercato](https://github.com/Vinavil334/xMercato). "
            "Sono stime, non consigli per scommesse."
        )
    )


HOW_IT_WORKS = """
- **Modello.** La forza in attacco e in difesa di ogni squadra è stimata con un modello di Poisson
  dai risultati fino alla data scelta e, se lo lasci attivo, da quelli delle due stagioni precedenti:
  le partite più vecchie contano meno (metà peso ogni 9 mesi circa) e le neopromosse partono sotto la
  media. Le partite rimanenti vengono giocate migliaia di volte, con la correzione di Dixon-Coles che
  rende un po' più frequenti 0-0 e 1-1 (il Poisson semplice sottostima i pareggi).
- **Quanto è preciso.** Provato sulle stagioni 2020–2025 partita per partita, questo modello resta
  dietro alle quote dei bookmaker, ma recupera circa il 60% della distanza rispetto al modello con la
  sola stagione in corso. Dettagli in `docs/STUDIO.md` nel repository.
- **Scenario.** Le modifiche alla forza valgono per tutte le partite rimanenti della squadra. I risultati
  fissati entrano nella classifica finale ma non cambiano la stima della forza.
- **Confronto pulito.** Scenario e simulazione di base usano gli stessi numeri casuali: cambiano solo le
  partite toccate dalle tue modifiche, quindi le differenze non sono rumore.
- **Infortuni.** Le partite rimanenti si giocano senza gli infortunati finché non rientrano. Quanto
  pesa un'assenza dipende da quanto vale l'undici titolare senza di lui: secondo le quote dei bookmaker
  (2.447 partite dal 2019), un undici che vale il 10% in meno segna circa l'1% in meno e fa segnare
  l'1,3% in più all'avversario. È poco, e infatti sul 2023–2025 aggiungerlo non ha migliorato le
  previsioni: gli infortuni spostano al massimo qualche decimo di punto.
- **Limiti.** A pari punti decide la differenza reti, non gli scontri diretti. Il modello guarda solo i
  gol: gli xG migliorano poco le previsioni e non c'è una fonte gratuita aggiornata per la stagione in
  corso. Niente mercato o calendario delle coppe. A inizio stagione le stime restano incerte.
"""


RACES = {
    "Scudetto": "p_scudetto",
    "Champions League": "p_champions",
    "Europa League (5°)": "p_europa",
    "Conference League (6°)": "p_conference",
    "Retrocessione": "p_retrocessione",
    "Punti attesi": "punti_attesi",
}


def show_races() -> None:
    """How the races moved during the season, from the daily snapshots of the workflow."""
    path = PREDICTIONS / "classifica_prevista.csv"
    if not path.exists():
        return
    history = pd.read_csv(path, parse_dates=["data"])
    if history["data"].nunique() < 2:
        return
    st.subheader(t("Come sono cambiate le corse"))
    left, right = st.columns([1, 3])
    label = left.radio(t("Cosa"), list(RACES), format_func=t, label_visibility="collapsed")
    field = RACES[label]
    latest = history[history["data"] == history["data"].max()].sort_values(field, ascending=False)
    default = latest["squadra"].head(4).tolist()
    teams = right.multiselect(
        t("Squadre"), sorted(history["squadra"].unique()), default=default, max_selections=6
    )
    data = history[history["squadra"].isin(teams)]
    if data.empty:
        return
    percent = field != "punti_attesi"
    palette = app_style.PALETTE
    chart = (
        alt.Chart(data)
        .mark_line(strokeWidth=2, point=alt.OverlayMarkDef(size=40, filled=True))
        .encode(
            x=alt.X("data:T", title=None, axis=alt.Axis(format="%d/%m")),
            y=alt.Y(
                f"{field}:Q",
                title=t(label),
                axis=alt.Axis(format=".0%" if percent else ".0f"),
                scale=alt.Scale(zero=percent),
            ),
            color=alt.Color(
                "squadra:N",
                title=None,
                scale=alt.Scale(domain=teams, range=palette[: len(teams)]),
                legend=alt.Legend(orient="top"),
            ),
            tooltip=[
                alt.Tooltip("data:T", title=t("Giorno"), format="%d/%m/%Y"),
                alt.Tooltip("squadra:N", title=t("Squadra")),
                alt.Tooltip(f"{field}:Q", title=t(label), format=".1%" if percent else ".1f"),
            ],
        )
        .properties(height=300)
    )
    st.altair_chart(chart, width="stretch")
    st.caption(
        t(
            "Una simulazione al giorno con i risultati fino al giorno prima (le settimane prima "
            "del 14/12/2026 sono ricostruite con i risultati di allora)."
        )
    )


def next_round() -> pd.DataFrame:
    """The matches still to play of the round saved by the "Previsioni" workflow."""
    path = PREDICTIONS / "prossima_giornata.csv"
    if not path.exists():
        return pd.DataFrame()
    games = pd.read_csv(path)
    kickoff = pd.to_datetime(games["utc"], utc=True)
    return games[kickoff > pd.Timestamp.now(tz="UTC") - pd.Timedelta(hours=3)]


def show_next_round(titled: bool = True) -> None:
    """1X2 of the next matchday, as saved every morning by the "Previsioni" workflow."""
    games = next_round()
    if games.empty:
        return
    when = pd.to_datetime(games["utc"], utc=True).dt.tz_convert("Europe/Rome")
    title = t("Prossima giornata · {n}ª", n=int(games["giornata"].iloc[0]))
    (st.subheader if titled else app_style.heading)(title)
    show_matches(games, when.dt.strftime("%d/%m %H:%M"))
    st.caption(
        t(
            "Probabilità del modello della classifica, aggiornate ogni mattina con i risultati "
            "fino al giorno prima e con infortunati e squalificati: senza un titolare la squadra "
            "segna un po' meno e subisce un po' di più, con le stesse proporzioni che usano i "
            "bookmaker. Orari italiani."
        )
    )


def show_injuries(effect: pd.DataFrame, summary: pd.DataFrame, without: pd.DataFrame) -> None:
    hit = effect[effect["calo"] < -0.001].sort_values("calo")
    with st.expander(t("Effetto degli infortuni ({n} squadre)", n=len(hit))):
        if hit.empty:
            st.write(t("Nessun infortunio pesa sulle partite rimanenti."))
            return
        points = summary["exp_points"] - without["exp_points"]
        table = pd.DataFrame(
            {
                "Squadra": hit["club"],
                "Assenti": hit["assenti"],
                "Undici titolare": 100 * (np.exp(hit["calo"]) - 1),
                "Gol fatti": 100 * (hit["gol_fatti"] - 1),
                "Gol subiti": 100 * (hit["gol_subiti"] - 1),
                "Punti attesi": hit["club"].map(points),
            }
        )
        st.dataframe(
            tr_frame(table),
            hide_index=True,
            width="stretch",
            column_config=tr_config(
                {
                    "Assenti": st.column_config.TextColumn(width="large"),
                    "Undici titolare": st.column_config.NumberColumn(
                        format="%+.1f%%",
                        help=t("Valore medio dell'undici titolare da qui a fine stagione"),
                    ),
                    "Gol fatti": st.column_config.NumberColumn(format="%+.1f%%"),
                    "Gol subiti": st.column_config.NumberColumn(format="%+.1f%%"),
                    "Punti attesi": st.column_config.NumberColumn(
                        format="%+.2f", help=t("Rispetto alla stessa simulazione senza infortuni")
                    ),
                }
            ),
        )
        st.caption(
            t("Gli infortuni sono quelli della pagina Mercato, con le tue eventuali modifiche.")
        )


def page(file: str, title: str, icon: str, url: str) -> st.Page:
    return st.Page(str(Path(__file__).with_name(file)), title=t(title), icon=icon, url_path=url)


# Pages fully in English when the visitor picks EN (all of them now); a new page that is not
# translated yet says it is Italian only.
TRANSLATED = {
    "", "classifica", "previsioni", "marcatori", "pronostico", "quanto-ci-azzecca",
    "mercato-live", "mercato", "report", "simulatore", "sottovalutati", "giocatori",
    "sostituto", "confronto", "osservati", "fantacalcio", "fai-il-ds", "indovina",
    "squadra-a-budget",
}  # fmt: skip


SECTIONS = {
    "Campionato": (
        "Come finirà la stagione e come va il modello giornata per giornata.",
        [
            ("classifica.py", "Classifica", ":material/leaderboard:", "classifica"),
            ("previsioni.py", "Previsioni", ":material/fact_check:", "previsioni"),
            ("marcatori.py", "Marcatori", ":material/target:", "marcatori"),
            ("pronostico.py", "Pronostico partita", ":material/scoreboard:", "pronostico"),
            ("affidabilita.py", "Quanto ci azzecca", ":material/verified:", "quanto-ci-azzecca"),
        ],
    ),
    "Mercato": (
        "Le operazioni del giorno, dove ogni squadra ha bisogno di rinforzi e chi prendere.",
        [
            ("operazioni.py", "Mercato live", ":material/bolt:", "mercato-live"),
            ("mercato.py", "Fabbisogni e candidati", ":material/swap_horiz:", "mercato"),
            ("report.py", "Report squadra", ":material/summarize:", "report"),
            ("simulatore.py", "Simulatore", ":material/tune:", "simulatore"),
            ("sottovalutati.py", "Sottovalutati", ":material/savings:", "sottovalutati"),
        ],
    ),
    "Giocatori": (
        "Schede, sostituti, confronti e la tua lista di osservati.",
        [
            ("giocatore.py", "Cerca un giocatore", ":material/person_search:", "giocatori"),
            ("sostituto.py", "Trova il sostituto", ":material/find_replace:", "sostituto"),
            ("confronto.py", "Confronto", ":material/compare_arrows:", "confronto"),
            ("osservati.py", "Osservati", ":material/visibility:", "osservati"),
        ],
    ),
    "Giochi": (
        "Fantacalcio e sfide con i dati veri della Serie A.",
        [
            ("fanta.py", "Fantacalcio", ":material/sports_soccer:", "fantacalcio"),
            ("gioco_ds.py", "Fai il DS", ":material/work:", "fai-il-ds"),
            ("gioco_indovina.py", "Indovina il giocatore", ":material/quiz:", "indovina"),
            ("gioco_xi.py", "Squadra a budget", ":material/payments:", "squadra-a-budget"),
        ],
    ),
}


def latest_table() -> pd.DataFrame:
    """The last daily snapshot of the simulated table, by club."""
    path = PREDICTIONS / "classifica_prevista.csv"
    if not path.exists():
        return pd.DataFrame()
    history = pd.read_csv(path)
    return history[history["data"] == history["data"].max()].set_index("squadra")


def home(pages: dict[str, list[st.Page]]) -> None:
    app_style.inject()
    now = latest_table()
    chips, shirt = [], {}
    info = sorted(MARKET.glob("info_*.json"))
    if info:
        data = json.loads(info[-1].read_text())
        if data.get("risultati_al"):
            chips.append(
                t("Risultati al {data}", data=f"{pd.Timestamp(data['risultati_al']):%d/%m/%Y}")
            )
            chips.append(t("Dati aggiornati dopo ogni giornata"))
    if len(now):
        first = now["p_scudetto"].idxmax()
        shirt = {
            "club": first,
            "number": f"{now.loc[first, 'punti_attesi']:.0f}",
            "note": t("{team}: favorita, con i punti attesi", team=first),
        }
    app_style.hero(
        t("Il mercato della Serie A, con i numeri"),
        t(
            "Classifica simulata, fabbisogni di ogni squadra, candidati e giochi: tutto da dati "
            "pubblici e modelli verificati sul passato. Scegli da dove partire."
        ),
        kicker="Serie A",
        chips=chips,
        wear=False,
        **shirt,
    )
    if len(now):
        second = now["p_scudetto"].drop(first).idxmax()
        race = (now["p_champions"] - 0.5).abs().idxmin()
        danger = now["p_retrocessione"].idxmax()
        app_style.cards(
            [
                (
                    t("Favorita per lo scudetto"),
                    f"{first} · {now.loc[first, 'p_scudetto']:.0%}",
                    t("poi {team} al {p}", team=second, p=f"{now.loc[second, 'p_scudetto']:.0%}"),
                    "bene",
                ),
                (
                    t("In bilico per la Champions"),
                    f"{race} · {now.loc[race, 'p_champions']:.0%}",
                    t("probabilità di chiudere tra le prime quattro"),
                    "neutro",
                ),
                (
                    t("Più a rischio"),
                    f"{danger} · {now.loc[danger, 'p_retrocessione']:.0%}",
                    t("probabilità di retrocedere"),
                    "male",
                ),
            ]
        )
    for col, name in zip(st.columns(len(SECTIONS), gap="small"), SECTIONS, strict=True):
        box = col.container(key=f"xm_sec_{name.lower()}")
        box.subheader(t(name), anchor=False)
        box.caption(t(SECTIONS[name][0]))
        for p in pages[name]:
            box.page_link(p, label=p.title)
    show_next_round(titled=False)


def main() -> None:
    st.set_page_config(page_title="xMercato", page_icon=app_style.ICON, layout="wide")
    st.logo(app_style.LOGO, size="large")
    i18n.switch()
    pages = {name: [page(*spec) for spec in specs] for name, (_, specs) in SECTIONS.items()}
    start = st.Page(lambda: home(pages), title=t("Inizio"), icon=":material/home:", default=True)
    current = st.navigation({"": [start], **{t(k): v for k, v in pages.items()}}, position="top")
    here = {p.url_path: name for name, group in pages.items() for p in group}
    app_style.set_section(here.get(current.url_path, "Campionato"))
    if current.url_path not in TRANSLATED:
        i18n.italian_only()
    current.run()


if __name__ == "__main__":
    main()
