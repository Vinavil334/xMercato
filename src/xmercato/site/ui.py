"""The pieces the pages are made of: HTML for what Streamlit has no element for.

The module of the design is the square: a season, a club, a tenth of a share. Colour is only
ever a club's (see ``clubs``); everything else is ink on a neutral page. The width of the
display type carries data too: a club's name is as wide as its chances.

Functions named after a piece return HTML; ``show`` puts it on the page. Text that comes from
data goes through ``esc``.
"""

from __future__ import annotations

from functools import cache
from html import escape as esc
from pathlib import Path

import numpy as np
import pandas as pd
import streamlit as st
from PIL import ImageFont

from xmercato import i18n
from xmercato.i18n import t
from xmercato.site import clubs

HERE = Path(__file__).parent
DISPLAY = HERE.parent / "fonts" / "Anybody.ttf"
ICON = str(HERE / "icon.png")
WEIGHT = 800
NARROW, WIDE = 50, 150  # the font's width axis
SLOTS = {
    "POR": "Portiere",
    "DC": "Difensore centrale",
    "TD": "Terzino destro",
    "TS": "Terzino sinistro",
    "CC": "Centrocampista",
    "TRQ": "Trequartista",
    "ALI": "Ala",
    "ATT": "Centravanti",
}


# ------------------------------------------------------------------------------- numbers


def num(x: float, digits: int = 0, sign: bool = False) -> str:
    """A number as the visitor's language writes it; "–" if missing."""
    if x is None or pd.isna(x):
        return "–"
    text = f"{x:{'+' if sign else ''},.{digits}f}"
    if float(text.replace(",", "")) == 0:
        text = text.lstrip("+-")
    text = text.replace("-", "−")
    return text if i18n.english() else text.translate(str.maketrans(",.", ".,"))


def pct(p: float) -> str:
    """A probability as a whole percentage; never a flat 0% or 100% for what can still happen."""
    if p is None or pd.isna(p):
        return "–"
    if 0 < p < 0.005:
        return "<1%"
    return ">99%" if 0.995 < p < 1 else f"{p:.0%}"


def money(x: float) -> str:
    """Millions of euros."""
    if x is None or pd.isna(x):
        return "–"
    return t("{x} mln", x=num(x, 1 if abs(x) < 10 and round(x, 1) % 1 else 0))


def place(n: int) -> str:
    """A finishing position: "3°", "3rd"."""
    return t("{n}°", n=n)


def day(value, year: bool = False) -> str:
    months = "gen feb mar apr mag giu lug ago set ott nov dic".split()
    if i18n.english():
        months = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
    d = pd.Timestamp(value)
    return f"{d.day} {months[d.month - 1]}" + (f" {d.year}" if year else "")


def kickoff(utc) -> str:
    """Italian day and time of a match."""
    when = pd.Timestamp(utc)
    when = (when.tz_localize("UTC") if when.tzinfo is None else when).tz_convert("Europe/Rome")
    names = "lun mar mer gio ven sab dom".split()
    if i18n.english():
        names = "Mon Tue Wed Thu Fri Sat Sun".split()
    return f"{names[when.weekday()]} {day(when)}, {when:%H:%M}"


def slot(code: str) -> str:
    return t(SLOTS.get(code, ""))


# ---------------------------------------------------------------------------------- page


@cache
def _css(stamp: float) -> str:
    return f"<style>{(HERE / 'style.css').read_text()}</style>"


def show(html: str) -> None:
    st.html(f'<div class="x">{html}</div>')


def start() -> None:
    """Style of the page; call once, first."""
    st.html(_css((HERE / "style.css").stat().st_mtime))


def href(page: str, **query) -> str:
    """Link to a page of the site that keeps the visitor's language."""
    if i18n.english():
        query["lang"] = "en"
    tail = "&".join(f"{k}={esc(str(v))}" for k, v in query.items())
    return f"/{page}" + (f"?{tail}" if tail else "")


