<!--
******************************************************
* Progetto:    Gestione Associazione
* Autore:      Bartolomeo Santoro aka IZ0BEC
* Email:       info@iz0bec.info
* Descrizione: Ruoli e permessi
* Licenza:     CC0 1.0 Universal (pubblico dominio)
* SPDX-License-Identifier: CC0-1.0
******************************************************
-->

# Ruoli e permessi

Ogni utente ha uno o più **ruoli**; il ruolo decide cosa si vede e cosa si può fare.
I ruoli li assegna l'amministratore da **Sistema → Utenti e ruoli** (vedi [Utenti e ruoli](utenti.md)),
dove si sceglie anche per quali ruoli il secondo fattore è obbligatorio.

| Ruolo | Anagrafica | Esporta anagrafica (CSV, rubrica) | Importa da rubrica | Dati organizzazione, aspetto, configurazione guidata | Registro attività | Utenti e ruoli, servizi di posta |
|---|---|---|---|---|---|---|
| Amministratore di sistema | consulta, inserisce, modifica, archivia | sì | sì | modifica | consulta | **gestisce** |
| Presidente | consulta, inserisce, modifica, archivia | sì | - | - | consulta | - |
| Segretario | consulta, inserisce, modifica, archivia | sì | sì | modifica | - | - |
| Addetto protocollo | consulta, inserisce, modifica, archivia | - | - | - | - | - |
| Tesoriere | consulta | - | - | - | - | - |
| Consigliere | consulta | - | - | - | - | - |
| Revisore | consulta | - | - | - | consulta | - |

### Presidente di sezione

Per chi guida una **sezione** in un'associazione con più sezioni (es. una federazione provinciale).
Va sempre assegnato insieme alla sua sezione (*Sistema → Utenti e ruoli → Sezioni*):

- **anagrafica**: consulta, inserisce, modifica, archivia;
- **soci, tesseramento e domande di iscrizione della sola propria sezione**: ammissioni, modifiche,
  cessazioni, tesseramenti, tessere fisiche, valutazione delle domande, libro soci;
- **calendario** e **stampa dei documenti** dai modelli;
- **rinnovo degli organi della propria sezione** (congresso sezionale, liste, esiti, nomine);
- **non** accede a protocollo, organi sociali, comunicazioni, tesoreria, patrimonio, né alle
  configurazioni (tipologie, listino, sezioni, utenti). Non registra incassi (vanno in prima nota).

Chi guida l'intera associazione o federazione ha il ruolo **Presidente**.

**Privacy (GDPR)**: l'esportazione di tutti i dati di una persona spetta ad Amministratore di sistema
e Segretario, l'anonimizzazione al solo Amministratore di sistema (vedi [Anagrafica](anagrafica.md)).

### Soci e tesseramento

| Ruolo | Libro soci | Tesseramento e attribuzione | Carico tessere dalla sede centrale | Incassi e annullamenti | Listino (costi e quote) | Domande | Stampe ed elenco tesserati | Tipologie | Importazione dal registro nazionale | Sezioni |
|---|---|---|---|---|---|---|---|---|---|---|
| Amministratore di sistema | consulta, iscrive, modifica, cessa | sì | sì | sì | modifica | registra, accoglie/respinge | sì | modifica | sì | modifica |
| Presidente | consulta | consulta | consulta | - | consulta | accoglie/respinge | sì | consulta | - | consulta |
| Segretario | consulta, iscrive, modifica, cessa | sì | sì | - | consulta | registra, accoglie/respinge | sì | modifica | sì | consulta |
| Tesoriere | consulta | sì | sì | **sì** | **modifica** | consulta | - | consulta | - | consulta |
| Consigliere, Revisore | consulta | consulta | consulta | - | consulta | consulta | - | consulta | - | consulta |
| Addetto protocollo | - | - | - | - | - | - | - | - | - | - |

La **campagna delle tessere con le sezioni** (richieste, ordine al nazionale, magazzino, consegne,
avvisi, importazione della consegna) è di Amministratore di sistema, Segretario e Tesoriere. I
versamenti delle sezioni sono incassi, quindi li registra chi registra gli incassi.

