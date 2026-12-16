import numpy as np
import pandas as pd
import pytest

from xmercato.games import fanta

SQUAD = pd.DataFrame(
    {
        "club": ["A", "A", "A", "A", "B", "B"],
        "giocatore": ["Portiere", "Riserva", "Bomber", "Mediano", "Portiere B", "Punta B"],
        "slot": ["POR", "POR", "ATT", "CC", "POR", "ATT"],
        "tm_id": [1, 2, 3, 4, 5, None],
        "valore": [10.0, 1.0, 50.0, 8.0, 5.0, 3.0],
    }
)
PLAYERS = pd.DataFrame(
    {
        "tm_id": [1, 2, 3, 4, 5],
        "quota_titolare": [0.9, 0.1, 0.8, 0.6, 0.95],
        "ga90_previsti": [0.0, 0.0, 0.8, 0.2, 0.0],
        "gol90_a": [0.0, 0.0, 0.6, 0.05, 0.0],
        "assist90_a": [0.0, 0.0, 0.2, 0.15, 0.0],
    }
)


def test_table_roles_rates_and_keepers():
    t = fanta.players_table(PLAYERS, SQUAD).set_index("giocatore")
    assert t.loc["Bomber", "ruolo_fanta"] == "A" and t.loc["Mediano", "ruolo_fanta"] == "C"
    assert t.loc["Bomber", "gol"] == pytest.approx(0.8 * 0.9 * 0.75)
    assert t.loc["Riserva", "p_titolare"] == pytest.approx(0.02)  # second keeper
    assert t.loc["Punta B", "tm_id"] < 0  # no Transfermarkt id: a stable stand-in
    assert t.loc["Punta B", "p_titolare"] == fanta.NEW_PLAYER_START


def test_this_season_form_moves_rates_and_playing_time():
    form = pd.DataFrame(
        {"club": ["A"], "giocatore": ["Bomber"], "partite": [15], "gol_assist": [15]}
    )
    t = fanta.players_table(PLAYERS, SQUAD, form, pd.Series({"A": 15})).set_index("giocatore")
    plain = fanta.players_table(PLAYERS, SQUAD).set_index("giocatore")
    assert t.loc["Bomber", "gol"] > plain.loc["Bomber", "gol"]
    assert t.loc["Bomber", "p_titolare"] > plain.loc["Bomber", "p_titolare"]


def test_match_points_follow_the_match_and_injuries():
    t = fanta.players_table(PLAYERS, SQUAD)
    games = pd.DataFrame({"home": ["A"], "away": ["B"], "gol_casa": [2.6], "gol_trasferta": [0.6]})
    usual = pd.Series({"A": 1.3, "B": 1.3})
    pts = fanta.match_points(t, games, usual).set_index("giocatore")
    assert pts.loc["Bomber", "avversario"] == "B (c)"
    assert pts.loc["Bomber", "bonus"] > 2 * 3 * t.set_index("giocatore").loc["Bomber", "gol"] - 0.01
    assert pts.loc["Portiere", "bonus"] > pts.loc["Portiere B", "bonus"]
    hurt = fanta.match_points(t, games, usual, {("A", "Bomber")}).set_index("giocatore")
    assert hurt.loc["Bomber", "atteso"] == 0 and hurt.loc["Bomber", "indisponibile"]


def test_best_eleven_picks_a_module():
    rows = []
    for role, n in [("P", 2), ("D", 6), ("C", 6), ("A", 4)]:
        for k in range(n):
            rows.append({"tm_id": len(rows) + 1, "giocatore": f"{role}{k}", "club": "A",
                         "ruolo_fanta": role, "atteso": 10 - k})  # fmt: skip
    points = pd.DataFrame(rows)
    module, eleven = fanta.best_eleven(points, points["tm_id"].tolist())
    assert module in fanta.MODULES and len(eleven) == 11
    assert (eleven["ruolo_fanta"] == "P").sum() == 1


def test_auction_prices_add_up_and_favour_scorers():
    t = fanta.players_table(PLAYERS, SQUAD)
    prices = fanta.auction(t, pd.Series({"A": 20, "B": 20}), pd.Series({"A": 1.0, "B": 1.5}), 2)
    by = prices.set_index("giocatore")
    assert (prices["crediti"] >= 1).all()
    assert by.loc["Bomber", "crediti"] > by.loc["Punta B", "crediti"]
    assert by.loc["Portiere", "crediti"] >= by.loc["Portiere B", "crediti"]


def _points(games=None, out=frozenset()):
    t = fanta.players_table(PLAYERS, SQUAD)
    if games is None:
        games = pd.DataFrame(
            {"home": ["A"], "away": ["B"], "gol_casa": [2.6], "gol_trasferta": [0.6]}
        )
    usual = pd.Series({"A": 1.3, "B": 1.3})
    return fanta.match_points(t, games, usual, out, usual_conceded=usual)


def test_scorer_chances_follow_goals_and_playing_time():
    s = fanta.scorers(_points()).set_index("giocatore")
    assert "Portiere" not in s.index
    bomber = s.loc["Bomber"]
    assert bomber["p_gol"] == pytest.approx(0.8 * (1 - np.exp(-bomber["gol_partita"])))
    assert bomber["p_gol"] > s.loc["Mediano", "p_gol"]
    assert bomber["p_gol_assist"] >= max(bomber["p_gol"], bomber["p_assist"])
    hurt = fanta.scorers(_points(out={("A", "Bomber")})).set_index("giocatore")
    assert hurt.loc["Bomber", "p_gol"] == 0


def test_usual_points_ignore_the_match():
    easy = _points().set_index("giocatore")
    hard = _points(
        pd.DataFrame({"home": ["A"], "away": ["B"], "gol_casa": [0.5], "gol_trasferta": [2.5]})
    ).set_index("giocatore")
    assert easy.loc["Bomber", "solito"] == pytest.approx(hard.loc["Bomber", "solito"])
    assert easy.loc["Bomber", "atteso"] > easy.loc["Bomber", "solito"]
    assert hard.loc["Bomber", "atteso"] < hard.loc["Bomber", "solito"]


def test_tips_split_field_surprise_and_avoid():
    rows = []
    for k in range(8):
        rows.append({"giocatore": f"A{k}", "club": "X", "ruolo_fanta": "A",
                     "solito": 10 - k, "atteso": 10 - k, "indisponibile": False})  # fmt: skip
    rows[0]["atteso"], rows[0]["indisponibile"] = 0.0, True  # the star is out
    rows[7]["atteso"] = 9.5  # the last one has an easy match
    tips = fanta.tips(pd.DataFrame(rows), n=2).set_index("giocatore")
    assert tips.loc["A0", "consiglio"] == "evita"
    assert tips.loc["A7", "consiglio"] in {"schiera", "sorpresa"}
    assert set(tips["consiglio"]) <= set(fanta.TIPS)
    assert "A0" not in tips[tips["consiglio"] == "schiera"].index
