"""Smoke tests for the Streamlit app, run headless with Streamlit's own test harness."""

from pathlib import Path

import pandas as pd
import pytest

pytest.importorskip("streamlit")
import streamlit as st  # noqa: E402
from streamlit.testing.v1 import AppTest  # noqa: E402

from xmercato.ingest import football_data  # noqa: E402

APP = str(Path(__file__).resolve().parents[1] / "app" / "streamlit_app.py")
CLASSIFICA = str(Path(APP).with_name("classifica.py"))
SAMPLE = "2025/26 (completa, inclusa nell'app)"


def _offline(source):
    if str(source).startswith("http"):
        raise ConnectionError("no network in tests")
    return ORIGINAL_LOAD(source)


ORIGINAL_LOAD = football_data.load_results
MARKET = Path(__file__).resolve().parents[1] / "mercato"


@pytest.fixture(autouse=True)
def _package_already_fresh(monkeypatch):
    """The app drops the package modules the first time it runs in a process, which would
    undo the tests' monkeypatching: mark the sources as already seen."""
    import sys

    package = Path(APP).parents[1] / "src" / "xmercato"
    stamp = max(p.stat().st_mtime for p in package.rglob("*.py"))
    monkeypatch.setattr(sys, "_xmercato_stamp", stamp, raising=False)


@pytest.fixture
def app(monkeypatch):
    # The app downloads seasons from football-data.co.uk: in tests every download fails,
    # so the app falls back to the bundled season and to the one-season model.
    monkeypatch.setattr(football_data, "load_results", _offline)
    st.cache_data.clear()
    at = AppTest.from_file(CLASSIFICA, default_timeout=60)
    at.run()
    # Work on the bundled season so the tests never touch the network.
    at.sidebar.radio[0].set_value(SAMPLE).run()
    assert not at.exception
    return at


def _table(at, title):
    """The league table (it has a "PG" column) or the table of changes (it does not)."""
    assert title in [h.value for h in at.subheader]
    frames = [frame.value for frame in at.dataframe]
    wanted = title == "Classifica finale prevista"
    return next(
        f
        for f in frames
        if ("PG" in f.columns) == wanted and "Squadra" in [*f.columns, f.index.name]
    )


def test_loads_and_shows_twenty_teams(app):
    table = _table(app, "Classifica finale prevista")
    assert len(table) == 20
    assert table["Scudetto"].sum() == pytest.approx(100, abs=0.01)
    assert "Cosa cambia" not in [h.value for h in app.subheader]


def test_strength_scenario_shows_changes(app):
    before = _table(app, "Classifica finale prevista").set_index("Squadra")
    app.multiselect(key="mod_teams").set_value(["Roma"]).run()
    app.slider(key="gf_Roma").set_value(30).run()
    assert not app.exception
    after = _table(app, "Classifica finale prevista").set_index("Squadra")
    assert after.loc["Roma", "Punti attesi"] > before.loc["Roma", "Punti attesi"]
    changes = _table(app, "Cosa cambia")
    assert changes.index[0] == "Roma"
    assert changes.loc["Roma", "Punti attesi"] > 0


def test_fixed_result_and_reset(app):
    # The selectbox shows "Home – Away" but holds the (home, away) pair.
    pair = tuple(app.selectbox[0].options[0].split(" – "))
    app.selectbox[0].set_value(pair)
    app.number_input[1].set_value(4)
    app.button[1].click().run()
    assert not app.exception
    assert app.session_state["fixed"] == {pair: (0, 4)}
    assert "Cosa cambia" in [h.value for h in app.subheader]

    app.button[0].click().run()  # "Azzera"
    assert not app.exception
    assert app.session_state["fixed"] == {}
    assert "Cosa cambia" not in [h.value for h in app.subheader]


def test_uses_the_previous_seasons_when_available(monkeypatch):
    # Pretend the two previous seasons are online (the bundled one stands in for both).
    monkeypatch.setattr(
        football_data, "load_results", lambda source: ORIGINAL_LOAD(football_data.SAMPLE_SEASON)
    )
    st.cache_data.clear()
    at = AppTest.from_file(CLASSIFICA, default_timeout=60)
    at.run()
    at.sidebar.radio[0].set_value(SAMPLE).run()
    assert not at.exception
    assert not [w.value for w in at.warning if "stagioni precedenti" in w.value]
    assert len(_table(at, "Classifica finale prevista")) == 20


