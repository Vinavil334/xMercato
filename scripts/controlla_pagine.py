"""Open every page of the running app in a real browser and fail on any error.

Usage: python scripts/controlla_pagine.py http://localhost:8501 out_folder

For each page, on a desktop and a phone screen: waits for the page header, then checks
that Streamlit shows no exception box, saves a screenshot and the load time. Exit code 1
if any page fails. Needs the ``playwright`` package and its Chromium.
"""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

PAGES = [
    "",
    "classifica",
    "classifica?campionato=premier",
    "mercato-live",
    "mercato",
    "report?squadra=Juventus",
    "simulatore",
    "giocatori",
    "sottovalutati",
    "osservati",
    "confronto",
    "sostituto",
    "sostituto?id=406625",
    "previsioni",
    "quanto-ci-azzecca",
    "fantacalcio",
    "fai-il-ds",
    "indovina",
    "squadra-a-budget",
]
SCREENS = {"desktop": {"width": 1400, "height": 1000}, "telefono": {"width": 390, "height": 844}}
SETTLE_MS = 4000


def main(base: str, out: Path) -> int:
    out.mkdir(parents=True, exist_ok=True)
    failures, rows = [], []
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH") or None)
        for screen, size in SCREENS.items():
            page = browser.new_page(viewport=size)
            for path in PAGES:
                name = (path.split("?")[0] or "inizio") + f"_{screen}"
                start = time.time()
                try:
                    page.goto(f"{base}/{path}", timeout=120_000)
                    page.wait_for_selector(".xm-hero", timeout=120_000)
                    page.wait_for_timeout(SETTLE_MS)
                    errors = page.locator('[data-testid="stException"]').count()
                except Exception as error:  # noqa: BLE001 (report and go on)
                    errors = -1
                    print(f"{name}: {type(error).__name__}: {error}")
                seconds = time.time() - start - SETTLE_MS / 1000
                page.screenshot(path=out / f"{name}.png", full_page=True)
                rows.append(f"| {name} | {seconds:.1f} s | {'ok' if errors == 0 else 'ERRORE'} |")
                if errors:
                    failures.append(name)
            page.close()
        browser.close()
    report = "\n".join(["| Pagina | Caricamento | Esito |", "|---|---|---|", *rows])
    (out / "esito.md").write_text(report + "\n")
    print(report)
    if failures:
        print(f"::error::Pagine con errori: {', '.join(failures)}")
        return 1
    print(f"::notice::Controllo pagine: {len(rows)} aperture senza errori")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1].rstrip("/"), Path(sys.argv[2])))
