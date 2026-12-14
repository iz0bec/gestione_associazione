<!--
******************************************************
* Progetto:    Gestione Associazione
* Autore:      Bartolomeo Santoro aka IZ0BEC
* Email:       info@iz0bec.info
* Descrizione: Manuale operativo del modulo Tesoreria
* Licenza:     CC0 1.0 Universal (pubblico dominio)
* SPDX-License-Identifier: CC0-1.0
******************************************************
-->

# Tesoreria

La tesoreria segue il **principio di cassa**: si registrano le entrate e le uscite quando il denaro
entra o esce davvero. A fine anno produce il **rendiconto per cassa** degli Enti del Terzo Settore
(Modello D, D.M. 5 marzo 2020), previsto per gli enti senza personalità giuridica con entrate non
superiori a 300.000 euro (art. 13 c. 2 CTS, come modificato dalla L. 104/2024). Gli enti fino a
60.000 euro possono usare, in alternativa, il rendiconto in forma aggregata (**Modello E**, D.M. 18
febbraio 2026, dal rendiconto 2026), anche se hanno la personalità giuridica: vedi *Rendiconto*.

## Prima volta

1. **Tesoreria → Impostazioni → Conti**: sono già presenti *Cassa* (usata per le quote in contanti) e
   *Banca* (per bonifici e POS). Rinominarli, aggiungere l'IBAN o altri conti (es. conto postale).
2. **Apri l'esercizio** dell'anno.
3. Inserire i **saldi iniziali** al 1° gennaio di ogni conto (solo nel primo esercizio: poi sono riportati
   automaticamente alla chiusura).
4. Facoltativo: **Preventivo** e **sottovoci** del piano dei conti.

## Il cruscotto

![Il cruscotto della tesoreria](immagini/tesoreria.jpg)

Per l'esercizio scelto mostra entrate, uscite, avanzo o disavanzo, i **saldi** di ogni conto, gli ultimi
movimenti e il confronto con il preventivo. Un avviso segnala le quote incassate non ancora in prima nota.

## Prima nota

**+ Entrata**, **− Uscita** o **Movimento**:

- **tipo**: entrata, uscita o **giroconto** (spostamento tra conti, ad esempio il versamento dei contanti
  in banca: non è né entrata né uscita);
- **data**, **importo**, **conto** (e, per i giroconti, il conto di destinazione);
- **voce del rendiconto** (o una sua sottovoce), **descrizione**, **controparte**, **documento**
  (es. «fattura n. 12/2026»);
- **giustificativo**: la fattura o la ricevuta in PDF o immagine, conservata con la sua impronta.

Ogni movimento riceve un numero progressivo nell'esercizio (es. `2026/0042`). Finché l'esercizio è
aperto un movimento si può correggere (ogni modifica è registrata) o **annullare** con il motivo: resta
visibile come annullato ma non conta nei saldi né nel rendiconto. I movimenti non si cancellano.

La prima nota si filtra per testo, tipo, conto, voce e periodo, con i totali dei movimenti filtrati, e si
esporta in **CSV**.

## Quote sociali

Quando si registra l'incasso di una quota (*Soci → scheda del socio* o *Tesseramento*), l'entrata va in
prima nota **automaticamente**: voce *A 1) Entrate da quote associative*, conto *Cassa* per i contanti o
*Banca* per bonifico e POS, controparte il socio, documento il numero della ricevuta. Se l'esercizio non
è aperto (o è chiuso) l'incasso resta valido e la quota compare nell'avviso del cruscotto: **Registra le
quote** la porta in prima nota.

## Incassi, ricevute e storni

