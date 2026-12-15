# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Moduli facoltativi che l'ente può spegnere (configurazione guidata, passo
# *              «Moduli»). Un modulo spento non dà permessi a nessuno, nemmeno al superutente
# *              (Utente.has_perm): spariscono menu, pagine, riquadri del cruscotto e ricerca; i
# *              suoi lavori periodici non girano. I dati restano: riaccendendolo si ritrovano.
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

# app_label, nome, descrizione (in ordine di presentazione)
FACOLTATIVI = [
    ("elezioni", "Rinnovo degli organi",
     "Procedura elettorale: liste, votanti e deleghe, esiti, nomine, commissariamento."),
    ("documenti", "Modelli di stampa",
     "Lettere, attestati e moduli con segnaposto, firme e timbri, stampati o protocollati."),
    ("eventi", "Eventi e adesioni",
     "Cerimonie, gite e iniziative con adesioni anche dal sito e dall'area personale."),
    ("patrimonio", "Patrimonio",
     "Inventario dei beni, prestiti, DPI con consegne e verifiche, schede pubbliche con QR, "
     "passaggio di consegne."),
    ("progetti", "Progetti e bandi",
     "Idee e necessità, bandi con raccolta automatica, progettazione, esecuzione e rendiconto."),
    ("volontariato", "Volontari e servizi",
     "Registro dei volontari (Codice del Terzo settore), servizi e turni, ore, qualifiche "
     "con scadenze e attestati."),
    ("presenze", "Presenze",
     "Entrate e uscite con badge, lettori collegati, terminale da parete o app."),
    ("bacheca", "Bacheca",
     "Avvisi interni per gli operatori, con la conferma di lettura."),
    ("chat", "Chat interna",
     "Discussioni fra gli operatori, anche legate alla scheda che si ha davanti."),
    ("magazzino", "Scorte",
     "Magazzino del materiale di consumo: luoghi, articoli, lotti con scadenza, carichi e "
     "scarichi, acquisti in prima nota, conte, delegato al magazzino."),
    ("cimeli", "Cimeli",
     "Scheda storica dei cimeli del Patrimonio (datazione, storia, iscrizioni, più foto), "
     "tutela come beni culturali, armi storiche, catalogo pubblico. Richiede il Patrimonio."),
    ("raccolte", "Raccolte fondi",
     "Raccolte occasionali e abituali (art. 7 CTS): movimenti di prima nota e beni in natura "
     "attribuiti, rendiconto e relazione illustrativa (Linee guida DM 9/6/2022), controlli."),
    ("cinquepermille", "Cinque per mille",
     "Contributo per anno con le spese di prima nota imputate alle macrovoci, accantonamento, "
     "rendiconto (Mod. A e B), relazione, giustificativi, scadenze, pagina pubblica."),
    ("serviziocivile", "Servizio civile",
     "Ente di accoglienza del servizio civile universale: progetti, operatori volontari, foglio "
     "presenze mensile con permessi e malattia, controlli, foglio da firmare con l'OLP."),
    ("runts", "Pratica RUNTS",
     "Iscrizione al Registro unico del Terzo settore: requisiti calcolati dai dati, controllo "
     "dello statuto, fascicolo, elenco delle cariche, scadenze e variazioni dopo l'iscrizione."),
]  # fmt: skip
# moduli nuovi spenti finché l'ente non li accende (Sistema → Organizzazione)
SPENTI_DI_BASE = ["magazzino", "cimeli", "raccolte", "cinquepermille", "serviziocivile", "runts"]
ETICHETTE = [m[0] for m in FACOLTATIVI]
# moduli che funzionano solo dentro un altro: spento quello, sono spenti anche loro
RICHIEDE = {"cimeli": "patrimonio"}

# lavori periodici (manage.py pianificatore) che appartengono a un modulo facoltativo
LAVORI = {
    "raccogli_bandi": "progetti",
    "promemoria_bandi": "progetti",
    "chiudi_presenze": "presenze",
    "promemoria_servizi": "volontariato",
    "avvisi_qualifiche": "volontariato",
    "avvisi_scorte": "magazzino",
}


def spenti_di_base():
    """Valore iniziale di Organizzazione.moduli_spenti."""
    return list(SPENTI_DI_BASE)


def spenti():
    """Le etichette dei moduli spenti (lettura dal database: in una richiesta conviene la
    cache sull'utente, vedi Utente.has_perm)."""
    from .models import Organizzazione

    off = set(Organizzazione.corrente().moduli_spenti or []) & set(ETICHETTE)
    return off | {m for m, base in RICHIEDE.items() if base in off}


def attivo(app_label):
    return app_label not in spenti()


def elenco():
    """Per i template: [(etichetta, nome, descrizione, attivo)]."""
    off = spenti()
    return [(e, n, d, e not in off) for e, n, d in FACOLTATIVI]