def link(page: str, html: str, css: str = "", style: str = "", **query) -> str:
    return (
        f'<a href="{href(page, **query)}" target="_self" class="{css}" style="{style}">{html}</a>'
    )


def head(title: str, lead: str = "") -> str:
    lead = f'<p class="x-lead">{esc(lead)}</p>' if lead else ""
    return f'<div class="x-head"><h1 class="x-h1">{esc(title)}</h1>{lead}</div>'


def section(title: str, lead: str = "") -> str:
    lead = f'<p class="x-lead">{esc(lead)}</p>' if lead else ""
    return f'<h2 class="x-h2">{esc(title)}</h2>{lead}'


def note(text: str) -> str:
    return f'<p class="x-note" style="margin-top:1rem">{esc(text)}</p>'


def foot() -> None:
    how = link("metodo", esc(t("Come funziona e quanto ci prende")))
    show(
        '<footer class="x-foot x-bleed"><p>'
        + esc(t("Sono stime fatte da un modello, non consigli per scommettere."))
        + f"<br>{how}</p><p>"
        + esc(
            t(
                "Risultati: football-data.co.uk. Giocatori e valori: Transfermarkt. "
                "Marcatori: Football data provided by the Football-Data.org API."
            )
        )
        + "</p></footer>"
    )


# --------------------------------------------------------------------------------- pieces


def flag(club: str | None) -> str:
    return f'<i class="x-flag" style="background:{clubs.flag(club)}"></i>'


def _colors(club: str | None) -> str:
    ground = clubs.kit(club).ground
    return f"--c:{ground};--on:{clubs.text_on(ground)};--flag:{clubs.flag(club)}"


def stretch(share: float) -> str:
    """Type as wide as ``share`` (0 to 1) says."""
    return f"font-stretch:{NARROW + (WIDE - NARROW) * min(max(share, 0), 1):.0f}%"


@cache
def _advance(text: str, width: int) -> float:
    font = ImageFont.truetype(str(DISPLAY), 200)
    font.set_variation_by_axes([width, WEIGHT])
    return font.getlength(text) / 200


@cache
def fit(text: str, height: float = 0.2, tallest: float = 0.24) -> str:
    """CSS that makes ``text`` span its line: font size ``height`` of the line's width where the
    width axis allows it, larger or smaller where it does not."""
    room = 0.985
    for width in range(WIDE, NARROW - 1, -2):
        if _advance(text, width) * height <= room:
            size = min(room / _advance(text, width), tallest)
            break
    else:
        width, size = NARROW, room / _advance(text, NARROW)
    # The line is the page's width without its two margins.
    return f"font-stretch:{width}%;font-size:calc((100cqi - 2 * var(--gut)) * {size:.4f})"


def flood(title: str, club: str | None, lead: str = "") -> str:
    """Page header in the club's colours, the title as wide as the page."""
    lead = f'<p class="x-lead">{esc(lead)}</p>' if lead else ""
    return (
        f'<div class="x-bleed" style="{_colors(club)}"><div class="x-flood">'
        f'<h1 class="x-fit" style="{fit(title)}">{esc(title)}</h1>{lead}</div>'
        '<div class="x-band"></div></div>'
    )


def facts(items: list[tuple[str, str, str]]) -> str:
    """Figures in a row: (label, value, note)."""
    body = "".join(
        f"<div><dt>{esc(label)}</dt><dd><b>{esc(value)}</b><small>{esc(small)}</small></dd></div>"
        for label, value, small in items
    )
    return f'<dl class="x-facts" style="--k:{len(items)}">{body}</dl>'


def hundredths(shares: pd.Series, n: int = 100) -> pd.Series:
    """``shares`` (adding up to about 1) as whole numbers adding up to ``n``, largest first."""
    exact = shares / shares.sum() * n
    whole = np.floor(exact).astype(int)
    rest = (exact - whole).sort_values(ascending=False, kind="stable").index[: n - whole.sum()]
    whole[rest] += 1
    return whole[whole > 0].sort_values(ascending=False, kind="stable")


