# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Registro dei consensi: chi ha prestato, negato o revocato quale consenso, quando e
# *              come.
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
    from .models import Consenso

    return {
        "finalita": forms.ChoiceField(
            label="Finalità", choices=[("", "Tutte"), *Consenso.Finalita.choices], required=False
        )
    }


def consensi(f, utente):
    from .models import Consenso

    qs = Consenso.objects.select_related("soggetto").filter(data__range=(f["dal"], f["al"]))
    if f.get("finalita"):
        qs = qs.filter(finalita=f["finalita"])
    righe = [
        {
            "data": c.data,
            "persona": c.soggetto.nome_completo,
            "finalita": c.get_finalita_display(),
            "esito": "prestato" if c.prestato else "negato o revocato",
            "modalita": c.modalita,
            "registrato": c.registrato_il,
            "_evidenza": not c.prestato,
        }
        for c in qs.order_by("data", "registrato_il")
    ]
    return Registro(
        titolo="Registro dei consensi",
        colonne=[
            Colonna("Data", "data"),
            Colonna("Persona", "persona"),
            Colonna("Finalità", "finalita"),
            Colonna("Esito", "esito"),
            Colonna("Modalità", "modalita"),
            Colonna("Registrato il", "registrato"),
        ],
        righe=righe,
        evidenza="consensi negati o revocati.",
        firme=("rappresentante_legale",),
    )


registra(
    codice="anagrafica.consensi",
    titolo="Registro dei consensi",
    modulo="Privacy",
    descrizione="Consensi prestati, negati o revocati nel periodo, per finalità, con data e "
    "modalità.",
    permesso="anagrafica.view_consenso",
    costruisci=consensi,
    filtri=_filtri,
)
