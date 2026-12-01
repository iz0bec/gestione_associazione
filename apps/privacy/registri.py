# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Registri della privacy: richieste degli interessati, violazioni dei dati, registro
# *              delle attività di trattamento (documento composto)
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

from datetime import datetime, time, timedelta

from django.utils import timezone

from apps.core.registri import Colonna, Registro, registra


def _inizio(d):
    return timezone.make_aware(datetime.combine(d, time.min))


def _fine(d):
    return timezone.make_aware(datetime.combine(d + timedelta(days=1), time.min))


def _utente(u):
    return (u.get_full_name() or u.get_username()) if u else ""


def richieste(f, utente):
    from .models import RichiestaInteressato

    oggi = timezone.localdate()
    righe = []
    for r in RichiestaInteressato.objects.filter(ricevuta_il__range=(f["dal"], f["al"])).order_by(
        "anno", "numero"
    ):
        ritardo = (r.evasa_il or oggi) > r.scadenza
        righe.append(
            {
                "numero": f"{r.numero}/{r.anno}",
                "ricevuta": r.ricevuta_il,
                "richiedente": r.richiedente,
                "canale": " ".join(
                    x
                    for x in (
                        r.canale,
                        f"prot. {r.protocollo.segnatura}" if r.protocollo_id else "",
                    )
                    if x
                ),
                "diritto": r.get_diritto_display(),
                "scadenza": r.scadenza,
                "proroga": r.proroga,
                "evasa": r.evasa_il,
                "esito": r.get_esito_display()
                if r.esito
                else ("in corso" if not r.evasa_il else ""),
                "risposta": r.risposta[:200],
                "_evidenza": ritardo,
                "_link": r.get_absolute_url(),
            }
        )
    return Registro(
        titolo="Registro delle richieste degli interessati",
        colonne=[
            Colonna("N.", "numero"),
            Colonna("Ricevuta il", "ricevuta"),
            Colonna("Richiedente", "richiedente", sotto="canale"),
            Colonna("Diritto", "diritto"),
            Colonna("Scadenza", "scadenza", sotto="proroga"),
            Colonna("Risposta il", "evasa"),
            Colonna("Esito", "esito", sotto="risposta"),
        ],
        righe=righe,
        evidenza="risposte date (o ancora da dare) oltre la scadenza.",
        firme=("rappresentante_legale",),
    )


def violazioni(f, utente):
    from .models import Violazione

    righe = []
    for v in Violazione.objects.filter(
        scoperta_il__gte=_inizio(f["dal"]), scoperta_il__lt=_fine(f["al"])
    ).order_by("anno", "numero"):
        natura = ", ".join(
            n
            for n, on in (
                ("riservatezza", v.riservatezza),
                ("integrità", v.integrita),
                ("disponibilità", v.disponibilita),
            )
            if on
        )
        tardi = v.rischio != "improbabile" and (
            v.notificata_il is None or v.notificata_il > v.termine_notifica
        )
        righe.append(
            {
                "numero": f"{v.numero}/{v.anno}",
                "scoperta": v.scoperta_il,
                "avvenuta": v.avvenuta,
                "descrizione": v.descrizione[:250],
                "natura": natura,
                "persone": v.interessati,
                "rischio": v.get_rischio_display(),
                "misure": v.misure[:200],
                "notifica": v.notificata_il
                or ("non dovuta" if v.rischio == "improbabile" else "da fare"),
                "comunicata": v.comunicata_il,
                "_evidenza": tardi,
                "_link": v.get_absolute_url(),
            }
        )
    return Registro(
        titolo="Registro delle violazioni dei dati personali",
        sottotitolo="Art. 33, paragrafo 5, GDPR: si documentano tutte le violazioni, anche quelle "
        "non notificate.",
        colonne=[
            Colonna("N.", "numero"),
            Colonna("Scoperta il", "scoperta", sotto="avvenuta"),
            Colonna("Cosa è successo", "descrizione", sotto="natura"),
            Colonna("Persone", "persone", "n"),
            Colonna("Rischio", "rischio", sotto="misure"),
            Colonna("Notifica al Garante", "notifica"),
            Colonna("Comunicata agli interessati", "comunicata"),
        ],
        righe=righe,
        evidenza="notifiche dovute non fatte o fatte oltre le 72 ore.",
        firme=("rappresentante_legale",),
    )


comuni = {"modulo": "Privacy", "permesso": "privacy.view_richiestainteressato"}
registra(
    codice="privacy.richieste",
    titolo="Registro delle richieste degli interessati",
    costruisci=richieste,
    descrizione="Richieste di accesso, rettifica, cancellazione…: scadenze, risposte, esiti; "
    "ritardi evidenziati.",
    **comuni,
)
registra(
    codice="privacy.violazioni",
    titolo="Registro delle violazioni dei dati",
    costruisci=violazioni,
    descrizione="Tutte le violazioni (anche non notificate): natura, persone coinvolte, "
    "rischio, misure, notifiche.",
    **comuni,
)
registra(
    codice="privacy.trattamenti",
    titolo="Registro delle attività di trattamento",
    costruisci=None,
    periodo=False,
    url="privacy:trattamenti",
    descrizione="Art. 30 GDPR: composto dalla configurazione reale (titolare, finalità, dati, "
    "destinatari, conservazione, misure).",
    **comuni,
)
