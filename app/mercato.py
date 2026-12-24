"""xMercato: market page. Needs, squad, injuries and candidates of each club.

Reads the tables written by ``xmercato mercato suggerisci`` (folder ``mercato/``) and the
hand-kept injury list (``rose/indisponibili_*.csv``). The needs are recomputed here from
the saved pieces, so that a change to the injury list shows at once. Changes stay in the
browser session; the owner can save them to the repository (see docs/DATI.md).
"""

from __future__ import annotations

import hmac
import json
from pathlib import Path

import numpy as np
import pandas as pd
import streamlit as st

from xmercato import app_style, publish
from xmercato.i18n import t
from xmercato.ingest.football_data_org import ATTRIBUTION
from xmercato.kits import SLOT_NUMBER
from xmercato.recommend import availability, careers, market
from xmercato.recommend.slots import LABELS as SLOT_LABELS

LABELS = {k: t(v) for k, v in SLOT_LABELS.items()}  # position names, translated

ROOT = Path(__file__).resolve().parents[1]
FOLDER = ROOT / "mercato"
TM_URL = "https://www.transfermarkt.it/-/profil/spieler/{}"
SHOWN = 15  # candidates listed after the filters
EDITED = t("modifica dall'app")


@st.cache_data
def load(tag: str) -> tuple[market.NeedParts, pd.DataFrame, dict]:
    parts = market.NeedParts.load(FOLDER, tag)
    candidates = pd.read_csv(FOLDER / f"candidati_{tag}.csv")
    info_path = FOLDER / f"info_{tag}.json"
    info = json.loads(info_path.read_text()) if info_path.exists() else {}
    return parts, candidates, info


@st.cache_data
def load_projections(tag: str) -> pd.Series:
    """Goals + assists per 90 expected this season, by Transfermarkt id (empty if missing)."""
    path = FOLDER / f"proiezioni_{tag}.csv"
    if not path.exists():
        return pd.Series(dtype=float)
    table = pd.read_csv(path)
    return table.set_index("tm_id")["ga90"]


PROJECTION_HELP = t(
    "Gol più assist ogni 90 minuti previsti per questa stagione, dalle ultime tre stagioni di "
    "Serie A (metodo Marcel: più peso alle recenti, avvicinate alla media del ruolo per chi ha "
    "giocato poco, corrette per l'età). Vuoto per chi non ha giocato in Serie A."
)


def absences_path(info: dict) -> Path | None:
    path = info.get("indisponibili")
    return ROOT / path if path and (ROOT / path).exists() else None


@st.cache_data
def read_absences(path: str | None) -> pd.DataFrame:
    if path is None:
        return pd.DataFrame(columns=availability.COLUMNS).astype(
            {"rientro_stimato": "datetime64[ns]", "aggiornato": "datetime64[ns]"}
        )
    return availability.read(path)


@st.cache_data
def compute_needs(
    tag: str, window: str, opens: str, absences: pd.DataFrame, today: str
) -> tuple[pd.DataFrame, pd.DataFrame]:
    parts, _, _ = load(tag)
    return market.needs_from_parts(
        parts, window, pd.Timestamp(opens), absences, today=pd.Timestamp(today)
    )


def available_windows() -> list[str]:
    tags = [p.stem.removeprefix("rosa_") for p in FOLDER.glob("rosa_*.csv")]
    return sorted(tags, key=lambda i: (i.split("_")[-1], i.startswith("estate")), reverse=True)


def window_label(tag: str) -> str:
    window, year = tag.rsplit("_", 1)
    return f"{t(window.capitalize())} {year}"


def day(value: str) -> str:
    return pd.Timestamp(value).strftime("%d/%m/%Y")