def test_falls_back_to_one_season(app):
    assert [w.value for w in app.warning if "stagioni precedenti" in w.value]


def test_injuries_in_the_season_in_progress(monkeypatch):
    today = pd.Timestamp.today()
    season_start = today.year if today.month >= 7 else today.year - 1
    if not list(MARKET.glob(f"rosa_gennaio_{season_start + 1}.csv")):
        pytest.skip("no market files for the season in progress")
    # The first 110 games of the bundled season stand in for every downloaded season.
    sample = ORIGINAL_LOAD(football_data.SAMPLE_SEASON)
    monkeypatch.setattr(football_data, "load_results", lambda source: sample.head(110))
    st.cache_data.clear()
    at = AppTest.from_file(CLASSIFICA, default_timeout=120)
    at.run()
    assert not at.exception
    assert [t.label for t in at.toggle] == ["Conta gli infortuni"]
    effect = [d.value for d in at.dataframe if "Assenti" in d.value.columns]
    assert effect and (effect[0]["Gol fatti"] <= 0).all()
    at.toggle[0].set_value(False).run()
    assert not [d for d in at.dataframe if "Assenti" in d.value.columns]


def test_previsioni_page_counts_hits():
    page = str(Path(APP).with_name("previsioni.py"))
    at = AppTest.from_file(page, default_timeout=60).run()
    assert not at.exception
    if not (Path(APP).parents[1] / "previsioni" / "verifica.csv").exists():
        return
    import re

    html = " ".join(h.proto.body for h in at.get("html"))
    hit = re.search(r"azzeccato</p><p class=\"xm-card-value\">(\d+)%", html)
    assert hit and int(hit.group(1)) > 20


def test_giocatore_page_opens_a_player():
    page = str(Path(APP).with_name("giocatore.py"))
    at = AppTest.from_file(page, default_timeout=60).run()
    assert not at.exception
    if not list(MARKET.glob("carriere_*.csv")):
        assert at.error
        return
    squad = pd.read_csv(sorted(MARKET.glob("rosa_*.csv"))[-1]).dropna(subset=["tm_id"])
    at = AppTest.from_file(page, default_timeout=60)
    at.query_params["id"] = str(int(squad["tm_id"].iloc[0]))
    at.run()
    assert not at.exception
    assert squad["giocatore"].iloc[0] in " ".join(h.proto.body for h in at.get("html"))


def test_confronto_page_draws_a_radar():
    page = str(Path(APP).with_name("confronto.py"))
    at = AppTest.from_file(page, default_timeout=60).run()
    assert not at.exception
    if not list(MARKET.glob("carriere_*.csv")):
        assert at.error
        return
    squad = pd.read_csv(sorted(MARKET.glob("rosa_*.csv"))[-1]).dropna(subset=["tm_id"])
    forward = int(squad.loc[squad["slot"] == "ATT", "tm_id"].iloc[0])
    at.multiselect[0].select(forward).run()
    assert not at.exception
    assert len(at.dataframe) == 1


def test_simulatore_moves_a_player(monkeypatch):
    if not list(MARKET.glob("carriere_*.csv")):
        pytest.skip("no market files")
    # Every season download gets the first half of the bundled one.
    sample = ORIGINAL_LOAD(football_data.SAMPLE_SEASON).iloc[:190]  # half a season to play
    monkeypatch.setattr(football_data, "load_results", lambda source: sample.copy())
    st.cache_data.clear()
    page = str(Path(APP).with_name("simulatore.py"))
    at = AppTest.from_file(page, default_timeout=120).run()
    assert not at.exception
    at.selectbox[0].set_value("Inter").run()
    squad = pd.read_csv(sorted(MARKET.glob("rosa_*.csv"))[-1])
    buy = int(squad.loc[(squad["club"] == "Napoli") & (squad["slot"] == "ATT"), "tm_id"].iloc[0])
    at.multiselect[1].select(buy).run()
    assert not at.exception
    frames = [f.value for f in at.dataframe]
    assert any("Priorità dopo" in f.columns for f in frames)
    if at.warning:
        return
    touched = next(f for f in frames if "Differenza punti" in f.columns)
    change = touched.set_index("Squadra")["Differenza punti"]
    assert change["Inter"] > 0 > change["Napoli"]


