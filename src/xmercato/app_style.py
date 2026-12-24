"""Shared look of the Streamlit pages: header with a shirt, scoreboard, matches, league table.

The idea is the football shirt: every section of the site has its kit and a page about a club
wears the club's (see ``kits``). Flat colours, square corners, one condensed typeface for
titles and figures. Fonts and widget colours live in ``.streamlit/config.toml``; this module
adds the pieces Streamlit has no element for. They take their text colour from the page
(``currentColor``) or sit on fixed colours, so they read in both the light and dark theme.
"""

from __future__ import annotations

from html import escape
from pathlib import Path
from urllib.parse import quote

import streamlit as st

from xmercato import kits

# Sequential blue ramp, light to dark, for heatmaps (same hue as the theme's primary).
RAMP = ["#e6edfd", "#a9c2f9", "#5f8cf0", "#0b50d8", "#062a73"]
RAMP_DARK = ["#16203a", "#1c3f8f", "#2f6bff", "#7da5ff", "#d5e2ff"]
# Categorical colours of the charts, in this order; they read on white and on black.
PALETTE = ["#2f6bff", "#e5341d", "#1a9e9e", "#c08400", "#c2337a", "#7a7a7a"]
REFERENCE = "#8a8a8a"  # bookmakers and other yardsticks

