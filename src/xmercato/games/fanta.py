"""Fantacalcio: expected bonus points of every Serie A player, for the lineup and the auction.

Only the **bonus** part of the score is estimated, from numbers the app already has: +3 a
goal, +1 an assist; for goalkeepers -1 a goal conceded and +1 a clean sheet. The vote
itself (the "voto in pagella") is not public data and is taken as 6 for everyone, so the
ranking is driven by who scores, who assists, who plays and who keeps clean sheets.

* **Per match**: goals and assists per 90 from the Marcel projection (Serie A seasons, aged)
  blended with this season's goals+assists when the scorers are there, split between goals
  and assists with the player's own ratio; times how many goals his team should score in
  that match against its usual number (next matchday predictions). Goalkeepers: the
  opponent's expected goals. The chance of playing is the share of matches started last
  season, zero when injured or suspended on the day.
* **Season** (auction): the same per-match numbers times the matches left, and a price in
  credits from the value above the last player each team would need in that role
  (value over replacement), shared out of the credits of all the teams.
"""

from __future__ import annotations

import zlib

import numpy as np
import pandas as pd

ROLE = {"POR": "P", "DC": "D", "TD": "D", "TS": "D", "CC": "C", "TRQ": "C", "ALI": "A",
        "ATT": "A"}  # fmt: skip
ROLES = ["P", "D", "C", "A"]
SQUAD_SIZE = {"P": 3, "D": 8, "C": 8, "A": 6}  # classic rules: 25 players
# How the credits usually split between the roles at a classic auction.
ROLE_SHARE = {"P": 0.04, "D": 0.16, "C": 0.28, "A": 0.52}
GOAL, ASSIST, CONCEDED, CLEAN = 3.0, 1.0, -1.0, 1.0
BASE_VOTE = 6.0
GOAL_SHARE = {"D": 0.4, "C": 0.45, "A": 0.65}  # goals / (goals + assists) with no history
MINUTES_WHEN_STARTING = 0.9  # a starter plays about 80 minutes
NEW_PLAYER_START = 0.5  # chance of starting with no record
SEASON_WEIGHT = 0.7  # this season's appearances against last season's starts
FORM_WEIGHT_GAMES = 15  # this season's numbers weigh g / (g + 15)
MODULES = {
    "3-4-3": (3, 4, 3), "3-5-2": (3, 5, 2), "4-3-3": (4, 3, 3), "4-4-2": (4, 4, 2),
    "4-5-1": (4, 5, 1), "5-3-2": (5, 3, 2), "5-4-1": (5, 4, 1),
}  # fmt: skip


def players_table(
    players: pd.DataFrame,
    squad: pd.DataFrame,
    form: pd.DataFrame | None = None,
    team_games: pd.Series | None = None,
) -> pd.DataFrame:
    """One row per Serie A squad player: role, chance of starting, goals and assists per
    match when he plays.

    ``players``: :func:`xmercato.recommend.careers.app_players`; ``squad``: the market
    squads (``club``, ``giocatore``, ``slot``, ``tm_id``); ``form`` (optional): this season's
    goals+assists of the attacking players (``forma_attaccanti``), whose appearances this
    season (over ``team_games``, the club's matches) also set their chance of playing.
    """
    info = players.drop_duplicates("tm_id").set_index("tm_id")
    out = squad.dropna(subset=["slot"]).copy()
    out["ruolo_fanta"] = out["slot"].map(ROLE)
    ids = pd.to_numeric(out["tm_id"], errors="coerce")

    def take(col: str) -> pd.Series:
        if col not in info:
            return pd.Series(np.nan, index=out.index)
        return pd.to_numeric(ids.map(info[col]), errors="coerce").astype(float)

    start = take("quota_titolare")
    out["p_titolare"] = start.fillna(NEW_PLAYER_START).clip(0.02, 0.98)
    ga = take("ga90_previsti").fillna(take("ga90_a")).fillna(0.0)
    goals, assists = take("gol90_a"), take("assist90_a")
    own = goals / (goals + assists)
    share = own.where((goals + assists) > 0).fillna(out["ruolo_fanta"].map(GOAL_SHARE))
    per_match = ga * MINUTES_WHEN_STARTING
    if form is not None and not form.empty:
        f = form.drop_duplicates(["club", "giocatore"]).set_index(["club", "giocatore"])
        keys = list(zip(out["club"], out["giocatore"], strict=True))
        games = pd.to_numeric(f["partite"].reindex(keys), errors="coerce").to_numpy()
        made = pd.to_numeric(f["gol_assist"].reindex(keys), errors="coerce").to_numpy()
        games = np.nan_to_num(games)
        rate = np.where(games > 0, made / np.maximum(games, 1), 0.0)
        weight = games / (games + FORM_WEIGHT_GAMES)
        per_match = (1 - weight) * per_match + weight * rate
        if team_games is not None:
            played = out["club"].map(team_games).astype(float).to_numpy()
            seen = np.isfinite(games) & (games > 0) & (played > 0)
            share_now = np.where(seen, np.minimum(games / np.maximum(played, 1), 1.0), np.nan)
            blended = SEASON_WEIGHT * share_now + (1 - SEASON_WEIGHT) * out["p_titolare"]
            out["p_titolare"] = np.where(seen, blended, out["p_titolare"]).clip(0.02, 0.98)
    out["gol"] = (per_match * share).fillna(0.0)
    out["assist"] = (per_match * (1 - share)).fillna(0.0)
    out.loc[out["ruolo_fanta"] == "P", ["gol", "assist"]] = 0.0
    # Only the first-choice goalkeeper of each club plays.
    keepers = out[out["ruolo_fanta"] == "P"]
    first = keepers.sort_values(["p_titolare", "valore"], ascending=False).groupby("club").head(1)
    out.loc[keepers.index.difference(first.index), "p_titolare"] = 0.02
    # Players with no Transfermarkt id get a stable negative one, so they can be picked too.
    synthetic = [
        -zlib.crc32(f"{c}|{g}".encode()) for c, g in zip(out["club"], out["giocatore"], strict=True)
    ]
    out["tm_id"] = ids.fillna(pd.Series(synthetic, index=out.index)).astype(int)
    keep = ["club", "giocatore", "tm_id", "slot", "ruolo_fanta", "valore", "p_titolare",
            "gol", "assist"]  # fmt: skip
    return out[keep].reset_index(drop=True)


