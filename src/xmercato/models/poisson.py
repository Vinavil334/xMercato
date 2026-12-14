"""Independent-Poisson team strength model (Maher, 1982).

Goals are modelled as

    home goals ~ Poisson(exp(mu + home_adv + attack[home] - defence[away]))
    away goals ~ Poisson(exp(mu           + attack[away] - defence[home]))

Attack and defence parameters are shrunk towards zero (the league average) with an
L2 penalty. With few matches per team, typical early in a season and for promoted
sides, the unpenalised fit is unstable; the penalty plays the role of a prior.

Scores are independent given the two rates, except for the optional Dixon-Coles (1997)
correction: ``rho`` reweights the four low scores 0-0, 1-0, 0-1 and 1-1, which plain Poisson
gets slightly wrong (with rho < 0 there are more 0-0 and 1-1 draws). ``rho`` is one number
for the whole league, estimated on past predictions with :func:`fit_rho`.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

import numpy as np
import pandas as pd
from scipy.optimize import minimize
from scipy.stats import poisson as poisson_dist


@dataclass(frozen=True)
class TeamStrengths:
    """Fitted parameters. ``attack`` and ``defence`` are indexed by team name."""

    teams: tuple[str, ...]
    attack: np.ndarray
    defence: np.ndarray
    mu: float
    home_adv: float
    rho: float = 0.0  # Dixon-Coles low-score correction; 0 is plain independent Poisson

    def expected_goals(self, home: str, away: str) -> tuple[float, float]:
        """Expected goals (home, away) for a single fixture."""
        i, j = self.teams.index(home), self.teams.index(away)
        lam_home = np.exp(self.mu + self.home_adv + self.attack[i] - self.defence[j])
        lam_away = np.exp(self.mu + self.attack[j] - self.defence[i])
        return float(lam_home), float(lam_away)

    def scaled(
        self,
        goals_for: dict[str, float] | None = None,
        goals_against: dict[str, float] | None = None,
    ) -> TeamStrengths:
        """Copy with some teams made stronger or weaker, for "what if" scenarios.

        ``goals_for={"Inter": 1.10}`` makes Inter score 10% more against everyone;
        ``goals_against={"Inter": 0.90}`` makes Inter concede 10% fewer.
        """
        attack, defence = self.attack.copy(), self.defence.copy()
        for team, factor in (goals_for or {}).items():
            if factor <= 0:
                raise ValueError(f"Scaling factor must be positive, got {factor} for {team}")
            attack[self.teams.index(team)] += np.log(factor)
        for team, factor in (goals_against or {}).items():
            if factor <= 0:
                raise ValueError(f"Scaling factor must be positive, got {factor} for {team}")
            defence[self.teams.index(team)] -= np.log(factor)
        return replace(self, attack=attack, defence=defence)

    def to_frame(self) -> pd.DataFrame:
        return pd.DataFrame(
            {"attack": self.attack, "defence": self.defence},
            index=pd.Index(self.teams, name="team"),
        )


def fit(
    results: pd.DataFrame,
    teams: list[str] | None = None,
    shrinkage: float = 2.0,
    weights: np.ndarray | None = None,
    target: tuple[str, str] = ("home_goals", "away_goals"),
    prior: dict[str, tuple[float, float]] | None = None,
) -> TeamStrengths:
    """Fit team strengths by penalised maximum likelihood.

    ``results`` needs columns ``home``, ``away`` and the two ``target`` columns: goals by
    default, but any non-negative rate works (xG, or a mix of goals and xG).
    ``teams`` lets the caller include sides with no matches yet.
    ``shrinkage`` is the L2 penalty weight; 0 gives the plain Maher model.
    ``weights`` (one per match) down-weights old matches.
    ``prior`` maps a team to the (attack, defence) values its parameters are shrunk
    towards; other teams are shrunk towards 0, the league average. It lets a promoted
    side start below average instead of at it.
    """
    if teams is None:
        teams = sorted(set(results["home"]) | set(results["away"]))
    unknown = (set(results["home"]) | set(results["away"])) - set(teams)
    if unknown:
        raise ValueError(f"Results contain teams not in `teams`: {sorted(unknown)}")

    index = {team: k for k, team in enumerate(teams)}
    n = len(teams)
    h = results["home"].map(index).to_numpy(dtype=int)
    a = results["away"].map(index).to_numpy(dtype=int)
    gh = results[target[0]].to_numpy(dtype=float)
    ga = results[target[1]].to_numpy(dtype=float)
    w = np.ones(len(results)) if weights is None else np.asarray(weights, dtype=float)
    if len(w) != len(results) or (w < 0).any():
        raise ValueError("`weights` needs one non-negative value per match")
    att0 = np.zeros(n)
    dfn0 = np.zeros(n)
    for team, (att_prior, dfn_prior) in (prior or {}).items():
        if team in index:
            att0[index[team]], dfn0[index[team]] = att_prior, dfn_prior

    def unpack(x: np.ndarray) -> tuple[np.ndarray, np.ndarray, float, float]:
        return x[:n], x[n : 2 * n], x[2 * n], x[2 * n + 1]

    def objective(x: np.ndarray) -> tuple[float, np.ndarray]:
        att, dfn, mu, home = unpack(x)
        log_h = mu + home + att[h] - dfn[a]
        log_a = mu + att[a] - dfn[h]
        lam_h, lam_a = np.exp(log_h), np.exp(log_a)
        d_att, d_dfn = att - att0, dfn - dfn0
        nll = w @ (lam_h - gh * log_h) + w @ (lam_a - ga * log_a)
        nll += 0.5 * shrinkage * (d_att @ d_att + d_dfn @ d_dfn)

        res_h, res_a = w * (lam_h - gh), w * (lam_a - ga)
        g_att = np.bincount(h, res_h, n) + np.bincount(a, res_a, n) + shrinkage * d_att
        g_dfn = -np.bincount(a, res_h, n) - np.bincount(h, res_a, n) + shrinkage * d_dfn
        grad = np.concatenate([g_att, g_dfn, [res_h.sum() + res_a.sum(), res_h.sum()]])
        return float(nll), grad

    x0 = np.concatenate([att0, dfn0, [0.0, 0.0]])
    if len(results) and w.sum() > 0:
        x0[2 * n] = np.log(max((w @ gh + w @ ga) / (2 * w.sum()), 0.1))
    opt = minimize(objective, x0, jac=True, method="L-BFGS-B")
    if not opt.success:
        raise RuntimeError(f"Poisson fit did not converge: {opt.message}")

    att, dfn, mu, home = unpack(opt.x)
    # Attack and defence are identified only up to a constant: centre them.
    shift_att, shift_dfn = att.mean(), dfn.mean()
    return TeamStrengths(
        teams=tuple(teams),
        attack=att - shift_att,
        defence=dfn - shift_dfn,
        mu=float(mu + shift_att - shift_dfn),
        home_adv=float(home),
    )


def decay_weights(dates: pd.Series, as_of: pd.Timestamp, half_life_days: float) -> np.ndarray:
    """Weight 1 for a match played on ``as_of``, halving every ``half_life_days`` before."""
    age = (pd.Timestamp(as_of) - pd.to_datetime(dates)).dt.days.to_numpy(dtype=float)
    return 0.5 ** (np.clip(age, 0, None) / half_life_days)


def dixon_coles_tau(
    lam_home: np.ndarray, lam_away: np.ndarray, rho: float, max_goals: int
) -> np.ndarray:
    """Dixon-Coles factor for every score up to ``max_goals``: shape (n, g+1, g+1).

    It is 1 everywhere except at 0-0 (1 - lam_h lam_a rho), 0-1 (1 + lam_h rho),
    1-0 (1 + lam_a rho) and 1-1 (1 - rho), and leaves the total probability at 1.
    """
    lam_home, lam_away = np.atleast_1d(lam_home), np.atleast_1d(lam_away)
    tau = np.ones((len(lam_home), max_goals + 1, max_goals + 1))
    tau[:, 0, 0] = 1 - lam_home * lam_away * rho
    tau[:, 0, 1] = 1 + lam_home * rho
    tau[:, 1, 0] = 1 + lam_away * rho
    tau[:, 1, 1] = 1 - rho
    return tau


def score_matrix(
    lam_home: np.ndarray, lam_away: np.ndarray, rho: float = 0.0, max_goals: int = 15
) -> np.ndarray:
    """Probability of every scoreline, shape (n, home goals, away goals)."""
    lam_home, lam_away = np.atleast_1d(lam_home), np.atleast_1d(lam_away)
    goals = np.arange(max_goals + 1)
    ph = poisson_dist.pmf(goals[None, :], lam_home[:, None])  # (n, g)
    pa = poisson_dist.pmf(goals[None, :], lam_away[:, None])
    joint = ph[:, :, None] * pa[:, None, :]
    if rho:
        joint = joint * dixon_coles_tau(lam_home, lam_away, rho, max_goals)
    return joint


def rho_bounds(lam_home: np.ndarray, lam_away: np.ndarray) -> tuple[float, float]:
    """Range of ``rho`` that keeps every low-score probability non-negative."""
    lam_home, lam_away = np.atleast_1d(lam_home), np.atleast_1d(lam_away)
    low = max(-1 / lam_home.max(), -1 / lam_away.max())
    high = min(1.0, 1 / (lam_home * lam_away).max())
    return float(low), float(high)


def fit_rho(
    lam_home: np.ndarray, lam_away: np.ndarray, home_goals: np.ndarray, away_goals: np.ndarray
) -> float:
    """Maximum-likelihood ``rho`` for matches whose rates are already known.

    Only the four low scores depend on ``rho``, so the likelihood is a sum of log tau.
    """
    from scipy.optimize import minimize_scalar

    lam_home, lam_away = np.asarray(lam_home, float), np.asarray(lam_away, float)
    gh, ga = np.asarray(home_goals), np.asarray(away_goals)
    low, high = rho_bounds(lam_home, lam_away)
    cells = [((gh == 0) & (ga == 0)), ((gh == 0) & (ga == 1)), ((gh == 1) & (ga == 0))]
    m11 = ((gh == 1) & (ga == 1)).sum()

    def nll(rho: float) -> float:
        t00 = 1 - lam_home[cells[0]] * lam_away[cells[0]] * rho
        t01 = 1 + lam_home[cells[1]] * rho
        t10 = 1 + lam_away[cells[2]] * rho
        return -(np.log(t00).sum() + np.log(t01).sum() + np.log(t10).sum() + m11 * np.log(1 - rho))

    eps = 1e-6
    return float(minimize_scalar(nll, bounds=(low + eps, high - eps), method="bounded").x)


def outcome_probabilities(
    lam_home: np.ndarray, lam_away: np.ndarray, max_goals: int = 15, rho: float = 0.0
) -> np.ndarray:
    """Home win, draw, away win probabilities, with the Dixon-Coles correction if ``rho``.

    Returns an array of shape (n_matches, 3).
    """
    joint = score_matrix(lam_home, lam_away, rho, max_goals)
    g = joint.shape[1]
    home_win = np.tril(np.ones((g, g)), -1)  # home goals > away goals
    p_home = (joint * home_win).sum(axis=(1, 2))
    p_draw = np.trace(joint, axis1=1, axis2=2)
    p_away = (joint * home_win.T).sum(axis=(1, 2))
    probs = np.stack([p_home, p_draw, p_away], axis=1)
    return probs / probs.sum(axis=1, keepdims=True)
