import pandas as pd

from xmercato.features import understat_seasons

SHOTS = pd.DataFrame(
    {
        "player_id": [1, 1, 2, 1],
        "player": ["Lautaro Martinez", "Lautaro Martinez", "Nicolo Barella", "Lautaro Martinez"],
        "player_assisted": ["Nicolo Barella", None, "Lautaro Martinez", None],
        "match_id": [100, 100, 100, 200],
        "h_a": ["h", "h", "h", "a"],
        "date": ["2023-09-01 18:00:00"] * 3 + ["2023-09-08 18:00:00"],
        "xG": [0.3, 0.76, 0.1, 0.2],
        "situation": ["OpenPlay", "Penalty", "OpenPlay", "OpenPlay"],
    }
)
LINKS = pd.DataFrame({"understat_id": [1, 2], "tm_id": [10, 12]})
GAMES = pd.DataFrame({"game_id": [1, 2], "competition_id": ["IT1", "IT1"], "season": [2023, 2023]})
APPS = pd.DataFrame(
    {"game_id": [1, 2, 1, 2], "player_id": [10, 10, 12, 12], "minutes_played": [90, 90, 90, 45],
     "goals": [1, 0, 0, 0], "assists": [0, 0, 1, 0]}
)  # fmt: skip
PLAYERS = pd.DataFrame(
    {"player_id": [10, 12], "sub_position": ["Centre-Forward", "Central Midfield"],
     "position": ["Attack", "Midfield"], "date_of_birth": ["1997-08-22", "1997-02-07"]}
)  # fmt: skip


def test_build_joins_minutes_and_xg():
    t = understat_seasons.build(SHOTS, LINKS, APPS, GAMES, PLAYERS).set_index("tm_id")
    assert t.loc[10, "minuti"] == 180
    assert t.loc[10, "xg"] == 1.26
    assert round(t.loc[10, "npxg"], 2) == 0.5  # the penalty is left out
    assert round(t.loc[12, "xa"], 2) == 0.3  # set up Lautaro's first shot
    assert round(t.loc[10, "xa"], 2) == 0.1
    assert t.loc[10, "slot"] == "ATT"
    assert t.loc[12, "eta"] == 26.6
