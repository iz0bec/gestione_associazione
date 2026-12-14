# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Volontariato: iscrizione e cessazione nel registro (anche di più soci insieme e
# *              automatica), copertura assicurativa, servizi con iscrizioni e conferma delle
# *              presenze, ore, riepiloghi, tipi di servizio e resoconto del responsabile. Le viste
# *              chiamano solo queste funzioni.
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

from collections import defaultdict
from datetime import date
from decimal import Decimal

from django.db import transaction
from django.db.models import Q, Sum
from django.utils import timezone

from apps.core.audit import Azione, registra
from apps.core.numerazione import prossimo_numero

from .models import (
    DpiModello,
    DpiRichiesto,
    Impostazioni,
    Partecipazione,
    Prestazione,
    Resoconto,
    Servizio,
    Volontario,
)

SEQUENZA = "registro_volontari"


class OperazioneNonValida(Exception):
    pass


def impostazioni():
    return Impostazioni.corrente()


def iscrizione_attiva(soggetto):
    return Volontario.objects.filter(soggetto=soggetto, cessato_il__isnull=True).first()


def _socio(soggetto):
    return getattr(soggetto, "socio", None)


# --- registro ---------------------------------------------------------------------------------


@transaction.atomic
def iscrivi(soggetto, utente, *, data=None, sezione=None, ambiti=(), polizza="",
            polizza_scadenza=None, note="", origine=Volontario.Origine.MANUALE):  # fmt: skip
    """Iscrive la persona nel registro dei volontari con il prossimo numero d'ordine."""
    from apps.soci.models import Sezione

    if soggetto.tipo != soggetto.Tipo.PERSONA:
        raise OperazioneNonValida("Nel registro dei volontari si iscrivono solo persone.")
    if iscrizione_attiva(soggetto):
        raise OperazioneNonValida(f"{soggetto.nome_completo} è già nel registro dei volontari.")
    socio = _socio(soggetto)
    v = Volontario(
        soggetto=soggetto,
        numero=prossimo_numero(SEQUENZA),
        sezione=sezione or (socio.sezione if socio else Sezione.predefinita()),
        iscritto_il=data or date.today(),
        polizza=polizza,
        polizza_scadenza=polizza_scadenza,
        note=note,
        origine=origine,
        creato_da=utente,
        modificato_da=utente,
    )
    v.save()
    if ambiti:
        v.ambiti.set(ambiti)
    registra(Azione.CREAZIONE, v, utente=utente, numero=v.numero, origine=origine)
    return v


@transaction.atomic
def cessa(volontario, utente, *, data=None, motivo=""):
    if not volontario.attivo:
        raise OperazioneNonValida("L'iscrizione è già cessata.")
    data = data or date.today()
    if data < volontario.iscritto_il:
        raise OperazioneNonValida("La cessazione non può precedere l'iscrizione.")
    volontario.cessato_il, volontario.motivo_cessazione = data, motivo[:255]
    volontario.modificato_da = utente
    volontario.save(update_fields=["cessato_il", "motivo_cessazione", "modificato_da",
                                   "modificato_il"])  # fmt: skip
    registra(Azione.MODIFICA, volontario, utente=utente, cessato_il=str(data), motivo=motivo)
    return volontario


def soci_iscrivibili(*, criterio="in_regola", anno=None, sezioni=None):
    """Soci attivi non ancora nel registro: tutti, o solo quelli con la tessera dell'anno."""
    from apps.soci.models import Socio

    qs = Socio.objects.attivi().select_related("soggetto", "sezione")
    if criterio == "in_regola":
        from apps.soci.models import Tessera

        qs = qs.filter(pk__in=Tessera.objects.valide().filter(anno=anno or date.today().year)
                       .values("socio"))  # fmt: skip
    if sezioni is not None:
        qs = qs.filter(sezione__in=sezioni)
    attivi = Volontario.objects.attivi().values("soggetto")
    return qs.exclude(soggetto__in=attivi).order_by("soggetto__cognome", "soggetto__nome")


@transaction.atomic
def iscrivi_soci(soci, utente, *, data=None, origine=Volontario.Origine.MASSIVA):
    """Iscrive più soci insieme (chi c'è già è saltato). Restituisce le nuove iscrizioni."""
    nuove = []
    for socio in soci:
        if iscrizione_attiva(socio.soggetto) is None:
            nuove.append(iscrivi(socio.soggetto, utente, data=data, sezione=socio.sezione,
                                 origine=origine))  # fmt: skip
    return nuove


