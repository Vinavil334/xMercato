import pandas as pd

from xmercato.recommend import simulator

SQUAD = pd.DataFrame(
    {
        "club": ["A", "A", "A", "B", "B"],
        "giocatore": ["Uno", "Due", "Tre", "Quattro", "Cinque"],
        "ruolo": ["POR", "ATT", "ATT", "POR", "ATT"],
        "slot": ["POR", "ATT", "ATT", "POR", "ATT"],
        "eta": [25.0, 24.0, 31.0, 28.0, 26.0],
        "valore": [5.0, 20.0, 3.0, 4.0, 40.0],
        "scadenza": ["2028-06-30"] * 5,
        "tipo": ["definitivo"] * 5,
        "in_scadenza": [False] * 5,
        "tm_id": [1, 2, 3, 4, 5],
    }
)
USAGE = pd.DataFrame({"club": ["A", "A", "B", "B"], "slot": ["POR", "ATT"] * 2,
                      "titolari": [1.0, 1.0, 1.0, 1.0]})  # fmt: skip


def _buy(ids, names, slots, values):
    return pd.DataFrame(
        {"tm_id": ids, "giocatore": names, "slot": slots, "eta": 25.0, "valore": values,
         "scadenza": "2030-06-30"}
    )  # fmt: skip


def test_buying_from_a_rival_moves_the_player():
    after = simulator.new_squad(SQUAD, "A", [1], _buy([5], ["Cinque"], ["ATT"], [40.0]))
    assert after.attrs["sellers"] == ["B"]
    assert set(after.loc[after["club"] == "A", "giocatore"]) == {"Uno", "Tre", "Cinque"}
    assert "Cinque" not in set(after.loc[after["club"] == "B", "giocatore"])
    new = after[after["giocatore"] == "Cinque"].iloc[0]
    assert new["tipo"] == simulator.BOUGHT and new["ruolo"] == "ATT"


def test_strength_change_goes_both_ways():
    after = simulator.new_squad(SQUAD, "A", [], _buy([5], ["Cinque"], ["ATT"], [40.0]))
    change = simulator.strength_change(SQUAD, after, USAGE).set_index("club")
    assert change.loc["A", "gol_fatti"] > 1 > change.loc["A", "gol_subiti"]
    assert change.loc["B", "gol_fatti"] < 1 < change.loc["B", "gol_subiti"]
    same = simulator.new_squad(SQUAD, "A", [], _buy([2], ["Due"], ["ATT"], [20.0]))
    assert simulator.strength_change(SQUAD, same, USAGE).empty


def test_absences_follow_the_player():
    after = simulator.new_squad(SQUAD, "A", [2], _buy([5], ["Cinque"], ["ATT"], [40.0]))
    absences = pd.DataFrame(
        {"club": ["B", "A", "A"], "giocatore": ["Cinque", "Tre", "Uno"], "note": ["x", "y", "z"]}
    )
    out = simulator.follow_absences(absences, after, "A")
    assert list(zip(out["club"], out["giocatore"], strict=True)) == [("A", "Cinque"), ("A", "Uno")]
