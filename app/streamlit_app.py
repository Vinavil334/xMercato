"""xMercato: menu, home page and the addresses of the site.

Run with ``uv run streamlit run app/streamlit_app.py``. The pages only show things: the
modelling lives in the ``xmercato`` package, the page elements in ``xmercato.site``.
"""

from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PACKAGE = HERE.parent / "src" / "xmercato"


def fresh_package() -> bool:
    """Drop the ``xmercato`` modules from memory when their source files changed.

    The deployed app pulls new commits without restarting. Streamlit re-runs the page
    scripts but keeps the package modules it imported first, so a page could call a
    function that no longer has the arguments it expects. Comparing the newest source
    file time with the one seen last makes the next imports read the new code (also on
    the first run of a process, which costs one import). Returns True if it dropped them.
    """
    files = list(PACKAGE.rglob("*.py")) if PACKAGE.is_dir() else []
    stamp = max((p.stat().st_mtime for p in files), default=0.0)
    if getattr(sys, "_xmercato_stamp", None) == stamp:
        return False
    for name in [n for n in sys.modules if n == "xmercato" or n.startswith("xmercato.")]:
        del sys.modules[name]
    sys._xmercato_stamp = stamp
    return True


fresh_package()
try:
    import xmercato  # noqa: F401
except ModuleNotFoundError:  # running from a checkout where the package is not installed
    sys.path.insert(0, str(PACKAGE.parent))

import streamlit as st  # noqa: E402

from xmercato import i18n  # noqa: E402
from xmercato.i18n import t  # noqa: E402
from xmercato.site import clubs, data, ui  # noqa: E402

PAGES = {
    "classifica": ("classifica.py", "Campionato"),
    "partite": ("partite.py", "Partite"),
    "mercato": ("squadre.py", "Mercato"),
    "giocatori": ("giocatori.py", "Giocatori"),
    "fantacalcio": ("fantacalcio.py", "Fantacalcio"),
    "fai-il-ds": ("fai_il_ds.py", "Fai il DS"),
}
# Addresses of the pages the site used to have, and where their content is now.
MOVED = {
    "previsioni": "metodo",
    "quanto-ci-azzecca": "metodo",
    "marcatori": "partite",
    "pronostico": "partite",
    "mercato-live": "mercato",
    "report": "mercato",
    "sottovalutati": "giocatori",
    "sostituto": "giocatori",
    "confronto": "giocatori",
    "osservati": "giocatori",
    "simulatore": "fai-il-ds",
    "indovina": "fai-il-ds",
    "squadra-a-budget": "fai-il-ds",
}


def needs_by_club(tag: str) -> dict[str, str]:
    """What each club looks for first, in a few words."""
    needs = data.read("fabbisogni", tag)
    first = needs.sort_values("rango").drop_duplicates("club").sort_values("club")
    return {r.club: t("Cerca: {ruolo}", ruolo=ui.slot(r.slot).lower()) for r in first.itertuples()}


def home() -> None:
    now, tag = data.today_table(), data.market_tag()
    if len(now):
        won = ui.hundredths(now["p_scudetto"])
        club, n = won.index[0], int(won.iloc[0])
        name = club if i18n.english() else clubs.the(club)
        ui.show(
            ui.head(
                t(
                    "Cento campionati. {squadra} ne vince {n}.",
                    squadra=name[0].upper() + name[1:],
                    n=n,
                )
            )
            + ui.hundred(now["p_scudetto"])
            + '<p class="x-lead" style="padding-top:1.6rem">'
            + ui.esc(
                t(
                    "Ogni quadrato è questa Serie A giocata fino in fondo dal nostro modello, a "
                    "partire dai risultati veri fino al {data}, con i colori di chi la vince.",
                    data=ui.day(
                        data.info(tag).get("risultati_al", now["data"].iloc[0])
                        if tag
                        else now["data"].iloc[0]
                    ),
                )
            )
            + " "
            + ui.link("classifica", ui.esc(t("Guarda tutta la classifica")))
            + "</p>"
        )
    if tag:
        ui.show(
            ui.section(
                t("Scegli la tua squadra"),
                t("Dove è scoperta e chi potrebbe arrivare a gennaio."),
            )
            + ui.club_grid(needs_by_club(tag))
        )
        games = data.week(tag).games
        if len(games):
            rows = [
                {
                    "home": g.home, "away": g.away, "odds": (g.p_home, g.p_draw, g.p_away),
                    "when": ui.kickoff(g.utc),
                }
                for g in games.head(5).itertuples()
            ]  # fmt: skip
            ui.show(
                ui.section(t("{n}ª giornata", n=int(games["giornata"].iloc[0])))
                + ui.games(rows)
                + f'<p class="x-lead" style="margin-top:1.6rem">{ui.link("partite", ui.esc(t("Tutte le partite, con chi può segnare")))}</p>'
            )


def menu(pages: dict[str, st.Page], start: st.Page, here: str) -> None:
    with st.container(key="x_nav", horizontal=True, vertical_alignment="center"):
        with st.container(key="x_home", width="content"):
            st.page_link(start, label="xMercato")
        for url, (_, title) in PAGES.items():
            with st.container(key=f"x_to_{url}", width="content"):
                st.page_link(pages[url], label=t(title))
        with st.container(key="x_lang", width="content"):
            i18n.switch()
    if here:
        st.html(
            f"<style>.st-key-x_to_{here} p {{ text-decoration: underline; "
            "text-decoration-thickness: 3px !important; text-underline-offset: 0.35em; }</style>"
        )


def moved(url: str, to: st.Page) -> st.Page:
    """An old address that opens the page where its content went, for the same player or club."""

    def go() -> None:
        query = st.query_params.to_dict()
        if "ids" in query:
            query["id"] = query.pop("ids").split(",")[0]
        st.switch_page(to, query_params=query)

    return st.Page(go, title="xMercato", url_path=url)


def main() -> None:
    st.set_page_config(page_title="xMercato", page_icon=ui.ICON, layout="wide")
    i18n.lang()
    pages = {
        url: st.Page(str(HERE / file), title=f"{t(title)} · xMercato", url_path=url)
        for url, (file, title) in {**PAGES, "metodo": ("metodo.py", "Come funziona")}.items()
    }
    start = st.Page(home, title="xMercato", default=True)
    old = [moved(url, pages[to]) for url, to in MOVED.items()]
    current = st.navigation([start, *pages.values(), *old], position="hidden")
    data.refresh_on_new_data()
    ui.start()
    if current.url_path not in MOVED:
        menu(pages, start, current.url_path)
    current.run()
    ui.foot()


if __name__ == "__main__":
    main()
