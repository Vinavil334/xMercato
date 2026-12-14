import json

import pandas as pd
import pytest

from xmercato import cli


def _files(tmp_path, last_result, saved):
    history = pd.DataFrame(
        {"date": ["2026-11-30", last_result], "home": ["A", "B"], "away": ["B", "A"],
         "home_goals": [1, 0], "away_goals": [0, 0], "season": [2026, 2026]}
    )  # fmt: skip
    for col in ("home_xg", "away_xg", "odds_home", "odds_draw", "odds_away", "odds_source"):
        history[col] = float("nan")
    path = tmp_path / "storico.csv"
    history.to_csv(path, index=False)
    folder = tmp_path / "mercato"
    folder.mkdir()
    (folder / "info_gennaio_2027.json").write_text(json.dumps({"risultati_al": saved}))
    return ["mercato", "nuovi-risultati", "--storico", str(path), "--cartella", str(folder)]


def test_new_results_pass_the_gate(tmp_path):
    cli.main(_files(tmp_path, "2026-12-14", "2026-12-07"))  # no exit: go on


def test_no_new_results_stop(tmp_path):
    with pytest.raises(SystemExit) as stop:
        cli.main(_files(tmp_path, "2026-12-07", "2026-12-07"))
    assert stop.value.code == 1
