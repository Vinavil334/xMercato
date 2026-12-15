"""Season stats of every player, defensive ones included, from API-Football (free plan).

The free plan of API-Football (https://www.api-football.com, key from
https://dashboard.api-football.com/register) allows 100 requests a day and covers past
seasons, not the current one. The ``/players`` endpoint lists 20 players a page with, per
team, minutes, tackles, blocks, interceptions, duels and passes. A whole season of the
leagues below takes a few hundred pages, so the download goes on over several days: the
pages already read are kept in a CSV next to a small progress file, and every run carries
on from there until the daily allowance is used up.

The key is read from the ``API_FOOTBALL_KEY`` environment variable.
"""

from __future__ import annotations

import json
import os
import time
import urllib.parse
import urllib.request
from pathlib import Path

import pandas as pd

API = "https://v3.football.api-sports.io"
KEY_VARIABLE = "API_FOOTBALL_KEY"
DAILY_LIMIT = 95  # of the 100 free requests, a few left for checks by hand
PAUSE = 6.5  # seconds between requests: the free plan allows 10 a minute

# Same leagues as the rest of the app (``recommend.careers``), with API-Football ids.
LEAGUES = {
    135: "Serie A",
    39: "Premier League",
    140: "Liga",
    78: "Bundesliga",
    61: "Ligue 1",
    94: "Portogallo",
    88: "Olanda",
    144: "Belgio",
    203: "Turchia",
}

COLUMNS = [
    "lega",
    "api_id",
    "giocatore",
    "nome",
    "cognome",
    "nascita",
    "nazionalita",
    "squadra",
    "presenze",
    "minuti",
    "contrasti",
    "intercetti",
    "blocchi",
    "duelli",
    "duelli_vinti",
    "passaggi",
    "passaggi_chiave",
    "dribbling_riusciti",
    "falli_subiti",
]


class LimitReached(RuntimeError):
    """The daily allowance of the free plan is used up."""


def key_from_env() -> str | None:
    return os.environ.get(KEY_VARIABLE) or None


def _get(path: str, params: dict, key: str) -> dict:
    url = f"{API}{path}?{urllib.parse.urlencode(params)}"
    request = urllib.request.Request(
        url, headers={"x-apisports-key": key, "User-Agent": "xMercato"}
    )
    with urllib.request.urlopen(request, timeout=30) as response:  # noqa: S310 (fixed host)
        payload = json.load(response)
    errors = payload.get("errors") or {}
    if errors:
        text = json.dumps(errors)
        if "request" in text.lower() and ("limit" in text.lower() or "day" in text.lower()):
            raise LimitReached(text)
        raise RuntimeError(f"API-Football: {text}")
    return payload


def _num(value) -> float | None:
    return None if value is None else value


def parse_players(payload: dict, league: int) -> pd.DataFrame:
    """One row per player and team of ``league`` in a ``/players`` page."""
    rows = []
    for item in payload.get("response", []):
        player = item.get("player") or {}
        for stats in item.get("statistics") or []:
            if (stats.get("league") or {}).get("id") != league:
                continue
            games = stats.get("games") or {}
            tackles, duels = stats.get("tackles") or {}, stats.get("duels") or {}
            passes, dribbles = stats.get("passes") or {}, stats.get("dribbles") or {}
            fouls = stats.get("fouls") or {}
            rows.append(
                {
                    "lega": LEAGUES.get(league, str(league)),
                    "api_id": player.get("id"),
                    "giocatore": player.get("name"),
                    "nome": player.get("firstname"),
                    "cognome": player.get("lastname"),
                    "nascita": (player.get("birth") or {}).get("date"),
                    "nazionalita": player.get("nationality"),
                    "squadra": (stats.get("team") or {}).get("name"),
                    "presenze": _num(games.get("appearences", games.get("appearances"))),
                    "minuti": _num(games.get("minutes")),
                    "contrasti": _num(tackles.get("total")),
                    "intercetti": _num(tackles.get("interceptions")),
                    "blocchi": _num(tackles.get("blocks")),
                    "duelli": _num(duels.get("total")),
                    "duelli_vinti": _num(duels.get("won")),
                    "passaggi": _num(passes.get("total")),
                    "passaggi_chiave": _num(passes.get("key")),
                    "dribbling_riusciti": _num(dribbles.get("success")),
                    "falli_subiti": _num(fouls.get("drawn")),
                }
            )
    return pd.DataFrame(rows, columns=COLUMNS)


def progress_path(out: Path) -> Path:
    return out.with_suffix(".progresso.json")


def download(
    season: int,
    out: Path,
    key: str,
    budget: int = DAILY_LIMIT,
    get=_get,
    pause: float = PAUSE,
) -> dict:
    """Carry on the download of ``season`` into ``out``; returns the progress.

    The progress file records, per league, the last page read and the number of pages.
    Stops when every league is done, when ``budget`` requests are spent or when the API
    says the daily allowance is over.
    """
    state_file = progress_path(out)
    state = json.loads(state_file.read_text()) if state_file.exists() else {}
    table = pd.read_csv(out) if out.exists() else pd.DataFrame(columns=COLUMNS)
    spent = 0
    try:
        for league in LEAGUES:
            done = state.get(str(league), {"pagina": 0, "pagine": None})
            while done["pagine"] is None or done["pagina"] < done["pagine"]:
                if spent >= budget:
                    raise LimitReached("budget di oggi esaurito")
                page = done["pagina"] + 1
                payload = get("/players", {"league": league, "season": season, "page": page}, key)
                spent += 1
                rows = parse_players(payload, league)
                table = pd.concat([table, rows], ignore_index=True) if len(rows) else table
                paging = payload.get("paging") or {}
                done = {"pagina": page, "pagine": int(paging.get("total") or page)}
                state[str(league)] = done
                if pause:
                    time.sleep(pause)
    except LimitReached:
        pass
    finally:
        out.parent.mkdir(parents=True, exist_ok=True)
        table = table.drop_duplicates(["lega", "api_id", "squadra"], keep="last")
        table.to_csv(out, index=False)
        state_file.write_text(json.dumps(state, indent=2) + "\n")
    state["_richieste"] = spent
    state["_completo"] = all(
        (s := state.get(str(lg))) and s["pagine"] is not None and s["pagina"] >= s["pagine"]
        for lg in LEAGUES
    )
    return state
