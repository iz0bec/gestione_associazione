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


def _pagine_pubbliche():
    """Pagine pubbliche dei moduli facoltativi, solo se accesi e con qualcosa di pubblicato:
    [(titolo, descrizione, url, icona)]."""
    from django.urls import reverse

    from . import moduli

    pagine = []
    if moduli.attivo("cimeli"):
        from apps.cimeli.servizi import catalogo

        if catalogo().exists():
            pagine.append(("Cimeli", "Bandiere, medaglie, documenti e cimeli della nostra storia.",
                           reverse("catalogo_cimeli"), "ti-medal"))  # fmt: skip
    if moduli.attivo("cinquepermille"):
        from apps.cinquepermille.models import Contributo

        if Contributo.objects.filter(pubblico=True).exists():
            pagine.append(("Cinque per mille", "Quanto abbiamo ricevuto e come lo abbiamo usato.",
                           reverse("cinque_per_mille_pubblico"), "ti-receipt-2"))  # fmt: skip
    return pagine


def applicazione(request):
    return {
        "multisezione": SimpleLazyObject(_multisezione),
        "APP_NOME": settings.APP_NOME,
        "APP_VERSIONE": settings.APP_VERSIONE,
        "APP_AUTORE": settings.APP_AUTORE,
        "AIUTO_URL": SimpleLazyObject(lambda: _aiuto(request)),
        "organizzazione": SimpleLazyObject(Organizzazione.corrente),  # 1 query, solo se usata
        "documenti_pubblici": SimpleLazyObject(_documenti_pubblici),
        "pagine_pubbliche": SimpleLazyObject(_pagine_pubbliche),
        "MODULI_IN_ARRIVO": MODULI_IN_ARRIVO,
        "BACHECA_NON_LETTI": SimpleLazyObject(lambda: _bacheca(request)),
        "REGISTRI_DISPONIBILI": SimpleLazyObject(lambda: _registri(request)),
        "CHAT_STANZA": SimpleLazyObject(lambda: _chat_stanza(request)),
        **_demo(),
    }


def _chat_stanza(request):
    """Messaggi della discussione sulla scheda aperta (0 se non c'è), per l'icona della chat."""
    utente = getattr(request, "user", None)
    if not utente or not utente.is_authenticated or not utente.has_perm("chat.usa_chat"):
        return 0
    from apps.chat import servizi, stanze

    oggetto = stanze.da_pagina(utente, request.path)
    stanza = servizi.stanza_esistente(oggetto) if oggetto else None
    return stanza.messaggi.filter(sistema=False).count() if stanza else 0


def _registri(request):
    utente = getattr(request, "user", None)
    if not utente or not utente.is_authenticated:
        return False
    from .registri import disponibili

    return bool(disponibili(utente))


def _bacheca(request):
    from apps.bacheca.servizi import non_letti

    utente = getattr(request, "user", None)
    return non_letti(utente) if utente is not None else 0


def _demo():
    if not settings.DEMO:
        return {"DEMO": False}
    from .demo import ACCOUNT

    return {"DEMO": True, "DEMO_ACCOUNT": ACCOUNT, "DEMO_PASSWORD": settings.DEMO_PASSWORD}
