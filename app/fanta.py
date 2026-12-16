"""xMercato: fantacalcio. Who to field this matchday, and what to pay at the auction."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import streamlit as st

from xmercato import app_style
from xmercato.games import fanta, fanta_inputs
from xmercato.i18n import t
from xmercato.recommend import careers

ROOT = Path(__file__).resolve().parents[1]
FOLDER = ROOT / "mercato"
ROLE_NAMES = {
    "P": t("Portieri"),
    "D": t("Difensori"),
    "C": t("Centrocampisti"),
    "A": t("Attaccanti"),
}


@st.cache_data(ttl=3600)
def load_week(tag: str) -> fanta_inputs.Week:
    return fanta_inputs.week(ROOT, tag)


def player_frame(rows: pd.DataFrame, season: bool = False) -> pd.DataFrame:
    base = {
        t("Ruolo"): rows["ruolo_fanta"],
        t("Giocatore"): rows["giocatore"],
        t("Squadra"): rows["club"],
    }
    if season:
        return pd.DataFrame(
            {
                **base,
                t("Presenze attese"): rows["presenze_attese"],
                t("Bonus attesi"): rows["bonus_stagione"],
                t("Crediti"): rows["crediti"],
            }
        )
    return pd.DataFrame(
        {
            **base,
            t("Avversario"): rows["avversario"],
            t("Gioca"): 100 * rows["p_gioca"],
            t("Se gioca"): rows["fantapunti"],
            t("Atteso"): rows["atteso"],
        }
    )


MATCH_COLUMNS = {
    t("Gioca"): st.column_config.ProgressColumn(
        format="%.0f%%", min_value=0, max_value=100, help=t("Probabilità di giocare")
    ),
    t("Se gioca"): st.column_config.NumberColumn(
        format="%.1f", help=t("Fantapunti attesi se gioca: voto 6 più i bonus attesi")
    ),
    t("Atteso"): st.column_config.NumberColumn(
        format="%.2f", help=t("Fantapunti attesi tenendo conto della probabilità di giocare")
    ),
}

app_style.inject()
app_style.hero(
    t("Fantacalcio"),
    t(
        "Chi schierare questa giornata e quanto spendere all'asta, con le previsioni delle partite, "
        "gol e assist attesi e infortuni."
    ),
    kicker=t("xMercato · Giochi"),
)
tag = careers.latest_tag(FOLDER)
if tag is None:
    st.error(t("Mancano i dati del mercato: arrivano col prossimo aggiornamento."))
    st.stop()
week = load_week(tag)
table, teams, games, points = week.table, week.teams, week.games, week.points

lineup, advice, best, auction = st.tabs(
    [
        t("La tua formazione"),
        t("Consigli della settimana"),
        t("I migliori della giornata"),
        t("Asta"),
    ]
)

with lineup:
    if points is None:
        st.info(t("La prossima giornata non è ancora in calendario: torna tra qualche giorno."))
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
            t("La tua rosa"),
            sorted(names, key=names.get),
            default=[p for p in saved if p in names],
            format_func=names.get,
            placeholder=t("Scrivi i nomi dei tuoi giocatori"),
        )
        if mine:
            st.query_params["rosa"] = ",".join(str(i) for i in mine)
        elif "rosa" in st.query_params:
            del st.query_params["rosa"]
        if len(mine) < 11:
            st.caption(
                t(
                    "Aggiungi i giocatori della tua rosa (almeno 11): il link della pagina li ricorda."
                )
            )
        if mine:
            module, eleven = fanta.best_eleven(points, mine)
            if module:
                st.subheader(t("Schiera il {module}", module=module))
            st.dataframe(
                player_frame(eleven),
                hide_index=True,
                width="stretch",
                height=36 * (len(eleven) + 1) + 4,
                column_config=MATCH_COLUMNS,
            )
            bench = points[points["tm_id"].isin(mine) & ~points["tm_id"].isin(eleven["tm_id"])]
            if len(bench):
                st.caption(t("Panchina, in ordine di fantapunti attesi"))
                st.dataframe(
                    player_frame(bench), hide_index=True, width="stretch",
                    height=36 * (len(bench) + 1) + 4, column_config=MATCH_COLUMNS,
                )  # fmt: skip
            missing = [names[p] for p in mine if p not in set(points["tm_id"].astype(int))]
            if missing:
                st.caption(t("Senza partita in questa giornata: ") + ", ".join(missing))

TIP_TITLES = {
    "schiera": (t("Da schierare"), t("I fantapunti attesi più alti tra chi è disponibile.")),
    "sorpresa": (
        t("Le sorprese"),
        t(
            "Di solito non tra i primi del ruolo, ma questa settimana hanno una partita più "
            "favorevole del solito."
        ),
    ),
    "evita": (
        t("Da evitare"),
        t(
            "Di solito tra i primi del ruolo, ma questa settimana rendono meno: partita difficile, "
            "infortunio o squalifica."
        ),
    ),
}


def tip_frame(rows: pd.DataFrame) -> pd.DataFrame:
    why = rows["avversario"].where(~rows["indisponibile"], t("indisponibile"))
    return pd.DataFrame(
        {
            t("Giocatore"): rows["giocatore"],
            t("Squadra"): rows["club"],
            t("Avversario"): why,
            t("Atteso"): rows["atteso"],
            t("Rispetto al solito"): rows["differenza"],
        }
    )


with advice:
    if points is None:
        st.info(t("La prossima giornata non è ancora in calendario: torna tra qualche giorno."))
    else:
        role = st.segmented_control(
            t("Ruolo"), fanta.ROLES, format_func=ROLE_NAMES.get, default="A", key="consigli_ruolo"
        )
        tips = fanta.tips(points[points["ruolo_fanta"] == (role or "A")], n=5)
        for kind in fanta.TIPS:
            title, note = TIP_TITLES[kind]
            box = st.container(border=True)
            box.markdown(f"**{title}**")
            box.caption(note)
            rows = tips[tips["consiglio"] == kind]
            if rows.empty:
                box.caption(t("Nessuno questa settimana."))
                continue
            box.dataframe(
                tip_frame(rows),
                hide_index=True,
                width="stretch",
                column_config={
                    t("Atteso"): st.column_config.NumberColumn(
                        format="%.1f", help=t("Fantapunti attesi in questa giornata")
                    ),
                    t("Rispetto al solito"): st.column_config.NumberColumn(
                        format="%+.1f",
                        help=t("Differenza dai fantapunti di una sua partita normale"),
                    ),
                },
            )
        st.caption(
            t(
                "Una partita normale: i gol che la sua squadra segna (o subisce, per i portieri) in "
                "media in questa stagione e la sua solita probabilità di giocare. La differenza "
                "viene dall'avversario, da casa o trasferta e dagli assenti, anche quelli della "
                "sua squadra."
            )
        )

with best:
    if points is None:
        st.info(t("La prossima giornata non è ancora in calendario: torna tra qualche giorno."))
    else:
        st.caption(t("Giornata {x}", x=f"{int(games['giornata'].iloc[0])}"))
        for col, role in zip(st.columns(2) + st.columns(2), fanta.ROLES, strict=True):
            col.markdown(f"**{ROLE_NAMES[role]}**")
            top = points[(points["ruolo_fanta"] == role) & ~points["indisponibile"]].head(8)
            col.dataframe(
                player_frame(top).drop(columns=[t("Ruolo")]),
                hide_index=True,
                width="stretch",
                column_config=MATCH_COLUMNS,
            )

with auction:
    c1, c2 = st.columns(2)
    n_teams = c1.slider(t("Partecipanti"), 6, 14, 10)
    credits = c2.select_slider(t("Crediti a testa"), [250, 300, 500, 1000], value=500)
    left = (38 - teams["partite"]) if teams is not None else pd.Series(dtype=float)
    conceded = teams["gol_subiti"] / teams["partite"] if teams is not None else left
    prices = fanta.auction(table, left, conceded, n_teams, credits)
    role = st.segmented_control(
        t("Ruolo"), fanta.ROLES, format_func=ROLE_NAMES.get, default="A", key="asta_ruolo"
    )
    shown = prices[prices["ruolo_fanta"] == (role or "A")].head(60)
    st.dataframe(
        player_frame(shown, season=True).drop(columns=[t("Ruolo")]),
        hide_index=True,
        width="stretch",
        column_config={
            t("Presenze attese"): st.column_config.NumberColumn(format="%.0f"),
            t("Bonus attesi"): st.column_config.NumberColumn(
                format="%+.1f",
                help=t("Gol ×3, assist ×1; portieri: -1 a gol subito, +1 a porta inviolata"),
            ),
            t("Crediti"): st.column_config.NumberColumn(
                format="%d", help=t("Prezzo suggerito per un'asta classica con questi parametri")
            ),
        },
    )
    st.caption(
        t(
            "Per le partite che restano da qui a fine stagione. I crediti si dividono tra i ruoli "
            "come in un'asta classica (circa metà agli attaccanti) e dentro il ruolo in proporzione "
            "ai bonus attesi oltre l'ultimo giocatore che servirebbe a ogni squadra."
        )
    )

st.caption(
    t(
        "Ruoli fantacalcio ricavati dal ruolo in campo (trequartisti tra i centrocampisti, ali tra "
        "gli attaccanti): possono non coincidere con il listone ufficiale. Il voto in pagella non è "
        "un dato pubblico ed è preso uguale a 6 per tutti: le differenze vengono dai bonus (gol +3, "
        "assist +1, portieri -1 a gol subito e +1 a porta inviolata) e da chi gioca davvero."
    )
)