**Sezioni.** In una federazione a un utente si possono assegnare una o più sezioni: con qualunque
ruolo, vedrà e gestirà solo soci, tessere, carichi e domande di quelle sezioni. Gli utenti senza
sezioni assegnate, e l'amministratore tecnico, vedono tutto.

Il **trasferimento di sezione** è riservato ad Amministratore di sistema e Segretario.

Incassi e segreteria sono separati di proposito: chi iscrive i soci non registra i pagamenti.
In un'associazione piccola la stessa persona può avere entrambi i ruoli.

### Protocollo

| Ruolo | Registro | Registra, aggiunge documenti, posta, spedisce per email/PEC | Annulla | Riservati | Esporta e registri | Titolario, modelli di registrazione e caselle usate | Manuale di gestione |
|---|---|---|---|---|---|---|---|
| Amministratore di sistema | consulta | sì | sì | sì | sì | modifica (anche i modelli) | prepara e adotta |
| Presidente | consulta | - (vede la posta) | - | sì | sì | consulta titolario e modelli | consulta |
| Segretario | consulta | sì | sì | sì | sì | modifica (anche i modelli) | prepara e adotta |
| Addetto protocollo | consulta | sì | - | - | sì | consulta titolario e modelli | consulta |
| Tesoriere, Consigliere | consulta | - | - | - | - | consulta titolario e modelli | consulta |

La pagina **Segnatura e sigillo** (caricare o generare il sigillo della segnatura) è dell'Amministratore
di sistema; segnatura XML e copia con il timbro le scarica chi consulta il protocollo.

Le versioni adottate del **manuale di gestione** sono consultabili da tutti i ruoli, compresi presidente di
sezione e revisore; la bozza solo da chi accede al protocollo.
| Revisore | consulta | - | - | - | sì | consulta il titolario |

L'addetto protocolla ma non annulla: l'annullamento lo decide un responsabile (segretario).
**Fascicoli**: li consulta chiunque accede al protocollo (anche presidente, revisore e progettista);
li aprono, modificano e vi inseriscono i protocolli addetto, segretario e amministratore di sistema; li
**chiudono e riaprono** solo segretario e amministratore di sistema, che versano anche i fascicoli chiusi
nell'**archivio di deposito** e li richiamano. I fascicoli riservati li vede solo chi vede i protocolli
riservati.
Chi modifica titolario e modelli sceglie anche quali **caselle** usa il protocollo; la configurazione delle
caselle e dei servizi di invio (server, password) spetta solo all'Amministratore di sistema
(*Sistema → Servizi di posta*). L'eliminazione definitiva della posta scartata spetta a segretario e
amministratore di sistema, non all'addetto. Chi gestisce la posta (addetto, segretario, amministratore)
può scegliere per sé gli **avvisi** dei messaggi nuovi su Telegram, SMS o WhatsApp.

### Organi sociali

| Ruolo | Consulta organi, riunioni, verbali, delibere | Prepara e convoca riunioni | Presenze e verbali | Cariche, rappresentante legale, deleghe e sostituzioni, modelli di convocazione | Regole degli organi | Firme e timbri |
|---|---|---|---|---|---|---|
| Amministratore di sistema | sì | sì | sì | sì | sì | sì |
| Presidente | sì | sì | sì | - | - | firme |
| Segretario | sì | sì | sì | sì | - | firme |
| Tesoriere, Addetto protocollo, Consigliere, Revisore | sì | - | - | - | - | - |
| Presidente di sezione | - | - | - | - | - | firme della propria sezione |

I **timbri** degli enti (associazione e sezioni) li gestisce solo l'**amministratore di sistema**, da
*Sistema → Organizzazione* (permesso `organi.gestisci_timbri`).

### Rinnovo degli organi

