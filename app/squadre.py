"""xMercato: the transfer window club by club. What each squad lacks and who could come."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from xmercato import i18n, share_card
from xmercato.i18n import t
from xmercato.recommend import deals
from xmercato.recommend.slots import SLOTS
from xmercato.site import data, ui

TOP, NAMES, LISTED = 3, 4, 12  # needs in evidence, names under each, names in the full list
DEAL = {
    "definitivo": "a titolo definitivo",
    "prestito": "in prestito",
    "prestito_diritto": "in prestito con diritto",
    "prestito_obbligo": "in prestito con obbligo",
    "svincolato": "da svincolato",
}


def window_name(tag: str) -> str:
    month, year = tag.rsplit("_", 1)
    return f"{t(month)} {year}"


def deal_rows(table: pd.DataFrame, clubs: set[str]) -> str:
    rows = []
    for d in table.itertuples():
        points = sum(
            p for p, c in ((d.punti_a, d.a), (d.punti_da, d.da)) if c in clubs and pd.notna(p)
        )
        price = ui.money(d.costo_mln) if pd.notna(d.costo_mln) else t("non dichiarato")
        rows.append(
            [
                ui.day(d.data),
                ui.who(d.giocatore, t(DEAL.get(d.tipo, "")), tm_id=d.tm_id),
                ui.who(str(d.da) if pd.notna(d.da) else "–", club=d.da),
                ui.who(str(d.a), club=d.a),
                price,
                ui.money(d.valore_mln),
                ui.num(points, 1, sign=True) if pd.notna(d.valore_mln) else "–",
            ]
        )
    return ui.table(
        [
            (t("Giorno"), ""), (t("Giocatore"), ""), (t("Da"), "wide"), (t("A"), ""),
            (t("Costo"), "n"), (t("Valore"), "n wide"), (t("Punti in classifica"), "n wide"),
        ],
        rows,
    )  # fmt: skip


def all_clubs(tag: str) -> None:
    """The way in: the clubs, and the deals once there are some."""
    needs = data.read("fabbisogni", tag)
    first = needs.sort_values("rango").drop_duplicates("club").sort_values("club")
    lines = {r.club: t("Cerca: {ruolo}", ruolo=ui.slot(r.slot).lower()) for r in first.itertuples()}
    opens = pd.Timestamp(data.info(tag).get("apertura", "2027-01-02"))
    lead = t(
        "Per ogni squadra: i ruoli scoperti e i giocatori che è più probabile vedere arrivare."
    )
    if opens > pd.Timestamp.today():
        lead += " " + t("La finestra apre il {data}.", data=ui.day(opens))
    ui.show(ui.head(t("Che cosa manca a ogni squadra"), lead) + ui.club_grid(lines))
    done = data.read("operazioni", tag)
    if done.empty:
        return
    clubs = set(needs["club"])
    ui.show(
        ui.section(
            t("Le ultime operazioni"),
            t("Che cosa cambia nella classifica finale, secondo il nostro modello."),
        )
        + deal_rows(done.head(30), clubs)
    )
    balance = deals.club_summary(done, clubs)
    ui.show(
        ui.section(t("Chi si è rinforzato"))
        + ui.table(
            [(t("Squadra"), ""), (t("Arrivi"), "n"), (t("Partenze"), "n"), (t("Spesa"), "n"),
             (t("Incassi"), "n wide"), (t("Punti in classifica"), "n")],
            [
                [ui.who(r.club, club=r.club), str(r.arrivi), str(r.partenze), ui.money(r.spesa_mln),
                 ui.money(r.incassi_mln), ui.num(r.punti, 1, sign=True)]
                for r in balance.itertuples()
            ],
        )
    )  # fmt: skip


def where(club: str) -> str:
    """Where a candidate plays now; the files say it in Italian for who has just moved."""
    return club.replace("ha lasciato ", "left ") if i18n.english() else club


def detail(row: pd.Series) -> str:
    age = t("{n} anni", n=f"{row['eta']:.0f}") if pd.notna(row["eta"]) else ""
    return ", ".join(
        x for x in (where(str(row["club_attuale"])), age, ui.money(row["valore_mln"])) if x
    )


def candidates(tag: str, club: str) -> pd.DataFrame:
    """The club's list, without who is out beyond today."""
    rows = data.read("candidati", tag)
    rows = rows[rows["club"] == club].sort_values(["slot", "rango"])
    return rows[~rows["giocatore"].isin(data.still_out(tag)["giocatore"])]


