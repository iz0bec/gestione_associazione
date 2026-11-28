<!--
******************************************************
* Progetto:    Gestione Associazione
* Autore:      Bartolomeo Santoro aka IZ0BEC
* Email:       info@iz0bec.info
* Descrizione: Assistente da terminale con Ollama e il connettore MCP
* Licenza:     CC0 1.0 Universal (pubblico dominio)
* SPDX-License-Identifier: CC0-1.0
******************************************************
-->

# assistente-ancr

Un modello **locale** di [Ollama](https://ollama.com) che consulta il gestionale attraverso il
**connettore MCP** (sola lettura, con i permessi del proprio token, senza dati personali dei soci).
Solo libreria standard di Python 3: niente da installare oltre a Ollama e a un modello che supporta
gli strumenti (provato con `qwen3.5`).

## Preparazione

1. Nel gestionale: *Progetti → Assistente (MCP)*, connettore **attivo** (amministratore) e un **token**
   personale (si vede una volta sola).
2. Copiare `assistente-ancr` in una cartella del `PATH` (per esempio `~/.local/bin`) e renderlo
   eseguibile.
3. Al primo avvio chiede indirizzo del gestionale, di Ollama, modello e token, e li salva in
   `~/.config/assistente-ancr.env` (permessi 600). Per cambiarli: `assistente-ancr --configura`.

Con un gestionale in rete interna con certificato della CA interna: `SSL_CERT_FILE=/percorso/ca.pem`.

## Uso

```bash
assistente-ancr                                   # conversazione: /nuova, /strumenti, /esci
assistente-ancr "Quali bandi aperti sono coerenti con le nostre finalità?"
```

Le chiamate agli strumenti compaiono in grigio (es. `→ consulto scheda_bando(id=3)`). Il gestionale
annota ogni chiamata nel registro attività. Le decisioni restano alle persone.