| Ruolo | Consulta i rinnovi e i documenti | Conduce il rinnovo (indizione, liste, esiti, nomine) | Profili elettorali |
|---|---|---|---|
| Amministratore di sistema, Segretario | sì | sì | modifica |
| Presidente | sì | sì | consulta |
| Presidente di sezione | della propria sezione | della propria sezione | consulta |
| Tesoriere, Addetto protocollo, Consigliere, Revisore | sì | - | consulta |

### Comunicazioni e anniversari

| Ruolo | Anniversari | Registro comunicazioni | Scrive e invia | Modelli, liste, ricorrenze, auguri automatici |
|---|---|---|---|---|
| Amministratore di sistema, Segretario | sì | sì | sì | sì |
| Presidente, Tesoriere | sì | sì | sì | consulta |
| Addetto protocollo, Revisore | sì | sì | - | consulta |
| Consigliere | sì | - | - | - |

**Promemoria di rinnovo della quota**: li imposta chi gestisce le comunicazioni (Amministratore,
Segretario) e il Tesoriere; li consultano Presidente e chi può inviare. *Prepara ora* richiede di
poter scrivere comunicazioni.

### Tesoreria

| Ruolo | Rendiconti | Prima nota, saldi, preventivo, incassi, registro incassi e mandati | Registra e annulla movimenti, incassi e storni, emette, carica firmati e paga i mandati, chiude gli esercizi, conti e piano dei conti |
|---|---|---|---|
| Amministratore di sistema, Tesoriere | sì | sì | sì |
| Presidente, Revisore | sì | consulta | - |
| Segretario, Consigliere | sì | - | - |
| Addetto protocollo | - | - | - |

I mandati li firmano le persone indicate in *Sistema → Organizzazione → Tesoreria* (di norma presidente
e tesoriere), anche se non hanno accesso al gestionale: il programma ne registra la copia firmata.

### Eventi

| Ruolo | Consulta eventi e adesioni | Crea eventi, gestisce le adesioni |
|---|---|---|
| Amministratore di sistema, Presidente, Segretario, Tesoriere | sì | sì |
| Presidente di sezione, Addetto protocollo, Consigliere, Revisore | sì | - |

### Progetti

| Ruolo | Consulta idee, progetti e bandi, propone e valuta idee, commenta | Priorità e stato delle idee, avvia e gestisce i progetti, registra i bandi, requisiti e candidature, finalità e criteri |
|---|---|---|
| Amministratore di sistema, Presidente, Segretario, **Progettista** | sì | sì |
| Tesoriere, Presidente di sezione, Addetto protocollo, Consigliere, Revisore | sì | - |

Token personali per l'**assistente MCP**: chi gestisce i progetti (Amministratore, Presidente,
Segretario, Progettista); attivare il connettore: solo l'**Amministratore di sistema**.

Il ruolo **Progettista** si abbina ad altri ruoli: dà la gestione dei progetti e la consultazione di
anagrafica, protocollo, organi e calendario.

### Volontariato

| Ruolo | Consulta registro, servizi, ore, riepiloghi, attestati, qualifiche e resoconti | Iscrive volontari (anche più soci), gestisce servizi (anche da modello o duplicando), presenze, ore, qualifiche, DPI distribuiti nei servizi e resoconti | Impostazioni, tipi di qualifica e modelli di servizio |
|---|---|---|---|
| Amministratore di sistema, Presidente, Segretario | sì | sì | sì |
| Presidente di sezione | sì (la propria sezione) | sì (la propria sezione) | - |
| Tesoriere, Consigliere, Revisore | sì | - | - |

Il riepilogo notturno delle qualifiche in scadenza va a chi gestisce il volontariato (seconda colonna).
Il **responsabile del servizio** (un volontario, anche senza utente) distribuisce e ritira i DPI e scrive
il resoconto dalla sua area personale, solo per i servizi di cui è responsabile.

### Presenze

| Ruolo | Consulta presenze, letture, badge e postazioni | Timbra dal banco, corregge, registra le ore, gestisce badge e postazioni | Impostazioni |
|---|---|---|---|
| Amministratore di sistema, Presidente, Segretario | sì | sì | sì |
| Presidente di sezione | sì (la propria sezione) | sì (la propria sezione) | - |
| Tesoriere, Consigliere, Revisore | sì | - | - |

