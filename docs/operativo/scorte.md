<!--
******************************************************
* Progetto:    Gestione Associazione
* Autore:      Bartolomeo Santoro aka IZ0BEC
* Email:       info@iz0bec.info
* Descrizione: Manuale operativo del magazzino delle scorte: uso e consumo, luoghi, articoli, lotti,
*              carichi e scarichi con i loro motivi, acquisti e prima nota, conte, delegato,
*              valore delle scorte, stampe e avvisi
* Licenza:     CC0 1.0 Universal (pubblico dominio)
* SPDX-License-Identifier: CC0-1.0
******************************************************
-->

# Scorte (magazzino del materiale di consumo)

Il modulo **Scorte** tiene il conto del materiale che **si consuma**: guanti e mascherine, materiale
di primo soccorso, disinfettanti, cancelleria, gadget, materiale per le cerimonie, bevande per le
iniziative. Dice in ogni momento **quanto ce n'è, dove, di che lotto e scadenza, quanto è costato** e
**chi l'ha usato e perché**.

È un modulo facoltativo, **spento di base**: si accende in *Sistema → Organizzazione → Moduli
facoltativi* (oppure nel passo «Moduli» della configurazione guidata). Spegnendolo i dati restano.

## Prima di tutto: uso o consumo?

Nel gestionale le cose dell'associazione stanno in **tre posti diversi**, secondo **come si gestiscono**,
non secondo dove sono fisicamente. La domanda da farsi è: *quando l'ho adoperata, la cosa c'è ancora?*

| | **Patrimonio** | **Attrezzature e DPI** | **Scorte** |
|---|---|---|---|
| Esempi | bandiere, labari, medaglieri, cimeli, computer, mobili | caschi, giacche, imbracature, radio, tende, DAE, coni, transenne, estintori | guanti, mascherine, garze, disinfettante, carta, spille, bottigliette d'acqua |
| Quando la adopero… | resta, la **uso** e la ritrovo | resta, la **uso**, me la restituiscono e la verifico | **sparisce**: la **consumo** |
| Come si conta | un numero di inventario per bene | un numero di inventario, scadenze e verifiche | solo la **quantità** di ogni articolo |
| Cosa si registra | prestiti, uscite, valutazioni | consegne, restituzioni, verifiche, uso nei servizi | carichi, scarichi, trasferimenti, conte |
| Dove si gestisce | *Patrimonio* | *Attrezzature e DPI* ([manuale](attrezzature.md)) e i servizi | *Scorte* |

### Usare

Un bene **usato** torna indietro: una bandiera portata a una cerimonia, un casco dato a un volontario
per un servizio, una radio prestata a un'altra associazione. Per questo ha un **numero di inventario**,
si sa **a chi è affidato** e, quando rientra, **in che stato** è (efficiente, danneggiato, smarrito).
Un bene usato non diminuisce: cambia di mano e di stato. Esce dal patrimonio solo con un atto preciso
(dismissione, donazione, vendita, furto), e anche allora resta nello storico.

### Consumare

Un materiale **consumato** non torna: le paia di guanti date ai volontari di un presidio, le garze usate
per una medicazione, le spille regalate ai nuovi soci. Non ha senso dargli un numero di inventario
(nessuno inventaria un paio di guanti) né aspettarne la restituzione. Conta invece sapere **quante ne
restano**, **quando ricomprarle**, **quando scadono** e **dove sono finite**. È questo che fanno le
Scorte.

### I casi di confine

- **Lo stesso oggetto, usi diversi.** Una giacca ad alta visibilità consegnata e restituita è
  un'attrezzatura (DPI); un gilet di carta usa-e-getta è una scorta.
- **Il contenitore e il contenuto.** Lo **zaino di primo soccorso** è un'attrezzatura (si affida a una
  squadra e torna); **ciò che c'è dentro** (garze, cerotti, ghiaccio istantaneo) è una scorta: lo zaino
  è un *luogo* delle scorte, e ciò che si usa durante l'intervento si scarica da lì.
- **Gadget e omaggi.** Le spille o i calendari regalati sono scorte: escono con lo scarico «dato a una
  persona» o «uso in un evento». Una targa ricevuta in dono, da conservare, è invece patrimonio.
- **Materiale di valore che si consuma lentamente** (es. una bombola di ossigeno): se si ricarica e si
  verifica è un'attrezzatura; se si sostituisce quando è vuota è una scorta.
- Nel dubbio: **se ci si aspetta che torni, è uso; se non torna, è consumo.**

### Perché tenerli separati

- Il **libro inventario** resta pulito: contiene beni durevoli, non migliaia di righe di materiale.
- Il materiale di consumo è un **costo** dell'anno in cui si paga, non un bene che dura negli anni
  (vedi *Il valore delle scorte*).
