<!--
******************************************************
* Progetto:    Gestione Associazione
* Autore:      Bartolomeo Santoro aka IZ0BEC
* Email:       info@iz0bec.info
* Descrizione: Analisi dei tre magazzini: patrimonio (beni durevoli e cimeli), attrezzature (DPI e
*              dotazioni operative) e scorte (materiale di consumo), con i luoghi e i movimenti
* Licenza:     CC0 1.0 Universal (pubblico dominio)
* SPDX-License-Identifier: CC0-1.0
******************************************************
-->

# Magazzini: patrimonio, attrezzature, scorte

*Analisi del 14/12/2026, dopo la 1.18.x (DPI individuali, collettivi e monouso nei servizi).
Tutte le domande sono state decise il 14/12/2026: il riepilogo è in fondo.*

## Il problema

Oggi tutto ciò che l'associazione possiede passa dal **Patrimonio**: un bene ha numero di inventario,
categoria, quantità, valore, ubicazione (testo libero), prestiti e uscite. Con la 1.17 e la 1.18 i
DPI sono diventati beni con una scheda in più (scadenze, verifiche, consegne, servizi) e i
**monouso** (guanti, mascherine) sono beni che si consumano.

Funziona, ma mescola tre cose che si gestiscono in modo diverso:

- un **medagliere** o un computer si inventaria, si valuta, si presta, esce dal patrimonio una volta;
- un **casco** o una **radio** si affida a qualcuno, scade, va verificato, torna indietro;
- un **paio di guanti** o una **risma di carta** non si inventaria: si compra, si conta, si consuma.

In particolare i monouso oggi ricevono un **numero di inventario**: il materiale di consumo è un
costo, non un bene da libro inventario. Con molti articoli il libro inventario si riempirebbe di righe
che non c'entrano.

## La proposta: tre magazzini per modo di gestione

La distinzione è sul **modo di gestire** le cose, non su dove stanno.

| | **Patrimonio** | **Attrezzature** | **Scorte** |
|---|---|---|---|
| Cosa | beni durevoli e **cimeli**: mobili, computer, bandiere, medaglieri, documenti storici | **DPI** individuali e collettivi, radio, DAE, tende, generatori, zaini | **materiale di consumo**: monouso, primo soccorso, cancelleria, gadget, materiale per le cerimonie |
| Unità | il bene (con quantità per i lotti omogenei) | il pezzo o il lotto | l'**articolo**, a quantità |
| Identificazione | numero di **inventario** (sequenza `inventario`) | numero di inventario e, se serve, serie o lotto | codice articolo, **senza** numero di inventario |
| Valore | valore e valutazioni, totale nel libro inventario | come il patrimonio | costo degli acquisti (facoltativo, vedi domande) |
| Ciclo di vita | entra, si presta, esce (dismissione, donazione, furto, smarrimento) | si affida (persona o servizio), si verifica, scade, si ripara, esce | si **carica** (acquisto, donazione), si **scarica** (consumo, servizio, distribuzione), si conta |
| Controlli | prestiti in corso, tutela dei cimeli | scadenze, verifiche, chi ha cosa, blocco dei non idonei | **giacenza**, scorta minima, lotti in scadenza |
| Stampe | libro inventario, scheda pubblica (QR), passaggio di consegne | ricevute, registro delle verifiche, resoconto del servizio | situazione delle giacenze, movimenti, conta periodica |

### Attrezzature: c'è già quasi tutto

È il lavoro della 1.17 e della 1.18. Resta da:

- chiamare la sezione **«Attrezzature e DPI»**: la scheda vale anche per ciò che non è un DPI (radio,
  tende), con scadenza e verifiche **facoltative** e la categoria I/II/III solo per i DPI;
- tenere i dispositivi nell'**inventario** (sono beni durevoli con valore) ma elencarli, filtrarli e
  stamparli a parte;
- lasciare ai **monouso** la sola parte «servizi»: passano alle **scorte** (vedi la migrazione).

### Scorte: modulo nuovo

- **Articolo**: nome, unità (pezzi, paia, confezioni, litri), categoria (monouso, primo soccorso,
  cancelleria, gadget, cerimonie…), **scorta minima**, se ha **lotti con scadenza** (farmaci,
  disinfettanti), se serve un **addestramento** (raro), note.
- **Movimenti** (mai cancellati, solo stornati):
  - **carico**: acquisto (fornitore, documento, costo), donazione, rettifica in più;
  - **scarico**: consumo in un **servizio** (come oggi i monouso), uso in un **evento**, distribuzione
    a una persona, scarto per **scadenza** o danno, rettifica in meno;
  - **trasferimento** fra luoghi.