def _automatica(soggetto, giorno, utente, *, motivo):
    """Iscrizione automatica dei soci, se prevista dalle impostazioni."""
    imp = impostazioni()
    socio = _socio(soggetto)
    if socio is None or socio.stato != socio.Stato.ATTIVO or imp.iscrizione_automatica == "no":
        return None
    if motivo == "tessera" and imp.iscrizione_automatica != Impostazioni.Automatica.TESSERA:
        return None
    if iscrizione_attiva(soggetto):
        return None
    return iscrivi(soggetto, utente, data=min(giorno, date.today()), sezione=socio.sezione,
                   origine=Volontario.Origine.AUTOMATICA)  # fmt: skip


def dopo_tessera(sender, instance, created, **kwargs):
    """Segnale: alla nuova tessera, iscrizione automatica del socio (se impostata)."""
    if not created or instance.annullata or kwargs.get("raw"):
        return
    tessera = instance

    def iscrivi_socio():
        from apps.soci.models import Socio

        socio = Socio.objects.select_related("soggetto").get(pk=tessera.socio_id)
        with transaction.atomic():
            _automatica(socio.soggetto, tessera.data_rilascio, tessera.creato_da, motivo="tessera")

    transaction.on_commit(iscrivi_socio)


# --- copertura assicurativa ----------------------------------------------------------------


def copertura(soggetto, giorno=None):
    """(coperto, spiegazione) per l'attività di volontariato in quel giorno."""
    giorno = giorno or date.today()
    imp = impostazioni()
    socio = _socio(soggetto)
    if (socio and imp.soci_assicurati
            and socio.tessere.valide().filter(anno=giorno.year).exists()):  # fmt: skip
        return True, f"socio con la tessera {giorno.year}"
    v = iscrizione_attiva(soggetto)
    if v and v.polizza and (v.polizza_scadenza is None or v.polizza_scadenza >= giorno):
        return True, f"polizza {v.polizza}"
    if socio and imp.soci_assicurati:
        return False, f"senza la tessera {giorno.year}: non risulta assicurato"
    return False, "nessuna copertura assicurativa indicata"


# --- servizi -----------------------------------------------------------------------------------


def _controlla_date(servizio):
    if servizio.fine <= servizio.inizio:
        raise OperazioneNonValida("La fine deve venire dopo l'inizio.")


@transaction.atomic
def salva_servizio(form, utente):
    nuovo = form.instance.pk is None
    servizio = form.save(commit=False)
    if not nuovo and servizio.stato != Servizio.Stato.PROGRAMMATO:
        raise OperazioneNonValida("Si modifica solo un servizio ancora da svolgere.")
    _controlla_date(servizio)
    if nuovo:
        servizio.creato_da = utente
    servizio.modificato_da = utente
    servizio.save()
    form.save_m2m()  # qualifiche e dispositivi richiesti
    form.salva_quantita(servizio)
    form.salva_scorte(servizio)
    if nuovo and servizio.tipo_id:  # vuoti: quelli del modello
        from . import consumi

        if consumi.attivo():
            consumi.copia_da_modello(servizio, servizio.tipo)
        if not servizio.qualifiche_richieste.exists():
            servizio.qualifiche_richieste.set(servizio.tipo.qualifiche_richieste.all())
        if not servizio.dpi_richiesti.exists():
            DpiRichiesto.objects.bulk_create(
                DpiRichiesto(servizio=servizio, bene_id=r.bene_id, quantita=r.quantita)
                for r in DpiModello.objects.filter(modello_id=servizio.tipo_id)
            )
    registra(Azione.CREAZIONE if nuovo else Azione.MODIFICA, servizio, utente=utente)
    return servizio


def _quando(giorno, ora, durata):
    from datetime import datetime, time, timedelta

    inizio = timezone.make_aware(datetime.combine(giorno, ora or time(9, 0)))
    return inizio, inizio + timedelta(hours=float(durata or 2))


