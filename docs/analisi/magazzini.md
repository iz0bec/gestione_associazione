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

*Analisi del 14/12/2026, dopo la 1.18.x (DPI individuali, collettivi e monouso nei servizi). Da
discutere prima di scrivere codice: le **domande aperte** sono in fondo.*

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

- **Luogo**: elenco gestito (nome, tipo: sede, deposito, mezzo, zaino, altro; sezione; luogo padre,
  es. «armadio 2» dentro «sede»), al posto dell'ubicazione a testo libero (che resta come nota).
- **Patrimonio e attrezzature**: un bene sta in un luogo; lo spostamento si registra (chi, quando,
  da dove a dove). Un bene affidato a una persona o a un servizio resta «nel» suo luogo abituale.
- **Scorte**: la giacenza è per luogo; il **trasferimento** scarica un luogo e carica l'altro (es.
  dal deposito allo zaino di primo soccorso).
- **Sezioni**: i luoghi appartengono a una sezione, come i soci; con `sezioni.filtra()` ogni sezione
  vede i propri.
- **Scheda pubblica**: mai il luogo (come oggi per l'ubicazione).

## Integrazioni

- **Servizi** (Volontariato): i dispositivi richiesti restano tre tipi; i **monouso** diventano
  articoli di scorta richiesti «a persona», scaricati dal luogo scelto (di norma quello del servizio
  o il deposito). Il resoconto del servizio continua a elencarli.
- **Eventi**: scarico di materiale (gadget, materiale per le cerimonie) legato all'evento.
- **Tesoreria**: un **acquisto** di scorte può proporre il movimento di prima nota (uscita, con il
  documento) o agganciarsi a uno già registrato: mai in automatico senza conferma, e mai il
  contrario (la prima nota non crea carichi). Una **donazione** in natura può proporre la nota per la
  raccolta fondi (R2) o per il rendiconto.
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

## Permessi e ruoli (proposta)

| Permesso | Chi |
|---|---|
| consulta le scorte e le giacenze | chi consulta il patrimonio |
| registra carichi, scarichi, trasferimenti e conte | chi gestisce il patrimonio; il **magazziniere** (ruolo nuovo, facoltativo) |
| registra i consumi di un servizio | chi gestisce il volontariato e il responsabile del servizio (area personale) |
| gestisce articoli e luoghi | chi gestisce il patrimonio |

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

## Domande aperte

1. **Valore delle scorte**: basta sapere *quante* cose ci sono (più semplice), o serve anche il
   **valore** del magazzino (costo medio degli acquisti), ad esempio per un rendiconto per competenza
   con le rimanenze? Il rendiconto per cassa (Mod. D) non le prevede. **Da verificare** con chi segue
   la contabilità.
2. **Acquisti e Tesoreria**: l'acquisto di scorte deve proporre il movimento di prima nota, o le due
   cose restano separate?
3. **Luoghi**: bastano sede, deposito, mezzi e zaini, o servono anche armadi e scaffali (luoghi
   dentro luoghi)?
4. **Magazziniere**: serve un ruolo a sé, o le scorte le gestisce chi gestisce il patrimonio?
5. **Lotti con scadenza**: ci sono farmaci o disinfettanti da seguire per lotto (primo soccorso), o
   basta una scadenza per articolo?
6. **Sezioni**: ogni sezione ha i propri luoghi e le proprie scorte, o il magazzino è della
   federazione e le sezioni chiedono il materiale?
7. **Distribuzione alle persone fuori dai servizi** (es. gadget ai soci, materiale ai volontari):
   va registrata a nome della persona o basta lo scarico con il motivo?
8. **Nomi**: «Patrimonio», «Attrezzature e DPI», «Scorte» vanno bene nel menu?
