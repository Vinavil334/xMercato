"""xMercato: the record of the 1X2 predictions against the results.

Reads ``previsioni/verifica.csv``, written every morning by the "Previsioni" workflow:
each played match with the probabilities the model gave before kick-off, the result and
the bookmakers' closing odds of the same match.
"""

from __future__ import annotations

from pathlib import Path

import altair as alt
import numpy as np
import pandas as pd
import streamlit as st

from xmercato import app_style
from xmercato.i18n import t, tr_config, tr_frame

PATH = Path(__file__).resolve().parents[1] / "previsioni" / "verifica.csv"
MODEL, BOOK = "Modello", "Bookmaker"
COLORS = {MODEL: app_style.PALETTE[0], BOOK: app_style.REFERENCE}
KINDS = {
    "Tutte": None,
    "Solo pubblicate": "pubblicata",
    "Solo ricostruite": "ricostruita",
}


@st.cache_data(ttl=3600)
def load() -> pd.DataFrame:
    games = pd.read_csv(PATH, dtype={"esito": str, "previsto": str})
    games["quando"] = pd.to_datetime(games["utc"], utc=True).dt.tz_convert("Europe/Rome")
    return games.sort_values("quando", ignore_index=True)


def running_log_loss(games: pd.DataFrame) -> pd.DataFrame:
    """Mean log loss so far, model and bookmakers, after each week of matches."""
    week = games["quando"].dt.tz_localize(None).dt.to_period("W-MON").dt.end_time.dt.normalize()
    by_week = games.assign(settimana=week).groupby("settimana")
    sums = by_week[["log_loss", "log_loss_book"]].sum().cumsum()
    count = by_week.size().cumsum()
    out = pd.DataFrame(
        {MODEL: sums["log_loss"] / count, BOOK: sums["log_loss_book"] / count, "partite": count}
    ).reset_index()
    return out.melt(["settimana", "partite"], [MODEL, BOOK], "Chi", "Log loss media")


def chart(running: pd.DataFrame) -> alt.Chart:
    running = running.assign(Chi=running["Chi"].map(t))
    color = alt.Color(
        "Chi:N",
        scale=alt.Scale(domain=[t(k) for k in COLORS], range=list(COLORS.values())),
        legend=alt.Legend(title=None, orient="top"),
    )
    base = alt.Chart(running).encode(
        x=alt.X("settimana:T", title=None, axis=alt.Axis(format="%d/%m", grid=False)),
        y=alt.Y("Log loss media:Q", scale=alt.Scale(zero=False), title=t("Log loss media")),
        color=color,
    )
    hover = alt.selection_point(fields=["settimana"], nearest=True, on="pointerover", empty=False)
    lines = base.mark_line(strokeWidth=2)
    points = (
        base.mark_point(size=70, filled=True)
        .encode(
            opacity=alt.condition(hover, alt.value(1), alt.value(0)),
            tooltip=[
                alt.Tooltip("settimana:T", title=t("Settimana fino al"), format="%d/%m/%Y"),
                alt.Tooltip("Chi:N", title=t("Chi")),
                alt.Tooltip("Log loss media:Q", title=t("Log loss media"), format=".3f"),
                alt.Tooltip("partite:Q", title=t("Partite")),
            ],
        )
        .add_params(hover)
    )
    return (lines + points).properties(height=280)


def table(games: pd.DataFrame) -> pd.DataFrame:
    probs = games[["p_home", "p_draw", "p_away"]].to_numpy()
    books = games[["p_home_book", "p_draw_book", "p_away_book"]].to_numpy()
    pick = np.array(["1", "X", "2"])
    return pd.DataFrame(
        {
            "Data": games["quando"].dt.strftime("%d/%m/%Y").to_numpy(),
            "Partita": (games["home"] + " – " + games["away"]).to_numpy(),
            "Risultato": (
                games["home_goals"].astype(int).astype(str)
                + "-"
                + games["away_goals"].astype(int).astype(str)
            ).to_numpy(),
            "1": 100 * probs[:, 0],
            "X": 100 * probs[:, 1],
            "2": 100 * probs[:, 2],
            "Previsto": games["previsto"].to_numpy(),
            "Esito": games["esito"].to_numpy(),
            "Azzeccato": (games["previsto"] == games["esito"]).to_numpy(),
            "Bookmaker": np.where(
                np.isnan(books).any(axis=1), "", pick[np.nan_to_num(books).argmax(axis=1)]
            ),
            "Meglio dei bookmaker": (games["log_loss"] < games["log_loss_book"]).to_numpy(),
            "Tipo": games["tipo"].to_numpy(),
        }
    ).iloc[::-1]