def iniziali_da_modello(modello, giorno):
    """Valori proposti per un nuovo servizio creato dal modello, nel giorno indicato."""
    inizio, fine = _quando(giorno, modello.ora_inizio, modello.durata_ore)
    return {
        "tipo": modello.pk, "titolo": modello.titolo or modello.nome,
        "ambito": modello.ambito_id, "luogo": modello.luogo, "descrizione": modello.testo,
        "note_servizio": modello.note_servizio,
        "inizio": inizio, "fine": fine, "posti": modello.posti,
        "ore_viaggio": modello.ore_viaggio, "aperto_area": modello.aperto_area,
        "responsabile": modello.responsabile_id,
        "qualifiche_richieste": [t.pk for t in modello.qualifiche_richieste.all()],
        "dpi_richiesti": [b.pk for b in modello.dpi_richiesti.all()],
        "quantita_dpi": _quantita(DpiModello, modello=modello),
        **_scorte(modello),
    }  # fmt: skip


def iniziali_da_servizio(servizio):
    """Valori per duplicare un servizio: stessi dati e orari, nel prossimo giorno della settimana
    uguale a quello del servizio (da domani in poi)."""
    from datetime import timedelta

    inizio = timezone.localtime(servizio.inizio)
    domani = timezone.localdate() + timedelta(days=1)
    giorno = domani + timedelta(days=(inizio.weekday() - domani.weekday()) % 7)
    nuovo_inizio = timezone.make_aware(
        inizio.replace(year=giorno.year, month=giorno.month, day=giorno.day, tzinfo=None)
    )
    return {
        "tipo": servizio.tipo_id, "titolo": servizio.titolo, "ambito": servizio.ambito_id,
        "sezione": servizio.sezione_id, "luogo": servizio.luogo,
        "descrizione": servizio.descrizione, "note_servizio": servizio.note_servizio,
        "inizio": nuovo_inizio,
        "fine": nuovo_inizio + (servizio.fine - servizio.inizio), "posti": servizio.posti,
        "ore_viaggio": servizio.ore_viaggio, "aperto_area": servizio.aperto_area,
        "responsabile": servizio.responsabile_id, "evento": None,
        "qualifiche_richieste": [t.pk for t in servizio.qualifiche_richieste.all()],
        "dpi_richiesti": [b.pk for b in servizio.dpi_richiesti.all()],
        "quantita_dpi": _quantita(DpiRichiesto, servizio=servizio),
        **_scorte(servizio),
    }  # fmt: skip


def modello_da_servizio(servizio):
    """Valori per creare un modello partendo da un servizio già fatto."""
    inizio = timezone.localtime(servizio.inizio)
    return {
        "nome": servizio.titolo[:100], "titolo": servizio.titolo, "ambito": servizio.ambito_id,
        "luogo": servizio.luogo, "testo": servizio.descrizione,
        "note_servizio": servizio.note_servizio, "ora_inizio": inizio.time(),
        "durata_ore": servizio.ore_previste, "posti": servizio.posti,
        "ore_viaggio": servizio.ore_viaggio, "aperto_area": servizio.aperto_area,
        "responsabile": servizio.responsabile_id,
        "qualifiche_richieste": [t.pk for t in servizio.qualifiche_richieste.all()],
        "dpi_richiesti": [b.pk for b in servizio.dpi_richiesti.all()],
        "quantita_dpi": _quantita(DpiRichiesto, servizio=servizio),
        **_scorte(servizio),
    }  # fmt: skip


def avvisi_servizio(servizio):
    """Cose da sistemare nella scheda del servizio (responsabile mancante, DPI non ritirati)."""
    avvisi = []
    if servizio.tipo_id and servizio.tipo.responsabile_richiesto and not servizio.responsabile_id:
        avvisi.append(f"Il modello «{servizio.tipo}» richiede un responsabile del servizio.")
    if servizio.stato != Servizio.Stato.ANNULLATO:
        aperti = servizio.distribuzioni_dpi.filter(restituito_il__isnull=True).count()
        if aperti and servizio.fine <= timezone.now():
            avvisi.append(f"{aperti} DPI non ancora ritirati.")
    return avvisi


@transaction.atomic
def salva_tipo_servizio(form, utente):
    from apps.core.audit import campi_modificati

    nuovo = form.instance.pk is None
    dettagli = {} if nuovo else campi_modificati(form)
    tipo = form.save()
    form.salva_quantita(tipo)
    form.salva_scorte(tipo)
    registra(Azione.CREAZIONE if nuovo else Azione.MODIFICA, tipo, utente=utente, **dettagli)
    return tipo


def _scorte(istanza):
    """Materiale di consumo richiesto, per i valori iniziali di un modulo."""
    righe = {r.articolo_id: r.quantita for r in istanza.scorte_richieste.all()}
    return {"scorte_richieste": list(righe), "quantita_scorte": righe}


