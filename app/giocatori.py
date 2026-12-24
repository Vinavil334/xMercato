"""xMercato: a player's page, and the players worth more than they cost."""

from __future__ import annotations

from datetime import date

import pandas as pd
import streamlit as st

from xmercato import share_card
from xmercato.i18n import t
from xmercato.models import aging
from xmercato.recommend import careers, replacement
from xmercato.recommend.slots import SLOTS
from xmercato.site import clubs, data, ui

KEY = "giocatore_id"
GAP = 1.6  # a fair value this many times the listed one is beyond the model's usual error
PAST = 5  # seasons shown


def season_label(year: int) -> str:
    return f"{year % 100:02d}/{(year + 1) % 100:02d}"


def bargains(tag: str) -> None:
    ui.show(
        ui.section(
            t("Valgono più di quanto costano"),
            t(
                "Per minuti, gol, assist, età e campionato ci aspetteremmo una quotazione più alta "
                "di quella di Transfermarkt. È un punto di partenza per guardarli giocare."
            ),
        )
    )
    a, b, c = st.columns(3)
    role = a.selectbox(
        t("Ruolo"), list(SLOTS), index=None, format_func=ui.slot, placeholder=t("Tutti")
    )
    age = b.slider(t("Età massima"), 17, 38, 27)
    cost = c.select_slider(t("Valore massimo (milioni)"), [1, 2, 5, 10, 20, 40, 80], value=20)
    rows = data.bargains(tag, date.today().isoformat())
    rows = rows[
        (rows["rapporto"] >= GAP)
        & (rows["eta"] <= age)
        & (rows["valore"] <= cost)
        & (rows["quota_minuti"].fillna(0) >= 0.4)
    ]
    if role:
        rows = rows[rows["slot"] == role]
    if rows.empty:
        st.info(t("Nessuno con questi filtri: allarga età o valore."))
        return
    ui.show(
        ui.table(
            [
                (t("Giocatore"), ""), (t("Ruolo"), "wide"), (t("Costa"), "n"), (t("Varrebbe"), "n"),
                (t("Minuti giocati"), "wide"),
            ],
            [
                [
                    ui.who(r.giocatore, f"{r.club}, " + t("{n} anni", n=f"{r.eta:.0f}"), r.club, r.tm_id),
                    ui.esc(ui.slot(r.slot)),
                    ui.money(r.valore),
                    f"<b>{ui.money(r.valore_equo)}</b>",
                    ui.meter(r.quota_minuti),
                ]
                for r in rows.head(20).itertuples()
            ],
        )
    )  # fmt: skip


def years(me: pd.Series, seasons: pd.DataFrame, ahead: pd.DataFrame) -> str:
    """The player's seasons in columns: value as a bar, numbers under it, then the next ones."""
    seasons = seasons.tail(PAST)
    first = int(seasons["stagione"].max()) + 1 if len(seasons) else data.season_start()
    top = max(
        [*seasons["valore_fine"].fillna(0), *(ahead["valore"].fillna(0) if len(ahead) else []), 0.1]
    )
    columns = [
        {
            "old": k < len(seasons) - 3, "next": False, "value": s.valore_fine,
            "label": season_label(int(s.stagione)), "min": ui.pct(s.quota_minuti),
            "goals": f"{s.gol:.0f}", "assists": f"{s.assist:.0f}",
        }
        for k, s in enumerate(seasons.itertuples())
    ] + [
        {
            "old": False, "next": True, "value": a.valore, "label": season_label(first + k),
            "min": "", "goals": "", "assists": "",
        }
        for k, a in enumerate(ahead.itertuples())
    ]  # fmt: skip

    def row(label: str, cell, css: str = "c") -> str:
        cells = "".join(
            f'<div class="{css} {"old" if c["old"] else ""} {"next" if c["next"] else ""}">{cell(c)}</div>'
            for c in columns
        )
        return f'<div class="l {css if css == "y" else ""}">{label}</div>{cells}'

    def bar(c: dict) -> str:
        value = 0 if pd.isna(c["value"]) else c["value"]
        return f'{ui.num(c["value"], 1 if value < 10 else 0)}<i style="--h:{value / top:.3f}"></i>'

    shown = sum(not c["old"] for c in columns)
    return (
        f"<style>@container (max-width: 760px) {{ .x-years {{ --k: {shown} !important; }} }}</style>"
        f'<div class="x-years" style="--k:{len(columns)};--c:{clubs.solid(me["club"])}">'
        + row(t("Valore, milioni"), bar, "bar")
        + row("", lambda c: c["label"], "y")
        + row(t("Minuti"), lambda c: c["min"])
        + row(t("Gol"), lambda c: c["goals"])
        + row(t("Assist"), lambda c: c["assists"])
        + "</div>"
    )


