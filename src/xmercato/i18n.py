"""Italian or English for the app's text.

The app is written in Italian. ``t(text)`` returns the English version from ``EN`` when
the visitor chose English, else the text itself; a string with no translation stays in
Italian, so a page is never broken by a missing entry. Placeholders use ``str.format``:
``t("Risultati al {data}", data="14/12")``.

The choice lives in the session (``lang``) and in the link (``?lang=en``), so it carries
from page to page and can be shared.
"""

from __future__ import annotations

import re

import streamlit as st

from xmercato.i18n_en import EN

LANGS = {"it": "IT", "en": "EN"}
KEY = "lang"


def lang() -> str:
    if KEY not in st.session_state:
        asked = st.query_params.get(KEY, "it")
        st.session_state[KEY] = asked if asked in LANGS else "it"
    return st.session_state[KEY]


def english() -> bool:
    return lang() == "en"


def _ordinals(text: str) -> str:
    """English translations write every ordinal as "{n}th": fix 1st, 2nd, 3rd, 21st…"""

    def suffix(match: re.Match) -> str:
        n = int(match.group(1))
        end = "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
        return f"{n}{end}"

    return re.sub(r"\b(\d+)th\b", suffix, text)


def t(text: str, **values) -> str:
    if not english():
        return text.format(**values) if values else text
    out = EN.get(text, text)
    return _ordinals(out.format(**values)) if values else out


def _change(to: str) -> None:
    st.session_state[KEY] = to
    if to == "it":
        st.query_params.pop(KEY, None)
    else:
        st.query_params[KEY] = to


def switch() -> None:
    """The button to the other language."""
    current = lang()
    if current != "it":
        st.query_params[KEY] = current
    other = next(k for k in LANGS if k != current)
    names = {"it": "Leggi in italiano", "en": "Read in English"}
    st.button(LANGS[other], key="lang_choice", on_click=_change, args=(other,), help=names[other])
