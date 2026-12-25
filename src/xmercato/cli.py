"""Command line entry point.

xmercato simulate --results ...      league table simulation (or --storico, with past seasons)
xmercato rose bozza --out ...        squad draft from the Transfermarkt snapshot
xmercato rose controlla FILE         check a hand-maintained squad file
xmercato rose riconcilia --lista ... apply a list of current squads to the squad file
xmercato storico --da 2014 --a 2026  results, odds and xG for several seasons
xmercato backtest --da 2020 --a 2025 how the models would have done, against the bookmakers
xmercato formazioni                  what a weaker starting eleven costs, from bookmaker odds
xmercato mercato dati --out DIR      player-season table from the Transfermarkt match data
xmercato mercato marcatori           this season's scorers from football-data.org (token needed)
xmercato mercato suggerisci          needs and candidates of every club for a window
xmercato mercato verifica            backtest of needs and candidates on past windows
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from xmercato import predictions, rose, rose_sync
from xmercato.evaluation import (
    backtest,
    candidates_backtest,
    dixon_coles,
    lineups_backtest,
    needs_backtest,
)
from xmercato.features import (
    lineup_strength,
    national,
    player_ids,
    player_seasons,
    understat_seasons,
)
from xmercato.ingest import (
    api_football,
    football_data,
    football_data_org,
    history,
    transfermarkt,
    understat,
)
from xmercato.models import (
    aging,
    forecast,
    good_buy,
    league_factors,
    lineups,
    minutes,
    projections,
    squad_prior,
    value,
)
from xmercato.models import market as odds_market
from xmercato.recommend import availability, careers, deals, defense, market, points, watchlist
from xmercato.recommend import candidates as candidates_mod
from xmercato.recommend import data as market_data
from xmercato.sim import race, season


def _simulate(args: argparse.Namespace) -> None:
    if args.storico:
        past = history.read(args.storico)
        current = args.stagione if args.stagione is not None else int(past["season"].max())
        results = past[past["season"] == current]
    elif args.results:
        results = football_data.load_results(args.results)
        current = 0
        past = results.assign(season=current)
    else:
        sys.exit("Serve --results (una stagione) oppure --storico (più stagioni).")
    config = forecast.CONFIGS[args.modello]
    if args.shrinkage is not None:
        config = config.with_(shrinkage=args.shrinkage)

    teams = sorted(set(results["home"]) | set(results["away"]))
    as_of = pd.Timestamp(args.as_of) if args.as_of else results["date"].max()
    results = results[results["date"] <= as_of][
        ["date", "home", "away", "home_goals", "away_goals"]
    ]
    strengths = forecast.fit_as_of(past, current, as_of + pd.Timedelta(days=1), config, teams)
    table = season.simulate(strengths, results, n_sims=args.n_sims, seed=args.seed)
    summary = season.summarise(table)

    todo = len(season.remaining_fixtures(results, teams))
    print(f"Modello: {config.name}")
    print(f"{len(results)} matches played, {todo} simulated x {args.n_sims} seasons\n")
    with pd.option_context("display.width", 120, "display.float_format", "{:.3f}".format):
        print(summary.to_string())


def _rose_bozza(args: argparse.Namespace) -> None:
    tm = transfermarkt.load_all(args.tm)
    squads, mapping = rose.draft(tm, season=args.stagione)

    print("Club trovati nel dataset Transfermarkt:")
    print(mapping.to_string(index=False), end="\n\n")
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    squads.to_csv(out, index=False, encoding="utf-8")
    print(f"Bozza scritta in {out}: {len(squads)} giocatori\n")
    print(rose.summary(squads, args.stagione).to_string())


def _rose_controlla(args: argparse.Namespace) -> None:
    squads = rose.read(args.file)
    problems = rose.check(squads, season=args.stagione)
    print(rose.summary(squads, args.stagione).to_string(), end="\n\n")
    for problem in problems:
        print(problem)
    if rose.is_valid(problems):
        print("\nFile utilizzabile." + (" Ci sono avvisi da guardare." if problems else ""))
    else:
        print("\nIl file ha errori da correggere.")
        sys.exit(1)


def _rose_riconcilia(args: argparse.Namespace) -> None:
    squads = rose.read(args.file)
    current = rose_sync.read_list(args.lista)
    players = transfermarkt.load_table("players", args.tm)
    valuations = transfermarkt.load_table("player_valuations", args.tm)
    outcome = rose_sync.reconcile(squads, current, players, valuations, season=args.stagione)

    counts = outcome.report.groupby(["club", "esito"]).size().unstack(fill_value=0)
    with pd.option_context("display.width", 160):
        print(counts.to_string(), end="\n\n")
    if args.report:
        outcome.report.to_csv(args.report, index=False, encoding="utf-8")
        print(f"Dettaglio delle decisioni in {args.report}")
    if len(outcome.unresolved):
        print("Omonimi da risolvere (aggiungi il tm_id giusto nella lista e rilancia):")
        print(outcome.unresolved.to_string(index=False), end="\n\n")
    outcome.squads.to_csv(args.file, index=False, encoding="utf-8")
    print(f"{args.file} aggiornato: {len(outcome.squads)} giocatori")


def _storico(args: argparse.Namespace) -> None:
    seasons = list(range(args.da, args.a + 1))
    shots = understat.read_shots(args.tiri) if args.tiri else None
    xg = understat.match_xg(shots) if shots is not None else None
    table = history.build(seasons, xg=xg)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    table.to_csv(out, index=False)
    summary = table.groupby("season").agg(
        partite=("home", "size"),
        con_xg=("home_xg", "count"),
        con_quote=("odds_home", "count"),
        fonte_quote=("odds_source", lambda s: ",".join(sorted(set(s) - {""}))),
    )
    print(summary.to_string(), end="\n\n")
    print(f"{len(table)} partite scritte in {out}")


def _anagrafica(args: argparse.Namespace) -> None:
    shots = understat.read_shots(args.tiri)
    tm = {t: transfermarkt.load_table(t, args.tm) for t in ("appearances", "games", "players")}
    corrections = player_ids.read_corrections(args.correzioni)
    links = player_ids.link(shots, tm["appearances"], tm["games"], tm["players"], corrections)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    links.to_csv(out, index=False)

    days = player_ids.understat_days(shots)
    days["season"] = days["date"].dt.year - (days["date"].dt.month < 7)
    days["collegato"] = days["understat_id"].isin(links.loc[links["tm_id"].notna(), "understat_id"])
    by_season = days.groupby("season").apply(
        lambda d: pd.Series(
            {"giocatori": d.groupby("understat_id")["collegato"].first().mean(),
             "xg": d.loc[d["collegato"], "xg"].sum() / d["xg"].sum()}
        ),
        include_groups=False,
    )  # fmt: skip
    total = player_ids.coverage(links)
    print(f"{len(links)} giocatori Understat, collegati: {links['tm_id'].notna().sum()}")
    print(
        f"Quota collegata: giocatori {total['giocatori']:.1%}, tiri {total['tiri']:.1%}, "
        f"xG {total['xg']:.1%}\n"
    )
    print("Per stagione:")
    print((100 * by_season).round(1).to_string(), end="\n\n")
    print(links["metodo"].replace("", "non collegato").value_counts().to_string(), end="\n\n")
    dup = player_ids.duplicates(links)
    print(f"Giocatori Transfermarkt con più di un id Understat: {dup['tm_id'].nunique()}")
    if len(dup):
        print(
            dup[["tm_id", "tm_nome", "understat_id", "understat_nome", "metodo"]].to_string(
                index=False
            )
        )
    print()
    missing = links[links["tm_id"].isna()].head(args.mostra)
    print(f"Non collegati con più xG (primi {len(missing)}):")
    print(
        missing[["understat_id", "understat_nome", "giornate", "xg", "candidato"]].to_string(
            index=False
        )
    )
    print("(candidato: nome, id Transfermarkt, quota di giornate in comune, somiglianza del nome)")
    print(f"\nScritto {out}")


def _proiezioni(args: argparse.Namespace) -> None:
    shots = understat.read_shots(args.tiri)
    tm = {t: transfermarkt.load_table(t, args.tm) for t in ("appearances", "games", "players")}
    corrections = player_ids.read_corrections(args.correzioni)
    links = player_ids.link(shots, tm["appearances"], tm["games"], tm["players"], corrections)
    table = understat_seasons.build(shots, links, tm["appearances"], tm["games"], tm["players"])
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    table.to_csv(out, index=False)
    found = table.attrs.get("xa_trovato", float("nan"))
    table = projections.per90(table)
    print(f"{len(table)} righe giocatore-stagione di Serie A, scritte in {out}")
    print(f"Passaggi chiave attribuiti a un giocatore: {found:.1%}\n")

    train = range(args.scelta_da, args.scelta_a + 1)
    rows = []
    for metric, label in projections.METRICS.items():
        last = understat_seasons.LAST_FULL_SEASON if metric != "ga" else args.a
        test = range(args.da, min(args.a, last) + 1)
        best, grid = projections.tune(table, train, metric)
        result = projections.evaluate(table, test, metric, best)
        err = projections.errors(result)
        gain = 1 - err["Marcel"] / err["come l'anno scorso"]
        rows.append(
            {"misura (per 90)": label, "k": best.k, "età": best.age_slope,
             "verifica": f"{test.start}-{test.stop - 1}", "giocatori": len(result),
             **err.round(4).to_dict(), "meglio dell'anno scorso": f"{gain:.0%}"}
        )  # fmt: skip
    with pd.option_context("display.width", 200):
        print(
            f"Impostazioni scelte su {train.start}-{train.stop - 1}, "
            "errore medio (pesato sui minuti):"
        )
        print(pd.DataFrame(rows).to_string(index=False))

    test = range(args.da, args.a + 1)
    missed = None
    if (Path(args.tm) / "game_lineups.csv.gz").exists():
        extra = {
            t: transfermarkt.load_table(t, args.tm)
            for t in ("game_lineups", "competitions", "player_valuations")
        }
        seasons = player_seasons.build(
            tm["appearances"], extra["game_lineups"], tm["games"], extra["competitions"],
            extra["player_valuations"], first_season=args.scelta_da - 3,
        )  # fmt: skip
        missed = minutes.absences(seasons)
        by_season = missed.groupby("season")["assente"].agg(["size", "median"]).round(3)
        print("\nQuota di partite fuori dai convocati (Serie A), per stagione:")
        print(by_season.T.to_string())
    coef, err, n = minutes.evaluate(table, train, test, missed)
    print(
        f"\nMinuti nella stagione dopo, per chi resta in Serie A "
        f"({n} casi, {test.start}-{test.stop - 1}):"
    )
    names = [
        "costante",
        "anno scorso",
        "due anni fa",
        "tre anni fa",
        "anni sotto i 25",
        "anni sopra i 30",
    ]
    print("Coefficienti: " + ", ".join(f"{k} {v:+.3f}" for k, v in zip(names, coef, strict=True)))
    print("Errore medio in minuti: " + ", ".join(f"{k} {v:.0f}" for k, v in err.items()))


def _national_games(tm_dir: str) -> pd.DataFrame:
    games = transfermarkt.load_table("games", tm_dir)
    competitions = transfermarkt.load_table("competitions", tm_dir)
    tournaments = national.tournament_games(games, competitions)
    played = national.appearances_by_player(
        transfermarkt.load_table("appearances", tm_dir), tournaments
    )
    kinds = ", ".join(sorted(competitions["type"].astype(str).unique()))
    print(f"Tipi di competizione: {kinds}")
    print(
        f"Partite di tornei per nazionali: {len(tournaments)}, presenze: {len(played)}, "
        f"dal {played['date'].min():%Y} al {played['date'].max():%Y}"
    )
    return played


def _valore(args: argparse.Namespace) -> None:
    data = market_data.load(args.dati)
    valuations = transfermarkt.load_table("player_valuations", args.tm)
    years = range(args.scelta_da, args.a + 1)
    caps = _national_games(args.tm)
    cases = value.snapshots(valuations, data.player_seasons, data.players, years, caps)
    print(f"{len(cases)} casi (giocatore e 1 luglio), {cases['anno'].min()}-{cases['anno'].max()}")
    train = range(args.scelta_da, args.da)
    test = range(args.da, args.a + 1)
    # The national-team history made the model slightly worse (docs/STUDIO.md): it stays out
    # of the model and is shown as a comparison.
    result = value.evaluate(cases.drop(columns=["nazionale", "nazionale_4anni"]), train, test)
    with_caps = value.evaluate(cases, train, test)
    with_caps = with_caps[with_caps["metodo"] == "modello"].assign(metodo="con nazionale")
    result = pd.concat([result, with_caps], ignore_index=True)
    table = result.pivot_table(
        index="fascia", columns="metodo", values="errore tipico %", sort=False
    ).round(1)
    counts = result.drop_duplicates("fascia").set_index("fascia")["giocatori"]
    table.insert(0, "giocatori", counts)
    with pd.option_context("display.width", 200):
        print(
            f"\nValore al 1 luglio dell'anno dopo, stimato su {train.start}-{train.stop - 1}, "
            f"verificato su {test.start}-{test.stop - 1}."
        )
        print("Errore tipico (mediana dell'errore assoluto, in %):")
        print(table.to_string(), end="\n\n")
        mln = result.pivot_table(
            index="fascia", columns="metodo", values="errore medio mln", sort=False
        ).round(2)
        print("Errore medio in milioni:")
        print(mln.to_string())
    coef = value.fit(cases[cases["anno"].isin(list(train))])
    print(
        f"\nCoefficienti principali: log valore {coef[1]:+.3f}, andamento dell'ultimo anno "
        f"{coef[2]:+.3f}, quota minuti {coef[3]:+.3f}, gol+assist/90 {coef[4]:+.3f}, "
        f"quota minuti sotto i 23 anni {coef[-1]:+.3f}"
    )


def _buon_acquisto(args: argparse.Namespace) -> None:
    data = market_data.load(args.dati)
    valuations = transfermarkt.load_table("player_valuations", args.tm)
    transfers = transfermarkt.load_table("transfers", args.tm)
    train, test = range(args.scelta_da, args.da), range(args.da, args.a + 1)
    snaps = value.snapshots(valuations, data.player_seasons, data.players, train)
    age_change = value.age_baseline(snaps)
    caps = _national_games(args.tm)
    cases = good_buy.signings(
        transfers,
        data.player_seasons,
        valuations,
        data.players,
        range(train.start, test.stop),
        caps,
    )
    print(f"{len(cases)} acquisti estivi di club dei Big 5, {train.start}-{test.stop - 1}")
    loans = cases["prestito"]
    print(f"di cui {int(loans.sum())} in prestito ({loans.mean():.0%})")
    # As for the value: the national-team history is a variant, not the default.
    history_cols = ["tendenza_valore", "quota_due_prima"]
    rich = cases.drop(columns=["nazionale", "nazionale_4anni"])
    plain = rich.drop(columns=history_cols)
    base_cols = plain.drop(columns=["costo"])
    variants = {
        "come prima (tutti, senza costo)": (base_cols, train),
        "con nazionale": (cases.drop(columns=["costo"]), train),
        "solo definitivi": (base_cols[~loans], train),
        "solo definitivi + costo": (plain[~loans], train),
        "solo definitivi + costo + tendenza": (rich[~loans], train),
        "solo definitivi + costo + tendenza + nazionale": (cases[~loans], train),
        "solo definitivi + costo, ultime 4 estati": (
            plain[~loans],
            range(max(train.start, train.stop - 4), train.stop),
        ),
    }
    rows, details = {}, {}
    for name, (frame, years) in variants.items():
        table, calib, rates = good_buy.evaluate(frame, age_change, years, test)
        rows[name] = {
            **table.loc["modello"].to_dict(),
            "Brier per ruolo": table.loc["frequenza per ruolo", "Brier"],
            "acquisti": int(calib["acquisti"].sum()),
        }
        details[name] = (table, calib, rates)
    summary = pd.DataFrame(rows).T
    # Each variant is checked on its own signings: compare it with its own role frequencies.
    summary["guadagno"] = summary["Brier per ruolo"] - summary["Brier"]
    best = summary["guadagno"].astype(float).idxmax()
    for name, row in summary.iterrows():
        print(
            f"::notice::Buon acquisto, {name}: Brier {row['Brier']:.4f} "
            f"(per ruolo {row['Brier per ruolo']:.4f}), AUC {row['AUC']:.3f}"
        )
    table, calib, rates = details[best]
    with pd.option_context("display.width", 200):
        print(f"\nVerificato su {test.start}-{test.stop - 1} (addestrato sulle estati precedenti):")
        print(summary.round(4).to_string(), end="\n\n")
        print(f"Migliore sulle frequenze per ruolo: {best}. Confronto con le frequenze:")
        print(table.round(4).to_string(), end="\n\n")
        print("Calibrazione (probabilità prevista e frequenza vera per fascia):")
        print(calib.round(3).to_string(), end="\n\n")
        print("Buoni acquisti per ruolo atteso, nella verifica:")
        print(rates.round(3).to_string(), end="\n\n")
        if loans.any():
            lent = good_buy.label(
                cases[loans], cases[~loans & cases["anno"].isin(list(train))], age_change
            )
            print(f"Prestiti: {lent.mean():.0%} 'buoni' con la stessa regola (su due stagioni).")


def _previsioni(args: argparse.Namespace) -> None:
    token = football_data_org.token_from_env()
    if not token:
        raise SystemExit(
            f"Serve la chiave di football-data.org in {football_data_org.TOKEN_VARIABLE}"
        )
    past = history.read(args.storico)
    season = int(past["season"].max())
    now = pd.Timestamp.now(tz="UTC")
    fixtures = football_data_org.load_matches(token)
    todo = predictions.next_matchday(fixtures, now)
    folder = Path(args.cartella)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "archivio.csv"
    archive = pd.read_csv(path) if path.exists() else None
    archive = _with_backfill(archive, past, season)
    if todo.empty:
        print("Nessuna partita da giocare: niente previsioni nuove.")
    else:
        new = predictions.predict(
            past,
            season,
            todo,
            now,
            values=_eleven_values(past, season),
            absent=_absent(past, season, todo),
        )
        new.to_csv(folder / "prossima_giornata.csv", index=False)
        archive = predictions.update_archive(archive, new, now)
        with pd.option_context("display.width", 160):
            print(f"Giornata {int(new['giornata'].iloc[0])}:")
            print(new[["home", "away", "p_home", "p_draw", "p_away"]].to_string(index=False))
    archive.to_csv(path, index=False)
    races = folder / "classifica_prevista.csv"
    race.update(
        pd.read_csv(races) if races.exists() else None, past, season, now.tz_convert(None)
    ).to_csv(races, index=False)
    checked = predictions.scored(archive, past)
    if checked.empty:
        return
    checked[predictions.CHECK_COLUMNS].to_csv(folder / "verifica.csv", index=False)
    for kind, rows in checked.groupby("tipo"):
        hit = (rows["esito"] == rows["previsto"]).mean()
        print(
            f"{kind}: {len(rows)} partite, esito più probabile azzeccato {hit:.0%}, "
            f"log loss {rows['log_loss'].mean():.4f} (bookmaker {rows['log_loss_book'].mean():.4f})"
        )


def _eleven_values(past: pd.DataFrame, season: int) -> pd.Series | None:
    """Value of each team's likely eleven from the latest market files, if there are any."""
    folder = Path("mercato")
    try:
        tag = watchlist.latest_tag(folder)
        squad = pd.read_csv(folder / f"rosa_{tag}.csv")
        usage = pd.read_csv(folder / f"utilizzo_{tag}.csv")
        current = past[past["season"] == season]
        values = squad_prior.current_values(
            squad, usage, set(current["home"]) | set(current["away"])
        )
    except (FileNotFoundError, ValueError) as error:
        print(f"Senza il valore delle rose ({error}).")
        return None
    print(f"Valore degli undici dalle rose di {tag}: {len(values)} squadre.")
    return values