def needs_table(needs: pd.DataFrame) -> None:
    table = pd.DataFrame(
        {
            t("Ruolo"): needs["slot"].map(LABELS),
            t("Urgenza"): needs["punteggio"],
            t("Perché"): needs["motivo"],
            t("Titolari attuali"): needs["titolari_nomi"].fillna(""),
            t("In rosa"): needs["giocatori"],
            t("Servono"): needs["servono"],
            t("Valore titolari"): needs["valore_titolari"],
        }
    ).set_index(t("Ruolo"))
    top = max(1.0, float(needs["punteggio"].max()))
    st.dataframe(
        table,
        width="stretch",
        height=35 * (len(table) + 1) + 3,
        column_config={
            t("Urgenza"): st.column_config.ProgressColumn(
                format="%.2f", min_value=0, max_value=top,
                help=t("Somma pesata di profondità, qualità, età, contratti, rendimento e infortuni (vedi sotto)"),
            ),
            t("Perché"): st.column_config.TextColumn(width="large"),
            t("In rosa"): st.column_config.NumberColumn(help=t("Giocatori del ruolo nella rosa verificata")),
            t("Servono"): st.column_config.NumberColumn(
                help=t("Un ricambio per ogni titolare del modulo usato l'anno scorso; tre portieri")
            ),
            t("Valore titolari"): st.column_config.NumberColumn(
                format="%.1f mln", help=t("Media (geometrica) del valore dei titolari più probabili")
            ),
        },
    )  # fmt: skip


@st.cache_data
def load_level(tag: str) -> pd.Series:
    """Goals + assists per 90 of last season, at Serie A level, by Transfermarkt id."""
    if not (FOLDER / f"carriere_{tag}.csv").exists():
        return pd.Series(dtype=float)
    players, _ = careers.app_players(FOLDER, tag)
    return players.drop_duplicates("tm_id").set_index("tm_id")["ga90_a"]


LEVEL_HELP = t(
    "Gol più assist ogni 90 minuti nell'ultima stagione, riportati al livello della Serie A con "
    "i coefficienti di campionato (da chi si è spostato tra quel campionato e la Serie A). "
    "Vuoto sotto i 270 minuti."
)


GOOD_BUY_HELP = t(
    "Quanto è probabile che sia un buon acquisto, se pagato al valore di mercato: in due stagioni "
    "gioca abbastanza per il ruolo previsto e tiene il valore. Da come sono andati gli acquisti "
    "definitivi dei Big 5 dal 2015. Fasce larghe, perché il modello distingue poco: nella verifica "
    "è riuscito circa il 29% dei 'bassa', il 38% dei 'media', il 53% degli 'alta'."
)


POINTS_HELP = t(
    "Punti in più attesi per la squadra a fine stagione se lo prende: quanto sale il valore del "
    "suo undici titolare (prende il posto del titolare più debole del ruolo, se vale di più; "
    "altrimenti zero) tradotto in gol fatti e subiti con le elasticità ricavate dalle quote, e "
    "in punti sulle partite che restano. Non conta l'aiuto dalla panchina."
)


