"""English text for the app, keyed by the Italian original (see ``xmercato.i18n``)."""

# ruff: noqa: E501

EN: dict[str, str] = {
    # Navigation and home
    "Inizio": "Home",
    "Campionato": "League",
    "Mercato": "Transfers",
    "Giocatori": "Players",
    "Giochi": "Games",
    "Classifica": "Table",
    "Previsioni": "Predictions",
    "Quanto ci azzecca": "How often we're right",
    "Mercato live": "Live transfers",
    "Fabbisogni e candidati": "Needs and targets",
    "Report squadra": "Club report",
    "Simulatore": "Simulator",
    "Sottovalutati": "Undervalued",
    "Cerca un giocatore": "Find a player",
    "Trova il sostituto": "Find a replacement",
    "Confronto": "Compare",
    "Osservati": "Watchlist",
    "Fantacalcio": "Fantasy football",
    "Fai il DS": "Be the sporting director",
    "Indovina il giocatore": "Guess the player",
    "Squadra a budget": "Team on a budget",
    "Come finirà la stagione e come va il modello giornata per giornata.": "How the season will end and how the model is doing, round by round.",
    "Le operazioni del giorno, dove ogni squadra ha bisogno di rinforzi e chi prendere.": "Today's deals, where each club needs players and whom to sign.",
    "Schede, sostituti, confronti e la tua lista di osservati.": "Player profiles, replacements, comparisons and your watchlist.",
    "Fantacalcio e sfide con i dati veri della Serie A.": "Fantasy football and challenges with real Serie A data.",
    "Il mercato della Serie A, con i numeri": "The Serie A transfer market, by the numbers",
    "Classifica simulata, fabbisogni di ogni squadra, candidati e giochi: tutto da dati "
    "pubblici e modelli verificati sul passato. Scegli da dove partire.": "Simulated table, each club's needs, transfer targets and games: all from public "
    "data and models tested on past seasons. Pick where to start.",
    "Risultati aggiornati al {data}; i dati si aggiornano da soli dopo ogni giornata.": "Results up to {data}; the data updates itself after every round.",
    # Table page
    "Simulatore della classifica": "League table simulator",
    "Come può finire la {league}, giocando migliaia di volte le partite che mancano. Cambia la "
    "forza di una squadra o fissa un risultato e guarda cosa succede.": "How the {league} could end, playing the remaining matches thousands of times. Change "
    "a team's strength or fix a result and see what happens.",
    "Dati": "Data",
    "Stagione": "Season",
    "(completa, inclusa nell'app)": "(complete, bundled with the app)",
    "(in corso)": "(in progress)",
    "Usa i risultati fino al": "Use results up to",
    "Stagioni simulate": "Simulated seasons",
    "Da quali partite stimare la forza": "Which matches to estimate strength from",
    "Anche le due stagioni precedenti (consigliato)": "Also the two previous seasons (recommended)",
    "Solo la stagione scelta": "Only the chosen season",
    "ultime due": "bottom two",
    "ultime tre": "bottom three",
    "Conta gli infortuni": "Account for injuries",
    "Le partite rimanenti si giocano senza gli infortunati, finché non rientrano. Elenco nella "
    "pagina Mercato, scheda Rosa e infortuni.": "The remaining matches are played without the injured players until they are back. "
    "The list is on the Transfers page, Squad and injuries tab.",
    "Nei risultati compaiono {n} squadre invece di {m}: a inizio stagione le squadre che non "
    "hanno ancora giocato mancano dalla simulazione.": "The results show {n} teams instead of {m}: early in the season, teams that have not "
    "played yet are missing from the simulation.",
    "Non riesco a scaricare la stagione in corso da football-data.co.uk ({error}). Uso la "
    "stagione 2025/26 inclusa nell'app.": "I can't download the current season from football-data.co.uk ({error}). Using the "
    "2025/26 season bundled with the app.",
    "Non riesco a scaricare la {league} da football-data.co.uk ({error}). Riprova tra poco.": "I can't download the {league} from football-data.co.uk ({error}). Try again shortly.",
    "Non riesco a scaricare le stagioni precedenti: uso solo quella scelta.": "I can't download the previous seasons: using only the chosen one.",
    "Con le stagioni precedenti le previsioni sono più precise, soprattutto nelle prime "
    "giornate: vedi il backtest in docs/STUDIO.md.": "With the previous seasons the predictions are more accurate, especially in the first "
    "rounds: see the backtest in docs/STUDIO.md.",
    "La {league} non ha ancora partite giocate in questa stagione.": "The {league} has no matches played yet this season.",
    "Sposta indietro la data per vedere come appariva il campionato in quel momento.": "Move the date back to see how the league looked at that moment.",
    "Risultati al {data}": "Results up to {data}",
    "{n} partite giocate": "{n} matches played",
    "{n} da simulare": "{n} to simulate",
    "Favorita per lo scudetto": "Title favourite",
    "Favorita per il titolo": "Title favourite",
    "poi {team} al {p}": "then {team} at {p}",
    "In bilico per la Champions": "On the Champions League edge",
    "probabilità di chiudere tra le prime quattro": "chance of a top-four finish",
    "Più a rischio": "Most at risk",
    "probabilità di retrocedere": "chance of relegation",
    "Punti attesi della prima": "Expected points of the leader",
    "oggi ne ha {n}": "{n} today",
    "Classifica finale prevista": "Predicted final table",
    "Squadra": "Team",
    "PG": "P",
    "Punti": "Pts",
    "Punti attesi": "Expected pts",
    "Scudetto": "Title",
    "Titolo": "Title",
    "Prime 4": "Top 4",
    "Europa (5°)": "Europa (5th)",
    "Conference (6°)": "Conference (6th)",
    "Retrocessione": "Relegation",
    "Partite giocate": "Matches played",
    "Punti reali alla data scelta": "Actual points at the chosen date",
    "Media dei punti finali nelle stagioni simulate": "Average final points in the simulated seasons",
    "Probabilità di finire al primo posto": "Chance of finishing first",
    "Probabilità di finire tra le prime quattro (Champions League)": "Chance of finishing in the top four (Champions League)",
    "Probabilità di finire quinta. Senza contare la Coppa Italia e un eventuale posto in più "
    "dato dall'UEFA, che a maggio possono spostare i posti europei": "Chance of finishing fifth. Not counting the domestic cup or an extra UEFA place, "
    "which can shift the European spots in May",
    "Probabilità di finire sesta (vedi Europa)": "Chance of finishing sixth (see Europa)",
    "Probabilità di finire tra le {last}": "Chance of finishing in the {last}",
    "Dove può finire ogni squadra": "Where each team can finish",
    "Posizione finale": "Final position",
    "Probabilità": "Probability",
    "Punti percentuali": "Percentage points",
    "Le stesse probabilità in tabella": "The same probabilities as a table",
    "Scenario: e se…": "Scenario: what if…",
    "Forza delle squadre": "Team strength",
    "Scegli una o più squadre": "Pick one or more teams",
    "Squadre da modificare": "Teams to change",
    "Esempio: +10% di gol fatti equivale a un attacco che segna un gol in più ogni dieci.": "Example: +10% goals scored means an attack that scores one more goal in every ten.",
    "gol fatti": "goals scored",
    "gol subiti": "goals conceded",
    "Risultati fissati": "Fixed results",
    "Scegli una partita (casa – trasferta)": "Pick a match (home – away)",
    "Partita ancora da giocare": "Match still to be played",
    "Gol casa": "Home goals",
    "Gol trasferta": "Away goals",
    "Fissa il risultato": "Fix the result",
    "Togli": "Remove",
    "Azzera": "Reset",
    "Cosa cambia": "What changes",
    "Con questo scenario non cambia nulla di apprezzabile.": "Nothing noticeable changes with this scenario.",
    "Differenze rispetto alla simulazione senza modifiche: punti attesi in punti, le altre "
    "colonne in punti percentuali. Sono elencate solo le squadre che si spostano di almeno "
    "mezzo punto o di un punto percentuale.": "Differences from the simulation without changes: expected points in points, the other "
    "columns in percentage points. Only teams that move by at least half a point or one "
    "percentage point are listed.",
    "Come sono cambiate le corse": "How the races have changed",
    "Cosa": "What",
    "Squadre": "Teams",
    "Champions League": "Champions League",
    "Europa League (5°)": "Europa League (5th)",
    "Conference League (6°)": "Conference League (6th)",
    "Giorno": "Day",
    "Una simulazione al giorno con i risultati fino al giorno prima (le settimane prima del "
    "14/12/2026 sono ricostruite con i risultati di allora).": "One simulation a day with results up to the day before (the weeks before 14/12/2026 "
    "are rebuilt with the results available then).",
    "Prossima giornata · {n}ª": "Next round · {n}",
    "Probabilità del modello della classifica, aggiornate ogni mattina con i risultati fino al "
    "giorno prima e con infortunati e squalificati: senza un titolare la squadra segna un po' "
    "meno e subisce un po' di più, con le stesse proporzioni che usano i bookmaker. Orari "
    "italiani.": "Probabilities from the table model, updated every morning with results up to the day "
    "before and with injured and suspended players: without a starter a team scores a "
    "little less and concedes a little more, in the same proportions bookmakers use. "
    "Italian times.",
    "Prossime partite": "Upcoming matches",
    "Probabilità calcolate qui con la stessa forza delle squadre usata per la classifica. Orari "
    "del Regno Unito, come nel calendario di football-data.co.uk.": "Probabilities computed here with the same team strength used for the table. UK times, "
    "as in the football-data.co.uk fixture list.",
    "Quando": "When",
    "Partita": "Match",
    "Gol attesi": "Expected goals",
    "Titolari assenti": "Missing starters",
    "Effetto degli infortuni ({n} squadre)": "Effect of injuries ({n} teams)",
    "Nessun infortunio pesa sulle partite rimanenti.": "No injury weighs on the remaining matches.",
    "Assenti": "Out",
    "Undici titolare": "Starting eleven",
    "Gol fatti": "Goals scored",
    "Gol subiti": "Goals conceded",
    "Valore medio dell'undici titolare da qui a fine stagione": "Average value of the starting eleven from now to the end of the season",
    "Rispetto alla stessa simulazione senza infortuni": "Compared with the same simulation without injuries",
    "Gli infortuni sono quelli della pagina Mercato, con le tue eventuali modifiche.": "Injuries come from the Transfers page, including any changes you made.",
    "Come funziona, e cosa non fa": "How it works, and what it doesn't do",
    "Dati: [football-data.co.uk](https://www.football-data.co.uk). Codice: "
    "[github.com/Vinavil334/xMercato](https://github.com/Vinavil334/xMercato). Sono stime, non "
    "consigli per scommesse.": "Data: [football-data.co.uk](https://www.football-data.co.uk). Code: "
    "[github.com/Vinavil334/xMercato](https://github.com/Vinavil334/xMercato). These are "
    "estimates, not betting advice.",
    # Predictions
    "Le previsioni alla prova": "Predictions put to the test",
    "Ogni mattina il modello dà le probabilità 1X2 della giornata successiva. Qui le "
    "confrontiamo con i risultati e con le quote dei bookmaker.": "Every morning the model gives 1X2 probabilities for the next round. Here we compare "
    "them with the results and with the bookmakers' odds.",
    "xMercato · Previsioni": "xMercato · Predictions",
    "Nessuna partita ancora verificata: torna dopo la prossima giornata.": "No match checked yet: come back after the next round.",
    "Quali previsioni": "Which predictions",
    "Tutte": "All",
    "Solo pubblicate": "Published only",
    "Solo ricostruite": "Rebuilt only",
    "pubblicata": "published",
    "ricostruita": "rebuilt",
    "Pubblicate: salvate prima del calcio d'inizio. Ricostruite: le partite di questa stagione "
    "giocate prima che il sito pubblicasse le previsioni, ricalcolate usando solo i risultati "
    "precedenti a ciascuna settimana.": "Published: saved before kick-off. Rebuilt: this season's matches played before the "
    "site published predictions, recomputed using only the results before each week.",
    "Nessuna partita di questo tipo, per ora.": "No matches of this kind yet.",
    "Partite verificate": "Matches checked",
    "{n} pubblicate prima del via": "{n} published before kick-off",
    "Esito più probabile azzeccato": "Most likely outcome right",
    "probabilità più alta sull'esito vero": "highest probability on the actual outcome",
    "Log loss media": "Average log loss",
    "più bassa è meglio": "lower is better",
    "Partite meglio dei bookmaker": "Matches better than the bookmakers",
    "Log loss media, stagione in corso": "Average log loss, current season",
    "La log loss misura quanto probabilità ha dato ciascuno all'esito che si è verificato: più "
    "bassa è meglio. Un modello che dà sempre un terzo a 1, X e 2 farebbe 1.099. Le quote dei "
    "bookmaker sono quelle di chiusura, senza il loro margine: sono il riferimento più "
    "difficile da battere.": "Log loss measures how much probability each gave to the outcome that happened: lower "
    "is better. A model that always gives a third to 1, X and 2 would score 1.099. "
    "Bookmaker odds are closing odds without their margin: the hardest benchmark to beat.",
    "Settimana fino al": "Week up to",
    "Chi": "Who",
    "Modello": "Model",
    "Bookmaker": "Bookmakers",
    "Partite": "Matches",
    "Partita per partita": "Match by match",
    "Data": "Date",
    "Risultato": "Score",
    "Previsto": "Predicted",
    "Esito": "Outcome",
    "Azzeccato": "Right",
    "Meglio dei bookmaker": "Better than bookmakers",
    "Tipo": "Type",
    "L'esito più probabile per il modello": "The most likely outcome for the model",
    "L'esito più probabile per i bookmaker": "The most likely outcome for the bookmakers",
    "Il modello ha dato più probabilità dei bookmaker all'esito vero": "The model gave the actual outcome more probability than the bookmakers",
    "Pubblicata prima del calcio d'inizio, o ricostruita dopo": "Published before kick-off, or rebuilt afterwards",
    # How often we're right
    "Ogni modello del sito messo alla prova: le previsioni di questa stagione contro risultati "
    "e bookmaker, giornata dopo giornata, e gli altri modelli verificati sulle stagioni passate.": "Every model on the site put to the test: this season's predictions against results "
    "and bookmakers, round after round, and the other models checked on past seasons.",
    "xMercato · Trasparenza": "xMercato · Transparency",
    "Le previsioni di questa stagione": "This season's predictions",
    "Esiti azzeccati finora (%)": "Outcomes right so far (%)",
    "Esiti azzeccati": "Outcomes right",
    "Quando diciamo 60%, succede il 60% delle volte?": "When we say 60%, does it happen 60% of the time?",
    "Probabilità data (%)": "Probability given (%)",
    "Quante volte è successo (%)": "How often it happened (%)",
    "Probabilità media data": "Average probability given",
    "Successo davvero (%)": "Actually happened (%)",
    "Ogni partita dà tre probabilità (1, X, 2), raggruppate per valore. Sulla diagonale un "
    "modello perfettamente calibrato; sopra, l'evento è successo più spesso di quanto detto. "
    "Con poche partite i punti ballano: conta la tendenza.": "Each match gives three probabilities (1, X, 2), grouped by value. On the diagonal, a "
    "perfectly calibrated model; above it, the event happened more often than predicted. "
    "With few matches the points jump around: the trend is what counts.",
    "Esiti azzeccati, settimana dopo settimana": "Outcomes right, week after week",
    "Fino al": "Up to",
    "Azzeccati": "Right",
    "Quota cumulata di partite in cui l'esito più probabile era quello giusto. Partita per "
    "partita nella pagina [Previsioni](/previsioni).": "Running share of matches where the most likely outcome was the right one. Match by "
    "match on the [Predictions](/previsioni) page.",
    "Gli altri modelli, verificati sul passato": "The other models, checked on the past",
    "Ogni modello è stato stimato su un periodo e provato su uno successivo, senza guardare i "
    "dati della prova. Metodo e numeri completi in [docs/STUDIO.md]({url}).": "Each model was fitted on one period and tested on a later one, without looking at the "
    "test data. Full method and numbers in [docs/STUDIO.md]({url}).",
    "provato su": "tested on",
    "Riferimento": "Benchmark",
    "Risultato delle partite (1X2)": "Match results (1X2)",
    "Classifica, Previsioni": "Table, Predictions",
    "stagioni 2020–2025": "seasons 2020–2025",
    "53,6% di esiti azzeccati, log loss 0,981": "53.6% of outcomes right, log loss 0.981",
    "Bookmaker 54,5%, 0,962": "Bookmakers 54.5%, 0.962",
    "Vicino ai bookmaker, non alla pari": "Close to the bookmakers, not level",
    "Gol + assist del giocatore": "Player goals + assists",
    "Schede, Fantacalcio": "Player profiles, Fantasy football",
    "2019–2025, 1.872 giocatori": "2019–2025, 1,872 players",
    "Errore 0,091 ogni 90 minuti": "Error 0.091 per 90 minutes",
    "Come l'anno scorso: 0,112": "Same as last year: 0.112",
    "20% meglio della stagione precedente": "20% better than the previous season",
    "Valore di mercato fra un anno": "Market value a year from now",
    "Sottovalutati, curve d'età": "Undervalued, age curves",
    "2021–2025, 36.460 casi": "2021–2025, 36,460 cases",
    "Errore tipico 32,9%": "Typical error 32.9%",
    "Valore invariato: 40,0%": "Unchanged value: 40.0%",
    "Meglio, soprattutto sopra i 10 mln": "Better, especially above €10m",
    "Chi una squadra comprerà": "Whom a club will sign",
    "finestre 2023–2025": "windows 2023–2025",
    "Acquisto vero nei primi 50 il 43% delle volte": "Actual signing in the top 50 43% of the time",
    "A caso: 4%": "At random: 4%",
    "Utile per restringere la lista": "Useful to narrow the list",
    "Buon acquisto": "Good signing",
    "Candidati, Mercato live": "Targets, Live transfers",
    "estati 2021–2024, acquisti definitivi": "summers 2021–2024, permanent signings",
    "Brier 0,236, AUC 0,62": "Brier 0.236, AUC 0.62",
    "Frequenza per ruolo: 0,246": "Rate by position: 0.246",
    "Distingue poco: solo tre fasce": "Weak separation: only three bands",
    "Ruoli più urgenti": "Most urgent positions",
    "Fabbisogni": "Needs",
    "27% degli acquisti nei due ruoli più urgenti": "27% of signings in the two most urgent positions",
    "A caso: 25%": "At random: 25%",
    "Debole: è un'indicazione, non una previsione": "Weak: a hint, not a prediction",
    # Player profile
    "Scheda giocatore": "Player profile",
    "Minuti, gol e assist, valore stagione per stagione, la proiezione per la Serie A e i "
    "giocatori più simili per ruolo, età, valore e rendimento.": "Minutes, goals and assists, value season by season, the Serie A projection and the "
    "most similar players by position, age, value and output.",
    "xMercato · Giocatori": "xMercato · Players",
    "Mancano le carriere in `mercato/`: arrivano col prossimo aggiornamento del mercato.": "The careers in `mercato/` are missing: they come with the next market update.",
    "Scrivi un nome: rose di Serie A e candidati del mercato": "Type a name: Serie A squads and transfer targets",
    "{n} anni": "{n} years old",
    "contratto fino al {anno}": "contract until {anno}",
    "Valore": "Value",
    "Minuti": "Minutes",
    "Gol + assist": "Goals + assists",
    "G+A/90 previsti": "Predicted G+A/90",
    "in Serie A, questa stagione": "in Serie A, this season",
    "G+A/90 livello A": "G+A/90 Serie A level",
    "ultima stagione, riportata alla Serie A": "last season, scaled to Serie A",
    "meno di 270 minuti nell'ultima stagione": "under 270 minutes last season",
    "{p} di quelli della squadra": "{p} of the team's",
    "in campionato": "in the league",
    "Profilo su Transfermarkt": "Transfermarkt profile",
    "Scarica la scheda come immagine": "Download the profile as an image",
    "Un'immagine 1200×630 da condividere, con i numeri principali e due grafici": "A 1200×630 image to share, with the main numbers and two charts",
    "Stagione per stagione": "Season by season",
    "Nessuna stagione di campionato nei dati per questo giocatore.": "No league season in the data for this player.",
    "Solo campionato, con tutte le squadre della stagione sommate. Gol + assist ogni 90 è "
    "vuoto sotto i 270 minuti. Gli xG per giocatore non ci sono: l'archivio gratuito che li ha "
    "si ferma al 2023/24.": "League only, with all of the season's clubs added up. Goals + assists per 90 is empty "
    "under 270 minutes. There are no player xG: the free archive that has them stops at "
    "2023/24.",
    "Gol + assist ogni 90 minuti": "Goals + assists per 90 minutes",
    "Quota dei minuti della squadra": "Share of the team's minutes",
    "Valore a fine stagione (mln)": "End-of-season value (€m)",
    "Club": "Club",
    "Presenze": "Apps",
    "Da titolare": "Starts",
    "Gol": "Goals",
    "Assist": "Assists",
    "Valore a fine stagione": "End-of-season value",
    "Le prossime stagioni, secondo l'età": "The next seasons, by age",
    "Valore, gol + assist e minuti di oggi portati avanti con la curva d'età dei {gruppo}: come "
    "cambiano in media, da un anno all'altro, i giocatori dello stesso ruolo e della stessa età "
    "nei principali campionati europei. Conta solo chi gioca entrambe le stagioni, quindi per i "
    "più anziani la curva è un po' ottimista.": "Today's value, goals + assists and minutes carried forward with the age curve for "
    "{gruppo}: how players of the same position and age change on average from one year "
    "to the next in Europe's top leagues. Only players who play both seasons count, so for "
    "older players the curve is a little optimistic.",
    "portieri": "goalkeepers",
    "difensori": "defenders",
    "centrocampisti": "midfielders",
    "attaccanti": "forwards",
    "Età": "Age",
    "Quota minuti": "Minutes share",
    "Giocatori simili": "Similar players",
    "Nessun giocatore dello stesso ruolo da confrontare.": "No player in the same position to compare.",
    "Stesso ruolo; vicini per età, valore (conta di più), quota di minuti e gol + assist ogni "
    "90 nell'ultima stagione, riportati al livello della Serie A. Seleziona una riga per aprire "
    "la sua scheda.": "Same position; close in age, value (weighs most), minutes share and goals + assists "
    "per 90 last season, scaled to Serie A level. Select a row to open that profile.",
    "Giocatore": "Player",
    # Positions and radar axes
    "Portiere": "Goalkeeper",
    "Difensore centrale": "Centre-back",
    "Terzino o esterno destro": "Right-back or right wing-back",
    "Terzino o esterno sinistro": "Left-back or left wing-back",
    "Centrocampista centrale": "Central midfielder",
    "Trequartista o seconda punta": "Attacking midfielder or second striker",
    "Esterno d'attacco": "Winger",
    "Centravanti": "Centre-forward",
    "Gol/90": "Goals/90",
    "Assist/90": "Assists/90",
    "Giovane": "Young",
    "Contrasti+intercetti/90": "Tackles+interceptions/90",
    "Duelli vinti %": "Duels won %",
    "Passaggi chiave/90": "Key passes/90",
    # Compare
    "Confronto tra giocatori": "Player comparison",
    "Fino a tre giocatori dello stesso ruolo, sul percentile di ciascuna misura tra tutti i "
    "giocatori di quel ruolo nelle rose di Serie A e tra i candidati.": "Up to three players in the same position, on the percentile of each measure among all "
    "players in that position in Serie A squads and among the targets.",
    "xMercato · Confronto": "xMercato · Compare",
    "Ruolo": "Position",
    "Giocatori (fino a tre)": "Players (up to three)",
    "Scrivi un nome": "Type a name",
    "Scegli da uno a tre giocatori del ruolo.": "Pick one to three players in the position.",
    "Misura": "Measure",
    "Percentile nel ruolo": "Percentile in position",
    "Valore dell'ultima stagione e percentile nel ruolo (50° = a metà). Minuti e Da titolare "
    "sono quote delle partite della squadra; Gol, Assist per 90 minuti riportati al livello "
    "della Serie A con i coefficienti di campionato, vuoti sotto i 270 minuti. G+A/90 previsti "
    "solo per chi ha giocato in Serie A; una misura mancante è disegnata al centro. Contrasti, "
    "intercetti, duelli e passaggi chiave dell'ultima stagione vengono da API-Football (vuoti "
    "sotto i 450 minuti o finché il download non arriva al suo campionato); non ci sono parate "
    "per i portieri.": "Last season's value and percentile in the position (50th = middle). Minutes and "
    "Starts are shares of the team's matches; Goals, Assists per 90 minutes scaled to "
    "Serie A level with league coefficients, empty under 270 minutes. Predicted G+A/90 only "
    "for players who played in Serie A; a missing measure is drawn at the centre. Tackles, "
    "interceptions, duels and key passes from last season come from API-Football (empty "
    "under 450 minutes or until the download reaches that league); there are no saves for "
    "goalkeepers.",
    # Find a replacement
    "Scegli un giocatore: ecco chi gioca come lui (minuti, gol e assist portati al livello "
    "della Serie A, proiezione, numeri difensivi), con il budget e l'età che decidi tu.": "Pick a player: here is who plays like him (minutes, goals and assists scaled to Serie "
    "A level, projection, defensive numbers), within the budget and age you choose.",
    "Chi vuoi sostituire": "Whom do you want to replace",
    "Per esempio un giocatore che sta per essere ceduto, o uno che costa troppo.": "For example a player about to be sold, or one who costs too much.",
    "Valore massimo (mln)": "Maximum value (€m)",
    "Età massima": "Maximum age",
    "Dove": "Where",
    "Ovunque": "Anywhere",
    "In Serie A": "In Serie A",
    "All'estero": "Abroad",
    "Nessuno con questi filtri: alza il budget o l'età massima.": "Nobody with these filters: raise the budget or the maximum age.",
    "Il più simile": "Most similar",
    "somiglianza {p}%": "similarity {p}%",
    "Costa": "Costs",
    "{x} mln in meno di {who}": "€{x}m less than {who}",
    "{x} mln in più di {who}": "€{x}m more than {who}",
    "come {who}": "same as {who}",
    "Trovati": "Found",
    "dello stesso ruolo, fuori dalla sua squadra": "in the same position, outside his club",
    "Somiglianza": "Similarity",
    "100% = stessi numeri": "100% = same numbers",
    "G+A/90 (livello A)": "G+A/90 (Serie A level)",
    "Scheda": "Profile",
    "Confronta": "Compare",
    "apri": "open",
    "Somiglianza calcolata sui numeri dell'ultima stagione nello stesso ruolo: quota di minuti, "
    "partite da titolare, gol e assist ogni 90 minuti riportati al livello della Serie A con i "
    "coefficienti di campionato, gol+assist previsti per questa stagione e, dove ci sono, "
    "contrasti, intercetti, duelli e passaggi chiave. Il valore non entra nel confronto: è solo "
    "un filtro. I numeri non vedono tutto (stile di gioco, ruolo tattico, carattere): è una "
    "lista da cui partire a guardare le partite.": "Similarity computed on last season's numbers in the same position: minutes share, "
    "starts, goals and assists per 90 minutes scaled to Serie A level with league "
    "coefficients, predicted goals+assists this season and, where available, tackles, "
    "interceptions, duels and key passes. Value is not part of the comparison: it is only "
    "a filter. Numbers don't see everything (playing style, tactical role, character): "
    "this is a list to start watching matches from.",
    # Scorers
    "Marcatori": "Scorers",
    "Chi segna nella prossima giornata": "Who scores in the next round",
    "xMercato · Marcatori": "xMercato · Scorers",
    "La prossima giornata non è ancora in calendario: torna tra qualche giorno.": "The next round is not in the calendar yet: come back in a few days.",
    "La probabilità che ogni giocatore segni o faccia un assist, dai gol attesi della sua "
    "squadra in quella partita e dal suo rendimento, tenendo conto di chi è infortunato.": "The chance that each player scores or assists, from his team's expected goals in "
    "that match and his own output, accounting for injuries.",
    "Giornata {n}": "Round {n}",
    "{n} partite": "{n} matches",
    "Il più probabile": "Most likely",
    "{n}° più probabile": "No. {n} most likely",
    "Tutte le partite": "All matches",
    "{team} contro {x}": "{team} against {x}",
    "Avversario": "Opponent",
    "Segna": "Scores",
    "Gol o assist": "Goal or assist",
    "Titolare": "Starts",
    "Probabilità di segnare almeno un gol": "Chance of scoring at least one goal",
    "Probabilità di segnare o fare almeno un assist": "Chance of scoring or making at least one assist",
    "Probabilità di fare almeno un assist": "Chance of making at least one assist",
    "Probabilità di partire titolare: zero se infortunato o squalificato": "Chance of starting: zero if injured or suspended",
    "{x} gol attesi": "{x} expected goals",
    "Gol e assist ogni 90 minuti vengono dalla proiezione del giocatore (le sue stagioni in "
    "Serie A, corrette per l'età) unita ai gol e assist di questa stagione, e si alzano o si "
    "abbassano con i gol che la sua squadra dovrebbe segnare in quella partita rispetto al "
    "solito. Chi entra dalla panchina segna anche lui ogni tanto: per le riserve i numeri sono "
    "un po' bassi. I portieri non ci sono.": "Goals and assists per 90 minutes come from the player's projection (his Serie A "
    "seasons, adjusted for age) combined with this season's goals and assists, and go up "
    "or down with the goals his team should score in that match compared with usual. "
    "Substitutes score now and then too: for bench players the numbers are a little low. "
    "Goalkeepers are not included.",
    # Match prediction
    "Pronostico partita": "Match prediction",
    "Pronostico di una partita": "Match prediction",
    "Stimo la forza delle squadre…": "Estimating team strength…",
    "Non riesco a scaricare la {league}: riprova tra poco.": "I can't download the {league}: try again shortly.",
    "In casa": "Home",
    "In trasferta": "Away",
    "Come finirebbe giocata oggi, con la forza delle squadre stimata sui risultati di questa "
    "stagione e delle due precedenti.": "How it would end if played today, with team strength estimated from this season's "
    "results and the two before it.",
    "xMercato · Pronostico · {league}": "xMercato · Prediction · {league}",
    "Gol attesi {x} – {y}": "Expected goals {x} – {y}",
    "1 · vince {team}": "1 · {team} win",
    "X · pareggio": "X · draw",
    "2 · vince {team}": "2 · {team} win",
    "Più di 2,5 gol": "Over 2.5 goals",
    "Segnano entrambe: {p}": "Both teams score: {p}",
    "Probabilità di ogni risultato (%)": "Chance of each score (%)",
    "I risultati più probabili": "Most likely scores",
    "Gol {team}": "{team} goals",
    "Probabilità (%)": "Probability (%)",
    "Stesso modello della classifica simulata: forza in attacco e in difesa di ogni squadra "
    "con un modello di Poisson, partite recenti più pesanti, vantaggio del campo e correzione "
    "di Dixon-Coles per 0-0 e 1-1. Non tiene conto di infortuni, turnover e motivazioni: per "
    "la prossima giornata di Serie A, con gli assenti, vedi la pagina Classifica.": "Same model as the simulated table: each team's attacking and defensive strength from "
    "a Poisson model, recent matches weighing more, home advantage and the Dixon-Coles "
    "correction for 0-0 and 1-1. It ignores injuries, rotation and motivation: for the "
    "next Serie A round, with absences, see the Table page.",
}


