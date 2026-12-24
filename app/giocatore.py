"""xMercato: one player at a time. Seasons, value, projection and players alike.

Reads the files of ``xmercato mercato suggerisci`` (folder ``mercato/``): the squads, the
candidates, the projections and ``carriere_<tag>.csv``, the season-by-season record of
everyone in the first two.
"""

from __future__ import annotations

import io
import re
import unicodedata
from datetime import date
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

from xmercato import app_style, share_card
from xmercato.i18n import t, tr_config, tr_frame
from xmercato.kits import SLOT_NUMBER
from xmercato.models import aging
from xmercato.recommend import careers
from xmercato.recommend.slots import LABELS

FOLDER = Path(__file__).resolve().parents[1] / "mercato"
TM_URL = "https://www.transfermarkt.it/-/profil/spieler/{}"
BLUE = app_style.PALETTE[0]
KEY = "giocatore_id"


@st.cache_data
def load(tag: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    return careers.app_players(FOLDER, tag)


def season_label(year: int) -> str:
    return f"{year}/{str(year + 1)[-2:]}"


def small_chart(seasons: pd.DataFrame, field: str, title: str, fmt: str, kind: str) -> alt.Chart:
    data = seasons.assign(Stagione=seasons["stagione"].map(season_label))
    base = alt.Chart(data).encode(
        x=alt.X("Stagione:O", title=None, axis=alt.Axis(labelAngle=0)),
        y=alt.Y(f"{field}:Q", title=None, axis=alt.Axis(format=fmt, tickCount=4)),
        tooltip=[
            alt.Tooltip("Stagione:O", title=t("Stagione")),
            alt.Tooltip("club:N", title="Club"),
            alt.Tooltip(f"{field}:Q", title=t(title), format=fmt),
            alt.Tooltip("minuti:Q", title=t("Minuti")),
        ],
    )
    if kind == "bar":
        mark = base.mark_bar(color=BLUE, size=26)
    else:
        mark = base.mark_line(color=BLUE, strokeWidth=2) + base.mark_point(
            color=BLUE, filled=True, size=70
        )
    return mark.properties(title=alt.Title(t(title), anchor="start", fontSize=14), height=200)


@st.cache_data(max_entries=200)
def share_image(name, club, chips, stats, seasons_json, number) -> bytes:
    seasons = pd.read_json(io.StringIO(seasons_json))
    return share_card.player_card(name, club, list(chips), list(stats), seasons, number)


def slugify(text: str) -> str:
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", plain.lower()).strip("-")


GROUP_NAMES = {"POR": "portieri", "DIF": "difensori", "CEN": "centrocampisti", "ATT": "attaccanti"}


@st.cache_data
def load_curve(path: str) -> pd.DataFrame:
    return pd.read_csv(path)


def open_similar() -> None:
    picked = st.session_state["simili"].selection.rows
    if picked:
        st.session_state[KEY] = st.session_state["simili_ids"][picked[0]]


app_style.inject()
top = st.container()
tag = careers.latest_tag(FOLDER)
if tag is None:
    st.error(
        t("Mancano le carriere in `mercato/`: arrivano col prossimo aggiornamento del mercato.")
    )
    st.stop()
players, record = load(tag)
players = players.sort_values(["giocatore", "club"], ignore_index=True)
label = (
    players["giocatore"] + " · " + players["club"].fillna("") + " · " + players["slot"].fillna("")
)
names = dict(zip(players["tm_id"].astype(int).tolist(), label, strict=True))

wanted = st.query_params.get("id")
if KEY not in st.session_state:
    first = int(wanted) if wanted and wanted.isdigit() and int(wanted) in names else None
    st.session_state[KEY] = first
tm_id = st.selectbox(
    t("Cerca un giocatore"),
    list(names),
    format_func=names.get,
    key=KEY,
    index=None,
    placeholder=t("Scrivi un nome: rose di Serie A e candidati del mercato"),
)
if tm_id is None:
    with top:
        app_style.hero(
            t("Scheda giocatore"),
            t(
                "Minuti, gol e assist, valore stagione per stagione, la proiezione per la Serie A e i "
                "giocatori più simili per ruolo, età, valore e rendimento."
            ),
            kicker=t("xMercato · Giocatori"),
        )
    st.stop()
st.query_params["id"] = str(tm_id)

me = players.set_index("tm_id").loc[tm_id]
seasons = careers.by_season(record[record["tm_id"] == tm_id])
chips = [
    t(LABELS.get(me["slot"], me["slot"] or "")),
    t("{n} anni", n=f"{me['eta']:.0f}"),
    str(me["campionato"]),
]
expiry = str(me["scadenza"])[:4] if pd.notna(me["scadenza"]) else ""
if expiry:
    chips.append(t("contratto fino al {anno}", anno=expiry))
with top:
    app_style.hero(
        me["giocatore"],
        str(me["club"]),
        kicker=t("xMercato · Giocatori"),
        chips=chips,
        club=me["club"],
        name=str(me["giocatore"]).split()[-1],
        number=SLOT_NUMBER.get(me["slot"], ""),
        note=t("Il numero è quello classico del ruolo"),
    )

last = seasons.iloc[-1] if len(seasons) else None
card_items = (
    [
        (t("Valore"), f"{me['valore']:.1f} mln" if pd.notna(me["valore"]) else "n.d.", "Transfermarkt", "neutro"),
        (
            (t("G+A/90 previsti"), f"{me['ga90_previsti']:.2f}", t("in Serie A, questa stagione"), "bene")
            if pd.notna(me["ga90_previsti"])
            else (t("G+A/90 livello A"), f"{me['ga90_a']:.2f}", t("ultima stagione, riportata alla Serie A"), "bene")
            if pd.notna(me["ga90_a"])
            else (t("G+A/90 previsti"), "n.d.", t("meno di 270 minuti nell'ultima stagione"), "bene")
        ),
        (t("Minuti"), f"{last['minuti']:,.0f}".replace(",", ".") if last is not None else "n.d.", f"{season_label(int(last['stagione']))}, " + t("{p} di quelli della squadra", p=f"{last['quota_minuti']:.0%}") if last is not None else "", "neutro"),
        (t("Gol + assist"), f"{last['gol']:.0f} + {last['assist']:.0f}" if last is not None else "n.d.", f"{season_label(int(last['stagione']))}, " + t("in campionato") if last is not None else "", "neutro"),
    ]
)  # fmt: skip
app_style.cards(card_items)

if seasons.empty:
    st.info(t("Nessuna stagione di campionato nei dati per questo giocatore."))
else:
    cols = st.columns(3)
    charts = [
        ("quota_minuti", "Quota dei minuti della squadra", ".0%", "bar"),
        ("ga90", "Gol + assist ogni 90 minuti", ".2f", "bar"),
        ("valore_fine", "Valore a fine stagione (mln)", ".1f", "line"),
    ]
    for col, (field, title, fmt, kind) in zip(cols, charts, strict=True):
        col.altair_chart(small_chart(seasons, field, title, fmt, kind), width="stretch")
    st.caption(
        t(
            "Solo campionato, con tutte le squadre della stagione sommate. Gol + assist ogni 90 è "
            "vuoto sotto i 270 minuti. Gli xG per giocatore non ci sono: l'archivio gratuito che "
            "li ha si ferma al 2023/24."
        )
    )
    with st.expander(t("Stagione per stagione")):
        st.dataframe(
            tr_frame(
                pd.DataFrame(
                    {
                        "Stagione": seasons["stagione"].map(season_label),
                        "Club": seasons["club"],
                        "Campionato": seasons["campionato"],
                        "Presenze": seasons["partite"].astype(int),
                        "Da titolare": seasons["titolare"].astype(int),
                        "Minuti": seasons["minuti"].astype(int),
                        "Gol": seasons["gol"].astype(int),
                        "Assist": seasons["assist"].astype(int),
                        "Valore a fine stagione": seasons["valore_fine"],
                    }
                ).iloc[::-1]
            ),
            hide_index=True,
            width="stretch",
            column_config=tr_config(
                {"Valore a fine stagione": st.column_config.NumberColumn(format="%.1f mln")}
            ),
        )
    left, right = st.columns(2)
    left.link_button(t("Profilo su Transfermarkt"), TM_URL.format(tm_id), width="stretch")
    right.download_button(
        t("Scarica la scheda come immagine"),
        data=share_image(
            me["giocatore"], str(me["club"]), tuple(chips),
            tuple((label, value) for label, value, _, _ in card_items),
            seasons[["stagione", "quota_minuti", "valore_fine"]].to_json(),
            SLOT_NUMBER.get(me["slot"], ""),
        ),
        file_name=f"xmercato-{slugify(me['giocatore'])}.png",
        mime="image/png",
        width="stretch",
        help=t("Un'immagine 1200×630 da condividere, con i numeri principali e due grafici"),
    )  # fmt: skip

curve_path = FOLDER / f"curve_eta_{tag}.csv"
group = aging.GROUPS.get(me["slot"])
if curve_path.exists() and group and pd.notna(me["eta"]):
    start = {
        "valore": me["valore"],
        "ga90": me["ga90_previsti"] if pd.notna(me["ga90_previsti"]) else me["ga90_a"],
        "quota": me["quota_minuti"],
    }
    ahead = aging.project(load_curve(str(curve_path)), group, me["eta"], start)
    first = int(seasons["stagione"].max()) + 1 if len(seasons) else date.today().year
    st.subheader(t("Le prossime stagioni, secondo l'età"))
    st.dataframe(
        tr_frame(
            pd.DataFrame(
                {
                    "Stagione": [season_label(first + k) for k in ahead["avanti"]],
                    "Età": ahead["eta"],
                    "Valore": ahead["valore"],
                    "G+A/90 livello A": ahead["ga90"],
                    "Quota minuti": 100 * ahead["quota"],
                }
            )
        ),
        hide_index=True,
        width="stretch",
        column_config=tr_config(
            {
                "Valore": st.column_config.NumberColumn(format="%.1f mln"),
                "G+A/90 livello A": st.column_config.NumberColumn(format="%.2f"),
                "Quota minuti": st.column_config.ProgressColumn(
                    format="%.0f%%", min_value=0, max_value=100
                ),
            }
        ),
    )
    st.caption(
        t(
            "Valore, gol + assist e minuti di oggi portati avanti con la curva d'età dei "
            "{gruppo}: come cambiano in media, da un anno all'altro, i giocatori dello stesso "
            "ruolo e della stessa età nei principali campionati europei. Conta solo chi gioca "
            "entrambe le stagioni, quindi per i più anziani la curva è un po' ottimista.",
            gruppo=t(GROUP_NAMES[group]),
        )
    )

st.subheader(t("Giocatori simili"))
alike = careers.similar(players.assign(ga90=players["ga90_a"]), tm_id)
if alike.empty:
    st.write(t("Nessun giocatore dello stesso ruolo da confrontare."))
else:
    st.session_state["simili_ids"] = alike["tm_id"].tolist()
    st.dataframe(
        tr_frame(
            pd.DataFrame(
                {
                    "Giocatore": alike["giocatore"],
                    "Club": alike["club"],
                    "Campionato": alike["campionato"],
                    "Età": alike["eta"].round(0),
                    "Valore": alike["valore"],
                    "Quota minuti": 100 * alike["quota_minuti"],
                    "G+A/90 livello A": alike["ga90"],
                }
            )
        ),
        hide_index=True,
        width="stretch",
        key="simili",
        on_select=open_similar,
        selection_mode="single-row",
        column_config=tr_config(
            {
                "Età": st.column_config.NumberColumn(format="%d"),
                "Valore": st.column_config.NumberColumn(format="%.1f mln"),
                "Quota minuti": st.column_config.ProgressColumn(
                    format="%.0f%%", min_value=0, max_value=100
                ),
                "G+A/90 livello A": st.column_config.NumberColumn(format="%.2f"),
            }
        ),
    )
    st.caption(
        t(
            "Stesso ruolo; vicini per età, valore (conta di più), quota di minuti e gol + assist "
            "ogni 90 nell'ultima stagione, riportati al livello della Serie A. Seleziona una riga "
            "per aprire la sua scheda."
        )
    )