def _absent(past: pd.DataFrame, season: int, todo: pd.DataFrame) -> pd.DataFrame | None:
    """Injured and suspended starters of each team on each match day of ``todo``."""
    folder = Path("mercato")
    try:
        tag = watchlist.latest_tag(folder)
        info = json.loads((folder / f"info_{tag}.json").read_text())
        squad = pd.read_csv(folder / f"rosa_{tag}.csv")
        usage = pd.read_csv(folder / f"utilizzo_{tag}.csv")
        absences = availability.read(info["indisponibili"])
    except (FileNotFoundError, KeyError, ValueError) as error:
        print(f"Senza indisponibili ({error}).")
        return None
    current = past[past["season"] == season]
    names = squad_prior.map_some(set(squad["club"]), set(current["home"]) | set(current["away"]))
    days = pd.to_datetime(todo["utc"], utc=True).dt.tz_convert(None).dt.normalize().unique()
    out = pd.concat(
        [lineups.absences_on(squad, usage, absences, day).assign(data=day) for day in days],
        ignore_index=True,
    )
    out["club"] = out["club"].map(names)
    out = out.dropna(subset=["club"])
    hit = out[out["calo"] < 0]
    print(
        f"Indisponibili al {info.get('indisponibili_al', '?')}: "
        f"{hit['club'].nunique()} squadre senza qualche titolare"
    )
    return out