def test_sottovalutati_page_lists_players():
    page = str(Path(APP).with_name("sottovalutati.py"))
    at = AppTest.from_file(page, default_timeout=60).run()
    assert not at.exception
    if list(MARKET.glob("carriere_*.csv")):
        assert len(at.dataframe) == 1


def test_osservati_page_keeps_the_list_in_the_link():
    page = str(Path(APP).with_name("osservati.py"))
    history = MARKET / "osservati_settimane.csv"
    at = AppTest.from_file(page, default_timeout=60)
    if history.exists():
        ids = pd.read_csv(history).drop_duplicates("tm_id")["tm_id"].head(2).astype(int)
        at.query_params["ids"] = ",".join(str(i) for i in ids)
    at.run()
    assert not at.exception
    if history.exists():
        assert at.multiselect[0].value == list(ids)
        assert "Novità della settimana" in at.dataframe[0].value.columns


def test_report_page_has_needs_and_image():
    page = str(Path(APP).with_name("report.py"))
    at = AppTest.from_file(page, default_timeout=60)
    at.query_params["squadra"] = "Juventus"
    at.run()
    assert not at.exception
    if list(MARKET.glob("candidati_*.csv")):
        assert at.selectbox[0].value == "Juventus"
        assert len(at.subheader) >= 1


def test_ds_game_plays_a_season(monkeypatch):
    monkeypatch.setattr(football_data, "load_results", _offline)
    st.cache_data.clear()
    at = AppTest.from_file(str(Path(APP).with_name("gioco_ds.py")), default_timeout=120).run()
    assert not at.exception
    if not list(MARKET.glob("rosa_*.csv")):
        return
    at.multiselect[1].select(at.multiselect[1].options[-1]).run()
    at.button[0].click().run()
    assert not at.exception
    assert [s.value for s in at.subheader] == ["Classifica finale della tua stagione"]


def test_guess_game_reveals_a_clue_on_a_wrong_answer():
    at = AppTest.from_file(str(Path(APP).with_name("gioco_indovina.py")), default_timeout=60).run()
    assert not at.exception
    if not list(MARKET.glob("carriere_*.csv")):
        return
    seen = len(at.markdown)
    answer = at.session_state["g_round"].answer
    names = at.session_state["g_round"].options
    wrong = next(o for o in names if o != answer)
    at.button(key=f"g_opt_{wrong}").click().run()
    assert not at.exception and len(at.markdown) == seen + 1


def test_budget_xi_game_needs_eleven_players(monkeypatch):
    monkeypatch.setattr(football_data, "load_results", _offline)
    st.cache_data.clear()
    at = AppTest.from_file(str(Path(APP).with_name("gioco_xi.py")), default_timeout=120).run()
    assert not at.exception
    if not list(MARKET.glob("carriere_*.csv")):
        return
    assert len(at.selectbox) == 11 and not at.subheader
    for i in range(11):
        at.selectbox[i].select_index(len(at.selectbox[i].options) - 1).run()
    assert not at.exception and [s.value for s in at.subheader] == ["Classifica attesa"]


def test_home_links_every_section():
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception
    assert [s.value for s in at.subheader] == ["Campionato", "Mercato", "Giocatori", "Giochi"]
    at.switch_page("gioco_indovina.py").run()
    assert not at.exception


