<!--
******************************************************
* Progetto:    Gestione Associazione
* Autore:      Bartolomeo Santoro aka IZ0BEC
* Email:       info@iz0bec.info
* Descrizione: Manuale operativo del modulo Organi sociali
* Licenza:     CC0 1.0 Universal (pubblico dominio)
* SPDX-License-Identifier: CC0-1.0
******************************************************
-->

# Organi sociali

Il modulo gestisce gli **organi** dell'associazione (assemblea dei soci, consiglio direttivo, organo di
controllo), le **cariche** con il loro storico, le **riunioni** dalla convocazione al **verbale**, le
**delibere** e i **libri dei verbali**.

## Organi e regole

![Gli organi dell'associazione e delle sezioni](immagini/organi.jpg)

**Organi sociali** mostra gli organi, le prossime riunioni e quelle in preparazione. Alla prima
installazione ci sono *Assemblea dei soci*, *Consiglio direttivo* e *Collegio dei revisori*.

Le **regole** di ogni organo (pulsante *Regole*, solo amministratore) vanno allineate allo **statuto**:

| Regola | Significato | Predefinito |
|---|---|---|
| Quorum in prima convocazione | la seduta è valida se i presenti (più i rappresentati per delega) superano questa percentuale degli aventi diritto al voto | 50% = più della metà |
| Quorum in seconda convocazione | come sopra; 0 = valida con qualunque numero di presenti | assemblea 0%, consiglio 50% |
| Deleghe per persona | deleghe che un presente può ricevere; 0 = non ammesse | assemblea 3 (art. 24 CTS), altri 0 |
| Votano solo i soci in regola | per l'assemblea: votano i soci con la quota dell'anno pagata | sì |

## Cariche

![La pagina di un organo: componenti in carica con le azioni Modifica e Fine carica](immagini/organo.jpg)

**Organi dell'associazione e delle sezioni.** Ogni organo è dell'associazione (o federazione) oppure
di una **sezione** (campo *Sezione*): l'elenco li raggruppa così. L'assemblea di una sezione è formata
dai soci di quella sezione. Lo stesso socio può avere cariche in organi diversi, ad esempio
presidente della propria sezione e consigliere dell'associazione. **Nuovo organo** (Amministratore di
sistema) ne crea uno; per una sezione si fa prima con *Crea gli organi* in **Sistema → Sezioni**, che
ne prepara consiglio e assemblea.