def _quantita(attraverso, **filtro):
    return {r.bene_id: r.quantita for r in attraverso.objects.filter(**filtro)}


def puo_resocontare(servizio, *, utente=None, soggetto=None):
    if utente is not None:
        return utente.has_perm("volontariato.gestisci_volontariato")
    return soggetto is not None and servizio.responsabile_id == soggetto.pk


@transaction.atomic
def salva_resoconto(servizio, andamento, criticita="", *, utente=None, soggetto=None):
    """Resoconto di fine servizio: la segreteria (utente) o il responsabile (soggetto, dall'area
    personale). Si scrive dall'inizio del servizio in poi, anche dopo la chiusura."""
    if not puo_resocontare(servizio, utente=utente, soggetto=soggetto):
        raise OperazioneNonValida("Solo il responsabile del servizio o la segreteria.")
    if servizio.stato == Servizio.Stato.ANNULLATO:
        raise OperazioneNonValida("Il servizio è annullato.")
    if servizio.inizio > timezone.now():
        raise OperazioneNonValida("Il resoconto si scrive dopo l'inizio del servizio.")
    andamento = (andamento or "").strip()
    if not andamento:
        raise OperazioneNonValida("Descrivi com'è andato il servizio.")
    r, nuovo = Resoconto.objects.update_or_create(
        servizio=servizio,
        defaults={"andamento": andamento, "criticita": (criticita or "").strip(),
                  "compilato_da": utente, "compilato_da_soggetto": soggetto},
    )  # fmt: skip
    registra(Azione.CREAZIONE if nuovo else Azione.MODIFICA, servizio, utente=utente,
             resoconto=True, **({"da": soggetto.nome_completo} if soggetto else {}),
             **({"criticita": True} if r.criticita else {}))  # fmt: skip
    return r


@transaction.atomic
def annulla_servizio(servizio, utente, motivo=""):
    if servizio.stato != Servizio.Stato.PROGRAMMATO:
        raise OperazioneNonValida("Si annulla solo un servizio ancora da svolgere.")
    servizio.stato, servizio.modificato_da = Servizio.Stato.ANNULLATO, utente
    servizio.save(update_fields=["stato", "modificato_da", "modificato_il"])
    registra(Azione.MODIFICA, servizio, utente=utente, stato="annullato", motivo=motivo)


@transaction.atomic
def iscrivi_a_servizio(servizio, soggetto, *, origine=Partecipazione.Origine.SEGRETERIA,
                       utente=None):  # fmt: skip
    """Iscrive la persona al servizio. Restituisce (partecipazione, avviso sulla copertura e
    sulle qualifiche richieste mancanti; l'iscrizione resta possibile)."""
    servizio = Servizio.objects.select_for_update().get(pk=servizio.pk)
    if servizio.stato != Servizio.Stato.PROGRAMMATO:
        raise OperazioneNonValida("Il servizio non accetta più iscrizioni.")
    if origine == Partecipazione.Origine.AREA and servizio.inizio <= timezone.now():
        raise OperazioneNonValida("Il servizio è già iniziato.")
    p = Partecipazione.objects.filter(servizio=servizio, soggetto=soggetto).first()
    if p and p.stato != Partecipazione.Stato.RITIRATO:
        raise OperazioneNonValida(f"{soggetto.nome_completo} è già iscritto.")
    if servizio.posti is not None and servizio.posti_liberi == 0:
        raise OperazioneNonValida("Non ci sono più posti liberi.")
    if p:
        p.stato, p.origine = Partecipazione.Stato.ISCRITTO, origine
        p.save(update_fields=["stato", "origine"])
    else:
        p = Partecipazione.objects.create(servizio=servizio, soggetto=soggetto, origine=origine,
                                          iscritta_da=utente)  # fmt: skip
    registra(Azione.MODIFICA, servizio, utente=utente, iscritto=soggetto.nome_completo,
             origine=origine)  # fmt: skip
    from .qualifiche import avviso_iscrizione

    coperto, perche = copertura(soggetto, timezone.localtime(servizio.inizio).date())
    avvisi = [] if coperto else [f"{soggetto.nome_completo}: {perche}."]
    if senza := avviso_iscrizione(servizio, soggetto):
        avvisi.append(senza)
    return p, " ".join(avvisi) or None


