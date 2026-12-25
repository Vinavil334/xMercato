"""What the pages read: the files written by the workflows, and this season's results.

Every reader is cached; the cache is dropped when a workflow commits new files, because the
deployed app picks them up without restarting.
"""

from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path

import pandas as pd
import streamlit as st

from xmercato.games import fanta_inputs
from xmercato.i18n import t
from xmercato.ingest import football_data
from xmercato.models import forecast, lineups, poisson
from xmercato.recommend import availability, careers, undervalued
from xmercato.recommend.market import NeedParts
from xmercato.sim import season
from xmercato.site import ui

ROOT = Path(__file__).resolve().parents[3]
MARKET, PREDICTIONS = ROOT / "mercato", ROOT / "previsioni"
FOLDERS = ("mercato", "previsioni", "rose", "difesa")
MODEL = "quote"  # goals and past odds of this season and the two before
SAMPLE_START = 2025  # the season bundled with the app
SEED, N_SIMS = 2026, 10_000
_seen_version: list[float] = []


def data_version(root: Path | None = None) -> float:
    """Latest modification time of the data files the site reads."""
    root = root or ROOT
    times = [
        p.stat().st_mtime
        for folder in FOLDERS
        if (root / folder).is_dir()
        for p in (root / folder).iterdir()
        if p.is_file()
    ]
    return max(times, default=0.0)


def refresh_on_new_data() -> bool:
    """Clear the cache when the data files changed since the last run. True if cleared."""
    version = data_version()
    if _seen_version and _seen_version[0] == version:
        return False
    cleared = bool(_seen_version)
    if cleared:
        st.cache_data.clear()
    _seen_version[:] = [version]
    return cleared


# -------------------------------------------------------------------------------- season


def season_start(today: date | None = None) -> int:
    """Seasons start in August: before that, the current one began last year."""
    today = today or date.today()
    return today.year if today.month >= 8 else today.year - 1


@st.cache_data(ttl=3600, show_spinner=False)
def _download(start: int, code: str) -> pd.DataFrame:
    return football_data.load_matches(football_data.league_url(code, start))


@st.cache_data(ttl=300, show_spinner=False)
def _season(start: int, code: str) -> pd.DataFrame | None:
    """A season's results, or None if they cannot be had: asked again after five minutes."""
    try:
        return _download(start, code)
    except Exception:  # noqa: BLE001 (network down, or the file changed)
        return None


@st.cache_data
def checked_results() -> pd.DataFrame:
    """This season's Serie A matches as saved with the predictions: a few may be missing."""
    path = PREDICTIONS / "verifica.csv"
    if not path.exists():
        return pd.DataFrame(columns=["date", "home", "away", "home_goals", "away_goals"])
    games = pd.read_csv(path)
    when = pd.to_datetime(games["utc"], utc=True).dt.tz_convert(None).dt.normalize()
    goals = games[["home_goals", "away_goals"]].astype(int)
    return (
        games[["home", "away"]]
        .join(goals)
        .assign(date=when)[["date", "home", "away", "home_goals", "away_goals"]]
    )


def results(code: str = "I1") -> tuple[pd.DataFrame, bool]:
    """This season's results and whether they are the full, fresh ones.

    If the source does not answer, Serie A falls back to the matches saved with the
    predictions; other leagues come back empty.
    """
    found = _season(season_start(), code)
    if found is not None and len(found):
        return found, True
    return (checked_results() if code == "I1" else pd.DataFrame()), False


def previous(code: str = "I1") -> tuple[tuple[int, pd.DataFrame], ...]:
    """The seasons before this one: two, or what can be had if the download fails."""
    start = season_start()
    years = range(start - forecast.CONFIGS[MODEL].history_seasons, start)
    past = tuple((y, _season(y, code)) for y in years)
    if all(games is not None for _, games in past):
        return past
    if code == "I1" and start - 1 == SAMPLE_START:  # the season bundled with the app
        return ((SAMPLE_START, football_data.load_results(football_data.SAMPLE_SEASON)),)
    return ()


