# xMercato

Proiezioni dei giocatori, suggerimenti di mercato e simulazione della classifica per la Serie A, costruiti su dati gratuiti.

xMercato vuole rispondere a tre domande collegate:

1. **Come renderà un giocatore, e quanto varrà, la prossima stagione?**
2. **Quali acquisti verosimili dovrebbe fare ciascuna delle 20 squadre di Serie A, e con che probabilità funzioneranno?**
3. **Come finirà il campionato?**

I tre pezzi si alimentano a vicenda: le proiezioni dei giocatori cambiano la forza di una rosa, e la forza
della rosa guida la classifica simulata. Così ogni acquisto suggerito si può valutare in punti attesi.

> **Stato:** online su [xmercato.streamlit.app](https://xmercato.streamlit.app), aggiornato da solo
> dopo ogni giornata. Vedi la [roadmap](docs/ROADMAP.md) e lo [studio dei modelli](docs/STUDIO.md).

## L'app

```bash
git clone https://github.com/Vinavil334/xMercato.git
cd xMercato
uv sync --extra dev
uv run streamlit run app/streamlit_app.py
```

La pagina iniziale mostra chi può vincere lo scudetto e porta alle altre:

- **Campionato**: la classifica finale prevista (Serie A, Premier League, Liga, Bundesliga, Ligue 1),
  la corsa giorno per giorno e "e se finisse così?", dove si fissa il risultato di una partita;
- **Partite**: la prossima giornata, chi può segnare, e il pronostico di una partita qualsiasi;
- **Mercato**: che cosa manca a ogni squadra, chi può arrivare e, a finestra aperta, le operazioni;
- **Giocatori**: valore, stagioni, previsioni, chi gioca come lui, confronto, i più sottovalutati;
- **Fantacalcio**: la formazione, i consigli della giornata, i prezzi d'asta;
- **Fai il DS**: un budget, qualche mossa e una stagione intera;
- **Come funziona**: i metodi e quante volte ci prendono.

La simulazione con un risultato fissato usa gli stessi numeri casuali di quella di base: le differenze
mostrate non sono rumore. Gli indirizzi delle pagine di prima portano a quella nuova.

L'app scarica la stagione in corso da football-data.co.uk; se non ci riesce usa le partite
già verificate in `previsioni/` e lo dice.

### Lo stile

Disegnano i caratteri: nomi e cifre riempiono lo spazio che i numeri assegnano loro. Il colore appartiene
solo ai club, tutto il resto è inchiostro su fondo grigio. La corsa scudetto è un manifesto a fasce alte
quanto le probabilità, le partite sono barre divise in tre dai pronostici.

- `src/xmercato/site/clubs.py`: i colori dei club e le loro bandiere (niente stemmi o sponsor);
- `src/xmercato/site/ui.py` e `style.css`: gli elementi delle pagine;
- `src/xmercato/site/data.py`: che cosa leggono le pagine;
- `src/xmercato/i18n_en.py`: i testi in inglese; `.streamlit/config.toml`: i componenti di Streamlit.

## Da riga di comando

```bash
# Dove sembrava andare la stagione 2025/26 al 6 gennaio 2026?
uv run xmercato simulate --results src/xmercato/samples/serie_a_2025_26.csv --as-of 2026-01-06 --seed 42
```

```
Modello: solo stagione, gol
179 matches played, 201 simulated x 10000 seasons

            played  points  exp_points  p_title  p_top4  p_relegation
team
Inter           17      39      84.600    0.717   0.995         0.000
Napoli          17      37      77.900    0.136   0.906         0.000
Milan           17      38      77.700    0.129   0.901         0.000
...
Verona          17      12      28.600    0.000   0.000         0.794
Pisa            19      12      28.400    0.000   0.000         0.797
```

Per la stagione in corso basta passare a `--results` il file di football-data.co.uk, per esempio
`https://www.football-data.co.uk/mmz4281/2627/I1.csv`.

Il modello è volutamente semplice: forza in attacco e in difesa di ogni squadra stimata dai risultati con
un modello di Poisson penalizzato, poi simulazione Monte Carlo delle partite rimanenti. A parità di punti
decide la differenza reti, non gli scontri diretti come nel regolamento della Serie A.

Con lo storico (`xmercato storico`, vedi [docs/DATI.md](docs/DATI.md#storico-per-la-classifica)) il
modello usa anche le due stagioni precedenti; `quote` aggiunge le quote delle partite già giocate, come
fa l'app:

```bash
uv run xmercato simulate --storico data/storico/serie_a.csv --modello quote
# Quanto avrebbero previsto bene i modelli sulle stagioni 2020-2025, contro le quote dei bookmaker
uv run xmercato backtest --da 2020 --a 2025
# Quanto pesa un undici titolare più debole, misurato sulle quote dei bookmaker
uv run xmercato formazioni
```

Risultati del backtest in [docs/STUDIO.md](docs/STUDIO.md#verifica-sul-passato-backtest): con le
stagioni precedenti e le quote delle partite già giocate il modello arriva vicino ai bookmaker.

## Il mercato

La pagina **Mercato** dell'app mostra, per ogni squadra, dove la rosa è più debole (anche in base a
come stanno rendendo reparti e attaccanti in questa stagione), la rosa completa con gli infortunati e i candidati per ogni ruolo, ordinati per probabilità che il club li prenda a gennaio 2027. Sulle finestre 2023–2025 il
43% degli acquisti veri era tra i primi 50 candidati del suo ruolo (su circa 1.200). Come funziona e
cosa non fa: [docs/STUDIO.md](docs/STUDIO.md#versione-di-gennaio-2027-fase-g).

```bash
uv run xmercato mercato dati          # tabelle da Transfermarkt (o dal workflow "Dati mercato")
uv run xmercato mercato marcatori     # marcatori della stagione (chiave gratuita football-data.org)
uv run xmercato mercato suggerisci    # fabbisogni e candidati in mercato/
uv run xmercato mercato verifica      # verifica sulle finestre passate
```

## Le rose

Le rose 2026/27 delle 20 squadre sono in [`rose/serie_a_2026_27.csv`](rose/serie_a_2026_27.csv): 588
giocatori, verificati incrociando l'ultimo snapshot Transfermarkt, le voci Wikipedia dei club e il
riepilogo dei trasferimenti di Tuttomercatoweb. Per controllare il file:

```bash
uv run xmercato rose controlla rose/serie_a_2026_27.csv
```

Formato e procedura di aggiornamento sono in [docs/DATI.md](docs/DATI.md#rose-raccolte-a-mano).

## Documentazione

| Documento | Contenuto |
|---|---|
| [docs/STUDIO.md](docs/STUDIO.md) | I quattro modelli, come si valida ciascuno, pro, limiti, decisioni prese |
| [docs/DATI.md](docs/DATI.md) | Fonti dati, cosa coprono, stato attuale, note legali |
| [docs/ARCHITETTURA.md](docs/ARCHITETTURA.md) | Pipeline, linguaggi, servizi gratuiti, evoluzione |
| [docs/ROADMAP.md](docs/ROADMAP.md) | Fasi, tempi, criteri di completamento, rischi |

## Sviluppo

```bash
make check   # ruff + pytest
make app     # avvia il simulatore in locale
```

## Dati e licenza

Il codice è rilasciato con [licenza MIT](LICENSE). Di dati di terze parti, la repo contiene solo:

- un file di risultati di pubblico dominio, usato dai test e come riserva dall'app
  (da [datasets/football-datasets](https://github.com/datasets/football-datasets), fonte football-data.co.uk);
- le rose in `rose/`, partite dal dataset [transfermarkt-datasets](https://github.com/dcaribou/transfermarkt-datasets)
  (fonte Transfermarkt) e aggiornate con le fonti elencate in `rose/fonti/`;
- i fabbisogni e i candidati in `mercato/`, calcolati dallo stesso dataset (licenza CC0).
Ogni fonte mantiene le proprie condizioni d'uso: vedi [docs/DATI.md](docs/DATI.md).

È un progetto personale e non commerciale. I risultati sono stime, non consigli per scommesse o investimenti.