def candidates_table(candidates: pd.DataFrame, proj: pd.Series, level: pd.Series) -> None:
    table = pd.DataFrame(
        {
            "#": candidates["rango"],
            t("Giocatore"): candidates["giocatore"],
            t("Probabilità"): 100 * candidates["probabilita"],
            t("Ruolo previsto"): candidates["ruolo_previsto"],
            t("Età"): candidates["eta"],
            t("Club"): candidates["club_attuale"],
            t("Campionato 25/26"): candidates["campionato_2025_26"],
            t("Valore"): candidates["valore_mln"],
            t("Minuti 25/26"): 100 * candidates["minuti_quota"],
            t("Gol"): candidates["gol"],
            t("Assist"): candidates["assist"],
            t("G+A/90 livello A"): candidates["tm_id"].map(level),
            t("Riuscita"): candidates.get("fascia_riuscita", pd.Series("", index=candidates.index)),
            t("Punti in più"): candidates.get(
                "punti_in_piu", pd.Series(np.nan, index=candidates.index)
            ),
            t("G+A/90 previsti"): candidates["tm_id"].map(proj),
            t("Contratto"): candidates["scadenza"].replace("nan", ""),
            t("Stato"): candidates["stato"],
            t("Scheda"): candidates["tm_id"].map(TM_URL.format),
        }
    ).set_index("#")
    st.dataframe(
        table,
        width="stretch",
        height=35 * (len(table) + 1) + 3,
        column_config={
            t("Età"): st.column_config.NumberColumn(format="%.0f"),
            t("Valore"): st.column_config.NumberColumn(format="%.1f mln", help=t("Transfermarkt, luglio 2026")),
            t("Minuti 25/26"): st.column_config.ProgressColumn(
                format="%.0f%%", min_value=0, max_value=100,
                help=t("Quota dei minuti di campionato della sua squadra giocati nel 2025/26"),
            ),
            t("Ruolo previsto"): st.column_config.TextColumn(
                help=t("Rispetto al valore dei titolari attuali del ruolo: titolare se vale almeno "
                "quanto loro, rotazione se almeno la metà, altrimenti riserva"),
            ),
            t("Probabilità"): st.column_config.NumberColumn(
                format="%.1f%%",
                help=t("Stima della probabilità che il club lo prenda in questa finestra, "
                "da come hanno comprato i club di Serie A dal 2019. Non dice se sarebbe un buon acquisto"),
            ),
            t("Scheda"): st.column_config.LinkColumn(display_text=t("Transfermarkt")),
            t("G+A/90 previsti"): st.column_config.NumberColumn(format="%.2f", help=PROJECTION_HELP),
            t("G+A/90 livello A"): st.column_config.NumberColumn(format="%.2f", help=LEVEL_HELP),
            t("Riuscita"): st.column_config.TextColumn(help=GOOD_BUY_HELP),
            t("Punti in più"): st.column_config.NumberColumn(format="%+.1f", help=POINTS_HELP),
        },
    )  # fmt: skip


def all_clubs_table(needs: pd.DataFrame) -> pd.DataFrame:
    """One row per club: its first three needs and their urgency."""
    rows = []
    for club_name, group in needs.sort_values("rango").groupby("club"):
        top = group.head(3)
        row = {t("Squadra"): club_name}
        for k, (_, need) in enumerate(top.iterrows(), start=1):
            row[t("Priorità {k}", k=k)] = LABELS.get(need["slot"], need["slot"])
            row[t("Urgenza {k}", k=k)] = need["punteggio"]
        rows.append(row)
    return pd.DataFrame(rows).sort_values(t("Urgenza 1"), ascending=False, ignore_index=True)


ALL_CLUBS_CONFIG = {
    t("Urgenza {k}", k=k): st.column_config.ProgressColumn(
        format="%.2f", min_value=0, max_value=1.5
    )
    for k in (1, 2, 3)
}


def squad_table(squad: pd.DataFrame, absences: pd.DataFrame, proj: pd.Series) -> None:
    # A player can appear twice after an edit in the app: the last row is the newest.
    latest = absences.drop_duplicates("giocatore", keep="last")
    back = latest.set_index("giocatore")["rientro"] if len(latest) else pd.Series(dtype=str)
    table = pd.DataFrame(
        {
            t("Giocatore"): squad["giocatore"],
            t("Ruolo"): squad["slot"].map(LABELS),
            t("Età"): squad["eta"],
            t("Valore"): squad["valore"],
            t("Contratto"): squad["scadenza"].fillna("").astype(str).str[:10],
            t("Tipo"): squad["tipo"].fillna("").str.replace("_", " "),
            t("Stato"): squad["stato"],
            t("Rientro"): squad["giocatore"].map(back).fillna(""),
            t("G+A/90 previsti"): squad["tm_id"].map(proj),
        }
    )
    order = {slot: k for k, slot in enumerate(LABELS)}
    table = table.assign(_o=squad["slot"].map(order)).sort_values(
        ["_o", t("Valore")], ascending=[True, False]
    )
    st.dataframe(
        table.drop(columns="_o"),
        hide_index=True,
        width="stretch",
        height=35 * (len(table) + 1) + 3,
        column_config={
            t("Età"): st.column_config.NumberColumn(format="%.0f"),
            t("Valore"): st.column_config.NumberColumn(format="%.1f mln"),
            t("G+A/90 previsti"): st.column_config.NumberColumn(
                format="%.2f", help=PROJECTION_HELP
            ),
        },
    )