@transaction.atomic
def ritira_da_servizio(partecipazione, utente=None):
    if partecipazione.servizio.stato != Servizio.Stato.PROGRAMMATO:
        raise OperazioneNonValida("Il servizio è già chiuso.")
    partecipazione.stato = Partecipazione.Stato.RITIRATO
    partecipazione.save(update_fields=["stato"])
    registra(Azione.MODIFICA, partecipazione.servizio, utente=utente,
             ritirato=partecipazione.soggetto.nome_completo)  # fmt: skip


def _registra_prestazione(soggetto, giorno, ore, utente, *, ambito=None, servizio=None,
                          descrizione="", sezione=None):  # fmt: skip
    """Crea le ore, con l'iscrizione automatica dei soci e il segno «occasionale» per gli altri."""
    from apps.soci.models import Sezione

    _automatica(soggetto, giorno, utente, motivo="servizio")
    v = (
        Volontario.objects.filter(soggetto=soggetto, iscritto_il__lte=giorno)
        .filter(Q(cessato_il__isnull=True) | Q(cessato_il__gte=giorno))
        .first()
    )
    socio = _socio(soggetto)
    return Prestazione.objects.create(
        soggetto=soggetto, data=giorno, ore=ore, ambito=ambito, servizio=servizio,
        descrizione=descrizione[:255], occasionale=v is None,
        sezione=sezione or (v.sezione if v else socio.sezione if socio else Sezione.predefinita()),
        creato_da=utente, modificato_da=utente,
    )  # fmt: skip


@transaction.atomic
def chiudi_servizio(servizio, utente, ore_presenti):
    """Conferma le presenze: {soggetto: ore} per chi c'era (anche chi non era iscritto); gli
    altri iscritti risultano assenti. Restituisce gli avvisi (occasionali, senza copertura)."""
    servizio = Servizio.objects.select_for_update().get(pk=servizio.pk)
    if servizio.stato != Servizio.Stato.PROGRAMMATO:
        raise OperazioneNonValida("Le presenze di questo servizio sono già confermate.")
    if not ore_presenti:
        raise OperazioneNonValida("Indica almeno un presente (o annulla il servizio).")
    giorno = timezone.localtime(servizio.inizio).date()
    avvisi = []
    for p in servizio.partecipazioni.exclude(stato=Partecipazione.Stato.RITIRATO):
        if p.soggetto not in ore_presenti:
            p.stato = Partecipazione.Stato.ASSENTE
            p.save(update_fields=["stato"])
    for soggetto, ore in ore_presenti.items():
        coperto, perche = copertura(soggetto, giorno)
        Partecipazione.objects.update_or_create(
            servizio=servizio, soggetto=soggetto,
            defaults={"stato": Partecipazione.Stato.PRESENTE, "coperto": coperto,
                      "copertura": perche[:255]},
            create_defaults={"stato": Partecipazione.Stato.PRESENTE, "coperto": coperto,
                             "copertura": perche[:255], "iscritta_da": utente},
        )  # fmt: skip
        prest = _registra_prestazione(soggetto, giorno, ore, utente, ambito=servizio.ambito,
                                      servizio=servizio, descrizione=servizio.titolo,
                                      sezione=servizio.sezione)  # fmt: skip
        if prest.occasionale:
            avvisi.append(f"{soggetto.nome_completo} non è nel registro: ore occasionali.")
        if not coperto:
            avvisi.append(f"{soggetto.nome_completo}: {perche}.")
    servizio.stato, servizio.modificato_da = Servizio.Stato.SVOLTO, utente
    servizio.presenze_confermate_il, servizio.presenze_confermate_da = timezone.now(), utente
    servizio.save(update_fields=["stato", "modificato_da", "modificato_il",
                                 "presenze_confermate_il", "presenze_confermate_da"])  # fmt: skip
    from apps.presenze.servizi import dopo_chiusura_servizio

    dopo_chiusura_servizio(servizio)
    if aperti := servizio.distribuzioni_dpi.filter(restituito_il__isnull=True).count():
        avvisi.append(f"{aperti} DPI distribuiti non sono ancora stati ritirati: registra la "
                      "restituzione con l'esito.")  # fmt: skip
    registra(Azione.MODIFICA, servizio, utente=utente, stato="svolto",
             presenti=len(ore_presenti))  # fmt: skip
    return avvisi


