<!--
******************************************************
* Progetto:    Gestione Associazione
* Autore:      Bartolomeo Santoro aka IZ0BEC
* Email:       info@iz0bec.info
* Descrizione: Lettore di badge per le presenze: presentazione e avvio rapido
* Licenza:     CC0 1.0 Universal (pubblico dominio)
* SPDX-License-Identifier: CC0-1.0
******************************************************
-->

# Lettore di badge per le presenze

Programma di riferimento che collega un lettore di badge (RFID/NFC, codici a barre, QR) alle
**Presenze** di Gestione Associazione tramite l'API v1: richieste firmate (RFC 9421), codici cifrati
(JWE), coda locale quando manca la rete. Autonomo: Python 3.10+ e la sola libreria `cryptography`.

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python lettore.py --cartella stato inizializza --url https://gestionale.example.org --nome "Ingresso"
.venv/bin/python lettore.py --cartella stato abbina --invito ga1-…   # invito da Sistema → API
#   confrontare l'impronta e attivare il collegamento nel gestionale; creare la postazione
.venv/bin/python lettore.py --cartella stato prova
.venv/bin/python lettore.py --cartella stato ascolta --postazione sede-ingresso
```

| File | Contenuto |
|---|---|
| `lettore.py` | il programma (comandi `inizializza`, `abbina`, `prova`, `postazioni`, `ascolta`, `invia`, `stato`) e la classe `Lettore` da usare come libreria |
| `ga_api/` | firma e cifratura dell'API: copie identiche di `apps/api/firma.py` e `apps/api/jwe.py` |
| `lettore-presenze.service` | avvio automatico con systemd (lettura dalla console `tty1`) |

Guida completa (hardware, installazione su Raspberry Pi, contratto, sicurezza, privacy):
[`docs/sistema/lettori-presenze.md`](../../docs/sistema/lettori-presenze.md).

Licenza: CC0 1.0 Universal (pubblico dominio).
