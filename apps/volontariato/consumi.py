"""
******************************************************
* Progetto:    Gestione Associazione
* Autore:      Bartolomeo Santoro aka IZ0BEC
* Email:       info@iz0bec.info
* Descrizione: Materiale di consumo nei servizi (modulo Scorte acceso): articoli richiesti dal
*              servizio o dal modello (a persona o per il servizio), consumi registrati dalla
*              segreteria o dal responsabile come scarichi delle scorte, riepilogo per l'ordine
*              di servizio e il resoconto
* Licenza:     CC0 1.0 Universal (pubblico dominio)
* SPDX-License-Identifier: CC0-1.0
******************************************************
"""

from collections import defaultdict
from datetime import date
from decimal import Decimal

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from .models import ScortaModello, ScortaRichiesta, Servizio
from .servizi import OperazioneNonValida, puo_resocontare


def attivo():
    from apps.core import moduli

    return "magazzino" not in moduli.spenti()


def articoli(sezioni=None):
    """Articoli attivi proponibili: quelli dell'ente e delle sezioni indicate (None: tutti)."""
    from apps.magazzino.models import Articolo

    qs = Articolo.objects.filter(attivo=True)
    if sezioni is not None:
        qs = qs.filter(Q(sezione__isnull=True) | Q(sezione__in=sezioni))
    return qs.order_by("nome")


def a_persona_di(articolo):
    """Il monouso si conta a persona, il resto per il servizio."""
    return articolo.categoria == "monouso"


def _articolo_per(servizio, articolo):
    """L'articolo da usare nel servizio: lo stesso se è dell'ente o della sezione del servizio,
    altrimenti quello con lo stesso nome (nella sezione del servizio o dell'ente)."""
    from apps.magazzino.models import Articolo

    if articolo.sezione_id in (None, servizio.sezione_id):
        return articolo
    return (Articolo.objects.filter(nome=articolo.nome, attivo=True)
            .filter(Q(sezione=servizio.sezione) | Q(sezione__isnull=True))
            .order_by("sezione").first())  # fmt: skip


def copia_da_modello(servizio, modello):
    """Il materiale del modello, se il servizio non ne indica."""
    if ScortaRichiesta.objects.filter(servizio=servizio).exists():
        return
    for r in ScortaModello.objects.filter(modello=modello).select_related("articolo"):
        if art := _articolo_per(servizio, r.articolo):
            ScortaRichiesta.objects.get_or_create(
                servizio=servizio, articolo=art,
                defaults={"quantita": r.quantita, "a_persona": r.a_persona},
            )  # fmt: skip


def salva_richiesti(istanza, quantita):
    """Allinea il materiale richiesto del servizio o del modello: `quantita` {articolo: q}."""
    modello = ScortaRichiesta if isinstance(istanza, Servizio) else ScortaModello
    chiave = "servizio" if modello is ScortaRichiesta else "modello"
    esistenti = {r.articolo_id: r for r in modello.objects.filter(**{chiave: istanza})}
    for art, q in quantita.items():
        r = esistenti.pop(art.pk, None)
        if r is None:
            modello.objects.create(**{chiave: istanza}, articolo=art, quantita=q,
                                   a_persona=a_persona_di(art))  # fmt: skip
        elif r.quantita != q:
            r.quantita = q
            r.save(update_fields=["quantita"])
    for r in esistenti.values():
        r.delete()


def _persone(servizio):
    if servizio.stato == Servizio.Stato.SVOLTO:
        return servizio.partecipazioni.filter(stato="presente").count()
    return servizio.iscritti().count()


def _consumati(servizio):
    from apps.magazzino.servizi import validi

    tot = defaultdict(Decimal)
    for m in validi().filter(servizio=servizio):
        tot[m.articolo_id] -= m.segno * m.quantita
    return tot


def riepilogo(servizio):
    """Righe del materiale di consumo: richiesto (previsto per le persone del servizio) e
    consumato, con i luoghi da cui prelevare (giacenza > 0)."""
    if not attivo():
        return []
    from apps.magazzino.models import Articolo
    from apps.magazzino.servizi import giacenze_articolo

    consumati = _consumati(servizio)
    persone = _persone(servizio)
    righe = []
    for r in servizio.scorte_richieste.select_related("articolo").order_by("articolo__nome"):
        previsto = r.quantita * persone if r.a_persona else r.quantita
        righe.append({"richiesta": r, "articolo": r.articolo, "quantita": r.quantita,
                      "a_persona": r.a_persona, "previsto": previsto,
                      "consumato": consumati.pop(r.articolo_id, Decimal(0))})  # fmt: skip
    for art in Articolo.objects.filter(pk__in=list(consumati)).order_by("nome"):
        righe.append({"richiesta": None, "articolo": art, "quantita": None, "a_persona": False,
                      "previsto": None, "consumato": consumati[art.pk]})  # fmt: skip
    for r in righe:
        r["da_registrare"] = max((r["previsto"] or 0) - r["consumato"], Decimal(0))
        per_luogo = defaultdict(Decimal)
        for g in giacenze_articolo(r["articolo"]):
            per_luogo[g["luogo"]] += g["quantita"]
        r["luoghi"] = sorted(((luogo, q) for luogo, q in per_luogo.items() if q > 0),
                             key=lambda x: -x[1])  # fmt: skip
        r["disponibile"] = sum((q for _l, q in r["luoghi"]), Decimal(0))
    return righe


@transaction.atomic
def registra(servizio, righe, *, utente=None, soggetto=None):
    """Scarica dalle scorte il materiale consumato nel servizio: `righe` [(articolo, luogo, q)].
    La segreteria (utente) o il responsabile dall'area personale (soggetto)."""
    from apps.magazzino import servizi as scorte

    if not attivo():
        raise OperazioneNonValida("Il modulo Scorte è spento.")
    if not puo_resocontare(servizio, utente=utente, soggetto=soggetto):
        raise OperazioneNonValida("Solo il responsabile del servizio o la segreteria.")
    if servizio.stato == Servizio.Stato.ANNULLATO:
        raise OperazioneNonValida("Il servizio è annullato.")
    righe = [(a, luogo, q) for a, luogo, q in righe if q]
    if not righe:
        raise OperazioneNonValida("Indica le quantità consumate.")
    giorno = min(date.today(), timezone.localtime(servizio.inizio).date())
    motivo = f"Registrato dal responsabile {soggetto.nome_completo}" if soggetto else ""
    fatti = 0
    for articolo, luogo, q in righe:
        if articolo.sezione_id not in (None, servizio.sezione_id):
            raise OperazioneNonValida(f"«{articolo}» è di un'altra sezione.")
        try:
            scorte.scarica(articolo, luogo, q, causale="servizio", data=giorno, utente=utente,
                           servizio=servizio, motivo=motivo)  # fmt: skip
        except scorte.OperazioneNonValida as e:
            raise OperazioneNonValida(f"{articolo}: {' '.join(e.messages)}") from None
        fatti += 1
    return fatti