@transaction.atomic
def registra_ore(form, utente):
    """Ore prestate fuori da un servizio (es. riordino dell'archivio)."""
    d = form.cleaned_data
    prest = _registra_prestazione(
        d["soggetto"], d["data"], d["ore"], utente,
        ambito=d.get("ambito"), descrizione=d.get("descrizione", ""),
    )  # fmt: skip
    registra(Azione.CREAZIONE, prest, utente=utente, ore=str(prest.ore))
    return prest


@transaction.atomic
def elimina_ore(prestazione, utente):
    if prestazione.servizio_id:
        raise OperazioneNonValida("Le ore di un servizio si correggono dal servizio.")
    registra(Azione.ELIMINAZIONE, prestazione, utente=utente, ore=str(prestazione.ore))
    prestazione.delete()


# --- riepiloghi ----------------------------------------------------------------------------


def ore_di(soggetto, anno):
    """Ore di una persona nell'anno: quelle del volontariato e quelle dei progetti."""
    from apps.progetti.models import OreVolontariato

    righe = [
        {"data": p.data, "ore": p.ore, "attivita": p.descrizione or str(p.ambito or "")}
        for p in Prestazione.objects.filter(soggetto=soggetto, data__year=anno)
        .select_related("ambito")
    ]  # fmt: skip
    righe += [
        {"data": o.data, "ore": o.ore,
         "attivita": f"Progetto {o.progetto}: {o.descrizione}".rstrip(": ")}
        for o in OreVolontariato.objects.filter(soggetto=soggetto, data__year=anno)
        .select_related("progetto")
    ]  # fmt: skip
    return sorted(righe, key=lambda r: r["data"])


def riepilogo(anno, sezioni=None):
    """Ore dell'anno per persona (volontariato + progetti), con soci/non soci e valorizzazione."""
    from apps.anagrafica.models import Soggetto
    from apps.progetti.models import OreVolontariato

    ore = defaultdict(lambda: {"servizi": Decimal(0), "progetti": Decimal(0)})
    prest = Prestazione.objects.filter(data__year=anno)
    if sezioni is not None:
        prest = prest.filter(sezione__in=sezioni)
    for r in prest.values("soggetto").annotate(t=Sum("ore")):
        ore[r["soggetto"]]["servizi"] += r["t"]
    progetti = OreVolontariato.objects.filter(data__year=anno)
    if sezioni is not None:
        progetti = progetti.filter(
            Q(soggetto__socio__sezione__in=sezioni)
            | Q(soggetto__iscrizioni_volontariato__sezione__in=sezioni)
        ).distinct()
    for r in progetti.values("soggetto").annotate(t=Sum("ore")):
        ore[r["soggetto"]]["progetti"] += r["t"]
    persone = Soggetto.objects.filter(pk__in=ore).select_related("socio")
    registro = set(
        Volontario.objects.filter(soggetto__in=persone, iscritto_il__year__lte=anno)
        .filter(Q(cessato_il__isnull=True) | Q(cessato_il__year__gte=anno))
        .values_list("soggetto", flat=True)
    )  # fmt: skip
    tariffa = impostazioni().tariffa_oraria
    righe = []
    for s in persone:
        totale = ore[s.pk]["servizi"] + ore[s.pk]["progetti"]
        righe.append({
            "soggetto": s, "socio": getattr(s, "socio", None), "nel_registro": s.pk in registro,
            "servizi": ore[s.pk]["servizi"], "progetti": ore[s.pk]["progetti"], "totale": totale,
            "valore": totale * tariffa if tariffa is not None else None,
        })  # fmt: skip
    righe.sort(key=lambda r: (-r["totale"], r["soggetto"].cognome, r["soggetto"].nome))
    totale = sum((r["totale"] for r in righe), Decimal(0))
    return {
        "righe": righe,
        "persone": len(righe),
        "soci": sum(1 for r in righe if r["socio"]),
        "non_soci": sum(1 for r in righe if not r["socio"]),
        "nel_registro": sum(1 for r in righe if r["nel_registro"]),
        "ore": totale,
        "ore_soci": sum((r["totale"] for r in righe if r["socio"]), Decimal(0)),
        "valore": totale * tariffa if tariffa is not None else None,
        "tariffa": tariffa,
    }


# --- riepiloghi per periodo (registri) ---------------------------------------------------------