def _with_backfill(archive: pd.DataFrame | None, past: pd.DataFrame, season: int) -> pd.DataFrame:
    """The archive, with this season's earlier matches rebuilt once if it has none."""
    if archive is None:
        archive = pd.DataFrame(columns=predictions.COLUMNS)
    archive = archive.reindex(columns=predictions.COLUMNS)
    archive["tipo"] = archive["tipo"].fillna(predictions.PUBLISHED)
    if (archive["tipo"] == predictions.REBUILT).any():
        return archive
    published = pd.to_datetime(archive["utc"], utc=True)
    first = published.min() if len(published) else pd.Timestamp.now(tz="UTC")
    rebuilt = predictions.backfill(past, season, first.normalize())
    if archive.empty:
        return rebuilt
    return pd.concat([rebuilt, archive], ignore_index=True)


def _dixon_coles(args: argparse.Namespace) -> None:
    past = history.read(args.storico)
    train, test = range(args.scelta_da, args.scelta_a + 1), range(args.da, args.a + 1)
    rho, scored, per_season = dixon_coles.evaluate(past, train, test)
    gain, low, high = dixon_coles.bootstrap_gain(scored)
    with pd.option_context("display.width", 160):
        print(f"rho stimato su {train.start}-{train.stop - 1}: {rho:.4f}\n")
        print("rho stagione per stagione:")
        print(per_season.round(4).to_string(), end="\n\n")
        print(f"Partite {test.start}-{test.stop - 1} (più basso è meglio):")
        print(dixon_coles.report(scored, rho).to_string(), end="\n\n")
    print(
        f"Guadagno di log loss per partita con Dixon-Coles: {gain:+.5f} "
        f"(intervallo al 95%: {low:+.5f} / {high:+.5f})"
    )


