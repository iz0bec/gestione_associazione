<!--
******************************************************
* Progetto:    Gestione Associazione
* Autore:      Bartolomeo Santoro aka IZ0BEC
* Email:       info@iz0bec.info
* Descrizione: Manuale del volontariato: registro dei volontari, copertura assicurativa,
*              servizi e turni, ore, riepiloghi e attestati, area personale
* Licenza:     CC0 1.0 Universal (pubblico dominio)
* SPDX-License-Identifier: CC0-1.0
******************************************************
-->

# Volontariato

**Soci → Volontariato** raccoglie il **tempo** che soci e amici dell'associazione dedicano alle sue
attività: chi presta servizio, quando, per quante ore, se è assicurato. Le schede in alto sono
**Registro**, **Servizi e turni**, **Ore** e **Riepilogo**.

## Soci e volontari non sono la stessa cosa

- **Socio** è chi fa parte dell'associazione (libro soci, tessera, quota, voto).
- **Volontario** è chi presta attività in modo personale, spontaneo e gratuito per l'ente
  (art. 17 del Codice del Terzo settore, D.Lgs. 117/2017).

Spesso coincidono, ma non sempre: molti soci versano solo la quota, e un familiare o uno studente
può fare volontariato senza essere socio. Per questo il **registro dei volontari** è distinto dal
libro soci, ed entrambi partono dalla stessa **anagrafica**: un socio volontario ha i dati una volta
sola, la sua scheda mostra «socio n. …».

## Registro dei volontari

Nel registro vanno i volontari **non occasionali**. Ogni iscrizione ha un **numero d'ordine** che non
si riusa, la data di iscrizione e, quando smette, la data di **cessazione** (la riga resta). Chi
rientra dopo una cessazione ha una nuova iscrizione con un nuovo numero: il registro conserva la storia.

Si iscrive in tre modi:

- **Nuovo volontario**: una persona dell'anagrafica, socio o no, con gli ambiti in cui opera e,
  per chi non è socio, la sua copertura assicurativa.
- **Iscrivi soci**: più soci insieme. Si scelgono «i soci attivi con la tessera dell'anno» o «tutti i
  soci attivi» (e la sezione), si vede l'elenco con le spunte, si toglie chi non presta servizio e si
  conferma. Chi è già nel registro non compare. Anche dalla **scheda del socio**: pulsante
  **Iscrivi come volontario** (o «Volontario n. …» se lo è già).
- **In automatico**, se scelto nelle impostazioni:
  - *al primo servizio o alle prime ore registrate*: un socio che presta servizio entra nel registro
    da solo, con la data di quel giorno;
  - *al rilascio della tessera dell'anno*: ogni socio tesserato entra nel registro (e vale anche la
    regola del primo servizio).

  L'iscrizione automatica vale **solo per i soci**: chi non è socio si iscrive sempre a mano. Le ore di
  chi non è nel registro sono segnate come **occasionali**.

**Registro in PDF** stampa il registro con numero d'ordine, generalità, codice fiscale, residenza,
date di iscrizione e cessazione, su pagine numerate: è la copia da vidimare o conservare secondo le
regole del DM 6 ottobre 2021 (verificare con il proprio consulente la modalità adottata dall'ente).

## Copertura assicurativa

Ogni volontario deve essere assicurato (art. 18). Il gestionale lo verifica da solo:

- con l'impostazione **«I soci con la tessera dell'anno sono assicurati»** (per esempio ANCR, dove la
  polizza nazionale copre i soci tesserati), un socio è coperto se ha la **tessera dell'anno**;
- chi non è socio, o è coperto da una polizza diversa, ha la sua **copertura propria** sulla scheda
  (compagnia, numero, scadenza);
- altrimenti risulta **non coperto**: lo segnalano il registro (in rosso, con il conteggio in alto),
  l'iscrizione a un servizio e la registrazione delle ore. Il caso tipico è il socio senza la tessera
  dell'anno in corso.

Conviene verificare con la polizza che la copertura dei soci comprenda davvero l'attività di
volontariato (infortuni, malattia, responsabilità civile verso terzi).

## Servizi e turni

Un **servizio** è un'attività in calendario per cui servono volontari: «Presidio al monumento, 4
novembre, 9-13, servono 3 persone». Ha ambito, luogo, posti, descrizione e, se serve, l'evento
dell'associazione a cui si collega. Compare anche nel **Calendario**.

- Si **aggiungono** gli iscritti dalla pagina del servizio (si propongono i volontari del registro e i
  soci attivi); accanto a ciascuno la copertura assicurativa.
- Dopo lo svolgimento il servizio passa in **Da chiudere**: si **confermano le presenze** spuntando chi
  c'era e le ore di ciascuno (proposte dalle timbrature o dalla durata del servizio, più le **ore di
  viaggio**). Gli iscritti non spuntati risultano assenti. Le ore si registrano e il servizio si chiude.
  Finché non si confermano, le ore non contano: il giorno dopo la fine chi gestisce il volontariato
  riceve per email il **promemoria dei servizi da chiudere** (uno per servizio).