- **Giacenza** per articolo, luogo e lotto: calcolata dai movimenti, mai scritta a mano.
- **Conta periodica** (inventario fisico delle scorte): si contano gli articoli, il gestionale propone
  le rettifiche con il motivo e chi le ha fatte.
- **Avvisi**: sotto scorta minima («da riordinare»), lotti in scadenza; nel calendario e, se si
  vuole, nel riepilogo notturno a chi gestisce le scorte.

### Patrimonio e cimeli

Il Patrimonio resta com'è per i beni durevoli. I **cimeli** sono già in analisi
([qualifiche-dpi-cimeli-raccolte.md](qualifiche-dpi-cimeli-raccolte.md), C1-C5): una scheda in più
nel Patrimonio, con tutela, armi storiche, esposizioni e prestiti. Qui non cambia nulla: i cimeli
restano **beni del patrimonio**, mai attrezzature o scorte.

## I luoghi: una dimensione a parte

Sede, deposito, armadio, **mezzo**, **zaino** di una squadra: valgono per tutti e tre i magazzini.

- **Luogo**: elenco gestito (nome, tipo: sede, deposito, mezzo, zaino, altro; sezione), su **un solo
  livello** (deciso: niente scaffali), al posto dell'ubicazione a testo libero (che resta come nota).
- **Patrimonio e attrezzature**: un bene sta in un luogo; lo spostamento si registra (chi, quando,
  da dove a dove). Un bene affidato a una persona o a un servizio resta «nel» suo luogo abituale.
- **Scorte**: la giacenza è per luogo; il **trasferimento** scarica un luogo e carica l'altro (es.
  dal deposito allo zaino di primo soccorso).
- **Sezioni** (deciso): **ogni sezione ha il suo magazzino**. Luoghi, articoli in giacenza e
  movimenti appartengono a una sezione, come i soci; con `sezioni.filtra()` ogni sezione vede i
  propri, e la federazione (o «tutta la struttura») vede tutto. Anche il **catalogo degli articoli** è
  della sezione (deciso: libero per ogni sezione). Il
  materiale che passa da una sezione all'altra è uno **scarico «ceduto a»** nella prima e un **carico
  «ricevuto da»** nella seconda, nello stesso passaggio, mai un trasferimento interno.