def edit_absences(club: str, squad: pd.DataFrame, all_absences: pd.DataFrame) -> pd.DataFrame:
    """Editor of the club's injuries; returns the whole list with this club's rows replaced."""
    mine = all_absences[all_absences["club"] == club]
    shown = pd.DataFrame(
        {
            t("Giocatore"): mine["giocatore"],
            t("Problema"): mine["problema"],
            t("Rientro"): mine["rientro"],
            t("Rientro stimato"): pd.to_datetime(mine["rientro_stimato"]).dt.date,
            t("Fonte"): mine["fonte"],
        }
    ).reset_index(drop=True)
    edited = st.data_editor(
        shown,
        key=f"editor_{club}",
        num_rows="dynamic",
        hide_index=True,
        width="stretch",
        column_config={
            t("Giocatore"): st.column_config.SelectboxColumn(
                options=sorted(squad["giocatore"]), required=True
            ),
            t("Problema"): st.column_config.TextColumn(help=t("In breve, per esempio: muscolare, crociato")),
            t("Rientro"): st.column_config.TextColumn(help=t("Come lo dice la notizia, per esempio: dicembre")),
            t("Rientro stimato"): st.column_config.DateColumn(
                format="DD/MM/YYYY",
                help=t("Data usata nel calcolo: chi rientra dopo la chiusura della finestra non conta "
                "nella rosa. Vuota se non si sa"),
            ),
            t("Fonte"): st.column_config.LinkColumn(display_text="notizia"),
        },
    )  # fmt: skip
    edited = edited.dropna(subset=[t("Giocatore")])
    edited = edited[edited[t("Giocatore")].astype(str).str.len() > 0]
    today = pd.Timestamp.today().normalize()
    rows = pd.DataFrame(
        {
            "club": club,
            "giocatore": edited[t("Giocatore")].astype(str),
            "problema": edited[t("Problema")].fillna("").astype(str),
            "rientro": edited[t("Rientro")].fillna("").astype(str),
            "rientro_stimato": pd.to_datetime(edited[t("Rientro stimato")], errors="coerce"),
            "fonte": edited[t("Fonte")].fillna("").astype(str).replace("", EDITED),
            "aggiornato": today,
        }
    )

    # Unchanged rows keep their original date of update.
    def signature(row: pd.Series) -> tuple:
        when = pd.to_datetime(row["rientro_stimato"], errors="coerce")
        return (
            row["problema"],
            row["rientro"],
            row["fonte"],
            "" if pd.isna(when) else str(when.date()),
        )

    before = {r["giocatore"]: r for _, r in mine.iterrows()}
    for i, row in rows.iterrows():
        old = before.get(row["giocatore"])
        if old is not None and signature(old) == signature(row):
            rows.loc[i, "aggiornato"] = old["aggiornato"]
    others = all_absences[all_absences["club"] != club]
    return pd.concat([others, rows], ignore_index=True)[availability.COLUMNS]


def save_box(absences: pd.DataFrame, path: Path | None, changed: bool) -> None:
    left, right = st.columns(2)
    left.download_button(
        t("Scarica l'elenco (CSV)"),
        availability.to_csv(absences),
        file_name=path.name if path else "indisponibili.csv",
        mime="text/csv",
        width="stretch",
    )
    secrets = {}
    try:
        secrets = dict(st.secrets.get("github", {}))
    except Exception:  # no secrets file: saving is simply not offered
        pass
    if not (secrets.get("token") and secrets.get("password") and path is not None):
        right.caption(
            t(
                "Le modifiche valgono solo per te finché non ricarichi la pagina. Per salvarle per "
                "tutti serve la configurazione descritta in docs/DATI.md."
            )
        )
        return
    with right.popover(t("Salva per tutti"), disabled=not changed, width="stretch"):
        password = st.text_input(t("Password"), type="password", key="save_password")
        if st.button(t("Salva nel repository"), type="primary", key="save_button"):
            if not hmac.compare_digest(password, str(secrets["password"])):
                st.error(t("Password sbagliata."))
                return
            relative = path.relative_to(ROOT).as_posix()
            url = publish.save_file(
                secrets.get("repo", "Vinavil334/xMercato"),
                relative,
                availability.to_csv(absences),
                t("Infortunati: modifica dall'app del {x}", x=f"{pd.Timestamp.today():%d/%m/%Y}"),
                secrets["token"],
                secrets.get("branch", "main"),
            )
            st.success(
                t(
                    "Salvato. L'app si aggiorna da sola in un paio di minuti. [Commit]({url})",
                    url=url,
                )
            )


