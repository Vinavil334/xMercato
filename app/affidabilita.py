"""xMercato: how good are the models? This season's predictions live, the rest on the past."""

from __future__ import annotations

from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

from xmercato import app_style
from xmercato.evaluation import calibration
from xmercato.i18n import t

PATH = Path(__file__).resolve().parents[1] / "previsioni" / "verifica.csv"
MODEL, BOOK = "Modello", "Bookmaker"
COLORS = {MODEL: app_style.PALETTE[0], BOOK: app_style.REFERENCE}
STUDY = "https://github.com/Vinavil334/xMercato/blob/main/docs/STUDIO.md"

# Back-tests in docs/STUDIO.md: what each model predicts, on which period, against what.
PAST = [
    ("Risultato delle partite (1X2)", "Classifica, Previsioni", "stagioni 2020–2025",
     "53,6% di esiti azzeccati, log loss 0,981", "Bookmaker 54,5%, 0,962",
     "Vicino ai bookmaker, non alla pari"),
    ("Gol + assist del giocatore", "Schede, Fantacalcio", "2019–2025, 1.872 giocatori",
     "Errore 0,091 ogni 90 minuti", "Come l'anno scorso: 0,112",
     "20% meglio della stagione precedente"),
    ("Valore di mercato fra un anno", "Sottovalutati, curve d'età", "2021–2025, 36.460 casi",
     "Errore tipico 32,9%", "Valore invariato: 40,0%", "Meglio, soprattutto sopra i 10 mln"),
    ("Chi una squadra comprerà", "Fabbisogni e candidati", "finestre 2023–2025",
     "Acquisto vero nei primi 50 il 43% delle volte", "A caso: 4%",
     "Utile per restringere la lista"),
    ("Buon acquisto", "Candidati, Mercato live", "estati 2021–2024, acquisti definitivi",
     "Brier 0,236, AUC 0,62", "Frequenza per ruolo: 0,246",
     "Distingue poco: solo tre fasce"),
    ("Ruoli più urgenti", "Fabbisogni", "finestre 2023–2025",
     "27% degli acquisti nei due ruoli più urgenti", "A caso: 25%",
     "Debole: è un'indicazione, non una previsione"),
]  # fmt: skip


@st.cache_data(ttl=3600)
def load() -> pd.DataFrame:
    return pd.read_csv(PATH, dtype={"esito": str, "previsto": str})


def calibration_chart(games: pd.DataFrame) -> alt.LayerChart:
    rows = []
    for who, cols in (
        (MODEL, ["p_home", "p_draw", "p_away"]),
        (BOOK, ["p_home_book", "p_draw_book", "p_away_book"]),
    ):
        part = calibration.reliability(games[cols].to_numpy(), games["esito"])
        rows.append(part.assign(Chi=who))
    data = pd.concat(rows, ignore_index=True)
    data["Chi"] = data["Chi"].map(t)
    data["Previsto"], data["Accaduto"] = 100 * data["previsto"], 100 * data["accaduto"]
    scale = alt.Scale(domain=[0, 100])
    color = alt.Color(
        "Chi:N",
        scale=alt.Scale(domain=[t(k) for k in COLORS], range=list(COLORS.values())),
        legend=alt.Legend(title=None, orient="top"),
    )
    diagonal = (
        alt.Chart(pd.DataFrame({"x": [0, 100], "y": [0, 100]}))
        .mark_line(strokeDash=[4, 4], color=app_style.REFERENCE, strokeWidth=1)
        .encode(x="x:Q", y="y:Q")
    )
    base = alt.Chart(data).encode(
        x=alt.X("Previsto:Q", scale=scale, title=t("Probabilità data (%)")),
        y=alt.Y("Accaduto:Q", scale=scale, title=t("Quante volte è successo (%)")),
        color=color,
    )
    lines = base.mark_line(strokeWidth=2)
    dots = base.mark_circle(size=90, opacity=1, stroke="white", strokeWidth=2).encode(
        tooltip=[
            alt.Tooltip("Chi:N", title=t("Chi")),
            alt.Tooltip("Previsto:Q", title=t("Probabilità media data"), format=".0f"),
            alt.Tooltip("Accaduto:Q", title=t("Successo davvero (%)"), format=".0f"),
            alt.Tooltip("n:Q", title=t("Previsioni")),
        ]
    )
    return (diagonal + lines + dots).properties(height=320)


