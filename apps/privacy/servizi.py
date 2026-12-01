# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Privacy: salvataggio di richieste e violazioni con la numerazione annuale e il
# *              registro attività (le viste chiamano solo queste funzioni).
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

from django.db import transaction

from apps.core.audit import Azione, registra
from apps.core.numerazione import prossimo_numero

from .models import RichiestaInteressato


@transaction.atomic
def salva_richiesta(form, utente):
    r = form.save(commit=False)
    nuova = r.pk is None
    if nuova:
        r.anno = r.ricevuta_il.year
        r.numero = prossimo_numero("richieste_privacy", r.anno)
        r.creato_da = utente
        if not r.scadenza:
            r.scadenza = RichiestaInteressato.scadenza_per(r.ricevuta_il)
    r.modificato_da = utente
    r.save()
    registra(
        Azione.CREAZIONE if nuova else Azione.MODIFICA,
        r,
        utente=utente,
        diritto=r.diritto,
        esito=r.esito,
    )
    return r


@transaction.atomic
def salva_violazione(form, utente):
    v = form.save(commit=False)
    nuova = v.pk is None
    if nuova:
        v.anno = v.scoperta_il.year
        v.numero = prossimo_numero("violazioni_privacy", v.anno)
        v.creato_da = utente
    v.modificato_da = utente
    v.save()
    registra(Azione.CREAZIONE if nuova else Azione.MODIFICA, v, utente=utente, rischio=v.rischio)
    return v
