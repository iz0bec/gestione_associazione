<!--
******************************************************
* Progetto:    Gestione Associazione
* Autore:      Bartolomeo Santoro aka IZ0BEC
* Email:       info@iz0bec.info
* Descrizione: Configurazione iniziale guidata e riepilogo delle informazioni da preparare
* Licenza:     CC0 1.0 Universal (pubblico dominio)
* SPDX-License-Identifier: CC0-1.0
******************************************************
-->

# Configurazione iniziale

Al primo accesso l'amministratore viene accompagnato dalla **configurazione guidata**. Sono otto
passi; ognuno salva subito i dati, quindi si può interrompere e riprendere. Ogni passo si può
anche **saltare** e completare dopo. La configurazione si può rifare quando serve da
**Sistema → Configurazione guidata**: i dati già inseriti compaiono già compilati.

Prima di iniziare conviene raccogliere le informazioni elencate qui sotto. Bastano 15 minuti
se si ha tutto a portata di mano.

## Cosa preparare

### 1. Dati dell'ente

| Dato | Obbligatorio | Dove si trova | Dove si usa |
|---|---|---|---|
| Denominazione completa | sì | statuto, atto costitutivo | intestazione di documenti, ricevute, email |
| Denominazione breve | no | es. «ANCR Avigliano» | menu, titolo delle pagine |
| Codice fiscale | consigliato | certificato di attribuzione dell'Agenzia delle Entrate | ricevute delle quote, rendiconto |
| Partita IVA | solo se ne ha una | | intestazioni |
| Iscrizione al RUNTS | se iscritta | numero di repertorio | intestazioni, rendiconto |
| Indirizzo della sede, CAP, comune, provincia | consigliato | | intestazioni, lettere |
| Telefono, email, PEC | consigliati | | intestazioni, pagine pubbliche, risposte alle email |
| Sito web | no | | pagine pubbliche |
| Federazione provinciale | se c'è | es. «Potenza Matera» | modulo di adesione (Allegato A) |