def hits_chart(games: pd.DataFrame) -> alt.Chart:
    weekly = calibration.by_matchday(games)
    long = weekly.melt(["settimana", "partite"], ["modello", "bookmaker"], "Chi", "Azzeccati")
    long["Chi"] = long["Chi"].map({"modello": t(MODEL), "bookmaker": t(BOOK)})
    long["Azzeccati"] = 100 * long["Azzeccati"]
    return (
        alt.Chart(long)
        .mark_line(strokeWidth=2, point=alt.OverlayMarkDef(size=50, filled=True))
        .encode(
            x=alt.X(
                "settimana:T",
                title=None,
                axis=alt.Axis(format="%d/%m", grid=False, labelOverlap=True, tickCount=8),
            ),
            y=alt.Y(
                "Azzeccati:Q", title=t("Esiti azzeccati finora (%)"), scale=alt.Scale(zero=False)
            ),
            color=alt.Color(
                "Chi:N",
                scale=alt.Scale(domain=[t(k) for k in COLORS], range=list(COLORS.values())),
                legend=alt.Legend(title=None, orient="top"),
            ),
            tooltip=[
                alt.Tooltip("settimana:T", title=t("Fino al"), format="%d/%m/%Y"),
                alt.Tooltip("Chi:N", title=t("Chi")),
                alt.Tooltip("Azzeccati:Q", title=t("Azzeccati"), format=".1f"),
                alt.Tooltip("partite:Q", title=t("Partite")),
            ],
        )
        .properties(height=260)
    )


app_style.inject()
app_style.hero(
    t("Quanto ci azzecca"),
    t(
        "Ogni modello del sito messo alla prova: le previsioni di questa stagione contro "
        "risultati e bookmaker, giornata dopo giornata, e gli altri modelli verificati sulle "
        "stagioni passate."
    ),
    kicker=t("xMercato · Trasparenza"),
)

st.subheader(t("Le previsioni di questa stagione"))
if not PATH.exists():
    st.info(t("Nessuna partita ancora verificata: torna dopo la prossima giornata."))
else:
    games = load()
    hit = (games["previsto"] == games["esito"]).mean()
    priced = games.dropna(subset=["p_home_book"])
    book_pick = (
        priced[["p_home_book", "p_draw_book", "p_away_book"]].to_numpy().argmax(axis=1).astype(int)
    )
    book_hit = (pd.Series(["1", "X", "2"]).iloc[book_pick].to_numpy() == priced["esito"]).mean()
    app_style.cards(
        [
            (t("Partite verificate"), f"{len(games)}", t("{n} pubblicate prima del via", n=(games["tipo"] == "pubblicata").sum()), "neutro"),
            (t("Esiti azzeccati"), f"{hit:.0%}", f"bookmaker {book_hit:.0%}", "bene" if hit >= book_hit else "attenzione"),
            (t("Log loss media"), f"{games['log_loss'].mean():.3f}", f"bookmaker {priced['log_loss_book'].mean():.3f} · " + t("più bassa è meglio"), "neutro"),
        ]
    )  # fmt: skip
    left, right = st.columns(2, gap="large")
    with left:
        st.markdown(f"**{t('Quando diciamo 60%, succede il 60% delle volte?')}**")
        st.altair_chart(calibration_chart(games), width="stretch")
        st.caption(
            t(
                "Ogni partita dà tre probabilità (1, X, 2), raggruppate per valore. Sulla "
                "diagonale un modello perfettamente calibrato; sopra, l'evento è successo più "
                "spesso di quanto detto. Con poche partite i punti ballano: conta la tendenza."
            )
        )
    with right:
        st.markdown(f"**{t('Esiti azzeccati, settimana dopo settimana')}**")
        st.altair_chart(hits_chart(games), width="stretch")
        st.caption(
            t(
                "Quota cumulata di partite in cui l'esito più probabile era quello giusto. "
                "Partita per partita nella pagina [Previsioni](/previsioni)."
            )
        )

st.subheader(t("Gli altri modelli, verificati sul passato"))
for row in range(0, len(PAST), 3):
    for col, (what, where, period, result, ref, short) in zip(
        st.columns(3), PAST[row : row + 3], strict=False
    ):
        box = col.container(border=True)
        box.markdown(f"**{t(what)}**")
        box.caption(f"{t(where)} · {t('provato su')} {t(period)}")
        box.markdown(f"{t(result)}  \n{t('Riferimento')}: {t(ref)}")
        box.caption(t(short))
st.caption(
    t(
        "Ogni modello è stato stimato su un periodo e provato su uno successivo, senza guardare "
        "i dati della prova. Metodo e numeri completi in [docs/STUDIO.md]({url}).",
        url=STUDY,
    )
)
