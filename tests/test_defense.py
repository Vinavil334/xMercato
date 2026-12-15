import json

import numpy as np
import pandas as pd
import pytest

from xmercato.ingest import api_football
from xmercato.recommend import careers, defense


def page(league, n, total, players):
    return {
        "paging": {"current": n, "total": total},
        "errors": [],
        "response": [
            {
                "player": {
                    "id": pid, "name": name, "firstname": first, "lastname": last,
                    "birth": {"date": born}, "nationality": "Italy",
                },
                "statistics": [
                    {
                        "team": {"name": "Club"}, "league": {"id": league},
                        "games": {"appearences": 20, "minutes": minutes},
                        "tackles": {"total": 30, "blocks": 5, "interceptions": 15},
                        "duels": {"total": 100, "won": 60},
                        "passes": {"total": 900, "key": 10},
                        "dribbles": {"success": 4}, "fouls": {"drawn": 12},
                    },
                    {"team": {"name": "Cup"}, "league": {"id": 999}, "games": {"minutes": 90}},
                ],
            }
            for pid, name, first, last, born, minutes in players
        ],
    }  # fmt: skip


def test_parse_keeps_only_the_league():
    rows = api_football.parse_players(
        page(135, 1, 1, [(7, "A. Bastoni", "Alessandro", "Bastoni", "1999-04-13", 1800)]), 135
    )
    assert len(rows) == 1
    assert rows.iloc[0]["lega"] == "Serie A" and rows.iloc[0]["intercetti"] == 15


def test_download_resumes_where_it_stopped(tmp_path, monkeypatch):
    monkeypatch.setattr(api_football, "LEAGUES", {135: "Serie A", 39: "Premier League"})
    calls = []

    def fake(path, params, key):
        calls.append((params["league"], params["page"]))
        return page(params["league"], params["page"], 2, [(params["page"] + params["league"],
                    "X", "X", "X", "2000-01-01", 900)])  # fmt: skip

    out = tmp_path / "d.csv"
    state = api_football.download(2025, out, "k", budget=3, get=fake, pause=0)
    assert calls == [(135, 1), (135, 2), (39, 1)] and not state["_completo"]
    state = api_football.download(2025, out, "k", budget=3, get=fake, pause=0)
    assert calls[-1] == (39, 2) and state["_completo"] and state["_richieste"] == 1
    assert len(pd.read_csv(out)) == 4
    assert json.loads(api_football.progress_path(out).read_text())["39"]["pagina"] == 2


def test_daily_limit_stops_without_losing_pages(tmp_path, monkeypatch):
    monkeypatch.setattr(api_football, "LEAGUES", {135: "Serie A"})

    def fake(path, params, key):
        if params["page"] == 2:
            raise api_football.LimitReached("requests limit for the day")
        return page(135, 1, 3, [(1, "X", "X", "X", "2000-01-01", 900)])

    out = tmp_path / "d.csv"
    state = api_football.download(2025, out, "k", get=fake, pause=0)
    assert state["135"] == {"pagina": 1, "pagine": 3} and len(pd.read_csv(out)) == 1


def stats():
    rows = []
    for pid, name, first, last, born, minutes in [
        (1, "A. Bastoni", "Alessandro", "Bastoni", "1999-04-13", 1800),
        (2, "Pedri", "Pedro", "González López", "2002-11-25", 2700),
        (3, "N. Nobody", "Nico", "Nobody", "2001-01-01", 2000),
        (4, "S. Short", "Sam", "Short", "2003-03-03", 200),
    ]:
        rows.append(api_football.parse_players(page(135, 1, 1, [(pid, name, first, last, born,
                                                                  minutes)]), 135))  # fmt: skip
    return pd.concat(rows, ignore_index=True)


def test_match_by_birth_and_name():
    tm = pd.DataFrame(
        {
            "player_id": [10, 20, 30, 40],
            "name": ["Alessandro Bastoni", "Pedri", "Someone Else", "Sam Short"],
            "last_name": ["Bastoni", "", "Else", "Short"],
            "date_of_birth": ["1999-04-13", "2002-11-25 00:00:00", "2001-01-01", "2003-03-03"],
        }
    )
    table, check = defense.for_app(stats(), tm)
    table = table.set_index("tm_id")
    assert check == {"giocatori": 4, "abbinati": 3}
    assert set(table.index) == {10, 20, 40}  # Nobody is not Someone Else
    assert table.at[10, "recuperi90"] == pytest.approx(45 * 90 / 1800)
    assert table.at[10, "duelli_vinti_pct"] == pytest.approx(60)
    assert np.isnan(table.at[40, "recuperi90"])  # too few minutes


def test_radar_shows_defence_only_when_there(tmp_path):
    players = pd.DataFrame(
        {"tm_id": [1, 2], "slot": ["DC", "DC"], "eta": [25, 30], "valore": [10, 20],
         "quota_minuti": [0.5, 0.9], "quota_titolare": [0.4, 0.9], "gol90": [0.0, 0.1],
         "assist90": [0.1, 0.0]}
    )  # fmt: skip
    axes = set(careers.percentiles(players, [1], "DC")["asse"])
    assert "Duelli vinti %" not in axes
    players["recuperi90"] = [3.0, 2.0]
    players["duelli_vinti_pct"] = [55.0, 60.0]
    long = careers.percentiles(players, [1], "DC").set_index("asse")
    assert long.at["Contrasti+intercetti/90", "percentile"] == 75
