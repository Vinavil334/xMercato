"""xMercato: market simulator. Buy or sell players and see needs, strength and table change."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import streamlit as st

from xmercato import app_style
from xmercato.ingest import football_data
from xmercato.models import forecast
from xmercato.recommend import availability, careers, market, simulator
from xmercato.recommend.slots import LABELS
from xmercato.sim import season

FOLDER = Path(__file__).resolve().parents[1] / "mercato"
SEED, N_SIMS, MAX_MOVES = 2026, 5_000, 5


@st.cache_data
def load(tag: str) -> tuple[market.NeedParts, pd.DataFrame, dict]:
    parts = market.NeedParts.load(FOLDER, tag)
    players, _ = careers.app_players(FOLDER, tag)
    info = json.loads((FOLDER / f"info_{tag}.json").read_text())
    return parts, players, info


@st.cache_data
def read_absences(path: str | None) -> pd.DataFrame | None:
    return availability.read(path) if path and Path(path).exists() else None


@st.cache_data(ttl=6 * 3600, show_spinner="Scarico i risultati…")
def results_now(season_start: int) -> dict[int, pd.DataFrame]:
    """This season and the two before, from football-data.co.uk."""
    config = forecast.GOALS
    years = range(season_start - config.history_seasons, season_start + 1)
    return {y: football_data.load_results(football_data.serie_a_url(y)) for y in years}


@st.cache_data(show_spinner="Simulo il resto del campionato…")
def simulate(
    seasons: dict[int, pd.DataFrame],
    season_start: int,
    factors: tuple[tuple[str, float, float], ...],
) -> pd.DataFrame:
    played = seasons[season_start]
    teams = sorted(set(played["home"]) | set(played["away"]))
    past = forecast.stack(seasons)
    as_of = played["date"].max() + pd.Timedelta(days=1)
    strengths = forecast.fit_as_of(past, season_start, as_of, forecast.GOALS, teams)
    known = set(strengths.teams)
    strengths = strengths.scaled(
        goals_for={c: f for c, f, _ in factors if c in known},
        goals_against={c: g for c, _, g in factors if c in known},
    )
    table = season.simulate(strengths, played, n_sims=N_SIMS, seed=SEED)
    pos = table.filter(like="pos_")
    table["pos_media"] = pos.to_numpy() @ np.arange(1, pos.shape[1] + 1)
    return table


def season_start_of(tag: str) -> int:
    window, year = tag.rsplit("_", 1)
    return int(year) - (window == "gennaio")


def money(value: float) -> str:
    return f"{value:.0f} mln" if pd.notna(value) else "n.d."


app_style.inject()
app_style.hero(
    "Simulatore di mercato",
    "Scegli una squadra, togli e aggiungi giocatori: vedi come cambiano i fabbisogni ruolo per "
    "ruolo, il valore dell'undici, i gol attesi e la classifica finale prevista.",
    kicker="xMercato · E se…",
)
tags = sorted(
    (p.stem.removeprefix("carriere_") for p in FOLDER.glob("carriere_*.csv")),
    key=lambda t: (t.split("_")[-1], t.startswith("estate")),
)
if not tags:
    st.error("Mancano i file del mercato in `mercato/`.")
    st.stop()
tag = tags[-1]
parts, players, info = load(tag)
squad = parts.squad
absences = read_absences(
    str(FOLDER.parent / info["indisponibili"]) if info.get("indisponibili") else None
)
window = info.get("finestra", tag.rsplit("_", 1)[0])
opens = pd.Timestamp(info.get("apertura", f"{tag.rsplit('_', 1)[1]}-01-02"))

club = st.selectbox("Squadra", sorted(squad["club"].unique()), key="sim_club")
mine = squad[squad["club"] == club].sort_values(["slot", "valore"], ascending=[True, False])
left, right = st.columns(2)
sold = left.multiselect(
    "Cedi",
    [int(i) for i in mine.index],
    format_func=lambda i: (
        f"{mine.at[i, 'giocatore']} · {mine.at[i, 'slot']} · {money(mine.at[i, 'valore'])}"
    ),
    max_selections=MAX_MOVES,
    placeholder="Giocatori della rosa",
    key=f"sim_cedi_{club}",
)
others = players[~players["tm_id"].isin(mine["tm_id"].dropna().astype(int))]
others = others.sort_values("valore", ascending=False)
label = dict(
    zip(
        others["tm_id"].astype(int).tolist(),
        others["giocatore"] + " · " + others["club"].fillna("") + " · " + others["slot"].fillna(""),
        strict=True,
    )
)
bought_ids = right.multiselect(
    "Acquista",
    list(label),
    format_func=lambda t: f"{label[t]} · {money(others.set_index('tm_id').at[t, 'valore'])}",
    max_selections=MAX_MOVES,
    placeholder="Rose di Serie A e candidati del mercato",
    key=f"sim_compra_{club}",
)
if not sold and not bought_ids:
    st.info("Scegli almeno un giocatore da cedere o da acquistare.")
    st.stop()

bought = players[players["tm_id"].isin(bought_ids)]
after = simulator.new_squad(squad, club, sold, bought)
strength = simulator.strength_change(squad, after, parts.usage)
needs = simulator.needs_change(parts, after, club, window, opens, absences)
spent = bought["valore"].sum() - mine.loc[sold, "valore"].sum()

season_start = season_start_of(tag)
table = base = None
if season_start == (date.today().year - (date.today().month < 7)):
    try:
        seasons = results_now(season_start)
    except Exception as error:  # network down or file moved
        st.warning(
            f"Non riesco a scaricare i risultati ({type(error).__name__}): niente classifica."
        )
    else:
        factors = tuple(
            (r.club, float(r.gol_fatti), float(r.gol_subiti)) for r in strength.itertuples()
        )
        base = simulate(seasons, season_start, ())
        table = simulate(seasons, season_start, factors)

row = strength.set_index("club").reindex([club]).iloc[0]
cards = [
    ("Saldo sul valore", f"{spent:+.0f} mln", "valore di chi arriva meno chi parte", "neutro"),
    (
        "Undici titolare",
        money(row["undici_dopo"]) if pd.notna(row["undici_dopo"]) else "invariato",
        f"era {money(row['undici_prima'])}" if pd.notna(row["undici_prima"]) else "",
        "bene" if (row["cambio"] if pd.notna(row["cambio"]) else 0) >= 0 else "male",
    ),
    (
        "Gol attesi",
        f"{100 * (row['gol_fatti'] - 1):+.1f}% fatti" if pd.notna(row["gol_fatti"]) else "=",
        f"{100 * (row['gol_subiti'] - 1):+.1f}% subiti" if pd.notna(row["gol_subiti"]) else "",
        "neutro",
    ),
]
if table is not None and club in table.index:
    d_points = table.at[club, "exp_points"] - base.at[club, "exp_points"]
    cards.append(
        (
            "Punti a fine stagione",
            f"{table.at[club, 'exp_points']:.1f}",
            f"{d_points:+.1f} · posizione media {table.at[club, 'pos_media']:.1f} "
            f"(era {base.at[club, 'pos_media']:.1f})",
            "bene" if d_points >= 0 else "male",
        )
    )
app_style.cards(cards)

st.subheader("Fabbisogni ruolo per ruolo")
arrow = np.select(
    [needs["rango_dopo"] < needs["rango"], needs["rango_dopo"] > needs["rango"]], ["↑", "↓"], ""
)
st.dataframe(
    pd.DataFrame(
        {
            "Ruolo": needs["slot"].map(LABELS),
            "Priorità prima": needs["rango"],
            "Priorità dopo": needs["rango_dopo"].astype(str) + " " + arrow,
            "Urgenza prima": needs["punteggio"],
            "Urgenza dopo": needs["punteggio_dopo"],
            "Valore titolari dopo": needs["valore_titolari_dopo"],
            "Perché, dopo": needs["motivo_dopo"],
        }
    ),
    hide_index=True,
    width="stretch",
    column_config={
        "Urgenza prima": st.column_config.NumberColumn(format="%.2f"),
        "Urgenza dopo": st.column_config.NumberColumn(format="%.2f"),
        "Valore titolari dopo": st.column_config.NumberColumn(format="%.0f mln"),
        "Perché, dopo": st.column_config.TextColumn(width="large"),
    },
)
st.caption(
    "Priorità 1 = il ruolo dove serve di più un rinforzo (stesso calcolo della pagina Mercato). "
    "Un ruolo sale (↑) se dopo le mosse diventa più urgente."
)

if table is not None:
    touched = list(strength["club"])
    st.subheader("Classifica finale prevista, squadre toccate dalle mosse")
    rows = pd.DataFrame(
        {
            "Squadra": touched,
            "Punti attesi prima": base.loc[touched, "exp_points"].to_numpy(),
            "Punti attesi dopo": table.loc[touched, "exp_points"].to_numpy(),
            "Posizione media prima": base.loc[touched, "pos_media"].to_numpy(),
            "Posizione media dopo": table.loc[touched, "pos_media"].to_numpy(),
            "Prime 4, dopo": 100 * table.loc[touched, ["pos_1", "pos_2", "pos_3", "pos_4"]].sum(axis=1).to_numpy(),
        }
    )  # fmt: skip
    rows["Differenza punti"] = rows["Punti attesi dopo"] - rows["Punti attesi prima"]
    st.dataframe(
        rows,
        hide_index=True,
        width="stretch",
        column_config={
            **{
                c: st.column_config.NumberColumn(format="%.1f")
                for c in rows.columns
                if c not in ("Squadra", "Prime 4, dopo", "Differenza punti")
            },
            "Differenza punti": st.column_config.NumberColumn(format="%+.1f"),
            "Prime 4, dopo": st.column_config.NumberColumn(format="%.0f%%"),
        },
    )
    if after.attrs.get("sellers"):
        st.caption(
            "Un giocatore preso da un'altra squadra di Serie A la indebolisce: "
            + ", ".join(after.attrs["sellers"])
            + "."
        )

with st.expander("Come funziona, e cosa non fa"):
    st.markdown(
        """
- **Fabbisogni**: la rosa cambiata passa dallo stesso calcolo della pagina Mercato (titolari
  per ruolo, valore, età, contratti, infortuni, rendimento della squadra).
- **Forza**: conta solo il valore dell'undici titolare più probabile. Dai bookmaker, un undici
  che vale il 10% in più segna circa l'1% di gol in più e ne fa segnare l'1,3% in meno agli
  avversari. Effetti piccoli, com'è nella realtà di una sessione di mercato.
- **Classifica**: simula le partite rimanenti con la forza cambiata, come se i nuovi giocassero
  da subito, anche prima dell'apertura del mercato. Stesse partite casuali con e senza le mosse,
  così la differenza è solo quella delle mosse.
- **Cosa non vede**: l'intesa, il ruolo preciso in campo, lo stipendio, il costo vero del
  cartellino (qui c'è il valore Transfermarkt).
"""
    )