def champion_size(club: str, n: int, share: float) -> str:
    """Larger for who wins more, and never wider than a phone's line."""
    width = NARROW + (WIDE - NARROW) * share
    line = _advance(f"{club} {n}", round(width)) + 1.5  # with the flag and its gap
    return f"min({1.15 + 2.1 * share**0.6:.2f}rem, {88 / line:.1f}cqi)"


def hundred(shares: pd.Series) -> str:
    """A hundred seasons as squares, each in the colours of the club that wins it."""
    won = hundredths(shares)
    order = np.random.default_rng(11).permutation(100) * 9
    squares, k = "", 0
    for club, n in won.items():
        for _ in range(n):
            style = f"background:{clubs.flag(club)};--i:{order[k]}"
            squares += link("mercato", "", f"c{list(won.index).index(club)}", style, squadra=club)
            k += 1
    names = "".join(
        link(
            "mercato",
            f"{flag(club)}{esc(club)} <b>{n}</b>",
            f"c{i}",
            f"{stretch(n / won.iloc[0])};font-size:{champion_size(club, n, n / won.iloc[0])}",
            squadra=club,
        )
        for i, (club, n) in enumerate(won.items())
    )
    dim = "".join(
        f".x-season:has(.c{i}:hover) a:not(.c{i}){{opacity:.16}}" for i in range(len(won))
    )
    return (
        f'<style>{dim}</style><div class="x-season"><div class="x-hundred x-bleed">{squares}</div>'
        f'<div class="x-champs">{names}</div></div>'
    )


def club_grid(lines: dict[str, str]) -> str:
    """The clubs as coloured blocks, each with one line under its name."""
    return (
        '<div class="x-clubs">'
        + "".join(
            link(
                "mercato",
                f"<b>{esc(club)}</b><span>{esc(line)}</span>",
                style=_colors(club),
                squadra=club,
            )
            for club, line in lines.items()
        )
        + "</div>"
    )


def game(row: dict) -> str:
    """A match: ``home``, ``away``, ``odds`` (three), ``when``; ``sides`` two HTML notes."""
    home, away = row["home"], row["away"]
    colors = clubs.pair(home, away)
    parts = ""
    for club, p, color in zip(
        (home, None, away), row["odds"], (colors[0], "", colors[1]), strict=True
    ):
        style = f"flex:{p:.4f} 1 0"
        if club:
            style += f";--c:{color};--on:{clubs.text_on(color)};--flag:{clubs.flag(club)}"
        parts += f'<i style="{style}">{100 * p:.0f}</i>'
    label = t(
        "{home} {p1}%, pareggio {px}%, {away} {p2}%",
        home=home, away=away, **{k: f"{100 * p:.0f}" for k, p in zip(("p1", "px", "p2"), row["odds"], strict=True)},
    )  # fmt: skip
    sides = row.get("sides")
    sides = (
        f'<div class="x-sides"><div>{sides[0]}</div><div>{sides[1]}</div></div>' if sides else ""
    )
    return (
        f'<article class="x-game"><header><b>{esc(home)}</b><span>{esc(row.get("when", ""))}</span>'
        f'<b>{esc(away)}</b></header><div class="x-split" role="img" aria-label="{esc(label)}">'
        f"{parts}</div>{sides}</article>"
    )


def games(rows: list[dict]) -> str:
    return f'<div class="x-games">{"".join(game(r) for r in rows)}</div>'


def ten(share: float, club: str | None = None) -> str:
    """A share as ten squares, the last one filled in part."""
    share = 0 if pd.isna(share) else min(max(share, 0), 1)
    color = f"--c:{clubs.solid(club)}" if club else ""
    cells = "".join(f'<i style="--f:{min(max(share * 10 - k, 0), 1):.2f}"></i>' for k in range(10))
    return f'<span class="x-ten" style="{color}" role="img" aria-label="{share:.0%}">{cells}</span>'