def _backtest(args: argparse.Namespace) -> None:
    if args.dixon_coles:
        _dixon_coles(args)
        return
    if args.rosa:
        _backtest_rosa(args)
        return
    past = history.read(args.storico)
    seasons = range(args.da, args.a + 1)
    configs = [forecast.CONFIGS[name] for name in args.modelli]
    scored, tables = backtest.run(past, seasons, configs, n_sims=args.n_sims)
    with pd.option_context("display.width", 160):
        print("Partita per partita (più basso è meglio):")
        print(backtest.summary(scored).sort_values("log_loss").to_string(), end="\n\n")
        print("Log loss per stagione:")
        by_season = backtest.summary(scored, ["season", "model"])["log_loss"].unstack()
        print(by_season.to_string(), end="\n\n")
        print("Errore medio sui punti finali, simulando dalla giornata indicata:")
        mae = tables.pivot_table(index="model", columns="round", values="mae").round(2)
        print(mae.to_string())
    if args.out:
        out = Path(args.out)
        out.mkdir(parents=True, exist_ok=True)
        scored.to_csv(out / "partite.csv", index=False)
        tables.to_csv(out / "classifiche.csv", index=False)
        print(f"\nDettagli in {out}/")


def _hit_rate(scored: pd.DataFrame) -> pd.Series:
    """Share of matches where the most likely outcome happened, by model."""
    p = scored[["p_home", "p_draw", "p_away"]].to_numpy(dtype=float)
    outcome = np.select(
        [scored["home_goals"] > scored["away_goals"], scored["home_goals"] == scored["away_goals"]],
        [0, 1],
        2,
    )
    return (
        pd.Series(p.argmax(axis=1) == outcome, index=scored.index).groupby(scored["model"]).mean()
    )


def _backtest_rosa(args: argparse.Namespace) -> None:
    """Choose the weight of the squad-value prior on --scelta-da..--scelta-a, test it after."""
    past = history.read(args.storico)
    elevens = pd.read_csv(Path(args.rosa) / "formazioni_serie_a.csv.gz")
    names = pd.read_csv(Path(args.rosa) / "club.csv.gz").set_index("club_id")["name"].to_dict()
    values = squad_prior.team_values(elevens, names, past)
    print(f"Undici con valore: {len(values)}, dal {values['date'].min():%Y-%m-%d}")
    betas = [float(b) for b in args.beta.split(",")]
    base = forecast.CONFIGS[args.modello]
    pulls = [float(s) for s in args.shrinkage.split(",")] if args.shrinkage else [base.shrinkage]
    plain = base.with_(value_prior=0.0)
    configs = [plain] + [
        base.with_(name=f"{args.modello} + rosa {b:g}, shrinkage {s:g}", value_prior=b, shrinkage=s)
        for b in betas
        for s in pulls
    ]
    past = odds_market.with_rates(past, base.rho)

    def run(seasons: range) -> pd.DataFrame:
        preds = [backtest.predict_season(past, s, c, values) for s in seasons for c in configs]
        preds.append(backtest.bookmaker_probabilities(past[past["season"].isin(seasons)]))
        scored = backtest.score(pd.concat(preds, ignore_index=True))
        table = backtest.summary(scored).assign(indovinati=_hit_rate(scored).round(4))
        early = scored[scored.groupby(["season", "model"]).cumcount() < 100]
        return table.assign(log_loss_prime_10=backtest.summary(early)["log_loss"])

    choose = run(range(args.scelta_da, args.scelta_a + 1))
    candidates = choose.drop(index="bookmaker", errors="ignore")
    best = candidates["log_loss"].idxmin()
    test = run(range(args.da, args.a + 1))
    with pd.option_context("display.width", 200):
        print(f"\nScelta su {args.scelta_da}-{args.scelta_a}:")
        print(choose.sort_values("log_loss").to_string(), end="\n\n")
        print(f"Migliore: {best}. Verifica su {args.da}-{args.a}:")
        print(test.sort_values("log_loss").to_string(), end="\n\n")
    for model in dict.fromkeys([plain.name, best, "bookmaker"]):
        row = test.loc[model]
        print(
            f"::notice::Previsioni {args.da}-{args.a}, {model}: log loss {row['log_loss']:.4f} "
            f"(prime 10 giornate {row['log_loss_prime_10']:.4f}), "
            f"indovinati {100 * row['indovinati']:.1f}%"
        )


def _mercato_dati(args: argparse.Namespace) -> None:
    def load(table: str) -> pd.DataFrame:
        print(f"Leggo {table}…", flush=True)
        return transfermarkt.load_table(table, args.tm)

    competitions = load("competitions")
    clubs = load("clubs")
    games, lineups, valuations = load("games"), load("game_lineups"), load("player_valuations")
    table = player_seasons.build(
        load("appearances"), lineups, games, competitions, valuations, first_season=args.da
    )
    elevens = lineup_strength.build(games, lineups, valuations, first_season=args.da)
    players = load("players")
    transfers = load("transfers")

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    table.to_csv(out / "giocatori_stagioni.csv.gz", index=False)
    elevens.to_csv(out / "formazioni_serie_a.csv.gz", index=False)
    keep = set(table["player_id"]) | set(transfers["player_id"])
    players = players[players["player_id"].isin(keep)]
    players.drop(
        columns=["image_url", "url", "player_code", "city_of_birth"], errors="ignore"
    ).to_csv(out / "giocatori.csv.gz", index=False)
    italian = set(clubs.loc[clubs["domestic_competition_id"] == "IT1", "club_id"])
    italian |= set(table.loc[table["competition_id"] == "IT1", "club_id"])
    date = pd.to_datetime(transfers["transfer_date"], errors="coerce")
    moves = transfers[
        (date >= f"{args.da}-01-01")
        & (transfers["to_club_id"].isin(italian) | transfers["from_club_id"].isin(italian))
    ]
    moves.to_csv(out / "trasferimenti_serie_a.csv.gz", index=False)
    clubs.drop(columns=["filename", "url"], errors="ignore").to_csv(
        out / "club.csv.gz", index=False
    )
    competitions.to_csv(out / "campionati.csv.gz", index=False)

    counts = table.groupby(["competition_id", "season"]).size().unstack(fill_value=0)
    with pd.option_context("display.width", 200, "display.max_rows", 100):
        print(counts.to_string(), end="\n\n")
    print(f"{len(table)} righe giocatore-stagione, {len(players)} giocatori, ", end="")
    print(f"{len(moves)} trasferimenti")
    print(f"Scritti in {out}/")


