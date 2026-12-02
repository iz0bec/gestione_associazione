<!--
******************************************************
* Progetto:    Gestione Associazione
* Autore:      Bartolomeo Santoro aka IZ0BEC
* Email:       info@iz0bec.info
* Descrizione: Manuale delle presenze: entrate e uscite dei volontari, timbratura dal banco,
*              lettori di badge, correzioni, ore di volontariato, badge e postazioni
* Licenza:     CC0 1.0 Universal (pubblico dominio)
* SPDX-License-Identifier: CC0-1.0
******************************************************
-->

# Presenze

**Soci → Presenze** registra **chi entra e chi esce** dalla sede o da un luogo di servizio: con un
**lettore di badge** all'ingresso oppure dal **banco della segreteria**. Ogni coppia entrata-uscita è
una **presenza** con la sua durata; le presenze diventano **ore di volontariato** (vedi
[Volontariato](volontariato.md)) senza doverle ricopiare.

Le schede in alto sono **Oggi**, **Elenco**, **Registro**, **Badge** e **Postazioni e lettori**.

## Oggi

- **Dentro ora**: chi è entrato e non è ancora uscito, da che ora e da quale postazione (e il
  servizio a cui partecipa, se c'è).
- **Letture di oggi**: ogni lettura con l'esito: *registrata*, *doppia* (la stessa persona entro 90
  secondi, o un'entrata di chi è già dentro: non conta due volte), *badge sconosciuto*, *rifiutata*.
- **Timbra dal banco**: per chi non ha il badge o l'ha dimenticato. Si sceglie la persona oppure si
  scrive il **codice** (badge, `anno-numero della tessera`); **Leggi il QR con la webcam** inquadra il
  QR delle presenze o della tessera digitale mostrato dal telefono e registra subito. «Automatico»
  registra l'entrata se la persona non è dentro, altrimenti l'uscita; si può indicare l'ora (anche
  passata).
- **Badge letti ma sconosciuti**: codici letti negli ultimi 30 giorni che non corrispondono a nessuno;
  **Assegna** li collega a una persona.
- Un avviso segnala le presenze **incomplete** da correggere.

## Eventi esterni e presenza dal telefono

Quando l'associazione partecipa a un evento fuori sede (per esempio su invito di un Comune), si crea
un **servizio dei volontari** con l'**invito protocollato** e le eventuali **ore di viaggio** (vedi
[Volontariato](volontariato.md)) e si iscrivono i partecipanti. Sul posto ognuno segna la presenza
in uno di questi modi:

- dall'**area personale** sul proprio telefono: mentre il servizio è in corso compare il riquadro
  **In servizio** con **Sono arrivato** e poi **Vado via** (la timbratura ha provenienza *Area
  personale*). Si può fare dall'inizio, con l'anticipo delle impostazioni, fino a due ore dopo la fine;
- dall'**app web** della postazione sul telefono del caposquadra, digitando il badge o leggendo il QR
  con la fotocamera;
- a cose fatte, dalla segreteria con **Timbra dal banco** e l'ora effettiva, o con il **foglio firme**.

Le presenze del servizio diventano ore quando la segreteria **conferma le presenze**.

## Presenze incomplete e correzioni

Una presenza è **incompleta** quando manca l'uscita (chi se ne dimentica: dopo la durata massima,
12 ore di norma, la notte la chiude come incompleta) o manca l'entrata (un'uscita senza entrata).
Dall'**Elenco** (filtro «Incompleta») si apre la presenza e si **corregge** con entrata, uscita e una
nota; oppure la si **annulla**. Chi corregge e quando resta registrato.

## Dalle presenze alle ore di volontariato

- **Presenze durante un servizio** (es. presidio del 4 novembre): l'entrata fino a un'ora prima
  dell'inizio aggancia la presenza al servizio della stessa sezione, e la persona risulta iscritta al
  servizio (anche se non lo era). Quando si **confermano le presenze del servizio**, sono già spuntati
  quelli che hanno timbrato, con le ore delle loro presenze.
