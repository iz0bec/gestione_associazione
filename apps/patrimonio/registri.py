# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Registro dei prestiti e delle uscite dei beni: chi ha in carico cosa, da quando,
# *              restituzioni previste e avvenute.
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
    from .models import Uscita

    return {
        "tipo": forms.ChoiceField(
            choices=[("prestito", "Solo prestiti"), ("", "Tutte le uscite")]
            + [c for c in Uscita.Tipo.choices if c[0] != "prestito"],
            required=False,
            initial="prestito",
        )
    }


def prestiti(f, utente):
    from datetime import date

    from .models import Uscita

    qs = Uscita.objects.select_related("bene", "controparte").filter(
        data__range=(f["dal"], f["al"])
    )
    if f.get("tipo"):
        qs = qs.filter(tipo=f["tipo"])
    oggi = date.today()
    righe = []
    for u in qs.order_by("data"):
        scaduto = (
            u.tipo == "prestito"
            and not u.restituito_il
            and u.restituzione_prevista
            and u.restituzione_prevista < oggi
        )
        righe.append(
            {
                "data": u.data,
                "bene": f"{u.bene.codice} {u.bene.nome}",
                "tipo": u.get_tipo_display(),
                "a_chi": u.controparte.nome_completo if u.controparte_id else u.controparte_testo,
                "motivo": u.motivo,
                "prevista": u.restituzione_prevista,
                "restituito": u.restituito_il,
                "rientro": " ".join(
                    x for x in (u.get_rientro_display() if u.rientro else "", u.note_rientro) if x
                ),
                "_evidenza": bool(scaduto),
            }
        )
    return Registro(
        titolo="Registro dei prestiti e delle uscite dei beni",
        colonne=[
            Colonna("Data", "data"),
            Colonna("Bene", "bene"),
            Colonna("Tipo", "tipo"),
            Colonna("A chi", "a_chi", sotto="motivo"),
            Colonna("Restituzione prevista", "prevista"),
            Colonna("Restituito il", "restituito", sotto="rientro"),
        ],
        righe=righe,
        evidenza="prestiti con la restituzione scaduta.",
        firme=("presidente",),
    )


registra(
    codice="patrimonio.prestiti",
    titolo="Registro dei prestiti",
    modulo="Patrimonio",
    descrizione="Prestiti e altre uscite dei beni: a chi, perché, restituzione prevista e "
    "avvenuta, stato al rientro.",
    permesso="patrimonio.view_bene",
    costruisci=prestiti,
    filtri=_filtri,
)