# --------------------------------------------------------------------------------- page

app_style.inject()
hero_box = st.container()
tags = available_windows()
if not tags:
    st.error(t("Mancano i file in `mercato/`: generali con `uv run xmercato mercato suggerisci`."))
    st.stop()

with st.sidebar:
    st.header(t("Finestra"))
    tag = st.selectbox(t("Finestra di mercato"), tags, format_func=window_label)
parts, candidates, info = load(tag)
proj = load_projections(tag)
window = info.get("finestra", tag.rsplit("_", 1)[0])
opens = info.get("apertura", f"{tag.rsplit('_', 1)[1]}-01-02")
path = absences_path(info)

# The injury list lives in the session, so that edits survive reruns.
key = f"assenze_{tag}"
if key not in st.session_state:
    st.session_state[key] = read_absences(str(path) if path else None)
original = read_absences(str(path) if path else None)

club = st.selectbox(t("Squadra"), sorted(parts.squad["club"].unique()), key="club")
squad_club = parts.squad[parts.squad["club"] == club]
club_cards = st.container()

today = min(pd.Timestamp(opens), pd.Timestamp.today().normalize())
tab_needs, tab_squad, tab_candidates, tab_all = st.tabs(
    [t("Fabbisogni"), t("Rosa e infortuni"), t("Candidati"), t("Tutte le squadre")]
)

with tab_squad:
    st.markdown(
        t(
            "**Infortunati** · aggiungi una riga in fondo, cambia una cella o seleziona una riga "
            "per eliminarla: fabbisogni e candidati si ricalcolano subito."
        )
    )
    absences = edit_absences(club, squad_club, st.session_state[key])
    changed = availability.to_csv(absences) != availability.to_csv(original)
    st.session_state[key] = absences

needs, squad = compute_needs(tag, window, opens, st.session_state[key], today.isoformat())
club_needs = needs[needs["club"] == club].sort_values("rango")

top_need = club_needs.iloc[0] if len(club_needs) else None
with hero_box:
    chips = [t("Finestra di {x}", x=f"{window_label(tag)}"), t("Apre il {x}", x=f"{day(opens)}")]
    if info.get("indisponibili_al"):
        chips.append(t("Infortuni al {x}", x=f"{day(info['indisponibili_al'])}"))
    if info.get("risultati_al"):
        chips.append(t("Risultati al {x}", x=f"{day(info['risultati_al'])}"))
    app_style.hero(
        club,
        t(
            "Dove la rosa di ogni squadra è più debole e quali giocatori potrebbero coprire il buco, "
            "tenendo conto di rendimento, età, contratti e infortuni."
        ),
        kicker=t("xMercato · Serie A"),
        chips=chips,
        club=club,
        name=club,
        number=SLOT_NUMBER.get(top_need["slot"], "") if top_need is not None else "",
        note=t("Cosa manca: {x}", x=LABELS.get(top_need["slot"], top_need["slot"]))
        if top_need is not None
        else "",
    )

with club_cards:
    mine = squad[squad["club"] == club]
    hurt = st.session_state[key][st.session_state[key]["club"] == club]
    hurt = hurt[hurt["rientro_stimato"].isna() | (hurt["rientro_stimato"] > today)]
    app_style.cards(
        [
            (
                t("Primo fabbisogno"),
                LABELS.get(top_need["slot"], top_need["slot"]) if top_need is not None else "—",
                t("urgenza {x}", x=f"{top_need['punteggio']:.2f}") if top_need is not None else "",
                "male",
            ),
            (
                t("Rosa"),
                t("{x} giocatori", x=f"{len(mine)}"),
                t("età media {x} anni", x=f"{mine['eta'].mean():.1f}"),
                "neutro",
            ),
            (
                t("Valore della rosa"),
                t("{x} mln", x=f"{mine['valore'].sum():.0f}"),
                t("valori Transfermarkt"),
                "bene",
            ),
            (
                t("Infortunati"),
                str(len(hurt)),
                ", ".join(hurt["giocatore"].head(3)) + (" …" if len(hurt) > 3 else "")
                if len(hurt)
                else t("nessuno al momento"),
                "attenzione",
            ),
        ]
    )