def test_package_is_reloaded_when_its_sources_change(tmp_path, monkeypatch):
    import importlib.util
    import sys

    spec = importlib.util.spec_from_file_location("main_app", APP)
    main_app = importlib.util.module_from_spec(spec)
    monkeypatch.setattr(
        st, "navigation", lambda *a, **k: type("P", (), {"run": lambda self: None})()
    )
    monkeypatch.setattr(st, "set_page_config", lambda *a, **k: None)
    spec.loader.exec_module(main_app)
    package = tmp_path / "xmercato"
    package.mkdir()
    (package / "a.py").write_text("x = 1\n")
    monkeypatch.setattr(main_app, "PACKAGE", package)
    monkeypatch.setattr(sys, "_xmercato_stamp", None, raising=False)
    import xmercato.share_card  # noqa: F401

    # Later tests patch the modules imported so far: put them back at the end.
    loaded = {n: m for n, m in sys.modules.items() if n.split(".")[0] == "xmercato"}
    for name, module in loaded.items():
        monkeypatch.setitem(sys.modules, name, module)
    monkeypatch.setitem(sys.modules, "streamlit_app", sys.modules.get("streamlit_app", main_app))
    assert main_app.fresh_package() and "xmercato.share_card" not in sys.modules
    assert "streamlit_app" not in sys.modules  # it holds the old package
    import xmercato.share_card  # noqa: F401, F811

    assert not main_app.fresh_package() and "xmercato.share_card" in sys.modules
    import os

    os.utime(package / "a.py", (1e9, 2e9))
    assert main_app.fresh_package()


def test_mercato_live_page_lists_the_deals():
    from xmercato.recommend import careers

    page = str(Path(APP).with_name("operazioni.py"))
    tag = careers.latest_tag(MARKET)
    if tag is None:
        pytest.skip("no market files")
    path = MARKET / f"operazioni_{tag}.csv"
    before = path.read_bytes() if path.exists() else None
    clubs = pd.read_csv(MARKET / f"rosa_{tag}.csv")["club"].unique()
    pd.DataFrame(
        {
            "data": ["2027-01-05", "2027-01-08"],
            "giocatore": ["Uno", "Due"],
            "tm_id": [None, None],
            "da": ["Chelsea", clubs[0]],
            "a": [clubs[1], "Al-Hilal"],
            "tipo": ["definitivo", "definitivo"],
            "costo_mln": [20.0, 30.0],
            "valore_mln": [18.0, 25.0],
            "premio": [0.11, 0.2],
            "prezzo": ["prezzo giusto", "prezzo giusto"],
            "eta": [24.0, 29.0],
            "slot": ["ATT", "CC"],
            "posizione": ["Attaccante", "Centrocampista"],
            "ruolo_previsto": ["titolare", "titolare"],
            "buon_acquisto": [0.4, None],
            "fascia_riuscita": ["media", ""],
            "punti_a": [1.2, 0.0],
            "punti_da": [0.0, -0.8],
            "giudizio": ["Alza l'undici.", "Perde punti."],
            "fonte": ["", ""],
        }
    ).to_csv(path, index=False)
    try:
        st.cache_data.clear()
        at = AppTest.from_file(page, default_timeout=60).run()
        assert not at.exception
        assert len(at.dataframe) == 1  # per-club summary
        assert len(at.metric) >= 1
        at.selectbox[0].select(at.selectbox[0].options[1]).run()
        assert not at.exception
    finally:
        if before is None:
            path.unlink()
        else:
            path.write_bytes(before)
        st.cache_data.clear()


def test_sostituto_page_lists_cheaper_players_like_him():
    from xmercato.recommend import careers

    tag = careers.latest_tag(MARKET)
    if tag is None:
        pytest.skip("no market files")
    players, _ = careers.app_players(MARKET, tag)
    tm_id = int(players.sort_values("valore").iloc[-1]["tm_id"])
    at = AppTest.from_file(str(Path(APP).with_name("sostituto.py")), default_timeout=60)
    at.query_params["id"] = str(tm_id)
    at.run()
    assert not at.exception
    shown = at.dataframe[0].value
    assert len(shown) > 0
    assert "Somiglianza" in shown.columns


def test_confronto_page_takes_players_from_the_link():
    from xmercato.recommend import careers

    tag = careers.latest_tag(MARKET)
    if tag is None:
        pytest.skip("no market files")
    players, _ = careers.app_players(MARKET, tag)
    two = players[players["slot"] == "CC"].drop_duplicates("tm_id")["tm_id"].head(2).astype(int)
    at = AppTest.from_file(str(Path(APP).with_name("confronto.py")), default_timeout=60)
    at.query_params["ids"] = ",".join(str(t) for t in two)
    at.run()
    assert not at.exception
    assert at.multiselect[0].value == list(two)


