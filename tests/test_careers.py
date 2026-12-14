import numpy as np
import pandas as pd

from xmercato.recommend import careers


def _seasons():
    rows = [
        # player 1: two seasons in Serie A, then moves mid-season
        (1, 2023, 10, "IT1", 30, 25, 2200, 38, 8, 3, 5e6, 8e6),
        (1, 2024, 10, "IT1", 15, 12, 1100, 19, 3, 1, 8e6, 12e6),
        (1, 2024, 20, "GB1", 15, 14, 1250, 19, 4, 2, 12e6, 15e6),
        (2, 2024, 30, "XX9", 5, 1, 200, 30, 0, 0, 1e6, 1e6),
        (3, 2015, 10, "IT1", 30, 30, 2700, 38, 1, 1, 1e6, 1e6),  # too old
    ]
    cols = ["player_id", "season", "club_id", "competition_id", "partite", "titolare", "minuti",
            "partite_club", "gol", "assist", "valore_inizio", "valore_fine"]  # fmt: skip
    return pd.DataFrame(rows, columns=cols)


CLUBS = pd.DataFrame({"club_id": [10, 20, 30], "name": ["Atalanta", "Arsenal", "Altro"]})
COMPS = pd.DataFrame({"competition_id": ["XX9"], "name": ["super-league"]})


def test_careers_rows_and_names():
    out = careers.careers(_seasons(), CLUBS, COMPS, pd.Series([1, 2, 3, np.nan]), since=2019)
    assert list(out.columns) == careers.COLUMNS
    assert len(out) == 4
    assert set(out["campionato"]) == {"Serie A", "Premier League", "Super League"}
    assert out.loc[out["tm_id"] == 1, "valore_fine"].tolist() == [8.0, 12.0, 15.0]


def test_by_season_adds_up_clubs():
    out = careers.careers(_seasons(), CLUBS, None, pd.Series([1]), since=2019)
    season = careers.by_season(out).set_index("stagione")
    assert season.loc[2024, "minuti"] == 2350
    assert season.loc[2024, "club"] == "Atalanta / Arsenal"
    assert season.loc[2024, "valore_fine"] == 15.0
    assert season.loc[2024, "ga90"] == 90 * 10 / 2350
    assert 0 < season.loc[2024, "quota_minuti"] <= 1


def test_similar_same_slot_nearest_first():
    players = pd.DataFrame(
        {
            "tm_id": [1, 2, 3, 4, 5],
            "slot": ["ATT", "ATT", "ATT", "ATT", "DC"],
            "eta": [24, 25, 33, 24, 24],
            "valore": [20, 22, 2, 20, 20],
            "quota_minuti": [0.7, 0.65, 0.2, np.nan, 0.7],
            "ga90": [0.5, 0.45, 0.1, 0.5, 0.05],
        }
    )
    out = careers.similar(players, 1, n=3)
    assert 5 not in set(out["tm_id"])
    assert out["tm_id"].tolist()[-1] == 3
    assert set(out["tm_id"].tolist()[:2]) == {2, 4}
    assert careers.similar(players, 99).empty


def test_percentiles_within_role():
    players = pd.DataFrame(
        {
            "tm_id": [1, 2, 3, 4],
            "slot": ["ATT", "ATT", "ATT", "DC"],
            "eta": [20, 25, 30, 22],
            "valore": [10, 20, 30, 100],
            "quota_minuti": [0.2, 0.5, 0.8, 0.9],
            "quota_titolare": [0.1, 0.5, 0.9, 0.9],
            "gol90": [0.1, 0.3, 0.5, 0.0],
            "assist90": [0.1, 0.2, np.nan, 0.0],
            "ga90_previsti": [0.2, 0.4, 0.6, 0.05],
        }
    )
    out = careers.percentiles(players, [3, 4], "ATT").set_index(["tm_id", "asse"])
    assert out.loc[(3, "Valore"), "percentile"] == 100 * (2 + 0.5) / 3
    assert out.loc[(4, "Valore"), "percentile"] == 100  # compared with the forwards
    assert np.isnan(out.loc[(3, "Assist/90"), "percentile"])
    young = careers.percentiles(players, [1], "POR")
    assert young.empty or young["percentile"].isna().all()
    dc = careers.percentiles(players, [4], "DC").set_index("asse")
    assert dc.loc["Giovane", "valore_asse"] == 22


def test_app_players_joins_squads_candidates_and_seasons(tmp_path):
    record = careers.careers(_seasons(), CLUBS, None, pd.Series([1, 2]), since=2019)
    record.to_csv(tmp_path / "carriere_gennaio_2027.csv", index=False)
    pd.DataFrame(
        {"club": ["Atalanta"], "giocatore": ["Uno"], "slot": ["ATT"], "eta": [25.0],
         "valore": [12.0], "scadenza": ["2028-06-30"], "tm_id": [1.0]}
    ).to_csv(tmp_path / "rosa_gennaio_2027.csv", index=False)  # fmt: skip
    pd.DataFrame(
        {"giocatore": ["Uno", "Due"], "tm_id": [1, 2], "club_attuale": ["Atalanta", "Altro"],
         "campionato_2025_26": ["Serie A", "GR1"], "slot": ["ATT", "ATT"], "eta": [25.0, 22.0],
         "valore_mln": [12.0, 1.0], "scadenza": ["2028-06-30", ""]}
    ).to_csv(tmp_path / "candidati_gennaio_2027.csv", index=False)  # fmt: skip
    assert careers.latest_tag(tmp_path) == "gennaio_2027"
    players, seasons = careers.app_players(tmp_path, "gennaio_2027")
    assert players["tm_id"].tolist() == [1, 2]
    one = players.set_index("tm_id").loc[1]
    assert one["club"] == "Atalanta"
    assert one["gol90"] == 90 * 7 / 2350
    assert {"quota_titolare", "assist90", "ga90_previsti"} <= set(players.columns)
    assert len(seasons) == len(record)


def test_fair_values_out_of_fold():
    from xmercato.recommend import undervalued

    rng = np.random.default_rng(0)
    n = 300
    players = pd.DataFrame(
        {
            "tm_id": range(n),
            "slot": rng.choice(["DC", "CC", "ATT"], n),
            "eta": rng.uniform(19, 34, n),
            "campionato": rng.choice(["Serie A", "Belgio"], n),
            "club": rng.choice(list("ABCDEFGHIJ"), n),
            "scadenza": "2028-06-30",
            "quota_minuti": rng.uniform(0, 1, n),
            "quota_titolare": rng.uniform(0, 1, n),
            "ga90": rng.uniform(0, 0.8, n),
        }
    )
    players["valore"] = np.exp(1 + 2 * players["quota_minuti"] + rng.normal(0, 0.3, n))
    table, check = undervalued.fair_values(players, pd.Timestamp("2026-12-14"))
    assert len(table) == n
    assert check["errore"] < check["errore_senza_rendimento"]
    assert table["rapporto"].is_monotonic_decreasing
