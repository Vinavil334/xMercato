import pandas as pd

from xmercato.ingest import football_data
from xmercato.sim import race


def _history():
    return football_data.load_results(football_data.SAMPLE_SEASON).assign(season=2025)


def test_snapshot_zones_add_up():
    history = _history()
    day = history["date"].iloc[200]
    snap = race.snapshot(history, 2025, day)
    assert list(snap.columns) == race.COLUMNS
    assert len(snap) == 20
    assert abs(snap["p_scudetto"].sum() - 1) < 1e-3
    assert abs(snap["p_champions"].sum() - 4) < 1e-3
    assert abs(snap["p_retrocessione"].sum() - 3) < 1e-3
    assert (snap["p_champions"] >= snap["p_scudetto"]).all()


def test_update_backfills_weeks_once_then_adds_a_day():
    history = _history()
    start = history["date"].min()
    today = start + pd.Timedelta(days=30)
    out = race.update(None, history, 2025, today)
    days = sorted(out["data"].unique())
    assert days[-1] == today.date().isoformat()
    assert 4 <= len(days) <= 6
    again = race.update(out, history, 2025, today + pd.Timedelta(days=1))
    assert len(again["data"].unique()) == len(days) + 1
    same = race.update(again, history, 2025, today + pd.Timedelta(days=1))
    assert len(same) == len(again)
