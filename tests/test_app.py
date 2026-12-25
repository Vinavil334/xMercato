"""Smoke tests of the site, run headless with Streamlit's own test harness."""

import importlib.util
import os
import re
import sys
from pathlib import Path

import pandas as pd
import pytest

pytest.importorskip("streamlit")
import streamlit as st  # noqa: E402
from streamlit.testing.v1 import AppTest  # noqa: E402

from xmercato.ingest import football_data  # noqa: E402
from xmercato.recommend import careers  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
APP, MARKET = ROOT / "app", ROOT / "mercato"
MAIN = APP / "streamlit_app.py"
ORIGINAL_LOAD = football_data.load_results
TAG = careers.latest_tag(MARKET)


def _offline(source):
    if str(source).startswith("http"):
        raise ConnectionError("no network in tests")
    return ORIGINAL_LOAD(source)


@pytest.fixture(autouse=True)
def _no_network(monkeypatch):
    """No downloads, and no reload of the package, which would undo the monkeypatching."""
    package = ROOT / "src" / "xmercato"
    stamp = max(p.stat().st_mtime for p in package.rglob("*.py"))
    monkeypatch.setattr(sys, "_xmercato_stamp", stamp, raising=False)
    monkeypatch.setattr(football_data, "load_results", _offline)
    monkeypatch.setattr(football_data, "load_matches", _offline)
    st.cache_data.clear()


@pytest.fixture
def season(monkeypatch):
    """Every download gets the first half of the bundled season."""
    half = ORIGINAL_LOAD(football_data.SAMPLE_SEASON).iloc[:190]
    asked = []

    def fake(source):
        asked.append(str(source))
        return half.copy()

    monkeypatch.setattr(football_data, "load_matches", fake)
    return asked


def _open(page: str, **query: str) -> AppTest:
    at = AppTest.from_file(str(APP / page), default_timeout=120)
    for key, value in query.items():
        at.query_params[key] = value
    at.run()
    assert not at.exception
    return at


def _html(at: AppTest) -> str:
    return " ".join(h.proto.body for h in at.get("html"))


def _text(at: AppTest) -> str:
    return re.sub(r"<style>.*?</style>|<[^>]+>", " ", _html(at), flags=re.S)


def _points(at: AppTest) -> dict[str, float]:
    """The final points the table of the league shows, by club."""
    table = _html(at).split('class="x-league"', 1)[1]
    rows = re.findall(r'class="t".*?<span>([^<]+)</span>.*?class="n e"[^>]*>(\d+)', table, re.S)
    return {club: float(points) for club, points in rows}


def test_home_shows_the_title_race_and_every_club():
    at = _open("streamlit_app.py")
    html = _html(at)
    if (ROOT / "previsioni" / "classifica_prevista.csv").exists():
        odds = [int(x) for x in re.findall(r"<b>(\d+)%</b>", html.split('class="x-race', 1)[1])]
        assert odds == sorted(odds, reverse=True) and 80 <= sum(odds) <= 102
    if TAG:
        assert html.split('class="x-teams"', 1)[1].split("</div>")[0].count("<a ") == 20
    assert "x-foot" in html


@pytest.mark.parametrize(
    "page",
    ["classifica", "partite", "squadre", "giocatori", "fantacalcio", "fai_il_ds", "metodo"],
)
def test_every_page_opens_in_both_languages(page):
    italian, english = _text(_open(f"{page}.py")), _text(_open(f"{page}.py", lang="en"))
    assert italian.strip() and italian != english


def test_old_addresses_lead_to_pages_that_exist():
    spec = importlib.util.spec_from_file_location("main_app", MAIN)
    main_app = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(main_app)
    assert set(main_app.MOVED.values()) <= {*main_app.PAGES, "metodo"}
    assert not set(main_app.MOVED) & set(main_app.PAGES)
    assert all((APP / file).exists() for file, _ in main_app.PAGES.values())


def test_table_and_a_result_decided_by_the_visitor(season):
    at = _open("classifica.py")
    before = _points(at)
    assert len(before) == 20
    pair = tuple(at.selectbox[0].options[0].split(" – "))
    at.selectbox[0].set_value(pair)
    at.number_input[0].set_value(4)
    at.button[0].click().run()
    assert not at.exception
    assert at.session_state["pins_I1"] == {pair: (4, 0)}
    assert _points(at)[pair[0]] >= before[pair[0]]
    remove = next(b for b in at.button if b.key and b.key.startswith("pin_"))
    remove.click().run()
    assert at.session_state["pins_I1"] == {} and _points(at) == before