**Tesoreria → Incassi e ricevute** registra gli incassi diversi dalle quote: **donazioni e offerte**,
**contributi**, **quote di partecipazione** (eventi, gite, pranzi) e **altro**. Si indicano chi ha
versato (come sulla ricevuta, con il codice fiscale se serve), importo, metodo (contanti, bonifico,
carta/POS), riferimento e causale. Il programma emette la **ricevuta** con il numero successivo della
**stessa numerazione delle quote** (un solo registro delle ricevute) e registra l'entrata in prima nota
sul conto del metodo, con la voce adatta (donazioni E.A.4, contributi E.A.6, partecipazioni E.A.3,
altro E.A.10; si può scegliere un'altra voce di entrata).

**Storno o rimborso** (dalla scheda dell'incasso, o con l'icona accanto alla ricevuta di una quota
nella scheda del socio): si registra una **nota di storno**, con un suo numero annuale, e si sceglie:

- *incasso registrato per errore*: il movimento in prima nota viene annullato (solo se l'esercizio è
  ancora aperto);
- *somma restituita*: si registra il **rimborso** come uscita (voce U.A.5), con lo stesso metodo
  dell'incasso o un altro.

Per una quota si può anche **annullare il tesseramento**. La ricevuta originale resta, con la scritta
*STORNATA*, e la nota di storno si stampa in PDF.

**Registro incassi e quadratura**: ricevute (quote e altri incassi) e note di storno di un periodo, con
i **totali per metodo** e **per conto** da confrontare con la cassa contata e con l'estratto conto; gli
storni sono in negativo. Si scarica in PDF (con la firma del tesoriere) ed Excel.

## Mandati di pagamento (doppia firma)

Se lo statuto o il regolamento chiedono che ogni pagamento sia autorizzato con la **doppia firma
congiunta**, si attiva l'opzione in **Sistema → Organizzazione → Tesoreria** (o nel passo *Tesoreria*
della configurazione guidata), scegliendo chi firma: di norma il **presidente** e il **tesoriere** (se
manca, il segretario). Le deleghe di firma per gli atti contabili (*Organi sociali → Deleghe e
sostituzioni*) valgono anche per i mandati. Spenta, la tesoreria funziona come prima.

**Tesoreria → Mandati di pagamento → Nuovo mandato**: beneficiario (con codice fiscale o partita IVA),
importo, modalità (bonifico, assegno, contanti, carta), IBAN o riferimento, causale, documento di spesa,
voce di uscita e conto da cui pagare. Il mandato prende il numero successivo dell'anno e passa per
questi stati:

