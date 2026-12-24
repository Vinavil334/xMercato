"""Smoke tests of the market page."""

import re
from pathlib import Path

import pandas as pd
import pytest

pytest.importorskip("streamlit")
import streamlit as st  # noqa: E402
from streamlit.testing.v1 import AppTest  # noqa: E402

from xmercato.recommend import careers  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
MARKET, PAGE = ROOT / "mercato", str(ROOT / "app" / "squadre.py")
TAG = careers.latest_tag(MARKET)
pytestmark = pytest.mark.skipif(TAG is None, reason="no market files")


def _open(club: str | None = None) -> AppTest:
    at = AppTest.from_file(PAGE, default_timeout=60)
    if club:
        at.query_params["squadra"] = club
    at.run()
    assert not at.exception
    return at


def _html(at: AppTest) -> str:
    return " ".join(h.proto.body for h in at.get("html"))


def test_choosing_a_club_shows_its_needs_and_names():
    at = _open()
    assert 'class="x-needs"' not in _html(at)
    at.selectbox[0].set_value("Napoli").run()
    assert not at.exception
    needs = _html(at).split('class="x-needs"', 1)[1]
    chances = [float(x.replace(",", ".")) for x in re.findall(r"<em>([\d,]+)%", needs)]
    assert 3 < len(chances) <= 12 and chances[:4] == sorted(chances[:4], reverse=True)


def test_every_club_opens():
    for club in pd.read_csv(MARKET / f"rosa_{TAG}.csv")["club"].unique():
        assert 'class="x-needs"' in _html(_open(club)), club


def test_every_role_and_a_spending_limit():
    at = _open("Juventus")
    role = at.selectbox[1]
    assert len(role.options) == 8
    role.set_value("POR").run()
    assert not at.exception
    at.slider[0].set_value(1.0).run()
    assert not at.exception


def test_injured_players_are_listed():
    if pd.Timestamp.today() > pd.Timestamp("2027-02-15"):
        pytest.skip("Locatelli's expected return has passed")
    row = next(r for r in _html(_open("Juventus")).split("<tr") if "Manuel Locatelli" in r)
    assert "rientro" in row


def test_deals_appear_once_there_are_some():
    path = MARKET / f"operazioni_{TAG}.csv"
    before = path.read_bytes() if path.exists() else None
    clubs = pd.read_csv(MARKET / f"rosa_{TAG}.csv")["club"].unique()
    pd.DataFrame(
        {
            "data": ["2027-01-05", "2027-01-08"],
            "giocatore": ["Uno", "Due"],
            "tm_id": [None, None],
            "da": ["Chelsea", clubs[0]],
            "a": [clubs[1], "Al-Hilal"],
            "tipo": ["definitivo", "prestito"],
            "costo_mln": [20.0, None],
            "valore_mln": [18.0, 25.0],
            "premio": [0.11, None],
            "prezzo": ["prezzo giusto", ""],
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
        assert "Le ultime operazioni" in _html(_open())
        assert "Le operazioni fatte" in _html(_open(clubs[1]))
    finally:
        if before is None:
            path.unlink()
        else:
            path.write_bytes(before)
        st.cache_data.clear()