with tab_squad:
    if changed:
        st.info(t("Elenco modificato: fabbisogni e candidati tengono già conto delle modifiche."))
        if st.button(t("Annulla le modifiche"), key="reset"):
            st.session_state[key] = original
            st.session_state.pop(f"editor_{club}", None)
            st.rerun()
    save_box(st.session_state[key], path, changed)
    st.markdown(t("**Rosa · {x} giocatori**", x=f"{len(squad_club)}"))
    club_absences = st.session_state[key][st.session_state[key]["club"] == club]
    squad_table(squad[squad["club"] == club], club_absences, proj)

with tab_needs:
    st.subheader(t("Dove la rosa è più debole · {x}", x=f"{window_label(tag)}"))
    drawing, numbers = st.columns([1, 2], gap="medium")
    with drawing:
        app_style.pitch(
            club, dict(zip(club_needs["slot"], club_needs["punteggio"], strict=True)), LABELS
        )
    with numbers:
        needs_table(club_needs)
    notes = []
    if info.get("risultati_al"):
        notes.append(
            t(
                "Rendimento della stagione calcolato sui risultati fino al {x}.",
                x=f"{day(info['risultati_al'])}",
            )
        )
    if info.get("indisponibili_al"):
        notes.append(
            t("Infortunati aggiornati al {x}", x=f"{day(info['indisponibili_al'])}")
            + (t(", con le tue modifiche") if changed else "")
            + t(": chi resta fuori oltre la finestra non conta nella rosa.")
        )
    if info.get("marcatori"):
        notes.append(t("Gol e assist degli attaccanti: {x}.", x=f"{ATTRIBUTION}"))
    notes.append(
        t(
            "Più che una previsione è una lettura della rosa: dei segnali, solo il rendimento dei "
            "reparti si è visto anche negli acquisti veri delle finestre passate (vedi sotto)."
        )
    )
    st.caption(" ".join(notes))

with tab_candidates:
    left, middle, right, abroad = st.columns([2, 1, 1, 1], vertical_alignment="bottom")
    order = list(club_needs["slot"])
    slot = left.selectbox(
        t("Ruolo"),
        order,
        format_func=lambda s: t(
            "{x} (urgenza {x2}ª)", x=f"{LABELS[s]}", x2=f"{order.index(s) + 1}"
        ),
        key=f"slot_{club}",
    )
    here = candidates[(candidates["club"] == club) & (candidates["slot"] == slot)].copy()
    note, out = availability.candidate_status(
        here, st.session_state[key], today, market.window_end(pd.Timestamp(opens), window)
    )
    here["stato"] = note
    max_age = middle.slider(t("Età massima"), 17, 40, 40, key="max_age")
    max_value = right.number_input(
        t("Valore massimo (mln)"), 0.0, 300.0, float(max(1.0, here["valore_mln"].max())), step=1.0
    )
    only_abroad = abroad.toggle(
        t("Solo dall'estero"), key="abroad", help=t("Giocatori che non giocano in Serie A")
    )
    shown = here[~out & (here["eta"].fillna(0) <= max_age) & (here["valore_mln"] <= max_value)]
    if only_abroad:
        shown = shown[shown["estero"]]
    shown = shown.head(SHOWN)
    if shown.empty:
        st.info(t("Nessun candidato con questi filtri."))
    else:
        candidates_table(shown, proj, load_level(tag))
    if out.any():
        names = ", ".join(here.loc[out, "giocatore"])
        st.caption(t("Tolti perché infortunati oltre la finestra: {names}.", names=names))

