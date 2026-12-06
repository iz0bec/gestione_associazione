<!--
******************************************************
* Progetto:    Gestione Associazione
* Autore:      Bartolomeo Santoro aka IZ0BEC
* Email:       info@iz0bec.info
* Descrizione: Analisi (06/12/2026) per due funzioni facoltative future: Servizio civile universale
*              (progetti e gestione degli operatori volontari) e cinque per mille (rendicontazione)
* Licenza:     CC0 1.0 Universal (pubblico dominio)
* SPDX-License-Identifier: CC0-1.0
******************************************************
-->

# Servizio civile universale e cinque per mille: analisi

> **In sospeso (06/12/2026)**: è solo un'idea. Nessuno sviluppo finché non viene ripresa espressamente.

Sessione di analisi del 06/12/2026. Lo scopo è raccogliere le regole e le conseguenze operative per
le associazioni, così da trasformarle poi in innovazioni. Le due funzioni nascono **facoltative e
spente**: chi non le usa non vede menu, permessi né scadenze.

Le norme cambiano spesso (nel 2026 sono cambiati sia i modelli del cinque per mille sia le
disposizioni sui programmi del Servizio civile): al momento di sviluppare, ricontrollare le fonti in
fondo.

---

## 1. Cinque per mille

### 1.1 Quadro normativo

| Norma | Contenuto |
|---|---|
| L. 266/2005, art. 1 c. 337; L. 190/2014, art. 1 c. 154 | istituzione e stabilizzazione |
| D.Lgs. 111/2017 | beneficiari, erogazione, obblighi di trasparenza |
| **DPCM 23 luglio 2020** | accreditamento, elenco permanente, riparto; **art. 16** rendiconto e pubblicità; **art. 17** recupero |
| D.Lgs. 117/2017 (Codice del Terzo settore) | ETS iscritti al RUNTS come beneficiari; art. 14 c. 2 pubblicazione sul sito della rete associativa |
| **D.D. n. 257 del 15/10/2026** (Min. Lavoro) | nuovi modelli: **Mod. A** (rendiconto) e **Mod. B** (accantonamento) per i contributi sotto 20.000 €; piattaforma e linee guida per quelli da 20.000 € in su; sostituisce D.D. 488/2021 e D.D. 396/2022 |

