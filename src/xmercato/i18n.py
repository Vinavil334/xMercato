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


def _changed() -> None:
    choice = st.session_state.get("lang_choice") or "it"
    st.session_state[KEY] = choice
    if choice == "it":
        st.query_params.pop(KEY, None)
    else:
        st.query_params[KEY] = choice


def switch() -> None:
    """The IT / EN control, top right of every page."""
    current = lang()
    if current != "it":
        st.query_params[KEY] = current
    right = st.container(horizontal=True, horizontal_alignment="right")
    right.segmented_control(
        "Lingua",
        list(LANGS),
        format_func=LANGS.get,
        default=current,
        key="lang_choice",
        on_change=_changed,
        label_visibility="collapsed",
    )


def italian_only() -> None:
    """Note shown in English on the pages that are not translated yet."""
    if english():
        st.caption(":material/translate: This page is only available in Italian for now.")


def tr_frame(frame):
    """The table with its column names translated (index name too)."""
    if not english():
        return frame
    out = frame.rename(columns=lambda c: t(c) if isinstance(c, str) else c)
    if isinstance(out.index.name, str):
        out.index.name = t(out.index.name)
    return out


def tr_config(config: dict) -> dict:
    """A ``column_config`` keyed by translated column names, as ``tr_frame`` gives them."""
    return (
        {t(k) if isinstance(k, str) else k: v for k, v in config.items()} if english() else config
    )