def needs_columns(needs: pd.DataFrame, names: pd.DataFrame) -> str:
    out = ""
    for need in needs.head(TOP).to_dict("records"):
        rows = names[names["slot"] == need["slot"]].head(NAMES)
        items = "".join(
            ui.link(
                "giocatori",
                f"<span><b>{ui.esc(r['giocatore'])}</b><small>{ui.esc(detail(r))}</small></span>"
                f"<em>{ui.num(100 * r['probabilita'], 1)}%</em>",
                id=int(r["tm_id"]),
            )
            for _, r in rows.iterrows()
        )
        out += (
            f"<section><h3>{ui.esc(ui.slot(need['slot']))}</h3>"
            f"<p>{ui.esc(data.why(pd.Series(need)))}</p>"
            f'<div class="x-list">{items}</div></section>'
        )
    return f'<div class="x-needs">{out}</div>'


def squad_table(squad: pd.DataFrame, out: pd.DataFrame) -> str:
    back = out.drop_duplicates("giocatore", keep="last").set_index("giocatore")
    order = {s: k for k, s in enumerate(SLOTS)}
    squad = squad.assign(o=squad["slot"].map(order)).sort_values(
        ["o", "valore"], ascending=[True, False]
    )
    rows = []
    for p in squad.itertuples():
        hurt = ""
        if p.giocatore in back.index:
            r = back.loc[p.giocatore]
            hurt = f"{r['problema']}, rientro: {r['rientro']}" if r["rientro"] else r["problema"]
            if i18n.english():  # the bulletin is in Italian: keep the date
                end = r["rientro_stimato"]
                hurt = f"Out until about {ui.day(end)}" if pd.notna(end) else "Out"
        end = pd.to_datetime(p.scadenza, errors="coerce")
        rows.append(
            [
                ui.who(p.giocatore, tm_id=p.tm_id),
                ui.esc(ui.slot(p.slot)),
                f"{p.eta:.0f}" if pd.notna(p.eta) else "–",
                ui.money(p.valore),
                f"{end:%Y}" if pd.notna(end) else "–",
                ui.esc(str(hurt)),
            ]
        )
    return ui.table(
        [
            (t("Giocatore"), ""), (t("Ruolo"), ""), (t("Età"), "n wide"), (t("Valore"), "n"),
            (t("Contratto"), "n wide"), (t("Fuori per"), "wide"),
        ],
        rows,
    )  # fmt: skip


