<!--
******************************************************
* Progetto:    Gestione Associazione
* Autore:      Bartolomeo Santoro aka IZ0BEC
* Email:       info@iz0bec.info
* Descrizione: Guida ai lettori di badge per le presenze: architettura, hardware, installazione
*              del programma di riferimento su Raspberry Pi, contratto dell'API, scrivere un
*              lettore proprio, sicurezza, privacy, problemi frequenti
* Licenza:     CC0 1.0 Universal (pubblico dominio)
* SPDX-License-Identifier: CC0-1.0
******************************************************
-->

# Lettori di badge per le presenze

> Per le altre postazioni (app desktop, app web per smartphone, terminale ESP32 da costruire) vedi
> [Postazioni delle presenze: come realizzarle](postazioni-presenze.md).

Il modulo **Presenze** (menu *Soci → Presenze*) registra entrate e uscite dei volontari. Le letture
arrivano dalla segreteria («Timbra dal banco») oppure da **dispositivi esterni**: lettori di badge
RFID/NFC, lettori di codici a barre o QR, marcatempo. Questi dispositivi parlano con il gestionale
attraverso l'**API v1**, la stessa usata fra le installazioni: ogni richiesta è **firmata** e i codici
dei badge viaggiano **cifrati**.

Il progetto contiene un **programma di riferimento** già funzionante,
[`integrazioni/lettore-presenze`](../../integrazioni/lettore-presenze/), che trasforma un piccolo
computer (per esempio un Raspberry Pi) con un lettore USB in un lettore di presenze completo. Si può
usare così com'è, oppure come esempio per scrivere un lettore in un altro linguaggio o per collegare
un apparecchio commerciale.

## 1. Come funziona

```
 badge ──▶ lettore USB ──▶ computerino con lettore.py ──(HTTPS, firmato e cifrato)──▶ gestionale
           (si comporta    (coda locale se manca la rete)                              /api/v1/presenze/timbrature
            da tastiera)
```

1. Il lettore USB legge il badge e «scrive» il codice come una tastiera, seguito da Invio.
2. `lettore.py` mette la lettura in una **coda locale** (SQLite) con l'ora esatta e un identificativo
   univoco, e prova subito a inviarla.
3. Il gestionale riconosce la persona, decide se è un'**entrata** o un'**uscita** (se dentro: uscita;
   altrimenti entrata), registra e risponde con un messaggio da mostrare («Ciao Mario: entrata alle
   9:02»).
4. Se la rete manca, la lettura resta in coda e parte appena possibile **con la sua ora originale**
   (fino a 7 giorni). Una lettura rimandata non viene mai registrata due volte.

Che cosa vale come badge (*Presenze → Impostazioni*):

- i **badge registrati** in *Presenze → Badge* (portachiavi o tessere RFID/NFC, cartellini con codice
  a barre…);
- se ammesso, anche il **numero della tessera dell'anno** e il **QR della tessera digitale**: un
  lettore di QR all'ingresso funziona senza distribuire badge, con la tessera stampata o sul telefono.

Un badge sconosciuto non si perde: compare in *Presenze → Oggi* fra i «badge letti ma sconosciuti»,
con il pulsante **Assegna**.

## 2. Hardware

