import numpy as np
import pandas as pd
import pytest

from xmercato.models import poisson
from xmercato.recommend import points
from xmercato.sim import season

TEAMS = ("A", "B", "C", "D")


@pytest.fixture
def strengths():
    return poisson.TeamStrengths(
        teams=TEAMS,
        attack=np.array([0.3, 0.1, -0.1, -0.3]),
        defence=np.array([0.2, 0.0, 0.0, -0.2]),
        mu=0.2,
        home_adv=0.25,
    )


@pytest.fixture
def fixtures():
    return season.remaining_fixtures(pd.DataFrame(columns=["home", "away"]), list(TEAMS))


def test_expected_points_add_up(strengths, fixtures):
    pts = points.expected_points(strengths, fixtures)
    # every match hands out 3 points, or 2 if drawn
    assert 2 * len(fixtures) <= pts.sum() <= 3 * len(fixtures)
    assert pts.idxmax() == "A" and pts.idxmin() == "D"


def test_a_better_eleven_is_worth_points(strengths, fixtures):
    slope = points.slopes(strengths, fixtures)
    assert (slope > 0).all()
    # half the matches: about half the slope
    half = points.slopes(strengths, fixtures.iloc[::2])
    assert half.sum() < slope.sum()


def test_gain_only_when_the_signing_enters_the_eleven():
    squad = pd.DataFrame(
        {
            "club": ["A", "A", "A"],
            "slot": ["DC", "DC", "ATT"],
            "valore": [20.0, 10.0, 30.0],
        }
    )
    usage = pd.DataFrame({"club": ["A", "A"], "slot": ["DC", "ATT"], "titolari": [2.0, 1.0]})
    candidates = pd.DataFrame(
        {
            "club": ["A", "A", "A", "A"],
            "slot": ["DC", "DC", "ATT", "POR"],
            "valore_mln": [5.0, 30.0, 20.0, 50.0],
        }
    )
    gain = points.eleven_gain(candidates, squad, usage)
    assert gain.iloc[0] == 0  # worse than both centre-backs
    assert gain.iloc[1] == pytest.approx(np.log(80 / 60))  # replaces the 10 million one
    assert gain.iloc[2] == 0  # worse than the striker
    assert gain.iloc[3] == 0  # the club plays no one in that slot in our usage table
    slope = pd.Series({"A": 10.0})
    assert points.candidate_points(candidates, squad, usage, slope).iloc[1] == pytest.approx(
        10 * np.log(80 / 60), abs=0.01
    )


def test_club_slopes_on_a_real_season():
    from xmercato.ingest import football_data

    played = football_data.load_results(football_data.SAMPLE_SEASON).assign(season=2023)
    half = played.sort_values("date").iloc[: len(played) // 2]
    slope, left = points.club_slopes(half, 2023)
    assert left == 19
    # a 10% better eleven is worth roughly half a point to two points over half a season
    assert 0.1 < slope.median() * 0.1 < 2
    over, left = points.club_slopes(played, 2023)
    assert left == 38  # season over: a whole season ahead
