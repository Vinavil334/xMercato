import pandas as pd

from xmercato.features import national


def test_counts_only_tournament_games_before_the_day():
    competitions = pd.DataFrame(
        {"competition_id": ["WC", "IT1"], "type": ["national_team_competition", "domestic_league"]}
    )
    games = pd.DataFrame(
        {"game_id": [1, 2, 3, 4], "competition_id": ["WC", "WC", "WC", "IT1"],
         "date": ["2014-06-20", "2022-11-25", "2026-06-15", "2022-10-01"]}
    )  # fmt: skip
    apps = pd.DataFrame({"game_id": [1, 2, 3, 4], "player_id": [7, 7, 7, 7]})
    played = national.appearances_by_player(apps, national.tournament_games(games, competitions))
    out = national.before(played, pd.Series([7, 8]), pd.Timestamp("2023-07-01"))
    assert list(out["nazionale"]) == [2, 0]  # 2026 is in the future, the league game is not one
    assert list(out["nazionale_4anni"]) == [1, 0]