| Soluzione | Cosa serve | Costo indicativo | Note |
|---|---|---|---|
| **Raspberry Pi + lettore RFID/NFC USB** (consigliata) | Raspberry Pi Zero 2 W, 3 o 4 con alimentatore e scheda microSD; lettore USB «a emulazione di tastiera» (HID) | 40–90 € | 125 kHz (EM4100) o 13,56 MHz (MIFARE, legge l'UID). Il lettore emette un bip: conferma sufficiente anche senza schermo |
| **Raspberry Pi + lettore di codici a barre/QR 2D USB** | come sopra, con lettore 2D (anche da banco, a presentazione) | 50–100 € | Legge tessere con codice a barre e il **QR della tessera digitale** dal telefono |
| **Computer già presente** (PC della sede, mini PC) | Il lettore USB e Python 3.10+ | 15–60 € | Stesso programma; su Windows si avvia `ascolta` in una finestra |
| **Più punti di lettura** | Un computer per punto, oppure un unico computer con più lettori | — | Ogni punto è una **postazione** (es. «Ingresso», «Magazzino») |
| **Marcatempo commerciale** | Un piccolo adattatore che legge i dati dall'apparecchio (esportazione o sua API) e li invia con `Lettore.leggi()` | — | Il gestionale accetta letture con l'ora originale |

Un consiglio pratico: scegliere lettori USB **HID / emulazione di tastiera**, senza driver. Si provano
collegandoli a un PC e aprendo un editor di testo: avvicinando il badge deve comparire il codice.

Per un dispositivo autonomo con microcontrollore (es. ESP32 con modulo RC522/PN532) conviene la stessa
struttura: il microcontrollore manda il codice in rete locale a un Raspberry Pi che usa `lettore.py`
come libreria. Implementare direttamente firma Ed25519 e cifratura X25519 su un microcontrollore è
possibile ma più impegnativo (paragrafo 6).

## 3. Installazione su Raspberry Pi

Si prepara il Raspberry Pi con **Raspberry Pi OS Lite** (64 bit), rete (cavo o Wi‑Fi) e ora
automatica (NTP, attiva di norma: `timedatectl` deve dire `System clock synchronized: yes`). L'orologio
conta: una lettura più di 5 minuti «nel futuro» viene rifiutata.

```bash
sudo apt install -y python3-venv
sudo useradd --system --create-home --home-dir /var/lib/lettore-presenze lettore
sudo mkdir -p /opt/lettore-presenze
# copiare in /opt/lettore-presenze il contenuto di integrazioni/lettore-presenze
cd /opt/lettore-presenze
sudo python3 -m venv .venv && sudo .venv/bin/pip install -r requirements.txt
sudo chown -R lettore: /var/lib/lettore-presenze
```

### Abbinamento (una volta sola)

1. **Nel gestionale**, l'amministratore apre *Sistema → API*, **Nuovo invito**: tipo **Integrazione
   esterna**, nome (es. «Lettore ingresso sede»), ambito **Presenze: invio delle letture dei badge**.
   Copia il codice d'invito: si vede una volta sola e vale 24 ore.
2. **Sul Raspberry Pi**:

   ```bash
   cd /opt/lettore-presenze
   sudo -u lettore LETTORE_CARTELLA=/var/lib/lettore-presenze .venv/bin/python lettore.py \
       inizializza --url https://gestionale.example.org --nome "Lettore ingresso sede"
   sudo -u lettore LETTORE_CARTELLA=/var/lib/lettore-presenze .venv/bin/python lettore.py \
       abbina --invito ga1-…
   ```

   `abbina` stampa l'**impronta**: otto gruppi di quattro caratteri.
3. **Nel gestionale**, nella scheda della controparte appena comparsa, si confronta l'impronta con
   quella del Raspberry Pi (a voce o sullo schermo) e si **attiva** il collegamento.
4. In *Presenze → Postazioni e lettori* si crea la **postazione** (es. codice `sede-ingresso`),
   scegliendo come lettore il collegamento appena attivato. Il modo «Automatico» va bene quasi sempre;
   «Solo entrate» e «Solo uscite» servono quando ci sono due lettori distinti.
5. Prova dal Raspberry Pi:

   ```bash
   … lettore.py prova         # firma, orologio, stato del collegamento
   … lettore.py postazioni    # deve elencare sede-ingresso
   … lettore.py ascolta --postazione sede-ingresso
   ```

   In `ascolta` si può anche scrivere un codice a mano e premere Invio.

Se il gestionale usa una **CA interna** (vedi [HTTPS in rete interna](https-rete-interna.md)), in
`inizializza` si aggiunge `--ca /percorso/ca.pem`. `http://` è ammesso solo con `--consenti-http`, per
prove: firma e cifratura restano attive, ma è sempre meglio HTTPS.

### Avvio automatico

Il file [`lettore-presenze.service`](../../integrazioni/lettore-presenze/lettore-presenze.service) fa
partire il programma all'accensione e lo riavvia se si ferma. Legge dalla console `tty1`, dove
«scrive» il lettore USB: la console non deve avere un accesso automatico.

```bash
sudo cp lettore-presenze.service /etc/systemd/system/
# adattare --postazione nel file, poi:
sudo systemctl daemon-reload && sudo systemctl enable --now lettore-presenze
journalctl -u lettore-presenze -f
```

I messaggi («Ciao Mario: entrata alle 9:02») compaiono sulla console: con un piccolo schermo HDMI il
volontario li vede. Senza schermo basta il bip del lettore. Le letture rimaste in coda partono a
ogni lettura successiva e comunque ogni minuto.

## 4. Il contratto dell'API

Tutto è descritto in [`docs/api/openapi.yaml`](../api/openapi.yaml) (tag `presenze`) e nella
[guida per chi integra](../api/README.md). In sintesi:

**`GET /api/v1/presenze/postazioni`**: le postazioni legate al lettore.

**`POST /api/v1/presenze/timbrature`**: corpo **cifrato** (JWE, `application/jose`) con
l'intestazione `Idempotency-Key`. Contenuto prima della cifratura:

```json
{"timbrature": [
  {"id_locale": "0f3c9a6e2b8d4f1c9e7a5b3d1f0e2c4a", "badge": "04A21F7B",
   "momento": "2026-11-29T09:02:13+01:00", "verso": "automatico", "postazione": "sede-ingresso"}
]}
```

Risposta (cifrata), un esito per lettura:

```json
{"esiti": [
  {"id_locale": "0f3c9a6e…", "esito": "registrata", "verso": "entrata",
   "nome": "Mario", "messaggio": "Ciao Mario: entrata alle 09:02"}
]}
```

| Esito | Significato | Cosa fa il lettore |
|---|---|---|
| `registrata` | Entrata o uscita registrata | Mostra `messaggio`, toglie dalla coda |
| `doppia` | Lettura ripetuta entro 90 secondi, o entrata di chi è già dentro | Mostra `messaggio`, toglie dalla coda |
| `badge_sconosciuto` | Nessuna persona con quel codice | «Rivolgiti alla segreteria», toglie dalla coda |
| `rifiutata` | Dati non validi (orologio, postazione, campi) | Mostra `motivo`, toglie dalla coda, controlla configurazione e orologio |
| `gia_ricevuta` | Lettura già arrivata prima (stesso `id_locale`) | Toglie dalla coda |

Regole: da 1 a 200 letture per richiesta; `id_locale` da 8 a 64 caratteri, univoco per ogni lettura;
`momento` con il fuso orario, non oltre 5 minuti nel futuro né più vecchio di 7 giorni; `verso` è
`automatico` (predefinito), `entrata` o `uscita`; `postazione` si può omettere se il lettore ne ha
una sola. Errori dell'intera richiesta (Problem Details): `401`/`403` firma, collegamento o ambito;
`415` corpo non cifrato; `422` lotto non valido o nessuna postazione legata al lettore.

### Riunioni: il foglio presenze da un dispositivo

Con l'ambito **`riunioni:presenze`** (dati personali: l'amministratore lo conferma creando
l'invito) un dispositivo all'ingresso tiene il foglio presenze delle riunioni degli organi,
per esempio l'assemblea dei soci. Vede le riunioni **convocate** da ieri a fra 14 giorni, finché il
verbale è aperto:

- con una postazione di **tutta la federazione** (postazione senza sezione): tutte le riunioni,
  della federazione e di ogni sezione;
- con postazioni di sezione: quelle degli organi delle sue sezioni (in un'associazione con una sola
  sezione anche quelle degli organi dell'associazione).

La postazione senza sezione serve anche per le timbrature di tutta la federazione: ogni presenza va
nella sezione del socio che timbra. La sceglie solo chi non è limitato ad alcune sezioni.

| Chiamata | Cosa fa |
|---|---|
| `GET /api/v1/riunioni` | Elenco con `titolo`, `numero`/`anno` (es. assemblea n. 2/2026), `assemblea`, convocazioni, `max_deleghe` |
| `GET /api/v1/riunioni/{id}/presenze` | Foglio presenze **cifrato**: aventi diritto, stato, delegato, quorum di prima e seconda convocazione (lo prepara se manca) |
| `POST /api/v1/riunioni/{id}/presenze` | `{"modifiche": [{"presenza", "stato", "delegato"}]}`: tutte o nessuna |
| `POST /api/v1/riunioni/{id}/badge` | `{"badge"}`: segna presente chi legge il badge (`registrata`, `gia_presente`, `non_avente_diritto`, `badge_sconosciuto`) |
| `POST /api/v1/riunioni/{id}/convalida` | Convalida il foglio: poi non si modifica più |

Le POST sono cifrate e vogliono `Idempotency-Key`. Il foglio convalidato si riapre dal gestionale
(Organi → riunione → Foglio presenze → **Riapri il foglio presenze**), dove si può anche convalidare.
`lettore.py` ha i metodi `riunioni()`, `foglio()`, `segna()`, `badge_riunione()` e `convalida()`.

## 5. Usare `lettore.py` come libreria

```python
from lettore import Lettore

lettore = Lettore("/var/lib/lettore-presenze")
esito = lettore.leggi("04A21F7B", postazione="sede-ingresso")  # ora attuale
esito = lettore.leggi("04A21F7B", momento=datetime_con_fuso)  # lettura storica
lettore.invia()  # svuota la coda
```

Così un adattatore (un marcatempo commerciale, un ESP32 che manda i codici in rete locale, un'app)
riusa firma, cifratura e coda senza riscriverle.

## 6. Scrivere un lettore in un altro linguaggio

Si segue il [kit per chi integra](../api/kit-integrazione.md): chiavi **Ed25519** (firma) e
**X25519** (cifratura) in un JWKS con `kid` = impronta RFC 7638; abbinamento con
`POST /api/v1/abbinamenti` (tipo `integrazione`); ogni richiesta firmata secondo RFC 9421
(componenti `@method`, `@path`, `@query`, `destinatario-istanza`, `content-digest`); corpo cifrato
come JWE compatto `ECDH-ES+A256KW` / `A256GCM` per la chiave `enc` del gestionale; risposta firmata
dal gestionale (da verificare) e cifrata per la chiave `enc` del lettore. Le implementazioni di
riferimento in Python sono `ga_api/firma.py` e `ga_api/jwe.py` (copie identiche di quelle del
gestionale). Il test `apps/presenze/tests/test_lettore.py` esegue l'intero percorso (abbinamento,
attivazione, letture, coda senza rete, ripetizioni) ed è un buon esempio di sequenza.

## 7. Sicurezza

- Ogni lettore è una **controparte** a sé, con le sue chiavi: se un dispositivo viene rubato o
  sostituito, si **revoca** in *Sistema → API* e se ne abbina uno nuovo.
- Le chiavi private stanno in `chiavi.json` (permessi 600) nella cartella del lettore, che deve
  essere leggibile solo dall'utente `lettore`.
- In *Sistema → API* si possono limitare gli **indirizzi IP** ammessi (es. la rete della sede).
- L'ambito `presenze:lettori` permette solo di inviare letture e leggere le proprie postazioni:
  nessun dato dei soci esce dal gestionale, salvo il nome di battesimo per il saluto (disattivabile
  in *Presenze → Impostazioni*).
- Ogni chiamata resta nel registro dell'API; ogni lettura, anche scartata, resta fra le timbrature.

## 8. Privacy

- Le presenze sono dati personali: i volontari vanno **informati** (informativa del trattamento) di
  cosa si registra e perché (organizzazione dei servizi, ore di volontariato, assicurazione).
- Il gestionale conserva l'ora di entrata e uscita e il punto di lettura, non altro. Il codice letto
  resta solo per i badge sconosciuti, per poterli assegnare.
- I badge RFID/NFC leggono solo un numero identificativo (UID): non contengono dati della persona.

## 9. Problemi frequenti

| Sintomo | Causa probabile | Rimedio |
|---|---|---|
| `rifiutata: «momento» nel futuro` | Orologio del lettore avanti | Attivare NTP (`timedatectl set-ntp true`) |
| `HTTP 403` | Collegamento non attivo, ambito mancante o IP non ammesso | Attivare in *Sistema → API*; controllare ambito e IP |
| `HTTP 422: Nessuna postazione attiva…` | Postazione non creata o non legata al lettore | *Presenze → Postazioni e lettori* |
| Letture ferme in coda (`stato`) | Rete o certificato | `lettore.py prova`; con CA interna usare `--ca` |
| `badge_sconosciuto` | Badge nuovo | *Presenze → Oggi* → Assegna |
| Il codice non arriva al programma | Il lettore «scrive» su un'altra console | Provare `ascolta` a mano su `tty1`; controllare il servizio |