_PITCH = (
    "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 300 380' preserveAspectRatio='none'>"
    "<g fill='none' stroke='white' stroke-opacity='.65' stroke-width='2'>"
    "<path d='M10 0V370H290V0M80 370V300H220V370M118 370V345H182V370M10 190H290'/>"
    "<circle cx='150' cy='190' r='42'/></g></svg>"
)
_CSS = """
<style>
:root { --xm-display: "Sofia Sans Extra Condensed", "Arial Narrow", sans-serif; --xm-gut: 4rem; }
[data-testid="stMainBlockContainer"] {
  padding: 2.75rem var(--xm-gut) 5rem; max-width: 1480px; margin-inline: auto; position: relative;
}
[data-testid="stHeader"] { border-bottom: 3px solid currentColor; }
h2, h3 { letter-spacing: -0.005em; }
[data-testid="stMain"] h3 { padding-top: 1.4rem; }

/* Language switch: laid over the page header, so that the header can touch the menu. */
.st-key-xm_lang {
  position: absolute; top: 4.5rem; right: 1rem; z-index: 5; width: auto !important;
}
.st-key-xm_lang button { background: #fff !important; color: #111 !important; border-color: #111 !important; min-height: 1.9rem; }
.st-key-xm_lang button * { color: inherit !important; }
.st-key-xm_lang button[aria-checked="true"] { background: #111 !important; color: #fff !important; }

/* Page header: a flat colour field, diagonal bands and a shirt. */
.xm-hero {
  background: var(--xm-field); color: var(--xm-on); position: relative; overflow: hidden;
  margin: 0 calc(-1 * var(--xm-gut)); padding: 2.6rem var(--xm-gut) 2.2rem;
  display: grid; grid-template-columns: minmax(0, 1fr) 300px; gap: 2rem; align-items: center;
  min-height: 330px; isolation: isolate;
}
.xm-hero::before {
  content: ""; position: absolute; z-index: -1; top: -10%; bottom: -10%; right: 2rem;
  width: 330px; transform: skewX(-16deg);
  background: linear-gradient(90deg, var(--xm-band) 0 58%, transparent 58% 66%,
    var(--xm-band) 66% 82%, transparent 82% 90%, var(--xm-band) 90%);
  animation: xm-band 0.7s cubic-bezier(0.2, 0.8, 0.2, 1) both;
}
.xm-kicker { font-size: 0.95rem; font-weight: 600; margin: 0 0 0.6rem; }
.xm-title {
  font-family: var(--xm-display); font-size: clamp(2.9rem, 6.4vw, 5.6rem); font-weight: 900;
  line-height: 0.88; margin: 0; padding: 0; color: inherit; text-transform: uppercase;
  letter-spacing: -0.01em; text-wrap: balance; overflow-wrap: break-word;
}
.xm-sub { margin: 1rem 0 0; font-size: 1.08rem; line-height: 1.45; max-width: 40rem; }
.xm-chips { margin-top: 1rem; display: flex; flex-wrap: wrap; gap: 0.2rem 1.4rem; }
.xm-chip { font-size: 0.95rem; font-weight: 700; }
.xm-worn { margin: 0; animation: xm-shirt 0.6s 0.1s cubic-bezier(0.2, 0.9, 0.3, 1.15) both; }
.xm-shirt { width: 100%; transform: rotate(4deg); transition: transform 0.35s; }
.xm-worn:hover .xm-shirt { transform: rotate(-3deg) scale(1.03); }
.xm-shirt { position: relative; container-type: inline-size; }
.xm-cloth { display: block; width: 100%; max-width: none; }
.xm-name, .xm-number {
  position: absolute; left: 0; right: 0; text-align: center; font-family: var(--xm-display);
  font-weight: 900; line-height: 1; white-space: nowrap; paint-order: stroke fill;
  -webkit-text-stroke: 0.03em var(--xm-edge); text-transform: uppercase;
}
.xm-name { top: 17.5cqw; -webkit-text-stroke-width: 0.13em; }
.xm-number { top: 27cqw; font-size: 58cqw; -webkit-text-stroke-width: 0.06em; }
.xm-number.long { font-size: 42cqw; top: 34cqw; }
.xm-worn figcaption {
  background: #111; color: #fff; font-size: 0.85rem; line-height: 1.3; padding: 0.35rem 0.6rem;
  margin: -1.6rem auto 0; width: fit-content; max-width: 100%; position: relative;
}
@keyframes xm-band { from { transform: translateX(120%) skewX(-16deg); } }
@keyframes xm-shirt { from { transform: translateY(70%) rotate(14deg); } }
@keyframes xm-grow { from { transform: scaleX(0); } }

/* The scoreboard: key figures of the page, white on black in both themes. */
.xm-cards {
  display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 200px), 1fr));
  background: #111; color: #fff; margin: 0 0 1rem; outline: 1px solid #333;
}
.xm-card { padding: 1rem 1.2rem 1.1rem; box-shadow: 1px 0 0 #3a3a3a, 0 1px 0 #3a3a3a; }
.xm-card-label { font-size: 0.92rem; line-height: 1.25; margin: 0; color: #d0d0d0; }
.xm-card-value {
  font-family: var(--xm-display); font-size: 2.5rem; font-weight: 900; line-height: 1;
  margin: 0.35rem 0 0.25rem; color: var(--xm-accent, #fff);
}
.xm-card-note { font-size: 0.92rem; line-height: 1.3; margin: 0; color: #d0d0d0; }

.xm-mini { width: 1.5rem; height: 1.5rem; flex: none; vertical-align: middle; }
.xm-heading {
  font-family: var(--xm-display); font-size: 2.1rem; font-weight: 800; line-height: 1;
  margin: 1.6rem 0 0.4rem;
}

/* Matches with their 1X2 split. */
.xm-games { border-top: 3px solid currentColor; }
.xm-game {
  display: grid; align-items: center; gap: 0.2rem 1rem; padding: 0.7rem 0;
  grid-template-columns: 6.2rem minmax(0, 1fr) minmax(0, 2.2fr) minmax(0, 1fr) 5.5rem;
  border-bottom: 1px solid color-mix(in srgb, currentColor 22%, transparent);
}
.xm-when, .xm-goals { font-size: 0.92rem; font-variant-numeric: tabular-nums; }
.xm-goals { text-align: right; }
.xm-team {
  display: flex; align-items: center; gap: 0.5rem; font-family: var(--xm-display);
  font-size: 1.55rem; font-weight: 800; line-height: 1; min-width: 0;
}
.xm-team.home { justify-content: flex-end; text-align: right; }
.xm-odds { display: flex; height: 2rem; outline: 1px solid color-mix(in srgb, currentColor 40%, transparent); transform-origin: left; animation: xm-grow 0.6s both; }
.xm-odds span {
  display: flex; align-items: center; justify-content: center; min-width: 2.3rem;
  font-weight: 700; font-size: 0.95rem; font-variant-numeric: tabular-nums;
}
.xm-out { grid-column: 2 / -1; font-size: 0.88rem; opacity: 0.8; }

/* League table. */
.xm-scroll { overflow-x: auto; }
.xm-league { width: 100%; border-collapse: collapse; font-variant-numeric: tabular-nums; border: 0; }
.xm-league th {
  font-size: 0.88rem; font-weight: 600; text-align: right; padding: 0.4rem 0.6rem;
  border: 0; border-bottom: 3px solid currentColor; vertical-align: bottom; line-height: 1.15;
}
.xm-league td {
  text-align: right; padding: 0.3rem 0.6rem; border: 0;
  border-bottom: 1px solid color-mix(in srgb, currentColor 15%, transparent);
}
.xm-league tbody tr:hover { background: color-mix(in srgb, currentColor 7%, transparent); }
.xm-league .l { text-align: left; }
.xm-league b.n {
  display: inline-block; width: 1.8rem; text-align: center; line-height: 1.7rem;
  font-family: var(--xm-display); font-size: 1.25rem; font-weight: 900;
}
.xm-league td.p { font-size: 1.05rem; font-weight: 700; }
.xm-league td.h { min-width: 4.4rem; }
.xm-run { width: 26%; min-width: 7rem; }
.xm-run div { position: relative; height: 0.95rem; transform-origin: left; animation: xm-grow 0.7s both; }
.xm-run i { position: absolute; inset: 0 auto 0 0; display: block; outline: 1px solid #8a8a8a66; }
.xm-key { display: flex; flex-wrap: wrap; gap: 0.3rem 1.2rem; font-size: 0.9rem; margin: 0.7rem 0 0; }
.xm-key i { display: inline-block; width: 0.9rem; height: 0.9rem; margin-right: 0.4rem; vertical-align: -0.1rem; }

.xm-pitch {
  position: relative; aspect-ratio: 30 / 38; max-width: 400px; margin: 0 auto; overflow: hidden;
  background: #16814c url("__PITCH__") center / 100% 100%;
}
.xm-spot { position: absolute; width: 13%; transform: translate(-50%, -50%); container-type: inline-size; color: #fff; }
.xm-spot.hot { width: 18%; }
.xm-spot b {
  position: absolute; inset: 26cqw 0 auto; text-align: center; line-height: 1; font-size: 62cqw;
  font-family: var(--xm-display); font-weight: 900;
}
.xm-spot span {
  display: block; width: fit-content; margin: -4cqw auto 0; padding: 0.1rem 0.35rem; position: relative;
  background: #0b5a34; font-size: 0.82rem; font-weight: 700; line-height: 1.2;
}
.xm-spot.hot span { background: #d92b14; }

/* Home: one block per section, in the colours of its kit. */
__SECTIONS__
[class*="st-key-xm_sec_"] { padding: 1.3rem 1.2rem 1.4rem; height: 100%; }
[class*="st-key-xm_sec_"] h3 {
  font-size: 2.7rem; font-weight: 900; line-height: 0.95; text-transform: uppercase; padding: 0 0 0.5rem;
  color: inherit;
}
[data-testid="stLayoutWrapper"]:has(> [class*="st-key-xm_sec_"]) { flex: 1; }
[class*="st-key-xm_sec_"] p { color: inherit !important; }
[class*="st-key-xm_sec_"] [data-testid="stCaptionContainer"] { color: inherit; opacity: 1; font-size: 1rem; }
[class*="st-key-xm_sec_"] [data-testid="stPageLink"] a {
  border-top: 1.5px solid currentColor; padding: 0.6rem 0; margin: 0; width: 100%;
  justify-content: space-between; background: none; color: inherit;
}
[class*="st-key-xm_sec_"] [data-testid="stElementContainer"], [class*="st-key-xm_sec_"] [data-testid="stPageLink"], [class*="st-key-xm_sec_"] [data-testid="stPageLink"] > div { width: 100% !important; }
[class*="st-key-xm_sec_"] [data-testid="stPageLink"] a > span:has([data-testid="stIconMaterial"]) { display: none; }
[class*="st-key-xm_sec_"] [data-testid="stPageLink"] a * { color: inherit !important; }
[class*="st-key-xm_sec_"] [data-testid="stPageLink"] a p { font-weight: 700; font-size: 1.05rem; }
[class*="st-key-xm_sec_"] [data-testid="stPageLink"] a::after { content: "\\2192"; transition: transform 0.2s; }
[class*="st-key-xm_sec_"] [data-testid="stPageLink"] a:hover::after { transform: translateX(0.3rem); }
[class*="st-key-xm_sec_"] [data-testid="stVerticalBlock"], [class*="st-key-xm_sec_"] { gap: 0; }
[class*="st-key-xm_sec_"] [data-testid="stCaptionContainer"] { margin-block: 0.7rem 1.4rem; }

@media (max-width: 1100px) {
  :root { --xm-gut: 2rem; }
  .xm-hero { grid-template-columns: minmax(0, 1fr) 220px; min-height: 270px; }
  .xm-hero::before { width: 240px; }
}
@media (max-width: 640px) {
  :root { --xm-gut: 1rem; }
  .xm-hero { grid-template-columns: minmax(0, 1fr) 118px; gap: 0.4rem 0.8rem; min-height: 0; padding-block: 3.4rem 1.4rem; }
  .xm-hero::before { width: 130px; right: 0; }
  .xm-head { display: contents; }
  .xm-kicker, .xm-sub, .xm-chips { grid-column: 1 / -1; }
  .xm-title { grid-column: 1; font-size: clamp(2.3rem, 11.5vw, 3.2rem); }
  .xm-worn { grid-column: 2; grid-row: 2; }
  .xm-worn figcaption { display: none; }
  .xm-sub { font-size: 1rem; margin-top: 0.6rem; }
  .xm-chips { margin-top: 0.4rem; }
  .xm-cards { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .xm-card { padding: 0.75rem 0.85rem; }
  .xm-card-value { font-size: 1.9rem; }
  .xm-game { grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); }
  .xm-when { grid-row: 1; } .xm-goals { grid-row: 1; grid-column: 2; }
  .xm-team.home { justify-content: flex-start; flex-direction: row-reverse; text-align: left; }
  .xm-game > .xm-team:not(.home) { grid-row: 2; grid-column: 2; justify-content: flex-end; flex-direction: row-reverse; text-align: right; }
  .xm-odds { grid-column: 1 / -1; grid-row: 3; }
  .xm-out { grid-column: 1 / -1; }
  .xm-league th, .xm-league td { padding-inline: 0.3rem; }
  .xm-league .wide { display: none; }
  .xm-league td.h { min-width: 0; }
  .xm-league th { font-size: 0.78rem; }
}
@media (prefers-reduced-motion: reduce) {
  .xm-hero::before, .xm-worn, .xm-odds, .xm-run div { animation: none; }
  .xm-shirt { transition: none; }
}
</style>
""".replace("__PITCH__", "data:image/svg+xml," + quote(_PITCH)).replace(
    "__SECTIONS__",
    "\n".join(
        f".st-key-xm_sec_{name.lower()} {{ background: {k.ground}; color: {kits.text_on(k.ground)}; }}"
        for name, (k, _) in kits.SECTIONS.items()
    ),
)

