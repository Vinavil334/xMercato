""" "Indovina il giocatore": clues about a Serie A player, one at a time, then four names.

The players are those of the Serie A squads who are worth something and played: people
a fan can know. Clues go from the vaguest (role, age, numbers of last season) to the
most telling (the clubs of his career). Guessing with fewer clues scores more.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from xmercato.recommend.slots import LABELS

MIN_VALUE = 8.0  # millions
MIN_MINUTES = 0.4  # share of the team's league minutes last season
OPTIONS = 4
POINTS = (5, 3, 2, 1)  # by number of clues seen when guessing right


def pool(players: pd.DataFrame) -> pd.DataFrame:
    """Players good for the game: Serie A squads, valued, regular last season."""
    ok = (
        (players["campionato"] == "Serie A")
        & (players["valore"] >= MIN_VALUE)
        & (players["quota_minuti"] >= MIN_MINUTES)
    )
    return players[ok].drop_duplicates("tm_id").reset_index(drop=True)


@dataclass(frozen=True)
class Round:
    answer: int  # tm_id
    options: tuple[int, ...]  # tm_ids, answer included, shuffled


def new_round(pool: pd.DataFrame, seed: int) -> Round:
    """The player to guess and three others of the same role (others if too few)."""
    rng = np.random.default_rng(seed)
    row = pool.iloc[int(rng.integers(len(pool)))]
    same = pool[(pool["slot"] == row["slot"]) & (pool["tm_id"] != row["tm_id"])]
    if len(same) < OPTIONS - 1:
        same = pool[pool["tm_id"] != row["tm_id"]]
    others = same.sample(OPTIONS - 1, random_state=int(rng.integers(1 << 31)))["tm_id"]
    options = [int(row["tm_id"]), *map(int, others)]
    rng.shuffle(options)
    return Round(answer=int(row["tm_id"]), options=tuple(options))


def _season(s: int) -> str:
    return f"{s % 100:02d}/{(s + 1) % 100:02d}"


def clues(player: pd.Series, career: pd.DataFrame) -> list[tuple[str, str]]:
    """(title, text) clues, from vague to telling. ``career`` as ``careers.by_season``."""
    last = career.sort_values("stagione").tail(1)
    out = [
        (
            "Ruolo ed età",
            f"{LABELS.get(player['slot'], player['slot'])}, {player['eta']:.0f} anni. "
            "Gioca in Serie A.",
        )
    ]
    if len(last):
        r = last.iloc[0]
        out.append(
            (
                f"La stagione {_season(int(r['stagione']))}",
                f"{int(r['partite'])} partite di campionato, {int(r['gol'])} gol e "
                f"{int(r['assist'])} assist, {100 * r['quota_minuti']:.0f}% dei minuti "
                f"della squadra.",
            )
        )
    else:
        out.append(("La stagione scorsa", "Nessun dato di campionato."))
    out.append(("Valore", f"Transfermarkt lo valuta {player['valore']:.0f} milioni."))
    seasons = career.sort_values("stagione")
    latest = set(str(seasons["club"].iloc[-1]).split(" / ")) if len(seasons) else set()
    names = [c for cs in seasons["club"].astype(str) for c in cs.split(" / ")]
    path = [c for c in dict.fromkeys(reversed(names)) if c not in latest][:5][::-1]
    out.append(
        (
            "Carriera",
            "Le squadre di prima: " + ", ".join(path) + "."
            if path
            else "Ha giocato solo nella squadra di oggi, negli anni che conosciamo.",
        )
    )
    return out


def score(clues_seen: int) -> int:
    return POINTS[min(clues_seen, len(POINTS)) - 1]
