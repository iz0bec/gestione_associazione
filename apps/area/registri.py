# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Registro delle richieste arrivate dall'area personale dei soci, con la gestione.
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
    from .models import RichiestaArea

    qs = (
        RichiestaArea.objects.select_related("soggetto", "gestita_da")
        .filter(creata_il__gte=_inizio(f["dal"]), creata_il__lt=_fine(f["al"]))
        .order_by("creata_il")
    )
    righe = [
        {
            "data": r.creata_il,
            "persona": r.soggetto.nome_completo,
            "testo": r.testo[:300],
            "gestita": r.gestita_il,
            "da": _utente(r.gestita_da),
            "_evidenza": r.gestita_il is None,
        }
        for r in qs
    ]
    return Registro(
        titolo="Registro delle richieste dall'area personale",
        colonne=[
            Colonna("Arrivata il", "data"),
            Colonna("Socio", "persona"),
            Colonna("Richiesta", "testo"),
            Colonna("Gestita il", "gestita", sotto="da"),
        ],
        righe=righe,
        evidenza="richieste non ancora gestite.",
        firme=("segretario?",),
    )


registra(
    codice="area.richieste",
    titolo="Richieste dall'area personale",
    modulo="Soci",
    descrizione="Richieste dei soci dall'area personale (correzioni dei dati, consensi…), con "
    "chi le ha gestite e quando.",
    permesso="anagrafica.change_soggetto",
    costruisci=richieste,
)