- **Scheda pubblica**: mai il luogo (come oggi per l'ubicazione).

## Integrazioni

- **Servizi** (Volontariato): i dispositivi richiesti restano tre tipi; i **monouso** diventano
  articoli di scorta richiesti «a persona», scaricati dal luogo scelto (di norma quello del servizio
  o il deposito). Il resoconto del servizio continua a elencarli.
- **Eventi**: scarico di materiale (gadget, materiale per le cerimonie) legato all'evento.
- **Tesoreria** (deciso): un **acquisto** di scorte **propone il movimento di prima nota** (uscita
  con data, importo, voce del rendiconto, fornitore e documento allegato), che chi ha i permessi
  della tesoreria conferma con `tesoreria.servizi.registra_movimento`; in alternativa si aggancia a
  un movimento già registrato (una fattura con più articoli = un movimento, più carichi). Mai il
  contrario: la prima nota non crea carichi. Se l'esercizio è chiuso o manca il permesso, il carico
  resta valido e la proposta resta «da registrare» nell'elenco del tesoriere. Una **donazione** in
  natura non è un movimento di cassa (vedi il valore delle scorte).
- **Progetti**: lo scarico può indicare il progetto (per il rendiconto del progetto).
- **Area personale**: nessuna novità all'inizio; in seguito il responsabile del servizio potrebbe
  registrare i consumi dal telefono (come oggi i monouso).
- **Passaggio di consegne**: al cambio del consiglio si stampa anche la situazione di attrezzature e
  scorte per luogo.

## Migrazione di ciò che esiste

- Beni con **uso «monouso»** → un **articolo di scorta** ciascuno, con carico iniziale pari alla
  quantità attuale (nel luogo dell'ubicazione, se riconoscibile) e i **consumi già registrati** nei
  servizi riportati come scarichi. Il bene di patrimonio esce con il motivo «passato alle scorte»
  (resta nello storico: i beni non si cancellano mai).
- **Ubicazioni** a testo libero → proposta di luoghi dai testi più usati, da confermare a mano.
- Rieseguibile e con anteprima, come l'importazione dai gestionali precedenti.

## Il delegato al magazzino (deciso)

Ogni sezione affida il magazzino a una persona: il **delegato al magazzino** (o «responsabile del
magazzino»); **in mancanza, è il tesoriere** in carica della sezione.

- È un **incarico** con data di inizio e fine, come le cariche e le deleghe di `apps/organi`
  (chi lo nomina e quando resta nello storico), non un ruolo di sistema scelto a mano ogni volta.
- Il delegato **riceve gli avvisi** (sotto scorta minima, lotti in scadenza, conta da fare,
  proposte di prima nota rifiutate) e **firma** le stampe del magazzino (conta, situazione,
  consegne fra sezioni) con il tag delle firme: `{% firme "magazzino|tesoriere" %}`, cioè il
  delegato se c'è, altrimenti il tesoriere (vacante = senza nome).
- Se ha anche un **utente** del gestionale, gli si assegna il ruolo **Magazziniere** (nuovo): scorte,
  luoghi e movimenti della sua sezione, consultazione del patrimonio, nessun accesso alla tesoreria.
  Se non ha un utente, il delegato resta solo il nome sulle stampe e il destinatario degli avvisi
  (per email), e i movimenti li registra la segreteria.

| Permesso | Chi |
|---|---|
| consulta le scorte e le giacenze | chi consulta il patrimonio; Magazziniere |
| registra carichi, scarichi, trasferimenti e conte | chi gestisce il patrimonio; **Magazziniere**; Tesoriere |
| registra i consumi di un servizio | chi gestisce il volontariato e il responsabile del servizio (area personale) |
| gestisce articoli e luoghi | chi gestisce il patrimonio; Magazziniere |
| registra in prima nota la proposta di un acquisto | chi ha i permessi della tesoreria (non il Magazziniere) |

## Fasi proposte

1. **Luoghi** (M1): elenco dei luoghi, beni e attrezzature in un luogo, spostamenti; ubicazione libera
   che resta come nota.
2. **Scorte** (M2): articoli, carichi e scarichi, giacenze per luogo, scorta minima, lotti con
   scadenza, conta periodica, stampe.
3. **Monouso nelle scorte** (M3): migrazione dei beni monouso e consumi dei servizi scaricati dalle
   scorte.
4. **Attrezzature e DPI** (M4): sezione rinominata, scheda per i non-DPI, elenchi e stampe a parte.
5. **Integrazioni** (M5): proposta di prima nota per gli acquisti, scarichi per eventi e progetti,
   situazione nel passaggio di consegne.
6. **Cimeli** (C1-C5): restano un lavoro a sé, già analizzato.

## Il valore delle scorte (analisi)

*Domanda: oltre alle quantità, il gestionale deve sapere quanto **vale** il magazzino?*

### Cosa chiede la contabilità

- **Rendiconto per cassa** (Mod. D o E, art. 13 c. 2 e 2-bis CTS): è quello che il gestionale
  produce e che usano le sezioni. Registra **entrate e uscite di denaro**: l'acquisto dei guanti è
  un'uscita il giorno in cui si paga, e non importa se poi restano in deposito. **Le rimanenze non ci
  sono**: per il rendiconto il valore del magazzino non serve.
- **Bilancio per competenza** (stato patrimoniale, rendiconto gestionale e relazione di missione,
  art. 13 c. 1 CTS, principio OIC 35): obbligatorio sopra la soglia di entrate dell'art. 13 (**cifra
  vigente da verificare**), o scelto volontariamente. Qui le **rimanenze** di fine esercizio sono una
  voce dell'attivo, valutate al minore fra costo e valore di realizzo (art. 2426 c.c., richiamato
  dall'OIC 35), con il costo calcolato per costo specifico, **costo medio ponderato** o FIFO. Il
  gestionale **non fa** il bilancio per competenza: se un'associazione lo adotta, lo prepara il
  commercialista, a cui serve il **prospetto delle rimanenze al 31/12**.
- **Fisco**: un ETS non commerciale non ha obbligo di inventario di magazzino ai fini fiscali. Con
  attività **diverse o commerciali** (es. vendita di gadget o pubblicazioni) in regime forfetario o
  ordinario le regole cambiano: **da verificare** caso per caso con il consulente, il gestionale si
  limita a fornire i dati.
- **Beni ricevuti in donazione**: non passano dalla cassa. Nel bilancio per competenza vanno al
  **valore normale** (OIC 35); nel rendiconto per cassa possono comparire solo fra i **costi e
  proventi figurativi** in calce al Mod. D, se l'associazione li indica (**da verificare** sul DM
  5/3/2020). Servono anche alle **raccolte fondi** (R2: beni in natura raccolti) e alla ricevuta per
  il donatore (R5).

