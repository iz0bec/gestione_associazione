# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Registri del volontariato: registro dei servizi (partecipanti, esito, ore,
# *              provenienza dell'iscrizione e della conferma, copertura assicurativa), ore per
# *              volontario, riepilogo per ambito.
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


def _filtri(utente):
    from .models import Ambito

    return {
        "ambito": forms.ModelChoiceField(
            queryset=Ambito.objects.all(), required=False, empty_label="Tutti gli ambiti"
        ),
        "stato": forms.ChoiceField(
            choices=[("svolto", "Svolti"), ("annullato", "Annullati"), ("tutti", "Tutti")],
            initial="svolto",
        ),
    }


def _servizi(f, utente):
    from apps.soci import sezioni

    from .models import Servizio

    qs = sezioni.filtra(
        Servizio.objects.select_related(
            "ambito", "sezione", "presenze_confermate_da", "evento", "protocollo_invito"
        ),
        utente,
    )
    qs = qs.filter(inizio__gte=_inizio(f["dal"]), inizio__lt=_fine(f["al"]))
    if f.get("sezione"):
        qs = qs.filter(sezione=f["sezione"])
    if f.get("ambito"):
        qs = qs.filter(ambito=f["ambito"])
    stato = f.get("stato") or "svolto"
    if stato != "tutti":
        qs = qs.filter(stato=stato)
    return qs.order_by("inizio")


def _iscrizione(p):
    from .models import Partecipazione

    if p.origine == Partecipazione.Origine.AREA:
        return "dall'area personale del socio"
    if p.origine == Partecipazione.Origine.PRESENZE:
        return "dalla timbratura (presenze)"
    return f"segreteria ({_utente(p.iscritta_da)})" if p.iscritta_da_id else "segreteria"


def servizi(f, utente):
    from apps.presenze.models import Presenza

    from . import servizi as vol

    gruppi, ore_tot = [], Decimal(0)
    for s in _servizi(f, utente):
        ore = {p.soggetto_id: p.ore for p in s.prestazioni.all()}
        timbrate = set(Presenza.objects.filter(servizio=s).values_list("soggetto_id", flat=True))
        giorno = timezone.localtime(s.inizio).date()
        righe = []
        for p in s.partecipazioni.select_related("soggetto", "iscritta_da").order_by(
            "soggetto__cognome", "soggetto__nome"
        ):
            if p.coperto is None and p.stato == "presente":
                coperto, perche = vol.copertura(p.soggetto, giorno)
                perche += " (calcolata oggi)"
            else:
                coperto, perche = p.coperto, p.copertura
            if s.stato != "svolto":
                conferma = ""
            elif p.soggetto_id in timbrate:
                conferma = "ore dalle timbrature"
            elif s.presenze_confermate_da_id:
                conferma = f"confermate da {_utente(s.presenze_confermate_da)}"
            else:
                conferma = "confermate"
            righe.append(
                {
                    "volontario": p.soggetto.nome_completo,
                    "esito": p.get_stato_display(),
                    "ore": ore.get(p.soggetto_id),
                    "iscrizione": _iscrizione(p),
                    "conferma": conferma,
                    "copertura": ("sì" if coperto else "NO") if p.stato == "presente" else "",
                    "perche": perche if p.stato == "presente" else "",
                    "_evidenza": p.stato == "presente" and not coperto,
                }
            )
        tot = sum((o for o in ore.values()), Decimal(0))
        ore_tot += tot
        presenti = sum(1 for r in righe if r["esito"] == "Presente")
        testa = (
            f"{timezone.localtime(s.inizio):%d/%m/%Y %H:%M}-{timezone.localtime(s.fine):%H:%M}"
            f"{' · ' + s.luogo if s.luogo else ''}{' · ' + str(s.ambito) if s.ambito_id else ''}"
            f" · posti {s.posti or 'senza limite'}, presenti {presenti}"
            f"{' · evento: ' + str(s.evento) if s.evento_id else ''}"
        )
        if s.protocollo_invito_id:
            testa += f" · su invito prot. {s.protocollo_invito.segnatura}"
        if s.ore_viaggio:
            testa += f" · viaggio {s.ore_viaggio.normalize():f} h a persona"
        if s.stato == "svolto" and s.presenze_confermate_il:
            testa += (
                f" · presenze confermate il {timezone.localtime(s.presenze_confermate_il):%d/%m/%Y}"
            )
        if s.stato == "annullato":
            testa += " · ANNULLATO"
        gruppi.append(
            Gruppo(
                titolo=f"{s.titolo} ({s.sezione})",
                intestazione=testa,
                righe=righe,
                totali={"ore": tot} if tot else {},
            )
        )
    return Registro(
        titolo="Registro dei servizi dei volontari",
        colonne=[
            Colonna("Volontario", "volontario", sotto="iscrizione"),
            Colonna("Esito", "esito", sotto="conferma"),
            Colonna("Ore", "ore", "n"),
            Colonna("Assicurato", "copertura", "c", sotto="perche"),
        ],
        gruppi=gruppi,
        totali={"ore": ore_tot} if gruppi else {},
        evidenza="presenti senza copertura assicurativa alla data del servizio.",
        firme=("segretario?", "presidente"),
    )