def test_fantacalcio_page_builds_a_lineup():
    from xmercato.recommend import careers

    tag = careers.latest_tag(MARKET)
    if tag is None:
        pytest.skip("no market files")
    squad = pd.read_csv(MARKET / f"rosa_{tag}.csv").dropna(subset=["tm_id"])
    ids = squad.groupby("slot").head(3)["tm_id"].astype(int).tolist()
    at = AppTest.from_file(str(Path(APP).with_name("fanta.py")), default_timeout=60)
    at.query_params["rosa"] = ",".join(str(i) for i in ids)
    at.run()
    assert not at.exception
    assert len(at.tabs) == 4
    assert len(at.dataframe) >= 1  # at least the auction list


def test_other_leagues_are_simulated_too(monkeypatch):
    # The bundled Serie A season stands in for the Premier League download.
    asked = []

    def fake(source):
        asked.append(str(source))
        return ORIGINAL_LOAD(football_data.SAMPLE_SEASON)

    monkeypatch.setattr(football_data, "load_results", fake)
    sample = ORIGINAL_LOAD(football_data.SAMPLE_SEASON)
    soon = pd.DataFrame(
        {
            "date": [pd.Timestamp("2099-01-01")] * 2,
            "home": [sample["home"].iloc[0], sample["home"].iloc[1]],
            "away": [sample["away"].iloc[0], sample["away"].iloc[1]],
            "time": ["15:00", "17:30"],
        }
    )
    monkeypatch.setattr(football_data, "load_fixtures", lambda source, code: soon)
    st.cache_data.clear()
    at = AppTest.from_file(CLASSIFICA, default_timeout=60)
    at.query_params["campionato"] = "premier"
    at.run()
    assert not at.exception
    assert any(url.endswith("/E0.csv") for url in asked)
    table = _table(at, "Classifica finale prevista")
    assert "Titolo" in table.columns and len(table) == 20
    heads = " ".join(h.value for h in at.subheader)
    assert "Prossima giornata" not in heads and "Prossime partite" in heads


def test_quanto_ci_azzecca_page_shows_calibration_and_past_tests():
    at = AppTest.from_file(str(Path(APP).with_name("affidabilita.py")), default_timeout=60).run()
    assert not at.exception
    assert sum("Riferimento" in m.value for m in at.markdown) >= 5


def test_pages_switch_to_english_from_the_link(monkeypatch):
    monkeypatch.setattr(football_data, "load_results", _offline)
    st.cache_data.clear()
    at = AppTest.from_file(str(Path(APP).with_name("previsioni.py")), default_timeout=60)
    at.query_params["lang"] = "en"
    at.run()
    assert not at.exception
    page = " ".join(h.proto.body for h in at.get("html"))
    assert "Predictions put to the test" in page
    assert "Le previsioni alla prova" not in page


def test_marcatori_page_lists_likely_scorers():
    if not (Path(APP).parents[1] / "previsioni" / "prossima_giornata.csv").exists():
        pytest.skip("no next matchday")
    st.cache_data.clear()
    at = AppTest.from_file(str(Path(APP).with_name("marcatori.py")), default_timeout=60).run()
    assert not at.exception
    if at.dataframe:
        assert "Segna" in at.dataframe[0].value.columns
        at.selectbox[0].select_index(1).run()
        assert not at.exception
        assert len(at.dataframe) == 2


def test_pronostico_page_predicts_any_match(monkeypatch):
    monkeypatch.setattr(football_data, "load_results", _offline)
    st.cache_data.clear()
    at = AppTest.from_file(str(Path(APP).with_name("pronostico.py")), default_timeout=120)
    at.query_params["casa"] = "Inter"
    at.query_params["trasferta"] = "Milan"
    at.run()
    assert not at.exception
    assert at.selectbox[0].value == "Inter" and at.selectbox[1].value == "Milan"
    html = " ".join(h.proto.body for h in at.get("html"))
    assert "Inter – Milan" in html
    at.selectbox[1].set_value("Juventus").run()
    assert not at.exception