@st.cache_data(show_spinner=False)
def strengths(code: str, played: pd.DataFrame, past: tuple) -> poisson.TeamStrengths:
    start = season_start()
    teams = tuple(sorted(set(played["home"]) | set(played["away"])))
    config = forecast.CONFIGS[MODEL if past else "base"]
    as_of = played["date"].max() + pd.Timedelta(days=1)
    return forecast.fit_as_of(
        forecast.stack({**dict(past), start: played}), start, as_of, config, teams
    )


@st.cache_data(show_spinner=False)
def injury_factors(start: str) -> tuple[tuple[str, float, float], ...]:
    """(club, goals for, goals against) of the rest of the season without the injured."""
    tag = market_tag()
    absences = absent(tag) if tag else None
    if absences is None:
        return ()
    parts = NeedParts.load(MARKET, tag)
    effect = lineups.absence_effect(
        parts.squad, parts.usage, absences, pd.Timestamp(start), lineups.season_end(season_start())
    )
    return tuple((r.club, float(r.gol_fatti), float(r.gol_subiti)) for r in effect.itertuples())


@st.cache_data(show_spinner=False)
def simulate(
    code: str,
    played: pd.DataFrame,
    past: tuple,
    injuries: tuple[tuple[str, float, float], ...] = (),
    fixed: tuple[tuple[str, str, int, int], ...] = (),
) -> pd.DataFrame:
    """The rest of the season played ``N_SIMS`` times; ``fixed`` results are the visitor's."""
    model = strengths(code, played, past)
    known = set(model.teams)
    model = model.scaled(
        goals_for={c: f for c, f, _ in injuries if c in known},
        goals_against={c: g for c, _, g in injuries if c in known},
    )
    pins = pd.DataFrame(list(fixed), columns=["home", "away", "home_goals", "away_goals"])
    return season.simulate(model, played, n_sims=N_SIMS, seed=SEED, fixed=pins)


@st.cache_data
def snapshots() -> pd.DataFrame:
    """The simulated Serie A table of every day of the season."""
    path = PREDICTIONS / "classifica_prevista.csv"
    return pd.read_csv(path, parse_dates=["data"]) if path.exists() else pd.DataFrame()


def today_table() -> pd.DataFrame:
    """How the league ends as of now, by club, best first: the same simulation the league page
    shows or, if the results cannot be downloaded, the last one saved."""
    played, fresh = results()
    if fresh:
        injuries = injury_factors(str(pd.Timestamp.today().date()))
        now = simulate("I1", played, previous(), injuries)
        relegated = football_data.LEAGUES["serie-a"][2]
        places = now[[f"pos_{k}" for k in range(1, len(now) + 1)]]
        return pd.DataFrame(
            {
                "data": played["date"].max(),
                "punti_attesi": now["exp_points"],
                "p_scudetto": places.iloc[:, 0],
                "p_champions": places.iloc[:, :4].sum(axis=1),
                "p_retrocessione": places.iloc[:, -relegated:].sum(axis=1),
            }
        ).sort_values("punti_attesi", ascending=False)
    history = snapshots()
    if history.empty:
        return history
    last = history[history["data"] == history["data"].max()]
    return last.sort_values("punti_attesi", ascending=False).set_index("squadra")


def race() -> pd.DataFrame:
    """The simulated table day by day, ending with today's."""
    history = snapshots()
    now = today_table()
    if history.empty or not set(now.index) <= set(history["squadra"]):
        return history
    last = history["data"].max()
    today = now.rename_axis("squadra").reset_index().assign(data=last)
    return pd.concat([history[history["data"] < last], today], ignore_index=True)


def verified() -> pd.DataFrame:
    path = PREDICTIONS / "verifica.csv"
    if not path.exists():
        return pd.DataFrame()
    return pd.read_csv(path, dtype={"esito": str, "previsto": str}).sort_values("utc")


# -------------------------------------------------------------------------------- market


def market_tag() -> str | None:
    return careers.latest_tag(MARKET)


@st.cache_data
def info(tag: str) -> dict:
    path = MARKET / f"info_{tag}.json"
    return json.loads(path.read_text()) if path.exists() else {}


@st.cache_data
def read(name: str, tag: str) -> pd.DataFrame:
    """A table of the market folder; empty if it is not there."""
    path = MARKET / f"{name}_{tag}.csv"
    return pd.read_csv(path) if path.exists() else pd.DataFrame()


