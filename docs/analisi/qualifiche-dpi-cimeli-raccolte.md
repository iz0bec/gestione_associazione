<!--
******************************************************
* Progetto:    Gestione Associazione
* Autore:      Bartolomeo Santoro aka IZ0BEC
* Email:       info@iz0bec.info
* Descrizione: Analisi (12/12/2026) delle innovazioni chieste dall'utente: qualifiche dei volontari
*              con scadenze e rinnovi, DPI e cimeli nel Patrimonio, raccolte fondi e cinque per mille
*              in Tesoreria (facoltativi), presenze del servizio civile separate
* Licenza:     CC0 1.0 Universal (pubblico dominio)
* SPDX-License-Identifier: CC0-1.0
******************************************************
-->

# Qualifiche, DPI, cimeli, raccolte fondi e presenze del servizio civile: analisi

Richiesta dell'utente del 12/12/2026. Sono **innovazioni**: si sviluppano sul ramo `innovazioni`
(CT 105) e vanno in produzione solo con il via. Tutte **facoltative**: un interruttore per
installazione, spento di base, come per i mandati di pagamento.

## 0. Ispirazione: «Terzo gestionale»

L'utente si è ispirato a [mrgenty/terzo-gestionale](https://github.com/mrgenty/terzo-gestionale)
(app desktop Tauri/React per i piccoli ETS). È rilasciato con licenza **EUPL 1.2**, copyleft e **non
compatibile con il CC0** di questo progetto: **non se ne copia codice né testo**. Se ne è studiato
solo il dominio (concetti, campi, regole, riferimenti normativi), che va riscritto da zero.

Cosa c'è di utile lì (e cosa no):

| Tema | In «Terzo gestionale» | Qui |
|---|---|---|
| Registro volontari (art. 17 CTS), assicurazione (art. 18) | sì, con controllo «polizza mancante / scaduta / in scadenza» | già fatto (`apps/volontariato`: registro, polizza, scadenza) |
| Turni e presenze dei volontari | sì (disponibile, assegnato, presente, assente; sovrapposizioni; ore) | già fatto (`volontariato.Servizio`, `Partecipazione`, `Prestazione`, `apps/presenze`) |
| **Raccolte fondi** (art. 7 CTS, DM 9/6/2022) | sì: raccolta occasionale/abituale, rendiconto e relazione della singola raccolta, controlli | **da fare** (R1–R5) |
| **Cinque per mille** | sì: annualità, spese imputate per voce, accantonamento, Mod. A/B, scadenze, controlli | analizzato il 06/12 ([servizio-civile-e-cinque-per-mille.md](servizio-civile-e-cinque-per-mille.md)), **da fare** (5M1–5M6) |
| Scadenzario calcolato dai dati | sì (bilancio, RUNTS, 5x1000, assicurazioni, cariche) | in parte (calendario, scadenze manuali): le nuove scadenze vanno nel calendario |
| Qualifiche/abilitazioni, DPI, cimeli, servizio civile | **no** | da progettare da zero (Q, D, C, SP) |

Principio preso in prestito (idea, non codice): **i numeri vengono dalla prima nota**. Raccolte e
5x1000 non hanno contabilità parallela: si **attribuiscono** movimenti già registrati.

## 1. Qualifiche dei volontari (abilitazioni, scadenze, rinnovi)

Esempi: **BLSD/DAE**, primo soccorso, antincendio, HACCP, patente di servizio, radio, protezione
civile, sicurezza D.Lgs. 81/2008 (formazione generale e specifica dei volontari).

Regole da tenere presenti (da **confermare sui testi** prima dello sviluppo):

- **BLSD/DAE**: l'autorizzazione all'uso del DAE è **nominativa** e vale su tutto il territorio
  nazionale; i corsi li tengono enti accreditati dalle Regioni (Accordi Stato-Regioni 27/02/2003 e
  30/07/2015). Il **retraining** è periodico; la durata (di solito 24 mesi) e le regole del rinnovo
  (es. retraining di almeno 4 ore prima della scadenza, Campania) **cambiano per Regione**: la validità
  va quindi impostata **per tipo di qualifica**, non scritta nel codice.