- Le domande sono diverse: per un bene si chiede *dov'è e chi ce l'ha*; per una scorta *quanta ne
  resta e quando finisce*.

## Come si comincia

Se nel menu non c'è la voce **Scorte**, il modulo è spento: lo accende l'amministratore (o il
segretario) in *Sistema → Organizzazione*, riquadro **Moduli facoltativi**, casella **Scorte**, poi
**Salva**. La voce compare nel gruppo *Amministrazione* del menu; finché non ci sono luoghi e articoli
la pagina mostra i passi per cominciare. I **luoghi** hanno il loro pulsante in alto nella pagina
delle Scorte.

1. **Accendere il modulo** in *Sistema → Organizzazione → Moduli facoltativi*.
2. **Luoghi** (*Scorte → Altro → Luoghi*): dove si tiene il materiale. Tipi: sede, deposito o
   magazzino, mezzo, zaino o borsa, altro. Un solo livello: «Deposito», non «Deposito, scaffale 3».
   Gli stessi luoghi si scelgono anche per i beni del **Patrimonio** (campo *Luogo*; il dettaglio,
   es. «armadio 2», va in *Ubicazione*).
3. **Articoli** (*Nuovo articolo*): nome, categoria, **unità di misura** (pezzi, paia, confezioni,
   scatole, risme, litri, kg, metri), **scorta minima**, e se l'articolo **segue lotti e scadenze**.
4. **Giacenze iniziali**: dalla scheda dell'articolo, **Carico** con causale «Giacenza iniziale», per
   ogni luogo (e lotto). Se si conosce il valore, indicarlo: servirà al costo medio.
5. **Delegato al magazzino** (*Altro → Delegato al magazzino*), se c'è (vedi più avanti).

Con più sezioni nella stessa installazione **ogni sezione ha il suo magazzino**: luoghi, articoli,
giacenze e movimenti propri. Chi è limitato a una sezione vede solo quelli; l'elenco degli articoli è
**libero per ogni sezione** (ognuna crea i suoi).

## Articoli, lotti e scadenze

- La **giacenza** non si scrive mai a mano: è la somma dei movimenti. Per correggerla si fa una
  **conta** o si annulla il movimento sbagliato.
- La **scorta minima** è il livello sotto cui riordinare, contando tutti i luoghi. Sotto la soglia
  l'articolo è segnato **«da riordinare»** e il delegato riceve un avviso.
- **Lotti e scadenze** (farmaci, disinfettanti, alimenti, batterie): ogni carico indica il **lotto** e
  la sua **scadenza**; negli scarichi il gestionale prende **prima il lotto che scade prima** (si può
  anche scegliere il lotto). Un lotto che scade entro **60 giorni** è «in scadenza»; uno scaduto si
  toglie con lo scarico **«Scaduto»**.
- Un articolo che non si usa più si mette **«non in uso»**: sparisce dalle scelte ma resta nello
  storico. Gli articoli non si cancellano.

## I movimenti e i loro motivi

Ogni movimento ha una **causale**, che dice **perché** il materiale è entrato o uscito. È la parte più
importante: le stampe, i costi dei servizi e dei progetti e i controlli dipendono da questa scelta.

### Carichi (il materiale entra)

| Causale | Quando | Note |
|---|---|---|
| **Giacenza iniziale** | si comincia a usare il modulo o si trova materiale mai registrato | valore facoltativo |
| **Acquisto** | si compra | solo da **Nuovo acquisto**, che propone la prima nota |
| **Donazione ricevuta** | qualcuno regala materiale | donatore e valore stimato facoltativi |
| **Ricevuto da un'altra sezione** | automatico nelle cessioni | |
| **Trasferimento (arrivo)** | automatico nei trasferimenti | |
| **Rettifica di conta (in più)** | automatico nelle conte | |

### Scarichi (il materiale esce)

| Causale | Quando | Cosa indicare |
|---|---|---|
| **Consumo** | uso generico per l'attività ordinaria (es. carta in sede) | note facoltative |
| **Consumo in un servizio** | materiale usato in un servizio o turno (anche da *Registra i consumi* nel servizio) | il **servizio**: compare nel suo resoconto |
| **Uso in un evento** | materiale per una cerimonia, una gita, una festa | l'**evento** |
| **Dato a una persona** | materiale consegnato a qualcuno e non restituito (gadget, kit, materiale a un volontario) | la **persona** e il **motivo**, obbligatori: resta nella sua scheda |
| **Ceduto a un'altra sezione** | materiale passato a un'altra sezione | dal **Trasferimento**, scegliendo un luogo dell'altra sezione |
| **Scaduto** | lotto scaduto eliminato | il lotto |
| **Danneggiato o inutilizzabile** | materiale rovinato, contaminato, rotto | il motivo |
| **Smarrito o rubato** | materiale sparito | il motivo (per un furto, gli estremi della denuncia) |
| **Rettifica di conta (in meno)** | automatico nelle conte | |