@st.cache_data
def absent(tag: str) -> pd.DataFrame | None:
    path = info(tag).get("indisponibili")
    return availability.read(ROOT / path) if path and (ROOT / path).exists() else None


@st.cache_data
def players(tag: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Everyone in a Serie A squad or among the candidates, and their seasons."""
    everyone, record = careers.app_players(MARKET, tag)
    everyone = everyone.drop_duplicates("tm_id").sort_values("giocatore", ignore_index=True)
    return everyone, record


@st.cache_data
def bargains(tag: str, today: str) -> pd.DataFrame:
    return undervalued.fair_values(careers.app_players(MARKET, tag)[0], pd.Timestamp(today))[0]


@st.cache_data(ttl=3600, show_spinner=False)
def week(tag: str) -> fanta_inputs.Week:
    return fanta_inputs.week(ROOT, tag)


def still_out(tag: str, club: str | None = None) -> pd.DataFrame:
    """Injured or suspended today, with the return as the bulletin puts it."""
    rows = absent(tag)
    if rows is None:
        return pd.DataFrame(columns=availability.COLUMNS)
    today = pd.Timestamp.today().normalize()
    rows = rows[rows["rientro_stimato"].isna() | (rows["rientro_stimato"] > today)]
    return rows[rows["club"] == club] if club else rows


def candidates(tag: str, club: str | None = None) -> pd.DataFrame:
    """Who could join, club by club, without who is out beyond today."""
    rows = read("candidati", tag)
    rows = rows[rows["club"] == club] if club else rows
    rows = rows.sort_values(["club", "slot", "rango"])
    return rows[~rows["giocatore"].isin(still_out(tag)["giocatore"])]


def first_needs(tag: str) -> list[tuple[str, str, str]]:
    """For every club, the role it lacks most and the likeliest name for it."""
    needs = read("fabbisogni", tag).sort_values("rango").drop_duplicates("club")
    names = candidates(tag).drop_duplicates(["club", "slot"]).set_index(["club", "slot"])
    who = names["giocatore"].to_dict()
    return [
        (r.club, ui.slot(r.slot), who.get((r.club, r.slot), ""))
        for r in needs.sort_values("club").itertuples()
    ]


def why(need: pd.Series) -> str:
    """One or two plain sentences on why a club needs a player in a position."""
    out = []
    if need["mancano"] > 0:
        out.append(
            t(
                "In rosa ce n'è {n}, ne servono {m}.",
                n=int(need["giocatori"]),
                m=int(need["servono"]),
            )
            if need["giocatori"]
            else t("In rosa non c'è nessuno per questo ruolo.")
        )
    hurt = str(need["nota_assenze"]) if pd.notna(need["nota_assenze"]) else ""
    if hurt:
        names = ", ".join(re.findall(r"(?:^|\), )([^()]+?) \(", hurt)) or hurt.split(" (")[0]
        out.append(t("Fuori a lungo: {nomi}.", nomi=names))
    if "titolari valgono" in str(need["motivo"]):
        out.append(
            t(
                "Chi gioca lì vale in media {a}, il livello della squadra è {b}.",
                a=ui.money(need["valore_titolari"]),
                b=ui.money(need["valore_riferimento"]),
            )
        )
    if need["in_scadenza"] > 0:
        out.append(t("Un titolare è in scadenza o in prestito fino a giugno."))
    if need["anziani"] > 0:
        out.append(t("Un titolare ha almeno 31 anni."))
    form = str(need["nota_forma"]) if pd.notna(need["nota_forma"]) else ""
    team = re.search(r"(\d+) gol (subiti )?in (\d+) partite, attesi (\d+)", form)
    if team:
        values = {"n": team[1], "g": team[3], "m": team[4]}
        out.append(
            t("La squadra ha subito {n} gol in {g} partite: ne erano attesi {m}.", **values)
            if team[2]
            else t("La squadra ha segnato {n} gol in {g} partite: ne erano attesi {m}.", **values)
        )
    return " ".join(out[:2]) or t("Ruolo coperto, senza urgenze.")
