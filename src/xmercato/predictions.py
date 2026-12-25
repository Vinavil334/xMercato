"""1X2 probabilities of the next Serie A matchday, and the record of past predictions.

Every day a workflow fits the league-table model (two previous seasons, Dixon-Coles) on the
results and odds of the matches played so far and predicts the next matchday, whose own odds
are never used. Predictions are kept in an archive: a match's row is updated until kick-off,
then frozen, so the archive holds what the model said *before* each match. Once the result
is in, it is scored against the outcome and against the bookmakers' closing odds of the same
match.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from xmercato.evaluation import backtest
from xmercato.ingest import teams as team_names
from xmercato.models import forecast, lineups, market, poisson

COLUMNS = [
    "match_id", "giornata", "utc", "home", "away", "p_home", "p_draw", "p_away",
    "gol_casa", "gol_trasferta", "previsto_il", "tipo", "assenti_casa", "assenti_trasferta",
]  # fmt: skip
PUBLISHED, REBUILT = "pubblicata", "ricostruita"
CHECK_COLUMNS = [
    "utc", "giornata", "home", "away", "tipo", "previsto_il", "p_home", "p_draw", "p_away",
    "p_home_book", "p_draw_book", "p_away_book", "home_goals", "away_goals", "esito",
    "previsto", "log_loss", "log_loss_book",
]  # fmt: skip


def next_matchday(fixtures: pd.DataFrame, now: pd.Timestamp) -> pd.DataFrame:
    """Matches of the earliest matchday that still has a match to play after ``now``."""
    todo = fixtures[(fixtures["utc"] > now) & fixtures["stato"].isin(["SCHEDULED", "TIMED"])]
    if todo.empty:
        return todo
    return todo[todo["matchday"] == todo["matchday"].min()].sort_values("utc")


def predict(
    history: pd.DataFrame,
    season: int,
    fixtures: pd.DataFrame,
    now: pd.Timestamp,
    config: forecast.ModelConfig = forecast.MARKET,
    values: pd.Series | None = None,
    absent: pd.DataFrame | None = None,
    effect: lineups.Effect = lineups.BOOKMAKERS,
) -> pd.DataFrame:
    """Probabilities for ``fixtures`` from the matches played before ``now``.

    ``values``: value of each team's likely eleven, the model's starting point.
    ``absent``: per ``club`` and ``data`` (match day), ``calo`` (log change of the eleven's
    value without the injured and suspended) and ``assenti`` (starters out); each team's
    expected goals move with the bookmakers' elasticities (:mod:`xmercato.models.lineups`).
    """
    current = history[history["season"] == season]
    canonical = set(current["home"]) | set(current["away"])
    mapping = team_names.map_names(set(fixtures["home"]) | set(fixtures["away"]), canonical)
    home, away = fixtures["home"].map(mapping), fixtures["away"].map(mapping)
    as_of = pd.Timestamp(now.tz_convert(None).normalize()) + pd.Timedelta(days=1)
    strengths = forecast.fit_as_of(history, season, as_of, config, canonical, values)
    lam = np.array([strengths.expected_goals(h, a) for h, a in zip(home, away, strict=True)])
    days = pd.to_datetime(fixtures["utc"], utc=True).dt.tz_convert(None).dt.normalize()
    loss_h = loss_a = np.zeros(len(fixtures))
    out_h = out_a = pd.Series("", index=fixtures.index)
    if absent is not None and not absent.empty:
        table = absent.assign(data=pd.to_datetime(absent["data"]).dt.normalize())
        table = table.set_index(["club", "data"])
        keys_h = list(zip(home, days, strict=True))
        keys_a = list(zip(away, days, strict=True))
        loss_h = table["calo"].reindex(keys_h).fillna(0).to_numpy()
        loss_a = table["calo"].reindex(keys_a).fillna(0).to_numpy()
        out_h = pd.Series(table["assenti"].reindex(keys_h).fillna("").to_numpy())
        out_a = pd.Series(table["assenti"].reindex(keys_a).fillna("").to_numpy())
        lam[:, 0] *= np.exp(effect.own * loss_h + effect.opponent * loss_a)
        lam[:, 1] *= np.exp(effect.own * loss_a + effect.opponent * loss_h)
    probs = poisson.outcome_probabilities(lam[:, 0], lam[:, 1], rho=strengths.rho)
    return pd.DataFrame(
        {
            "match_id": fixtures["match_id"].to_numpy(),
            "giornata": fixtures["matchday"].to_numpy(),
            "utc": fixtures["utc"].to_numpy(),
            "home": home.to_numpy(),
            "away": away.to_numpy(),
            "p_home": probs[:, 0].round(4),
            "p_draw": probs[:, 1].round(4),
            "p_away": probs[:, 2].round(4),
            "gol_casa": lam[:, 0].round(2),
            "gol_trasferta": lam[:, 1].round(2),
            "previsto_il": now.isoformat(timespec="minutes"),
            "tipo": PUBLISHED,
            "assenti_casa": np.asarray(out_h),
            "assenti_trasferta": np.asarray(out_a),
        }
    )[COLUMNS]


def update_archive(
    archive: pd.DataFrame | None, new: pd.DataFrame, now: pd.Timestamp
) -> pd.DataFrame:
    """Add ``new`` to the archive; a match already there is replaced only before kick-off."""
    if archive is None or archive.empty:
        return new.copy()
    archive = archive.reindex(columns=COLUMNS)
    archive["tipo"] = archive["tipo"].fillna(PUBLISHED)
    kickoff = pd.to_datetime(archive["utc"], utc=True)
    frozen = archive[kickoff <= now]
    keep = archive[(kickoff > now) & ~archive["match_id"].isin(new["match_id"])]
    fresh = new[~new["match_id"].isin(frozen["match_id"])]
    out = pd.concat([frozen, keep, fresh], ignore_index=True)
    return out.sort_values(["utc", "match_id"], ignore_index=True)[COLUMNS]


def backfill(
    history: pd.DataFrame,
    season: int,
    before: pd.Timestamp,
    config: forecast.ModelConfig = forecast.MARKET,
) -> pd.DataFrame:
    """Predictions rebuilt for the matches of ``season`` played before ``before``.

    Each week is predicted from the matches played before it only, as the daily workflow
    would have done; rows are marked "ricostruita" so they are never passed off as
    predictions published at the time.
    """
    history = market.with_rates(history, config.rho)
    if before.tzinfo is not None:
        before = before.tz_convert(None)
    matches = history[(history["season"] == season) & (history["date"] < before)]
    if matches.empty:
        return pd.DataFrame(columns=COLUMNS)
    out = []
    matches = matches.assign(week=matches["date"].dt.to_period("W-MON"))
    every = set(matches["home"]) | set(matches["away"])
    for _, week in matches.groupby("week", sort=True):
        strengths = forecast.fit_as_of(history, season, week["date"].min(), config, every)
        lam = np.array(
            [
                strengths.expected_goals(h, a)
                for h, a in zip(week["home"], week["away"], strict=True)
            ]
        )
        probs = poisson.outcome_probabilities(lam[:, 0], lam[:, 1], rho=strengths.rho)
        out.append(
            pd.DataFrame(
                {
                    "utc": week["date"].dt.tz_localize("UTC").to_numpy(),
                    "home": week["home"].to_numpy(),
                    "away": week["away"].to_numpy(),
                    "p_home": probs[:, 0].round(4),
                    "p_draw": probs[:, 1].round(4),
                    "p_away": probs[:, 2].round(4),
                    "gol_casa": lam[:, 0].round(2),
                    "gol_trasferta": lam[:, 1].round(2),
                    "previsto_il": (week["date"].min() - pd.Timedelta(days=1)).strftime("%Y-%m-%d"),
                    "tipo": REBUILT,
                }
            )
        )
    rebuilt = pd.concat(out, ignore_index=True).sort_values("utc", ignore_index=True)
    rebuilt["match_id"] = -(rebuilt.index + 1)  # no football-data.org id: negative, never clash
    rebuilt["giornata"] = pd.NA
    return rebuilt.reindex(columns=COLUMNS)


def scored(archive: pd.DataFrame, history: pd.DataFrame) -> pd.DataFrame:
    """Archived predictions of played matches, with result, bookmakers and scores.

    Matched to the results by teams and date (a day either way, for time zones).
    """
    played = history.assign(day=pd.to_datetime(history["date"]).dt.normalize())
    preds = archive.assign(
        day=pd.to_datetime(archive["utc"], utc=True).dt.tz_convert(None).dt.normalize()
    )
    rows = []
    for shift in (0, -1, 1):
        joined = preds.assign(day=preds["day"] + pd.Timedelta(days=shift)).merge(
            played, on=["home", "away", "day"]
        )
        rows.append(joined)
    out = pd.concat(rows).drop_duplicates("match_id")
    if out.empty:
        return out
    books = backtest.bookmaker_probabilities(out)[["p_home", "p_draw", "p_away"]]
    out = backtest.score(out)
    books = backtest.score(out.assign(**{c: books[c].to_numpy() for c in books}))
    out["p_home_book"], out["p_draw_book"], out["p_away_book"] = (
        books["p_home"].to_numpy(),
        books["p_draw"].to_numpy(),
        books["p_away"].to_numpy(),
    )
    out["log_loss_book"] = books["log_loss"].to_numpy()
    out[["p_home_book", "p_draw_book", "p_away_book", "log_loss", "log_loss_book"]] = out[
        ["p_home_book", "p_draw_book", "p_away_book", "log_loss", "log_loss_book"]
    ].round(4)
    out["esito"] = np.select(
        [out["home_goals"] > out["away_goals"], out["home_goals"] == out["away_goals"]],
        ["1", "X"],
        "2",
    )
    out["previsto"] = np.array(["1", "X", "2"])[
        out[["p_home", "p_draw", "p_away"]].to_numpy().argmax(axis=1)
    ]
    return out.sort_values("utc", ignore_index=True)
