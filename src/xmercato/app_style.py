"""Shared look of the Streamlit pages: a page header and a row of stat cards.

Colours and fonts live in ``.streamlit/config.toml``; this module only adds the few pieces
Streamlit has no element for. Everything uses theme variables or fixed colours that read
on both light and dark backgrounds.
"""

from __future__ import annotations

from html import escape
from pathlib import Path

import streamlit as st

# Sequential green ramp, light to dark, for heatmaps (same hue as the theme's primary).
GREEN_RAMP = ["#e3f4ea", "#93d3b0", "#3fa274", "#136e4a", "#073f29"]
GREEN_RAMP_DARK = ["#10261c", "#155238", "#21885d", "#62bb8d", "#c2e6d0"]

_CSS = """
<style>
.xm-hero {
  background: linear-gradient(120deg, #0f2a3d 0%, #0f4b45 55%, #0e8a5a 100%);
  border-radius: 1rem;
  padding: 1.4rem 1.6rem 1.2rem;
  margin: 0 0 1rem;
  color: #f2f7f5;
  position: relative;
  overflow: hidden;
}
.xm-hero::after {           /* centre circle of a pitch, as a quiet texture */
  content: "";
  position: absolute;
  right: -60px; top: -60px;
  width: 240px; height: 240px;
  border: 2px solid rgba(255,255,255,0.12);
  border-radius: 50%;
}
.xm-hero::before {          /* halfway line */
  content: "";
  position: absolute;
  right: 60px; top: 0; bottom: 0;
  border-left: 2px solid rgba(255,255,255,0.08);
}
.xm-kicker {
  font-size: 0.78rem; font-weight: 600; letter-spacing: 0.12em;
  text-transform: uppercase; color: #8fe3bd; margin: 0 0 0.2rem;
}
.xm-title {
  font-family: "Barlow Condensed", "Inter", sans-serif;
  font-size: 2.5rem; font-weight: 700; line-height: 1.05; margin: 0; color: #ffffff;
}
.xm-sub { margin: 0.4rem 0 0; font-size: 0.98rem; color: #d3e4de; max-width: 46rem; }
.xm-chips { margin-top: 0.8rem; display: flex; flex-wrap: wrap; gap: 0.4rem; }
.xm-chip {
  font-size: 0.8rem; padding: 0.2rem 0.65rem; border-radius: 999px;
  background: rgba(255,255,255,0.12); border: 1px solid rgba(255,255,255,0.18); color: #f2f7f5;
}
.xm-cards {
  display: grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr));
  gap: 0.75rem; margin: 0 0 1.2rem;
}
.xm-card {
  background: var(--st-secondary-background-color, rgba(127,127,127,0.08));
  border: 1px solid rgba(127,127,127,0.18);
  border-left: 4px solid var(--xm-accent, #0e8a5a);
  border-radius: 0.7rem; padding: 0.75rem 0.95rem;
}
.xm-card-label {
  font-size: 0.74rem; font-weight: 600; letter-spacing: 0.06em; text-transform: uppercase;
  opacity: 0.7; margin: 0;
}
.xm-card-value {
  font-family: "Barlow Condensed", "Inter", sans-serif;
  font-size: 1.7rem; font-weight: 700; line-height: 1.15; margin: 0.15rem 0 0;
}
.xm-card-note { font-size: 0.85rem; opacity: 0.75; margin: 0.1rem 0 0; }

/* Phones: two cards per row, a smaller hero, tighter page margins. */
@media (max-width: 640px) {
  .xm-hero { padding: 1rem 1.1rem 0.9rem; border-radius: 0.8rem; }
  .xm-hero::after { width: 160px; height: 160px; right: -50px; top: -50px; }
  .xm-hero::before { display: none; }
  .xm-title { font-size: 1.85rem; }
  .xm-sub { font-size: 0.9rem; }
  .xm-cards { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 0.5rem; }
  .xm-card { padding: 0.55rem 0.7rem; }
  .xm-card-label { font-size: 0.66rem; }
  .xm-card-value { font-size: 1.35rem; }
  .xm-card-note { font-size: 0.75rem; }
  [data-testid="stMainBlockContainer"] {
    padding-left: 0.8rem; padding-right: 0.8rem; padding-top: 4rem;
  }
}
</style>
"""

# Accent per card meaning: neutral, good news, bad news, warning.
ACCENTS = {"neutro": "#3b82c4", "bene": "#0e8a5a", "male": "#c2413b", "attenzione": "#d08a17"}


ROOT = Path(__file__).resolve().parents[2]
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


def hero(title: str, subtitle: str = "", kicker: str = "xMercato", chips: list[str] = ()) -> None:
    chip_html = "".join(f'<span class="xm-chip">{escape(c)}</span>' for c in chips)
    st.html(
        f"""<div class="xm-hero">
  <p class="xm-kicker">{escape(kicker)}</p>
  <h1 class="xm-title">{escape(title)}</h1>
  {f'<p class="xm-sub">{escape(subtitle)}</p>' if subtitle else ""}
  {f'<div class="xm-chips">{chip_html}</div>' if chip_html else ""}
</div>"""
    )


def cards(items: list[tuple[str, str, str, str]]) -> None:
    """A row of stat cards: (label, value, note, accent key from ``ACCENTS``)."""
    html = "".join(
        f'<div class="xm-card" style="--xm-accent:{ACCENTS.get(accent, accent)}">'
        f'<p class="xm-card-label">{escape(label)}</p>'
        f'<p class="xm-card-value">{escape(value)}</p>'
        f'<p class="xm-card-note">{escape(note)}</p></div>'
        for label, value, note, accent in items
    )
    st.html(f'<div class="xm-cards">{html}</div>')
