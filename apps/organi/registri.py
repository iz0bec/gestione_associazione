# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Registri degli organi sociali: registro delle delibere (i libri delle adunanze sono
# *              in libri.py).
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


def _organi():
    from .models import Organo

    return {
        "organo": forms.ModelChoiceField(
            queryset=Organo.objects.filter(attivo=True),
            required=False,
            empty_label="Tutti gli organi",
        )
    }


def delibere(f, utente):
    from apps.soci import sezioni

    from .models import Delibera

    qs = Delibera.objects.select_related("verbale__riunione__organo").filter(
        verbale__riunione__prima_convocazione__gte=_inizio(f["dal"]),
        verbale__riunione__prima_convocazione__lt=_fine(f["al"]),
    )
    if f.get("organo"):
        qs = qs.filter(verbale__riunione__organo=f["organo"])
    ids = sezioni.id_sezioni(utente)
    if ids is not None:
        qs = qs.filter(verbale__riunione__organo__sezione__in=ids)
    righe = []
    for d in qs.order_by("verbale__riunione__prima_convocazione", "anno", "numero"):
        r, v = d.verbale.riunione, d.verbale
        voti = (
            "unanimità"
            if d.unanimita
            else f"{d.favorevoli or 0} favorevoli, {d.contrari or 0} contrari, {d.astenuti or 0} "
            f"astenuti"
        )
        righe.append(
            {
                "numero": f"{d.numero}/{d.anno}" if d.numero else "",
                "data": timezone.localtime(r.prima_convocazione).date(),
                "organo": str(r.organo),
                "verbale": f"verbale n. {v.numero}" if v.numero else "verbale aperto",
                "oggetto": d.oggetto,
                "esito": d.get_esito_display(),
                "voti": f"{d.get_votazione_display()}: {voti}",
                "_evidenza": not v.chiuso,
                "_link": r.get_absolute_url(),
            }
        )
    return Registro(
        titolo="Registro delle delibere",
        colonne=[
            Colonna("N.", "numero"),
            Colonna("Data", "data"),
            Colonna("Organo", "organo", sotto="verbale"),
            Colonna("Oggetto", "oggetto"),
            Colonna("Esito", "esito", sotto="voti"),
        ],
        righe=righe,
        evidenza="delibere di verbali non ancora chiusi.",
        firme=("segretario?", "presidente"),
    )


registra(
    codice="organi.delibere",
    titolo="Registro delle delibere",
    modulo="Organi sociali",
    descrizione="Tutte le delibere del periodo, con organo, verbale, esito e votazione.",
    permesso="organi.view_delibera",
    costruisci=delibere,
    filtri=lambda u: _organi(),
)
registra(
    codice="organi.libri",
    titolo="Libri delle adunanze e delle deliberazioni",
    modulo="Organi sociali",
    descrizione="Libro di un organo (assemblea, consiglio, organo di controllo) per un anno: i "
    "verbali chiusi "
    "con indice e pagine numerate.",
    permesso="organi.view_verbale",
    costruisci=None,
    periodo=False,
    url="organi:libro",
)
