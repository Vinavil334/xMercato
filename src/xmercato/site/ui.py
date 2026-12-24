"""The pieces the pages are made of: HTML for what Streamlit has no element for.

Colour is only ever a club's (see ``clubs``); everything else is ink on a neutral page. Type
does the drawing: names and figures fill the space their numbers earn.

Functions named after a piece return HTML; ``show`` puts it on the page. Text that comes from
data goes through ``esc``.
"""

from __future__ import annotations

from functools import cache
from html import escape as esc
from pathlib import Path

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
    """The club's two colours, as a slim mark next to its name."""
    k = clubs.kit(club)
    return f'<i class="x-flag" style="--a:{k.base};--b:{k.trim}"></i>'


def _colors(club: str | None) -> str:
    ground = clubs.kit(club).ground
    return f"--c:{ground};--on:{clubs.text_on(ground)};--flag:{clubs.flag(club)}"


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


def _poster(shares: list[float], names: list[str], tall: float, least: float) -> list[str]:
    """CSS sizes of the bands of ``race``: heights add up to about ``tall`` hundredths of the
    page's width, none under ``least``, and each line of type fills its band."""
    room, out = 89, []
    for share, name in zip(shares, names, strict=True):
        height = max(share * tall, least)
        type_size = height * 0.94
        figure = f"{100 * share:.0f}%"
        for width in range(WIDE, NARROW - 1, -2):
            line = _advance(name, width) + _advance(figure, width) + 0.35
            if line * type_size <= room:
                break
        size = min(type_size, room / line)
        out.append(f"{height:.2f};{size:.2f};{width}%")
    return out


def _apart(names: list[str]) -> list[str]:
    """A flat colour for each club, never two alike one above the other."""
    out: list[str] = []
    for club in names:
        k = clubs.kit(club)
        options = [c for c in (k.base, k.ground, k.trim) if clubs.luminance(c) < 0.85]
        far = (c for c in options if not out or clubs.distance(c, out[-1]) > 110)
        out.append(next(far, options[0]))
    return out


def race(shares: pd.Series) -> str:
    """Who wins the title, as a poster: a band for each club, as tall as its chances."""
    shares = (shares / shares.sum()).sort_values(ascending=False)
    shown = shares[shares >= 0.02]
    names, odds = list(shown.index), [float(p) for p in shown]
    wide, tall = _poster(odds, names, 44, 4.6), _poster(odds, names, 118, 12)
    bands = ""
    for club, p, color, a, b in zip(names, odds, _apart(names), wide, tall, strict=True):
        sizes = zip(("h", "s", "w", "mh", "ms", "mw"), [*a.split(";"), *b.split(";")], strict=True)
        style = f"--c:{color};--on:{clubs.text_on(color)};" + ";".join(
            f"--{k}:{v}" for k, v in sizes
        )
        bands += link(
            "mercato", f"<b>{esc(club)}</b><b>{100 * p:.0f}%</b>", style=style, squadra=club
        )
    return f'<div class="x-race x-bleed">{bands}</div>'


def teams(rows: list[tuple[str, str, str]]) -> str:
    """The clubs as a list to choose from: (club, role it lacks, likeliest name)."""
    body = "".join(
        link(
            "mercato",
            f"{flag(club)}<b>{esc(club)}</b><span>{esc(role)}<small>{esc(name)}</small></span>",
            style=_colors(club),
            squadra=club,
        )
        for club, role, name in rows
    )
    return f'<div class="x-teams" style="--rows:{-(-len(rows) // 2)}">{body}</div>'


def bars(rows: list[tuple[str, float]]) -> str:
    """Shares compared, one bar each; the first is ours."""
    return (
        '<div class="x-bars">'
        + "".join(
            f'<div><span>{esc(label)}</span><i style="--p:{p:.3f}"></i><b>{pct(p)}</b></div>'
            for label, p in rows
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


def meter(share: float) -> str:
    """A share as a small bar."""
    share = 0 if pd.isna(share) else min(max(share, 0), 1)
    return (
        f'<span class="x-meter" role="img" aria-label="{share:.0%}">'
        f'<i style="width:{share:.0%}"></i></span>'
    )


def who(name: str, small: str = "", club: str | None = None, tm_id: float | None = None) -> str:
    """A player in a table: name (linked to his page), a line under it, his club's mark."""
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
        share = (row["exp_points"] - low) / max(high - low, 1)
        wide = f"font-stretch:{NARROW + (WIDE - NARROW) * share:.0f}%"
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
            f'<i style="--p:{p**0.5:.3f}" class="{"cut" if q + 1 in cuts else ""}"'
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
