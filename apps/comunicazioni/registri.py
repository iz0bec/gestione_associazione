# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Registri delle comunicazioni: registro degli invii (cosa, a chi, su quali canali,
# *              esito, finalità e protocollo), con le consegne in dettaglio.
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
    from .models import Finalita

    return {
        "finalita": forms.ChoiceField(
            label="Finalità", choices=[("", "Tutte"), *Finalita.choices], required=False
        ),
        "dettaglio": forms.BooleanField(label="Con ogni destinatario", required=False),
    }


def invii(f, utente):
    from django.db.models import Count, Q

    from .models import Invio

    qs = (
        Invio.objects.exclude(stato__in=["bozza", "annullato"])
        .filter(confermato_il__gte=_inizio(f["dal"]), confermato_il__lt=_fine(f["al"]))
        .select_related("protocollo")
        .annotate(
            n=Count("destinatari"),
            ok=Count("destinatari", filter=Q(destinatari__stato="inviato")),
            ko=Count("destinatari", filter=Q(destinatari__stato="errore")),
        )
        .order_by("confermato_il")
    )
    if f.get("finalita"):
        qs = qs.filter(finalita=f["finalita"])

    def riga(i):
        canali = ", ".join(
            n
            for n, on in (
                ("email", i.email),
                ("Telegram", i.telegram),
                ("SMS", i.sms),
                ("WhatsApp", i.whatsapp),
            )
            if on
        )
        return {
            "data": i.confermato_il,
            "oggetto": "(riservato)" if i.riservato else i.oggetto,
            "finalita": i.get_finalita_display(),
            "canali": canali or "email",
            "destinatari": i.n,
            "consegnati": i.ok,
            "errori": i.ko,
            "stato": i.get_stato_display(),
            "protocollo": f"prot. {i.protocollo.segnatura}" if i.protocollo_id else "",
            "_evidenza": i.ko > 0,
        }

    colonne = [
        Colonna("Data", "data"),
        Colonna("Oggetto", "oggetto", sotto="protocollo"),
        Colonna("Finalità", "finalita"),
        Colonna("Canali", "canali"),
        Colonna("Destinatari", "destinatari", "n"),
        Colonna("Consegnati", "consegnati", "n"),
        Colonna("Errori", "errori", "n"),
        Colonna("Stato", "stato"),
    ]
    if not f.get("dettaglio"):
        righe = [riga(i) for i in qs]
        return Registro(
            titolo="Registro degli invii",
            colonne=colonne,
            righe=righe,
            totali={
                "destinatari": sum(r["destinatari"] for r in righe),
                "consegnati": sum(r["consegnati"] for r in righe),
                "errori": sum(r["errori"] for r in righe),
            },
            evidenza="invii con consegne non riuscite.",
            firme=("segretario?",),
        )
    gruppi = []
    for i in qs:
        r = riga(i)
        righe = [
            {
                "nome": "(riservato)" if i.riservato else d.nome,
                "canale": d.get_canale_display(),
                "stato": d.get_stato_display(),
                "inviato": d.inviato_il,
                "esito": " ".join(x for x in (d.esito_pec, d.telegram_errore, d.motivo) if x),
                "_evidenza": d.stato == "errore",
            }
            for d in i.destinatari.order_by("nome")
        ]
        gruppi.append(
            Gruppo(
                titolo=f"{r['data']:%d/%m/%Y %H:%M} - {r['oggetto']}",
                intestazione=f"{r['finalita']} · {r['canali']} · "
                f"{r['consegnati']}/{r['destinatari']} consegnati {r['protocollo']}",
                righe=righe,
            )
        )
    return Registro(
        titolo="Registro degli invii (con i destinatari)",
        colonne=[
            Colonna("Destinatario", "nome"),
            Colonna("Canale", "canale"),
            Colonna("Esito", "stato", sotto="esito"),
            Colonna("Inviato il", "inviato"),
        ],
        gruppi=gruppi,
        evidenza="consegne non riuscite.",
        firme=("segretario?",),
    )


registra(
    codice="comunicazioni.invii",
    titolo="Registro degli invii",
    modulo="Comunicazioni",
    descrizione="Comunicazioni partite: oggetto, finalità, canali, destinatari, consegne ed "
    "errori, "
    "protocollo; a richiesta ogni destinatario con l'esito.",
    permesso="comunicazioni.view_invio",
    costruisci=invii,
    filtri=_filtri,
)