HOW_IT_WORKS = """
- **Model.** Each team's attacking and defensive strength is estimated with a Poisson model from
  the results up to the chosen date and, if you leave it on, from the two previous seasons: older
  matches count less (half weight roughly every 9 months) and promoted teams start below average.
  The remaining matches are played thousands of times, with the Dixon-Coles correction that makes
  0-0 and 1-1 a little more frequent (plain Poisson underestimates draws).
- **How accurate it is.** Tested match by match on the 2020–2025 seasons, this model stays behind
  the bookmakers' odds, but closes about 60% of the gap compared with the model that uses only the
  current season. Details in `docs/STUDIO.md` in the repository.
- **Scenario.** Strength changes apply to all of a team's remaining matches. Fixed results go into
  the final table but do not change the strength estimate.
- **Clean comparison.** Scenario and baseline use the same random numbers: only the matches your
  changes touch are different, so the differences are not noise.
- **Injuries.** The remaining matches are played without the injured players until they are back.
  How much an absence weighs depends on how much the starting eleven is worth without him:
  according to bookmaker odds (2,447 matches since 2019), an eleven worth 10% less scores about 1%
  less and lets the opponent score 1.3% more. That is small, and indeed on 2023–2025 adding it did
  not improve the predictions: injuries move a few tenths of a point at most.
- **Limits.** Teams level on points are split by goal difference, not head-to-head. The model
  looks only at goals: xG improve the predictions little and there is no free, up-to-date source
  for the current season. No transfers or cup schedule. Early in the season the estimates stay
  uncertain.
"""