Dopo la configurazione, in *Sistema → Organizzazione*, si completano i testi del **modulo di
richiesta di adesione** e l'**informativa privacy** (vedi
[Organizzazione](sistema.md#modulo-di-richiesta-di-adesione-allegato-a)). Conviene tenere a portata
di mano un Allegato A in Word o PDF da cui copiarli.

### 2. Logo e colori

| Dato | Note |
|---|---|
| Logo | file PNG o JPEG, meglio **quadrato** e con **sfondo trasparente**, almeno 512×512 pixel. Viene ridotto e ripulito dai dati nascosti. Non si accettano SVG. |
| Colore principale | codice del colore istituzionale (es. `#1d4e89`). Si sceglie anche dalla tavolozza. Il colore del testo sui pulsanti, bianco o scuro, viene scelto in automatico per restare leggibile. |
| Menu laterale | scuro, chiaro o nel colore principale |

Logo e colore compaiono nel menu e nella pagina di accesso, nelle pagine pubbliche (domanda di
iscrizione, schede dei cimeli), come icona del browser e nell'intestazione di tutti i PDF.

### 3. Sezioni

Si sceglie com'è organizzata l'associazione:

- **Un'unica associazione** (o una sola sezione). Servono il **codice** della sezione nel registro
  nazionale (es. `085`) e il suo **nome**. Con una sola sezione la scelta della sezione non compare
  mai nei moduli.
- **Una federazione con più sezioni**. Serve l'elenco delle sezioni, una per riga, nella forma
  `codice; nome; comune; provincia`. Comune e provincia sono facoltativi. Esempio:

  ```
  085; Sezione di Avigliano; Avigliano; PZ
  086; Sezione di Potenza; Potenza; PZ
  ```

  Le sezioni si possono aggiungere anche dopo (**Sistema → Sezioni**). Si possono anche creare in
  automatico con l'[importazione dei soci](soci.md#importare-dal-registro-nazionale).

In una federazione soci e tessere fisiche appartengono a una sezione. A ogni utente si possono
assegnare una o più sezioni: vedrà e gestirà solo quelle. Protocollo, organi, tesoreria e
patrimonio restano unici dell'ente che usa l'applicazione.

### 4. Moduli

Anagrafica, soci e tesseramento, protocollo, organi sociali, comunicazioni, tesoreria e calendario
ci sono sempre. Gli altri moduli sono **facoltativi** e, se l'ente non li usa, si possono spegnere:

| Modulo | A cosa serve |
|---|---|
| Rinnovo degli organi | procedura elettorale: liste, votanti, esiti, nomine, commissariamento |
| Modelli di stampa | lettere, attestati e moduli con segnaposto, firme e timbri |
| Eventi e adesioni | cerimonie, gite e iniziative con le adesioni |
| Patrimonio | inventario dei beni, prestiti, schede pubbliche con QR |
| Progetti e bandi | idee, bandi con raccolta automatica, progetti e rendiconti |
| Volontari e servizi | registro dei volontari, servizi e turni, ore e attestati |
| Presenze | entrate e uscite con badge e lettori |
| Bacheca | avvisi interni agli operatori con conferma di lettura |
| Chat interna | discussioni fra gli operatori |
| Scorte | magazzino del materiale di consumo: luoghi, lotti, carichi e scarichi, acquisti, conte (**spento di base**) |

**Di base sono tutti accesi**, come nelle installazioni esistenti, tranne i moduli più recenti
(Scorte). I moduli si accendono e si spengono anche in seguito, in *Sistema → Organizzazione →
Moduli facoltativi*. Un modulo spento sparisce per
tutti, amministratore compreso: menu, pagine, riquadri del cruscotto, ricerca; i suoi lavori
automatici (raccolta dei bandi, chiusura delle presenze, promemoria) non girano. **I dati non si
cancellano**: riaccendendolo si ritrova tutto com'era.

Nello stesso passo si scelgono i **servizi al pubblico**: domanda di iscrizione online, area
personale dei soci, pagina pubblica dell'ente (si cambiano anche in *Sistema → Organizzazione*).

### 5. Cariche e firme

Ricevute, convocazioni, attestati e lettere portano in calce le firme di chi ricopre le cariche
**alla data del documento**. Qui si indicano, per il consiglio direttivo dell'ente:

| Dato | Note |
|---|---|
| Presidente, vicepresidente, segretario, tesoriere | cognome, nome e data di inizio; vuoto se la carica non c'è. Una persona già in anagrafica con lo stesso nome viene riutilizzata |
| Rappresentante legale | **il presidente** (caso più comune, nessun dato in più), **una persona diversa** (cognome, nome, data, qualifica sopra la firma) oppure, se l'ente è un'**articolazione territoriale** di un'associazione nazionale, il **rappresentante legale nazionale** con denominazione, codice fiscale e sede dell'associazione nazionale (vedi [Articolazione territoriale](organi.md#articolazione-territoriale-di-unassociazione-nazionale)) |
| Qualifica del presidente | come compare sopra la firma, es. «Il Presidente della Federazione»; vuoto = «Il Presidente» |

Il rappresentante legale firma gli **atti del titolare del trattamento** (privacy): riepiloghi
dei dati personali, informative, nomine. Se è una persona diversa dal presidente, in una
federazione si può indicare che vale **per tutte le sezioni** che non ne hanno uno proprio. Se
in seguito torna a essere il presidente, la nomina della persona diversa cessa dal giorno stesso.

Se si cambia un nome già in carica, la carica precedente termina dalla data indicata. Gli altri
organi (assemblea, collegio dei revisori) e le altre cariche si gestiscono in **Organi sociali**;
sostituzioni e deleghe di firma in **Organi sociali → Deleghe e sostituzioni** (vedi
[Deleghe e sostituzioni](organi.md#deleghe-e-sostituzioni)).

### 6. Tesseramento

| Dato | Esempio | Note |
|---|---|---|
| Anno del tesseramento | 2026 | di solito l'anno in corso |
| Costo d'acquisto per tessera | 3,50 € | quanto si paga alla **sede centrale** per ogni tessera fisica |
| Quota annuale per ogni tipologia di socio | Ordinario 25 €, Sostenitore 50 €, Onorario 0 € | prezzo di distribuzione: quanto paga il **socio**; 0 = esente |
| L'associazione rilascia tessere proprie | no | **sì** se le tessere dell'associazione sono le sole ufficiali; **no** se le rilascia una sede centrale (la tessera digitale ricorda allora che fa fede quella ufficiale). Si cambia in *Sistema → Organizzazione* |

Le tipologie predefinite si possono rinominare o integrare da **Tesseramento → Tipologie**. Costi
e quote si rivedono ogni anno: all'apertura di un nuovo esercizio il listino viene copiato
dall'anno precedente e va confermato (vedi [Listino del tesseramento](soci.md#listino-del-tesseramento)).

### 7. Tesoreria

| Dato | Note |
|---|---|
| Primo esercizio da gestire | l'anno da cui si inizia a registrare la prima nota |
| Saldo della **cassa contanti** a inizio esercizio | contare il contante al 1° gennaio (o alla data di partenza) |
| Saldo del **conto bancario** a inizio esercizio | dall'estratto conto al 31 dicembre precedente |
| IBAN del conto | facoltativo, compare nei documenti |

Altri conti (postale, carta prepagata) si aggiungono in **Tesoreria → Conti**. Dal secondo esercizio
i saldi iniziali si riportano da soli alla chiusura.

### 8. Riepilogo

Mostra tutto ciò che è stato inserito (anche cariche, rappresentante legale e moduli spenti) e segnala cosa manca. Con **Concludi la configurazione** si
arriva al cruscotto. Il riepilogo ricorda anche le attività successive.

## Dopo la configurazione

1. **Operatori**: creare gli account di segretario, tesoriere, ecc. e assegnare i
   [ruoli](ruoli.md) e, in una federazione, le sezioni.
2. **Soci**: [importarli dal registro nazionale](soci.md#importare-dal-registro-nazionale), oppure
   iscriverli uno per uno.
3. **Tessere**: [caricare i lotti](soci.md#tessere-dalla-sede-centrale) ricevuti dalla sede
   centrale e attribuirle.
4. **Posta**: collegare le caselle email e PEC da cui protocollare (**Protocollo → Caselle**).
5. Con l'amministratore di sistema verificare i parametri del file `.env`: invio delle email
   (`EMAIL_*`) e indirizzo pubblico (`URL_PUBBLICO`) per i QR dei cimeli (vedi
   [Configurazione](../sistema/configurazione.md)).
