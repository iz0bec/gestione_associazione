# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Registri dei soci: situazione delle quote dell'anno per sezione (in regola, da
# *              pagare, esenti, senza tessera) e tessere fisiche caricate per sezione.
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

from datetime import datetime, time, timedelta
from decimal import Decimal

from django import forms
from django.utils import timezone

from apps.core.registri import Colonna, Gruppo, Registro, registra


def _inizio(d):
    return timezone.make_aware(datetime.combine(d, time.min))


def _fine(d):
    return timezone.make_aware(datetime.combine(d + timedelta(days=1), time.min))


def _utente(u):
    return (u.get_full_name() or u.get_username()) if u else ""


def _anno(utente):
    from datetime import date

    return {
        "anno": forms.IntegerField(
            min_value=2000, max_value=2100, initial=lambda: date.today().year
        ),
        "stato": forms.ChoiceField(
            choices=[("", "Tutti"), ("da_pagare", "Solo da pagare e senza tessera")], required=False
        ),
    }


def quote(f, utente):
    from . import sezioni
    from .models import Socio, Tessera

    anno = f["anno"]
    soci = sezioni.filtra(
        Socio.objects.attivi().select_related("soggetto", "sezione", "tipologia"), utente
    )
    if f.get("sezione"):
        soci = soci.filter(sezione=f["sezione"])
    tessere = {
        t.socio_id: t
        for t in Tessera.objects.valide().filter(anno=anno, socio__in=soci).select_related("carta")
    }
    gruppi, tot = {}, {"importo": Decimal(0), "incassato": Decimal(0), "da_incassare": Decimal(0)}
    for s in soci.order_by("sezione__nome", "soggetto__cognome", "soggetto__nome"):
        t = tessere.get(s.pk)
        if t is None:
            stato = "senza tessera"
        elif t.importo == 0:
            stato = "esente"
        elif t.pagata:
            stato = "in regola"
        else:
            stato = "da pagare"
        if f.get("stato") == "da_pagare" and stato not in ("da pagare", "senza tessera"):
            continue
        importo = t.importo if t else None
        pagato = t.importo if t and t.pagata else None
        if importo:
            tot["importo"] += importo
            tot["incassato" if pagato else "da_incassare"] += importo
        dettaglio = ""
        if t and t.pagata_il:
            dettaglio = (
                f"pagata il {t.pagata_il:%d/%m/%Y}"
                + (f", ricevuta {t.codice_ricevuta}" if t.codice_ricevuta else "")
                + (" (incassata altrove)" if t.incasso_esterno else "")
            )
        gruppi.setdefault(str(s.sezione), []).append(
            {
                "numero": s.numero,
                "socio": s.soggetto.nome_completo,
                "tipologia": str(s.tipologia),
                "tessera": t.carta.codice if t and t.carta_id else ("da attribuire" if t else ""),
                "quota": importo,
                "stato": stato,
                "dettaglio": dettaglio,
                "_evidenza": stato in ("da pagare", "senza tessera"),
            }
        )
    return Registro(
        titolo=f"Situazione delle quote {anno}",
        colonne=[
            Colonna("N.", "numero", "n"),
            Colonna("Socio", "socio"),
            Colonna("Tipologia", "tipologia"),
            Colonna("Tessera", "tessera"),
            Colonna("Quota (€)", "quota", "n"),
            Colonna("Stato", "stato", sotto="dettaglio"),
        ],
        gruppi=[
            Gruppo(titolo=k, righe=v, intestazione=f"{len(v)} soci") for k, v in gruppi.items()
        ],
        sottotitolo=f"Quote dovute {tot['importo']:.2f} €, incassate {tot['incassato']:.2f} €, da "
        f"incassare {tot['da_incassare']:.2f} €.",
        evidenza="soci attivi con la quota da pagare o senza tessera dell'anno.",
        firme=("tesoriere?", "presidente"),
    )


def tessere(f, utente):
    from django.db.models import Count, Q

    from . import sezioni
    from .models import LottoTessere

    lotti = sezioni.filtra(
        LottoTessere.objects.filter(anno=f["anno"]).select_related("sezione"), utente
    )
    if f.get("sezione"):
        lotti = lotti.filter(sezione=f["sezione"])
    lotti = lotti.annotate(
        totale=Count("carte"),
        **{
            s: Count("carte", filter=Q(carte__stato=s))
            for s in ("disponibile", "attribuita", "annullata", "smarrita", "restituita")
        },
    ).order_by("sezione__nome", "serie", "numero_da")
    righe = [
        {
            "sezione": str(lotto.sezione),
            "lotto": f"{lotto.serie} {lotto.numero_da}-{lotto.numero_a}".strip(),
            "acquisito": lotto.data_acquisizione,
            "fornitore": " ".join(x for x in (lotto.fornitore, lotto.riferimento) if x),
            "totale": lotto.totale,
            "attribuite": lotto.attribuita,
            "disponibili": lotto.disponibile,
            "annullate": lotto.annullata + lotto.smarrita,
            "restituite": lotto.restituita,
            "_evidenza": lotto.smarrita > 0,
        }
        for lotto in lotti
    ]
    tot = {
        k: sum(r[k] for r in righe)
        for k in ("totale", "attribuite", "disponibili", "annullate", "restituite")
    }
    return Registro(
        titolo=f"Tessere fisiche {f['anno']}: carico e scarico",
        colonne=[
            Colonna("Sezione", "sezione"),
            Colonna("Lotto", "lotto", sotto="fornitore"),
            Colonna("Acquisito il", "acquisito"),
            Colonna("Tessere", "totale", "n"),
            Colonna("Attribuite", "attribuite", "n"),
            Colonna("Disponibili", "disponibili", "n"),
            Colonna("Annullate o smarrite", "annullate", "n"),
            Colonna("Restituite", "restituite", "n"),
        ],
        righe=righe,
        totali=tot,
        evidenza="lotti con tessere smarrite.",
        firme=("segretario?", "presidente"),
    )


registra(
    codice="soci.quote",
    titolo="Situazione delle quote",
    modulo="Soci",
    descrizione="Soci attivi dell'anno per sezione: quota, pagamento, ricevuta, morosi e senza "
    "tessera; da allegare ai verbali.",
    permesso="soci.view_tessera",
    costruisci=quote,
    periodo=False,
    sezione=True,
    filtri=_anno,
)
registra(
    codice="soci.tessere",
    titolo="Tessere fisiche: carico e scarico",
    modulo="Soci",
    descrizione="Lotti di tessere caricati per sezione: attribuite, disponibili, annullate, "
    "smarrite, restituite.",
    permesso="soci.view_cartatessera",
    costruisci=tessere,
    periodo=False,
    sezione=True,
    filtri=lambda u: {"anno": _anno(u)["anno"]},
)
