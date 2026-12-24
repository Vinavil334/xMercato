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