def duel(everyone: pd.DataFrame, me: pd.Series, other: pd.Series) -> str:
    """The two players on the measures of the role: each bar is the share of players behind."""
    level = everyone.assign(gol90=everyone["gol90_a"], assist90=everyone["assist90_a"])
    ids = [int(me["tm_id"]), int(other["tm_id"])]
    long = careers.percentiles(level, ids, me["slot"]).set_index(["asse", "tm_id"])
    names = {
        "Minuti": t("Minuti"), "Da titolare": t("Da titolare"), "Gol/90": t("Gol ogni 90 minuti"),
        "Assist/90": t("Assist ogni 90 minuti"), "G+A/90 previsti": t("Gol e assist previsti"),
        "Valore": t("Valore"), "Giovane": t("Gioventù"),
        "Contrasti+intercetti/90": t("Palloni recuperati"), "Duelli vinti %": t("Duelli vinti"),
        "Passaggi chiave/90": t("Passaggi chiave"),
    }  # fmt: skip

    def raw(axis: str, value: float) -> str:
        if pd.isna(value):
            return "–"
        if axis in ("Minuti", "Da titolare"):
            return ui.pct(value)
        if axis == "Valore":
            return ui.money(value)
        if axis == "Giovane":
            return t("{n} anni", n=f"{abs(value):.0f}")
        return ui.num(value, 2)

    colors = clubs.pair(me["club"], other["club"])
    head = (
        f'<div><span></span><span class="who" style="text-align:right">{ui.esc(me["giocatore"])}</span>'
        f'<span></span><span class="who">{ui.esc(other["giocatore"])}</span><span></span></div>'
    )
    body = ""
    for axis in dict.fromkeys(long.index.get_level_values("asse")):
        a, b = (long.loc[(axis, i)] for i in ids)
        if pd.isna(a["percentile"]) and pd.isna(b["percentile"]):
            continue
        bars = [
            f'<span class="bar {side}"><i style="--c:{c};--p:{0 if pd.isna(x["percentile"]) else x["percentile"]:.0f}"></i></span>'
            for x, c, side in ((a, colors[0], "l"), (b, colors[1], ""))
        ]
        body += (
            f'<div><span class="v">{raw(axis, a["valore_asse"])}</span>{bars[0]}'
            f'<span class="m">{names.get(axis, axis)}</span>{bars[1]}'
            f'<span class="v">{raw(axis, b["valore_asse"])}</span></div>'
        )
    return f'<div class="x-duel">{head}{body}</div>'


