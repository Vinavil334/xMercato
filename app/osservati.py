"""xMercato: watchlist. Pick players, keep them in the link, see what changed this week."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import streamlit as st

from xmercato import app_style
from xmercato.i18n import t
from xmercato.recommend import watchlist

FOLDER = Path(__file__).resolve().parents[1] / "mercato"
NOTICE_HELP = t(
    "Rispetto alla settimana prima: infortuni e rientri (dal bollettino DAZN del venerdì), "
    "gol e assist degli attaccanti di Serie A, probabilità che una squadra che ne ha bisogno "
    "lo prenda (pagina Mercato)."
)


@st.cache_data
def load(mtime: float) -> pd.DataFrame | None:
    return watchlist.read(FOLDER / watchlist.FILE)


def day(week: str) -> str:
    return pd.Timestamp(week).strftime("%d/%m/%Y")


def status(row: pd.Series) -> str:
    out = "" if pd.isna(row["indisponibile"]) else str(row["indisponibile"])
    if not out:
        return "disponibile"
    back = "" if pd.isna(row["rientro"]) else watchlist.when(str(row["rientro"]))
    return t("fuori: {out}", out=out) + (t(" (rientro {back})", back=back) if back else "")


def delta(now, before, fmt: str = "{:.0f}") -> str:
    if pd.isna(now):
        return ""
    text = fmt.format(now)
    if pd.notna(before) and now != before:
        text += " (" + ("+" if now > before else "") + fmt.format(now - before) + ")"
    return text


app_style.inject()
app_style.hero(
    t("Osservati"),
    t(
        "I giocatori che vuoi seguire e cosa è cambiato per loro in una settimana: infortuni, gol e "
        "assist, probabilità di un trasferimento in Serie A. La lista resta nel link della pagina: "
        "salvalo nei preferiti per ritrovarla."
    ),
    kicker=t("xMercato · Lista personale"),
)
path = FOLDER / watchlist.FILE
history = load(path.stat().st_mtime) if path.exists() else None
if history is None or history.empty:
    st.info(t("L'archivio settimanale arriva col prossimo aggiornamento del mercato."))
    st.stop()

weeks = sorted(history["settimana"].unique())
latest = history[history["settimana"] == weeks[-1]].sort_values(["club", "giocatore"])
names = dict(zip(latest["tm_id"], latest["giocatore"] + " (" + latest["club"] + ")", strict=True))

wanted = []
for part in st.query_params.get("ids", "").split(","):
    if part.strip().isdigit() and int(part) in names:
        wanted.append(int(part))
chosen = st.multiselect(
    t("Giocatori da seguire"),
    list(names),
    default=wanted,
    format_func=names.get,
    placeholder=t("Scrivi un nome: rose di Serie A e candidati"),
)
if chosen:
    st.query_params["ids"] = ",".join(str(i) for i in chosen)
elif "ids" in st.query_params:
    del st.query_params["ids"]

since = t("dal {x}", x=f"{day(weeks[-2])}") if len(weeks) > 1 else t("prima settimana in archivio")
st.caption(
    t(
        "Settimana del {x}, confronto {since}. {x2} settimane in archivio.",
        x=f"{day(weeks[-1])}",
        since=since,
        x2=f"{len(weeks)}",
    )
)

table = watchlist.changes(history, chosen) if chosen else pd.DataFrame()
if chosen and not table.empty:
    shown = pd.DataFrame(
        {
            t("Giocatore"): table["giocatore"],
            t("Club"): table["club"],
            t("Stato"): table.apply(status, axis=1),
            t("Novità della settimana"): table["novita"],
            t("Partite"): [
                delta(n, b) for n, b in zip(table["partite"], table["partite_prima"], strict=True)
            ],
            t("Gol+assist"): [
                delta(n, b) for n, b in zip(table["gol_assist"], table["gol_assist_prima"], strict=True)
            ],
            t("Probabilità d'acquisto"): [
                delta(100 * n, 100 * b, "{:.1f}%")
                for n, b in zip(table["probabilita"], table["probabilita_prima"], strict=True)
            ],
            t("Più interessata"): table["club_interessato"].astype("string").fillna(""),
            t("Squadre interessate"): table["club_interessati"],
            t("Scheda"): "/giocatori?id=" + table["tm_id"].astype(int).astype(str),
        }
    )  # fmt: skip
    st.dataframe(
        shown,
        hide_index=True,
        width="stretch",
        column_config={
            t("Novità della settimana"): st.column_config.TextColumn(
                help=NOTICE_HELP, width="large"
            ),
            t("Partite"): st.column_config.TextColumn(
                help=t("Partite di campionato in questa stagione (solo attaccanti di Serie A)")
            ),
            t("Gol+assist"): st.column_config.TextColumn(
                help=t("Gol più assist in campionato (solo attaccanti di Serie A)")
            ),
            t("Probabilità d'acquisto"): st.column_config.TextColumn(
                help=t(
                    "La più alta tra le squadre di Serie A che ne hanno bisogno, per la "
                    "prossima finestra"
                )
            ),
            t("Squadre interessate"): st.column_config.NumberColumn(
                help=t("Quante squadre lo hanno tra i candidati")
            ),
            t("Scheda"): st.column_config.LinkColumn(display_text=t("Apri")),
        },
    )
elif not chosen:
    st.info(t("Scegli qualche giocatore: vedi subito le novità della settimana."))

st.subheader(t("Le novità della settimana in Serie A"))
if len(weeks) < 2:
    st.caption(t("Servono due settimane in archivio."))
    st.stop()
before = history[history["settimana"] == weeks[-2]].set_index("tm_id")
now = latest.set_index("tm_id")
common = now.index.intersection(before.index)
out_now = now.loc[common, "indisponibile"].fillna("") != ""
out_before = before.loc[common, "indisponibile"].fillna("") != ""
new_out = now.loc[common[out_now & ~out_before]]
back = now.loc[common[~out_now & out_before]]
c1, c2 = st.columns(2)
with c1:
    st.markdown(t("**Nuovi indisponibili** ({x})", x=f"{len(new_out)}"))
    st.dataframe(
        pd.DataFrame(
            {
                t("Giocatore"): new_out["giocatore"],
                t("Club"): new_out["club"],
                t("Problema"): new_out["indisponibile"],
                t("Rientro"): new_out["rientro"].fillna("").map(watchlist.when),
            }
        ),
        hide_index=True,
        width="stretch",
    )
with c2:
    st.markdown(t("**Di nuovo disponibili** ({x})", x=f"{len(back)}"))
    st.dataframe(
        pd.DataFrame({t("Giocatore"): back["giocatore"], t("Club"): back["club"]}),
        hide_index=True,
        width="stretch",
    )