Nella pagina di un organo (non dell'assemblea, che è formata da tutti i soci): **Nomina** con persona,
ruolo (presidente, vicepresidente, segretario, tesoriere, consigliere, componente, supplente), data di
inizio e atto di nomina. **Fine carica** registra la data di cessazione e il motivo: **da quel giorno** la persona non è più
in carica (con la data di oggi esce subito dai componenti e passa allo storico). Lo storico resta
consultabile: chi ha avuto quale carica e quando. I **supplenti** non contano tra gli aventi diritto al voto.

**Modifica** (accanto a ogni componente e a ogni riga dello storico) corregge le **date** di inizio e
di cessazione, l'atto di nomina e le note di una carica registrata male. Svuotando la data di
cessazione la persona torna in carica. Il programma impedisce una cessazione prima dell'inizio e due
cariche della stessa persona che si sovrappongono nello stesso organo (una carica può iniziare il
giorno stesso in cui finisce la precedente). Ogni modifica è annotata nel registro attività con i
valori prima e dopo; le presenze delle riunioni già aperte non cambiano.

**Firme sulle stampe.** Le cariche registrate qui firmano le stampe: in calce compaiono la qualifica,
lo spazio per la firma e il **nome di chi era in carica alla data del documento** (un verbale del
2025 porta il presidente del 2025, anche se oggi è un altro). Se la carica era vacante resta lo
spazio per la firma senza nome: il programma non inventa mai un firmatario. L'immagine della firma
e il timbro si caricano in *Firme e timbri* (vedi [Firme e timbri](firme-e-timbri.md)).

| Stampa | Firme |
|---|---|
| Ricevuta della quota | tesoriere; se non c'è, presidente (alla data del pagamento) |
| Rendiconto | tesoriere (solo se c'è) e presidente |
| Libro soci, inventario, ricevuta di protocollo | presidente |
| Dati personali (GDPR) | rappresentante legale (vedi sotto); se non è indicato, presidente |
| Convocazione | presidente dell'associazione o della sezione dell'organo |
| Verbale | presidente e segretario della riunione (scritti nel verbale) |
| Lettere e attestati (*Documenti*) | firmatario del modello o presidente in carica |

Contano le cariche degli organi dell'associazione (per le convocazioni di un organo di sezione,
quelle della sezione) e, fra più organi, prima l'organo di amministrazione.

### Scadenza dei mandati

Nella scheda dell'organo (*Modifica*) si indicano la **durata del mandato** in anni, secondo lo statuto,
e il **preavviso** in giorni (predefinito 90). Per ogni carica in corso il programma calcola la fine
naturale del mandato (data di inizio + durata) e la mostra nell'organo («mandato fino al …»). Dal
preavviso in poi la scadenza compare nel **cruscotto**, riquadro *Mandati in scadenza* (in rosso se già
passata e la carica non è stata chiusa), e nel **calendario**, categoria *Mandati*, anche
nell'esportazione iCal. Senza durata non si calcola nulla.

### Composizione degli organi (PDF)

**Organi sociali → Composizione (PDF)** stampa in **un unico PDF** le cariche in corso di tutti gli
organi (consigli, organi di controllo e gli altri; non le assemblee), raggruppati per ente e,
con più sezioni, per sezione, ognuno con i suoi **recapiti** (indirizzo postale, email e PEC: quelli
dell'ente da *Sistema → Organizzazione*, quelli delle sezioni da *Sistema → Sezioni*): carica, nominativo, data di nomina e, per chi vede i recapiti in
anagrafica, **email e telefono di contatto**. Si sceglie se stampare tutti gli organi, solo quelli
dell'associazione o quelli di una sezione, e la **data** a cui considerare le cariche (predefinita:
oggi). Chi è limitato ad alcune sezioni vede solo le proprie. Con i recapiti il documento è **a uso
interno** (lo dice in calce) e la stampa resta nel registro attività. Per un solo organo resta
l'organigramma grafico, dalla sua scheda.

Come **forma** si sceglie la *tabella* (descritta sopra) oppure l'**organigramma con le foto**: lo
schema grafico di ogni organo (una pagina per organo, presidente in alto) con la **foto** della scheda
anagrafica di ciascun componente o le sue iniziali, senza recapiti. È utile per riconoscere i
componenti; gli organi senza componenti in carica non si stampano.

## Rappresentante legale

Di solito il rappresentante legale è il presidente, e allora non serve fare nulla. Può però essere
una persona diversa, anche **esterna agli organi gestiti**: per esempio in un'associazione nazionale
le sezioni agiscono in autonomia con i propri presidenti, ma per la privacy (GDPR) il titolare del
trattamento è l'associazione nazionale, rappresentata dal presidente nazionale.

Da *Organi sociali → Rappresentante legale*:

1. inserire prima la persona in **Anagrafica** (non serve che sia socio);
2. **Indica il rappresentante**: ente rappresentato (l'associazione o una sezione), persona,
   qualifica stampata sopra la firma (es. «Il Presidente nazionale»), data di inizio, atto di nomina;
3. per l'associazione, **«Vale per tutta la struttura»** estende la nomina alle sezioni che non ne
   hanno una propria.

Chi era in carica per lo stesso ente cessa dal giorno della nuova nomina; date, qualifica e atto si
correggono con la matita (ogni modifica va nel registro attività). La tabella **Chi firma oggi**
mostra, per l'associazione e per ogni sezione, chi firma e perché. L'ordine è:

1. la nomina della sezione;
2. la nomina dell'associazione «per tutta la struttura»;
3. il presidente in carica (della sezione o dell'associazione);
4. per una sezione senza nessuno dei precedenti, il rappresentante dell'associazione.

Il rappresentante legale firma **solo** i documenti del titolare del trattamento (il riepilogo dei
dati personali); tutte le altre stampe restano firmate dal presidente come nella tabella sopra. Nei
modelli di *Documenti* sono disponibili i segnaposto `{{ rappresentante_legale }}` e
`{{ qualifica_rappresentante }}` (es. per un'informativa o una nomina a incaricato del trattamento).

### Articolazione territoriale di un'associazione nazionale

In alcune associazioni nazionali il rappresentante legale è **uno solo**, quello nazionale:
federazioni, coordinamenti regionali e sezioni sono articolazioni senza personalità giuridica, e i
loro presidenti **non sono rappresentanti legali** (impegnano l'associazione verso terzi solo con
una procura). In questo caso, in *Sistema → Organizzazione* (riquadro **Presidente e
rappresentanza legale**) o nella configurazione guidata (passo *Cariche e firme*), si indica che l'ente
è un'**articolazione territoriale** e si inseriscono denominazione, codice fiscale e sede
dell'associazione nazionale. Da quel momento:

- il **titolare del trattamento** nel registro dei trattamenti, nel riepilogo dei dati personali e
  nel segnaposto `{{ titolare_trattamento }}` è l'associazione nazionale, rappresentata dal
  rappresentante legale nazionale indicato in *Organi sociali → Rappresentanza* (nomina
  dell'associazione, «per tutta la struttura», con la qualifica, es. «Il Presidente nazionale»);
- gli atti privacy li firma il **presidente dell'ente** (o di sezione, o chi lo sostituisce) con la
  dicitura «per il titolare del trattamento, soggetto designato (art. 2-quaterdecies D.Lgs. 196/2003)»;
- il presidente locale **non compare mai come legale rappresentante**; senza la nomina nazionale il
  gestionale lo segnala invece di usare il presidente;
- la delega del rappresentante legale diventa la **procura** ricevuta dal rappresentante legale
  nazionale («su procura speciale del Legale rappresentante»).

La **qualifica del presidente nei documenti** (es. «Il Presidente della Federazione») si imposta
nello stesso riquadro; i presidenti di sezione firmano «Il Presidente della Sezione».

**Organigramma PDF** (pulsante in alto nella pagina dell'organo): i componenti in carica alla data
di oggi, su carta intestata e in orizzontale. In alto il presidente; sotto vicepresidente, segretario
e tesoriere; poi i consiglieri, i componenti e i supplenti. Ogni scheda riporta la foto dell'anagrafica
(o le iniziali), il ruolo, il nome e la data di inizio della carica.

## Deleghe e sostituzioni

Quando il presidente, il segretario o il tesoriere è assente, impedito o vuole affidare una parte
delle sue funzioni, la delega si registra in *Organi sociali → Deleghe e sostituzioni* (chi gestisce
le cariche). Due tipi:

- **Sostituzione (facente funzione)**: il delegato esercita **tutte** le funzioni della carica, per
  assenza o impedimento del titolare oppure perché la carica è vacante (in questo caso è l'unica
  possibile, perché non c'è nessuno che possa delegare);
- **Delega di funzioni**: solo quelle scelte, cioè firma di atti, lettere e attestati; firma di
  ricevute e documenti contabili; convocazioni degli organi; rappresentanza esterna; atti del
  titolare del trattamento (privacy).

Nel periodo indicato (dal… al… compresi, oppure fino a revoca) le **firme dei documenti** di
quell'ambito passano al delegato: sopra la firma compare la sua qualifica (quella della sua carica,
per esempio «Il Vicepresidente», o quella scritta nella delega) e sotto la dicitura *«per delega del
Presidente»* o *«facente funzione di Presidente»*. Le firme si calcolano alla data del documento, quindi
una ricevuta ristampata dopo resta firmata da chi era delegato quel giorno.

Il **delegato può essere chiunque**: un componente degli organi, un **socio di una sezione** (per
esempio il presidente della federazione delega un socio della sezione a rappresentarla in una
cerimonia locale, o a firmare gli atti di una sezione commissariata) oppure una persona esterna,
da inserire prima in Anagrafica. Chi lavora per una sola sezione vede le deleghe della sezione e
quelle ricevute dai suoi soci, anche dalla federazione.

Con **Protocolla l'atto di delega** il gestionale prepara l'atto in PDF (firma del delegante e, per
accettazione, del delegato) e lo registra a protocollo come documento interno **in attesa della
firma**: firmato a mano o digitalmente, si carica nel protocollo. L'atto si può anche solo stampare
con il pulsante PDF. Due deleghe della stessa carica non possono sovrapporsi per periodo e funzioni.
**Revoca** chiede la data e il motivo, che restano nel registro; dal giorno della revoca firma di nuovo
il titolare.

### Delega del rappresentante legale

Il rappresentante legale (la persona nominata o, se manca, il presidente) può delegare funzioni
determinate con le **formalità di una procura**:

- solo **delega di funzioni**, mai una sostituzione: chi rappresenta l'ente cambia con una nuova
  nomina, secondo lo statuto;
- **poteri e limiti** descritti per esteso e un **termine** obbligatorio;
- l'atto si **protocolla sempre** e la delega **ha effetto solo quando si carica l'atto firmato** da
  entrambi (stato «da firmare» nel registro); fino ad allora firma il rappresentante legale;
- per gli atti del titolare del trattamento l'atto designa il delegato ai sensi dell'art.
  2-quaterdecies del Codice privacy;
- anche la **revoca** si protocolla, con l'atto di revoca da far firmare.

Per atti che la legge vuole in forma pubblica (per esempio compravendite di immobili) serve comunque
una procura notarile: il registro ne tiene solo traccia.

## Riunioni

1. **Nuova riunione**: organo, ordinaria o straordinaria, data, ora e luogo della **prima** e (facoltativa)
   della **seconda convocazione**, modalità (in presenza, mista, videoconferenza con le istruzioni di
   collegamento), **ordine del giorno** (un punto per riga) ed eventuale testo introduttivo della lettera.
   Con **Parti da un modello** testo e ordine del giorno si compilano da un modello di convocazione
   (vedi sotto), da completare.
2. **Convocazione**: il PDF della lettera è sempre disponibile per controllo. **Convoca** assegna il numero
   della riunione (es. *Consiglio direttivo n. 3/2026*) e, se scelto, **protocolla** la convocazione in
   uscita con la lettera e gli aventi diritto come destinatari. L'invio per email arriverà con il modulo
   Comunicazioni.
3. Fino alla chiusura del verbale si possono modificare data, luogo e ordine del giorno, o **annullare** la
   riunione con il motivo.

### Modelli di convocazione

*Organi sociali → Modelli di convocazione* raccoglie testi e ordini del giorno tipici, già pronti e
modificabili:

- assemblea ordinaria per il rendiconto annuale, assemblea elettiva, assemblea straordinaria per le
  modifiche allo statuto;
- consiglio direttivo: seduta ordinaria, rendiconto e convocazione dell'assemblea, insediamento e
  attribuzione delle cariche;
- organo di controllo: verifica periodica.

Ogni modello indica l'organo a cui si adatta, se la seduta è straordinaria, il testo della lettera e
l'ordine del giorno (un punto per riga). `{{ anno }}` e `{{ anno_precedente }}` diventano gli anni
correnti quando si prepara la riunione. Un modello non più usato si disattiva; quelli nuovi si
aggiungono con **Nuovo modello**. Usare un modello non cambia le riunioni già preparate.

## Presenze

**Foglio presenze** → *Prepara l'elenco degli aventi diritto*: per l'assemblea i soci attivi alla data della
riunione (con l'indicazione di chi vota), per gli altri organi i componenti in carica. L'elenco si può
aggiornare (aggiunge solo chi manca).

Per ognuno si sceglie: presente, in collegamento, rappresentato per delega, assente giustificato, assente.
Per una **delega** si sceglie il delegato tra i presenti: il programma controlla il numero massimo di deleghe
e, se il delegato viene poi segnato assente, le sue deleghe decadono. In alto è sempre aggiornato il
**numero legale** per la prima e la seconda convocazione.

## Verbale

Dalla riunione, **Inizia il verbale**:

- **Seduta**: convocazione in cui si è svolta, apertura e chiusura, luogo, presidente e segretario (proposti
  dalle cariche in corso), constatazioni iniziali, altri intervenuti;
- **Discussione** di ogni punto all'ordine del giorno e varie ed eventuali;
- **Delibere**: punto, oggetto, dispositivo, votazione (palese, segreta, per acclamazione), unanimità o voti
  favorevoli/contrari/astenuti, esito. Il programma segnala un'approvazione con più contrari che favorevoli.

**Anteprima PDF** mostra il verbale come sarà stampato (con la scritta BOZZA), comprensivo del foglio presenze.

**Chiudi il verbale**:
- assegna il numero nel **libro dei verbali** dell'organo e numera le **delibere** (es. *CD 4/2026*);
- conserva il PDF definitivo con la sua **impronta SHA-256** e, se scelto, lo **protocolla** (protocollo interno);
- da quel momento il verbale **non si modifica più**.

Un verbale **senza numero legale** si può chiudere (seduta deserta) ma non può contenere delibere.

### Verbale firmato digitalmente

Alla chiusura, **Da firmare digitalmente da presidente e segretario** cambia il percorso:

1. il PDF porta i nomi di presidente e segretario della seduta con la dicitura della **firma
   digitale** al posto delle righe per la penna; il verbale si protocolla come documento interno
   **in attesa della firma** (riquadro giallo nel protocollo e nel verbale);
2. si scarica il PDF dal protocollo e lo **firmano entrambi**, per esempio con la **CIE** o con la
   firma remota: il primo firma il PDF, il secondo firma **il file già firmato dal primo** (PDF con due
   firme PAdES, oppure un .p7m con due firme);
3. si carica il file firmato nel protocollo (*Carica il documento firmato*): il gestionale controlla
   che le firme siano integre e che il documento sia proprio il verbale chiuso;
4. la pagina del verbale mostra **«Firmato digitalmente da…»** con il collegamento all'originale. Se
   uno dei due nomi non corrisponde a nessuna firma (anche tramite il codice fiscale dell'anagrafica)
   compare un avviso da controllare.

Si può caricare anche la **scansione del verbale firmato a mano**: è l'originale cartaceo che entra nel
gestionale. Numerazione, impronta e libro dei verbali non cambiano: il libro raccoglie i PDF per la
consultazione, l'originale firmato sta nel protocollo.

## Libri e registri

- **Libro dei verbali**: nella pagina di ogni organo, l'elenco dei verbali chiusi con il PDF.
- **Registro delle delibere** (*Organi sociali → Registro delibere*): tutte le delibere dei verbali chiusi,
  con ricerca nel testo e filtro per organo.
- **Libri delle adunanze e delle deliberazioni** (*Segreteria → Registri e libri*): per organo e anno,
  un solo PDF con copertina, indice e pagine numerate che unisce i verbali chiusi conservati; vedi
  [Registri e libri](registri.md#libri-sociali).