def one_player(tag: str, everyone: pd.DataFrame, record: pd.DataFrame, tm_id: int) -> None:
    me = everyone.set_index("tm_id", drop=False).loc[tm_id]
    seasons = careers.by_season(record[record["tm_id"] == tm_id])
    last = seasons.iloc[-1] if len(seasons) else None
    about = [ui.slot(me["slot"]), str(me["club"])]
    if pd.notna(me["eta"]):
        about.append(t("{n} anni", n=f"{me['eta']:.0f}"))
    if pd.notna(me["scadenza"]):
        about.append(t("contratto fino al {anno}", anno=str(me["scadenza"])[:4]))
    stats = [(t("Valore"), ui.money(me["valore"]), "Transfermarkt")]
    if last is not None:
        year = season_label(int(last["stagione"]))
        stats += [
            (t("Minuti"), ui.pct(last["quota_minuti"]), t("di quelli della squadra, {anno}", anno=year)),
            (t("Gol e assist"), f"{last['gol']:.0f} + {last['assist']:.0f}", t("in campionato, {anno}", anno=year)),
        ]  # fmt: skip
    if pd.notna(me["ga90_previsti"]) and me["slot"] != "POR":
        stats.append(
            (
                t("Previsti quest'anno"),
                ui.num(me["ga90_previsti"], 2),
                t("gol e assist ogni 90 minuti"),
            )
        )
    ui.show(ui.flood(me["giocatore"], me["club"], ", ".join(about)) + ui.facts(stats))

    curve, group = data.read("curve_eta", tag), aging.GROUPS.get(me["slot"])
    ahead = pd.DataFrame()
    if len(curve) and group and pd.notna(me["eta"]) and pd.notna(me["valore"]):
        ahead = aging.project(
            curve, group, me["eta"],
            {"valore": me["valore"], "ga90": me["ga90_a"], "quota": me["quota_minuti"]},
        )  # fmt: skip
    if len(seasons) or len(ahead):
        ui.show(
            ui.section(
                t("Le sue stagioni, e le prossime tre"),
                t(
                    "Tratteggiato, quanto varrà se segue la curva d'età di chi gioca nel suo ruolo "
                    "nei principali campionati europei."
                ),
            )
            + years(me, seasons, ahead)
        )

    ui.show(
        ui.section(
            t("Chi gioca come lui"),
            t(
                "Stesso ruolo e numeri simili nell'ultima stagione, portati al livello della Serie A."
            ),
        )
    )
    left, right = st.columns(2)
    top = float(max(2.0, me["valore"] if pd.notna(me["valore"]) else 20.0))
    cost = left.slider(t("Valore massimo (milioni)"), 1.0, max(top, 100.0), top, 1.0, format="%.0f", key=f"costo_{tm_id}")  # fmt: skip
    age = right.slider(t("Età massima"), 17, 40, 40, key=f"eta_{tm_id}")
    alike = replacement.find(everyone, tm_id, cost, age, n=8)
    if alike.empty:
        st.info(t("Nessuno con questi filtri: allarga età o valore."))
    else:
        ui.show(
            ui.table(
                [(t("Giocatore"), ""), (t("Somiglianza"), ""), (t("Valore"), "n"),
                 (t("Minuti giocati"), "wide")],
                [
                    [
                        ui.who(r.giocatore, f"{r.club}, " + t("{n} anni", n=f"{r.eta:.0f}"), r.club, r.tm_id),
                        f"{ui.meter(r.somiglianza / 100)}",
                        ui.money(r.valore),
                        ui.meter(r.quota_minuti),
                    ]
                    for r in alike.itertuples()
                ],
            )
        )  # fmt: skip

    same = everyone[(everyone["slot"] == me["slot"]) & (everyone["tm_id"] != tm_id)]
    if len(same):
        ui.show(
            ui.section(
                t("Mettilo a confronto"),
                t("Una barra piena vuol dire il migliore tra tutti quelli del suo ruolo."),
            )
        )
        ids = same["tm_id"].astype(int).tolist()
        label = dict(zip(ids, same["giocatore"] + ", " + same["club"].fillna(""), strict=True))
        first = int(alike["tm_id"].iloc[0]) if len(alike) else ids[0]
        other = st.selectbox(
            t("Con chi"), ids, index=ids.index(first), format_func=label.get, key=f"con_{tm_id}"
        )
        ui.show(duel(everyone, me, same.set_index("tm_id", drop=False).loc[other]))

    st.download_button(
        t("Scarica l'immagine da condividere"),
        share_card.player(
            me["giocatore"],
            str(me["club"]),
            ", ".join(about),
            [(label, value) for label, value, _ in stats],
        ),
        file_name=f"xmercato-{tm_id}.png",
        mime="image/png",
    )


ui.start()
tag = data.market_tag()
if tag is None:
    ui.show(ui.head(t("Giocatori"), t("I dati arrivano a breve.")))
    st.stop()
everyone, record = data.players(tag)
names = dict(
    zip(everyone["tm_id"].astype(int), everyone["giocatore"] + ", " + everyone["club"].fillna(""), strict=True)
)  # fmt: skip
top = st.container()
asked = st.query_params.get("id", "")
if KEY not in st.session_state:
    st.session_state[KEY] = int(asked) if asked.isdigit() and int(asked) in names else None
picked = st.selectbox(
    t("Cerca un giocatore"),
    list(names),
    format_func=names.get,
    key=KEY,
    index=None,
    placeholder=t("Scrivi un nome"),
    label_visibility="collapsed",
    width=560,
)
if picked is None:
    st.query_params.pop("id", None)
    with top:
        ui.show(
            ui.head(
                t("Cerca un giocatore"),
                t(
                    "{n} nomi: le rose di Serie A e chi potrebbe arrivarci. Quanto vale, quanto varrà, "
                    "chi gioca come lui.",
                    n=ui.num(len(names)),
                ),
            )
        )
    bargains(tag)
else:
    st.query_params["id"] = str(picked)
    one_player(tag, everyone, record, picked)
