"""
******************************************************
* Progetto:    Gestione Associazione
* Autore:      Bartolomeo Santoro aka IZ0BEC
* Email:       info@iz0bec.info
* Descrizione: Passaggio dei DPI monouso dal Patrimonio alle Scorte: un articolo per bene con
*              la giacenza iniziale (attuale + già consumato) e i consumi dei servizi come
*              scarichi, materiale richiesto da servizi e modelli, uscita del bene «passato alle
*              Scorte». Anteprima e rieseguibile (i beni già passati si saltano).
* Licenza:     CC0 1.0 Universal (pubblico dominio)
* SPDX-License-Identifier: CC0-1.0
******************************************************
"""

from datetime import date
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from apps.core.audit import Azione, registra

from . import servizi
from .models import Articolo


def candidati():
    from apps.patrimonio.models import Bene

    return (Bene.objects.filter(dpi__uso="monouso").exclude(stato=Bene.Stato.USCITO)
            .select_related("dpi").order_by("nome"))  # fmt: skip


def _consumi(bene):
    from apps.patrimonio.models import DistribuzioneDPI

    return (DistribuzioneDPI.objects.filter(bene=bene, esito=DistribuzioneDPI.Esito.CONSUMATO)
            .select_related("servizio", "soggetto").order_by("distribuito_il"))  # fmt: skip


def anteprima(sezione=None):
    """Cosa succederebbe: per ogni DPI monouso la giacenza, i consumi e le richieste."""
    from apps.volontariato.models import DpiModello, DpiRichiesto

    righe = []
    for b in candidati():
        consumato = _consumi(b).aggregate(t=Sum("quantita"))["t"] or 0
        esistente = Articolo.objects.filter(sezione=sezione, nome=b.nome).first()
        righe.append({
            "bene": b, "giacenza": b.quantita, "consumato": consumato,
            "servizi": DpiRichiesto.objects.filter(bene=b).count(),
            "modelli": DpiModello.objects.filter(bene=b).count(),
            "articolo": esistente,
        })  # fmt: skip
    return righe


def _porta_uno(bene, luogo, utente):
    from apps.patrimonio import servizi as patrimonio
    from apps.patrimonio.models import Uscita
    from apps.volontariato.models import (
        DpiModello,
        DpiRichiesto,
        ScortaModello,
        ScortaRichiesta,
    )

    articolo = Articolo.objects.filter(sezione=luogo.sezione, nome=bene.nome).first()
    if articolo is None:
        articolo = Articolo.objects.create(
            sezione=luogo.sezione, nome=bene.nome, categoria="monouso", unita="pezzi",
            scorta_minima=bene.dpi.scorta_minima, note=f"Dal Patrimonio: {bene.codice}.",
            bene_origine=bene, creato_da=utente, modificato_da=utente,
        )  # fmt: skip
    elif articolo.bene_origine_id is None:
        articolo.bene_origine = bene
        articolo.save(update_fields=["bene_origine"])
    consumi = list(_consumi(bene))
    totale = Decimal(bene.quantita) + sum((Decimal(d.quantita) for d in consumi), Decimal(0))
    date_consumi = [timezone.localtime(d.distribuito_il).date() for d in consumi]
    inizio = min([bene.data_acquisizione or date.today(), *date_consumi])
    if totale:
        servizi.carica(articolo, luogo, totale, causale="iniziale", data=inizio, utente=utente,
                       costo_unitario=bene.valore_acquisizione or None,
                       motivo=f"Dal Patrimonio ({bene.codice})", audit=False)  # fmt: skip
    for d, giorno in zip(consumi, date_consumi, strict=True):
        servizi.scarica(
            articolo, luogo, Decimal(d.quantita),
            causale="servizio" if d.servizio_id else "consumo", servizio=d.servizio,
            data=giorno, utente=utente, motivo=f"Consumato da {d.soggetto.nome_completo}",
            audit=False,
        )  # fmt: skip
    for r in DpiRichiesto.objects.filter(bene=bene):
        ScortaRichiesta.objects.get_or_create(servizio_id=r.servizio_id, articolo=articolo,
                                              defaults={"quantita": r.quantita})  # fmt: skip
        r.delete()
    for r in DpiModello.objects.filter(bene=bene):
        ScortaModello.objects.get_or_create(modello_id=r.modello_id, articolo=articolo,
                                            defaults={"quantita": r.quantita})  # fmt: skip
        r.delete()
    patrimonio.registra_uscita(bene, utente, tipo=Uscita.Tipo.SCORTE, data=date.today(),
                               motivo=f"Passato alle Scorte: articolo «{articolo.nome}», "
                               f"luogo «{luogo.nome}»")  # fmt: skip
    return articolo


def porta(utente, *, luogo, beni=None):
    """Porta nelle Scorte i DPI monouso (tutti o quelli indicati), uno per uno: un errore su un
    bene non ferma gli altri. Restituisce (articoli creati o aggiornati, errori)."""
    fatti, errori = [], []
    for b in candidati() if beni is None else beni:
        try:
            with transaction.atomic():
                fatti.append(_porta_uno(b, luogo, utente))
        except ValidationError as e:  # le OperazioneNonValida di scorte e patrimonio
            errori.append(f"{b.nome} ({b.codice}): {' '.join(e.messages)}")
    if fatti:
        registra(Azione.MODIFICA, luogo, utente=utente, descrizione="Monouso dal Patrimonio",
                 articoli=len(fatti))  # fmt: skip
    return fatti, errori
