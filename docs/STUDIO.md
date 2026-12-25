# Studio del progetto

## L'idea

xMercato risponde a tre domande sulla Serie A:

1. **Quanto varrà e come renderà un giocatore l'anno prossimo?**
2. **Quali acquisti verosimili dovrebbe fare ciascuna delle 20 squadre, e con che probabilità sarebbero buoni acquisti?**
3. **Come finirà il campionato?**

I tre pezzi sono collegati, ed è il collegamento a rendere il progetto interessante:

```mermaid
flowchart LR
    A[Proiezioni giocatore<br/>statistiche e minuti] --> B[Valore di mercato<br/>oggi e tra 12 mesi]
    A --> C[Suggerimenti di mercato<br/>per club]
    B --> C
    A --> D[Forza delle squadre]
    C -. "e se comprasse X?" .-> D
    D --> E[Simulazione del campionato]
```

Il prodotto finale è il ciclo "e se": scelgo un acquisto per una squadra e vedo come cambiano i suoi
punti attesi. È anche la base naturale del simulatore da usare tra amici.

## I quattro modelli

### A. Proiezioni del giocatore

- **Cosa prevede:** per la stagione successiva, i minuti giocati e i tassi per 90 minuti
  (npxG, xA, tiri, passaggi chiave, gol, assist).
- **Punto di partenza:** metodo "Marcel": media pesata delle ultime tre stagioni, regressione verso la
  media del ruolo (più forte per chi ha giocato poco), correzione per l'età. È semplice e difficile da battere.
- **Passo successivo:** gradient boosting o modello gerarchico; **coefficienti di campionato** stimati
  sui giocatori che hanno cambiato lega (quanto "vale" un gol in Eredivisie rispetto alla Serie A);
  effetto della squadra di arrivo.
- **Come si valuta:** addestramento sulle stagioni fino a T, verifica su T+1. Errore medio contro due
  riferimenti: "uguale all'anno scorso" e Marcel.
- **Dubbi:** i minuti sono la parte più difficile (infortuni, allenatore, concorrenza) e pesano più dei tassi.

#### Prima versione: Marcel in Serie A (14/12/2026)