- Formazione sicurezza: aggiornamenti periodici con durate proprie (configurabili).

Modello proposto (`apps/volontariato`):

- **Q1 Tipo di qualifica**: nome, ambito, **validità in mesi** (vuota = non scade), preavviso
  (giorni), ente rilasciante abituale, «serve per» (ambiti/servizi che la richiedono), attivo.
- **Q2 Qualifica del volontario**: soggetto, tipo, data di conseguimento, **scadenza** (calcolata dalla
  validità, modificabile), ente e numero dell'attestato, **file dell'attestato** (in `MEDIA_ROOT`,
  download solo da vista con permesso), note. Il **rinnovo** è una nuova riga collegata alla
  precedente (storico conservato, nulla si cancella).
- **Q3 Scadenze e avvisi**: elenco «in scadenza / scadute» per tipo e per volontario; voce nel
  **calendario** e nel cruscotto; promemoria facoltativo al volontario (email con `crea_invio`, finalità
  istituzionale) e al responsabile; lavoro periodico nel `pianificatore` (rieseguibile).
- **Q4 Requisiti dei servizi**: un servizio può chiedere qualifiche (es. assistenza sanitaria → BLSD);
  all'iscrizione si segnala chi non le ha o le ha scadute (avviso, non blocco, salvo scelta del
  responsabile).
- **Q5 Area personale**: il volontario vede le sue qualifiche e scadenze; può caricare il nuovo
  attestato, che il responsabile approva.

## 2. Patrimonio: DPI

I **dispositivi di protezione individuale** (casco, guanti, imbracature, giacche alta visibilità…)
sono beni con **assegnatario**, **durata** e **verifiche**.

- Il datore di lavoro (per le associazioni: l'ente verso i propri volontari, in quanto equiparati ai
  fini della sicurezza) ne garantisce **efficienza e igiene** con manutenzione, riparazioni e
  sostituzioni (D.Lgs. 81/2008, **art. 77 c. 4**; il comma è stato sostituito dal D.L. 159/2025:
  **verificare il testo vigente**).
- Le **categorie** vengono dal Reg. UE 2016/425 (I, II, III); i DPI di **III categoria** (imbracature,
  caschi con sottogola, autorespiratori) richiedono addestramento e **verifiche periodiche** (per le
  imbracature di solito **annuali**, secondo il fabbricante e la UNI EN 361), con **registro**.
- La **scadenza** dipende dal fabbricante (data di produzione + anni di vita) e dall'uso.

Modello proposto (`apps/patrimonio`):

- **D1 Bene «DPI»**: estensione del `Bene` (categoria con indicatore DPI) con: categoria DPI (I/II/III),
  norma (es. EN 397), taglia, numero di serie/lotto, data di fabbricazione, **scadenza**, periodicità
  delle **verifiche** (mesi), istruzioni del fabbricante (file).
- **D2 Consegna al volontario**: chi, quando, firma di ricevuta (PDF da firmare), restituzione; un DPI
  per volta a una persona; addestramento richiesto (collegato alle **qualifiche**, §1) per la III cat.
- **D3 Verifiche e manutenzioni**: data, esito (idoneo / da riparare / fuori uso), chi l'ha fatta,
  note e documento; **registro** stampabile per bene; prossima verifica calcolata.
- **D4 Scadenze**: DPI scaduti o con verifica scaduta in elenco, calendario e cruscotto; un DPI
  scaduto o non idoneo **non si consegna**; dismissione = uscita «fuori uso» (i beni non si cancellano).

## 3. Patrimonio: cimeli

Per un'associazione combattentistica i **cimeli** (bandiere, medaglie, uniformi, documenti, armi
storiche, fotografie) sono la parte più preziosa del patrimonio.