- **Presenze fuori dai servizi** (es. un pomeriggio in sede a riordinare l'archivio): dall'**Elenco** si
  spuntano le presenze complete e **Registra come ore di volontariato**. Con l'impostazione «registra
  da sole le ore» lo fa il gestionale ogni notte.

Le ore sono arrotondate al quarto d'ora. Chi non è nel registro dei volontari ha le ore segnate come
occasionali (vedi [Volontariato](volontariato.md)).

## Registro delle presenze

**Registro** prepara il documento da stampare e conservare: si scelgono il periodo (di norma il mese)
e, se serve, sezione, postazione, persona o servizio, e il formato:

- **cronologico**: giorno per giorno, chi è entrato e uscito, ore, servizio e note;
- **per persona**: le presenze di ciascuno con il suo totale;
- **griglia del mese**: persone per righe, giorni per colonne, ore nelle caselle, totali.

Per ogni entrata e uscita il registro dice **da dove è arrivata**: dal **lettore** (nome del
dispositivo e postazione, es. «lettore «Terminale ingresso» · Ingresso della sede»), dal **banco
della segreteria** (con l'utente che l'ha registrata, anche dall'app desktop collegata come lettore)
oppure da una **correzione** (con chi l'ha fatta). **Registro in PDF** ha pagine numerate, totali e le
firme del segretario e del presidente; **CSV** porta gli stessi dati in un foglio di calcolo. Le
presenze **incomplete** sono evidenziate (nella griglia con «?»): conviene correggerle prima di
stampare il registro definitivo. Ogni esportazione resta nel registro attività.

## Badge

Un badge è qualsiasi cosa che il lettore sa leggere: portachiavi o tessera RFID/NFC, cartellino con
codice a barre. In **Badge** si assegna il codice a una persona (il codice si può «leggere» con il
lettore collegato al computer: si comporta come una tastiera) e si disattiva un badge perso.

**Badge predefinito dei soci.** Ogni socio attivo con la tessera attribuita ha già un badge: **anno e
numero della tessera**, per esempio `2026-001234` (anche `2026*001234`, per la tastiera del terminale
che non ha il trattino). L'anno evita i doppioni, perché i numeri delle tessere si ripetono negli
anni. Nella scheda del socio, accanto a ogni tessera, **QR** scarica l'immagine (JPG) da tenere sul
telefono e il pulsante PDF la versione stampabile; il socio la scarica da solo dall'**area
personale** (*QR presenze*). Il QR si legge con la webcam della segreteria o con l'app web delle
postazioni.

**Stampa dei badge in blocco** (*Badge → Stampa i badge*): un PDF con i badge di tutti i soci attivi
con la tessera dell'anno attribuita, eventualmente di una sola sezione, nell'identità visiva
dell'associazione e con lo stesso QR del telefono.

- **Fogli pretagliati A4** da 10 biglietti 85 × 54 mm (Avery C32011, Herma 4202 e simili): *solo
  fronte* (nome e QR sulla stessa faccia) o *fronte e retro* (duplex sul lato lungo: le pagine pari
  sono i retri, con le colonne ribaltate). Stampare al 100%; la prima volta su carta normale,
  sovrapporla al foglio controluce e correggere con i millimetri orizzontali e verticali.
- **Tipografia**: un biglietto per pagina, 85 × 54 mm più 3 mm di abbondanza, fronte e retro in pagine
  alternate.

Non servono badge per tutti: con l'impostazione «vale anche il numero della tessera dell'anno» il
lettore riconosce anche il **numero della tessera** dell'anno e il **QR della tessera digitale** (dal
telefono), se la tessera è valida.

## Postazioni e lettori

Una **postazione** è un punto in cui si timbra (es. «Ingresso della sede», «Magazzino»), con la sua
sezione e il modo: automatico, solo entrate o solo uscite. Una postazione può essere legata a un
**lettore** collegato al gestionale; la tabella mostra l'ultima lettura ricevuta, utile per accorgersi
di un lettore spento.

- **Realizzare una postazione** (app desktop, app web per smartphone, terminale ESP32 da costruire,
  lettore su Raspberry Pi): [Postazioni delle presenze: come realizzarle](../sistema/postazioni-presenze.md).
- **Collegare un lettore** al gestionale (invito, attivazione, prove):
  [Lettori di badge per le presenze](../sistema/lettori-presenze.md).

## Impostazioni

Presidente, Segretario, Amministratore: registrazione automatica delle ore, durata massima di una
presenza, minuti di anticipo per agganciare un servizio, tessere come badge, nome mostrato dal
lettore («Ciao Mario»), **presenza dall'area personale** (accesa di norma).
