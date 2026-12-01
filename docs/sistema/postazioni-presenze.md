<!--
******************************************************
* Progetto:    Gestione Associazione
* Autore:      Bartolomeo Santoro aka IZ0BEC
* Email:       info@iz0bec.info
* Descrizione: Come realizzare una postazione delle presenze: app desktop, app web per
*              smartphone, terminale ESP32 da costruire (materiali, schema, firmware,
*              contenitore da stampare in 3D), lettore su Raspberry Pi
* Licenza:     CC0 1.0 Universal (pubblico dominio)
* SPDX-License-Identifier: CC0-1.0
******************************************************
-->

# Postazioni delle presenze: come realizzarle

Una **postazione** è il punto in cui i volontari registrano entrata e uscita (*Presenze →
Postazioni e lettori*). Oltre al «Timbra dal banco» del gestionale, che non richiede nulla, ci sono
quattro modi di realizzarne una. Tutti parlano con il gestionale attraverso l'API v1 (richieste
firmate, codici dei badge cifrati, coda quando manca la rete) e sono software libero nel pubblico
dominio, come il gestionale.

| Postazione | Per chi | Cosa serve | Dove si trova |
|---|---|---|---|
| **App desktop** | operatore al banco della segreteria; prove della funzione presenze | un PC Windows, macOS o Linux; facoltativo un lettore di badge USB | [presenze-associazione](https://github.com/iz0bec/presenze-associazione), release |
| **App web** | smartphone o tablet all'ingresso; **foglio presenze delle assemblee** | un PC Linux o un container sempre acceso in rete locale | stesso progetto, cartella `web/` |
| **Terminale ESP32** | ingresso della sede, a parete o sul tavolo, senza PC | componenti da circa 30-40 €, stampa 3D, un saldatore | stesso progetto, cartelle `esp32/` e `contenitore/` |
| **Lettore su Raspberry Pi** | lettore di badge RFID/NFC o QR automatico | Raspberry Pi e lettore USB (40-90 €) | nel gestionale: [Lettori di badge](lettori-presenze.md) |

Il progetto delle postazioni è **[github.com/iz0bec/presenze-associazione](https://github.com/iz0bec/presenze-associazione)**:
le **release** contengono i programmi già pronti (desktop per i tre sistemi, firmware dell'ESP32,
app web) e le guide sono nella cartella `docs/`.

## 1. Nel gestionale (vale per tutte)

1. *Sistema → API → Nuovo invito*: tipo **Integrazione esterna**, ambito **Presenze: invio delle
   letture dei badge**. Per l'app web che gestisce anche le assemblee si aggiunge **Riunioni: foglio
   presenze** (contiene i nomi dei soci: il gestionale chiede la conferma sul trattamento dei dati).
   Il codice d'invito si vede una volta e vale 24 ore.
2. Sulla postazione si usa l'invito: compare l'**impronta** (otto gruppi di quattro caratteri).
3. Nella scheda della controparte si **confronta l'impronta** e si **attiva** il collegamento.
   Finché non è attivo, la postazione riceve «Controparte in prova» e tiene le letture in coda.
4. *Presenze → Postazioni e lettori*: si crea la **postazione** e si sceglie il collegamento. Sezione
   vuota = **tutta la federazione** (le presenze vanno nella sezione di ciascun socio).

Ogni postazione è un collegamento a sé: se un dispositivo si perde, si revoca solo quello.

Per riservatezza le postazioni non ricevono l'elenco delle persone: si registra con il **numero
del badge**, oppure con il numero della tessera dell'anno o il QR della tessera digitale se
*Presenze → Impostazioni* lo ammette, e il gestionale risponde con il nome per conferma («Ciao Mario:
entrata alle 9:02»).

## 2. App desktop

- **Scaricare** dalla [pagina delle release](https://github.com/iz0bec/presenze-associazione/releases)
  l'archivio del proprio sistema: Windows (`presenze.exe`; al primo avvio SmartScreen: «Ulteriori
  informazioni» → «Esegui comunque»), macOS (`Presenze.app` in Applicazioni; la prima volta
  Impostazioni di Sistema → Privacy e sicurezza → «Apri comunque»), Linux.
- **Collegamento**: indirizzo del gestionale, nome del computer, codice d'invito, **Abbina**; poi i
  passi del paragrafo 1.
- **Registrare**: numero del badge o della tessera (scritto, o letto da un lettore USB «a
  tastiera»), poi **ENTRATA (F1)**, **USCITA (F2)** o **AUTOMATICO (Invio)**; si può indicare
  un'ora di oggi diversa da adesso.
- Comprende `presenze-riga`, la stessa cosa da riga di comando.

Guida completa: [desktop.md](https://github.com/iz0bec/presenze-associazione/blob/main/docs/desktop.md).

## 3. App web (smartphone, tablet, PC remoto)

Un piccolo server da installare su un PC Linux o in un container della sede; si usa dal browser
dello smartphone, protetto da **PIN** e in **HTTPS**:

```bash
docker run -d --name presenze-web --restart unless-stopped -p 8443:8443 \
  -v presenze-dati:/dati -e TZ=Europe/Rome ghcr.io/iz0bec/presenze-web:latest
docker logs presenze-web    # PIN creato al primo avvio e impronta del certificato
```

Poi `https://<indirizzo-del-pc>:8443/` dallo smartphone (confrontando l'impronta del certificato la
prima volta), PIN, pagina **Collegamento** con l'invito. Oltre alle timbrature tiene il **foglio
presenze delle riunioni**: assemblea con il suo numero, spunte, deleghe, badge all'ingresso,
quorum e **convalida**, che si riapre dal gestionale (*Organi → riunione → Foglio presenze*).
Fuori dalla rete locale è meglio passare da una VPN che aprire la porta su internet.

![L'app web sullo smartphone: badge o numero di tessera, ENTRATA, USCITA o automatico, ultime letture (dati di prova)](immagini/postazione-web.jpg)

Guida completa: [web.md](https://github.com/iz0bec/presenze-associazione/blob/main/docs/web.md).

## 4. Terminale ESP32 da costruire

Un terminale da parete con display, tastiera e tre pulsanti rapidi, che funziona senza PC.

![Il terminale sul supporto da tavolo: display, pulsanti ENTRATA, USCITA e BADGE, tastiera a membrana (immagine del progetto 3D)](immagini/postazione-terminale.jpg)

### Materiali

| Componente | Esempio |
|---|---|
| Scheda | **ESP32-S3-DevKitC-1** (N8 o N8R8, 8 MB di flash) |
| Display | OLED **SSD1306 0,96" 128×64 I²C** |
| Tastiera | **4×4 a membrana** adesiva |
| Pulsanti | 3 pulsanti da pannello Ø 12 mm normalmente aperti: **ENTRATA**, **USCITA**, **BADGE** |
| Cicalino | attivo, con transistor NPN e resistenza (facoltativo) |
| Minuteria | 4 inserti a caldo M3, 4 viti M3 × 20, cavi Dupont, cavo e alimentatore USB-C 5 V |
| Batteria tampone (facoltativa) | LiPo piatta **102050** con protezione, modulo di carica USB-C tipo **IP5306**, interruttore a levetta **MTS-102** |

La **[distinta dei materiali](https://github.com/iz0bec/presenze-associazione/blob/main/docs/distinta-materiali.pdf)**
(PDF) ha prezzi e fornitori (Amazon.it, AliExpress, Temu) e la guida completa alla realizzazione,
dalla stampa al collaudo.

### Collegamenti

| Funzione | GPIO della DevKitC-1 |
|---|---|
| OLED SDA / SCL | 8 / 9 (più 3,3 V e GND) |
| Tastiera righe 1-4 | 4, 5, 6, 7 |
| Tastiera colonne 1-4 | 15, 16, 17, 18 |
| Pulsanti ENTRATA / USCITA / BADGE | 10 / 11 / 12 (l'altro capo a GND) |
| Cicalino (base del transistor) | 13 |

Schema completo con i pin del connettore: [schema-elettrico.pdf](https://github.com/iz0bec/presenze-associazione/blob/main/docs/schema-elettrico.pdf).

### Contenitore stampato in 3D

Nella cartella [`contenitore/`](https://github.com/iz0bec/presenze-associazione/tree/main/contenitore):
**frontale** (finestra del display, fori dei pulsanti, scritte incise, sede della tastiera),
**guscio posteriore** (supporti dell'ESP32, asole a chiave per il muro, uscita del cavo USB) e
**supporto da tavolo** inclinato di 30°, che aggancia il terminale alle stesse asole con due perni stampati a parte e infilati a pressione. Misure esterne 81,6 × 141,5 × 28,8 mm.

- STL già orientati sul piatto, stampa FDM in PLA o PETG senza supporti; per la Bambu Lab P1S c'è
  anche il progetto `frontale.3mf`.
- Il progetto parametrico (Mitcad) e lo STEP per Fusion 360 o altri CAD permettono di adattare le
  quote ai moduli comprati: conviene **verificare col calibro** display, pulsanti e altezza dell'ESP32
  prima della stampa definitiva.
- Chiusura con 4 viti M3 negli inserti a caldo del frontale.

![Frontale e guscio posteriore, con l'uscita del cavo USB](immagini/postazione-terminale-esploso.jpg)

![L'interno del guscio: torrette delle viti e supporti dell'ESP32](immagini/postazione-terminale-interno.jpg)

![Il retro: asole a chiave per appenderlo al muro](immagini/postazione-terminale-retro.jpg)

### Firmware

Dalla release, file `presenze-esp32-….zip`, con `espflash` (`cargo install espflash`) e la porta USB
«UART» della scheda:

```bash
espflash write-bin 0x0 presenze-esp32-completo-0x0.bin       # prima installazione
espflash write-bin 0x50000 presenze-esp32-app-0x50000.bin    # aggiornamenti (la configurazione resta)
```

### Configurazione (una volta, dalla console USB a 115200)

```text
wifi NomeRete PasswordRete
gestionale https://gestionale.example.org
nome Ingresso sede
abbina ga1-…            → impronta da confrontare (paragrafo 1)
postazioni              → elenco delle postazioni legate al terminale
postazione sede-ingresso
prova
```

Con una CA interna: comando `ca`, si incolla il certificato PEM, riga vuota, riavvio.

### Uso

```text
 1 2 3 A      A = entrata    B = uscita
 4 5 6 B      C = annulla    D = cifre / lettere (2 = A B C, come sul telefono)
 7 8 9 C      * = cancella   # = conferma
 * 0 # D
```

**ENTRATA** o **USCITA** (o A / B), numero del badge, **#**. **BADGE** o una cifra a riposo =
automatico. Il display mostra l'esito e il cicalino suona; senza rete la lettura resta in coda
(«Senza rete - coda N») e parte appena il Wi-Fi torna.

Guida completa: [esp32.md](https://github.com/iz0bec/presenze-associazione/blob/main/docs/esp32.md).

## 5. Lettore su Raspberry Pi

Per un lettore di badge automatico (RFID/NFC o QR) senza operatore: vedi
[Lettori di badge per le presenze](lettori-presenze.md), con il programma di riferimento contenuto nel
gestionale.

## Dopo

Le timbrature compaiono in *Presenze → Oggi*; ogni entrata e uscita porta nel **registro** il nome
della postazione e del dispositivo da cui è arrivata ([Presenze](../operativo/presenze.md)).