- Le cose mobili di **enti privati senza scopo di lucro** che presentano interesse storico rientrano
  nell'**art. 10 c. 1 del Codice dei beni culturali** (D.Lgs. 42/2004); quelle di autore non vivente e
  con **oltre 70 anni** sono soggette alla **verifica dell'interesse culturale** (art. 12) presso la
  Soprintendenza, e fino alla verifica sono tutelate (prestiti, spostamenti, restauri e alienazioni
  richiedono attenzione o autorizzazione). **Da verificare** sul testo vigente prima di scrivere regole.
- **Armi** storiche o disattivate: detenzione e denuncia secondo la normativa sulle armi
  (**da verificare**, es. L. 110/1975 e disciplina delle armi antiche/disattivate). Il gestionale non
  decide: registra estremi della denuncia e lo stato.

Il Patrimonio ha già molto (inventario, foto ripulite, valutazioni, **prestiti** con restituzione,
schede pubbliche per token). Proposta:

- **C1 Scheda «cimelio»**: categoria con indicatore cimelio e campi propri: epoca/datazione, autore o
  manifattura, provenienza e **storia** (donatore, reparto, persona a cui è appartenuto), iscrizioni e
  segni, materiali, dimensioni, stato di conservazione dettagliato, **più foto** (fronte/retro/dettagli).
- **C2 Tutela**: «oltre 70 anni» calcolato dalla datazione; stato della **verifica di interesse
  culturale** (non richiesta, in corso, dichiarato, escluso) con protocollo e provvedimento; avviso
  prima di un **prestito** o di un'uscita per un cimelio tutelato o in verifica.
- **C3 Armi**: tipo (antica, disattivata, da collezione), estremi della denuncia o del certificato di
  disattivazione, luogo di custodia (riservato, mai nella scheda pubblica).
- **C4 Esposizioni e prestiti**: già esistenti (uscita «prestito»), con verbale di consegna e
  restituzione e, per i tutelati, gli estremi dell'autorizzazione.
- **C5 Catalogo pubblico**: scheda pubblica per token già esistente; facoltativo un catalogo dei cimeli
  pubblicabili (mai valori né ubicazioni). Collegamento possibile con la biblioteca Omeka S (progetto
  separato).

## 4. Tesoreria: raccolte fondi (facoltativo)

- **Art. 7 CTS** e **Linee guida** del Ministero del Lavoro (DM 9/6/2022, G.U. n. 170 del
  22/07/2022): raccolte **occasionali** (celebrazioni, ricorrenze, campagne) e **abituali**.
- Le raccolte pubbliche **occasionali** hanno un **rendiconto specifico** con **relazione
  illustrativa** (art. 87 c. 6 e art. 79 c. 4 lett. a CTS; schema nell'Allegato 1 delle Linee guida),
  con proventi (liberalità monetarie, valore delle liberalità non monetarie, altri proventi) e oneri
  (beni, servizi, noleggi, promozione, lavoro, rimborsi ai volontari, altro). Va con il bilancio
  (deposito al RUNTS entro **180 giorni** dalla chiusura: **verificare** se serve un termine proprio).
  Nel rendiconto per cassa (Mod. D) sono le voci C.2 (occasionali) e C.1 (abituali).

Proposta (`apps/tesoreria`, interruttore «Raccolte fondi»):

- **R1 Raccolta**: nome, tipo (occasionale/abituale), occasione, finalità, date, responsabili,
  collegamento facoltativo a un **evento** (`apps/eventi`) o a un **progetto**.
- **R2 Attribuzione** dei movimenti di prima nota alla raccolta, con la voce del rendiconto (proposta
  automatica dalla voce del piano dei conti, modificabile); beni ricevuti in natura con il loro valore
  (anche dal Patrimonio).
- **R3 Rendiconto e relazione** della singola raccolta in PDF (`risposta_pdf`, firme del
  rappresentante legale), protocollabile.
- **R4 Controlli**: movimenti C.2 non attribuiti; raccolte senza movimenti; relazione incompleta;
  disavanzo senza motivazione.
- **R5 Donazioni**: ricevuta della liberalità (già c'è l'incasso con ricevuta numerata) e
  **tracciabilità** del pagamento ai fini delle detrazioni/deduzioni del donatore (bonifico, carta… sì;
  contanti no).

## 5. Tesoreria: cinque per mille (facoltativo)

Già analizzato il 06/12/2026 in [servizio-civile-e-cinque-per-mille.md](servizio-civile-e-cinque-per-mille.md)
(todo **5M1–5M6**). Elementi confermati anche dal confronto:

- annualità con data di percezione e importo, **legate al movimento d'incasso** (voce «Entrate del
  5 per mille»);
