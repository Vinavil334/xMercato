import pytest

from xmercato.models import match_odds, poisson


def test_odds_add_up_and_match_the_model():
    o = match_odds.odds(1.8, 0.9, rho=-0.1)
    assert o.p_home + o.p_draw + o.p_away == pytest.approx(1)
    p = poisson.outcome_probabilities([1.8], [0.9], rho=-0.1)[0]
    assert o.p_home == pytest.approx(p[0], abs=1e-3)
    assert o.p_home > o.p_away
    assert o.scores["probabilita"].sum() == pytest.approx(1)


def test_more_goals_mean_more_overs_and_both_scoring():
    low, high = match_odds.odds(0.8, 0.7), match_odds.odds(2.2, 1.8)
    assert high.over_25 > low.over_25
    assert high.both_score > low.both_score
    top = match_odds.most_likely(low, 3)
    assert len(top) == 3 and top["probabilita"].is_monotonic_decreasing
    assert (top.iloc[0]["casa"], top.iloc[0]["trasferta"]) in {(0, 0), (1, 0), (1, 1)}
