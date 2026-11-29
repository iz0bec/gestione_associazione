<!--
******************************************************
* Progetto:    Gestione Associazione
* Autore:      Bartolomeo Santoro aka IZ0BEC
* Email:       info@iz0bec.info
* Descrizione: Presentazione del progetto
* Licenza:     CC0 1.0 Universal (pubblico dominio)
* SPDX-License-Identifier: CC0-1.0
******************************************************
-->
<p align="center">
  <img src="banner.png" width="100%" alt="Gestione Associazione">
</p>

# Gestione Associazione

Gestionale unico per associazioni ed Enti del Terzo Settore di piccole dimensioni:
anagrafica, soci e tesseramento, protocollo, organi sociali e verbali, comunicazioni,
tesoreria, patrimonio e progetti in un'unica applicazione web.

Nasce dall'unione di tre applicazioni usate da una sezione ANCR (Associazione Nazionale
Combattenti e Reduci): **Protocollo ANCR**, **Gestione Soci** e **Gestione Assemblee**.
L'analisi di partenza è in [docs/analisi/analisi-e-finalita.md](docs/analisi/analisi-e-finalita.md).

## Prova la demo

**[gestione-demo.iz0bec.info](https://gestione-demo.iz0bec.info)**: un'installazione completa con
dati di fantasia (l'«Associazione di Esempio»), da usare liberamente senza installare nulla.
Si entra con uno dei ruoli, tutti con la password `Demo-2026`:

| Utente | Ruolo | Da provare |
|---|---|---|
| `presidente` | Presidente | soci, domande di iscrizione, organi sociali, firme |
| `segretario` | Segretario | soci, protocollo, comunicazioni, verbali |
| `tesoriere` | Tesoriere | quote, prima nota, rendiconto |
| `protocollo` | Addetto protocollo | registro di protocollo e posta da protocollare |
| `sezione` | Presidente di sezione | i soci della sola sezione di Valleverde |
| `consigliere` | Consigliere | consultazione |
| `revisore` | Revisore | controllo dei conti |

I dati si azzerano il 1° di ogni mese e nessun messaggio (email, PEC, Telegram, SMS) parte davvero:
si può provare tutto, anche a sbagliare. Per avere una propria demo: [Ambiente
dimostrativo](docs/sistema/ambiente-dimostrativo.md).

## Stato

> Versione stabile: vedi le [release](https://github.com/iz0bec/gestione_associazione/releases)
> e il [CHANGELOG](CHANGELOG.md). Installazione su server Debian/Ubuntu o in
> un container LXC su Proxmox: vedi [Installazione](docs/sistema/installazione.md).
> Moduli disponibili: accesso con secondo fattore, ruoli, dati dell'organizzazione,
> registro attività, **anagrafica unica**, **soci e tesseramento** (libro soci, quote,
> ricevute, domande di iscrizione anche online), **protocollo** (registro, documenti,
> posta e PEC da protocollare, registri giornalieri), **organi sociali** (cariche,
> riunioni, presenze e deleghe, verbali e delibere), **comunicazioni e anniversari**
> (email con consensi, compleanni, onomastici, ricorrenze, anzianità, auguri automatici),
> **tesoreria** (prima nota, quote, rendiconto per cassa Modello D) e **patrimonio**
> (inventario, prestiti, schede pubbliche con QR, passaggio di consegne) e **progetti** (idee e
> necessità, bandi con requisiti e raccolta automatica, progettazione, candidatura, esecuzione e
> rendiconto, relazione al consiglio, connettore MCP facoltativo). Gli sviluppi sono nella
> [roadmap](docs/roadmap.md).

## Caratteristiche

- **Si lavora insieme, nello stesso momento**: la chat interna non è un'appendice ma uno
  strumento di lavoro comune. Si apre in un pannello accanto alla pagina (a tutto schermo sullo
  smartphone), mostra chi del direttivo è connesso ora e permette di aprire una **discussione legata
  alla scheda** che si ha davanti (un protocollo, un progetto, una riunione, un bando), visibile
  solo a chi può vedere quella scheda. Presidente e segretario decidono su un documento senza
  telefonate né email, e la discussione resta agganciata al documento. Vedi
  [Chat interna](docs/operativo/chat.md).
- **Il tempo dei volontari**: registro dei volontari conforme al Codice del Terzo settore,
  copertura assicurativa verificata da sola (per esempio soci tesserati), servizi e turni con le
  presenze, ore e attestati, numeri pronti per la relazione di missione; i soci possono iscriversi
  ai turni dall'area personale. Le **presenze** arrivano anche da **lettori di badge** (o dal QR
  della tessera digitale) collegati con l'API, con un programma di riferimento per Raspberry Pi.
- **Un'anagrafica per tutto**: la stessa persona è socio, mittente di un protocollo,
  partecipante a un'assemblea, senza archivi da riallineare.
- **Registri affidabili**: numerazioni annuali senza duplicati né buchi, registro
  delle attività non modificabile, storia delle modifiche di ogni scheda.
- **Sicurezza curata**: secondo fattore (app di autenticazione o passkey), blocco dei
  tentativi ripetuti, ruoli e permessi per funzione, Content Security Policy rigorosa,
  allegati mai pubblici. Vedi [Sicurezza](docs/sistema/sicurezza.md).
- **Interfaccia semplice**: ricerca istantanea, tema chiaro/scuro, utilizzabile da
  smartphone; nessuna risorsa caricata da Internet.
- **Privacy**: consensi per finalità con data e modalità, esportazioni registrate.
- **Protocollo con manuale di gestione**: numerazione non modificabile, annullamento
  motivato, impronte SHA-256, registro giornaliero, riservati; il **manuale di gestione
  documentale** sul modello delle Linee guida AgID si compone dalla configurazione reale e
  si adotta protocollandolo.

## Riuso

Essendo in pubblico dominio, il programma può essere adottato liberamente da qualsiasi
associazione, ente del Terzo Settore o ente pubblico che ne abbia bisogno, senza licenze né
autorizzazioni. È descritto nel file [`publiccode.yml`](publiccode.yml), lo standard del
**catalogo del riuso di Developers Italia** (AgID e Dipartimento per la trasformazione
digitale), dove l'autore intende pubblicarlo. Per gli enti tenuti al manuale di gestione
documentale il programma ne prepara la bozza; il manuale stesso indica cosa il sistema non
copre delle regole tecniche per le pubbliche amministrazioni (segnatura XML e interoperabilità
tra protocolli, conservazione digitale a norma).

## Tecnologie

Python 3.13 · Django 6.1 · PostgreSQL 15+ · HTMX · Tabler (Bootstrap 5) · WeasyPrint ·
django-allauth (MFA, passkey) · django-axes. Le motivazioni sono nel
[registro delle decisioni](docs/architettura/decisioni.md).

## Avvio rapido (sviluppo)

```bash
git clone <repository> gestione_associazione && cd gestione_associazione
uv sync                                        # dipendenze (https://docs.astral.sh/uv/)
docker compose -f compose.dev.yaml up -d      # PostgreSQL di sviluppo sulla porta 55432
cp .env.example .env                           # poi: SECRET_KEY, DATABASE_URL, DEBUG=true
uv run python manage.py migrate
uv run python manage.py createsuperuser
uv run python manage.py runserver
```

Dettagli in [Sviluppo](docs/sistema/sviluppo.md). Per l'installazione in produzione:
[Installazione](docs/sistema/installazione.md).

## Documentazione

| | |
|---|---|
| **Manuale operativo** (per chi usa l'applicazione) | [docs/operativo/](docs/operativo/README.md) |
| **Manuale operativo in PDF**, con le immagini (dati di esempio) | [docs/manuale/manuale-operativo.pdf](docs/manuale/manuale-operativo.pdf) |
| **Manuale di sistema** (installazione, configurazione, sicurezza, backup) | [docs/sistema/](docs/sistema/README.md) |
| Analisi e finalità | [docs/analisi/analisi-e-finalita.md](docs/analisi/analisi-e-finalita.md) |
| Decisioni di architettura | [docs/architettura/decisioni.md](docs/architettura/decisioni.md) |
| Roadmap | [docs/roadmap.md](docs/roadmap.md) |
| Novità per versione | [CHANGELOG.md](CHANGELOG.md) |

## Licenza

Il codice e la documentazione di questo progetto sono dedicati al **pubblico dominio**
con [CC0 1.0 Universal](LICENSE): chiunque può copiarli, modificarli, distribuirli e usarli,
anche a fini commerciali, senza chiedere permesso.

Le librerie di terze parti incluse o usate mantengono le proprie licenze
([elenco](docs/sistema/licenze-terze-parti.md)).

## Autore

Bartolomeo Santoro aka IZ0BEC · <info@iz0bec.info>
