"""Team strengths of today, for the games: this season's results and the two before."""

from __future__ import annotations

import pandas as pd

from xmercato.ingest import football_data
from xmercato.models import forecast, poisson, squad_prior


def strengths(season_start: int, squad: pd.DataFrame, usage: pd.DataFrame) -> poisson.TeamStrengths:
    """Fitted from football-data.co.uk, starting from the eleven's value; offline, from the
    season bundled with the app."""
    config = forecast.MARKET
    try:
        years = range(season_start - config.history_seasons, season_start + 1)
        seasons = {y: football_data.load_matches(football_data.serie_a_url(y)) for y in years}
    except Exception:  # noqa: BLE001 (network down: play on the bundled season)
        sample = football_data.load_results(football_data.SAMPLE_SEASON)
        season_start = int(sample["date"].min().year)
        seasons = {season_start: sample}
    past = forecast.stack(seasons)
    current = past[past["season"] == season_start]
    teams = sorted(set(current["home"]) | set(current["away"]))
    values = squad_prior.current_values(squad, usage, set(teams))
    as_of = past["date"].max() + pd.Timedelta(days=1)
    return forecast.fit_as_of(past, season_start, as_of, config, teams, values)