`src/xmercato/models/projections.py`, `uv run xmercato proiezioni` (passo del workflow *Anagrafica*).
La tabella di partenza è giocatore-stagione di Serie A (`features/understat_seasons.py`): minuti, gol e
assist da Transfermarkt; tiri, xG, npxG e xA da Understat, tramite il collegamento degli ID (vedi
[DATI.md](DATI.md#identità-dei-giocatori)). L'xA è l'xG dei tiri serviti: l'archivio dà solo il nome di
chi ha servito il passaggio, attribuito a un giocatore nel 98,7% dei casi. 7.934 righe dal 2014/15.

Proiezione per 90 minuti: media delle ultime tre stagioni con pesi 5/4/3 per i minuti giocati, più `k`
minuti alla media del ruolo nella stagione precedente, poi ±1% l'anno prima dei 25 anni e dopo i 29.
`k` e l'età scelti sul 2016–2018, verifica sulle stagioni dopo, giocatori con almeno 900 minuti, errore
medio pesato sui minuti:

| Per 90 minuti | k | Verifica | Giocatori | Marcel | Come l'anno scorso | Media del ruolo |
|---|---|---|---|---|---|---|
| npxG | 1.350 | 2019–2023 | 1.343 | **0,046** | 0,059 | 0,059 |
| xA | 2.700 | 2019–2023 | 1.343 | **0,040** | 0,049 | 0,048 |
| Gol + assist | 3.600 | 2019–2025 | 1.872 | **0,091** | 0,112 | 0,107 |

Marcel sbaglia circa il **20% in meno** di "come l'anno scorso", che a sua volta non batte la semplice
media del ruolo: una stagione da sola dice poco. Il `k` alto per gol e assist (3.600 minuti, circa
40 partite) dice quanto sono rumorosi rispetto agli xG. Gli xG si fermano al 2023/24 perché l'archivio
Understat è fermo; gol e assist arrivano al 2025/26.

Nella pagina Mercato la colonna *G+A/90 previsti* (rosa e candidati) usa queste impostazioni sui soli
gol e assist, perché gli xG si fermano al 2023/24 (`mercato/proiezioni_<finestra>.csv`).

**Minuti** (`src/xmercato/models/minutes.py`). Minuti di Serie A nella stagione dopo, per chi resta in
Serie A: regressione lineare sui minuti delle ultime tre stagioni e sull'età, stimata sul 2016–2018.
I coefficienti escono quasi uguali a quelli fissi di Marcel: 757 + 0,49 × l'anno scorso + 0,05 × due
anni fa + 0,02 × tre anni fa, +13 minuti per ogni anno sotto i 25 e −47 per ogni anno sopra i 30.
Sul 2019–2025 (2.505 casi) l'errore medio è di **659 minuti**, contro 690 di "come l'anno scorso" e 817
della media: meglio, ma di poco. I minuti dipendono da cose che questi dati non vedono, come
allenatore, concorrenza nel ruolo e infortuni, ed è qui che c'è più margine.

*Storico infortuni (15/12/2026).* I dati gratuiti non hanno gli infortuni passati; il segnale più vicino
è la quota di partite di campionato in cui il giocatore non era tra i convocati (in mediana circa il 30%
a stagione: infortuni, squalifiche, scelte tecniche). Aggiunta al modello, stagione scorsa e media di tre,
non cambia nulla: errore 659 minuti con e senza. Resta fuori dal modello e nella verifica come confronto.

**Cosa manca:** gli altri campionati con i loro coefficienti, e minuti che tengano conto della rosa in
cui il giocatore arriva.

### B. Valore di mercato

- **Cosa prevede:** il valore Transfermarkt, in due versioni: "valore equo oggi" (lo scarto dal valore
  reale indica chi è sopra o sottovalutato) e "valore tra 12 mesi".
- **Variabili:** età (non lineare), ruolo, minuti, rendimento per 90, forza del campionato e del club,
  presenze in nazionale, scadenza del contratto, traiettoria del valore.
- **Come si valuta:** errore sul logaritmo del valore, per fasce. Il riferimento da battere è
  "il valore resta quello di oggi, corretto per la curva d'età": è un riferimento forte.
- **Dubbi:** il valore Transfermarkt è una stima della comunità, non un prezzo. I prezzi veri
  (trasferimenti pagati) sono pochi e distorti: si vede solo chi è stato venduto.
  Attenzione alle fughe di informazione: il valore di oggi contiene già notizie che le statistiche non vedono.

#### Prima versione: valore tra 12 mesi (14/12/2026)

`src/xmercato/models/value.py`, `uv run xmercato valore`, workflow *Valore*. Ogni 1° luglio dal 2015,
per ogni giocatore dei campionati di prima divisione con un valore aggiornato negli ultimi nove mesi,
il modello prevede il valore al 1° luglio successivo (73.099 casi). È una regressione sulla mediana
della variazione del log del valore. Usa valore attuale, età (un termine per anno), ruolo,
campionato, quota di minuti e gol+assist per 90 della stagione appena finita, e l'andamento del
valore nell'anno prima. Stimato sulle estati 2015–2020, verificato sulle 2021–2025 (36.460 casi):

| Fascia di valore | Giocatori | Modello | Uguale, corretto per l'età | Uguale |
|---|---|---|---|---|
| Tutti | 36.460 | **32,9%** | 33,3% | 40,0% |
| Sotto 2 mln | 21.669 | 33,8% | **33,3%** | 40,0% |
| 2–10 mln | 9.857 | 33,9% | **33,3%** | 42,9% |
| 10–30 mln | 3.599 | **30,6%** | 33,0% | 38,5% |
| Oltre 30 mln | 1.335 | **22,2%** | 22,5% | 25,0% |

Errore tipico: mediana dell'errore assoluto in percentuale. **Il riferimento resta quasi imbattuto**:
il modello guadagna solo tra 10 e 30 milioni (2,4 punti) e altrove pareggia. Il valore di oggi contiene
già quasi tutto quello che le statistiche di base sanno: più minuti e più gol+assist alzano il
valore futuro, ma di poco, e i giovani che giocano crescono di più. Una prima versione con la
regressione sulla media andava peggio del riferimento sotto i 10 milioni, perché molti valori non si
muovono affatto in un anno.

**Presenze in nazionale (provate il 14/12/2026, scartate).** Il dataset ha le presenze in nazionale solo
come sono oggi, ma ha tutte le partite dei grandi tornei per nazionali dal 2012 (3.859 partite, 63.550
presenze): `features/national.py` conta quelle giocate prima di ogni data, in totale e negli ultimi
quattro anni. Aggiunte al modello lo peggiorano di poco (errore tipico 33,3% invece di 32,9%; tra 10
e 30 milioni 31,7% invece di 30,6%), quindi restano fuori; `xmercato valore` mostra il confronto. Il
valore di mercato le contiene già. **Contratti:** il dataset ha solo la scadenza attuale, non quella
che c'era a ogni data passata, quindi non si possono verificare sul passato.

**Cosa manca:** forza del club, e il "valore equo oggi".

### C. Suggerimenti di mercato

Tre passaggi separati, ognuno verificabile da solo.

1. **Fabbisogno.** Per ogni club e ruolo: minuti coperti dalla rosa l'anno prossimo (proiezioni A,
   età, contratti e prestiti in scadenza) confrontati con il livello medio del campionato in quel ruolo.
2. **Plausibilità.** Probabilità che *quel* club compri *quel* giocatore, imparata dai trasferimenti
   passati: costo stimato rispetto alle spese abituali del club, età rispetto al profilo dei suoi
   acquisti, campionato di provenienza, differenza di livello tra i due club, contratto residuo.
   Vincoli espliciti dove servono (per esempio i posti per extracomunitari).
3. **Probabilità di buon acquisto.** Classificatore calibrato, addestrato sui trasferimenti verso i
   Big 5 con almeno due stagioni di storia successiva.

Per ogni club l'uscita è una lista per ruolo: costo stimato, plausibilità, probabilità di successo,
variazione dei punti attesi (dal modello D).

- **Come si valuta:** per la plausibilità, quanti acquisti reali di un'estate passata comparivano tra
  i primi N suggeriti. Per il successo, curva di calibrazione e Brier score contro la frequenza di base.
- **Dubbi:** la definizione di "buon acquisto" è una scelta, non un fatto (vedi [decisioni prese](#decisioni-prese)).
  Prestiti con diritto o obbligo di riscatto, molto usati in Serie A, complicano il costo.
  Volontà del giocatore, procuratori e stipendi non si osservano.

#### Versione di gennaio 2027 (fase G)

Prima versione, costruita con quello che c'è oggi: rose verificate a mano, minuti e formazioni dal
dataset Transfermarkt (14 campionati europei, fino al 2025/26), valori di luglio 2026. Codice in
`src/xmercato/recommend/`, risultati in `mercato/`, pagina **Mercato** nell'app.

- **Fabbisogni** (`needs.py`). Otto ruoli (portiere, centrale, terzino o esterno destro e sinistro,
  centrocampista centrale, trequartista o seconda punta, esterno d'attacco, centravanti). Per ognuno:
  quanti giocatori ci sono contro quanti ne servono col modulo usato l'anno scorso (un ricambio per
  titolare, tre portieri; i giocatori in più di un ruolo vicino contano mezzo); quanto valgono i
  titolari rispetto a un titolare tipico della squadra, al netto del distacco che c'è di solito in quel
  ruolo; età e contratti in scadenza.
- **Candidati** (`candidates.py`). Tutti i giocatori visti nel 2025/26 nei 14 campionati. Un modello
  logistico, addestrato sugli acquisti dei club di Serie A dal 2019 contro un campione dei non
  acquistati, stima la probabilità che *quel* club prenda *quel* giocatore nella finestra. Conta
  soprattutto il prezzo rispetto al livello del club (né troppo caro né troppo poco), poi età,
  esperienza in Serie A, minuti giocati, nazionalità e rapporti precedenti tra i due club.
- **Ruolo previsto.** Titolare se il candidato vale almeno quanto i titolari attuali del ruolo,
  rotazione se almeno la metà, altrimenti riserva: è il ruolo con cui verrà giudicato il "buon acquisto".

**Verifica** (`uv run xmercato mercato verifica`): addestramento sulle finestre 2019–2022, prova sulle
2023–2025, ricostruendo ogni volta la rosa e il mercato con quello che si sapeva prima della finestra.

| Candidati: dove cadeva l'acquisto vero tra i circa 1.200 candidati del suo ruolo | Primi 10 | Primi 50 | Rango mediano |
|---|---|---|---|
| Modello | **18%** | **43%** | **73** |
| Giocatori col valore più vicino a quello della squadra | 5% | 24% | 125 |
| A caso | 0,2% | 4% | 570 |

Le probabilità sono calibrate: sulle finestre di prova il modello si aspettava 407 acquisti dai
campionati coperti, ce ne sono stati 468. Due acquisti su tre arrivano da questi campionati; il terzo
da Serie B, Sudamerica e campionati senza statistiche nel dataset, che la lista non vede.

| Fabbisogni: acquisti veri caduti nei due ruoli più "urgenti" | Gennaio | Estate |
|---|---|---|
| Classifica dei fabbisogni | 23% | 24% |
| Ruoli comprati più spesso (centrocampo e difesa centrale) | 38% | 37% |
| A caso | 25% | 25% |

**I fabbisogni non prevedono dove compra un club.** Nemmeno la profondità da sola: i reparti corti
non vengono rinforzati più spesso degli altri. Le cause probabili: partenze e infortuni che una rosa
ricostruita dalle presenze non mostra, acquisti di occasione, giovani presi per essere girati in
prestito. Per questo nell'app la classifica dei fabbisogni è presentata come una lettura della rosa,
non come una previsione; resta utile per scegliere in quale ruolo guardare i candidati.

**Rendimento della stagione** (`performance.py`, aggiunto il 18/11/2026). Due segnali, entrambi
misurati contro le attese di inizio stagione:

- *Reparti*, per tutte le squadre e solo dai risultati: gol fatti e subiti finora contro quelli che il
  modello della classifica (fase 1) si aspettava dalle forze di inizio stagione e dagli avversari
  incontrati, al netto di quanto si segna in tutto il campionato quest'anno. Un attacco sotto le
  attese alza l'urgenza di centravanti (pieno), esterni e trequartisti (70%); una difesa sotto le
  attese quella di centrali (pieno), portiere (70%) e terzini (50%).
- *Attaccanti titolari*, con i marcatori di football-data.org (gol, assist, partite): gol più assist
  per partita contro quelli dei giocatori di pari ruolo e valore in Serie A dal 2018 (regressione di
  Poisson). Un titolare che non compare tra i marcatori conta come zero, su metà delle partite.

Ogni segnale è uno scarto in deviazioni standard (approssimazione di Poisson): da zero a tre sotto le
attese diventa un'urgenza da 0 a 1. **È l'unico segnale che i club seguono davvero.** A gennaio,
dal 2019 al 2025, ha comprato un centravanti:

| Attacco a fine dicembre, rispetto alle attese | Squadre | Hanno preso un centravanti |
|---|---|---|
| Molto sotto (oltre una deviazione standard) | 32 | **50%** |
| Poco sotto | 33 | 36% |
| Poco sopra | 46 | 28% |
| Molto sopra | 29 | 24% |

Per la difesa è lo stesso: ha preso un centrale il 63% delle squadre con la difesa molto sotto le
attese, contro il 32–39% delle altre. Aggiunto alla classifica dei fabbisogni di gennaio, sulle finestre
2023–2025 porta gli acquisti caduti nei due ruoli più urgenti dal 23% al 27% (nel primo ruolo dal 9% al
15%). I pesi di gennaio sono stati scelti sul 2019–2022: profondità 1, rendimento 1,2, qualità 0,25
(la qualità peggiorava la previsione, resta come lettura della rosa).

**Infortuni** (`availability.py`). Da una lista tenuta a mano (vedi [DATI.md](DATI.md#infortunati)):
chi resta fuori oltre la chiusura della finestra esce dal calcolo della rosa, chi è infortunato non viene
giudicato sui gol; i candidati fuori oltre la finestra spariscono dalla lista. L'app ricalcola i fabbisogni
dai pezzi salvati in `mercato/` (rosa, utilizzo dei ruoli, rendimento), così una modifica all'elenco
degli infortuni si vede subito. Non c'è uno storico degli infortuni, quindi questo pezzo non è
verificato sul passato. Nel simulatore della classifica gli infortuni entrano tramite il valore
dell'undici titolare (vedi [Infortuni nella classifica](#infortuni-nella-classifica)).

**Cosa manca ancora:** la probabilità di *buon* acquisto (servono le proiezioni dei giocatori, fasi 2-4)
e i campionati senza statistiche.

### D. Classifica

- **Modello attuale.** Forza in attacco e in difesa di ogni squadra con un modello di Poisson, poi
  migliaia di simulazioni delle partite rimanenti. La forza si stima dalla stagione in corso **e dalle
  due precedenti**, con le partite più vecchie che pesano meno (metà peso ogni 270 giorni) e le
  neopromosse che partono sotto la media (`src/xmercato/models/forecast.py`).
- **Correzione Dixon-Coles** (aggiunta il 14/12/2026): vedi [sotto](#correzione-dixon-coles).
- **Passo successivo:** una **stima
  pre-stagionale dalla rosa** (valore di mercato e proiezioni A): è il pezzo che collega il mercato alla
  classifica, e il punto in cui il modello perde di più contro i bookmaker (inizio stagione, squadre
  che cambiano molto in estate).
- **Dubbi:** battere i bookmaker non è un obiettivo realistico; avvicinarsi sì.
  380 partite a stagione sono poche: molta differenza tra modelli è rumore.

#### Verifica sul passato (backtest)

Ogni settimana di una stagione il modello viene stimato **solo sulle partite già giocate** e prevede
quelle della settimana. Le probabilità 1X2 si confrontano con i risultati e con le quote di chiusura dei
bookmaker (Pinnacle quando c'è, altrimenti la media del mercato, margine tolto). Le impostazioni sono
state scelte sulle stagioni **2015–2019** (circa 300 combinazioni) e poi misurate, senza più toccarle,
sulle **2020–2025**: 2.280 partite. Si rifà con `uv run xmercato backtest`.

| Modello (prove 2020–2025) | Log loss | RPS | Brier |
|---|---|---|---|
| Quote dei bookmaker | **0,962** | **0,189** | **0,573** |
| Due stagioni precedenti, gol + xG a metà | 0,984 | 0,195 | 0,586 |
| Due stagioni precedenti, solo gol (base dell'app, prima di Dixon-Coles) | 0,985 | 0,196 | 0,587 |
| Solo la stagione in corso, gol (modello di partenza) | 1,015 | 0,205 | 0,607 |
| Riferimento: 1/3 a ogni esito | 1,099 | | |

Più basso è meglio. Cosa se ne ricava:

- **Le stagioni precedenti contano davvero.** Il modello nuovo recupera circa il **57%** della
  distanza tra il modello di partenza e i bookmaker (differenza di 0,030 ± 0,011 per partita, ben oltre
  il rumore). Quasi tutto il guadagno è nelle prime dieci giornate (log loss 1,064 → 0,981), quando la
  sola stagione in corso dice pochissimo.
- **Gli xG aiutano poco.** Mescolare a metà gol e xG migliora di 0,002 ± 0,0025: dentro il rumore.
  Usare solo gli xG va peggio che usare solo i gol. Per questo l'app usa il modello con i soli gol, che
  non ha bisogno di una fonte di xG per la stagione in corso (vedi [DATI.md](DATI.md#storico-per-la-classifica)).
- **I bookmaker restano avanti** di 0,021 ± 0,007 per partita, soprattutto a inizio stagione: sanno del
  mercato estivo, degli infortuni e degli allenatori nuovi, il modello no.

Errore medio sui punti finali (per squadra), simulando il resto della stagione da una certa giornata:

| Simulando da… | Inizio | Giornata 10 | Giornata 19 | Giornata 28 |
|---|---|---|---|---|
| Due stagioni precedenti, solo gol | 8,9 | **6,4** | 4,7 | 3,1 |
| Solo la stagione in corso | — | 7,8 | **4,6** | **3,0** |
| Media punti attuale proiettata | — | 9,1 | 5,6 | 3,3 |

Prima del via il modello sbaglia di quasi 9 punti a squadra: senza il mercato estivo non può fare di
meglio. Dalla metà stagione in poi i due modelli si equivalgono.

#### Correzione Dixon-Coles

Il modello di Poisson tratta i gol delle due squadre come indipendenti, e così sottostima i pareggi:
nel 2020–2025 ne prevedeva il 23,5% contro il 26,9% reale. La correzione di Dixon e Coles (1997)
cambia solo le probabilità di 0-0, 1-0, 0-1 e 1-1 con un unico numero per tutto il campionato, `rho`.
Con `rho` negativo crescono 0-0 e 1-1.

`rho` è stimato sulle previsioni settimanali del 2015–2019 (ogni partita prevista solo da quelle
giocate prima): **−0,058**. Poi, senza più toccarlo, è stato provato sulle 2.280 partite del 2020–2025
(`uv run xmercato backtest --dixon-coles`):

| Prove 2020–2025 | Log loss | RPS | Brier | Pareggi previsti | 0-0 previsti |
|---|---|---|---|---|---|
| Quote dei bookmaker | **0,962** | **0,189** | **0,573** | 25,7% | |
| Con Dixon-Coles (**usato nell'app**) | 0,983 | 0,196 | 0,586 | 24,8% | 7,7% |
| Senza | 0,985 | 0,196 | 0,587 | 23,5% | 7,1% |
| Risultati veri | | | | 26,9% | 6,8% |

Il guadagno è piccolo ma oltre il rumore: 0,0022 di log loss per partita (intervallo al 95%
0,0009–0,0034), circa un decimo della distanza dai bookmaker. `rho` stagione per stagione va da −0,16
a +0,01: è il motivo per cui si usa un solo valore stimato su cinque stagioni invece di stimarlo ogni
volta. Nel simulatore la correzione entra nell'estrazione dei risultati: i gol di casa dalla loro
distribuzione, quelli in trasferta dalla distribuzione dato il punteggio di casa, ognuno con il suo
flusso di numeri casuali, così il confronto tra scenari resta pulito.

#### Partenza dal valore dell'undici (15/12/2026)

Il "passo successivo" indicato sopra: invece di partire dalla media del campionato, ogni squadra
parte da un punto fissato dal valore di mercato del suo undici abituale (mediana delle ultime dieci
formazioni), `beta × log(valore / mediana)` sia in attacco sia in difesa (`models/squad_prior.py`).
`beta` scelto sul 2015-2019 tra 0,1 e 0,6: **0,4**. Verifica sul 2020-2025 (`uv run xmercato
backtest --rosa data/mercato`, workflow *Verifica previsioni*):

| Prove 2020–2025 | Log loss | Prime 10 giornate | Esito più probabile azzeccato |
|---|---|---|---|
| Quote dei bookmaker | **0,9624** | **0,9499** | **54,5%** |
| Con il valore dell'undici, `beta` 0,4 (**usato per la prossima giornata**) | 0,9810 | 0,9763 | 53,6% |
| Senza | 0,9832 | 0,9781 | 53,3% |

Un guadagno piccolo, circa un decimo della distanza dai bookmaker, come Dixon-Coles. Il 59% di
esiti azzeccati della pagina Previsioni è su poche giornate di questa stagione: sul lungo periodo
modello e bookmaker stanno tra il 53 e il 55%. Per le previsioni di ogni giorno, dato che le
formazioni di questa stagione non sono nei dati, l'undici è quello più probabile dalle rose
della pagina Mercato (valori Transfermarkt), ricostruito con lo stesso calcolo del simulatore.

#### Quote delle partite già giocate (25/12/2026)

Un gol decide una partita, quindi il risultato dice poco su quanto valgono due squadre. Le quote della
stessa partita dicono molto di più: riassumono formazioni, infortuni e stato di forma. Il modello ora
impara anche da quelle (`models/market.py`): le quote di ogni partita **già giocata** diventano gol
attesi, e il bersaglio della stima è 0,9 × gol attesi dalle quote + 0,1 × gol veri. Le quote della
partita da prevedere non entrano mai. Dato che le quote sono meno rumorose dei gol, il modello può
dimenticare prima (metà peso ogni 45 giorni invece di 270) e fidarsi di più dei dati (shrinkage 0,3
invece di 4). Se meno dell'80% delle partite ha le quote, torna da solo al modello dei gol.

Impostazioni scelte sul 2015–2019, poi verificate sul 2020–2025 (workflow *Verifica previsioni*, quote
di chiusura di football-data.co.uk):

| Serie A 2020–2025, 2.280 partite | Log loss | Punti finali: errore dall'inizio | dalla giornata 10 | dalla 19 | dalla 28 |
|---|---|---|---|---|---|
| Quote della partita stessa | **0,9624** | | | | |
| Gol + quote passate + valore dell'undici (**prossima giornata**) | 0,9678 | | | | |
| Gol + quote passate (**classifica**) | 0,9688 | **8,2** | **5,7** | **4,5** | **3,0** |
| Solo gol + valore dell'undici (usato prima per la prossima giornata) | 0,9810 | | | | |
| Solo gol (usato prima per la classifica) | 0,9832 | 8,9 | 6,4 | 4,7 | 3,1 |

Le quote passate recuperano circa il **70%** della distanza dai bookmaker e migliorano tutte e sei le
stagioni. L'esito più probabile si avvera nel 54,1% delle partite (bookmaker 54,5%, solo gol 53,3%). Il
peso del valore dell'undici resta 0,4, il migliore anche con le quote; uno shrinkage di 1 invece di 0,3
sarebbe appena meglio con il valore dell'undici (0,9674) ma peggio senza, quindi ne usiamo uno solo.

Con le stesse impostazioni migliorano anche gli altri quattro campionati del sito (log loss guadagnato
per partita, 2020–2025): Ligue 1 0,015 ± 0,003, Bundesliga 0,013 ± 0,003, Premier League 0,012 ± 0,003,
Liga 0,011 ± 0,002. Qui e nelle prove sotto le quote sono quelle pre-partita di Bet365, dall'archivio
[Club-Football-Match-Data](https://github.com/xgabora/Club-Football-Match-Data-2000-2025).

Altre fonti provate insieme a questa, e lasciate fuori:

| Fonte | Esito |
|---|---|
| Elo di ClubElo come punto di partenza | Altri 0,002 in Serie A, ma niente in Premier League, Bundesliga e Ligue 1; e aggiunge un sito da cui dipendere |
| Tiri in porta (football-data.co.uk) | 0,001 in meno da soli sul 2015–2019, niente insieme alle quote |
| Partite di coppa europea nei quattro giorni prima (openfootball) | Gol fatti −6% ± 4%, subiti +6% ± 6%: non distinguibile dal caso |

Il modello dei soli gol resta dove serve un metro indipendente dai bookmaker: il rendimento dei reparti
nei fabbisogni e la stima di quanto pesano le assenze.

#### Infortuni nella classifica

Il modello stima la forza delle squadre dai risultati: un'assenza pesa solo quando si vede nei
risultati. Per farla pesare prima serve sapere quanto vale un giocatore per la sua squadra. Misura
usata: il **valore di mercato dell'undici titolare** (Transfermarkt, alla data della partita), contro
l'undici abituale della squadra (mediana delle dieci partite precedenti). Tabella delle formazioni
2018–2025: `formazioni_serie_a.csv.gz` (vedi [DATI.md](DATI.md#tabelle-per-il-mercato)).

- **Dai gol non si vede quasi niente.** Con la forza delle squadre fissata stagione per stagione, un
  undici più debole cambia i gol di poco e in modo non distinguibile da zero (effetto sui gol propri
  +0,04 ± 0,13 per unità di log del valore). I gol sono troppo rumorosi, e gli allenatori fanno turnover
  proprio contro gli avversari più facili.
- **Dalle quote sì.** Le quote di chiusura conoscono già le formazioni. Su 2.447 partite (2019–2025),
  confrontando i gol attesi dai bookmaker con quelli del nostro modello: un undici che vale il 10% in
  meno fa calare i gol attesi della squadra dell'1,0% (± 0,3%) e aumentare quelli dell'avversario
  dell'1,3% (± 0,3%). Si rifà con `uv run xmercato formazioni`.
- **Ma non migliora le previsioni.** Correggendo il modello con le formazioni vere (che prima della
  partita non si conoscono nemmeno), sul 2023–2025 il log loss passa da 0,984 a 0,985: nessun guadagno.

Nel simulatore (`src/xmercato/models/lineups.py`) l'undici di ogni squadra viene ricostruito settimana
per settimana fino a fine stagione senza gli infortunati dell'elenco della pagina Mercato, e il calo
medio di valore diventa un fattore sui gol fatti e subiti, con i coefficienti dei bookmaker.
Con gli infortuni del 18/11/2026 l'effetto più grande è il Lecce (undici −7%, −0,3 punti attesi), poi
Sassuolo, Juventus e Milan (−0,2): gli infortuni contano poco sulla classifica finale, perché i
sostituti valgono qualcosa e la maggior parte delle assenze dura poche settimane. Il pezzo è attivo
nell'app (si può spegnere) perché è il modo corretto di tenerne conto, non perché migliori i numeri.

## Pro

- **Si parte da modelli semplici e spiegabili**, ognuno con un riferimento da battere: i miglioramenti si misurano.
- **Ogni modulo si può mostrare da solo.** La classifica funziona già; non serve finire tutto per avere qualcosa da far vedere.
- **Costo zero** nella versione iniziale (vedi [ARCHITETTURA.md](ARCHITETTURA.md)).
- **Buon progetto da portfolio:** raccolta dati, collegamento di fonti diverse, modelli, simulazione, app.
  Le probabilità calibrate con verifica sul passato valgono più di un modello complicato.

## Limiti

- **Dettaglio dei dati.** Gratis e aggiornabile si arriva a tiri e xG. Niente dati di tracking, niente
  eventi completi. Vedi [DATI.md](DATI.md).
- **Dati freschi.** Il dataset Transfermarkt principale è fermo a luglio 2026.
- **Fuori dai Big 5 si vede poco**, ed è da lì che arrivano molti acquisti della Serie A.
- **Il calcio è rumoroso.** Le previsioni vanno presentate come intervalli e probabilità, mai come numeri secchi.
- **Manutenzione.** Gli scraper si rompono. Con poche fonti e una cache locale il danno è limitato, ma non nullo.
- **Aspetti legali.** Termini d'uso delle fonti: progetto personale, nessun dato grezzo ridistribuito.

## Integrazioni possibili

| Integrazione | Cosa aggiunge | Costo | Note |
|---|---|---|---|
| **Notizie e voci di mercato** | Contesto nell'app ("se ne parla"), e un segnale di "intensità delle voci" per la plausibilità | Gratis con feed RSS e GDELT; l'estrazione con un LLM può richiedere una API a pagamento | Si salvano solo titolo, link, data ed entità riconosciute, mai il testo. Sotto-progetto carino: **affidabilità delle fonti**, cioè quante voci di ciascuna testata si sono avverate |
| Infortuni | Migliora il modello dei minuti | Gratis (storico in `salimt/football-datasets`) | Storico fermo a ottobre 2025 |
| Quote dei bookmaker | Riferimento per la classifica; quelle passate sono nel modello | Gratis (football-data.co.uk) | Fatto il 25/12/2026 |
| Attributi EA FC | Informazione di partenza per chi non ha xG | Gratis (Kaggle) | Valutazioni soggettive |
| Fantacalcio | Le proiezioni A diventano un aiuto per l'asta | Gratis | Buon gancio per gli amici |
| Statistiche extra Big 5 | Colma il buco principale | API-Football a pagamento (da 19 USD/mese) | Primo candidato se si decide di spendere |
| **Simulatore tra amici** | Ognuno gestisce un club con un budget, mercato a turni, stagione simulata | Gratis entro i piani free (serve login e database) | Cambia l'architettura: vedi [ARCHITETTURA.md](ARCHITETTURA.md#evoluzione) |

## Decisioni prese

Registro delle scelte, con la data. Si cambia idea aggiungendo una riga, non cancellando.

| Data | Tema | Decisione |
|---|---|---|
| 16/11/2026 | **"Buon acquisto"** | Entro due stagioni dall'arrivo il giocatore ha giocato almeno il 40% dei minuti disponibili **e** il suo valore è almeno quello atteso per la sua età |
| 16/11/2026 | **Rose 2026/27** | Raccolte a mano per le 20 squadre di Serie A, finché il dataset Transfermarkt resta fermo. Formato in [DATI.md](DATI.md#rose-raccolte-a-mano) |
| 16/11/2026 | **Candidati** | Tutti i campionati. Fuori dai Big 5 i dati sono ridotti: l'incertezza viene stimata e mostrata accanto a ogni suggerimento |
| 16/11/2026 | **Finestre di mercato** | Entrambe: gennaio 2027 con una versione ridotta, estate 2027 con quella completa (vedi [ROADMAP.md](ROADMAP.md#due-traguardi)) |
| 16/11/2026 | **Lingua** | Documentazione e README in italiano |
| 16/11/2026 | **Prestiti** | Di norma un prestito non è un acquisto: prestito secco e diritto di riscatto non esercitato restano fuori. Obbligo di riscatto e diritto esercitato contano come acquisto dalla data di arrivo. Scelta provvisoria, da rivedere sui dati |
| 16/11/2026 | **Soglia dei minuti** | Non è fissa: dipende dal ruolo per cui il giocatore è stato preso. Un secondo portiere che fa il secondo portiere è un acquisto riuscito |
| 16/11/2026 | **Acquisti di gennaio** | Stessa definizione, valutata sulla stagione e mezza disponibile |
| 16/11/2026 | **Simulatore interattivo** | Previsto, in tre livelli crescenti (vedi [ROADMAP.md](ROADMAP.md#simulatore-interattivo)) |
| 19/11/2026 | **Infortuni nella classifica** | Valore dell'undici titolare con i coefficienti stimati dalle quote dei bookmaker; effetto piccolo (al massimo qualche decimo di punto) e nessun miglioramento misurabile delle previsioni. Attivo nell'app, spegnibile |
| 25/12/2026 | **Quote passate nel modello** | Classifica e previsioni imparano dai gol e dalle quote delle partite già giocate, mai da quelle della partita da prevedere: così il confronto con i bookmaker resta onesto |
| 18/11/2026 | **Rendimento nei fabbisogni** | Reparti dai risultati (automatico) e attaccanti dai marcatori di football-data.org (con chiave gratuita). Fantacalcio.it e FBref esclusi: i loro termini vietano estrazione automatica e strumenti pubblici. Aggiornamento automatico ogni martedì |
| 18/11/2026 | **Mercato di gennaio** | Fabbisogni come lettura della rosa (la verifica mostra che non prevedono gli acquisti); candidati ordinati per probabilità che il club li prenda, con il ruolo previsto. La probabilità di buon acquisto arriva con le fasi 2-4 |
| 17/11/2026 | **Modello della classifica** | Due stagioni precedenti, metà peso ogni 270 giorni, neopromosse sotto la media, solo gol. Gli xG non migliorano in modo misurabile e non hanno una fonte aggiornata: restano nel backtest, fuori dall'app |

### Come si applica la definizione di "buon acquisto"

- **Ruolo atteso.** Al momento dell'acquisto si stima per cosa è stato preso il giocatore: titolare,
  rotazione o riserva. La stima usa solo ciò che si sapeva allora: costo rispetto alle spese del club,
  valore rispetto ai compagni di reparto, età. Da qui vengono i **minuti attesi**.
- **Criterio dei minuti.** L'acquisto supera il criterio se ha giocato almeno quanto atteso per il suo
  ruolo. Il 40% dei minuti disponibili resta la soglia per chi è stato preso da titolare; per rotazione
  e riserva la soglia scende in proporzione ai minuti attesi. I valori esatti si calibrano nella fase 4.
- **Criterio del valore.** Invariato: valore almeno pari a quello atteso per l'età, dal modello B.
  Serve quindi la fase 3 prima della fase 4.
- **Minuti disponibili.** I minuti di campionato del club che lo ha comprato; i periodi passati in
  prestito altrove contano come minuti non giocati.
- **Finestra di osservazione.** Due stagioni per gli acquisti estivi, una stagione e mezza per quelli
  di gennaio, con minuti disponibili e valore atteso calcolati sullo stesso periodo.
- **Dati utilizzabili.** L'etichetta richiede la finestra completa: l'ultima estate utilizzabile per
  l'addestramento è il 2024, l'ultimo gennaio il 2025.

Rischio da tenere d'occhio: il ruolo atteso è a sua volta una stima. Se è sbagliata, un titolare mancato
passa per una riserva riuscita. Va verificata a mano su un campione di acquisti noti.

### Prima versione della probabilità di buon acquisto (14/12/2026)

`src/xmercato/models/good_buy.py`, `uv run xmercato buon-acquisto`, workflow *Valore*. Acquisti estivi
dei club dei Big 5 dal 2015, senza rientri dai prestiti né promozioni dalle giovanili: 3.952 con tutti i
dati. Come sopra: ruolo atteso dal valore contro l'11° più caro della rosa (titolare se vale almeno
quanto lui, rotazione se almeno la metà, altrimenti riserva); minuti sulle prime due stagioni, con soglia
del 40% per i titolari e in proporzione per gli altri (dalle mediane del periodo di addestramento);
valore dopo due anni almeno quello atteso per l'età (dal modello B). I prestiti, per ora, restano dentro.
Regressione logistica su ciò che si sapeva il giorno dell'acquisto, addestrata sul 2015–2020 e
verificata sul 2021–2024 (2.073 acquisti):

| 2021–2024 | Brier | Log loss | AUC |
|---|---|---|---|
| Modello | **0,231** | **0,653** | **0,60** |
| Frequenza per ruolo atteso | 0,235 | 0,664 | 0,58 |
| Frequenza di base | 0,238 | 0,668 | 0,51 |

Il modello distingue un po' (AUC 0,60), ma poco: il successo di un acquisto dipende soprattutto da ciò
che questi dati non vedono. Tende a essere ottimista: tra gli acquisti a cui dava il 50–60% ne è riuscito
il 42%, perché nel 2021–2024 i buoni acquisti sono stati meno che nel periodo di addestramento. Riusciti
per ruolo atteso: 29% dei titolari, 39% delle rotazioni, 46% delle riserve. Prendere un titolare che
regga il 40% dei minuti e tenga il valore è il caso più difficile.

Le presenze nei tornei per nazionali prima dell'acquisto (vedi il modello B) non aiutano neanche qui:
AUC 0,598 invece di 0,602, Brier 0,232 invece di 0,231. Restano fuori.

**Aggiornamento del 15/12/2026.** I prestiti (il giocatore torna al club che lo ha ceduto entro circa una
stagione: 24% degli acquisti) ora sono separati, e il costo del cartellino entra nel modello. Sui soli
acquisti definitivi 2021–2024: Brier 0,236 contro 0,246 delle frequenze per ruolo, AUC 0,62 (prima 0,60);
le ultime 4 estati da sole non fanno meglio, la nazionale nemmeno. I contratti restano fuori: i dati hanno
solo la scadenza attuale. Il modello va sul sito come **fascia** (bassa, media, alta) nella colonna
*Riuscita* dei candidati, calcolata come se il giocatore fosse pagato al suo valore: nella verifica è
riuscito circa il 29%, il 38% e il 53% degli acquisti delle tre fasce.

### Seconda prova: contratti, nazionali, tendenza (15/12/2026)

Tre aggiunte provate sugli acquisti definitivi del 2021-2024 (Brier, più basso è meglio; il
riferimento è la frequenza per ruolo, 0,2459):

| Variante | Brier | AUC |
|---|---|---|
| definitivi + costo (**sul sito**) | 0,2358 | 0,622 |
| + tendenza (valore rispetto a un anno prima, minuti di due stagioni prima) | 0,2357 | 0,623 |
| + tendenza + presenze in nazionale | 0,2362 | 0,622 |

Nessuna cambia qualcosa. I contratti non si possono provare: Transfermarkt dà solo la scadenza di
oggi, non quella al momento del trasferimento. Le curve d'età sono già dentro, perché la soglia del
"tiene il valore" è proprio la variazione tipica per età. Il modello resta quello di prima e resta sul
sito: batte la frequenza per ruolo in modo stabile (circa 4% di Brier in meno, AUC 0,62), ma distingue
poco, ed è per questo che la pagina mostra solo tre fasce larghe.

## Previsioni della prossima giornata, alla prova

Ogni mattina il workflow *Previsioni* salva le probabilità 1X2 della giornata successiva (modello dei
gol con Dixon-Coles, stagione in corso più le due precedenti). Una partita si congela al calcio d'inizio:
`previsioni/archivio.csv` tiene quello che il modello diceva *prima*. Quando il risultato è nello storico,
`previsioni/verifica.csv` lo confronta con l'esito e con le quote di chiusura dei bookmaker (margine tolto),
e la pagina *Previsioni* dell'app ne mostra il riepilogo.

Le partite di questa stagione giocate prima della prima previsione pubblicata (14/12/2026) sono
**ricostruite** una volta sola, settimana per settimana, usando solo i risultati precedenti. Sono
marcate come tali e si possono escludere nella pagina: sono oneste nel metodo, ma non sono state
pubblicate prima delle partite.

## Coefficienti di campionato

Quanto valgono in Serie A i gol + assist ogni 90 minuti fatti altrove: dai giocatori passati tra un
campionato e la Serie A in stagioni consecutive (almeno 900 minuti in entrambe), il rapporto tra il loro
G+A/90 dopo e prima, diviso per lo stesso rapporto di chi è rimasto in Serie A (età, ritorno verso la
media dopo un'annata buona, che è spesso quando un club compra). Valgono anche le uscite dalla Serie A,
rovesciate. Ogni coefficiente è avvicinato a 1 in base a quanti spostamenti lo sostengono (peso di 15
spostamenti). Un campionato senza coefficiente prende quello tipico dei campionati minori. Il file
`mercato/coefficienti_campionati_<finestra>.csv` si rifà a ogni aggiornamento del mercato, con la verifica
sugli arrivi delle ultime due stagioni nel riepilogo del workflow. Le pagine Mercato (colonna *G+A/90
livello A*), Giocatori e Confronto usano i numeri riportati alla Serie A.

## Curve d'età e proiezioni a 2-3 stagioni

`models/aging.py`, metodo dei delta: per ogni giocatore con due stagioni consecutive nei principali
campionati europei, il cambio da un anno all'altro di valore (log), gol + assist per 90 (stesso campionato,
900+ minuti in entrambe) e quota di minuti, mediato per gruppo di ruolo (portieri, difensori,
centrocampisti, attaccanti) ed età e smussato sulle età vicine. La scheda giocatore porta avanti i numeri
di oggi per tre stagioni. Conta solo chi gioca entrambe le stagioni, quindi per i più anziani le curve
sono un po' ottimiste. La verifica (valore dopo due stagioni, curve stimate sulle stagioni prima) è nel
riepilogo del workflow *Aggiorna mercato*.

## Simulatore di mercato

La pagina *Simulatore* toglie e aggiunge giocatori alla rosa di una squadra e rifà tre conti:
i fabbisogni (lo stesso calcolo della pagina Mercato, con gli infortuni che seguono il giocatore),
il valore dell'undici titolare più probabile e, da questo, i gol fatti e subiti con le elasticità
stimate sulle quote (+10% di valore dell'undici: circa +1% di gol fatti e −1,3% di gol degli
avversari). La classifica si simula con e senza le mosse sulle stesse partite casuali, così la
differenza è solo quella delle mosse. Un giocatore preso da un'altra squadra di Serie A la
indebolisce. Gli effetti sono piccoli: un titolare da 40 milioni al posto di uno da 10 sposta
qualche decimo di punto a fine stagione, coerente con quanto le quote reagiscono alle formazioni.

### Punti in più per ogni candidato (14/12/2026)

Lo stesso conto, fatto per tutti i candidati della pagina Mercato senza simulare
(`recommend/points.py`): per ogni squadra si calcolano i punti attesi delle partite che restano,
partita per partita dalle forze stimate, prima e dopo un undici che vale il 10% in più. Il
rapporto è la "pendenza" della squadra (con mezza stagione da giocare, circa 0,3 punti per un
+10%; una stagione intera circa 0,7). Il candidato entra al posto del titolare più debole del
suo ruolo se vale di più, altrimenti porta zero; i punti sono la variazione dell'undici per la
pendenza. Le partite prima dell'apertura della finestra sono contate anche loro, quindi a
gennaio la stima è un po' larga. Non tiene conto della panchina, né di chi indebolisce la
squadra da cui arriva.

## Domande aperte

1. **Quanto tempo a settimana?** La roadmap ipotizza 5-6 ore.
2. **Ruolo atteso:** tre classi (titolare, rotazione, riserva) bastano, o serve una stima continua dei minuti attesi?
3. **Prestiti:** la regola provvisoria esclude molti affari tipici della Serie A. Da ricontrollare quando ci sono i numeri.