- spese = movimenti di prima nota **imputati** alle voci del Mod. A (1 risorse umane, 2 funzionamento,
  3 beni e servizi, 4.1–4.5 attività di interesse generale) + **accantonamento** con delibera e
  finalità (speso entro 36 mesi, Mod. B);
- **scadenze**: rendiconto e relazione entro 12 mesi; per importi ≥ 20.000 € trasmissione entro 30
  giorni, pubblicazione sul sito entro altri 30, comunicazione del link entro 7; conservazione 10 anni;
- **controlli**: totale Mod. A = importo percepito; spese da accantonamento ≤ accantonato; delibera
  presente; somme residue a ridosso della scadenza.

Restano aperte le domande del §3.5 dell'analisi del 06/12 (chi riceve il contributo con un codice
fiscale proprio; sezioni ETS o articolazioni).

## 6. Presenze del servizio civile (a parte)

Gli operatori volontari del servizio civile **non sono volontari ETS** (art. 17 CTS) né soci: le loro
presenze vanno **tenute a parte** dai turni e dalle ore dei volontari, con regole proprie.

- Regole: **Disposizioni sui rapporti tra enti e operatori volontari** (DPCM 14/01/2019, aggiornate
  nel **2024**): rilevazione delle presenze (§4.1), permessi, **malattia** (§4.3.1). Già noto (analisi
  06/12): 25 ore/settimana o monte ore annuo (1145 ore in 12 mesi), almeno 4 ore al giorno, **20 giorni
  di permesso** in 12 mesi; oltre i giorni previsti l'assenza diventa rinuncia/interruzione. Il numero
  dei giorni di **malattia** e i casi di interruzione **vanno presi dal testo 2024** (non confermati).
- Il gestionale **non sostituisce** la piattaforma del Dipartimento (Helios/DOL): prepara il foglio
  presenze mensile e i riepiloghi da consegnare all'ente titolare.

Proposta (riprende SC4 del 06/12):

- **SP1 Operatore volontario**: anagrafica (`Soggetto`), progetto, sede, OLP, date di avvio e fine,
  monte ore; categoria e privacy propria (ISEE e minori opportunità visibili solo a chi gestisce SCU).
- **SP2 Foglio presenze**: ore giornaliere (anche dal **terminale Presenze** con il badge, con un
  verso/postazione dedicati), permessi, malattia, festivi; contatori residui; ore da recuperare entro
  il mese successivo.
- **SP3 Controlli**: meno di 4 ore in un giorno, settimana fuori dalla forbice, permessi o malattia
  oltre il limite, recuperi scaduti.
- **SP4 Stampa mensile** del foglio presenze da firmare (volontario e OLP) e riepilogo per il titolare.

## 7. Ordine proposto