def ore_per_volontario(f, utente):
    from apps.soci import sezioni

    from . import servizi as vol

    ids = sezioni.id_sezioni(utente)
    filtro = [f["sezione"].pk] if f.get("sezione") else ids
    righe, tot = [], Decimal(0)
    dati = vol.riepilogo_periodo(f["dal"], f["al"], sezioni=filtro)
    for r in dati:
        tot += r["totale"]
        righe.append(
            {
                **r,
                "socio": "socio" if r["socio"] else "non socio",
                "registro": "nel registro" if r["nel_registro"] else "occasionale",
            }
        )
    return Registro(
        titolo="Ore di volontariato per volontario",
        colonne=[
            Colonna("Volontario", "nome", sotto="registro"),
            Colonna("Socio", "socio"),
            Colonna("Servizi", "n_servizi", "n"),
            Colonna("Ore servizi e attività", "servizi", "n"),
            Colonna("Ore progetti", "progetti", "n"),
            Colonna("Totale ore", "totale", "n"),
        ],
        righe=righe,
        totali={"totale": tot},
        firme=("presidente",),
        orizzontale=False,
    )


def ambiti(f, utente):
    from apps.soci import sezioni

    from . import servizi as vol

    filtro = [f["sezione"].pk] if f.get("sezione") else sezioni.id_sezioni(utente)
    righe = vol.riepilogo_ambiti(f["dal"], f["al"], sezioni=filtro)
    tot = {k: sum((r[k] for r in righe if r[k] is not None), Decimal(0)) for k in ("ore", "valore")}
    tot["servizi"] = sum(r["servizi"] for r in righe)
    return Registro(
        titolo="Riepilogo del volontariato per ambito",
        sottotitolo="Per la relazione di missione e il bilancio sociale: servizi svolti, persone "
        "distinte, ore e valore del tempo donato.",
        colonne=[
            Colonna("Ambito", "ambito"),
            Colonna("Servizi svolti", "servizi", "n"),
            Colonna("Persone", "persone", "n"),
            Colonna("Ore", "ore", "n"),
            Colonna("Valore (€)", "valore", "n"),
        ],
        righe=righe,
        totali={k: v for k, v in tot.items() if v},
        firme=("presidente",),
        orizzontale=False,
    )


comuni = {"modulo": "Volontariato", "sezione": True}
registra(
    codice="volontariato.servizi",
    titolo="Registro dei servizi",
    costruisci=servizi,
    descrizione="Ogni servizio con i partecipanti: esito, ore, chi li ha iscritti e confermati, "
    "copertura assicurativa alla data.",
    permesso="volontariato.view_servizio",
    filtri=_filtri,
    **comuni,
)
registra(
    codice="volontariato.ore",
    titolo="Ore per volontario",
    costruisci=ore_per_volontario,
    descrizione="Servizi e ore di ciascuno nel periodo (anche quelle dei progetti).",
    permesso="volontariato.view_volontario",
    **comuni,
)
registra(
    codice="volontariato.ambiti",
    titolo="Riepilogo per ambito",
    costruisci=ambiti,
    descrizione="Servizi, persone, ore e valore per ambito: i numeri della relazione di missione.",
    permesso="volontariato.view_volontario",
    **comuni,
)