with st.expander(t("Come funziona, quanto è affidabile, cosa non fa")):
    st.markdown(
        t("""
- **Fabbisogni.** Per ogni ruolo: quanti giocatori ci sono rispetto a quanti ne servono col modulo
  usato l'anno scorso (un ricambio per titolare, tre portieri); quanto valgono i titolari rispetto a
  un titolare tipico della squadra, confrontato col distacco che c'è di solito nelle altre squadre;
  età e contratti in scadenza; **rendimento della stagione**.
- **Rendimento.** Gol fatti e subiti finora contro quelli che il modello della classifica si
  aspettava a inizio stagione, dati gli avversari incontrati: se l'attacco segna meno del previsto
  sale l'urgenza di centravanti, esterni e trequartisti; se la difesa subisce di più, quella di
  centrali, portiere e terzini. Quando ci sono anche i marcatori (football-data.org), conta pure
  quanti gol e assist stanno facendo gli attaccanti titolari rispetto a giocatori di pari ruolo e
  valore.
- **Verifica.** Il rendimento è l'unico segnale che si vede negli acquisti veri: dal 2019, a gennaio
  ha preso un centravanti il 50% delle squadre il cui attacco era molto sotto le attese, contro il
  24% di quelle molto sopra; un difensore centrale il 63% di quelle con la difesa molto sotto, contro
  il 35%. Profondità e qualità della rosa invece non prevedono dove compra un club.
- **Candidati.** Tutti i giocatori visti nel 2025/26 in 14 campionati europei (Serie A compresa).
  La probabilità viene da un modello addestrato sugli acquisti dei club di Serie A dal 2019: conta
  soprattutto il prezzo rispetto al livello del club, poi età, esperienza in Serie A, minuti giocati,
  nazionalità e rapporti tra i due club.
- **Verifica dei candidati.** Sulle finestre 2023–2025 il 18% degli acquisti veri era tra i primi 10
  della lista del suo ruolo (su circa 1.200 candidati) e il 43% tra i primi 50. Scegliendo i giocatori
  col valore più vicino a quello della squadra: 5% e 24%.
- **G+A/90 previsti.** Gol più assist ogni 90 minuti attesi in questa stagione, per chi ha giocato in
  Serie A nelle ultime tre: media pesata sui minuti con più peso alle stagioni recenti, avvicinata alla
  media del ruolo per chi ha giocato poco e corretta per l'età. Sulle stagioni 2019–2025 sbaglia circa
  il 20% in meno di "come l'anno scorso". Non c'è per chi arriva dall'estero.
- **Infortuni.** Da un elenco tenuto a mano dai bollettini pubblici, modificabile nella scheda
  *Rosa e infortuni*. Chi resta fuori oltre la chiusura della finestra non conta nella rosa; chi è
  infortunato non viene giudicato su gol e assist; tra i candidati, chi è fuori per la finestra sparisce.
- **Cosa non fa.** Non vede i voti in pagella. Non dice se l'acquisto sarebbe buono: quella stima arriva con le proiezioni dei
  giocatori. Non vede Serie B, Sudamerica e gli altri campionati senza statistiche nel dataset (circa
  un acquisto su tre arriva da lì). Valori e club sono fermi a luglio 2026, statistiche al 2025/26.
""")
    )
st.caption(
    t(
        "Dati: [Transfermarkt](https://www.transfermarkt.it) tramite il dataset pubblico "
        "[transfermarkt-datasets](https://github.com/dcaribou/transfermarkt-datasets) (CC0) e rose "
        "verificate a mano. Sono stime per divertimento, non consigli."
    )
)


with tab_all:
    st.markdown(
        t(
            "**Le tre priorità di ogni squadra**, ordinate per l'urgenza del primo fabbisogno. "
            "Stesso calcolo della scheda Fabbisogni, con gli infortuni come li vedi qui."
        )
    )
    st.dataframe(all_clubs_table(needs), hide_index=True, width="stretch",
                 height=35 * 21 + 3, column_config=ALL_CLUBS_CONFIG)  # fmt: skip