1. **Q – Qualifiche** (le più richieste, base anche per i DPI di III categoria e per i servizi).
2. **D – DPI** (usa le qualifiche per l'addestramento).
3. **C – Cimeli** (estende il Patrimonio esistente).
4. **R – Raccolte fondi** e **5M – Cinque per mille** (stessa idea di attribuzione dei movimenti).
5. **SP – Presenze del servizio civile** (quando c'è un progetto con un ente titolare).

## 8. Domande aperte

- Qualifiche: elenco iniziale dei tipi e loro validità (BLSD 24 mesi?) per **la Basilicata**; i
  volontari caricano da soli gli attestati dall'area personale o solo la segreteria?
- DPI: chi esegue le verifiche (interno formato o ditta esterna)? Serve la firma di ricevuta del DPI?
- Cimeli: ci sono armi tra i cimeli? È già stata chiesta qualche verifica di interesse culturale?
- Raccolte fondi: le sezioni ANCR sono ETS iscritte al RUNTS (rendiconto obbligatorio) o articolazioni?
- Servizio civile: la federazione o una sezione è già ente di accoglienza? Serve subito o in futuro?

## Fonti (consultate il 12/12/2026)

- Regione Emilia-Romagna, [istruzioni per l'accreditamento dei corsi BLSD](https://bur.regione.emilia-romagna.it/area-bollettini/bollettini-in-lavorazione/maggio-periodico-parte-seconda-1a-quindicina.2018-04-27.5430335433/approvazione-di-istruzioni-operative-per-laccreditamento-dei-soggetti-erogatori-dei-corsi-basic-life-support-defibrillation-blsd-a-favore-di-personale-non-sanitario-c-d-laico-non-operante-sui-mezzi-di-soccorso-o-in-generale-in-attivita-di-assistenza/allegato-delibera-accreditamen.2018-04-27.1524825782);
  Regione Campania, [linee guida BLSD](https://www.regione.campania.it/assets/documents/linee-16.pdf);
  Regione Toscana, [Delibera 428/2017 All. A](https://www.cesvot.it/storage/7383/Delibera_n.428_del_18-04-2017-Allegato-A.pdf)
- BibLus, [art. 77 D.Lgs. 81/2008](https://biblus.acca.it/notizie/art-77-dlgs-81-08-obblighi-del-datore-di-lavoro-sui-dpi/);
  Certifico, [check list dispositivi anticaduta](https://www.certifico.com/sicurezza-lavoro/documenti-sicurezza/documenti-riservati-sicurezza/check-list-dispositivi-di-protezione-anticaduta)
- Brocardi, [art. 10 Codice dei beni culturali](https://www.brocardi.it/codice-dei-beni-culturali-e-del-paesaggio/parte-seconda/titolo-i/capo-i/art10.html);
  Corte costituzionale, [sentenza 194/2013](https://www.cortecostituzionale.it/scheda-pronuncia/2013/194)
- Raccolte fondi: [DM 9 giugno 2022](https://www.dirittobancario.it/wp-content/uploads/2022/07/Decreto-09-giugno-2022.pdf),
  [Ipsoa – linee guida in G.U.](https://www.ipsoa.it/documents/quotidiano/2022/07/25/ets-gu-linee-guida-materia-raccolta-fondi),
  [Ecnews – raccolte fondi nel bilancio ETS](https://www.ecnews.it/fiscale/fisco-e-patrimonio/enti-non-commerciali/la-rappresentazione-delle-raccolte-fondi-nel-bilancio-degli-ets/),
  [Cantiere Terzo Settore – raccolta su più esercizi](https://www.cantiereterzosettore.it/wp-content/uploads/2025/06/Raccolta-fondi-su-piu-esercizi.pdf)
- Servizio civile: [Disposizioni enti-operatori volontari 2024](https://regione.puglia.it/documents/2013403/2629052/disposizioni-enti-e-operatori-volontari-2024-signed.pdf),
  [DPCM 14/01/2019](https://www.studiocerbone.com/?p=418911),
  [manuale 4.0 maggio 2026](https://www.politichegiovanili.gov.it/media/4c5d44bd/manuale-4-0_mag2026-dpgscu.pdf)
