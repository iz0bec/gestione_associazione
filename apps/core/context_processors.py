# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Variabili disponibili in tutti i template
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

from django.conf import settings
from django.utils.functional import SimpleLazyObject

from .models import Organizzazione

# Moduli previsti dalla roadmap, mostrati nel menu come "presto" finché non sono pronti
MODULI_IN_ARRIVO = []


def _multisezione():
    from apps.soci.sezioni import multisezione

    return multisezione()


def _aiuto(request):
    from .aiuto import url_per

    return url_per(request)


def _documenti_pubblici():
    from .pubblici import pubblicati

    return list(pubblicati())


def applicazione(request):
    return {
        "multisezione": SimpleLazyObject(_multisezione),
        "APP_NOME": settings.APP_NOME,
        "APP_VERSIONE": settings.APP_VERSIONE,
        "APP_AUTORE": settings.APP_AUTORE,
        "AIUTO_URL": SimpleLazyObject(lambda: _aiuto(request)),
        "organizzazione": SimpleLazyObject(Organizzazione.corrente),  # 1 query, solo se usata
        "documenti_pubblici": SimpleLazyObject(_documenti_pubblici),
        "MODULI_IN_ARRIVO": MODULI_IN_ARRIVO,
        "BACHECA_NON_LETTI": SimpleLazyObject(lambda: _bacheca(request)),
        **_demo(),
    }


def _bacheca(request):
    from apps.bacheca.servizi import non_letti

    utente = getattr(request, "user", None)
    return non_letti(utente) if utente is not None else 0


def _demo():
    if not settings.DEMO:
        return {"DEMO": False}
    from .demo import ACCOUNT

    return {"DEMO": True, "DEMO_ACCOUNT": ACCOUNT, "DEMO_PASSWORD": settings.DEMO_PASSWORD}