def _mercato_suggerisci(args: argparse.Namespace) -> None:
    data = market_data.load(args.dati)
    as_of = pd.Timestamp(args.data)
    model = market.train(data, range(args.da, args.ultima + 1))
    print("Modello di plausibilità (effetto di una deviazione standard sul log-odds):")
    print(model.coefficients().to_string(), end="\n\n")
    squads = rose.read(args.rose)
    past = history.read(args.storico) if args.storico and Path(args.storico).exists() else None
    scorers = pd.read_csv(args.marcatori) if args.marcatori else None
    absences = None
    if args.indisponibili and Path(args.indisponibili).exists():
        absences = availability.read(args.indisponibili)
    if past is None:
        print("Senza --storico: niente rendimento della stagione nei fabbisogni.")
    parts = market.parts_now(squads, data, as_of, args.ultima, args.stagione, past, scorers)
    needs, squad = market.needs_from_parts(parts, args.finestra, as_of, absences)
    info = {"finestra": args.finestra, "apertura": as_of.date().isoformat(), "marcatori": False}
    if past is not None:
        current = past[past["season"] == int(args.stagione[:4])]
        info["risultati_al"] = current["date"].max().date().isoformat() if len(current) else ""
        info["marcatori"] = parts.forwards is not None
    if absences is not None:
        info["indisponibili_al"] = absences["aggiornato"].max().date().isoformat()
        info["indisponibili"] = args.indisponibili
    for key in ("risultati_al", "marcatori", "indisponibili_al"):
        needs[key] = info.get(key, "")
    candidates = market.candidates_now(
        squad, needs, data, model, as_of, args.ultima, args.per_ruolo, args.stagione
    )
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    tag = f"{args.finestra}_{as_of.year}"
    needs.drop(columns=["profondita", "divario_grezzo"]).to_csv(
        out / f"fabbisogni_{tag}.csv", index=False
    )
    if args.tm:
        candidates = _with_good_buy(candidates, parts.squad, data, args.tm, args.ultima)
    if past is not None:
        candidates = _with_points(candidates, parts, past, int(args.stagione[:4]))
    beta, slope = candidates.attrs.get("beta"), candidates.attrs.get("slope")
    candidates.to_csv(out / f"candidati_{tag}.csv", index=False)
    parts.save(out, tag)
    deal_list = Path(args.rose).parent / f"mercato_{tag}.csv"
    if deal_list.exists():
        judged = deals.evaluate(
            deals.read(deal_list),
            parts.squad,
            parts.usage,
            market.player_pool(data, args.ultima),
            as_of,
            slope if slope is not None else pd.Series(dtype=float),
            beta,
            _eleventh(parts.squad),
            needs.set_index(["club", "slot"])["valore_titolari"],
        )
        judged.to_csv(out / f"operazioni_{tag}.csv", index=False)
        info["operazioni"] = True
        print(f"::notice::Mercato live: {len(judged)} operazioni valutate da {deal_list}")
    proj = projections.current(data.player_seasons, data.players, int(args.stagione[:4]))
    proj.to_csv(out / f"proiezioni_{tag}.csv", index=False)
    info["proiezioni"] = True
    leagues = Path(args.dati) / "campionati.csv.gz"
    shown = pd.concat([parts.squad["tm_id"], candidates["tm_id"]])
    careers.careers(
        data.player_seasons,
        data.clubs,
        pd.read_csv(leagues) if leagues.exists() else None,
        pd.to_numeric(shown, errors="coerce"),
        since=int(args.stagione[:4]) - 7,
    ).to_csv(out / f"carriere_{tag}.csv", index=False)
    info["carriere"] = True
    after = range(args.ultima - 5, args.ultima + 1)
    factors = league_factors.fit(data.player_seasons, after)
    factors.insert(
        1,
        "campionato",
        careers.league_label(
            factors["competition_id"], pd.read_csv(leagues) if leagues.exists() else None
        ),
    )
    factors.to_csv(out / f"coefficienti_campionati_{tag}.csv", index=False)
    aging.curves(aging.deltas(data.player_seasons, data.players)).to_csv(
        out / f"curve_eta_{tag}.csv", index=False
    )
    check = aging.evaluate_value(data.player_seasons, data.players, args.ultima - 2)
    print(
        f"::notice::Curve d'età: valore a due stagioni di {check['giocatori']} giocatori, "
        f"errore tipico {check['curve']:.0f}% con le curve, {check['uguale']:.0f}% se resta uguale"
    )
    check = league_factors.evaluate(
        data.player_seasons, range(args.ultima - 7, args.ultima - 1), [args.ultima - 1, args.ultima]
    )
    print(
        f"::notice::Coefficienti di campionato: {check['arrivi']} arrivi in Serie A "
        "nelle ultime due stagioni, "
        f"errore su G+A/90 {check['errore_con']:.3f} con i coefficienti, "
        f"{check['errore_senza']:.3f} senza"
    )
    print(factors[factors["spostamenti"] >= 10].to_string(index=False), end="\n\n")
    stats = Path(args.difesa) if args.difesa else None
    if stats is not None and stats.exists():
        table, check = defense.for_app(pd.read_csv(stats), data.players)
        table.to_csv(out / f"difesa_{tag}.csv", index=False)
        info["difesa"] = True
        print(
            f"::notice::Difesa: {check['abbinati']} giocatori su {check['giocatori']} di "
            "API-Football abbinati a Transfermarkt"
        )
    (out / f"info_{tag}.json").write_text(json.dumps(info, indent=2) + "\n")
    top = needs[needs["rango"] <= 2][["club", "slot", "punteggio", "motivo"]]
    with pd.option_context("display.width", 200, "display.max_colwidth", 120):
        print(top.to_string(index=False), end="\n\n")
    print(f"Scritti {out}/fabbisogni_{tag}.csv e {out}/candidati_{tag}.csv")


def _eleventh(squad: pd.DataFrame) -> pd.Series:
    """Value (euro) of each club's eleventh most valuable player."""
    values = squad.assign(v=squad["valore"] * 1e6).groupby("club")["v"]
    return values.apply(lambda v: v.nlargest(11).iloc[-1] if v.notna().sum() >= 11 else np.nan)


