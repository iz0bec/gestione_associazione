<!--
******************************************************
* Progetto:    Gestione Associazione
* Autore:      Bartolomeo Santoro aka IZ0BEC
* Email:       info@iz0bec.info
* Descrizione: Istruzioni per Claude Code su questo repository
* Licenza:     CC0 1.0 Universal (pubblico dominio)
* SPDX-License-Identifier: CC0-1.0
******************************************************
-->

# CLAUDE.md — Gestione Associazione

Gestionale unico per associazioni (nato per una sezione ANCR) che unifica tre progetti esistenti:
`~/sviluppo/Protocollo_ANCR` (Node), `~/sviluppo/Gestione_Soci_v0` (Flask), `~/sviluppo/ANCR - Assemblee`
(Flask, repo `ANCR.git`). Analisi in `docs/analisi/analisi-e-finalita.md`, decisioni in
`docs/architettura/decisioni.md`, piano in `docs/roadmap.md`.

## Stack e comandi

Python 3.13 · Django 6.1 · PostgreSQL · HTMX · Tabler · uv.

```bash
uv sync
uv run python manage.py runserver
uv run pytest                                   # richiede PostgreSQL (DATABASE_URL in .env)
uv run ruff check . && uv run ruff format .
uv run python scripts/verifica_intestazioni.py
uv run python manage.py makemigrations --check --dry-run
```

DB di sviluppo: `compose.dev.yaml` (Docker, 127.0.0.1:55432) oppure cluster locale in `var/pgdata`
(PostgreSQL 17 Homebrew): `$(brew --prefix postgresql@17)/bin/pg_ctl -D var/pgdata -o "-p 55432 -k /tmp" -l var/postgres.log start`.

## Regole del progetto

- **Intestazione su ogni file sorgente** (py, sh, css, js, yaml, toml, md e template base):
  Progetto, Autore «Bartolomeo Santoro aka IZ0BEC», Email «info@iz0bec.info», Descrizione,
  Licenza «CC0 1.0 Universal (pubblico dominio)», `SPDX-License-Identifier: CC0-1.0`.
  Nei template che usano `{% extends %}` l'intestazione va DOPO `extends` (deve essere il primo tag).
- **Licenza CC0 1.0**: non introdurre codice copiato con licenze incompatibili; le librerie in
  `static/vendor` vanno elencate in `static/vendor/README.md` e `docs/sistema/licenze-terze-parti.md`.
- Testi, nomi di dominio, documentazione e commit in **italiano** (`Feat:`, `Fix:`, `Docs:`).
- Logica nei **servizi** (`apps/<modulo>/servizi.py`), viste sottili; operazioni rilevanti → `apps.core.audit.registra`.
- Ogni vista protetta con `apps.core.views.PermessoMixin` + `permission_required`; i permessi nuovi vanno
  assegnati ai ruoli in `apps/accounts/ruoli.py` (allineati a ogni `migrate`; un permesso inesistente fa fallire).
- Numeri progressivi **solo** con `apps.core.numerazione.prossimo_numero` dentro `transaction.atomic()`
  insieme al salvataggio del documento.
- Anagrafica unica: i moduli si collegano a `anagrafica.Soggetto`; i documenti ufficiali conservano anche
  il testo del mittente/destinatario al momento della registrazione.
- **CSP rigorosa**: niente `<script>` inline, `onclick`, `style=` nei template; comportamenti in
  `static/js/app.js` con attributi `data-*`; niente CDN. htmx con `allowEval=false`.
- Allegati in `MEDIA_ROOT` (mai serviti direttamente): download solo da viste con controllo permessi.
- Moduli: `{{ form }}` / `{{ campo.as_field_group }}` usano `templates/moduli/` e il filtro `con_stile`.
- Liste con ricerca HTMX: partial nel template (`{% partialdef nome inline %}`, vista che restituisce
  `"pagina.html#nome"` se `request.htmx`).
- Email: Django 6.1 usa `MAILERS` (le impostazioni `EMAIL_*` sono deprecate) — vedi `config/settings.py`.
- PDF: `apps.core.pdf.risposta_pdf(template, contesto, nome)`; i modelli estendono `pdf/base.html`
  e referenziano risorse solo come `risorsa:static/...` / `risorsa:media/...` (il fetcher rifiuta il resto).
