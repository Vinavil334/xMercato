"""xMercato: fantacalcio. Who to field this matchday, and what to pay at the auction."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import streamlit as st

from xmercato import app_style
from xmercato.games import fanta
from xmercato.models import squad_prior
from xmercato.recommend import availability, careers

ROOT = Path(__file__).resolve().parents[1]
FOLDER = ROOT / "mercato"
NEXT = ROOT / "previsioni" / "prossima_giornata.csv"
ROLE_NAMES = {"P": "Portieri", "D": "Difensori", "C": "Centrocampisti", "A": "Attaccanti"}


@st.cache_data
def load(tag: str) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    players, _ = careers.app_players(FOLDER, tag)
    squad = pd.read_csv(FOLDER / f"rosa_{tag}.csv")
    form_path = FOLDER / f"forma_attaccanti_{tag}.csv"
    form = pd.read_csv(form_path) if form_path.exists() else None
    teams_path = FOLDER / f"forma_squadre_{tag}.csv"
    teams = pd.read_csv(teams_path).set_index("club") if teams_path.exists() else None
    games = teams["partite"] if teams is not None else None
    table = fanta.players_table(players, squad, form, games)
    info_path = FOLDER / f"info_{tag}.json"
    info = json.loads(info_path.read_text()) if info_path.exists() else {}
    return table, teams, info


@st.cache_data(ttl=3600)
def next_round(clubs: tuple[str, ...]) -> pd.DataFrame:
    if not NEXT.exists():
        return pd.DataFrame()
    games = pd.read_csv(NEXT)
    kickoff = pd.to_datetime(games["utc"], utc=True)
    games = games[kickoff > pd.Timestamp.now(tz="UTC") - pd.Timedelta(hours=3)]
    names = squad_prior.map_some(set(games["home"]) | set(games["away"]), set(clubs))
    games = games.assign(home=games["home"].map(names), away=games["away"].map(names))
    return games.dropna(subset=["home", "away"]).reset_index(drop=True)


def out_today(info: dict, games: pd.DataFrame) -> set[tuple[str, str]]:
    path = info.get("indisponibili")
    if not path or not (ROOT / path).exists() or games.empty:
        return set()
    absences = availability.read(ROOT / path)
    day = pd.to_datetime(games["utc"], utc=True).min().tz_convert(None).normalize()
    until = absences["rientro_stimato"].fillna(absences["aggiornato"] + pd.Timedelta(days=28))
    still = absences[until > day]
    return set(zip(still["club"], still["giocatore"], strict=True))


def player_frame(rows: pd.DataFrame, season: bool = False) -> pd.DataFrame:
    base = {
        "Ruolo": rows["ruolo_fanta"],
        "Giocatore": rows["giocatore"],
        "Squadra": rows["club"],
    }
    if season:
        return pd.DataFrame(
            {
                **base,
                "Presenze attese": rows["presenze_attese"],
                "Bonus attesi": rows["bonus_stagione"],
                "Crediti": rows["crediti"],
            }
        )
    return pd.DataFrame(
        {
            **base,
            "Avversario": rows["avversario"],
            "Gioca": 100 * rows["p_gioca"],
            "Se gioca": rows["fantapunti"],
            "Atteso": rows["atteso"],
        }
    )


MATCH_COLUMNS = {
    "Gioca": st.column_config.ProgressColumn(
        format="%.0f%%", min_value=0, max_value=100, help="Probabilità di giocare"
    ),
    "Se gioca": st.column_config.NumberColumn(
        format="%.1f", help="Fantapunti attesi se gioca: voto 6 più i bonus attesi"
    ),
    "Atteso": st.column_config.NumberColumn(
        format="%.2f", help="Fantapunti attesi tenendo conto della probabilità di giocare"
    ),
}

app_style.inject()
app_style.hero(
    "Fantacalcio",
    "Chi schierare questa giornata e quanto spendere all'asta, con le previsioni delle partite, "
    "gol e assist attesi e infortuni.",
    kicker="xMercato · Giochi",
)
tag = careers.latest_tag(FOLDER)
if tag is None:
    st.error("Mancano i dati del mercato: arrivano col prossimo aggiornamento.")
    st.stop()
table, teams, info = load(tag)
games = next_round(tuple(sorted(set(table["club"]))))
usual = teams["gol_fatti"] / teams["partite"] if teams is not None else pd.Series(dtype=float)
points = fanta.match_points(table, games, usual, out_today(info, games)) if len(games) else None

lineup, best, auction = st.tabs(["La tua formazione", "I migliori della giornata", "Asta"])

with lineup:
    if points is None:
        st.info("La prossima giornata non è ancora in calendario: torna tra qualche giorno.")
    else:
        names = dict(
            zip(
                table["tm_id"].astype(int).tolist(),
                table["ruolo_fanta"] + " · " + table["giocatore"] + " · " + table["club"],
                strict=True,
            )
        )
        saved = [int(p) for p in st.query_params.get("rosa", "").split(",") if p.strip().isdigit()]
        mine = st.multiselect(
            "La tua rosa",
            sorted(names, key=names.get),
            default=[p for p in saved if p in names],
            format_func=names.get,
            placeholder="Scrivi i nomi dei tuoi giocatori",
        )
        if mine:
            st.query_params["rosa"] = ",".join(str(i) for i in mine)
        elif "rosa" in st.query_params:
            del st.query_params["rosa"]
        if len(mine) < 11:
            st.caption(
                "Aggiungi i giocatori della tua rosa (almeno 11): il link della pagina li ricorda."
            )
        if mine:
            module, eleven = fanta.best_eleven(points, mine)
            if module:
                st.subheader(f"Schiera il {module}")
            st.dataframe(
                player_frame(eleven),
                hide_index=True,
                width="stretch",
                height=36 * (len(eleven) + 1) + 4,
                column_config=MATCH_COLUMNS,
            )
            bench = points[points["tm_id"].isin(mine) & ~points["tm_id"].isin(eleven["tm_id"])]
            if len(bench):
                st.caption("Panchina, in ordine di fantapunti attesi")
                st.dataframe(
                    player_frame(bench), hide_index=True, width="stretch",
                    height=36 * (len(bench) + 1) + 4, column_config=MATCH_COLUMNS,
                )  # fmt: skip
            missing = [names[p] for p in mine if p not in set(points["tm_id"].astype(int))]
            if missing:
                st.caption("Senza partita in questa giornata: " + ", ".join(missing))

with best:
    if points is None:
        st.info("La prossima giornata non è ancora in calendario: torna tra qualche giorno.")
    else:
        st.caption(f"Giornata {int(games['giornata'].iloc[0])}")
        for col, role in zip(st.columns(2) + st.columns(2), fanta.ROLES, strict=True):
            col.markdown(f"**{ROLE_NAMES[role]}**")
            top = points[(points["ruolo_fanta"] == role) & ~points["indisponibile"]].head(8)
            col.dataframe(
                player_frame(top).drop(columns=["Ruolo"]),
                hide_index=True,
                width="stretch",
                column_config=MATCH_COLUMNS,
            )

with auction:
    c1, c2 = st.columns(2)
    n_teams = c1.slider("Partecipanti", 6, 14, 10)
    credits = c2.select_slider("Crediti a testa", [250, 300, 500, 1000], value=500)
    left = (38 - teams["partite"]) if teams is not None else pd.Series(dtype=float)
    conceded = teams["gol_subiti"] / teams["partite"] if teams is not None else left
    prices = fanta.auction(table, left, conceded, n_teams, credits)
    role = st.segmented_control(
        "Ruolo", fanta.ROLES, format_func=ROLE_NAMES.get, default="A", key="asta_ruolo"
    )
    shown = prices[prices["ruolo_fanta"] == (role or "A")].head(60)
    st.dataframe(
        player_frame(shown, season=True).drop(columns=["Ruolo"]),
        hide_index=True,
        width="stretch",
        column_config={
            "Presenze attese": st.column_config.NumberColumn(format="%.0f"),
            "Bonus attesi": st.column_config.NumberColumn(
                format="%+.1f",
                help="Gol ×3, assist ×1; portieri: -1 a gol subito, +1 a porta inviolata",
            ),
            "Crediti": st.column_config.NumberColumn(
                format="%d", help="Prezzo suggerito per un'asta classica con questi parametri"
            ),
        },
    )
    st.caption(
        "Per le partite che restano da qui a fine stagione. I crediti si dividono tra i ruoli "
        "come in un'asta classica (circa metà agli attaccanti) e dentro il ruolo in proporzione "
        "ai bonus attesi oltre l'ultimo giocatore che servirebbe a ogni squadra."
    )

st.caption(
    "Ruoli fantacalcio ricavati dal ruolo in campo (trequartisti tra i centrocampisti, ali tra "
    "gli attaccanti): possono non coincidere con il listone ufficiale. Il voto in pagella non è "
    "un dato pubblico ed è preso uguale a 6 per tutti: le differenze vengono dai bonus (gol +3, "
    "assist +1, portieri -1 a gol subito e +1 a porta inviolata) e da chi gioca davvero."
)
