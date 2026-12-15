import numpy as np
import pandas as pd

from xmercato.games import ds
from xmercato.models import poisson

TEAMS = ("A", "B", "C", "D")


def strengths():
    return poisson.TeamStrengths(
        teams=TEAMS,
        attack=np.array([0.3, 0.1, -0.1, -0.3]),
        defence=np.array([0.2, 0.0, 0.0, -0.2]),
        mu=0.2,
        home_adv=0.25,
    )


def test_budget_and_balance():
    assert ds.budget(10) == ds.MIN_BUDGET
    assert ds.budget(500) == 100
    left = ds.balance(100, pd.Series([20.0]), pd.Series([50.0, np.nan]))
    assert left == round(100 + 0.9 * 20 - 1.15 * 50, 1)


def test_same_season_with_and_without_moves():
    out = ds.play(strengths(), {"D": (1.5, 0.7)}, seed=42, n_sims=500)
    assert sorted(out.yours["posizione"]) == [1, 2, 3, 4]
    # Only D got better: with the same random numbers its points cannot go down.
    assert out.yours.at["D", "punti"] >= out.without.at["D", "punti"]
    assert ds.expected_position(out.odds_after, "D") < ds.expected_position(out.odds_before, "D")
    # No moves: the two seasons are the same season.
    same = ds.play(strengths(), {}, seed=42, n_sims=100)
    assert same.yours.equals(same.without)


def test_targets_and_verdicts():
    assert ds.targets(6.4, 20) == (7, 3)
    assert ds.targets(1.2, 20) == (2, 1)
    assert ds.verdict(3, 7, 3)[0] == "Stagione da sogno"
    assert ds.verdict(7, 7, 3)[0] == "Obiettivo raggiunto"
    assert ds.verdict(9, 7, 3)[0] == "Stagione deludente"
    assert ds.verdict(15, 7, 3)[0] == "Esonerato"


def test_guess_round_and_clues():
    from xmercato.games import guess

    players = pd.DataFrame(
        {
            "tm_id": range(1, 8),
            "giocatore": list("ABCDEFG"),
            "club": ["Roma"] * 7,
            "campionato": ["Serie A"] * 6 + ["Liga"],
            "slot": ["ATT"] * 5 + ["DC", "ATT"],
            "eta": [25] * 7,
            "valore": [20, 30, 40, 50, 60, 70, 80],
            "quota_minuti": [0.8] * 7,
        }
    )
    pool = guess.pool(players)
    assert 7 not in set(pool["tm_id"])
    for seed in range(20):
        rnd = guess.new_round(pool, seed)
        assert rnd.answer in rnd.options and len(set(rnd.options)) == guess.OPTIONS
    assert guess.new_round(pool, 5) == guess.new_round(pool, 5)  # the daily player is stable
    career = pd.DataFrame(
        {"stagione": [2023, 2024, 2025], "club": ["Ajax", "Ajax / Roma", "Roma"],
         "partite": [30, 30, 33], "gol": [5, 6, 7], "assist": [1, 2, 3],
         "quota_minuti": [0.7, 0.8, 0.9]}
    )  # fmt: skip
    found = guess.clues(pool.iloc[0], career)
    assert found[1][1].startswith("33 partite") and "Ajax" in found[-1][1]
    assert "Roma" not in found[-1][1]
    assert [guess.score(k) for k in (1, 2, 3, 4, 5)] == [5, 3, 2, 1, 1]


def test_budget_xi_line_and_new_team():
    from xmercato.games import budget_xi

    s = strengths()
    values = pd.Series({"A": 400.0, "B": 200.0, "C": 100.0, "D": 50.0})
    line = budget_xi.fit_line(s, values)
    assert line.b > 0 and line.d > 0  # worth more, stronger
    out = budget_xi.weakest(s, n_sims=200)
    assert out == "D"
    rich = budget_xi.play(budget_xi.with_team(s, line, 800.0, out), n_sims=300)
    poor = budget_xi.play(budget_xi.with_team(s, line, 20.0, out), n_sims=300)
    assert budget_xi.NAME in rich.index
    assert rich.loc[budget_xi.NAME, "exp_points"] > poor.loc[budget_xi.NAME, "exp_points"]
    assert sum(budget_xi.FORMATION.values()) == 11
    full = {s: [1] * n for s, n in budget_xi.FORMATION.items()}
    assert budget_xi.complete(full)
    full["ATT"] = [None]
    assert not budget_xi.complete(full)
