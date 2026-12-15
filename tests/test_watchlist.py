import numpy as np
import pandas as pd
import pytest

from xmercato.recommend import watchlist


@pytest.fixture
def parts():
    squad = pd.DataFrame(
        {
            "club": ["Inter", "Inter", "Roma"],
            "giocatore": ["Lautaro Martínez", "Hakan Çalhanoğlu", "Paulo Dybala"],
            "tm_id": [1, 2, 3],
        }
    )
    candidates = pd.DataFrame(
        {
            "club": ["Milan", "Juventus", "Milan"],
            "giocatore": ["Paulo Dybala", "Paulo Dybala", "Jonathan David"],
            "tm_id": [3, 3, 9],
            "club_attuale": ["Roma", "Roma", "Lille"],
            "probabilita": [0.02, 0.05, 0.10],
        }
    )
    forwards = pd.DataFrame(
        {"club": ["Inter"], "giocatore": ["Lautaro Martínez"], "partite": [15], "gol_assist": [9]}
    )
    return squad, candidates, forwards


def absences(rows):
    columns = ["club", "giocatore", "problema", "rientro", "rientro_stimato"]
    table = pd.DataFrame(rows, columns=columns)
    table["rientro_stimato"] = pd.to_datetime(table["rientro_stimato"])
    return table.assign(fonte="", aggiornato=pd.Timestamp("2026-12-11"))


def test_snapshot_joins_injuries_form_and_interest(parts):
    squad, candidates, forwards = parts
    out = absences([["Inter", "Hakan Calhanoglu", "flessori", "", "2026-12-22"]])
    snap = watchlist.snapshot(squad, candidates, forwards, out, pd.Timestamp("2026-12-17"))
    snap = snap.set_index("tm_id")
    assert list(snap.index) == [1, 2, 3, 9]
    assert (snap["settimana"] == "2026-12-14").all()  # Monday of that week
    assert snap.at[2, "indisponibile"] == "flessori" and snap.at[2, "rientro"] == "2026-12-22"
    assert snap.at[1, "gol_assist"] == 9 and np.isnan(snap.at[3, "gol_assist"])
    assert snap.at[3, "probabilita"] == 0.05 and snap.at[3, "club_interessato"] == "Juventus"
    assert snap.at[3, "club_interessati"] == 2 and snap.at[1, "club_interessati"] == 0


def test_same_week_replaces_and_changes_are_described(parts, tmp_path):
    squad, candidates, forwards = parts
    first = watchlist.snapshot(squad, candidates, forwards, None, pd.Timestamp("2026-12-08"))
    history = watchlist.upsert(None, first)
    history = watchlist.upsert(history, first)
    assert len(history) == 4

    later_forwards = forwards.assign(partite=16, gol_assist=11)
    out = absences([["Inter", "Hakan Çalhanoğlu", "flessori", "", "2026-12-22"]])
    later = watchlist.snapshot(
        squad, candidates.assign(probabilita=[0.02, 0.08, 0.10]), later_forwards, out,
        pd.Timestamp("2026-12-15"),
    )  # fmt: skip
    history = watchlist.upsert(history, later)
    history.to_csv(tmp_path / "h.csv", index=False)
    history = watchlist.read(tmp_path / "h.csv")
    notes = watchlist.changes(history, [1, 2, 3, 9, 42]).set_index("tm_id")["novita"]
    assert notes[1] == "+2 gol+assist in 1 partita"
    assert notes[2] == "ora indisponibile fino al 22/12"
    assert notes[3] == "probabilità d'acquisto 5.0% → 8.0%"
    assert notes[9] == "nessuna novità"
    assert 42 not in notes.index
