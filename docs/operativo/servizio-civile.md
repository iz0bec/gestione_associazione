<!--
******************************************************
* Progetto:    Gestione Associazione
* Autore:      Bartolomeo Santoro aka IZ0BEC
* Email:       info@iz0bec.info
* Descrizione: Manuale operativo del servizio civile universale: progetti, operatori volontari,
*              foglio presenze mensile, permessi e malattia, controlli, foglio da firmare
* Licenza:     CC0 1.0 Universal (pubblico dominio)
* SPDX-License-Identifier: CC0-1.0
******************************************************
-->

# Servizio civile

Il modulo serve all'associazione che fa da **ente di accoglienza** del servizio civile universale,
collegata a un **ente titolare** iscritto all'Albo. Tiene le **presenze** degli operatori volontari
giorno per giorno, conta **permessi e malattia**, controlla l'orario e stampa il **foglio mensile** da
firmare con l'OLP.

Non sostituisce le piattaforme del Dipartimento (Helios/Sistema Unico, DOL) né il sistema di
monitoraggio dell'ente titolare: prepara i dati e i fogli da consegnare.

Il modulo è **facoltativo e spento di base**: si accende in *Sistema → Organizzazione → Moduli
facoltativi*. Nel menu: **Servizio civile**.

## Chi fa cosa

- **Presidente**, **Amministratore di sistema** e **Responsabile servizio civile**: inseriscono progetti e operatori volontari, vedono tutto, anche i
  **dati riservati** (giovani con minori opportunità, note).
- **OLP servizio civile** (da abbinare all'utente dell'operatore locale di progetto): vede e compila
  **solo** gli operatori dei progetti di cui è OLP; non vede i dati riservati.

Gli operatori volontari **non sono soci né volontari** dell'associazione (art. 17 CTS): si inseriscono
in anagrafica come persone e poi si collegano al progetto.

## Il progetto

Titolo, codice, ente titolare, settore, sede di attuazione, avvio e fine, e le regole dell'orario
**come scritte nel progetto approvato**:

- **25 ore a settimana** oppure **monte ore** (ad esempio 1145 ore in 12 mesi, 765 in 8) con 20–36
  ore a settimana;
- **giorni di servizio** a settimana (5 o 6);
- **giorni di permesso** (20 in 12 mesi, in proporzione per i progetti più brevi);
- **giorni di malattia**: il valore proposto è 15, ma va **controllato** sulle disposizioni sui
  rapporti fra enti e operatori volontari in vigore e sul progetto;
- **OLP**: il nome stampato sul foglio e l'utente che compila.

## Il foglio presenze

Dalla scheda dell'operatore si apre il mese corrente (frecce per gli altri mesi). Per ogni giorno:
**Servizio** con le ore e le attività, **Permesso**, **Malattia**, **Festivo o chiusura della sede**,
**Assenza non giustificata**. Permessi, malattia e chiusure non hanno ore: nel saldo della settimana
valgono le ore teoriche del giorno (orario settimanale diviso i giorni di servizio).

**Dalle Presenze** (se il modulo Presenze è acceso): riporta le ore registrate dal terminale o dal
banco nei giorni ancora vuoti, arrotondate al quarto d'ora. Si può rifare: i giorni già compilati non
cambiano.

## Controlli

- servizio sotto le **4 ore** in un giorno;
- più giorni di servizio del previsto in una settimana;
- con il monte ore, settimane fuori dalle **20–36 ore**;
- con le 25 ore, il **saldo del mese** (ore in più o in meno): si recuperano entro il mese successivo;
- **permessi** oltre il limite e **malattia** oltre il limite (in rosso: rischio di esclusione,
  sentire l'ente titolare), avviso quando restano pochi giorni di malattia;
- **assenze non giustificate**, da segnalare all'ente titolare;
- giorni feriali passati senza registrazione;
- nell'elenco, OLP con più di **6 operatori** in servizio.

I controlli sono avvisi: le decisioni restano all'ente titolare.

## Il foglio da firmare

**Foglio da firmare** produce il PDF del mese: giorni, ore, attività, permessi e malattia del mese e
dall'inizio, con le righe per la firma dell'operatore volontario e dell'OLP. Firmato, si consegna
all'ente titolare secondo le sue istruzioni (e si può protocollare).

## L'area personale degli operatori volontari

Gli operatori volontari entrano nell'**area personale** (`/area/`) come i soci: scrivono la loro email
e ricevono un **collegamento monouso**, valido 30 minuti. Serve che:

- l'area personale sia attiva (*Sistema → Organizzazione*);
- nella scheda anagrafica dell'operatore ci sia la sua **email**;
- l'operatore sia **in servizio** oggi (stato «in servizio» e date del servizio).

L'accesso vale **solo per la durata del servizio**: a servizio concluso o interrotto il collegamento
non arriva più e la sessione aperta si chiude.

Nell'area l'operatore trova la sezione **Servizio civile** con:

- progetto, OLP, sede e periodo;
- ore di servizio, permessi rimasti e giorni di malattia;
- il **foglio presenze del mese** in PDF;
- il modulo per **chiedere un permesso**, **comunicare una malattia** o fare un'**altra richiesta**
  (recupero, orario, documenti), con lo stato delle richieste e la risposta.

Le richieste arrivano all'OLP (e al responsabile) in cima alla pagina **Servizio civile** e nel
foglio dell'operatore: **Accogli** o **Respingi**, con una risposta facoltativa. Un permesso o una
malattia accolti entrano nel foglio presenze nei giorni di servizio previsti del periodo. Un permesso
oltre i giorni rimasti viene rifiutato già alla richiesta. Il certificato medico non si carica:
segue le istruzioni dell'ente titolare.

## Privacy

Le presenze, la malattia e le minori opportunità sono dati personali delicati: li vede solo chi
gestisce il servizio civile e, per i suoi operatori, l'OLP. Il certificato medico **non** si carica
nel gestionale: resta all'ente titolare secondo le sue procedure.