Collegare un lettore (invito e attivazione in *Sistema → API*) spetta all'amministratore di sistema.

### Bacheca avvisi

| Ruolo | Legge gli avvisi destinati al proprio ruolo, scarica gli allegati | Scrive, pubblica e ritira gli avvisi, vede chi li ha letti |
|---|---|---|
| Amministratore di sistema, Presidente, Segretario | sì (tutti) | sì |
| Tesoriere, Presidente di sezione, Addetto protocollo, Consigliere, Revisore, Progettista | sì | - |

### Pratica RUNTS

Modulo facoltativo: Presidente, Segretario e Amministratore di sistema gestiscono la pratica (dati,
statuto, fascicolo, variazioni); il Consigliere la consulta.

### Servizio civile

Modulo facoltativo: lo gestiscono Presidente e Amministratore di sistema; due ruoli propri, da
abbinare agli altri: **Responsabile servizio civile**
(progetti, operatori volontari, tutte le presenze e i dati riservati) e **OLP servizio civile** (vede e
compila le presenze dei soli operatori dei progetti di cui è OLP, senza i dati riservati).

### Cinque per mille

Modulo facoltativo: chi consulta la Tesoreria vede contributi e rendiconti; chi gestisce la Tesoreria
registra il contributo, imputa le spese, scrive la relazione e segna gli adempimenti. La
protocollazione richiede anche il permesso di protocollare.

### Raccolte fondi

Modulo facoltativo: chi consulta la Tesoreria vede le raccolte e i rendiconti; chi gestisce la
Tesoreria (Amministratore di sistema, Tesoriere e chi ha gli stessi permessi) crea le raccolte,
attribuisce i movimenti, aggiunge i beni in natura, chiude e riapre il rendiconto. La protocollazione
alla chiusura richiede anche il permesso di protocollare.

### Patrimonio, attrezzature e DPI

Attrezzature e DPI sono beni del patrimonio: valgono gli stessi permessi. Anche per i **cimeli**
(modulo facoltativo): chi consulta l'inventario vede schede e foto, chi inserisce e modifica i beni
compila la scheda del cimelio e aggiunge o toglie le foto; la custodia delle armi la vede solo chi
gestisce.

| Ruolo | Consulta inventario, passaggi e DPI (ricevute e registri) | Inserisce, modifica, valuta, presta e registra uscite | Consegna, ritira e verifica i DPI | Passaggio di consegne |
|---|---|---|---|---|
| Amministratore di sistema, Segretario, Tesoriere | sì | sì | sì | sì |
| Presidente | sì | - | sì | sì |
| Consigliere, Revisore | sì | - | - | - |
| Addetto protocollo | - | - | - | - |

**Forzare un DPI bloccato** (scaduto, da verificare, da riparare, fuori uso) con una motivazione
scritta spetta a chi ha il permesso «Può consegnare un DPI bloccato»: Presidente e Amministratore di
sistema, sia nella consegna personale sia nella distribuzione ai servizi. La motivazione e il nome restano nella consegna, nel resoconto e nel
registro attività.

### Scorte

Modulo facoltativo, spento di base (si accende in *Sistema → Organizzazione*).

| Ruolo | Consulta giacenze, movimenti, acquisti, conte e stampe | Articoli, luoghi, carichi, scarichi, trasferimenti, acquisti e conte | Nomina il delegato al magazzino | Registra l'acquisto in prima nota |
|---|---|---|---|---|
| Amministratore di sistema, Segretario | sì | sì | sì | Amministratore |
| Tesoriere | sì | sì (in mancanza del delegato il magazzino è suo) | - | sì |
| **Magazziniere** | sì | sì | - | - |
| Presidente di sezione | sì (la sua sezione) | sì (la sua sezione) | sì (la sua sezione) | - |
| Presidente | sì | - | sì | - |
| Consigliere, Revisore | sì | - | - | - |
| Addetto protocollo, Progettista | - | - | - | - |