def who(name: str, small: str = "", club: str | None = None, tm_id: float | None = None) -> str:
    """A player in a table: name (linked to his page), a line under it, his club's square."""
    text = f"<b>{esc(name)}</b>"
    if tm_id is not None and pd.notna(tm_id) and tm_id > 0:
        text = link("giocatori", text, id=int(tm_id))
    small = f"<small>{esc(small)}</small>" if small else ""
    return f'<div class="x-who">{flag(club) if club else ""}<div>{text}{small}</div></div>'


def table(heads: list[tuple[str, str]], rows: list[list[str]], mine: int | None = None) -> str:
    """``heads``: (label, css), css ``n`` for numbers and ``wide`` for columns dropped on a
    phone. ``rows``: cells already in HTML. ``mine``: index of the row to single out."""
    top = "".join(f'<th scope="col" class="{css}">{esc(label)}</th>' for label, css in heads)
    body = "".join(
        f'<tr class="{"me" if k == mine else ""}">'
        + "".join(f'<td class="{css}">{c}</td>' for c, (_, css) in zip(row, heads, strict=True))
        + "</tr>"
        for k, row in enumerate(rows)
    )
    return f'<table class="x-table"><thead><tr>{top}</tr></thead><tbody>{body}</tbody></table>'


def league(
    table: pd.DataFrame, relegated: int, before: pd.DataFrame | None = None, linked: bool = True
) -> str:
    """The league: points now and expected, and the chance of every finishing place.

    ``table`` as ``season.simulate`` gives it, best first; ``before`` the same without the
    visitor's scenario, to show what moved.
    """
    n = len(table)
    cuts = {4, n - relegated}
    low, high = table["exp_points"].min(), table["exp_points"].max()
    heads = [
        ("", ""), (t("Squadra"), ""), (t("Punti"), "n"), (t("Finale"), "n"),
        (None, ""), (t("Titolo"), "n odds"), (t("Champions"), "n odds"), (t("Serie B") if linked else t("Retro"), "n odds"),
    ]  # fmt: skip
    numbers = "".join(f"<i>{k}</i>" for k in range(1, n + 1))
    top = "".join(
        f'<span class="{css}" role="columnheader">{esc(label)}</span>'
        if label is not None
        else f'<div class="x-places" style="--n:{n}" role="columnheader">{numbers}</div>'
        for label, css in heads
    )
    places = table[[f"pos_{k}" for k in range(1, n + 1)]].to_numpy()
    body = ""
    for k, (club, row) in enumerate(table.iterrows()):
        name = f"{flag(club)}<span>{esc(club)}</span>"
        wide = stretch((row["exp_points"] - low) / max(high - low, 1))
        name = (
            link("mercato", name, "t", wide, squadra=club)
            if linked
            else f'<span class="t" style="{wide}">{name}</span>'
        )
        moved = ""
        if before is not None:
            d = row["exp_points"] - before.at[club, "exp_points"]
            if abs(d) >= 0.05:
                moved = f' <span class="x-up">({num(d, 1, sign=True)})</span>'
        cells = "".join(
            f'<i style="--p:{p**0.6:.3f}" class="{"cut" if q + 1 in cuts else ""}"'
            f' title="{place(q + 1)}: {pct(p)}"></i>'
            for q, p in enumerate(places[k])
        )
        odds = (places[k][0], places[k][:4].sum(), places[k][-relegated:].sum())
        body += (
            f'<div role="row"><span class="n" role="cell">{k + 1}</span>{name}'
            f'<span class="n" role="cell">{row["points"]:.0f}</span>'
            f'<span class="n e" role="cell">{num(row["exp_points"])}{moved}</span>'
            f'<div class="x-places" role="cell" style="--n:{n};--c:{clubs.solid(club)}">{cells}</div>'
            + "".join(
                f'<span class="n odds {"zero" if p < 0.005 else ""}" role="cell">{pct(p) if p else "–"}</span>'
                for p in odds
            )
            + "</div>"
        )
    return f'<div class="x-league" role="table"><div class="h" role="row">{top}</div>{body}</div>'