# Colour of a scoreboard figure by meaning: neutral, good news, bad news, warning.
ACCENTS = {"neutro": "#ffffff", "bene": "#5fe08f", "male": "#ff7a68", "attenzione": "#ffc61a"}


ROOT = Path(__file__).resolve().parents[2]
ICON = str(Path(__file__).with_name("icon.png"))
LOGO = str(Path(__file__).with_name("logo.png"))
DATA_FOLDERS = ("mercato", "previsioni", "rose", "difesa")
_seen_version: list[float] = []


def data_version(root: Path | None = None) -> float:
    """Latest modification time of the data files the app reads."""
    root = root or ROOT
    times = [
        p.stat().st_mtime
        for folder in DATA_FOLDERS
        if (root / folder).is_dir()
        for p in (root / folder).iterdir()
        if p.is_file()
    ]
    return max(times, default=0.0)


def refresh_on_new_data() -> bool:
    """Clear Streamlit's data cache when the data files changed since the last page run.

    The deployed app picks up new commits without restarting, so a cache keyed on the
    window name alone would keep serving last week's numbers. Returns True if cleared.
    """
    version = data_version()
    if _seen_version and _seen_version[0] == version:
        return False
    cleared = bool(_seen_version)
    if cleared:
        st.cache_data.clear()
    _seen_version[:] = [version]
    return cleared


