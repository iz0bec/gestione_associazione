# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Registro degli avvisi della bacheca con le letture: chi ha letto cosa e quando.
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

from datetime import datetime, time, timedelta

from django import forms
from django.utils import timezone

from apps.core.registri import Colonna, Gruppo, Registro, registra


def _inizio(d):
    return timezone.make_aware(datetime.combine(d, time.min))


def _fine(d):
    return timezone.make_aware(datetime.combine(d + timedelta(days=1), time.min))


def _utente(u):
    return (u.get_full_name() or u.get_username()) if u else ""


def _filtri(utente):
    return {"dettaglio": forms.BooleanField(label="Con chi ha letto", required=False)}


def avvisi(f, utente):
    from .models import Avviso

    qs = Avviso.objects.filter(
        pubblicato_il__gte=_inizio(f["dal"]), pubblicato_il__lt=_fine(f["al"])
    ).exclude(stato="bozza")
    colonne = [
        Colonna("Pubblicato il", "data"),
        Colonna("Avviso", "titolo", sotto="firma"),
        Colonna("Destinatari", "destinatari"),
        Colonna("Letture", "letture", "n"),
        Colonna("Stato", "stato"),
    ]
    righe, gruppi = [], []
    for a in qs.prefetch_related("destinatari", "letture__utente").order_by("pubblicato_il"):
        r = {
            "data": a.pubblicato_il,
            "titolo": a.titolo,
            "firma": a.firma,
            "destinatari": ", ".join(g.name for g in a.destinatari.all()) or "tutti gli utenti",
            "letture": a.letture.count(),
            "stato": a.get_stato_display(),
        }
        righe.append(r)
        if f.get("dettaglio"):
            gruppi.append(
                Gruppo(
                    titolo=f"{a.pubblicato_il:%d/%m/%Y} - {a.titolo}",
                    intestazione=f"{r['firma']} · per {r['destinatari']}",
                    righe=[
                        {"utente": _utente(lettura.utente), "letto": lettura.letto_il}
                        for lettura in a.letture.order_by("letto_il")
                    ],
                )
            )
    if f.get("dettaglio"):
        return Registro(
            titolo="Registro degli avvisi con le letture",
            colonne=[Colonna("Utente", "utente"), Colonna("Letto il", "letto")],
            gruppi=gruppi,
            firme=("presidente",),
            orizzontale=False,
        )
    return Registro(
        titolo="Registro degli avvisi", colonne=colonne, righe=righe, firme=("presidente",)
    )


registra(
    codice="bacheca.avvisi",
    titolo="Registro degli avvisi",
    modulo="Bacheca",
    descrizione="Avvisi pubblicati dal direttivo, con destinatari e letture; a richiesta chi ha"
    " letto e quando.",
    permesso="bacheca.pubblica_avviso",
    costruisci=avvisi,
    filtri=_filtri,
)