def riepilogo_periodo(dal, al, sezioni=None):
    """Per persona: servizi svolti, ore dei servizi e delle attività, ore dei progetti, totale."""
    from apps.anagrafica.models import Soggetto
    from apps.progetti.models import OreVolontariato

    prest = Prestazione.objects.filter(data__range=(dal, al))
    if sezioni is not None:
        prest = prest.filter(sezione__in=sezioni)
    per = defaultdict(lambda: {"servizi": Decimal(0), "progetti": Decimal(0), "n_servizi": set()})
    for p in prest.values("soggetto", "ore", "servizio"):
        per[p["soggetto"]]["servizi"] += p["ore"]
        if p["servizio"]:
            per[p["soggetto"]]["n_servizi"].add(p["servizio"])
    progetti = OreVolontariato.objects.filter(data__range=(dal, al))
    if sezioni is not None:
        progetti = progetti.filter(
            Q(soggetto__socio__sezione__in=sezioni)
            | Q(soggetto__iscrizioni_volontariato__sezione__in=sezioni)
        ).distinct()
    for o in progetti.values("soggetto", "ore"):
        per[o["soggetto"]]["progetti"] += o["ore"]
    attivi = Q(cessato_il__isnull=True) | Q(cessato_il__gte=dal)
    registro = set(
        Volontario.objects.filter(soggetto__in=per.keys(), iscritto_il__lte=al)
        .filter(attivi)
        .values_list("soggetto", flat=True)
    )
    righe = []
    for s in Soggetto.objects.filter(pk__in=per.keys()).select_related("socio"):
        v = per[s.pk]
        righe.append({
            "nome": s.nome_completo, "cognome": s.cognome,
            "socio": getattr(s, "socio", None) is not None, "nel_registro": s.pk in registro,
            "n_servizi": len(v["n_servizi"]), "servizi": v["servizi"], "progetti": v["progetti"],
            "totale": v["servizi"] + v["progetti"],
        })  # fmt: skip
    return sorted(righe, key=lambda r: (-r["totale"], r["cognome"]))


def riepilogo_ambiti(dal, al, sezioni=None):
    """Per ambito: servizi svolti, persone distinte, ore e valore (tariffa delle impostazioni)."""
    tariffa = impostazioni().tariffa_oraria
    prest = Prestazione.objects.filter(data__range=(dal, al)).select_related("ambito")
    if sezioni is not None:
        prest = prest.filter(sezione__in=sezioni)
    per = defaultdict(lambda: {"servizi": set(), "persone": set(), "ore": Decimal(0)})
    for p in prest:
        nome = str(p.ambito) if p.ambito_id else "Senza ambito"
        per[nome]["ore"] += p.ore
        per[nome]["persone"].add(p.soggetto_id)
        if p.servizio_id:
            per[nome]["servizi"].add(p.servizio_id)
    return [
        {
            "ambito": k, "servizi": len(v["servizi"]), "persone": len(v["persone"]),
            "ore": v["ore"], "valore": v["ore"] * tariffa if tariffa is not None else None,
        }
        for k, v in sorted(per.items())
    ]  # fmt: skip


# --- impostazioni -------------------------------------------------------------------------


@transaction.atomic
def salva_impostazioni(form, utente):
    from .models import Ambito

    imp = form.save()
    nomi = [r.strip()[:80] for r in form.cleaned_data.get("ambiti", "").splitlines() if r.strip()]
    for ordine, nome in enumerate(dict.fromkeys(nomi)):
        Ambito.objects.update_or_create(nome=nome, defaults={"attivo": True, "ordine": ordine})
    Ambito.objects.exclude(nome__in=nomi).update(attivo=False)
    registra(Azione.MODIFICA, imp, utente=utente, ambiti=len(nomi))
    return imp


# --- area personale ------------------------------------------------------------------------


def servizi_aperti(soggetto=None):
    """Servizi con iscrizioni dall'area personale; per una persona, quelli della sua sezione."""
    qs = Servizio.objects.filter(
        stato=Servizio.Stato.PROGRAMMATO, aperto_area=True, inizio__gt=timezone.now()
    ).order_by("inizio")
    if soggetto is not None:
        v, socio = iscrizione_attiva(soggetto), _socio(soggetto)
        sezione = v.sezione_id if v else socio.sezione_id if socio else None
        qs = qs.filter(sezione_id=sezione)
    return qs


def puo_iscriversi_da_area(soggetto):
    socio = _socio(soggetto)
    return bool(iscrizione_attiva(soggetto) or (socio and socio.stato == socio.Stato.ATTIVO))