Il ruolo **Magazziniere** è per il **delegato al magazzino** che usa il gestionale: scorte e luoghi,
consultazione del patrimonio, dell'anagrafica, del calendario e dei volontari; **non** accede alla
tesoreria (gli acquisti che registra restano «da registrare» per il tesoriere).

### Documenti

| Ruolo | Consulta i modelli e stampa | Crea e modifica i modelli |
|---|---|---|
| Amministratore di sistema, Segretario | sì | sì |
| Presidente, Tesoriere, Addetto protocollo | sì | - |
| Consigliere, Revisore | - | - |

### Registri e libri

Ogni registro compare a chi può consultare i dati da cui nasce (es. la prima nota a chi consulta la
tesoreria, il registro dei servizi a chi consulta il volontariato, il registro delle attività a chi
consulta il registro attività); il presidente di sezione vede i dati della propria sezione.

### Privacy

| Ruolo | Richieste degli interessati, violazioni, registro dei trattamenti |
|---|---|
| Amministratore di sistema, Presidente, Segretario | sì |
| Altri ruoli | - |

### Calendario

Il **Calendario** è aperto a tutti gli utenti, ma ognuno vede (e riceve sul telefono) solo gli
impegni dei moduli che può consultare: riunioni degli organi, ricorrenze, restituzioni dei beni
in prestito e, per chi consulta i soci, i compleanni dei soci attivi.

| Ruolo | Consulta appuntamenti e scadenze | Inserisce, modifica, segna fatte, annulla |
|---|---|---|
| Amministratore di sistema, Presidente, Segretario, Tesoriere | sì | sì |
| Addetto protocollo, Consigliere, Revisore | sì | - |

### Collegamenti API

| Ruolo | Consulta controparti | Inviti, abbinamento, attivazione, sospensione, revoca, rotazione delle chiavi | Verifica soci |
|---|---|---|---|
| Amministratore di sistema | sì | sì | sì |
| Tutti gli altri | - | - | - |

Il **trasferimento a un'altra sezione collegata** lo avvia chi può registrare le cessazioni; le
richieste in arrivo le accoglie o le respinge chi iscrive i soci; la pagina *Trasferimenti* la vede chi
consulta i soci; la verifica di una tessera di un'altra installazione chi consulta le tessere.

La pagina **Installazioni collegate** (cariche e numeri del tesseramento della federazione e delle
sezioni) la vede chi consulta le sezioni, ognuno per le proprie; *Leggi di nuovo* richiede il
permesso di importare i soci. Iscrivere i soci agli eventi condivisi spetta a chi gestisce gli eventi.

La *Verifica soci* e l'**allineamento automatico** (attivarlo, disattivarlo, «Allinea ora»)
richiedono il permesso di importare i soci e di consultare le controparti; chi è limitato a una
sezione li gestisce solo per quella. Gli avvisi email dell'allineamento vanno a chi può modificare
i soci della sezione.

### Chat interna

La **Chat** è aperta a tutti gli utenti con almeno un ruolo (non ai soci dell'area personale). Ognuno
legge solo le conversazioni a cui partecipa: **nemmeno l'amministratore di sistema** vede quelle degli
altri.

## Funzioni che coinvolgono più moduli

Un'operazione che scrive in un altro modulo richiede anche il permesso di quel modulo:

- **protocollare** (convocazioni e verbali degli Organi, passaggi di consegne, email inviate,
  documenti stampati) richiede il permesso di registrare protocolli: chi non lo ha non vede
  l'opzione, e il protocollo rifiuta comunque la registrazione;
- **inviare per email** ricevute, esiti delle domande e convocazioni richiede anche di poter
  consultare la tessera, la domanda o la riunione, e solo per le proprie sezioni;
- **incassare le quote** è dato solo a chi può anche registrare in prima nota.

La coerenza fra ruoli, menu e permessi è verificata dai test automatici a ogni modifica.

Chi tenta di aprire una pagina non consentita vede il messaggio *Accesso non consentito*.
