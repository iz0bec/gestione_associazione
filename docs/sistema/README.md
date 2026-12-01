<!--
******************************************************
* Progetto:    Gestione Associazione
* Autore:      Bartolomeo Santoro aka IZ0BEC
* Email:       info@iz0bec.info
* Descrizione: Indice del manuale di sistema
* Licenza:     CC0 1.0 Universal (pubblico dominio)
* SPDX-License-Identifier: CC0-1.0
******************************************************
-->

# Manuale di sistema

Per chi installa, configura e mantiene l'applicazione.

1. [Installazione](installazione.md) - Docker oppure server Linux con systemd
1a. [Requisiti e hosting](requisiti-e-hosting.md) - hardware per una associazione o una federazione (misure reali), VPS, dominio e DNS
1b. [HTTPS anche in rete interna](https-rete-interna.md) - guida passo passo: CA interna con step-ca o certificato autofirmato
2. [Configurazione](configurazione.md) - variabili d'ambiente (`.env`)
2b. [API di interoperabilità](api.md) - proxy, rete interna, impronte TLS; guida per chi integra in [`docs/api`](../api/README.md)
2c. [Lettori di badge per le presenze](lettori-presenze.md) - hardware, Raspberry Pi con il programma di riferimento, contratto, sicurezza e privacy
2c2. [Postazioni delle presenze: come realizzarle](postazioni-presenze.md) - app desktop, app web per smartphone, terminale ESP32 da costruire (materiali, schema, firmware, contenitore 3D)
2b2. [Connettore WordPress](connettore-wordpress.md) - plugin per il sito: domanda, contatti, eventi e articoli, organigramma, verifica tessera
2c. [Portale dei servizi](portale-servizi.md) - pagina comune generata dalle schede pubbliche delle installazioni
2d. [Ambiente dimostrativo](ambiente-dimostrativo.md) - installazione di prova con dati di fantasia, azzerata ogni mese
3. [Sicurezza](sicurezza.md) - misure adottate e raccomandazioni di esercizio
4. [Backup e ripristino](backup.md)
4b. [Importazione dai gestionali precedenti](importazione-gestionali.md) - Gestione Soci, Gestione Assemblee, Protocollo ANCR
5. [Aggiornamento](installazione.md#aggiornamento)
6. [Sviluppo](sviluppo.md) - ambiente locale, test, convenzioni
7. [Licenze di terze parti](licenze-terze-parti.md)