def match_points(
    table: pd.DataFrame,
    games: pd.DataFrame,
    usual_goals: pd.Series,
    out_today: set[tuple[str, str]] = frozenset(),
    usual_conceded: pd.Series | None = None,
) -> pd.DataFrame:
    """Expected fantasy points of each player in his team's next match.

    ``games``: ``home``, ``away``, ``gol_casa``, ``gol_trasferta`` (names as the squads);
    ``usual_goals``: each club's goals per match this season. A team with no match gets
    no row. ``out_today``: (club, player) injured or suspended. ``usual_conceded``: each
    club's goals conceded per match, for ``solito``, the points of an ordinary match
    (usual goals, usual chance of starting), against which this match is compared.

    Also ``gol_partita`` and ``assist_partita``: the player's expected goals and assists in
    this match if he starts.
    """
    goals_for, goals_against, opponent = {}, {}, {}
    for _, g in games.iterrows():
        goals_for[g["home"]], goals_against[g["home"]] = g["gol_casa"], g["gol_trasferta"]
        goals_for[g["away"]], goals_against[g["away"]] = g["gol_trasferta"], g["gol_casa"]
        opponent[g["home"]], opponent[g["away"]] = f"{g['away']} (c)", f"{g['home']} (t)"
    out = table[table["club"].isin(goals_for)].copy()
    usual = out["club"].map(usual_goals).astype(float)
    usual = usual.fillna(float(usual_goals.mean()) if len(usual_goals) else 1.3).clip(lower=0.3)
    factor = out["club"].map(goals_for).astype(float) / usual
    against = out["club"].map(goals_against).astype(float)
    out["gol_partita"] = (out["gol"] * factor).round(3)
    out["assist_partita"] = (out["assist"] * factor).round(3)
    usual_bonus = GOAL * out["gol"] + ASSIST * out["assist"]
    bonus = usual_bonus * factor
    keeper = out["ruolo_fanta"] == "P"
    bonus = bonus.where(~keeper, CONCEDED * against + CLEAN * np.exp(-against))
    if usual_conceded is not None and len(usual_conceded):
        conceded = out["club"].map(usual_conceded).astype(float)
        conceded = conceded.fillna(float(usual_conceded.mean()))
    else:
        conceded = against
    usual_bonus = usual_bonus.where(~keeper, CONCEDED * conceded + CLEAN * np.exp(-conceded))
    missing = [(c, p) in out_today for c, p in zip(out["club"], out["giocatore"], strict=True)]
    p = out["p_titolare"].where(~pd.Series(missing, index=out.index), 0.0)
    out["avversario"] = out["club"].map(opponent)
    out["p_gioca"] = p.round(2)
    out["bonus"] = bonus.round(2)
    out["fantapunti"] = (BASE_VOTE + bonus).round(2)
    out["atteso"] = (p * (BASE_VOTE + bonus)).round(2)
    out["solito"] = (out["p_titolare"] * (BASE_VOTE + usual_bonus)).round(2)
    out["indisponibile"] = missing
    return out.sort_values("atteso", ascending=False, ignore_index=True)


def scorers(points: pd.DataFrame) -> pd.DataFrame:
    """Chance that each outfield player scores, assists, or does either in the next match.

    Goals and assists in a match are taken as Poisson with the expected numbers of
    :func:`match_points` when he starts, times the chance of starting (a substitute's few
    minutes are left out, so the numbers are slightly low for players often on the bench).
    """
    out = points[points["ruolo_fanta"] != "P"].copy()
    play = out["p_gioca"]
    out["p_gol"] = play * (1 - np.exp(-out["gol_partita"]))
    out["p_assist"] = play * (1 - np.exp(-out["assist_partita"]))
    out["p_gol_assist"] = play * (1 - np.exp(-(out["gol_partita"] + out["assist_partita"])))
    return out.sort_values("p_gol", ascending=False, ignore_index=True)