def _with_good_buy(
    candidates: pd.DataFrame, squad: pd.DataFrame, data, tm: str, last: int
) -> pd.DataFrame:
    """Candidates with the chance of a good buy (bought at market value) and its band."""
    valuations = transfermarkt.load_table("player_valuations", tm)
    transfers = transfermarkt.load_table("transfers", tm)
    snaps = value.snapshots(valuations, data.player_seasons, data.players, range(2015, last))
    age_change = value.age_baseline(snaps)
    # Outcomes need two seasons after the summer: the last summer with one is ``last - 1``.
    cases = good_buy.signings(
        transfers, data.player_seasons, valuations, data.players, range(2015, last)
    )
    beta = good_buy.final_model(cases, age_change)
    eleventh = _eleventh(squad)
    leagues = {name: code for code, name in candidates_mod.LEAGUE_GROUPS.items()}
    frame = good_buy.candidate_cases(candidates, eleventh, leagues)
    ok = frame[["valore", "eta", "rapporto_rosa"]].notna().all(axis=1)
    p = np.full(len(frame), np.nan)
    p[ok.to_numpy()] = good_buy.predict(good_buy.design(frame[ok]), beta)
    out = candidates.assign(buon_acquisto=np.round(p, 3))
    out.attrs["beta"] = beta
    out["fascia_riuscita"] = np.where(ok, good_buy.band(np.nan_to_num(p)), "")
    print(
        f"::notice::Buon acquisto: modello su {int((~cases['prestito']).sum())} acquisti "
        "definitivi; "
        f"fasce dei candidati {out['fascia_riuscita'].value_counts().to_dict()}"
    )
    return out


def _with_points(
    candidates: pd.DataFrame, parts: market.NeedParts, past: pd.DataFrame, season_start: int
) -> pd.DataFrame:
    """Candidates with the points they would add to their club by the end of the season."""
    if not (past["season"] == season_start).any():
        return candidates
    slope, left = points.club_slopes(past, season_start)
    out = candidates.assign(
        punti_in_piu=points.candidate_points(candidates, parts.squad, parts.usage, slope)
    )
    out.attrs["slope"] = slope
    best = out.loc[out["punti_in_piu"].idxmax()] if len(out) else None
    print(
        f"::notice::Punti in più: {left} partite a testa da giocare, "
        f"in media {slope.mean():.1f} punti per un undici che vale il 100% in più; "
        + (
            f"il candidato che ne porta di più è {best['giocatore']} al {best['club']} "
            f"(+{best['punti_in_piu']:.1f})"
            if best is not None
            else "nessun candidato"
        )
    )
    return out


def _mercato_difesa(args: argparse.Namespace) -> None:
    key = api_football.key_from_env()
    if not key:
        sys.exit(
            f"Manca la variabile {api_football.KEY_VARIABLE}: chiave gratuita su "
            "https://dashboard.api-football.com/register"
        )
    budget = args.richieste or api_football.DAILY_LIMIT
    state = api_football.download(args.stagione, Path(args.out), key, budget=budget)
    leagues = [
        f"{api_football.LEAGUES[int(k)]} {v['pagina']}/{v['pagine']}"
        for k, v in state.items()
        if not k.startswith("_")
    ]
    print(
        f"::notice::Difesa {args.stagione}: {state['_richieste']} richieste; "
        + ("download completo" if state["_completo"] else "in corso")
        + "; "
        + ", ".join(leagues)
    )


def _mercato_settimana(args: argparse.Namespace) -> None:
    folder = Path(args.cartella)
    tag = watchlist.latest_tag(folder)
    info = json.loads((folder / f"info_{tag}.json").read_text())
    absences = None
    if info.get("indisponibili") and Path(info["indisponibili"]).exists():
        absences = availability.read(info["indisponibili"])
    forwards = folder / f"forma_attaccanti_{tag}.csv"
    week = watchlist.snapshot(
        pd.read_csv(folder / f"rosa_{tag}.csv"),
        pd.read_csv(folder / f"candidati_{tag}.csv"),
        pd.read_csv(forwards) if forwards.exists() else None,
        absences,
        pd.Timestamp(args.data) if args.data else pd.Timestamp.today(),
    )
    out = Path(args.out) if args.out else folder / watchlist.FILE
    history = watchlist.upsert(watchlist.read(out), week)
    history.to_csv(out, index=False)
    weeks = history["settimana"].nunique()
    print(
        f"::notice::Osservati: settimana del {week['settimana'].iloc[0]}, {len(week)} giocatori "
        f"({(week['indisponibile'] != '').sum()} indisponibili); {weeks} settimane in archivio"
    )


def _mercato_nuovi_risultati(args: argparse.Namespace) -> None:
    """Exit 0 if the history has results newer than the latest market update, else 1."""
    past = history.read(args.storico)
    latest = past.loc[past["season"] == past["season"].max(), "date"].max().date().isoformat()
    saved = max(
        (
            json.loads(p.read_text()).get("risultati_al", "")
            for p in Path(args.cartella).glob("info_*.json")
        ),
        default="",
    )
    print(f"Risultati fino al {latest}; mercato aggiornato con quelli fino al {saved or 'mai'}.")
    if latest <= saved:
        print("Niente di nuovo.")
        sys.exit(1)


def _mercato_marcatori(args: argparse.Namespace) -> None:
    token = football_data_org.token_from_env()
    if not token:
        sys.exit(
            f"Manca la variabile {football_data_org.TOKEN_VARIABLE}: chiave gratuita su "
            "https://www.football-data.org/client/register"
        )
    scorers = football_data_org.load_scorers(token, season=args.stagione)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    scorers.to_csv(out, index=False)
    print(f"{len(scorers)} giocatori con almeno un gol o un assist, scritti in {out}")
    print(football_data_org.ATTRIBUTION)


def _mercato_verifica(args: argparse.Namespace) -> None:
    data = market_data.load(args.dati)
    ps, players, transfers = data.player_seasons, data.players, data.transfers
    train_seasons = range(args.da, args.prova)
    test_seasons = range(args.prova, args.a + 1)
    rows = []
    past = history.read(args.storico) if args.storico and Path(args.storico).exists() else None
    names = data.clubs.set_index("club_id")["name"].to_dict()
    for window in ("gennaio", "estate"):
        result = needs_backtest.evaluate(ps, players, transfers, range(args.da, args.a + 1), window)
        train, test = result[result["season"] < args.prova], result[result["season"] >= args.prova]
        rows.append(
            {"finestra": window, "metodo": "fabbisogni", **needs_backtest.summary(test["rango"])}
        )
        if window == "gennaio" and past is not None:
            with_form = needs_backtest.evaluate(
                ps, players, transfers, test_seasons, window, history=past, club_names=names
            )
            summary = needs_backtest.summary(with_form["rango"])
            rows.append({"finestra": window, "metodo": "fabbisogni + forma dei reparti", **summary})
        base = needs_backtest.baseline_ranks(test, train)
        rows.append(
            {"finestra": window, "metodo": "ruoli più comprati", **needs_backtest.summary(base)}
        )
    print("Fabbisogni: in quale posizione della classifica dei fabbisogni cadono gli acquisti veri")
    print("(a caso: primo 12,5%, primi 2 25%, primi 3 37,5%)")
    with pd.option_context("display.width", 160, "display.float_format", "{:.3f}".format):
        print(pd.DataFrame(rows).to_string(index=False), end="\n\n")

    train = candidates_backtest.window_frames(ps, players, transfers, train_seasons)
    test = candidates_backtest.window_frames(ps, players, transfers, test_seasons, negatives=None)
    model = market.fit(train)
    rng = np.random.default_rng(0)
    methods = {
        "modello": model.score(test),
        "valore vicino al club": -test["rel_valore"].abs().to_numpy(),
        "a caso": rng.random(len(test)),
    }
    rows = []
    for name, score in methods.items():
        ranks = candidates_backtest.ranks(test, score)
        rows.append({"metodo": name, **candidates_backtest.summary(ranks)})
    pool = sum(len(needs_backtest.arrivals(transfers, needs_backtest.clubs_of_season(ps, s), s, w))
               for s in test_seasons for w in ("gennaio", "estate"))  # fmt: skip
    print(
        "Candidati: rango degli acquisti veri tra i candidati dello stesso ruolo, "
        f"stagioni {args.prova}-{args.a}"
    )
    print(f"(acquisti da campionati coperti: {int(test['firmato'].sum())} su {pool})")
    with pd.option_context("display.width", 160, "display.float_format", "{:.3f}".format):
        print(pd.DataFrame(rows).to_string(index=False))
    expected = model.probability(test).sum()
    print(f"\nAcquisti attesi dal modello {expected:.0f}, veri {int(test['firmato'].sum())}")


