import pandas as pd

from xmercato.features import player_ids


def _shots(rows):
    return pd.DataFrame(rows, columns=["player_id", "player", "date", "xG"])


GAMES = pd.DataFrame(
    {
        "game_id": [1, 2, 3, 4],
        "competition_id": ["IT1", "IT1", "IT1", "GB1"],
        "date": ["2023-09-01", "2023-09-08", "2023-09-15", "2023-09-15"],
    }
)
PLAYERS = pd.DataFrame(
    {
        "player_id": [10, 11, 12, 13],
        "name": ["Lautaro Martínez", "Lisandro Martínez", "Nicolò Barella", "Marcus Thuram"],
    }
)
APPEARANCES = pd.DataFrame(
    {
        "game_id": [1, 2, 3, 1, 2, 3, 4, 1, 2, 3],
        "player_id": [10, 10, 10, 12, 12, 12, 11, 13, 13, 13],
    }
)


def test_links_by_shared_days_and_name():
    shots = _shots(
        [
            [1, "Lautaro MartÃ\xadnez", "2023-09-01 18:00:00", 0.3],  # mojibake, as in the archive
            [1, "Lautaro MartÃ\xadnez", "2023-09-08 18:00:00", 0.2],
            [2, "Nicolo Barella", "2023-09-01 18:00:00", 0.1],
            [2, "Nicolo Barella", "2023-09-15 18:00:00", 0.1],
        ]
    )
    links = player_ids.link(shots, APPEARANCES, GAMES, PLAYERS).set_index("understat_id")
    assert links.loc[1, "tm_id"] == 10  # not Lisandro, who played in England that day
    assert links.loc[1, "understat_nome"] == "Lautaro Martínez"
    assert links.loc[2, "tm_id"] == 12
    assert (links["metodo"] == "automatico").all()
    assert player_ids.coverage(links)["xg"] == 1.0


def test_unknown_name_stays_unlinked_until_corrected():
    shots = _shots([[3, "Tikus", "2023-09-01 18:00:00", 0.5]])
    links = player_ids.link(shots, APPEARANCES, GAMES, PLAYERS)
    assert links["tm_id"].isna().all()
    fixed = player_ids.link(
        shots, APPEARANCES, GAMES, PLAYERS, pd.DataFrame({"understat_id": [3], "tm_id": [13]})
    )
    assert fixed.loc[0, "tm_id"] == 13
    assert fixed.loc[0, "metodo"] == "correzione"
    assert fixed.loc[0, "tm_nome"] == "Marcus Thuram"


def test_nickname_linked_on_the_surname():
    players = pd.concat(
        [PLAYERS, pd.DataFrame({"player_id": [14], "name": ["Papu Gómez"]})], ignore_index=True
    )
    appearances = pd.concat(
        [APPEARANCES, pd.DataFrame({"game_id": [1, 2], "player_id": [14, 14]})], ignore_index=True
    )
    shots = _shots(
        [
            [4, "Alejandro Gomez", "2023-09-01 18:00:00", 0.4],
            [4, "Alejandro Gomez", "2023-09-08", 0.2],
        ]
    )
    links = player_ids.link(shots, appearances, GAMES, players)
    assert links.loc[0, "tm_id"] == 14
    assert links.loc[0, "metodo"] == "cognome"


def test_surname_link_never_takes_a_player_already_linked_by_name():
    players = pd.concat(
        [PLAYERS, pd.DataFrame({"player_id": [15], "name": ["Pedro Pereira"]})], ignore_index=True
    )
    appearances = pd.concat(
        [APPEARANCES, pd.DataFrame({"game_id": [1, 2], "player_id": [15, 15]})], ignore_index=True
    )
    shots = _shots(
        [
            [5, "Pedro Pereira", "2023-09-01 18:00:00", 0.1],
            [6, "Matheus Pereira", "2023-09-08 18:00:00", 0.1],
        ]
    )
    links = player_ids.link(shots, appearances, GAMES, players).set_index("understat_id")
    assert links.loc[5, "tm_id"] == 15
    assert pd.isna(links.loc[6, "tm_id"])
