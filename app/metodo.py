"""xMercato: how the numbers are made, and how often they turn out right."""

from __future__ import annotations

import numpy as np
import pandas as pd

from xmercato.evaluation import calibration
from xmercato.i18n import t
from xmercato.site import data, ui

CODE = "https://github.com/Vinavil334/xMercato"


def record(games: pd.DataFrame) -> str:
    """How often the likeliest outcome came true, next to two yardsticks."""
    right = float((games["previsto"] == games["esito"]).mean())
    books = games.dropna(subset=["p_home_book"])
    pick = books[["p_home_book", "p_draw_book", "p_away_book"]].to_numpy().argmax(axis=1)
    book = float((np.array(["1", "X", "2"])[pick] == books["esito"]).mean())
    return (
        ui.head(
            t("Quanto ci prendiamo"),
            t(
                "Quante partite di questa Serie A sono finite con l'esito che davamo più probabile, "
                "a confronto con i bookmaker e con chi dice sempre che vince la squadra di casa."
            ),
        )
        + ui.bars(
            [
                ("xMercato", right),
                (t("Bookmaker"), book),
                (t("Sempre la squadra di casa"), float((games["esito"] == "1").mean())),
            ]
        )
        + ui.note(
            t(
                "{n} partite. Quelle giocate prima del 14 dicembre 2026 sono state ricalcolate dopo, "
                "usando solo i risultati che si conoscevano allora.",
                n=len(games),
            )
        )
    )


def honest(games: pd.DataFrame) -> str:
    """When the model says 60%, how often it happens."""
    rows = calibration.reliability(games[["p_home", "p_draw", "p_away"]].to_numpy(), games["esito"])
    return ui.section(
        t("Quando diciamo 60%, succede davvero?"),
        t("Le probabilità di 1, X e 2 date finora, raggruppate, e quante volte si sono avverate."),
    ) + ui.table(
        [(t("Dicevamo"), ""), (t("È successo"), ""), ("", "wide"), (t("Previsioni"), "n")],
        [
            [ui.pct(r.previsto), f"<b>{ui.pct(r.accaduto)}</b>", ui.meter(r.accaduto), str(r.n)]
            for r in rows.itertuples()
        ],
    )


def method() -> str:
    blocks = [
        (
            t("La classifica"),
            t(
                "Dai gol e dalle quote delle partite già giocate, in questa stagione e nelle due "
                "precedenti, stimiamo quanto ogni squadra attacca e difende. Le partite recenti "
                "contano di più. Le quote della partita da prevedere non le usiamo. Poi giochiamo "
                "10.000 volte quelle che mancano, senza chi è infortunato finché non rientra."
            ),
        ),
        (
            t("Il mercato"),
            t(
                "I ruoli scoperti vengono da quanti sono, quanto valgono, contratti, infortuni e "
                "rendimento. La probabilità che un giocatore arrivi viene da come hanno comprato i "
                "club di Serie A dal 2019: nelle finestre 2023–2025, 43 acquisti veri su 100 "
                "erano tra i primi 50 nomi del ruolo."
            ),
        ),
        (
            t("I giocatori"),
            t(
                "Gol e assist previsti pesano le ultime tre stagioni, l'età e il ruolo: sbagliano "
                "il 20% in meno che ripetere i numeri dell'anno prima. I valori futuri seguono la "
                "curva d'età media, non il singolo."
            ),
        ),
        (
            t("Che cosa non vediamo"),
            t(
                "Motivazioni, spogliatoio, stipendi, trattative in corso. A pari punti usiamo la "
                "differenza reti, non gli scontri diretti. I ruoli scoperti sono una lettura della "
                "rosa: da soli non prevedono dove un club comprerà."
            ),
        ),
    ]
    body = "".join(
        f'<div><h3 class="x-h3">{ui.esc(a)}</h3><p>{ui.esc(b)}</p></div>' for a, b in blocks
    )
    link = f'<p class="x-lead" style="margin-top:2rem"><a href="{CODE}">{t("Il codice e lo studio completo sono pubblici")}</a></p>'
    return ui.section(t("Come facciamo i conti")) + f'<div class="x-prose">{body}</div>{link}'


ui.start()
games = data.verified()
if len(games):
    ui.show(record(games) + honest(games) + method())
else:
    ui.show(ui.head(t("Come facciamo i conti")) + method())
