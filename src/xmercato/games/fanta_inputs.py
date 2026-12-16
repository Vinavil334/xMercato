"""The files behind the fantacalcio and scorers pages: squads, form, next matchday, injuries."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from xmercato.games import fanta
from xmercato.models import squad_prior
from xmercato.recommend import availability, careers


@dataclass
class Week:
    table: pd.DataFrame  # fanta.players_table
    teams: pd.DataFrame | None  # forma_squadre, by club
    games: pd.DataFrame  # next matchday, club names as in the squads
    points: pd.DataFrame | None  # fanta.match_points, None with no match in the calendar


def load(root: Path, tag: str) -> tuple[pd.DataFrame, pd.DataFrame | None, dict]:
    folder = root / "mercato"
    players, _ = careers.app_players(folder, tag)
    squad = pd.read_csv(folder / f"rosa_{tag}.csv")
    form_path = folder / f"forma_attaccanti_{tag}.csv"
    form = pd.read_csv(form_path) if form_path.exists() else None
    teams_path = folder / f"forma_squadre_{tag}.csv"
    teams = pd.read_csv(teams_path).set_index("club") if teams_path.exists() else None
    games = teams["partite"] if teams is not None else None
    table = fanta.players_table(players, squad, form, games)
    info_path = folder / f"info_{tag}.json"
    info = json.loads(info_path.read_text()) if info_path.exists() else {}
    return table, teams, info


def next_round(root: Path, clubs: set[str], now: pd.Timestamp | None = None) -> pd.DataFrame:
    """The published next-matchday predictions still to kick off (or just started)."""
    path = root / "previsioni" / "prossima_giornata.csv"
    if not path.exists():
        return pd.DataFrame()
    games = pd.read_csv(path)
    now = pd.Timestamp.now(tz="UTC") if now is None else now
    kickoff = pd.to_datetime(games["utc"], utc=True)
    games = games[kickoff > now - pd.Timedelta(hours=3)]
    names = squad_prior.map_some(set(games["home"]) | set(games["away"]), clubs)
    games = games.assign(home=games["home"].map(names), away=games["away"].map(names))
    return games.dropna(subset=["home", "away"]).reset_index(drop=True)


def out_today(root: Path, info: dict, games: pd.DataFrame) -> set[tuple[str, str]]:
    """(club, player) injured or suspended on the first day of the matchday."""
    path = info.get("indisponibili")
    if not path or not (root / path).exists() or games.empty:
        return set()
    absences = availability.read(root / path)
    day = pd.to_datetime(games["utc"], utc=True).min().tz_convert(None).normalize()
    until = absences["rientro_stimato"].fillna(absences["aggiornato"] + pd.Timedelta(days=28))
    still = absences[until > day]
    return set(zip(still["club"], still["giocatore"], strict=True))


def week(root: Path, tag: str, now: pd.Timestamp | None = None) -> Week:
    table, teams, info = load(root, tag)
    games = next_round(root, set(table["club"]), now)
    if teams is not None:
        usual = teams["gol_fatti"] / teams["partite"]
        conceded = teams["gol_subiti"] / teams["partite"]
    else:
        usual = conceded = pd.Series(dtype=float)
    points = None
    if len(games):
        absent = out_today(root, info, games)
        points = fanta.match_points(table, games, usual, absent, usual_conceded=conceded)
    return Week(table, teams, games, points)
