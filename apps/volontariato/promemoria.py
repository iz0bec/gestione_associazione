# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Promemoria dei servizi da chiudere: a chi gestisce il volontariato, i servizi
# *              finiti da più di un giorno senza presenze confermate (le ore non si registrano
# *              finché non si confermano)
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

import logging
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.mail import EmailMessage
from django.urls import reverse
from django.utils import timezone

from apps.core import veste_email
from apps.soci import sezioni

from .models import Servizio

log = logging.getLogger(__name__)
PERMESSO = "volontariato.gestisci_volontariato"


def da_chiudere(adesso=None):
    """Servizi finiti da almeno un giorno, ancora senza presenze confermate."""
    adesso = adesso or timezone.now()
    return Servizio.objects.filter(stato=Servizio.Stato.PROGRAMMATO,
                                   fine__lt=adesso - timedelta(days=1))  # fmt: skip


def _testo(elenco):
    righe = ["Questi servizi sono finiti ma le presenze non sono ancora confermate: finché non si",
             "confermano, le ore dei volontari non vengono registrate.", ""]  # fmt: skip
    for s in elenco:
        indirizzo = f"{settings.URL_PUBBLICO}{reverse('volontariato:servizio', args=[s.pk])}"
        righe.append(
            f"- {s.titolo}, {timezone.localtime(s.inizio):%d/%m/%Y} ({s.sezione}): {indirizzo}"
        )
    return "\n".join(righe)


def invia(adesso=None):
    """Lavoro giornaliero (rieseguibile): un promemoria per servizio, a chi gestisce il
    volontariato delle sue sezioni. Restituisce le email inviate."""
    from apps.core.models import Organizzazione

    nuovi = list(da_chiudere(adesso).filter(promemoria_il__isnull=True).select_related("sezione"))
    if not nuovi:
        return 0
    org = Organizzazione.corrente()
    inviati = 0
    for utente in get_user_model().objects.filter(is_active=True).exclude(email=""):
        if not utente.has_perm(PERMESSO):
            continue
        propri = set(sezioni.filtra(Servizio.objects.filter(pk__in=[s.pk for s in nuovi]), utente)
                     .values_list("pk", flat=True))  # fmt: skip
        elenco = [s for s in nuovi if s.pk in propri]
        if not elenco:
            continue
        try:
            email = EmailMessage(subject=f"Servizi da chiudere - {org.denominazione}",
                                 body=_testo(elenco), to=[utente.email])  # fmt: skip
            veste_email.veste(email, org, titolo="Servizi dei volontari da chiudere",
                              markdown=False).send()  # fmt: skip
            inviati += 1
        except OSError as e:  # posta non raggiungibile: si riprova al giro dopo
            log.warning("Promemoria dei servizi non inviato a %s: %s", utente, e)
            return inviati
    Servizio.objects.filter(pk__in=[s.pk for s in nuovi]).update(promemoria_il=timezone.now())
    return inviati
