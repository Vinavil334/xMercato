import pandas as pd

from xmercato import predictions
from xmercato.ingest import football_data, football_data_org

PAYLOAD = {
    "matches": [
        {"id": 1, "matchday": 20, "utcDate": "2026-01-10T14:00:00Z", "status": "FINISHED",
         "homeTeam": {"name": "FC Internazionale Milano"}, "awayTeam": {"name": "AC Milan"}},
        {"id": 2, "matchday": 21, "utcDate": "2026-01-17T17:00:00Z", "status": "TIMED",
         "homeTeam": {"name": "SSC Napoli"}, "awayTeam": {"name": "Juventus FC"}},
        {"id": 3, "matchday": 21, "utcDate": "2026-01-18T19:45:00Z", "status": "SCHEDULED",
         "homeTeam": {"name": "AS Roma"}, "awayTeam": {"name": "SS Lazio"}},
        {"id": 4, "matchday": 22, "utcDate": "2026-01-25T14:00:00Z", "status": "SCHEDULED",
         "homeTeam": {"name": "Genoa CFC"}, "awayTeam": {"name": "Torino FC"}},
    ]
}  # fmt: skip


def _history():
    results = football_data.load_matches(football_data.SAMPLE_SEASON)
    return results.assign(season=2025)


def test_next_matchday_and_probabilities():
    fixtures = football_data_org.parse_matches(PAYLOAD)
    now = pd.Timestamp("2026-01-12T08:00:00Z")
    todo = predictions.next_matchday(fixtures, now)
    assert list(todo["match_id"]) == [2, 3]
    history = _history()
    history = history[history["date"] < "2026-01-12"]
    out = predictions.predict(history, 2025, todo, now)
    assert list(out["home"]) == ["Napoli", "Roma"]
    assert (out[["p_home", "p_draw", "p_away"]].sum(axis=1).round(3) == 1).all()


def test_injured_starters_lower_a_teams_chances():
    fixtures = football_data_org.parse_matches(PAYLOAD)
    now = pd.Timestamp("2026-01-12T08:00:00Z")
    todo = predictions.next_matchday(fixtures, now)
    history = _history()
    history = history[history["date"] < "2026-01-12"]
    plain = predictions.predict(history, 2025, todo, now)
    absent = pd.DataFrame(
        {"club": ["Napoli"], "data": ["2026-01-17"], "calo": [-0.3], "assenti": ["Uno, Due"]}
    )
    hurt = predictions.predict(history, 2025, todo, now, absent=absent)
    assert hurt["p_home"].iloc[0] < plain["p_home"].iloc[0]
    assert hurt["gol_trasferta"].iloc[0] > plain["gol_trasferta"].iloc[0]
    assert hurt["assenti_casa"].iloc[0] == "Uno, Due"
    assert hurt.iloc[1].equals(plain.iloc[1])


def test_archive_freezes_matches_after_kickoff():
    row = {c: 0 for c in predictions.COLUMNS}
    sat, sun = "2026-01-17T17:00:00Z", "2026-01-18T19:45:00Z"
    old = pd.DataFrame(
        [{**row, "match_id": 2, "utc": sat, "p_home": 0.4},
         {**row, "match_id": 3, "utc": sun, "p_home": 0.4}]
    )  # fmt: skip
    new = pd.DataFrame(
        [{**row, "match_id": 2, "utc": sat, "p_home": 0.5},
         {**row, "match_id": 3, "utc": sun, "p_home": 0.5}]
    )  # fmt: skip
    out = predictions.update_archive(old, new, pd.Timestamp("2026-01-18T08:00:00Z"))
    assert out.set_index("match_id")["p_home"].to_dict() == {2: 0.4, 3: 0.5}


def test_scored_matches_results_and_bookmakers():
    history = _history()
    first = history.iloc[0]
    archive = pd.DataFrame(
        [{"match_id": 9, "giornata": 1, "utc": f"{first['date']:%Y-%m-%d}T18:45:00Z",
          "home": first["home"], "away": first["away"], "p_home": 0.5, "p_draw": 0.3,
          "p_away": 0.2, "gol_casa": 1.5, "gol_trasferta": 1.0, "previsto_il": "x"}]
    )  # fmt: skip
    out = predictions.scored(archive, history)
    assert len(out) == 1
    assert out.loc[0, "esito"] in {"1", "X", "2"}
    assert out.loc[0, "previsto"] == "1"
    assert out.loc[0, "log_loss"] > 0


def test_backfill_uses_only_earlier_matches_and_is_marked():
    history = _history()
    before = pd.Timestamp("2025-11-01T00:00:00Z")
    assert predictions.backfill(history, 2025, pd.Timestamp("2000-01-01", tz="UTC")).empty
    out = predictions.backfill(history, 2025, before)
    played = history[history["date"] < "2025-11-01"]
    assert len(out) == len(played)
    assert (out["tipo"] == predictions.REBUILT).all()
    assert (out["match_id"] < 0).all()
    assert (out[["p_home", "p_draw", "p_away"]].sum(axis=1).round(3) == 1).all()
    # Later results change nothing: each week sees only the matches before it.
    again = predictions.backfill(played, 2025, before)
    pd.testing.assert_frame_equal(out, again)
    first_week = predictions.backfill(history, 2025, played["date"].iloc[0] + pd.Timedelta(days=1))
    assert first_week["p_home"].iloc[0] == out["p_home"].iloc[0]
    checked = predictions.scored(out, history)
    assert len(checked) == len(out)
    assert set(predictions.CHECK_COLUMNS) <= set(checked.columns)
