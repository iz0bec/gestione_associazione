<!--
******************************************************
* Progetto:    Gestione Associazione
* Autore:      Bartolomeo Santoro aka IZ0BEC
* Email:       info@iz0bec.info
* Descrizione: Manuale operativo dei cimeli: scheda storica, tutela come beni culturali,
*              autorizzazioni per prestiti e uscite, armi, foto, catalogo pubblico
* Licenza:     CC0 1.0 Universal (pubblico dominio)
* SPDX-License-Identifier: CC0-1.0
******************************************************
-->

# Cimeli

Bandiere, labari, medaglie, uniformi, documenti, fotografie e armi storiche sono la parte più
preziosa del patrimonio di un'associazione combattentistica. Il modulo **Cimeli** aggiunge ai beni del
[Patrimonio](patrimonio.md) una **scheda storica**, lo **stato della tutela** come beni culturali,
più **foto** e un **catalogo pubblico**.

Il modulo è **facoltativo e spento di base**: si accende in *Sistema → Organizzazione → Moduli
facoltativi* (serve anche il Patrimonio acceso). Spegnendolo i dati restano.

## Quali beni sono cimeli

Sono cimeli i beni delle categorie segnate **«cimeli»** in *Patrimonio → Categorie*. Di base lo sono
«Bandiere, labari e gagliardetti», «Cimeli e reperti storici» e «Medaglie e decorazioni»; si può
segnare qualsiasi altra categoria (ad esempio «Documenti, fotografie e archivio»).

Il cimelio resta un bene dell'inventario: numero, valore, ubicazione, valutazioni, prestiti, uscite e
QR sono quelli del Patrimonio. La pagina del bene mostra in più il riquadro **Cimelio**.

## La scheda del cimelio

Dal riquadro *Cimelio* → **Scheda**:

| Campo | Cosa scrivere |
|---|---|
| Datazione | Come si conosce: «1915-1918», «circa 1940» |
| Anno di esecuzione | L'anno **più recente** possibile: serve a calcolare i 70 anni |
| Autore o manifattura | Chi lo ha fatto; «autore vivente» se è il caso |
| Appartenuto a | Persona, reparto o ente |
| Provenienza e storia | Come è arrivato all'associazione, donatore, vicende, fonti |
| Iscrizioni, segni e marchi | Ricami, incisioni, timbri, marchi di fabbrica |
| Materiali, dimensioni, stato di conservazione | Danni, lacune, restauri |

Le **foto** si aggiungono sotto la scheda (fronte, retro, particolari): vengono ridimensionate e
private dei dati di posizione. Ogni cimelio può avere **più foto**, senza limite. Ogni foto ha una
didascalia e può essere **pubblica**.

Le frecce sotto ogni foto ne cambiano l'**ordine**: «metti per prima», «prima» e «dopo». L'ordine vale
nel catalogo, nella scheda pubblica e sul sito. La prima foto pubblicata è la **copertina** del
catalogo (con l'etichetta «copertina»). La foto principale del bene, se pubblica, viene dopo quelle
del cimelio. Sotto ogni foto pubblicata di un cimelio con scheda pubblica c'è il suo **codice per il
sito**, `[ga_foto_cimelio id="c-…"]`.

**Stampa.** Il pulsante *Stampa* del riquadro Cimelio produce la scheda in PDF in due versioni:

- **scheda completa (uso interno)**: inventario, acquisizione, collocazione, tutela, estremi
  dell'arma, storia, iscrizioni, stato di conservazione e tutte le foto. La custodia dell'arma compare
  solo a chi gestisce le schede;
- **scheda per esposizione**: solo i dati pubblici (datazione, autore, appartenuto a, materiali,
  dimensioni, testo della scheda pubblica) e le foto pubblicate, da affiancare al cimelio in una
  mostra o da consegnare a un ente.

Il valore del bene non compare in nessuna delle due.

## La tutela come bene culturale

Le cose mobili di un ente privato senza scopo di lucro, di autore non più vivente ed eseguite da
**oltre 70 anni**, sono **tutelate** dal Codice dei beni culturali finché la Soprintendenza non ne
verifica l'interesse culturale (D.Lgs. 42/2004, artt. 10 e 12). Il gestionale calcola lo stato:

| Stato | Quando |
|---|---|
| **Oltre 70 anni: tutelato fino alla verifica** | anno di esecuzione più vecchio di 70 anni, verifica non chiesta |
| **Verifica in corso** | la richiesta è stata presentata alla Soprintendenza |
| **Bene culturale dichiarato** | la verifica ha riconosciuto l'interesse |
| **Non soggetto a tutela** | meno di 70 anni, autore vivente o interesse escluso |
| **Da datare** | manca l'anno: non si sa |

Per verifica in corso, dichiarazione o esclusione si annotano gli **estremi** (protocollo o
provvedimento) e la data.

**Prestiti e uscite.** Per un cimelio tutelato o in attesa di verifica, quando si registra un
**prestito** (anche per una mostra o una cerimonia), una **vendita**, una **donazione** o una
**dismissione**, il gestionale chiede gli **estremi dell'autorizzazione** della Soprintendenza (art. 48
per prestiti ed esposizioni, art. 56 per le alienazioni) o il motivo per cui non serve. Il gestionale
non decide se l'autorizzazione serve: chiede di annotarlo. Smarrimenti e furti non chiedono nulla.