app_style.inject()
app_style.hero(
    t("Le previsioni alla prova"),
    t(
        "Ogni mattina il modello dà le probabilità 1X2 della giornata successiva. "
        "Qui le confrontiamo con i risultati e con le quote dei bookmaker."
    ),
    kicker=t("xMercato · Previsioni"),
)

if not PATH.exists():
    st.info(t("Nessuna partita ancora verificata: torna dopo la prossima giornata."))
    st.stop()

games = load()
choice = st.segmented_control(
    t("Quali previsioni"),
    list(KINDS),
    default="Tutte",
    format_func=t,
    help=t(
        "Pubblicate: salvate prima del calcio d'inizio. Ricostruite: le partite di questa "
        "stagione giocate prima che il sito pubblicasse le previsioni, ricalcolate usando solo i "
        "risultati precedenti a ciascuna settimana."
    ),
)
kind = KINDS.get(choice or "Tutte")
shown = games if kind is None else games[games["tipo"] == kind]
if shown.empty:
    st.info(t("Nessuna partita di questo tipo, per ora."))
    st.stop()

hit = (shown["previsto"] == shown["esito"]).mean()
loss = shown["log_loss"].mean()
priced = shown.dropna(subset=["log_loss_book"])
if priced.empty:
    book_hit = book_loss = better = np.nan
else:
    book_pick = np.array(["1", "X", "2"])[
        priced[["p_home_book", "p_draw_book", "p_away_book"]].to_numpy().argmax(axis=1)
    ]
    book_hit = (book_pick == priced["esito"].to_numpy()).mean()
    book_loss = priced["log_loss_book"].mean()
    better = (priced["log_loss"] < priced["log_loss_book"]).mean()
same_loss = priced["log_loss"].mean() if len(priced) else np.nan
published = int((shown["tipo"] == "pubblicata").sum())
app_style.cards(
    [
        (t("Partite verificate"), f"{len(shown)}", t("{n} pubblicate prima del via", n=published), "neutro"),
        (t("Esito più probabile azzeccato"), f"{hit:.0%}", "bookmaker n.d." if np.isnan(book_hit) else f"bookmaker {book_hit:.0%}", "bene" if np.isnan(book_hit) or hit >= book_hit else "attenzione"),
        (t("Log loss media"), f"{loss:.3f}", t("più bassa è meglio") if np.isnan(book_loss) else f"bookmaker {book_loss:.3f} · " + t("più bassa è meglio"), "bene" if np.isnan(book_loss) or same_loss <= book_loss else "attenzione"),
        (t("Partite meglio dei bookmaker"), "n.d." if np.isnan(better) else f"{better:.0%}", t("probabilità più alta sull'esito vero"), "neutro"),
    ]
)  # fmt: skip

st.subheader(t("Log loss media, stagione in corso"))
st.altair_chart(chart(running_log_loss(shown)), width="stretch")
st.caption(
    t(
        "La log loss misura quanto probabilità ha dato ciascuno all'esito che si è verificato: "
        "più bassa è meglio. Un modello che dà sempre un terzo a 1, X e 2 farebbe 1.099. "
        "Le quote dei bookmaker sono quelle di chiusura, senza il loro margine: sono il "
        "riferimento più difficile da battere."
    )
)

st.subheader(t("Partita per partita"))
share = {
    c: st.column_config.ProgressColumn(format="%.0f%%", min_value=0, max_value=100)
    for c in ("1", "X", "2")
}
shown_table = table(shown)
shown_table["Tipo"] = shown_table["Tipo"].map(t)
st.dataframe(
    tr_frame(shown_table),
    hide_index=True,
    width="stretch",
    column_config=tr_config(
        {
            **share,
            "Azzeccato": st.column_config.CheckboxColumn(
                help=t("L'esito più probabile per il modello")
            ),
            "Bookmaker": st.column_config.TextColumn(
                help=t("L'esito più probabile per i bookmaker")
            ),
            "Meglio dei bookmaker": st.column_config.CheckboxColumn(
                help=t("Il modello ha dato più probabilità dei bookmaker all'esito vero")
            ),
            "Tipo": st.column_config.TextColumn(
                help=t("Pubblicata prima del calcio d'inizio, o ricostruita dopo")
            ),
        }
    ),
)