A ogni scarico si può collegare anche un **progetto**, per sapere quanto materiale è andato a un
progetto finanziato.

### Consumo, scarto o rettifica?

- **Consumo** (anche in un servizio, in un evento, a una persona): il materiale è servito allo scopo.
- **Scarto** (scaduto, danneggiato, smarrito): il materiale è **andato perso** senza servire. Si tiene a
  parte perché è uno **spreco** da ridurre: se ogni anno scadono molti lotti, si compra troppo.
- **Rettifica di conta**: la differenza fra quanto il gestionale si aspettava e quanto c'è davvero.
  Una rettifica frequente vuol dire che qualcuno prende materiale senza registrarlo.

### Trasferimenti e cessioni

**Trasferimento** sposta materiale **fra luoghi della stessa sezione** (dal deposito allo zaino della
squadra): la giacenza totale non cambia, cambia solo dove si trova. Scegliendo un luogo di **un'altra
sezione** il trasferimento diventa una **cessione**: lo scarico «ceduto a» qui e il carico «ricevuto
da» là sono registrati insieme, sull'articolo con lo stesso nome nell'altra sezione (creato se manca),
con lo stesso costo.

### Correggere un errore

I movimenti non si cancellano: si **annullano** (icona ✕ nella scheda dell'articolo) con il **motivo**.
Il movimento resta nel registro, barrato. Un trasferimento o una cessione si annullano insieme alla
parte collegata. Non si annulla un carico già consumato (prima si annullano gli scarichi), né un
acquisto già registrato in prima nota (prima si annulla il movimento in Tesoreria).

## Nei servizi dei volontari

Con le Scorte accese, nel **servizio** (e nel **modello di servizio**) si indica il **materiale di
consumo** richiesto: per gli articoli di categoria *monouso* la quantità è **a persona** (es. 2 paia
di guanti a ogni partecipante), per gli altri è **per tutto il servizio** (es. 1 flacone di
disinfettante). Il materiale compare nell'**ordine di servizio** con il totale previsto.

Nella scheda **DPI e resoconto** del servizio (e nell'area personale del responsabile) la tabella
*Materiale di consumo* mostra previsto, già consumato e da dove prenderlo (il luogo più fornito per
primo). **Registra i consumi** scarica le quantità indicate con la causale «Consumo in un servizio»;
la riga *Altro materiale* aggiunge ciò che non era previsto. Il consumato finisce nel **resoconto**.
Lo possono fare la segreteria del volontariato e il **responsabile del servizio** dal telefono (lo
scarico porta il suo nome), anche se non hanno il permesso di movimentare le scorte.

### I DPI monouso del Patrimonio

Prima delle Scorte i guanti e le mascherine si registravano nel Patrimonio come **DPI monouso**. Una
volta accese le Scorte conviene portarli qui: *Scorte → Altro → DPI monouso dal Patrimonio* mostra
l'**anteprima** (pezzi di oggi, già consumati, servizi e modelli che li chiedono) e, scelto il luogo,
**Passa nelle Scorte**:

- per ogni DPI monouso nasce un **articolo** (o si usa quello con lo stesso nome) con la scorta minima;
- la **giacenza iniziale** è pezzi di oggi + già consumati, al valore di acquisizione, e i **consumi
  dei servizi** diventano scarichi: la giacenza resta quella di oggi e la storia non si perde;
- servizi e modelli passano dal DPI richiesto al **materiale di consumo** richiesto;
- il bene esce dal Patrimonio con l'uscita **«Passato alle Scorte»** (resta nello storico con le
  distribuzioni).

Si può ripetere: i beni già passati non si toccano. Chi non accende le Scorte continua a usare i DPI
monouso del Patrimonio come prima.

## Acquisti e prima nota

**Scorte → Nuovo acquisto**: data, **fornitore** (dall'anagrafica o scritto), **documento** (fattura,
scontrino) e una riga per ogni articolo con luogo, quantità, **prezzo unitario IVA compresa** e, per
gli articoli con i lotti, lotto e scadenza. Il gestionale:

1. registra i **carichi** a quel prezzo (aggiornando il costo medio);
2. calcola il **totale** e lo **propone alla tesoreria** come uscita: l'acquisto resta «**da
   registrare**» finché la tesoreria non decide.

Il **tesoriere** apre l'acquisto (o *Scorte → Altro → Acquisti → Da registrare*) e:

- **Registra l'uscita**: sceglie data del pagamento, conto e voce del rendiconto; il movimento di prima
  nota nasce con fornitore, documento e importo dell'acquisto;
- oppure **Aggancia** l'acquisto a un'uscita **già registrata** (es. una fattura che comprende anche
  altro, o più acquisti pagati insieme).

La strada è sempre una sola: **dall'acquisto alla prima nota**, mai il contrario (la prima nota non crea
carichi). Il magazziniere non vede la tesoreria e non registra movimenti di cassa.

