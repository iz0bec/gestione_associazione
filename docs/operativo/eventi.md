<!--
******************************************************
* Progetto:    Gestione Associazione
* Autore:      Bartolomeo Santoro aka IZ0BEC
* Email:       info@iz0bec.info
* Descrizione: Manuale degli eventi e delle cerimonie con le adesioni
* Licenza:     CC0 1.0 Universal (pubblico dominio)
* SPDX-License-Identifier: CC0-1.0
******************************************************
-->

# Eventi e cerimonie

**Eventi** nel menu raccoglie cerimonie e commemorazioni, incontri, gite, pranzi e cene, con le
**adesioni** dei partecipanti. Gli eventi compaiono anche nel **Calendario** (e nell'esportazione iCal).

## Creare un evento

**Nuovo evento**: titolo, tipo, inizio ed eventuale fine, luogo, descrizione (programma, appuntamento),
**quota** di partecipazione (solo indicativa: gli incassi si registrano in *Tesoreria → Incassi*),
**posti disponibili** (vuoto = senza limite), **accompagnatori** che ciascuno può indicare, apertura e
**chiusura delle adesioni** (vuota = fino all'inizio), **modulo pubblico di adesione**,
**pubblica sui siti collegati** e **annullato**.

## Adesioni

Nella scheda dell'evento:

- **Aggiungi un'adesione** (segreteria): cognome, nome, email, telefono, accompagnatori, note. Se
  l'email, oppure nome e cognome, corrispondono a una sola persona dell'anagrafica, l'adesione viene
  collegata alla sua scheda. La segreteria può aggiungere adesioni anche dopo la chiusura, mai oltre i
  posti.
- La stessa persona (stessa scheda o stessa email) non può aderire due volte.
- Ogni adesione si può **annullare** (resta nell'elenco, barrata): i posti tornano liberi.
- **Foglio presenze** in PDF (con le righe per le firme) e **Aderenti** in Excel.

## Locandina e documenti

Nella scheda dell'evento, riquadro **Locandina e documenti**, si carica:

- un'**immagine** (JPEG o PNG): diventa la **locandina**, ridimensionata e ripulita dai metadati
  (posizione, dispositivo). Una sola per evento: caricarne un'altra sostituisce la precedente;
- un **PDF** (fino a 15 MB): un **documento**, per esempio il programma o la brochure, con un titolo
  facoltativo («Programma»). Se ne possono caricare più d'uno.

Sono **pubblici quanto l'evento**: si vedono nel modulo pubblico di adesione e, con *Pubblica sui
siti collegati*, sui siti collegati (locandina in cima alla pagina dell'evento e come immagine in
evidenza, documenti da scaricare). Togliendoli spariscono anche dai siti al successivo aggiornamento.

## Modulo pubblico

Con **Modulo pubblico di adesione** l'evento ha un **collegamento segreto** (mostrato nella scheda, da
copiare) che si può diffondere sul sito, sui social o per email: chiunque lo abbia, anche chi non è
socio, aderisce indicando nome, cognome, email ed eventuali accompagnatori. Il modulo ha le stesse
protezioni dell'iscrizione online (campo trappola, tempo minimo, limite di invii per indirizzo) e si
chiude da solo alla scadenza o quando i posti finiscono. Togliendo la spunta il collegamento smette di
funzionare.

### Condividi con le installazioni collegate

Con **Condividi con le installazioni collegate** l'evento compare nei gestionali collegati
(federazione e sezioni) fra i loro eventi e nel loro calendario, e quelle autorizzate possono
iscrivere i propri soci: le adesioni arrivano qui con il nome dell'installazione che le ha inviate.
Gli eventi condivisi dagli altri si trovano in cima all'elenco, in **Eventi delle installazioni
collegate**; vedi [Collegamenti API](collegamenti-api.md).

#### Pubblicizzare sul nostro sito un evento della federazione

Nella pagina di un evento condiviso da un'installazione collegata (per esempio la federazione) il
pulsante **Pubblica sul nostro sito** lo fa diventare uno dei nostri eventi, con modulo pubblico e
*Pubblica sui siti collegati*: il nostro sito lo mostra come gli altri, con **locandina e documenti**
copiati dall'originale. Data, ora, luogo, testi, annullamento, locandina e documenti restano
**allineati all'originale** a ogni lettura (ogni 15 minuti) e nella nostra scheda non si modificano;
posti, adesioni e materiali aggiunti da noi restano nostri. Le adesioni dal sito arrivano a noi: i soci
si iscrivono poi all'evento della federazione con *Iscrivi i nostri soci*. Se la federazione smette di
condividerlo, il nostro evento resta com'è.

### Pubblica sui siti collegati

Con **Pubblica sui siti collegati** (insieme al modulo pubblico) i siti collegati al gestionale,
come un WordPress con il [connettore](../sistema/connettore-wordpress.md), ne fanno un **articolo**:
in bozza per default, da rivedere (foto, testo) e pubblicare. L'articolo mostra sempre data, luogo,
locandina e documenti,
posti liberi e modulo di adesione aggiornati; se l'evento viene annullato il titolo diventa
«ANNULLATO – …». Le adesioni dal sito arrivano qui con origine «integrazione».