### A cosa serve comunque un valore

Anche senza obblighi, sapere quanto vale e quanto costa il materiale aiuta:

1. **Costo di un servizio o di un progetto**: quanto materiale di consumo ha usato il presidio del
   concerto, quanto è costato il progetto (rendiconto dei progetti finanziati, che spesso chiedono i
   materiali impiegati).
2. **5x1000 e contributi**: il rendiconto del 5x1000 chiede come sono stati spesi i fondi; sapere che
   «i guanti comprati con il 5x1000» sono stati consumati nei servizi rafforza la rendicontazione.
3. **Sprechi**: il valore del materiale **scaduto o danneggiato** buttato in un anno.
4. **Passaggio di consegne e assicurazione**: quanto vale ciò che c'è in deposito al cambio del
   consiglio, o dopo un furto.
5. **Budget**: quanto si spende all'anno per articolo, per programmare gli acquisti.

### Come si calcola (proposta)

- **Costo d'acquisto sui carichi**: arriva gratis con la decisione n. 2, perché l'acquisto ha già
  importo e documento per la prima nota. Per un ETS non commerciale l'IVA non si detrae, quindi il
  costo è **IVA compresa**.
- **Costo medio ponderato** per articolo e per sezione, ricalcolato a ogni carico: semplice da
  capire, ammesso per le rimanenze, non richiede di seguire i singoli lotti di prezzo. I **lotti con
  scadenza** restano per le quantità (si consuma prima quello che scade prima), non per il prezzo.
- **Scarichi valorizzati** al costo medio del momento: ogni consumo in un servizio, evento o
  progetto porta con sé il suo costo.
- **Donazioni**: valore **facoltativo** al carico (stimato o dichiarato dal donatore, con la fonte),
  zero se non indicato; tenute separate dagli acquisti nelle stampe.
- **Conta e rettifiche**: le differenze di conta sono valorizzate e finiscono nel prospetto degli
  scarti.

### Cosa non fare

- **Nessuna scrittura automatica** in tesoreria per consumi, rimanenze o donazioni: il rendiconto per
  cassa non le vuole, e il gestionale non tiene una contabilità per competenza.
- **Nessun valore** sulle schede pubbliche, come già per il patrimonio.
- Il valore non deve diventare un **obbligo**: chi non lo inserisce gestisce il magazzino solo a
  quantità, e le stampe mostrano «valore non disponibile» invece di zero.

### Raccomandazione

**Valore facoltativo, a costo medio ponderato**, ricavato dagli acquisti (che con la prima nota
hanno già l'importo), con:

- il costo dei **consumi per servizio, evento e progetto**;
- il **prospetto delle rimanenze al 31/12** per sezione (per il commercialista, per chi redige il
  bilancio per competenza o per il passaggio di consegne);
- il prospetto degli **scarti** (scaduto, danneggiato, smarrito, differenze di conta).

Da fare nella fase **M2** solo per la parte quantità + costo d'acquisto (già necessaria per la prima
nota); i prospetti valorizzati nella fase **M5**.

## Decisioni (14/12/2026)

1. **Magazzino per sezione**: ogni sezione ha i propri luoghi, articoli, giacenze e movimenti; fra
   sezioni si cede e si riceve (scarico «ceduto a» + carico «ricevuto da»).
2. **Acquisti → prima nota**: l'acquisto propone il movimento, che il tesoriere conferma; mai il
   contrario.
3. **Delegato al magazzino**, in mancanza il **tesoriere** (avvisi e firme); ruolo utente
   «Magazziniere» senza tesoreria.
4. **Valore** facoltativo a **costo medio ponderato** per articolo e sezione, IVA compresa, dagli
   acquisti; nessuna scrittura automatica in tesoreria; prospetti di rimanenze, costi e scarti.
5. **Luoghi** su un solo livello (sede, deposito, mezzo, zaino, altro): **niente scaffali** né luoghi
   annidati.
6. **Lotti con scadenza** gestiti (farmaci, disinfettanti: il gestionale è generico), facoltativi per
   articolo; si consuma prima il lotto che scade prima.
7. **Distribuzione alle persone** fuori dai servizi: scarico **a nome della persona** (soggetto
   dell'anagrafica) con il **motivo**; si ritrova nella scheda della persona.
8. **Catalogo degli articoli libero per ogni sezione** (niente catalogo comune della federazione).
9. **Nomi nel menu**: «Patrimonio», «Attrezzature e DPI», «Scorte».