def _formazioni(args: argparse.Namespace) -> None:
    past = history.read(args.storico)
    elevens = pd.read_csv(Path(args.dati) / "formazioni_serie_a.csv.gz")
    names = pd.read_csv(Path(args.dati) / "club.csv.gz").set_index("club_id")["name"].to_dict()
    games = lineups_backtest.matched_games(past, elevens, names, range(args.da, args.a + 1))
    train, test = games[games["season"] < args.prova], games[games["season"] >= args.prova]
    effect, margin = lineups_backtest.estimate(games)
    print(f"{len(games)} partite con quote e formazioni, stagioni {args.da}-{args.a}")
    print(f"Effetto sui gol propri:       {effect.own:+.3f} ± {margin[0]:.3f}")
    print(f"Effetto sui gol dell'avversario: {effect.opponent:+.3f} ± {margin[1]:.3f}")
    print("(per unità di log del valore dell'undici: -0,1 = undici che vale il 10% in meno)\n")
    fitted, _ = lineups_backtest.estimate(train)
    plain = lineups_backtest.score_with(test, lineups_backtest.Effect(own=0.0, opponent=0.0))
    adjusted = lineups_backtest.score_with(test, fitted)
    book = backtest.score(backtest.bookmaker_probabilities(test))[["log_loss", "rps"]].mean()
    print(f"Prova {args.prova}-{args.a} (effetto stimato prima del {args.prova}):")
    table = pd.DataFrame(
        {"modello": plain, "modello + formazioni vere": adjusted, "bookmaker": book}
    ).T.round(4)
    print(table.to_string())


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="xmercato")
    sub = parser.add_subparsers(dest="command", required=True)

    sim = sub.add_parser("simulate", help="Simulate the rest of a league season")
    sim.add_argument("--results", help="Path or URL of a football-data.co.uk CSV")
    sim.add_argument("--storico", help="Table from `xmercato storico` (enables past seasons)")
    sim.add_argument("--stagione", type=int, help="Season start year (with --storico)")
    sim.add_argument(
        "--modello", choices=sorted(forecast.CONFIGS), default="base",
        help="base: this season only; gol/xg/quote: past seasons too (need --storico)",
    )  # fmt: skip
    sim.add_argument("--as-of", help="Only use matches up to this date (YYYY-MM-DD), for backtests")
    sim.add_argument("--n-sims", type=int, default=10_000)
    sim.add_argument("--shrinkage", type=float, default=None, help="Override the model's")
    sim.add_argument("--seed", type=int, default=None)
    sim.set_defaults(func=_simulate)

    squads = sub.add_parser("rose", help="Squad lists")
    squads_sub = squads.add_subparsers(dest="rose_command", required=True)
    seasons = sorted(rose.SERIE_A)

    bozza = squads_sub.add_parser("bozza", help="Draft squads from the Transfermarkt snapshot")
    bozza.add_argument("--out", required=True, help="Where to write the draft CSV")
    bozza.add_argument("--tm", help="Folder with the *.csv.gz tables (default: download them)")
    bozza.add_argument("--stagione", default=seasons[-1], choices=seasons)
    bozza.set_defaults(func=_rose_bozza)

    controlla = squads_sub.add_parser("controlla", help="Check a squad file")
    controlla.add_argument("file")
    controlla.add_argument("--stagione", default=seasons[-1], choices=seasons)
    controlla.set_defaults(func=_rose_controlla)

    riconcilia = squads_sub.add_parser(
        "riconcilia", help="Apply a list of current squads to the squad file"
    )
    riconcilia.add_argument("--lista", required=True, help="CSV with the current squads")
    riconcilia.add_argument("--file", default="rose/serie_a_2026_27.csv")
    riconcilia.add_argument("--tm", help="Folder with the Transfermarkt *.csv.gz tables")
    riconcilia.add_argument("--report", help="Where to write every decision, for review")
    riconcilia.add_argument("--stagione", default=seasons[-1], choices=seasons)
    riconcilia.set_defaults(func=_rose_riconcilia)

    storico = sub.add_parser("storico", help="Results, odds and xG for several seasons")
    storico.add_argument("--da", type=int, default=2014, help="First season (start year)")
    storico.add_argument("--a", type=int, required=True, help="Last season (start year)")
    storico.add_argument("--out", default="data/storico/serie_a.csv")
    storico.add_argument("--tiri", help="Understat shots archive (.rds); without it, no xG")
    storico.set_defaults(func=_storico)

    ana = sub.add_parser("anagrafica", help="Link Understat players to Transfermarkt players")
    ana.add_argument("--tiri", required=True, help="Understat shots archive (.rds)")
    ana.add_argument("--tm", required=True, help="Folder with the Transfermarkt tables (.csv.gz)")
    ana.add_argument("--correzioni", default="anagrafica/correzioni_understat.csv")
    ana.add_argument("--out", default="data/anagrafica/understat_tm.csv")
    ana.add_argument("--mostra", type=int, default=25, help="Unlinked players to list")
    ana.set_defaults(func=_anagrafica)

    proj = sub.add_parser("proiezioni", help="Marcel projections per 90, checked on past seasons")
    proj.add_argument("--tiri", required=True, help="Understat shots archive (.rds)")
    proj.add_argument("--tm", required=True, help="Folder with the Transfermarkt tables (.csv.gz)")
    proj.add_argument("--correzioni", default="anagrafica/correzioni_understat.csv")
    proj.add_argument("--out", default="data/anagrafica/serie_a_giocatori_stagioni.csv")
    proj.add_argument("--scelta-da", type=int, default=2016)
    proj.add_argument("--scelta-a", type=int, default=2018)
    proj.add_argument("--da", type=int, default=2019)
    proj.add_argument("--a", type=int, default=2025)
    proj.set_defaults(func=_proiezioni)

    val = sub.add_parser("valore", help="Market value in twelve months, checked on past summers")
    val.add_argument("--dati", default="data/mercato", help="Output of `xmercato mercato dati`")
    val.add_argument("--tm", required=True, help="Folder with the Transfermarkt tables (.csv.gz)")
    val.add_argument("--scelta-da", type=int, default=2015)
    val.add_argument("--da", type=int, default=2021, help="First summer of the test")
    val.add_argument("--a", type=int, default=2025, help="Last summer of the test")
    val.set_defaults(func=_valore)

    ba = sub.add_parser("buon-acquisto", help="Probability of a good buy, checked on past summers")
    ba.add_argument("--dati", default="data/mercato", help="Output of `xmercato mercato dati`")
    ba.add_argument("--tm", required=True, help="Folder with the Transfermarkt tables (.csv.gz)")
    ba.add_argument("--scelta-da", type=int, default=2015)
    ba.add_argument("--da", type=int, default=2021, help="First summer of the test")
    ba.add_argument("--a", type=int, default=2024, help="Last summer of the test")
    ba.set_defaults(func=_buon_acquisto)

    prev = sub.add_parser("previsioni", help="1X2 of the next matchday, kept in an archive")
    prev.add_argument("--storico", default="data/storico/serie_a.csv")
    prev.add_argument("--cartella", default="previsioni")
    prev.set_defaults(func=_previsioni)

    form = sub.add_parser("formazioni", help="What a weaker starting eleven costs (bookmakers)")
    form.add_argument("--storico", default="data/storico/serie_a.csv")
    form.add_argument("--dati", default="data/mercato", help="Output of `xmercato mercato dati`")
    form.add_argument("--da", type=int, default=2019)
    form.add_argument("--prova", type=int, default=2023, help="First test season")
    form.add_argument("--a", type=int, default=2025)
    form.set_defaults(func=_formazioni)

    bt = sub.add_parser("backtest", help="Score the models on past seasons")
    bt.add_argument("--storico", default="data/storico/serie_a.csv")
    bt.add_argument("--da", type=int, default=2020, help="First season to test")
    bt.add_argument("--a", type=int, default=2025, help="Last season to test")
    bt.add_argument(
        "--modelli",
        nargs="+",
        choices=sorted(forecast.CONFIGS),
        default=["base", "gol", "xg", "quote"],
    )
    bt.add_argument("--n-sims", type=int, default=2000)
    bt.add_argument("--out", help="Folder for per-match and per-table details")
    bt.add_argument(
        "--dixon-coles",
        action="store_true",
        help="Estimate rho on --scelta-da..--scelta-a and test it on --da..--a",
    )
    bt.add_argument(
        "--rosa",
        help="Folder of `xmercato mercato dati`: tries the prior from the elevens' value",
    )
    bt.add_argument("--modello", choices=["gol", "quote"], default="quote", help="With --rosa")
    bt.add_argument("--shrinkage", help="Values tried with --rosa (default: the model's)")
    bt.add_argument("--beta", default="0.1,0.2,0.3,0.4,0.6", help="Values tried with --rosa")
    bt.add_argument("--scelta-da", type=int, default=2015)
    bt.add_argument("--scelta-a", type=int, default=2019)
    bt.set_defaults(func=_backtest)

    mercato = sub.add_parser("mercato", help="Transfer market")
    mercato_sub = mercato.add_subparsers(dest="mercato_command", required=True)
    dati = mercato_sub.add_parser("dati", help="Player-season table from Transfermarkt match data")
    dati.add_argument("--out", default="data/mercato")
    dati.add_argument("--tm", help="Folder with the *.csv.gz tables (default: download them)")
    dati.add_argument("--da", type=int, default=2018, help="First season (start year)")
    dati.set_defaults(func=_mercato_dati)

    sug = mercato_sub.add_parser("suggerisci", help="Needs and candidates for a window")
    sug.add_argument("--dati", default="data/mercato", help="Output of `xmercato mercato dati`")
    sug.add_argument("--rose", default="rose/serie_a_2026_27.csv")
    sug.add_argument("--stagione", default="2026_27", choices=sorted(rose.SERIE_A))
    sug.add_argument("--finestra", default="gennaio", choices=["gennaio", "estate"])
    sug.add_argument("--data", default="2027-01-02", help="Opening date of the window")
    sug.add_argument("--da", type=int, default=2019, help="First season used for training")
    sug.add_argument("--ultima", type=int, default=2025, help="Last season with match data")
    sug.add_argument("--per-ruolo", type=int, default=40, help="Candidates per club and slot")
    sug.add_argument("--out", default="mercato")
    sug.add_argument(
        "--tm", help="Transfermarkt tables (.csv.gz): adds the chance of a good buy to candidates"
    )
    sug.add_argument(
        "--storico",
        default="data/storico/serie_a.csv",
        help="Results (`xmercato storico`): adds this season's department form",
    )
    sug.add_argument(
        "--indisponibili",
        default="rose/indisponibili_2026_27.csv",
        help="Hand-kept list of injured players (rose/indisponibili_*.csv)",
    )
    sug.add_argument(
        "--difesa",
        default="difesa/stagione_2025_26.csv",
        help="Defensive stats (`xmercato mercato difesa`), if complete",
    )
    sug.add_argument(
        "--marcatori", help="Scorers (`xmercato mercato marcatori`): adds forwards' form"
    )
    sug.set_defaults(func=_mercato_suggerisci)

    nuovi = mercato_sub.add_parser(
        "nuovi-risultati", help="Exit 0 if there are results newer than the last market update"
    )
    nuovi.add_argument("--storico", default="data/storico/serie_a.csv")
    nuovi.add_argument("--cartella", default="mercato")
    nuovi.set_defaults(func=_mercato_nuovi_risultati)

    dif = mercato_sub.add_parser(
        "difesa", help="Carry on the download of defensive stats from API-Football (free plan)"
    )
    dif.add_argument("--stagione", type=int, default=2025, help="Start year of the season")
    dif.add_argument("--out", default="difesa/stagione_2025_26.csv")
    dif.add_argument("--richieste", type=int, default=None, help="Requests to spend at most")
    dif.set_defaults(func=_mercato_difesa)

    week = mercato_sub.add_parser(
        "settimana", help="Add this week's snapshot of every player to the watchlist history"
    )
    week.add_argument("--cartella", default="mercato", help="Folder of the market files")
    week.add_argument("--data", default=None, help="Day of the snapshot (default: today)")
    week.add_argument("--out", default=None, help="Default: <cartella>/osservati_settimane.csv")
    week.set_defaults(func=_mercato_settimana)

    marc = mercato_sub.add_parser("marcatori", help="This season's scorers from football-data.org")
    marc.add_argument("--stagione", type=int, default=None, help="Start year (default: current)")
    marc.add_argument("--out", default="data/rendimento/marcatori.csv")
    marc.set_defaults(func=_mercato_marcatori)

    ver = mercato_sub.add_parser("verifica", help="Backtest of needs and candidates")
    ver.add_argument("--dati", default="data/mercato")
    ver.add_argument("--da", type=int, default=2019, help="First season")
    ver.add_argument("--prova", type=int, default=2023, help="First test season")
    ver.add_argument("--a", type=int, default=2025, help="Last season")
    ver.add_argument("--storico", default="data/storico/serie_a.csv", help="Results, for form")
    ver.set_defaults(func=_mercato_verifica)

    args = parser.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
