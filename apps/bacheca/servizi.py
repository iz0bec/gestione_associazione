# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Bacheca avvisi: scrittura, pubblicazione (con avviso ai destinatari sul loro
# *              canale), ritiro, allegati, letture. Le viste chiamano solo queste funzioni.
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

import markdown
from django.conf import settings
from django.db import transaction
from django.urls import reverse
from django.utils import timezone
from django.utils.html import escape
from django.utils.safestring import mark_safe

from apps.core.audit import Azione, registra

from .models import AllegatoAvviso, Avviso, Lettura

DIMENSIONE_MASSIMA = 20 * 1024 * 1024


class OperazioneNonValida(Exception):
    pass


def testo_html(avviso):
    """Il poco Markdown ammesso, dopo aver neutralizzato l'HTML scritto dall'utente."""
    return mark_safe(markdown.markdown(escape(avviso.testo), extensions=["sane_lists", "nl2br"]))  # noqa: S308


def _controlla_file(file):
    from pathlib import Path

    estensione = Path(file.name).suffix.lower().lstrip(".")
    if estensione not in settings.PROTOCOLLO_ESTENSIONI:
        raise OperazioneNonValida(f"«{file.name}»: tipo di file non ammesso.")
    if file.size > DIMENSIONE_MASSIMA:
        raise OperazioneNonValida(f"«{file.name}»: file troppo grande (massimo 20 MB).")


@transaction.atomic
def salva(form, utente, *, allegati=(), da_togliere=()):
    for f in allegati:
        _controlla_file(f)
    nuovo = form.instance.pk is None
    avviso = form.save(commit=False)
    if nuovo:
        avviso.creato_da = utente
    avviso.modificato_da = utente
    avviso.save()
    form.save_m2m()
    for vecchio in da_togliere:
        if vecchio.avviso_id == avviso.pk:
            vecchio.file.delete(save=False)
            vecchio.delete()
    for f in allegati:
        AllegatoAvviso.objects.create(avviso=avviso, file=f, nome=f.name[:255], dimensione=f.size)
    registra(
        Azione.CREAZIONE if nuovo else Azione.MODIFICA,
        avviso,
        utente=utente,
        allegati=len(allegati),
    )
    return avviso


def destinato_a(avviso, utente):
    if not utente.is_active or not utente.has_perm("bacheca.view_avviso"):
        return False
    ruoli = set(avviso.destinatari.values_list("pk", flat=True))
    return not ruoli or bool(ruoli & set(utente.groups.values_list("pk", flat=True)))


def _testo_avviso(avviso):
    righe = [f"Nuovo avviso in bacheca: {avviso.titolo}", f"({avviso.firma})"]
    if settings.URL_PUBBLICO:
        righe.append(f"{settings.URL_PUBBLICO}{reverse('bacheca:avviso', args=[avviso.pk])}")
    return "\n".join(righe)


@transaction.atomic
def pubblica(avviso, utente):
    if avviso.stato == Avviso.Stato.PUBBLICATO:
        raise OperazioneNonValida("L'avviso è già pubblicato.")
    avviso.stato, avviso.pubblicato_il, avviso.modificato_da = (
        Avviso.Stato.PUBBLICATO,
        timezone.now(),
        utente,
    )
    avviso.save(update_fields=["stato", "pubblicato_il", "modificato_da", "modificato_il"])
    registra(Azione.MODIFICA, avviso, utente=utente, stato="pubblicato")

    def avvisa():
        from apps.core import avvisi

        avvisi.avvisa(
            "bacheca",
            _testo_avviso(avviso),
            filtro=lambda u: u.pk != utente.pk and destinato_a(avviso, u),
        )

    transaction.on_commit(avvisa)
    return avviso


@transaction.atomic
def ritira(avviso, utente):
    if avviso.stato != Avviso.Stato.PUBBLICATO:
        raise OperazioneNonValida("Si ritira un avviso pubblicato.")
    avviso.stato, avviso.modificato_da = Avviso.Stato.RITIRATO, utente
    avviso.save(update_fields=["stato", "modificato_da", "modificato_il"])
    registra(Azione.MODIFICA, avviso, utente=utente, stato="ritirato")
    return avviso


@transaction.atomic
def togli_allegato(allegato, utente):
    avviso, nome = allegato.avviso, allegato.nome
    allegato.file.delete(save=False)
    allegato.delete()
    registra(Azione.MODIFICA, avviso, utente=utente, allegato=f"tolto {nome}")


def segna_letto(avviso, utente):
    if avviso.stato == Avviso.Stato.PUBBLICATO:
        Lettura.objects.get_or_create(avviso=avviso, utente=utente)


def visibili(utente):
    return Avviso.objects.per_utente(utente)


def non_letti(utente):
    if not utente.is_authenticated or not utente.has_perm("bacheca.view_avviso"):
        return 0
    return visibili(utente).in_corso().exclude(letture__utente=utente).count()


def segna_tutti_letti(utente):
    da_leggere = visibili(utente).in_corso().exclude(letture__utente=utente)
    Lettura.objects.bulk_create(
        [Lettura(avviso=a, utente=utente) for a in da_leggere], ignore_conflicts=True
    )
