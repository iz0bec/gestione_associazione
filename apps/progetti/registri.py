# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Registro dei bandi: bandi seguiti nel periodo, scadenze, stato, importi.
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


def bandi(f, utente):
    from .models import Bando

    qs = (
        Bando.objects.filter(scadenza__range=(f["dal"], f["al"]))
        .select_related("finanziatore")
        .order_by("scadenza")
    )
    righe = [
        {
            "scadenza": b.scadenza,
            "titolo": b.titolo,
            "finanziatore": str(b.finanziatore.nome_completo)
            if b.finanziatore_id
            else b.finanziatore_testo,
            "importo": b.importo_massimo,
            "stato": b.get_stato_display(),
            "motivo": b.motivo,
            "_link": b.get_absolute_url(),
        }
        for b in qs
    ]
    return Registro(
        titolo="Registro dei bandi",
        colonne=[
            Colonna("Scadenza", "scadenza"),
            Colonna("Bando", "titolo"),
            Colonna("Finanziatore", "finanziatore"),
            Colonna("Importo massimo (€)", "importo", "n"),
            Colonna("Stato", "stato", sotto="motivo"),
        ],
        righe=righe,
        firme=("presidente",),
    )


registra(
    codice="progetti.bandi",
    titolo="Registro dei bandi",
    modulo="Progetti",
    descrizione="Bandi con scadenza nel periodo: finanziatore, importo, stato e motivo delle "
    "decisioni.",
    permesso="progetti.view_bando",
    costruisci=bandi,
)