def inject() -> None:
    """Add the page CSS and drop stale cached data; call once per page run."""
    refresh_on_new_data()
    st.html(_CSS)


def set_section(name: str) -> None:
    """The section of the page being shown: it decides the kit of its header."""
    st.session_state["xm_section"] = name


def hero(
    title: str,
    subtitle: str = "",
    kicker: str = "xMercato",
    chips: list[str] = (),
    club: str | None = None,
    name: str | None = None,
    number: str | None = None,
    note: str = "",
    wear: bool = True,
) -> None:
    """Page header. With ``club`` the shirt is the club's, else the section's.

    ``name`` and ``number`` go on the back of the shirt and ``note`` explains them under it.
    ``wear=False`` keeps the section's colour behind a club's shirt.
    """
    section = st.session_state.get("xm_section", "Campionato")
    own, default_number = kits.SECTIONS.get(section, kits.SECTIONS["Campionato"])
    worn = kits.CLUBS.get(club or "", own)
    field = (worn if wear else own).ground
    on = kits.text_on(field)
    band = "rgba(255,255,255,0.16)" if on == kits.PAPER else "rgba(0,0,0,0.1)"
    drawing = kits.shirt(
        worn,
        name if name is not None else (club or "xMercato"),
        number if number is not None else default_number,
    )
    chip_html = "".join(f'<span class="xm-chip">{escape(c)}</span>' for c in chips)
    st.html(
        f"""<div class="xm-hero" style="--xm-field:{field};--xm-on:{on};--xm-band:{band}">
  <div class="xm-head"><p class="xm-kicker">{escape(kicker.removeprefix("xMercato · "))}</p>
  <h1 class="xm-title">{escape(title)}</h1>
  {f'<p class="xm-sub">{escape(subtitle)}</p>' if subtitle else ""}
  {f'<div class="xm-chips">{chip_html}</div>' if chip_html else ""}</div>
  <figure class="xm-worn">{drawing}{f"<figcaption>{escape(note)}</figcaption>" if note else ""}</figure>
</div>"""
    )


