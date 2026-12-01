# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Filtri e tag dei registri: valore di una cella, formattazione (date, importi,
# *              sì/no), firme in calce secondo il registro.
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

from datetime import date, datetime
from decimal import Decimal

from django import template
from django.utils import timezone

from apps.organi import firme as servizio

register = template.Library()


@register.filter
def cella(riga, chiave):
    if riga is None:
        return None
    return riga.get(chiave) if isinstance(riga, dict) else getattr(riga, chiave, None)


@register.filter
def valore(v):
    if v is None or v == "":
        return ""
    if isinstance(v, bool):
        return "sì" if v else "no"
    if isinstance(v, Decimal):
        return f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    if isinstance(v, datetime):
        return (
            timezone.localtime(v).strftime("%d/%m/%Y %H:%M")
            if timezone.is_aware(v)
            else v.strftime("%d/%m/%Y %H:%M")
        )
    if isinstance(v, date):
        return v.strftime("%d/%m/%Y")
    return v


@register.inclusion_tag("pdf/_firme.html")
def firme_registro(registro, giorno):
    elenco = servizio.firme(*registro.firme, giorno=giorno) if registro.firme else []
    return {"firme": elenco, "timbro": servizio.timbro(None) if elenco else None}