## Conte periodiche

Una volta l'anno (o quando serve) si conta davvero ciò che c'è in un luogo: **Scorte → Altro → Conte →
Nuova conta**, scegliendo il luogo. La pagina mostra la **quantità attesa** di ogni articolo e lotto;
si scrive quella **contata** (vuoto = non contato, resta com'è). Le differenze diventano **rettifiche**
nel registro, legate alla conta, valorizzate al costo medio. Il **verbale di conta** in PDF riporta
atteso, contato, differenze e firme.

## Il delegato al magazzino

Ogni sezione può affidare il magazzino a un **delegato al magazzino** (*Altro → Delegato al
magazzino → Nomina*), con la data di inizio (e la delibera nelle note). Il delegato:

- **riceve gli avvisi** per email (articoli da riordinare, lotti scaduti o in scadenza; una volta per
  novità);
- **firma** le stampe del magazzino (situazione, verbali di conta).

**Senza delegato risponde il tesoriere** in carica (dagli Organi sociali). Nominando un nuovo delegato
il precedente termina il giorno prima; **Termina** chiude l'incarico e il magazzino torna al tesoriere.

Se il delegato deve usare il gestionale gli si crea un utente con il ruolo **Magazziniere**: gestisce
scorte, luoghi, acquisti e conte della sua sezione e consulta il patrimonio, ma **non** la tesoreria.

## Il valore delle scorte

Il valore è **facoltativo**: chi non indica prezzi gestisce il magazzino solo a quantità e le stampe
mostrano «—».

- **Costo medio ponderato**: ogni carico con un prezzo (acquisto) o un valore (donazione, giacenza
  iniziale) aggiorna il costo medio dell'articolo; i carichi senza valore entrano al costo medio del
  momento. Ogni scarico porta con sé il costo medio del momento: così si sa **quanto è costato il
  materiale** di un servizio, di un evento o di un progetto, e quanto valeva quello buttato.
- **IVA compresa**: l'associazione non la detrae, quindi è un costo.
- **Rendiconto per cassa** (Mod. D o E): il valore delle scorte **non** ci entra. L'acquisto è
  un'uscita il giorno in cui si paga; le rimanenze non si registrano. Il gestionale non scrive mai da
  solo in Tesoreria consumi, rimanenze o donazioni.
- **Quantità con decimali**: per litri, kg e metri si scrive anche 0,5 (fino a tre decimali).
- **Bilancio per competenza**: chi lo adotta trova nella **stampa della situazione** il prospetto delle
  **rimanenze** al costo medio, da consegnare a chi lo redige.

## Eventi, progetti e passaggio di consegne

- Nella scheda di un **evento** il riquadro *Materiale dalle Scorte* elenca ciò che è stato scaricato
  con la causale «Uso in un evento» per quell'evento, con il valore.
- Nella scheda di un **progetto** lo stesso riquadro somma tutti gli scarichi che indicano il
  progetto: quanto materiale è andato al progetto finanziato.
- Il verbale di **passaggio di consegne** del Patrimonio riporta anche le **giacenze delle scorte**
  per articolo e luogo, con il valore e gli articoli da riordinare.

## Stampe ed esportazioni

- **Situazione** (*Altro → Stampa la situazione*): giacenze, costo medio, valore, da riordinare, lotti
  in scadenza, con la firma del delegato (o del tesoriere). Con il filtro «Da controllare» solo ciò che
  richiede attenzione. Anche in **CSV**.
- **Registro dei movimenti**: ricerca per articolo, persona, motivo, causale e periodo; **CSV**.
- **Verbale di conta** in PDF.

## Domande frequenti

**Devo registrare ogni paio di guanti?** No: si registra lo scarico complessivo del servizio (es. 20
paia «Consumo in un servizio»). Ciò che conta è che, a fine anno, le quantità tornino.

**Un volontario prende una confezione di cerotti per la cassetta di casa sua?** È «Dato a una
persona», con il suo nome e il motivo: resta traccia di chi ha ricevuto cosa.

**Abbiamo ricevuto 200 mascherine dalla Protezione civile.** Carico «Donazione ricevuta» con il
donatore; il valore è facoltativo (serve per la raccolta fondi e per sapere quanto vale il magazzino).

**Il conto non torna.** Fare una **conta** del luogo: le differenze diventano rettifiche e il verbale
spiega cosa è successo.
