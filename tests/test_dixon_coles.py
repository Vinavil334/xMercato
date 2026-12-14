from dataclasses import replace

import numpy as np
import pytest

from xmercato.ingest import football_data
from xmercato.models import poisson
from xmercato.sim import season


def test_rho_zero_is_plain_poisson():
    lam_h, lam_a = np.array([1.6, 0.9]), np.array([1.1, 1.4])
    plain = poisson.outcome_probabilities(lam_h, lam_a)
    assert np.allclose(poisson.outcome_probabilities(lam_h, lam_a, rho=0.0), plain)


def test_negative_rho_adds_draws_and_keeps_a_distribution():
    lam_h, lam_a = np.array([1.4]), np.array([1.1])
    m = poisson.score_matrix(lam_h, lam_a, rho=-0.1)
    assert m.sum() == pytest.approx(1, abs=1e-9)
    plain = poisson.outcome_probabilities(lam_h, lam_a)[0]
    dc = poisson.outcome_probabilities(lam_h, lam_a, rho=-0.1)[0]
    assert dc[1] > plain[1]


def test_fit_rho_recovers_the_true_value():
    rng = np.random.default_rng(1)
    n, true_rho = 20_000, -0.12
    lam_h = rng.uniform(0.9, 2.0, n)
    lam_a = rng.uniform(0.6, 1.5, n)
    m = poisson.score_matrix(lam_h, lam_a, true_rho, max_goals=10)
    flat = m.reshape(n, -1)
    flat = flat / flat.sum(axis=1, keepdims=True)
    cells = (flat.cumsum(axis=1) > rng.random(n)[:, None]).argmax(axis=1)
    gh, ga = cells // 11, cells % 11
    assert poisson.fit_rho(lam_h, lam_a, gh, ga) == pytest.approx(true_rho, abs=0.03)


@pytest.fixture(scope="module")
def strengths_and_half():
    results = football_data.load_results(football_data.SAMPLE_SEASON)
    half = results.iloc[:190]
    return poisson.fit(half, teams=sorted(set(results["home"]))), half


def test_simulation_with_rho_runs_and_adds_draws(strengths_and_half):
    strengths, half = strengths_and_half
    plain = season.simulate(strengths, half, n_sims=3000, seed=3)
    dc = season.simulate(replace(strengths, rho=-0.15), half, n_sims=3000, seed=3)
    # More draws: fewer points in total (a draw gives 2 points, a win 3).
    assert dc["exp_points"].sum() < plain["exp_points"].sum()
    assert dc.filter(like="pos_").sum(axis=1).to_numpy() == pytest.approx(1)