def cards(items: list[tuple[str, str, str, str]]) -> None:
    """The scoreboard: (label, value, note, accent key from ``ACCENTS``) for each figure."""
    html = "".join(
        f'<div class="xm-card" style="--xm-accent:{ACCENTS.get(accent, accent)}">'
        f'<p class="xm-card-label">{escape(label)}</p>'
        f'<p class="xm-card-value">{escape(value)}</p>'
        f'<p class="xm-card-note">{escape(note)}</p></div>'
        for label, value, note, accent in items
    )
    st.html(f'<div class="xm-cards">{html}</div>')


def heading(text: str) -> None:
    st.html(f'<h2 class="xm-heading">{escape(text)}</h2>')


def split(home: str, away: str, odds: tuple[float, float, float]) -> str:
    """The 1X2 of a match as one bar in the colours of the two clubs."""
    left, right = kits.pair(home, away)
    parts = zip((left, "#e2e2e2", right), odds, strict=True)
    return (
        '<div class="xm-odds">'
        + "".join(
            f'<span style="flex:{p:.3f} 1 0;background:{c};color:{kits.text_on(c)}">{p:.0%}</span>'
            for c, p in parts
        )
        + "</div>"
    )


def matches(rows: list[dict]) -> None:
    """List of matches: ``when``, ``home``, ``away``, ``odds`` (1, X, 2), ``goals``, ``out``."""
    html = "".join(
        f'<div class="xm-game"><span class="xm-when">{escape(r["when"])}</span>'
        f'<span class="xm-team home">{escape(r["home"])} {kits.mini(r["home"])}</span>'
        f"{split(r['home'], r['away'], r['odds'])}"
        f'<span class="xm-team">{kits.mini(r["away"])} {escape(r["away"])}</span>'
        f'<span class="xm-goals">{escape(r["goals"])}</span>'
        + (f'<span class="xm-out">{escape(r["out"])}</span>' if r.get("out") else "")
        + "</div>"
        for r in rows
    )
    st.html(f'<div class="xm-games">{html}</div>')


