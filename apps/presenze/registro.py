# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Registro delle presenze: per ogni entrata e uscita da dove è arrivata
# *              (lettore e postazione, banco della segreteria con l'utente, correzione),
# *              righe del periodo con i filtri, raggruppamento per persona, griglia
# *              mensile, esportazione CSV.
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

import calendar
import csv
from collections import OrderedDict
from datetime import date, timedelta
from decimal import Decimal

from django.utils import timezone

from .models import Presenza, Timbratura


def _utente(u):
    return (u.get_full_name() or u.get_username()) if u else ""


def provenienza(presenza, timbratura, momento):
    """Da dove è arrivato l'orario: lettore (dispositivo e postazione), banco della segreteria
    (con l'utente) o correzione (con chi l'ha fatta)."""
    if momento is None:
        return ""
    if timbratura is None or timbratura.momento != momento:
        if presenza.corretta_da_id:
            return f"correzione di {_utente(presenza.corretta_da)}"
        return "orario senza lettura registrata"
    dove = f" · {timbratura.postazione}" if timbratura.postazione_id else ""
    if timbratura.origine == Timbratura.Origine.LETTORE:
        dispositivo = timbratura.cliente_api.nome if timbratura.cliente_api_id else "dispositivo"
        return f"lettore «{dispositivo}»{dove}"
    chi = _utente(timbratura.registrata_da)
    return f"banco della segreteria{f' ({chi})' if chi else ''}{dove}"


def filtra(queryset, *, dal, al, sezione=None, postazione=None, soggetto=None, servizio=None):
    inizio = timezone.make_aware(timezone.datetime.combine(dal, timezone.datetime.min.time()))
    fine = timezone.make_aware(
        timezone.datetime.combine(al + timedelta(days=1), timezone.datetime.min.time())
    )
    qs = queryset.exclude(stato=Presenza.Stato.ANNULLATA).filter(
        **{"entrata__gte": inizio, "entrata__lt": fine}
    ) | queryset.exclude(stato=Presenza.Stato.ANNULLATA).filter(
        entrata__isnull=True, uscita__gte=inizio, uscita__lt=fine
    )
    if sezione:
        qs = qs.filter(sezione=sezione)
    if postazione:
        qs = qs.filter(postazione=postazione)
    if soggetto:
        qs = qs.filter(soggetto=soggetto)
    if servizio:
        qs = qs.filter(servizio=servizio)
    return qs.select_related(
        "soggetto", "postazione", "servizio", "corretta_da", "sezione",
        "timbratura_entrata__cliente_api", "timbratura_entrata__postazione",
        "timbratura_entrata__registrata_da",
        "timbratura_uscita__cliente_api", "timbratura_uscita__postazione",
        "timbratura_uscita__registrata_da",
    )  # fmt: skip


def righe(qs):
    """Righe del registro in ordine cronologico."""
    elenco = []
    for p in sorted(qs, key=lambda p: (p.entrata or p.uscita, p.soggetto.cognome, p.pk)):
        elenco.append({
            "presenza": p,
            "giorno": p.giorno,
            "persona": p.soggetto.nome_completo,
            "entrata": p.entrata and timezone.localtime(p.entrata),
            "uscita": p.uscita and timezone.localtime(p.uscita),
            "ore": p.durata,
            "da_entrata": provenienza(p, p.timbratura_entrata, p.entrata),
            "da_uscita": provenienza(p, p.timbratura_uscita, p.uscita),
            "servizio": str(p.servizio.titolo) if p.servizio_id else "",
            "stato": p.get_stato_display(),
            "incompleta": p.stato == Presenza.Stato.INCOMPLETA or p.durata is None,
            "nota": p.nota,
            "corretta_da": _utente(p.corretta_da),
        })  # fmt: skip
    return elenco


def totale(elenco):
    return sum((r["ore"] for r in elenco if r["ore"]), Decimal(0))


def per_persona(elenco):
    gruppi = OrderedDict()
    for r in sorted(
        elenco, key=lambda r: (r["presenza"].soggetto.cognome, r["presenza"].soggetto.nome)
    ):
        gruppi.setdefault(r["persona"], []).append(r)
    return [{"persona": k, "righe": v, "totale": totale(v)} for k, v in gruppi.items()]


def griglia(elenco, anno, mese):
    """Persone per righe, giorni del mese per colonne, ore nelle caselle."""
    giorni = calendar.monthrange(anno, mese)[1]
    persone = OrderedDict()
    for r in elenco:
        if r["giorno"].year != anno or r["giorno"].month != mese:
            continue
        riga = persone.setdefault(r["persona"], {"ore": [Decimal(0)] * giorni, "dubbi": set()})
        if r["ore"]:
            riga["ore"][r["giorno"].day - 1] += r["ore"]
        if r["incompleta"]:
            riga["dubbi"].add(r["giorno"].day)
    righe_g = [
        {"persona": n, "giorni": [(o, (i + 1) in v["dubbi"]) for i, o in enumerate(v["ore"])],
         "totale": sum(v["ore"], Decimal(0))}
        for n, v in sorted(persone.items())
    ]  # fmt: skip
    colonne = [sum((r["giorni"][i][0] for r in righe_g), Decimal(0)) for i in range(giorni)]
    return {
        "giorni": list(range(1, giorni + 1)),
        "fine_settimana": [date(anno, mese, g).weekday() >= 5 for g in range(1, giorni + 1)],
        "righe": righe_g, "colonne": colonne, "totale": sum(colonne, Decimal(0)),
    }  # fmt: skip


INTESTAZIONE_CSV = ["giorno", "persona", "entrata", "uscita", "ore", "entrata da", "uscita da",
                    "servizio", "stato", "corretta da", "nota"]  # fmt: skip


def scrivi_csv(elenco, destinazione):
    w = csv.writer(destinazione, delimiter=";")
    w.writerow(INTESTAZIONE_CSV)
    for r in elenco:
        w.writerow([
            r["giorno"].isoformat(), r["persona"],
            r["entrata"].strftime("%H:%M") if r["entrata"] else "",
            r["uscita"].strftime("%H:%M") if r["uscita"] else "",
            str(r["ore"]).replace(".", ",") if r["ore"] is not None else "",
            r["da_entrata"], r["da_uscita"], r["servizio"], r["stato"], r["corretta_da"], r["nota"],
        ])  # fmt: skip