- Soci: sequenze `libro_soci` (unica) e `ricevuta_quota` (annuale). Le **tessere sono fisiche, numerate dalla
  sede centrale**: lotti `LottoTessere` → `CartaTessera` (stato) → attribuite a `Tessera` (tesseramento annuale)
  con `servizi.attribuisci_carta`; mai generare numeri di tessera;
  operazioni solo da `apps/soci/servizi.py` (sollevano `OperazioneNonValida` con messaggio per l'utente).
- Modulo pubblico `/iscrizione/`: anti-spam in `DomandaPubblicaForm` (orologio in `_adesso()`, patchabile nei test).
- Protocollo: sequenza `protocollo` (annuale); registrazione solo con `servizi.registra_protocollo`;
  campi immutabili dopo la registrazione (si annulla); documenti solo aggiunti con `aggiungi_allegato`
  (nome su disco = impronta). Riservati: filtrare sempre con `Protocollo.objects.visibili_a(user)`.
  Spedizione per email/PEC solo con `protocollo.spedizioni` (`prepara_spedizione` → `spedisci`, coda in
  `invia_coda`): unica eccezione a `crea_invio`; ricevute PEC agganciate per `X-Riferimento-Message-ID`.
- Posta: tutta la configurazione in *Sistema → Servizi di posta* (`apps/core`): caselle IMAP
  (`protocollo.CasellaPosta`, solo lettura) e server SMTP (`core.ServizioInvio`, `apps/core/invio.py`: il
  «server generale» è il backend Django predefinito `invio.Backend`, il `.env` è solo la riserva).
  *Protocollo → Caselle* sceglie solo quali caselle usare (`attiva`).
- Comunicazioni: `Invio.servizio` (PEC → canale per destinatario, ricevute in `applica_ricevuta_pec`);
  Telegram solo da `apps/comunicazioni/telegram.py` (`_chiama` con urllib, comandi via `getUpdates` in
  `invia_coda`, collegamento con `link_invito`/`/start`). SMS e WhatsApp solo da
  `apps/comunicazioni/messaggi.py` (fornitori in `FORNITORI`, `ServizioMessaggi.attivo_per`, consegne in
  `ConsegnaMessaggio`; WhatsApp solo con `whatsapp_consenso_il`). Avvisi della posta agli utenti:
  `apps/protocollo/avvisi.py` (`Utente.avvisi_posta`, chiamato alla fine di `posta.scarica_tutte`).
- Download di file: `FileResponse` come allegato con `Content-Security-Policy: default-src 'none'; sandbox`.
- Segreti nel DB: `apps.core.cifratura.cifra/decifra` (chiave `CHIAVE_CIFRATURA`, mai nel DB).
- Lavori periodici: `manage.py pianificatore` (servizio) o i comandi singoli; devono essere rieseguibili.
- Organi: sequenze `riunione_<id organo>` (annuale), `verbale_<id>` (libro), `delibera_<id>` (annuale);
  verbale chiuso = immutabile (`servizi._controlla_aperto`); aventi diritto da `servizi.aventi_diritto`.
- Area personale dei soci (`apps/area`): accesso con collegamento monouso via email (`servizi.chiedi_accesso`,
  inviato direttamente come il recupero password: il link non deve finire nel registro degli invii),
  sessione propria (`area_soggetto`), mai utenti Django; viste pubbliche elencate in `test_coerenza_permessi`.
- Chat interna (`apps/chat`): solo utenti del gestionale con `chat.usa_chat` (a tutti i ruoli in `ruoli.py`);
  operazioni solo da `chat.servizi`; le viste caricano la conversazione con `servizi.conversazioni_di(user)`
  (404 a chi non partecipa, anche al superutente); mai il testo dei messaggi nel registro attività.
- Email: solo tramite `apps.comunicazioni.servizi.crea_invio` (bozza → `conferma` → coda `elabora_coda`);
  testi utente con segnaposto `{{ chiave }}` (`servizi.componi`, chiavi in `SEGNAPOSTO`), mai con il motore
  dei template. Finalità ≠ istituzionale ⇒ serve l'ultimo consenso prestato.
- Tesoreria: movimenti solo con `servizi.registra_movimento` (sequenza `prima_nota` annuale), esercizio
  chiuso = immutabile; le quote entrano con `servizi.registra_quota` (chiamata da `soci.servizi`).
- Traduzioni mancanti in Django: `locale/it/LC_MESSAGES/django.po` (ricompilare il `.mo` con `msgfmt`).
- Attrezzature e DPI = beni del Patrimonio in categoria `dpi=True` con `SchedaDPI` (`protezione=False`
  per le attrezzature non DPI: niente categoria I/II/III); servizi in `apps/patrimonio/dpi.py`.
- Patrimonio: inventario con sequenza `inventario`; beni mai cancellati (stato «uscito»); foto solo via
  `servizi.foto_ripulita`; schede pubbliche solo per token + `pubblico=True`, mai valori o ubicazioni.
- Utenti: operazioni solo da `apps/accounts/servizi.py` (password temporanea mostrata una volta, mai nel
  registro; niente superutenti dall'interfaccia); `ObblighiAccessoMiddleware` blocca chi deve cambiare
  password o configurare il secondo fattore richiesto dal ruolo (`PoliticaRuolo`).
- Importazione dai gestionali precedenti: `apps/migrazione` (`importa_gestionale`), anteprima in
  transazione annullata, `Origine` per la rieseguibilità; protocolli storici solo con
  `protocollo.servizi.registra_storico` (numero originale, sequenza allineata).
- Aiuto in linea: `apps/core/aiuto.py` mostra `docs/operativo/*.md` (pulsante ? della barra);
  la pagina di ogni sezione si sceglie in `PAGINE_PER_SEZIONE` (namespace o namespace:vista).
- Cimeli (`apps/cimeli`, modulo facoltativo spento di base): scheda `SchedaCimelio` dei beni con categoria
  `cimeli=True`; stato della tutela solo da `cimeli.servizi.stato_tutela` (70 anni, D.Lgs. 42/2004);
  `patrimonio.servizi.registra_uscita` chiama `controlla_uscita` (autorizzazione per i tutelati);
  custodia delle armi mai nelle pagine pubbliche; catalogo pubblico `/cimeli/`.
- Cinque per mille (`apps/cinquepermille`, modulo facoltativo spento di base): `Imputazione` = uscita di prima
  nota (anche in parte) su una macrovoce di `models.MACROVOCI`; regole e scadenze solo in `cinquepermille.servizi`.
- Servizio civile (`apps/serviziocivile`, modulo facoltativo spento di base): l'OLP vede solo i suoi operatori
  (`servizi.operatori_di(user)` nelle viste, 404 agli altri), dati riservati solo con `gestisci_scu`; limiti
  di orario, permessi e malattia scritti nel `Progetto` (mai costanti inventate); giornate solo da `servizi`.
  Area personale anche agli operatori **in servizio** (`scu.operatore_in_servizio`; `area.servizi.ammesso` chiude la sessione a fine servizio);
  richieste `Richiesta` con `scu.chiedi`/`scu.decidi`.
- Pratica RUNTS (`apps/runts`, modulo facoltativo spento di base): una sola `Pratica` (`servizi.pratica()`),
  requisiti solo calcolati in `servizi.requisiti` con la norma citata; prepara, non presenta (portale RUNTS).
- Raccolte fondi (`apps/raccolte`, modulo facoltativo spento di base): righe `Riga` = movimenti di prima nota
  attribuiti (mai modificati) o beni in natura; voci dello schema solo da `raccolte.models.VOCI` (Allegato 1
  DM 9/6/2022); operazioni solo da `raccolte.servizi`, raccolta chiusa = immutabile (si riapre con motivo).
- Scorte (`apps/magazzino`, modulo facoltativo spento di base): materiale di consumo, mai beni con
  numero di inventario; giacenze solo calcolate dai movimenti, operazioni solo da `magazzino.servizi`
  (mai cancellare: `annulla`); acquisti → proposta di prima nota registrata dalla tesoreria
  (`registra_in_prima_nota`/`aggancia_movimento`), mai il contrario; delegato al magazzino o, in
  mancanza, tesoriere (`servizi.responsabile`, firma `"magazzino|tesoriere"`). Quantità decimali.
  Nei servizi: materiale richiesto `ScortaRichiesta`/`ScortaModello`, consumi solo con
  `volontariato.consumi.registra`; DPI monouso → scorte solo con `magazzino.monouso.porta`.
- Documenti: modelli di stampa in `apps/documenti` (testi con segnaposto via `comunicazioni.servizi.componi`,
  HTML dell'utente neutralizzato prima del Markdown); stampa solo con `documenti.servizi.stampa`.
- Codice fiscale: calcolo, controllo e correzioni solo da `apps/anagrafica/codice_fiscale.py` (luoghi dalla
  libreria `python-codicefiscale`, indice in cache; mai bloccare il salvataggio per il nome: si segnala).
- Firme nei PDF: tag `{% load firme %}{% firme "presidente" "tesoriere?" "tesoriere|presidente" giorno=... %}`
  (`apps/organi/firme.py`: carica alla data del documento, vacante = senza nome); niente firme scritte a mano.
  `"rappresentante_legale"` = `RappresentanteLegale` (anche esterno; sezione → «tutta la struttura» →
  presidente → associazione), solo per gli atti del titolare del trattamento (GDPR); il resto firma il presidente.
- Domande da email: `soci.servizi.domanda_da_messaggio` (protocolla + domanda + modulo firmato, tutto o niente);
  recupero dati in `apps/soci/estrazione.py` (mai valori inventati); il modulo firmato della domanda passa al socio
  in `accogli_domanda`.
- Manuale di gestione documentale: `apps/protocollo/manuale.py` lo compone dalla configurazione reale
  (mai dati inventati: ciò che manca resta «[da indicare]»); l'adozione si protocolla con `manuale.adotta`.
- Ogni modulo nuovo: test, pagina in `docs/operativo/` (con voce in `PAGINE_PER_SEZIONE`), aggiornamento di `docs/sistema/` se servono
  configurazioni, voce in `CHANGELOG.md`, tabella ruoli in `docs/operativo/ruoli.md`.

## Pubblicazione

- Remote: GitLab personale `https://mygitlab.iz0bec.info/sbart64/gestione_associazione` (pubblico), ramo `main`, tag `vX.Y.Z-rc.N`.
- Produzione: `192.168.0.34` (Debian 13), installata con `scripts/installa.sh --porta 8003` in
  `/opt/gestione-associazione`, dati in `/var/lib/gestione-associazione`, servizi `gestione-associazione`
  e `gestione-associazione-pianificatore`. Pubblica su **https://gesfedpzmt.iz0bec.info** tramite il Nginx Proxy Manager
  di `192.168.0.26` (`.env`: `HTTPS=true`, `PROXY_COUNT=1`, `PROXY_FIDATI=192.168.0.26,192.168.0.34`;
  l'NPM locale serve `gesfedpzmt.iz0bec.lan` in http, dove con HTTPS=true non si può accedere). Sullo stesso host gira il Protocollo ANCR (8002) e altri servizi:
  non toccarli. È produzione: niente reset o ripristini senza conferma esplicita.
- **GitHub** (pubblico, copia con la stessa storia): `https://github.com/iz0bec/gestione_associazione`,
  remote `github` (accesso con `gh`, account iz0bec). A ogni release: `git push github main` e il tag,
  poi `gh release create vX --prerelease` con le note del CHANGELOG (le rc sono «anteprima»).
  Dalla 1.0.0 le release su GitHub sono stabili (non pre-release), con il manuale PDF allegato.
  A ogni release aggiornare anche `softwareVersion` e `releaseDate` in `publiccode.yml` (catalogo del riuso).

## Stato

Fase 0 completata (fondamenta + anagrafica). Fase 1: **Soci e tesseramento** completato
(`apps/soci`), **Protocollo** (`apps/protocollo`), **Organi sociali** (`apps/organi`), **Comunicazioni e
anniversari** (`apps/comunicazioni`), **Tesoreria** (`apps/tesoreria`), **Patrimonio** (`apps/patrimonio`), configurazione guidata (`apps/core/configurazione.py`), aspetto
(`apps/core/aspetto.py`, CSS servito da `/aspetto.css`), sezioni (`apps/soci/sezioni.py`: filtrare
sempre soci/tessere/carte/domande con `sezioni.filtra()` nelle viste), listino annuale, importazione dal
registro nazionale (`apps/soci/importazione.py`; gli estratti reali stanno in `tmp/`, mai versionati).
Roadmap fase 1 completata. Fatti: modelli di stampa (`apps/documenti`), import dai tre gestionali (`apps/migrazione`), installer su host, gestione utenti (`apps/accounts`, `/sistema/utenti/`).