ZONES = {"champions": "#0b50d8", "europa": "#ffc61a", "conference": "#ff9dbb", "giu": "#d92b14"}


def league(rows: list[dict], heads: dict[str, str], key: list[tuple[str, str]]) -> None:
    """The league table: points won, points expected and the odds of each race.

    ``rows``: ``team``, ``played``, ``points``, ``expected``, ``odds`` (three shares, 0-1) and
    ``zone`` (a key of ``ZONES`` or ""). ``heads``: the column titles, with ``odds`` a list.
    ``key``: (zone or bar name, label) pairs of the legend.
    """
    top = max((r["expected"] for r in rows), default=1.0) or 1.0

    def cell(p: float) -> str:
        shade = f"background:rgba(47,107,255,{0.75 * p:.2f})" if p >= 0.005 else "opacity:.45"
        text = f"{p:.0%}" if p >= 0.9995 or p < 0.0005 else f"{100 * p:.1f}%"
        return f'<td class="h" style="{shade}">{text}</td>'

    body = ""
    for k, r in enumerate(rows, start=1):
        zone = ZONES.get(r["zone"])
        box = f' style="background:{zone};color:{kits.text_on(zone)}"' if zone else ""
        color, _ = kits.pair(r["team"], "")
        body += (
            f'<tr><td class="l"><b class="n"{box}>{k}</b></td>'
            f'<td class="l"><span class="xm-team">{kits.mini(r["team"])} {escape(r["team"])}</span></td>'
            f'<td class="wide">{r["played"]}</td><td>{r["points"]}</td>'
            f'<td class="xm-run wide"><div>'
            f'<i style="width:{100 * r["expected"] / top:.1f}%;background:{color};opacity:.38"></i>'
            f'<i style="width:{100 * min(r["points"], r["expected"]) / top:.1f}%;background:{color}"></i>'
            f'</div></td><td class="p">{r["expected"]:.1f}</td>'
            + "".join(cell(p) for p in r["odds"])
            + "</tr>"
        )
    odds = "".join(f"<th>{escape(h)}</th>" for h in heads["odds"])
    legend = "".join(
        f'<span><i style="background:{ZONES[z]};outline:1px solid #8a8a8a"></i>{escape(label)}</span>'
        if z in ZONES
        else f"<span>{escape(label)}</span>"
        for z, label in key
    )
    st.html(
        '<div class="xm-scroll"><table class="xm-league"><thead><tr><th class="l">#</th>'
        f'<th class="l">{escape(heads["team"])}</th><th class="wide">{escape(heads["played"])}</th>'
        f'<th>{escape(heads["points"])}</th><th class="wide"></th>'
        f"<th>{escape(heads['expected'])}</th>{odds}</tr></thead><tbody>{body}</tbody></table></div>"
        f'<p class="xm-key">{legend}</p>'
    )


# Where each position stands on the pitch drawing (attack at the top).
_SPOTS = {
    "ATT": (150, 44), "ALI": (62, 78), "TRQ": (206, 104), "CC": (120, 156),
    "TS": (48, 204), "TD": (252, 204), "DC": (150, 236), "POR": (150, 334),
}  # fmt: skip


def pitch(club: str, urgency: dict[str, float], labels: dict[str, str]) -> None:
    """The squad's needs on a pitch: the three most urgent positions are flagged."""
    k = kits.kit(club)
    first = sorted(urgency, key=urgency.get, reverse=True)[:3]
    spots = "".join(
        f'<div class="xm-spot{" hot" if slot in first and urgency[slot] > 0 else ""}" '
        f'style="left:{x / 3:.1f}%;top:{y / 3.8:.1f}%" title="{escape(labels.get(slot, slot))}">'
        f'{kits.plain(k)}<b style="color:{k.letters}">{kits.SLOT_NUMBER[slot]}</b>'
        f"<span>{urgency[slot]:.2f}</span></div>"
        for slot, (x, y) in _SPOTS.items()
        if slot in urgency
    )
    st.html(f'<div class="xm-pitch">{spots}</div>')