Dal 1° gennaio 2026 l'Anagrafe delle ONLUS non c'è più: per gli ETS l'accesso passa dal **RUNTS**
(prima iscrizione all'elenco permanente con la domanda al RUNTS, poi l'ente resta nell'elenco).
Qui si tratta il cinque per mille erogato dal **Ministero del Lavoro** agli ETS; le altre categorie
(ricerca, ASD, beni culturali, comuni) hanno altre amministrazioni e restano fuori dalla prima versione.

### 1.2 Obblighi dell'ente che riceve il contributo

| Obbligo | Chi | Termine |
|---|---|---|
| Redigere **rendiconto** e **relazione illustrativa** | tutti | **12 mesi** dalla data di percezione |
| Conservare rendiconto, relazione e **giustificativi in originale** | tutti | **10 anni** dalla redazione |
| **Trasmettere** rendiconto e relazione (solo tramite piattaforma su servizi.lavoro.gov.it, SPID/CIE) | contributo ≥ 20.000 € | 30 giorni dopo il termine di redazione |
| **Pubblicare sul sito** importi, rendiconto (il PDF generato dalla piattaforma) e relazione | contributo ≥ 20.000 € (sotto: facoltativo, raccomandato) | 60 giorni dopo il termine di redazione |
| **Comunicare** la pubblicazione (link sulla piattaforma) | contributo ≥ 20.000 € | 7 giorni dopo la pubblicazione |
| **Accantonamento**: delibera dell'organo competente, progetto pluriennale (massimo 3 anni), poi rendiconto dell'accantonamento (Mod. B o piattaforma) | chi non spende tutto | **36 mesi** dalla percezione |

Senza sito proprio si può pubblicare sul sito della rete associativa (per l'ANCR quello nazionale),
ma non avere un sito idoneo non esonera dall'obbligo.

### 1.3 Regole sulle spese

- **Ammissibili** se pertinenti alle attività di interesse generale dello statuto, ed **effettive**
  (rendiconto **per cassa**), **comprovabili**, **tracciabili**, **contabilizzate**, **legittime**.
- **Periodo**: pagate entro 12 mesi dalla percezione. Si possono includere anche quelle dalla data di
  pubblicazione dell'elenco definitivo dell'Agenzia delle Entrate.
- **Giustificativi annullati** con la dicitura «spesa sostenuta con il contributo cinque per mille»
  e l'anno finanziario. Per fatture elettroniche e buste paga vale l'elenco dei giustificativi.
- **Divieto di doppio finanziamento**: una spesa già coperta da altri contributi entra solo per la parte residua.
- **Non ammesse**: pubblicità per chiedere il cinque per mille, investimenti finanziari, multe e
  sanzioni, compensazioni, spese poi rimborsate da altri, spese dopo la messa in liquidazione.
- **Contanti** ammessi nei limiti di legge, **ma non** per le erogazioni ad articolazioni territoriali
  (4.2) e a enti terzi (4.3): solo bonifico o assegno.
- **IVA** solo se non recuperabile.

**Macrovoci del rendiconto** (identiche nel Mod. A e nella piattaforma):
1. risorse umane;
2. spese di funzionamento;
3. acquisto di beni e servizi;
4. attività di interesse generale:
   - 4.1 beni o servizi strumentali donati;
   - **4.2 erogazioni a proprie articolazioni territoriali** e a soggetti affiliati;
   - 4.3 a enti terzi;
   - 4.4 a persone fisiche;
   - 4.5 altre;
5. accantonamento.

Per ogni macrovoce la relazione deve dire cose precise, ad esempio:
- per il personale: numero, mansioni e contratto;
- per i veicoli: targa e uso;
- per le erogazioni: destinatari e motivi.

All'elenco dei giustificativi vanno allegati per ognuno la voce, la data di pagamento, l'importo
imputato e una descrizione.

**Controlli e sanzioni**:
- il Ministero può chiedere documenti e fare verifiche in sede;
- se manca la pubblicazione, diffida a 30 giorni e poi sanzione del **25% del contributo**;
- **recupero** del contributo, rivalutato e con interessi, se le spese non sono rendicontate, i
  documenti non sono inviati, i fondi sono usati per altre finalità o l'ente perde i requisiti.

### 1.4 Conseguenze per un'associazione come l'ANCR

- **Chi è il beneficiario?** È l'ente con il codice fiscale scelto dal contribuente e iscritto al
  RUNTS. Se il beneficiario è l'associazione nazionale (o la federazione), le sezioni ricevono fondi
  come **articolazioni territoriali (voce 4.2)**: il beneficiario resta responsabile del rendiconto.
  Ogni sezione deve quindi restituirgli le proprie spese con i giustificativi. È un flusso naturale
  per l'API federazione ↔ sezioni. Se invece la sezione ha codice fiscale proprio ed è un ETS
  iscritto, è beneficiaria diretta. **Da chiarire per ogni installazione.**
- Gli importi delle sezioni sono quasi sempre **sotto 20.000 €**: niente invio né pubblicazione
  obbligatoria. Restano la redazione nei 12 mesi, la conservazione per 10 anni e l'esibizione in caso
  di controllo, che oggi è il punto debole: i documenti finiscono in cartelle sparse.
- La promozione del cinque per mille (codice fiscale sul sito, nelle email, sulla tessera) si fa, ma
  **non si paga con il contributo**.

---

## 2. Servizio civile universale (SCU)

### 2.1 Quadro normativo

| Norma | Contenuto |
|---|---|
| L. 64/2001 e **D.Lgs. 40/2017** | istituzione del SCU; settori (art. 3), Albo (art. 11), programmi e progetti, Fondo nazionale (art. 24) |
| **Circolare 21/06/2021 sull'Albo SCU**, aggiornata al **22/05/2026** | requisiti di iscrizione, figure, sistemi di selezione, formazione e monitoraggio, adeguamenti |
| **Circolare 19/05/2026** e Avviso 2026 per i programmi di intervento | contenuto di programmi e progetti, formazione, OLP, misure aggiuntive, attestati (scadenza: 7/10/2026, già passata) |
| Disposizioni sui rapporti fra enti e operatori volontari (D.D. 1641/2024 e successive modifiche) | presenze, permessi, malattia, doveri, sanzioni disciplinari |
| DM 115/2024 | attestato specifico e certificazione delle competenze (D.Lgs. 13/2013) |
| D.Lgs. 81/2008 | sicurezza: modulo obbligatorio nella formazione specifica |
| **Bando volontari 2026** | età 18–28 anni (28 anni e 364 giorni), assegno di **519,47 €/mese** pagato dal Dipartimento, colloqui con calendario pubblicato almeno 10 giorni prima |
| Piano triennale 2026-2028 | priorità e ambiti di azione |

### 2.2 Struttura

- Un **Albo unico**, con sezione nazionale e sezioni regionali. L'**ente titolare** deve avere
  **almeno 100 sedi** di attuazione in almeno due regioni (nazionale) oppure **30** in una regione.
  Per una sezione ANCR non è realistico.
- La strada concreta è l'**ente di accoglienza**: ci si iscrive collegandosi a un ente titolare, che è
  l'unico interlocutore del Dipartimento. Esempi: il CSV Basilicata (che lo offre), una rete
  nazionale, l'ANCR nazionale se accreditata.
  - **Requisiti**:
    - niente scopo di lucro;
    - fini coerenti con il SCU;
    - **almeno tre anni di attività continuativa** nel settore;
    - dichiarazione di impegno verso il titolare;
    - nessuna misura antimafia a carico;
    - email, **sito con le informazioni sul servizio civile** (o sul sito del titolare), SPID se si
      accede al sistema;
    - firma della **Carta di impegno etico**.
  - **Ogni modifica passa dal titolare**: sedi, personale, organi, statuto, rappresentante legale,
    recapiti.
- I **settori** adatti all'ANCR:
  - **D – Patrimonio storico, artistico e culturale** (D.3 «storie e culture locali», D.5 «tutela e
    valorizzazione dei beni storici»);
  - **E.12** «Educazione e promozione della pace, dei diritti umani, della nonviolenza e della
    difesa non armata della Patria».
  La memoria dei Caduti, i monumenti e l'archivio rientrano esattamente qui.
- Il **programma** (del titolare) raccoglie i **progetti**, che durano 8–12 mesi, si svolgono
  **solo in sedi accreditate** e riguardano un solo settore. Tutto si presenta sul sistema
  informativo **Helios** (oggi «Sistema Unico»). I giovani si candidano dalla piattaforma **DOL**.

### 2.3 Regole che toccano la gestione quotidiana

| Tema | Regola |
|---|---|
| Orario | **25 ore/settimana**, oppure monte ore annuo (1145 ore in 12 mesi, 765 in 8), 20–36 ore a settimana; 5 o 6 giorni, **almeno 4 ore al giorno**; le ore in più si recuperano **entro il mese successivo** |
| Permessi | **20 giorni** in 12 mesi (13 in 8, in proporzione) |
| Malattia | giorni contati; oltre il limite si esce dal servizio. Per i giorni e le regole precise vedi le disposizioni sui rapporti enti-volontari |
| **OLP** (operatore locale di progetto) | uno per sede, con curriculum e requisiti; in Italia **1 OLP ogni 6 volontari** (all'estero 1 ogni 4). Segue presenze e attività |
| Formazione generale | **almeno 30 ore**, in un'unica tranche, entro la **prima metà** del progetto |
| Formazione specifica | **almeno 50 ore**; generale + specifica fra **80 e 150 ore**. Tutta entro **90 giorni** dall'avvio, oppure 70% entro 90 giorni e 30% entro il terz'ultimo mese. Contiene il modulo **sicurezza (D.Lgs. 81/2008)** |
| Monitoraggio | secondo il sistema depositato dal titolare (di solito verifiche iniziale, intermedia e finale), rapporto annuale |
| Selezione | commissione con un selettore accreditato; calendario dei colloqui pubblicato sul sito; graduatoria |
| Misure aggiuntive | giovani con **minori opportunità** (almeno il 25% dei posti, ISEE, basso titolo di studio…), periodo nell'UE o **tutoraggio** per il lavoro (1–3 mesi) |
| Fine servizio | **attestato standard**, oppure **attestato specifico** (Allegato 6B) o **certificazione delle competenze**; per chi interrompe, attestazione dei mesi svolti |
| Soldi | l'assegno lo paga il Dipartimento; l'ente sostiene **sede, OLP, formazione specifica, assicurazioni integrative** ed eventuali vitto e trasporti previsti dal progetto. Nessun compenso o onere a carico del volontario |

### 2.4 Conseguenze per un'associazione come l'ANCR

- Per partecipare serve un **ente titolare**, da trovare prima di tutto, e **tre anni di attività
  documentata** nel settore: il gestionale li dimostra già con eventi, progetti e protocollo.
- Il lavoro vero è l'**amministrazione di 8–12 mesi** di servizio: presenze, permessi, malattie,
  formazione con registri e firme, monitoraggio, relazioni dell'OLP, attestato finale. Oggi si fa con
  fogli Excel e moduli cartacei del titolare.
- Il gestionale **non sostituisce Helios/DOL**: non ci sono interfacce pubbliche. Prepara i dati e
  i documenti da caricare o consegnare al titolare.
- Gli operatori volontari **non sono soci** e **non sono volontari ETS** (art. 17 CTS): servono una
  categoria propria e una privacy propria. ISEE e condizioni delle minori opportunità sono dati
  delicati, solo per chi gestisce il servizio civile.

---

## 3. Come agire: proposta

### 3.1 Principio comune: funzioni facoltative

- In *Sistema → Organizzazione* (o una nuova pagina *Funzioni facoltative*), due interruttori
  **spenti per default**: `servizio_civile` e `cinque_per_mille`. È lo stesso schema già usato per
  area soci e iscrizioni online.
- Spenti significa niente voci di menu, niente scadenze, niente pagine (404) e niente avvisi nel
  cruscotto. Accesi, compare la configurazione guidata dei dati necessari: codice fiscale, RUNTS,
  ente titolare, sedi.
- Permessi nuovi assegnati ai ruoli in `ruoli.py`:
  - per il cinque per mille: presidente, tesoriere, segretario;
  - per il servizio civile: un ruolo nuovo **Responsabile del servizio civile** e uno **OLP**, che
    vede solo i propri volontari.
- Ogni modulo: test, pagina in `docs/operativo/` con voce in `PAGINE_PER_SEZIONE`, CHANGELOG, tabella
  dei ruoli. Lo sviluppo segue la regola delle innovazioni: ramo `innovazioni` e CT 105, produzione
  solo con il via.

### 3.2 Cinque per mille: la prima da fare

È più piccola e si appoggia quasi tutta su ciò che c'è già: tesoreria, delibere, scadenzario, stampe.

| Fase | Contenuto |
|---|---|
| **5M1 – Annualità** | scheda per anno finanziario: stato nell'elenco, scelte e importo dagli elenchi dell'Agenzia delle Entrate, **data di percezione** (dal movimento di incasso in prima nota). Scadenze calcolate nello scadenzario: redazione +12 mesi; per ≥ 20.000 € trasmissione +30 giorni, pubblicazione +60 giorni, comunicazione +7 giorni; accantonamento +36 mesi |
| **5M2 – Imputazione delle spese** | ogni uscita di prima nota imputabile al contributo con macrovoce (1–4.5) e importo. Controlli: data nel periodo ammissibile, pagamento tracciabile per 4.2/4.3, avviso se la spesa è già imputata a un progetto finanziato da altri (doppio finanziamento), blocco delle spese di promozione del cinque per mille. Stampa della **dicitura di annullamento** sul giustificativo e in calce ai PDF allegati |
| **5M3 – Accantonamento** | collegato a una **delibera** (Organi sociali) e a un progetto pluriennale del modulo Progetti; scadenza a 36 mesi e rendiconto dell'accantonamento |
| **5M4 – Documenti** | **Mod. A e Mod. B** in PDF con le firme (`{% firme "rappresentante_legale" %}`), **elenco dei giustificativi**, **relazione illustrativa guidata** (per ogni macrovoce le domande richieste dalle linee guida, senza IA). Per ≥ 20.000 € un riepilogo pronto da copiare sulla piattaforma. Fascicolo conservato 10 anni |
| **5M5 – Trasparenza** | pagina pubblica «Cinque per mille» con importi, rendiconto e relazione (anche tramite connettore WordPress); registrazione della data di pubblicazione e della comunicazione al Ministero |
| **5M6 – Rete** | voce **4.2**: la federazione trasferisce a una sezione; la sezione rendiconta le sue spese alla federazione con l'API (o con un file Excel, come per i soci: interoperabilità facoltativa). La federazione compone il rendiconto unico |

### 3.3 Servizio civile: più grande, a tappe

| Fase | Contenuto |
|---|---|
| **SC1 – Accreditamento** | dati dell'ente titolare, codice di iscrizione, **sedi** accreditate con capienza, **personale** con ruolo (OLP, formatori, selettori, referente) e curriculum dall'anagrafica; promemoria per gli adeguamenti da chiedere al titolare (cambio del rappresentante legale, statuto, recapiti). Fascicolo dei «tre anni di attività» costruito da eventi, progetti e protocollo |
| **SC2 – Progetto** | progetto di SCU come **tipo di progetto** del modulo Progetti: settore e area, obiettivi (Agenda 2030), sedi, posti (minori opportunità), piano di formazione con moduli e ore (controlli 30/50/80–150), misure aggiuntive. Esportazione della scheda progetto per il titolare |
| **SC3 – Selezione** | candidati (dall'elenco DOL, inseriti a mano o importati), convocazioni ai colloqui (email + pubblicazione sul sito almeno 10 giorni prima), schede di valutazione, graduatoria. Dati riservati |
| **SC4 – Servizio** | scheda dell'**operatore volontario** (categoria propria in anagrafica), **registro presenze** giornaliero (anche dal **terminale Presenze** con badge già esistente), orario 25 ore o monte ore, **permessi e malattia con contatori** e avvisi alle soglie, recuperi entro il mese successivo, prospetto mensile per il titolare, diario delle attività |
| **SC5 – Formazione e monitoraggio** | registro della formazione generale e specifica (lezioni, docenti, firme, ore) con avvisi sulle scadenze (metà progetto, 90 giorni, 70/30); modulo sicurezza; questionari e relazioni dell'OLP alle scadenze del monitoraggio |
| **SC6 – Fine servizio** | **attestato specifico** (modello del DM 115/2024) in PDF, attestazione dei mesi per chi interrompe, raccolta per la certificazione delle competenze, fascicolo conservato; area personale del volontario (presenze, permessi, attestato), sul modello dell'area soci |

### 3.4 Ordine proposto

1. **5M1–5M4** (cinque per mille di base): utile subito a chi riceve il contributo, poco rischio.
2. **5M5–5M6** insieme al lavoro sulla federazione.
3. **SC1–SC2** solo quando una sezione ha un ente titolare e intende candidare un progetto.
   Prima conviene una verifica con il CSV Basilicata.
4. **SC3–SC6** per il primo progetto finanziato, provandoli sul CT 105 durante il servizio vero.

### 3.5 Domande aperte (da decidere prima di sviluppare)

- **Cinque per mille**:
  - quali installazioni ricevono il contributo con un codice fiscale proprio?
  - le sezioni ANCR sono ETS iscritte al RUNTS o articolazioni della nazionale?
  - si vuole la pagina pubblica anche sotto i 20.000 €?
- **Servizio civile**:
  - c'è già un contatto con un ente titolare (CSV Basilicata, rete nazionale)?
  - il servizio si gestirebbe dalla sezione (ente di accoglienza) o dalla federazione?
  - il terminale Presenze va usato per i volontari del servizio civile?
- Interruttori **per installazione** (decisione di ognuno) o anche **imposti dalla federazione**?

---

## Fonti (consultate il 06/12/2026)

- Ministero del Lavoro, [D.D. n. 257 del 15/10/2026](https://www.lavoro.gov.it/documenti-e-norme/normativa/DD-257-del-15102026),
  [linee guida per contributi ≥ 20.000 €](https://www.lavoro.gov.it/temi-e-priorita-terzo-settore-e-responsabilita-sociale-delle-imprese-focus/cinque-mille/linee-guida-rendicontazione-5x1000-allegato2),
  [notizia sulle linee guida aggiornate](https://www.lavoro.gov.it/notizie/pagine/rendicontazione-5x1000-linee-guida-aggiornate)
- Dipartimento per le Politiche giovanili e il SCU: [Avviso programmi 2026](https://www.politichegiovanili.gov.it/comunicazione/avvisi-e-bandi/servizio-civile/avvisi-di-presentazione-programmi-e-progetti/2026_avvisopresentazioneprogrammi/),
  [circolare presentazione programmi 2026](https://www.politichegiovanili.gov.it/media/umdfhsl5/circolare-presentazione-programmi-2026-signed.pdf),
  [circolare Albo SCU aggiornata al 22/05/2026](https://www.politichegiovanili.gov.it/media/zz5jzm5b/circolare-del-21-giugno-2021-iscrizione-albo-scu-aggiornamento-al-22-maggio-2026.pdf),
  [bando volontari 2026](https://www.politichegiovanili.gov.it/media/2yglygy5/bando-scu-2026-signed.pdf),
  [piano triennale 2026-2028](https://www.politichegiovanili.gov.it/media/yiklr55w/piano_triennale-2026-2028.pdf),
  [FAQ volontari](https://www.politichegiovanili.gov.it/faq/volontari/)
- [CSV Basilicata – accreditamento enti SCU](https://www.csvbasilicata.it/csv-basilicata/servizio-civile-universale-con-il-csv-basilicata-accreditamento-enti/),
  [Italia non profit – SCU](https://italianonprofit.it/risorse/definizioni/servizio-civile-universale/),
  [CSV Padova Rovigo – scadenze 2026](https://www.csvpadovarovigo.org/scadenze-terzo-settore-giugno-dicembre-2026/)
- Da recuperare al momento dello sviluppo: testo coordinato delle disposizioni sui rapporti enti-operatori
  volontari (giorni di malattia, presenze), DPCM 23/07/2020 (testo), Allegato 1 del D.D. 257/2026 (modelli in formato
  modificabile), manuale della piattaforma di rendicontazione.