def test_home_and_league_page_agree(season):
    league = re.search(r"Favorita per il titolo: ([\w ]+), (\d+%)", _text(_open("classifica.py")))
    home = _html(_open("streamlit_app.py")).split('class="x-race', 1)[1]
    assert league.groups() == re.search(r"<b>([^<]+)</b><b>(\d+%)</b>", home).groups()


def test_says_when_the_results_may_be_old():
    if not (ROOT / "previsioni" / "verifica.csv").exists():
        pytest.skip("no saved results")
    assert _open("classifica.py").info


def test_other_leagues_are_simulated_too(season):
    at = _open("classifica.py", campionato="premier")
    assert any(url.endswith("/E0.csv") for url in season)
    assert len(_points(at)) == 20


def test_any_match_can_be_predicted(season):
    teams = sorted(set(ORIGINAL_LOAD(football_data.SAMPLE_SEASON)["home"]))
    at = _open("partite.py", casa=teams[3], trasferta=teams[7])
    assert [at.selectbox[1].value, at.selectbox[2].value] == [teams[3], teams[7]]
    at.selectbox[2].set_value(teams[8]).run()
    assert not at.exception and teams[8] in _text(at)


def test_method_page_counts_the_hits():
    if not (ROOT / "previsioni" / "verifica.csv").exists():
        pytest.skip("no verified matches")
    games = pd.read_csv(ROOT / "previsioni" / "verifica.csv", dtype=str)
    right = (games["esito"] == games["previsto"]).mean()
    bars = _html(_open("metodo.py")).split('class="x-bars"', 1)[1]
    assert re.search(r"<b>(\d+)%</b>", bars)[1] == f"{100 * right:.0f}"


@pytest.mark.skipif(TAG is None, reason="no market files")
class TestMarketPages:
    def test_a_player_from_the_link(self):
        players, _ = careers.app_players(MARKET, TAG)
        best = players.sort_values("valore").iloc[-1]
        at = _open("giocatori.py", id=str(int(best["tm_id"])))
        text = _text(at)
        assert best["giocatore"] in text and "Chi gioca come lui" in text
        other = next(b for b in at.selectbox if (b.key or "").startswith("con_"))
        same = players[(players["slot"] == best["slot"]) & (players["tm_id"] != best["tm_id"])]
        other.set_value(int(same["tm_id"].iloc[0])).run()
        assert not at.exception

    def test_an_unknown_player_opens_the_search(self):
        assert "Cerca un giocatore" in _text(_open("giocatori.py", id="0"))

    def test_the_undervalued_can_be_filtered_to_nobody(self):
        at = _open("giocatori.py")
        assert not at.info
        at.slider[0].set_value(17).run()
        assert not at.exception and at.info

    def test_a_lineup_from_the_link(self):
        squad = pd.read_csv(MARKET / f"rosa_{TAG}.csv").dropna(subset=["tm_id"])
        ids = squad.groupby("slot").head(3)["tm_id"].astype(int)
        at = _open("fantacalcio.py", rosa=",".join(map(str, ids)))
        assert sorted(at.multiselect[0].value) == sorted(ids)

    def test_a_season_as_sporting_director(self, season):
        at = _open("fai_il_ds.py")
        at.multiselect[1].select(at.multiselect[1].options[-1]).run()
        next(b for b in at.button if b.key == "ds_play").click().run()
        assert not at.exception
        assert "Senza le tue mosse" in _text(at)

    def test_buying_beyond_the_budget_is_refused(self, season):
        at = _open("fai_il_ds.py")
        for option in at.multiselect[1].options[:4]:
            at.multiselect[1].select(option)
        at.run()
        assert at.error and next(b for b in at.button if b.key == "ds_play").disabled


def test_package_is_reloaded_when_its_sources_change(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("main_app", MAIN)
    main_app = importlib.util.module_from_spec(spec)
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
    assert main_app.fresh_package() and "xmercato.share_card" not in sys.modules
    import xmercato.share_card  # noqa: F401, F811

    assert not main_app.fresh_package() and "xmercato.share_card" in sys.modules
    os.utime(package / "a.py", (1e9, 2e9))
    assert main_app.fresh_package()