Per ogni prestito si stampa il **verbale di prestito** (dallo storico del bene, «verbale»): bene,
condizioni alla consegna, a chi, motivo, restituzione prevista, autorizzazione, firme, e lo spazio
per la restituzione. Vale per tutti i beni, non solo per i cimeli.

## Armi storiche o disattivate

Se il cimelio è un'arma (antica o storica, disattivata, altra o parte d'arma) si annotano gli
**estremi della denuncia** di detenzione o del **certificato di disattivazione** del Banco nazionale di
prova (se mancano, scrivere «da regolarizzare»). La **custodia** (dove e come è conservata) è
riservata: la vedono solo gli operatori che gestiscono i cimeli, non compare mai nella scheda pubblica
né nel catalogo. Gli obblighi li stabilisce l'autorità di pubblica sicurezza, non il gestionale.

## Elenco e registro

**Cimeli** nel menu mostra i cimeli nel patrimonio con datazione, stato della tutela e numero di foto.
Si cerca per nome, datazione, persona o storia e si filtra: tutelati o da verificare, da datare, armi,
nel catalogo. **Registro PDF** stampa l'elenco filtrato con provenienza, iscrizioni, tutela e armi.

## Catalogo pubblico

All'indirizzo **`/cimeli/`** dell'installazione c'è il **catalogo** dei cimeli, senza accesso. Un
cimelio compare se ha la **scheda pubblica** attiva (modifica del bene) e la casella **«nel catalogo»**
nella scheda del cimelio. Il catalogo e la scheda pubblica (QR) mostrano nome, categoria, datazione,
autore, appartenuto a, materiali, dimensioni, testo pubblico e le foto pubbliche: **mai** valore,
ubicazione, storia interna, dati della tutela o delle armi. Il collegamento si può mettere sul sito
dell'associazione.

### Sul sito WordPress

Con il **connettore WordPress** (dalla versione 0.3.0) il catalogo compare direttamente nelle pagine
del sito, con la grafica del tema:

- `[ga_cimeli]` (o il blocco «Catalogo dei cimeli») mostra l'elenco per categoria; cliccando un
  cimelio si apre la sua **scheda** nella stessa pagina. Con `categoria="Medaglie e decorazioni"`
  mostra una sola categoria.
- `[ga_cimelio id="…"]` (o il blocco «Scheda di un cimelio») mette la scheda di **un** cimelio dentro
  una pagina o un articolo; l'identificativo è quello della scheda pubblica (la parte finale
  dell'indirizzo del QR, `/beni/<identificativo>/`).
- `[ga_foto_cimelio id="c-…"]` (o il blocco «Foto di un cimelio») mette in una pagina **proprio
  quella foto**, per esempio il labaro in una pagina dedicata alla sua storia. Il codice si copia
  dalla scheda del cimelio nel gestionale o dall'elenco delle foto nelle impostazioni del plugin. Le
  altre opzioni sono:
  - `didascalia="no"` per non mostrarla, oppure un testo proprio al posto di quella del gestionale;
  - `allinea="sinistra|centro|destra"`, con il testo che scorre accanto;
  - `collegamento="nessuno"`, oppure un indirizzo, al posto della foto ingrandita.

Al collegamento del sito va dato l'ambito **`cimeli:lettura`** (*Sistema → Collegamenti*). Il sito
copia i dati e le foto pubblicate ogni 15 minuti (o con *Aggiorna ora*): i visitatori non toccano il
gestionale. Togliendo un cimelio dal catalogo, o una foto dalla pubblicazione, sparisce anche dal
sito al giro successivo.

## Chi può fare cosa

Chi consulta il Patrimonio vede i cimeli; chi inserisce e modifica i beni compila la scheda e gestisce
le foto. Vedi [Ruoli](ruoli.md).
