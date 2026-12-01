# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Registri del sistema: registro attività esportabile (verifiche, revisori).
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

from datetime import datetime, time, timedelta

from django import forms
from django.utils import timezone

from apps.core.registri import Colonna, Registro, registra


def _inizio(d):
    return timezone.make_aware(datetime.combine(d, time.min))


def _fine(d):
    return timezone.make_aware(datetime.combine(d + timedelta(days=1), time.min))


def _utente(u):
    return (u.get_full_name() or u.get_username()) if u else ""


def _filtri(utente):
    from django.contrib.auth import get_user_model

    from .models import EventoAudit

    return {
        "utente": forms.ModelChoiceField(
            queryset=get_user_model().objects.order_by("username"),
            required=False,
            empty_label="Tutti gli utenti",
        ),
        "azione": forms.ChoiceField(
            choices=[("", "Tutte"), *EventoAudit.Azione.choices], required=False
        ),
    }


MASSIMO = 10000


def attivita(f, utente):
    from .models import EventoAudit

    qs = EventoAudit.objects.filter(momento__gte=_inizio(f["dal"]), momento__lt=_fine(f["al"]))
    if f.get("utente"):
        qs = qs.filter(utente=f["utente"])
    if f.get("azione"):
        qs = qs.filter(azione=f["azione"])
    righe = [
        {
            "momento": e.momento,
            "utente": e.utente_descrizione or "sistema",
            "azione": e.get_azione_display(),
            "oggetto": e.oggetto_descrizione,
            "ip": e.indirizzo_ip or "",
            "_evidenza": e.azione == "accesso_fallito",
        }
        for e in qs.order_by("momento")[:MASSIMO]
    ]
    return Registro(
        titolo="Registro delle attività",
        colonne=[
            Colonna("Quando", "momento"),
            Colonna("Utente", "utente"),
            Colonna("Azione", "azione"),
            Colonna("Oggetto", "oggetto"),
            Colonna("Indirizzo IP", "ip"),
        ],
        righe=righe,
        evidenza="accessi falliti.",
        firme=(),
        note=f"Al massimo {MASSIMO} righe: restringere il periodo se servono tutte."
        if len(righe) == MASSIMO
        else "",
    )


registra(
    codice="core.attivita",
    titolo="Registro delle attività",
    modulo="Sistema",
    descrizione="Operazioni registrate dal programma (accessi, modifiche, esportazioni) per "
    "periodo, utente e azione.",
    permesso="core.view_eventoaudit",
    costruisci=attivita,
    filtri=_filtri,
    periodo_predefinito="mese",
)
