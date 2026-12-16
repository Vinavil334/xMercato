"""The English version: every translation keeps the placeholders of its Italian original,
and every text the translated pages pass to ``t()`` has an English entry."""

import ast
import re
from pathlib import Path

from xmercato.i18n_en import EN

APP = Path(__file__).resolve().parents[1] / "app"
TRANSLATED = sorted(p.name for p in APP.glob("*.py"))
PLACEHOLDER = re.compile(r"{\w*}")


def _literals(path: Path) -> set[str]:
    found = set()
    for node in ast.walk(ast.parse(path.read_text())):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "t"
            and node.args
            and isinstance(node.args[0], ast.Constant)
            and isinstance(node.args[0].value, str)
        ):
            found.add(node.args[0].value)
    return found


def test_translations_keep_their_placeholders():
    for italian, english in EN.items():
        assert sorted(PLACEHOLDER.findall(italian)) == sorted(PLACEHOLDER.findall(english)), italian


def test_every_text_on_the_translated_pages_has_an_english_version():
    missing = {
        text
        for name in TRANSLATED
        if (APP / name).exists()
        for text in _literals(APP / name)
        if text not in EN
    }
    assert not missing


def test_t_falls_back_to_italian_and_fills_placeholders(monkeypatch):
    from xmercato import i18n

    monkeypatch.setattr(i18n, "english", lambda: True)
    assert i18n.t("Risultati al {data}", data="14/12") == "Results up to 14/12"
    assert i18n.t("Testo senza traduzione") == "Testo senza traduzione"
    monkeypatch.setattr(i18n, "english", lambda: False)
    assert i18n.t("Risultati al {data}", data="14/12") == "Risultati al 14/12"


def test_english_ordinals(monkeypatch):
    from xmercato import i18n

    monkeypatch.setattr(i18n, "english", lambda: True)
    monkeypatch.setitem(i18n.EN, "{n}° posto", "{n}th place")
    assert [i18n.t("{n}° posto", n=n) for n in (1, 2, 3, 4, 11, 12, 13, 21, 22)] == [
        "1st place", "2nd place", "3rd place", "4th place", "11th place", "12th place",
        "13th place", "21st place", "22nd place",
    ]  # fmt: skip