TIPS = ("schiera", "sorpresa", "evita")


def tips(points: pd.DataFrame, n: int = 5) -> pd.DataFrame:
    """This week's advice, per role: whom to field, the surprises and whom to avoid.

    * ``schiera``: the highest expected points among the available players.
    * ``sorpresa``: players outside the usual picks (``solito`` below the role's top
      quarter) whose match is much better than usual: weak opponent, or teammates out.
    * ``evita``: usual picks (top quarter by ``solito``) who should score clearly less than
      usual this week: a hard match, or injured or suspended.

    ``differenza`` is ``atteso - solito``.
    """
    out = points.assign(differenza=(points["atteso"] - points["solito"]).round(2))
    rows = []
    for role in ROLES:
        here = out[out["ruolo_fanta"] == role]
        if here.empty:
            continue
        top = here["solito"] >= here["solito"].quantile(0.75)
        fit = here[~here["indisponibile"]]
        rows.append(fit.nlargest(n, "atteso").assign(consiglio="schiera"))
        picked = set(rows[-1].index)
        surprise = fit[~top.loc[fit.index] & (fit["differenza"] > 0) & ~fit.index.isin(picked)]
        rows.append(surprise.nlargest(n, "differenza").assign(consiglio="sorpresa"))
        avoid = here[top & (here["differenza"] < 0)]
        rows.append(avoid.nsmallest(n, "differenza").assign(consiglio="evita"))
    if not rows:
        return out.iloc[:0].assign(consiglio=pd.Series(dtype=str))
    return pd.concat(rows, ignore_index=True)


def best_eleven(points: pd.DataFrame, ids: list[int]) -> tuple[str, pd.DataFrame]:
    """The module and eleven of ``ids`` with the highest expected points (one keeper)."""
    mine = points[points["tm_id"].isin(ids)].sort_values("atteso", ascending=False)
    best, picked = "", mine.iloc[:0]
    for name, (d, c, a) in MODULES.items():
        need = {"P": 1, "D": d, "C": c, "A": a}
        rows = [mine[mine["ruolo_fanta"] == r].head(n) for r, n in need.items()]
        team = pd.concat(rows)
        if len(team) == 11 and (picked.empty or team["atteso"].sum() > picked["atteso"].sum()):
            best, picked = name, team
    if picked.empty:  # not enough players for any module: the best of each role
        picked = pd.concat(
            [
                mine[mine["ruolo_fanta"] == r].head(n)
                for r, n in {"P": 1, "D": 3, "C": 4, "A": 3}.items()
            ]
        )
    order = {r: k for k, r in enumerate(ROLES)}
    return best, picked.sort_values(["ruolo_fanta"], key=lambda s: s.map(order)).reset_index(
        drop=True
    )


def auction(
    table: pd.DataFrame,
    matches_left: pd.Series,
    goals_against: pd.Series,
    teams: int = 10,
    credits: int = 500,
) -> pd.DataFrame:
    """Season bonus of every player and a suggested price in credits.

    ``matches_left``: per club; ``goals_against``: each club's goals conceded per match.
    Price: the credits of all teams beyond the 1-credit minimum go to the roles in the usual
    proportions of a classic auction (``ROLE_SHARE``), then to the players of a role in
    proportion to their season points above the replacement level (the best player left
    once every team has its quota); at least 1.
    """
    out = table.copy()
    left = out["club"].map(matches_left).astype(float).fillna(float(matches_left.median()))
    conceded = out["club"].map(goals_against).astype(float).fillna(1.3)
    per_match = GOAL * out["gol"] + ASSIST * out["assist"]
    keeper = out["ruolo_fanta"] == "P"
    per_match = per_match.where(~keeper, CONCEDED * conceded + CLEAN * np.exp(-conceded))
    out["bonus_stagione"] = (left * out["p_titolare"] * per_match).round(1)
    out["presenze_attese"] = (left * out["p_titolare"]).round(0)
    # What a player adds over the bench is his bonus: the vote is about 6 for everyone, and a
    # player who does not play is replaced. Keepers lose points for every goal: they are
    # ranked by their bonus per match among the clubs' first choices.
    worth = out["bonus_stagione"].where(~keeper, per_match.where(out["p_titolare"] > 0.5))
    pool = teams * (credits - sum(SQUAD_SIZE.values()))
    out["crediti"] = 1
    for role, n in SQUAD_SIZE.items():
        here = worth[out["ruolo_fanta"] == role].dropna().sort_values(ascending=False)
        if here.empty:
            continue
        depth = teams if role == "P" else teams * n  # one first-choice keeper per team
        floor = here.iloc[min(len(here), depth) - 1]
        above = (here - floor).clip(lower=0)
        if above.sum() > 0:
            share = above / above.sum() * pool * ROLE_SHARE[role]
            out.loc[here.index, "crediti"] = (1 + share).round(0).astype(int)
    return out.sort_values("crediti", ascending=False, ignore_index=True)