1. **da firmare**: si stampa il *mandato da firmare* (con l'importo anche in lettere) e lo firmano
   entrambi, a mano oppure con la **firma digitale** sul PDF;
2. si carica la **copia firmata**: un PDF (o .p7m) con **due firme digitali** integre di due persone
   diverse, oppure la **scansione** del mandato firmato a mano (va dichiarato). Con una sola firma
   digitale il programma lo rifiuta;
3. **firmato, da pagare**: *Registra il pagamento* indica la data (non prima del mandato) e,
   facoltativo, il giustificativo; l'uscita va in prima nota sul conto del mandato, con il documento
   «mandato n. …». Il pagamento materiale si esegue anche a firma singola;
4. **pagato**.

**Mandato a posteriori**: per le spese già pagate (fuori sede, urgenze), dalla scheda del movimento di
uscita si emette il mandato con gli stessi dati; si stampa, si firma e si carica come gli altri.
L'elenco dei mandati mostra anche le **uscite dell'esercizio senza mandato** (per esempio le piccole
spese del fondo cassa).

**Annullamento** (con il motivo): il numero resta usato. Un mandato pagato si annulla solo dopo aver
annullato il movimento in prima nota; annullando un mandato a posteriori, l'uscita torna fra quelle
senza mandato e se ne può emettere uno corretto.

## Piano dei conti

Le voci sono quelle ufficiali del Modello D, divise in sezioni: **A** attività di interesse generale,
**B** attività diverse, **C** raccolta fondi, **D** attività finanziarie e patrimoniali, **E** supporto
generale, più **investimenti e disinvestimenti** e **imposte**. Non si modificano.

Per il dettaglio si aggiungono **sottovoci** (*Impostazioni → Piano dei conti*). Sono già proposte, ad
esempio: *Corone, onoranze e cerimonie* (A 2 Servizi), *Tessere e bollini della sede centrale*,
*Offerte e donazioni* (A 4 Erogazioni liberali), *Spese e commissioni bancarie*. Nel rendiconto le
sottovoci confluiscono nella loro voce.

| Esempio | Voce |
|---|---|
| Quote dei soci | Entrate A 1 |
| Offerte raccolte durante una cerimonia | Entrate A 4 (o C 2 se è una raccolta fondi occasionale) |
| Contributo del Comune per il 4 Novembre | Entrate A 8 |
| 5 per mille | Entrate A 5 |
| Corona al monumento | Uscite A 2 |
| Tessere acquistate dalla sede centrale | Uscite A 1 |
| Cancelleria, spese postali | Uscite E 1, E 2 |
| Commissioni bancarie | Uscite D 1 |
| Acquisto di una bandiera, di un computer | Investimenti, uscite 1 |

## Preventivo

**Preventivo e confronto**: per ogni voce l'importo previsto, con accanto il consuntivo dell'anno
precedente, l'effettivo dell'anno e la differenza. Si modifica finché l'esercizio è aperto.

## Rendiconto

**Rendiconto per cassa (Modello D)**: le sezioni con uscite ed entrate dell'anno e dell'anno precedente,
l'avanzo o disavanzo di ogni sezione e complessivo, le imposte, gli investimenti, la cassa e i depositi
al 31 dicembre. Si stampa in **PDF** (con lo spazio per le firme di tesoriere e presidente) o si esporta
in **CSV**. Finché l'esercizio è aperto è indicato come *provvisorio*.

**Rendiconto per cassa in forma aggregata (Modello E)**: le stesse sezioni con i soli **totali** (niente
voci di dettaglio), come nello schema allegato al D.M. 18 febbraio 2026; i movimenti si registrano
esattamente come per il Modello D (circolare MLPS n. 6/2026: cambia solo l'esposizione). In alto si
passa da un modello all'altro per vederli entrambi; PDF e CSV seguono quello mostrato.

In fondo alla pagina, chi può chiudere l'esercizio sceglie il **modello adottato** per l'anno:

- il **Modello E** si può scegliere dal rendiconto **2026** se le entrate della gestione (sezioni A-E,
  esclusi i disinvestimenti) dell'**esercizio precedente** non superano **60.000 €**. Se l'esercizio
  precedente non è registrato nel gestionale la soglia va verificata a mano;
- non possono usarlo le **imprese sociali** e gli enti che operano principalmente in forma d'impresa
  commerciale: il gestionale non lo controlla;
- una volta scelto, lo schema è vincolante: non si aggiungono né si tolgono righe.

Sempre lì si scrive l'**annotazione sulle attività diverse** (art. 13 c. 6 CTS): se ci sono movimenti
nella sezione B, la pagina lo ricorda e il PDF (D o E) la riporta in calce; se manca, nel PDF resta
«[da indicare]». Se le entrate dell'anno precedente superano 300.000 € la pagina avvisa che serve il
bilancio di esercizio. Con movimenti di raccolta fondi ricorda il rendiconto specifico delle raccolte
pubbliche occasionali (art. 48 c. 3 e 87 c. 6 CTS), da allegare a parte. Il prospetto facoltativo dei
costi e proventi figurativi non è compilato.

## Chiusura dell'esercizio

Dopo la fine dell'anno, verificati i saldi con l'estratto conto e la cassa contata, **Chiudi l'esercizio**
(con gli estremi dell'approvazione, se già avvenuta):

- i saldi finali sono fissati e **riportati** come iniziali dell'anno successivo (che viene aperto, se
  non esiste);
- i movimenti dell'anno non si possono più modificare.

Se serve una correzione, **Riapri** (solo il tesoriere o l'amministratore, con il motivo); alla nuova
chiusura i saldi riportati si aggiornano.