- **Eventi esterni su invito**: nel servizio si sceglie l'**invito protocollato** (la lettera ricevuta
  in entrata) e si indicano le **ore di viaggio** a persona (andata e ritorno), che si aggiungono alle
  ore proposte. Invito e viaggio compaiono nella pagina del servizio e nel **Registro dei servizi**.
  Sul posto i partecipanti segnano la presenza dal telefono o con il QR (vedi
  [Presenze](presenze.md#eventi-esterni-e-presenza-dal-telefono)).
- Un servizio non ancora svolto si modifica o si **annulla**.
- **Foglio firme**: dalla pagina del servizio, il PDF con gli iscritti e le caselle per entrata, uscita
  e firma, da stampare per il giorno del servizio.

Ogni partecipazione ricorda **chi ha iscritto** il volontario (segreteria, area personale, presenze) e,
alla chiusura, **chi ha confermato le presenze** e quando, e la **copertura assicurativa** in quel momento
(per i soci la tessera dell'anno): sono i dati del **Registro dei servizi** in
[Registri e libri](registri.md), con chi era senza copertura evidenziato. Per i servizi chiusi prima di
questa funzione la conferma e la copertura sono ricostruite e indicate come tali.

## Modelli di servizio

Per i servizi che si ripetono (il presidio del sabato, l'assistenza alle gare…) si prepara un
**modello** in *Servizi e turni → Modelli*: titolo, ambito, luogo, descrizione, ora di inizio,
durata, volontari richiesti, ore di viaggio, iscrizioni dall'area personale, responsabile abituale,
**qualifiche** e **DPI richiesti**, se serve un **responsabile** e le **note di servizio** standard
(es. canale radio, abbigliamento, regole di comportamento) che finiscono nell'ordine di servizio.

- **Nuovo servizio** propone in alto i modelli: se ne sceglie uno, il modulo è già compilato e basta
  controllare giorno e orari. Dalla tabella dei modelli il pulsante **+** fa lo stesso.
- **Duplica** (dalla pagina di un servizio) propone gli stessi dati nel prossimo giorno uguale della
  settimana (es. il sabato successivo).
- **Crea modello** (dalla pagina di un servizio fatto senza modello) salva i suoi dati come modello.

Nel singolo servizio si può cambiare tutto; se qualifiche e DPI restano vuoti si prendono dal modello.

## Ordine di servizio

Prima del servizio, l'**ordine di servizio** riassume in un PDF **dove, quando, chi e con cosa**:
servizio, orari, luogo, responsabile con il cellulare, compiti e punto d'incontro, partecipanti (con
lo spazio per la firma di presa visione), qualifiche richieste, **dotazioni** (DPI individuali e
monouso, attrezzatura del servizio affidata al responsabile e, con il modulo [Scorte](scorte.md)
acceso, il materiale di consumo già scaricato per il servizio) e le **note di servizio**.

Le **note di servizio** si scrivono nel servizio (campo «Note di servizio») da chi lo predispone:
partono da quelle del modello e si possono cambiare per la singola occasione.

Nella scheda **DPI e resoconto** del servizio (e nell'area personale del responsabile):

- **Anteprima** mostra il PDF prima di emetterlo;
- **Emetti** dà il **numero** (progressivo dell'anno del servizio, es. `3/2027`): se si cambia il
  servizio e si preme **Aggiorna**, il numero resta lo stesso e cambia la data di emissione;
- **Invia ai partecipanti** emette l'ordine e lo manda per email, in allegato, agli iscritti e al
  responsabile (comunicazione istituzionale).

L'ordine è **facoltativo** e **non blocca nulla**: il servizio, le iscrizioni, i DPI e le presenze
funzionano anche senza. Se l'invio non parte (nessun iscritto, nessuno con l'email, posta spenta)
l'ordine resta comunque emesso e si stampa; chi non ha l'email viene segnalato per consegnargli la
copia su carta.

Lo emettono e lo inviano la segreteria (chi gestisce il volontariato) e il **responsabile del
servizio**, dalla sua area personale; tutti quelli che consultano il volontariato lo scaricano. Si
emette solo per un servizio ancora da svolgere.

## DPI nei servizi e resoconto

Con il modulo [Scorte](scorte.md) acceso, servizi e modelli indicano anche il **materiale di
consumo** (guanti, garze, disinfettante), a persona o per il servizio, e nella stessa scheda si
**registrano i consumi**, che si scaricano dalle scorte: vedi [Nei servizi dei
volontari](scorte.md#nei-servizi-dei-volontari).

Nel servizio (o nel modello) i **dispositivi richiesti** sono di tre tipi: gli **individuali** vanno a
ogni partecipante, i **monouso** a ogni partecipante nella quantità indicata («Quantità a persona»,
es. 2 paia di guanti), i **collettivi** al servizio nella quantità indicata (es. 8 coni). La scheda
**DPI e resoconto** della pagina del servizio mostra i dispositivi richiesti con i pezzi liberi e
quelli bloccati, e permette di:

- **Distribuire a tutti i partecipanti** i dispositivi richiesti: gli individuali e i monouso a ogni
  persona (saltando chi ha già il dispositivo, anche in dotazione personale), i collettivi al
  **responsabile**. Si può anche dare un dispositivo a una persona scelta, con la quantità: per
  l'attrezzatura, chi ne risponde (es. chi guida il mezzo). Chi non ha l'addestramento richiesto
  viene segnalato. I monouso si consumano subito e non si ritirano.
- A fine servizio **registrare le restituzioni**, pezzo per pezzo, con l'esito: **efficiente**,
  **danneggiato** (il DPI resta bloccato finché una verifica «Idoneo» non lo rimette in uso) o
  **smarrito** (il pezzo esce dalla quantità; se era l'unico, il DPI resta bloccato finché la
  segreteria non decide). Per danneggiato e smarrito si descrive cosa è successo. Per
  l'**attrezzatura** si indica quanti pezzi hanno l'esito scelto (es. 9 coni efficienti, poi 1
  smarrito): gli altri restano da ritirare.
- Scrivere il **resoconto**: andamento del servizio e problemi o incidenti (infortuni, danni,
  reclami). **Resoconto PDF** stampa presenze, DPI con gli esiti, resoconto e firme del responsabile
  e del presidente.

Il **responsabile del servizio** (scelto nel servizio fra volontari e soci) fa tutto questo **dalla sua
area personale**, dal telefono: vede «Sei responsabile» per i servizi dagli ultimi 7 giorni ai prossimi
30 (e finché ci sono DPI da ritirare). Chiudendo le presenze con DPI ancora fuori, il gestionale lo
segnala.

**DPI bloccati**: un DPI scaduto, con la verifica da fare, da riparare o fuori uso non si distribuisce.
Chi ha il permesso di **forzare** (di norma il presidente) può distribuirlo scrivendo la
**motivazione**: resta annotata con il suo nome nella distribuzione, nel resoconto e nel registro
attività. Il responsabile dall'area personale non può forzare.

## Ore

Con le [Presenze](presenze.md) (lettori di badge o banco della segreteria) le ore arrivano dalle
entrate e uscite registrate: nella conferma delle presenze di un servizio sono già spuntati quelli che
hanno timbrato, con le loro ore.

**Ore** registra il tempo prestato fuori dai servizi (es. «riordino dell'archivio, 3 ore»). Le ore
dei **progetti** restano nella scheda del progetto e contano anche qui, nei riepiloghi e negli
attestati, senza doppie registrazioni.

## Qualifiche

**Qualifiche** raccoglie le abilitazioni dei volontari con la loro scadenza: BLSD/DAE, primo soccorso,
antincendio, sicurezza (D.Lgs. 81/2008), HACCP, patente di servizio e quelle che si aggiungono.

- **Tipi di qualifica** (chi configura il volontariato): nome, **validità in mesi** (vuota = non
  scade), **preavviso** in giorni, ente rilasciante abituale. I tipi di partenza hanno validità
  **indicative**: le regole cambiano per Regione (ad esempio il retraining BLSD/DAE), quindi vanno
  controllate prima dell'uso. Cambiando una validità le scadenze già registrate non cambiano.
- Nella **scheda del volontario**, **Aggiungi** registra una qualifica: data di conseguimento,
  scadenza (calcolata dalla validità, si scrive a mano solo se l'attestato dice altro), ente, numero
  e file dell'**attestato** (PDF o immagine; si scarica solo dal gestionale, con il permesso).
  **Rinnovo** registra la nuova qualifica dello stesso tipo: la precedente resta nello **storico**,
  nulla si cancella. La matita corregge date, ente e attestato.
- La scheda **Qualifiche** elenca quelle **in scadenza** (dentro il preavviso) e **scadute** dei
  volontari attivi; *Tutte* mostra anche quelle valide. Per ogni persona e tipo conta l'ultima
  registrata. **PDF** e **CSV** esportano l'elenco mostrato, con i recapiti (ad esempio per
  organizzare il corso di aggiornamento). Le scadenze compaiono anche nel **calendario** (e nel
  calendario sul telefono) di chi vede il registro dei volontari.
- Nel **servizio** si scelgono le **qualifiche richieste** (es. BLSD per un'assistenza sanitaria).
  Chi si iscrive senza averle valide alla data del servizio viene **segnalato** (avviso
  all'iscrizione e badge arancione fra gli iscritti), ma l'iscrizione resta possibile.
- **Avvisi**: ogni notte chi gestisce il volontariato riceve un riepilogo delle qualifiche appena
  entrate nel preavviso o scadute. Con l'impostazione **«Avvisa i volontari delle qualifiche in
  scadenza»** (spenta di base) anche il volontario riceve un'email, che compare fra le comunicazioni.
  Ogni qualifica si avvisa una volta; se la scadenza viene corretta si avvisa di nuovo.
- **Dall'area personale** il volontario iscritto nel registro vede le sue qualifiche e carica
  l'attestato nuovo o rinnovato: resta **da esaminare** in cima alla scheda *Qualifiche*, dove la
  segreteria lo scarica e lo **approva** o lo **rifiuta con un motivo** (che il volontario vede).

## Riepilogo e attestati

**Riepilogo** mostra per l'anno: quanti volontari (soci e non soci, nel registro e occasionali), le
ore (anche quelle dei soci), e il **valore** del tempo donato se nelle impostazioni c'è il valore di
un'ora: sono i numeri che servono nella relazione di missione e nel bilancio sociale.

**Attestato** (dal riepilogo o dalla scheda) è il PDF con le ore dell'anno di una persona, firmato dal
presidente: utile per scuole, servizio civile, curriculum.

## Area personale

Con **«Iscrizione ai servizi dall'area personale»** attiva, i soci e i volontari vedono nell'area
personale i servizi in programma della propria sezione, si iscrivono con **Ci sono** (o si ritirano),
vedono le proprie ore dell'anno e scaricano l'attestato. Ogni servizio può escludere le iscrizioni
dall'area personale.

## Impostazioni

**Impostazioni** (Presidente, Segretario, Amministratore): copertura dei soci e polizza, iscrizione
automatica, area personale, avviso ai volontari delle qualifiche in scadenza, valore di un'ora,
**ambiti di attività** (uno per riga). I **tipi di qualifica** si gestiscono da *Qualifiche → Tipi di
qualifica*.