def one_club(tag: str, club: str) -> None:
    needs = data.read("fabbisogni", tag)
    needs = needs[needs["club"] == club].sort_values("rango")
    squad = data.read("rosa", tag)
    squad = squad[squad["club"] == club]
    names, out = candidates(tag, club), data.still_out(tag, club)
    now = data.today_table()
    stats = []
    if club in now.index:
        me = now.loc[club]
        place = list(now.index).index(club) + 1
        stats = [
            (
                t("Posto previsto"),
                ui.place(place),
                t("con {n} punti", n=ui.num(me["punti_attesi"])),
            ),
            (t("Va in Champions"), ui.pct(me["p_champions"]), t("delle stagioni simulate"))
            if me["p_champions"] >= me["p_retrocessione"]
            else (t("Retrocede"), ui.pct(me["p_retrocessione"]), t("delle stagioni simulate")),
        ]
    stats += [
        (t("Valore della rosa"), ui.money(squad["valore"].sum()), t("{n} giocatori", n=len(squad))),
        (t("Fuori oggi"), str(len(out)), t("infortunati o squalificati")),
    ]
    ui.show(
        ui.flood(club, club)
        + ui.facts(stats)
        + ui.section(
            t("Che cosa le manca"),
            t(
                "I tre ruoli più scoperti e, per ciascuno, i nomi più probabili tra più di mille. "
                "La percentuale è la probabilità che il giocatore arrivi in questa finestra: è "
                "bassa anche per i primi, perché le strade possibili sono tante."
            ),
        )
        + needs_columns(needs, names)
    )

    ui.show(ui.section(t("Tutti i nomi, ruolo per ruolo")))
    roles = list(needs["slot"])
    left, right = st.columns([1, 1])
    role = left.selectbox(t("Ruolo"), roles, format_func=ui.slot, key=f"ruolo_{club}")
    here = names[names["slot"] == role]
    top = float(max(1.0, here["valore_mln"].max())) if len(here) else 1.0
    most = right.slider(t("Spesa massima (milioni)"), 1.0, max(top, 2.0), max(top, 2.0), 1.0, format="%.0f", key=f"spesa_{club}_{role}")  # fmt: skip
    here = here[here["valore_mln"] <= most].head(LISTED)
    helps = here["punti_in_piu"].fillna(0).max() >= 0.5
    if here.empty:
        st.info(t("Nessuno con questa spesa: alza il limite."))
    else:
        ui.show(
            ui.table(
                [
                    (t("Giocatore"), ""), (t("Arriva"), "n"), (t("Valore"), "n"),
                    (t("Minuti giocati, 2025/26"), "wide"), (t("Gol e assist"), "n wide"),
                    *([(t("Punti in più a maggio"), "n wide")] if helps else []),
                ],
                [
                    [
                        ui.who(r["giocatore"], ", ".join(detail(r).split(", ")[:-1]),
                               r["club_attuale"], r["tm_id"]),
                        f"<b>{ui.num(100 * r['probabilita'], 1)}%</b>",
                        ui.money(r["valore_mln"]),
                        ui.ten(r["minuti_quota"]),
                        f"{r['gol']:.0f} + {r['assist']:.0f}",
                        *([ui.num(r["punti_in_piu"], 1, sign=True)] if helps else []),
                    ]
                    for _, r in here.iterrows()
                ],
            )
        )  # fmt: skip

    done = data.read("operazioni", tag)
    if len(done):
        mine = done[(done["a"] == club) | (done["da"] == club)]
        if len(mine):
            ui.show(ui.section(t("Le operazioni fatte")) + deal_rows(mine, {club}))

    ui.show(ui.section(t("La rosa")) + squad_table(squad, out))
    card = share_card.club(
        club,
        t("Mercato di {finestra}", finestra=window_name(tag)),
        [(label, value) for label, value, _ in stats[:3]],
        [
            (
                ui.slot(n["slot"]),
                [
                    (r["giocatore"], detail(r))
                    for _, r in names[names["slot"] == n["slot"]].head(3).iterrows()
                ],
            )
            for n in needs.head(TOP).to_dict("records")
        ],
    )
    st.download_button(
        t("Scarica l'immagine da condividere"),
        card,
        file_name=f"xmercato-{club.lower().replace(' ', '-')}.png",
        mime="image/png",
    )


ui.start()
tag = data.market_tag()
if tag is None:
    ui.show(ui.head(t("Che cosa manca a ogni squadra"), t("I dati arrivano a breve.")))
    st.stop()
clubs = sorted(data.read("rosa", tag)["club"].unique())
asked = st.query_params.get("squadra")
picked = st.selectbox(
    t("Squadra"),
    clubs,
    index=clubs.index(asked) if asked in clubs else None,
    placeholder=t("Vai a una squadra"),
    label_visibility="collapsed",
    width=420,
)
if picked:
    st.query_params["squadra"] = picked
    one_club(tag, picked)
else:
    st.query_params.pop("squadra", None)
    all_clubs(tag)
