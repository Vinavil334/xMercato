import numpy as np
import pandas as pd
import pytest

from xmercato.recommend import deals

SQUAD = pd.DataFrame(
    {
        "club": ["A", "A", "A", "B", "B"],
        "giocatore": ["Uno", "Due", "Tre", "Quattro", "Cinque"],
        "ruolo": ["POR", "ATT", "ATT", "POR", "ATT"],
        "slot": ["POR", "ATT", "ATT", "POR", "ATT"],
        "data_nascita": ["2000-01-01"] * 5,
        "eta": [25.0, 24.0, 31.0, 28.0, 26.0],
        "valore": [5.0, 20.0, 3.0, 4.0, 40.0],
        "scadenza": ["2028-06-30"] * 5,
        "tipo": ["definitivo"] * 5,
        "in_scadenza": [False] * 5,
        "tm_id": pd.array([1, 2, 3, 4, 5], dtype="Int64"),
    }
)
USAGE = pd.DataFrame({"club": ["A", "A", "B", "B"], "slot": ["POR", "ATT"] * 2,
                      "titolari": [1.0, 1.0, 1.0, 1.0]})  # fmt: skip
POOL = pd.DataFrame(
    {
        "player_id": [5, 9],
        "giocatore": ["Cinque", "Nove Estero"],
        "valore": [40.0, 30.0],
        "slot": ["ATT", "ATT"],
        "nascita": pd.to_datetime(["2000-06-01", "1999-01-01"]),
        "minuti_quota": [0.8, 0.7],
        "gol": [10, 8],
        "assist": [3, 2],
        "competition_id": ["IT1", "GB1"],
    }
)
SLOPE = pd.Series({"A": 10.0, "B": 10.0})


def _deals(rows):
    out = pd.DataFrame(rows, columns=deals.COLUMNS)
    out["data"] = pd.to_datetime(out["data"])
    out["tm_id"] = pd.array(out["tm_id"], dtype="Int64")
    return out


def test_a_move_between_serie_a_clubs_helps_one_and_hurts_the_other():
    d = _deals([["2027-01-10", "Cinque", None, "B", "A", "definitivo", 50.0, "x"]])
    out = deals.evaluate(d, SQUAD, USAGE, POOL, pd.Timestamp("2027-01-20"), SLOPE)
    row = out.iloc[0]
    assert row["tm_id"] == 5  # found by name
    assert row["punti_a"] > 0 > row["punti_da"]
    assert row["premio"] == pytest.approx(0.25)
    assert row["prezzo"] == "prezzo giusto"
    assert "B perde" in row["giudizio"]


def test_a_player_from_abroad_gets_a_chance_of_a_good_buy():
    beta = np.zeros(40)
    d = _deals([["2027-01-05", "Nove Estero", 9, "Chelsea", "B", "prestito", None, "x"]])
    eleventh = pd.Series({"A": 3e6, "B": 4e6})
    out = deals.evaluate(
        d, SQUAD, USAGE, POOL, pd.Timestamp("2027-01-20"), SLOPE, beta[:24], eleventh
    )
    row = out.iloc[0]
    assert row["punti_da"] == 0
    assert row["punti_a"] == 0  # worth less than B's forward: he does not start
    assert row["buon_acquisto"] == pytest.approx(0.5)
    assert row["prezzo"] == ""  # no fee on a loan


def test_an_unknown_player_is_listed_without_a_judgement():
    d = _deals([["2027-01-05", "Mai Visto", None, "Pisa", "A", "svincolato", None, ""]])
    out = deals.evaluate(d, SQUAD, USAGE, POOL, pd.Timestamp("2027-01-20"), SLOPE)
    assert np.isnan(out.iloc[0]["punti_a"])
    assert "nessuna valutazione" in out.iloc[0]["giudizio"]


def test_club_summary_counts_only_serie_a_clubs():
    d = _deals(
        [
            ["2027-01-10", "Cinque", 5, "B", "A", "definitivo", 50.0, ""],
            ["2027-01-12", "Due", 2, "A", "Chelsea", "definitivo", 25.0, ""],
        ]
    )
    out = deals.evaluate(d, SQUAD, USAGE, POOL, pd.Timestamp("2027-01-20"), SLOPE)
    summary = deals.club_summary(out, ["A", "B"]).set_index("club")
    assert set(summary.index) == {"A", "B"}
    assert summary.loc["A", "spesa_mln"] == 50 and summary.loc["A", "incassi_mln"] == 25


def test_read_rejects_an_unknown_type(tmp_path):
    path = tmp_path / "m.csv"
    path.write_text(",".join(deals.COLUMNS) + "\n2027-01-02,X,,A,B,scambio,,\n")
    with pytest.raises(ValueError, match="tipo sconosciuto"):
        deals.read(path)
