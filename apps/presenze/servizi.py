# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Presenze: riconoscimento del badge, timbratura (entrata/uscita, letture
# *              doppie, aggancio ai servizi dei volontari), timbrature dai lettori via API
# *              (lotti, idempotenza, orologio), correzioni, ore di volontariato, chiusura
# *              notturna. Le viste e l'API chiamano solo queste funzioni.
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

from datetime import date, datetime, timedelta

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from apps.core.audit import Azione, registra

from .models import Badge, Impostazioni, Postazione, Presenza, Timbratura, Verso

DOPPIA_SECONDI = 90  # due letture della stessa persona così vicine: è la stessa
MASSIMO_LOTTO = 200
PASSATO_MASSIMO = timedelta(days=7)  # un lettore rimasto senza rete recupera una settimana
FUTURO_TOLLERATO = timedelta(minutes=5)  # orologio del lettore un po' avanti


class OperazioneNonValida(Exception):
    pass


def impostazioni():
    return Impostazioni.corrente()


def normalizza(codice):
    return "".join(str(codice or "").split()).upper()[:64]


def _da_tessera_digitale(letto):
    """QR della tessera digitale (indirizzo di verifica o solo il token), se la tessera è valida."""
    import re

    from apps.soci import tessera_digitale

    trovato = re.search(r"([A-Za-z0-9_-]{16,})/?$", letto.strip())
    tessera = tessera_digitale.da_codice(trovato.group(1)) if trovato else None
    if tessera and tessera_digitale.esito(tessera).valida:
        return tessera.socio.soggetto
    return None


def soggetto_da_codice(letto):
    """La persona del badge (o della tessera dell'anno, anche digitale, se ammesso), o None."""
    letto = str(letto or "")[:255]
    codice = normalizza(letto)
    if not codice:
        return None
    badge = Badge.objects.filter(codice=codice, attivo=True).select_related("soggetto").first()
    if badge:
        return badge.soggetto
    if impostazioni().tessera_come_badge:
        from apps.soci.models import CartaTessera

        carta = (
            CartaTessera.objects.filter(anno=date.today().year)
            .filter(Q(codice=codice) | Q(codice=" ".join(codice.split())))
            .select_related("tessera__socio__soggetto").first()
        )  # fmt: skip
        tessera = getattr(carta, "tessera", None) if carta else None
        if tessera and not tessera.annullata:
            return tessera.socio.soggetto
        return _da_tessera_digitale(letto)
    return None


def _aperta(soggetto, momento, limite):
    """La presenza senza uscita in cui la persona risulta dentro in quel momento: entrata fra
    `limite` e `momento`. Vale anche se nel frattempo è stata segnata incompleta (letture arrivate
    in ritardo dalla coda di un lettore, o registrate a posteriori dalla segreteria)."""
    return (
        Presenza.objects.select_for_update()
        .filter(soggetto=soggetto, uscita__isnull=True, entrata__lte=momento, entrata__gte=limite,
                stato__in=[Presenza.Stato.APERTA, Presenza.Stato.INCOMPLETA])
        .order_by("-entrata").first()
    )  # fmt: skip


def _servizio_per(soggetto, sezione, momento):
    """Il servizio dei volontari in corso (o che sta per iniziare) in quella sezione."""
    from apps.volontariato.models import Servizio

    anticipo = timedelta(minutes=impostazioni().anticipo_servizio)
    candidati = Servizio.objects.filter(
        sezione=sezione, stato=Servizio.Stato.PROGRAMMATO,
        inizio__lte=momento + anticipo, fine__gte=momento,
    ).order_by("inizio")  # fmt: skip
    iscritto = candidati.filter(partecipazioni__soggetto=soggetto).first()
    return iscritto or candidati.first()


def _aggancia_servizio(presenza):
    from apps.volontariato.models import Partecipazione

    s = _servizio_per(presenza.soggetto, presenza.sezione, presenza.entrata)
    if s is None:
        return
    presenza.servizio = s
    p, _ = Partecipazione.objects.get_or_create(
        servizio=s, soggetto=presenza.soggetto,
        defaults={"origine": Partecipazione.Origine.PRESENZE},
    )  # fmt: skip
    if p.stato == Partecipazione.Stato.RITIRATO:
        p.stato = Partecipazione.Stato.ISCRITTO
        p.save(update_fields=["stato"])


def _sezione_di(soggetto):
    """Sezione del socio (postazioni di tutta la federazione); altrimenti la predefinita."""
    from apps.soci.models import Sezione, Socio

    socio = Socio.objects.filter(soggetto=soggetto).select_related("sezione").first()
    return socio.sezione if socio else Sezione.predefinita()


@transaction.atomic
def timbra(
    soggetto, momento, *, postazione=None, sezione=None, verso=None,
    origine=Timbratura.Origine.SEGRETERIA, cliente_api=None, id_locale="", utente=None,
):  # fmt: skip
    """Registra una lettura. Restituisce (timbratura, presenza o None, testo per chi timbra)."""

    sezione = sezione or (postazione.sezione if postazione else None) or _sezione_di(soggetto)
    if verso is None and postazione and postazione.modo != Postazione.Modo.AUTOMATICO:
        verso = postazione.modo
    imp = impostazioni()
    limite = momento - timedelta(hours=imp.durata_massima)
    # entrate dimenticate da più della durata massima: restano da correggere
    Presenza.objects.filter(soggetto=soggetto, stato=Presenza.Stato.APERTA,
                            entrata__lt=limite).update(stato=Presenza.Stato.INCOMPLETA)  # fmt: skip
    aperta = _aperta(soggetto, momento, limite)
    if verso is None:
        verso = Verso.USCITA if aperta else Verso.ENTRATA
    base = {"postazione": postazione, "soggetto": soggetto, "momento": momento, "verso": verso,
            "origine": origine, "cliente_api": cliente_api, "id_locale": id_locale,
            "registrata_da": utente}  # fmt: skip
    ultima = (
        Timbratura.objects.filter(soggetto=soggetto, esito=Timbratura.Esito.REGISTRATA,
                                  momento__gt=momento - timedelta(seconds=DOPPIA_SECONDI),
                                  momento__lte=momento + timedelta(seconds=DOPPIA_SECONDI))
        .first()
    )  # fmt: skip
    nome = soggetto.nome or soggetto.nome_completo
    ora = timezone.localtime(momento).strftime("%H:%M")
    if ultima:
        t = Timbratura.objects.create(**base, esito=Timbratura.Esito.DOPPIA,
                                      motivo="Lettura ripetuta")  # fmt: skip
        return t, None, f"{nome}: già registrato alle {timezone.localtime(ultima.momento):%H:%M}"
    t = Timbratura.objects.create(**base, esito=Timbratura.Esito.REGISTRATA)
    if verso == Verso.ENTRATA:
        if aperta:
            t.esito, t.motivo = Timbratura.Esito.DOPPIA, "Già presente"
            t.save(update_fields=["esito", "motivo"])
            return (
                t,
                aperta,
                f"{nome}: sei già dentro dalle {timezone.localtime(aperta.entrata):%H:%M}",
            )
        presenza = Presenza(soggetto=soggetto, sezione=sezione, postazione=postazione,
                            entrata=momento, timbratura_entrata=t)  # fmt: skip
        if momento < timezone.now() - timedelta(hours=imp.durata_massima):
            # lettura vecchia arrivata in ritardo (coda di un lettore senza rete): l'uscita,
            # se c'era, sarebbe già arrivata prima; resta da correggere
            presenza.stato = Presenza.Stato.INCOMPLETA
        _aggancia_servizio(presenza)
        presenza.save()
        testo = f"Ciao {nome}: entrata alle {ora}"
    elif aperta:
        presenza = aperta
        presenza.uscita, presenza.stato = momento, Presenza.Stato.CHIUSA
        presenza.timbratura_uscita = t
        presenza.save(update_fields=["uscita", "stato", "timbratura_uscita", "modificata_il"])
        testo = f"Arrivederci {nome}: uscita alle {ora} ({_ore(presenza.durata)})"
    else:  # uscita senza entrata
        presenza = Presenza.objects.create(soggetto=soggetto, sezione=sezione,
                                           postazione=postazione, uscita=momento,
                                           timbratura_uscita=t,
                                           stato=Presenza.Stato.INCOMPLETA)  # fmt: skip
        testo = f"{nome}: uscita alle {ora}, ma manca l'entrata (avvisa la segreteria)"
    if postazione:
        Postazione.objects.filter(pk=postazione.pk).update(ultima_lettura=timezone.now())
    return t, presenza, testo


def _ore(ore):
    if ore is None:
        return ""
    ore_int, minuti = int(ore), int((ore - int(ore)) * 60)
    return f"{ore_int} h {minuti:02d}" if minuti else f"{ore_int} h"


# --- lettori (API) ---------------------------------------------------------------------------


def postazioni_del_lettore(cliente):
    return Postazione.objects.filter(cliente_api=cliente, attiva=True)


def _momento(valore, adesso):
    if not isinstance(valore, str):
        raise ValueError("«momento» mancante")
    try:
        momento = datetime.fromisoformat(valore.replace("Z", "+00:00"))
    except ValueError as e:
        raise ValueError("«momento» non è una data ISO 8601") from e
    if timezone.is_naive(momento):
        raise ValueError("«momento» deve indicare il fuso (es. +01:00 o Z)")
    if momento > adesso + FUTURO_TOLLERATO:
        raise ValueError("«momento» nel futuro: controllare l'orologio del lettore")
    if momento < adesso - PASSATO_MASSIMO:
        raise ValueError("«momento» più vecchio di 7 giorni")
    return momento


def da_lettore(cliente, letture):
    """Lotto di letture da un lettore abbinato. Ogni lettura ha un esito proprio; una lettura
    già ricevuta (stesso id_locale) restituisce lo stesso esito senza registrarla di nuovo."""
    if not isinstance(letture, list) or not 1 <= len(letture) <= MASSIMO_LOTTO:
        raise OperazioneNonValida(f"«timbrature» deve essere un elenco da 1 a {MASSIMO_LOTTO}.")
    postazioni = {p.codice: p for p in postazioni_del_lettore(cliente)}
    if not postazioni:
        raise OperazioneNonValida("Nessuna postazione attiva è legata a questo lettore.")
    adesso = timezone.now()
    imp = impostazioni()
    return [_una_lettura(cliente, voce, postazioni, adesso, imp) for voce in letture]


def _una_lettura(cliente, voce, postazioni, adesso, imp):
    if not isinstance(voce, dict):
        return {"esito": "rifiutata", "motivo": "Ogni lettura è un oggetto."}
    id_locale = str(voce.get("id_locale") or "")[:64]
    esito = {"id_locale": id_locale}
    if len(id_locale) < 8:
        return {**esito, "esito": "rifiutata", "motivo": "«id_locale» da 8 a 64 caratteri."}
    gia = Timbratura.objects.filter(cliente_api=cliente, id_locale=id_locale).first()
    if gia:
        return {**esito, "esito": "gia_ricevuta", "registrata": gia.esito}
    letto = str(voce.get("badge") or "")[:255]
    codice = normalizza(letto)
    try:
        momento = _momento(voce.get("momento"), adesso)
        codice_postazione = voce.get("postazione") or (
            next(iter(postazioni)) if len(postazioni) == 1 else ""
        )
        postazione = postazioni.get(codice_postazione)
        if postazione is None:
            raise ValueError("postazione sconosciuta o non legata al lettore")
        verso = voce.get("verso") or "automatico"
        if verso not in ("entrata", "uscita", "automatico"):
            raise ValueError("«verso» deve essere entrata, uscita o automatico")
        if not codice:
            raise ValueError("«badge» mancante")
    except ValueError as e:
        with transaction.atomic():
            Timbratura.objects.create(
                cliente_api=cliente, id_locale=id_locale, codice_letto=codice,
                momento=adesso, origine=Timbratura.Origine.LETTORE,
                esito=Timbratura.Esito.RIFIUTATA, motivo=str(e)[:255],
            )  # fmt: skip
        return {**esito, "esito": "rifiutata", "motivo": str(e)}
    soggetto = soggetto_da_codice(letto)
    if soggetto is None:
        with transaction.atomic():
            Timbratura.objects.create(
                cliente_api=cliente, id_locale=id_locale, codice_letto=codice, momento=momento,
                postazione=postazione, origine=Timbratura.Origine.LETTORE,
                esito=Timbratura.Esito.SCONOSCIUTO,
            )  # fmt: skip
        return {**esito, "esito": "badge_sconosciuto",
                "messaggio": "Badge non riconosciuto: rivolgiti alla segreteria"}  # fmt: skip
    t, presenza, testo = timbra(
        soggetto, momento, postazione=postazione,
        verso=None if verso == "automatico" else verso,
        origine=Timbratura.Origine.LETTORE, cliente_api=cliente, id_locale=id_locale,
    )  # fmt: skip
    messaggio = testo if imp.nome_al_lettore else testo.split(":", 1)[-1].strip()
    risposta = {**esito, "esito": t.esito, "verso": t.verso, "messaggio": messaggio}
    if imp.nome_al_lettore:
        risposta["nome"] = soggetto.nome or ""
    return risposta


# --- segreteria ----------------------------------------------------------------------------


@transaction.atomic
def correggi(presenza, utente, *, entrata, uscita, nota=""):
    if presenza.stato in (Presenza.Stato.REGISTRATA, Presenza.Stato.ANNULLATA):
        raise OperazioneNonValida("Le ore di questa presenza sono già registrate (o è annullata).")
    if not entrata or not uscita:
        raise OperazioneNonValida("Servono entrata e uscita.")
    if uscita <= entrata:
        raise OperazioneNonValida("L'uscita deve venire dopo l'entrata.")
    if uscita - entrata > timedelta(hours=24):
        raise OperazioneNonValida("Una presenza non può superare le 24 ore.")
    prima = (presenza.entrata, presenza.uscita)
    presenza.entrata, presenza.uscita = entrata, uscita
    presenza.stato, presenza.corretta_da = Presenza.Stato.CHIUSA, utente
    presenza.nota = nota[:255] or presenza.nota
    if presenza.servizio_id is None:
        _aggancia_servizio(presenza)
    presenza.save()
    registra(Azione.MODIFICA, presenza, utente=utente, prima=[str(x) for x in prima],
             dopo=[str(entrata), str(uscita)], nota=nota)  # fmt: skip
    return presenza


@transaction.atomic
def annulla(presenza, utente, motivo=""):
    if presenza.stato == Presenza.Stato.REGISTRATA:
        raise OperazioneNonValida("Le ore sono già registrate: si correggono dal volontariato.")
    presenza.stato, presenza.corretta_da = Presenza.Stato.ANNULLATA, utente
    presenza.nota = motivo[:255]
    presenza.save(update_fields=["stato", "corretta_da", "nota", "modificata_il"])
    registra(Azione.MODIFICA, presenza, utente=utente, stato="annullata", motivo=motivo)


@transaction.atomic
def registra_ore(presenze, utente):
    """Le presenze complete fuori dai servizi diventano ore di volontariato (quelle dei servizi
    si registrano confermando le presenze del servizio). Restituisce quante."""
    from apps.volontariato import servizi as volontariato

    fatte = 0
    for p in presenze.select_for_update(of=("self",)).filter(
        stato=Presenza.Stato.CHIUSA, servizio__isnull=True, prestazione__isnull=True
    ).select_related("soggetto", "postazione"):  # fmt: skip
        if not p.durata:
            continue
        luogo = f" ({p.postazione})" if p.postazione else ""
        p.prestazione = volontariato._registra_prestazione(
            p.soggetto, p.giorno, p.durata, utente, descrizione=f"Presenza in sede{luogo}",
            sezione=p.sezione,
        )  # fmt: skip
        p.stato = Presenza.Stato.REGISTRATA
        p.save(update_fields=["prestazione", "stato", "modificata_il"])
        fatte += 1
    if fatte:
        registra(Azione.CREAZIONE, None, utente=utente, descrizione="Ore dalle presenze",
                 presenze=fatte)  # fmt: skip
    return fatte


def dopo_chiusura_servizio(servizio):
    """Chiamata dal volontariato alla conferma delle presenze di un servizio."""
    Presenza.objects.filter(servizio=servizio, stato=Presenza.Stato.CHIUSA).update(
        stato=Presenza.Stato.REGISTRATA
    )


def presenze_per_servizio(servizio):
    """{soggetto_id: ore} delle presenze complete legate al servizio (per proporle)."""
    ore = {}
    for p in Presenza.objects.filter(servizio=servizio).exclude(stato=Presenza.Stato.ANNULLATA):
        ore[p.soggetto_id] = p.durata
    return ore


@transaction.atomic
def chiudi_giornate(adesso=None):
    """Lavoro notturno: le entrate dimenticate diventano incomplete; se previsto, le presenze
    complete diventano ore di volontariato. Rieseguibile."""
    adesso = adesso or timezone.now()
    imp = impostazioni()
    incomplete = Presenza.objects.filter(
        stato=Presenza.Stato.APERTA, entrata__lt=adesso - timedelta(hours=imp.durata_massima)
    ).update(stato=Presenza.Stato.INCOMPLETA)
    ore = registra_ore(Presenza.objects.all(), None) if imp.ore_automatiche else 0
    return incomplete, ore


def presenti_ora(sezioni=None):
    limite = timezone.now() - timedelta(hours=impostazioni().durata_massima)
    qs = Presenza.objects.filter(stato=Presenza.Stato.APERTA, entrata__gte=limite).select_related(
        "soggetto", "postazione", "servizio"
    )
    return qs if sezioni is None else qs.filter(sezione__in=sezioni)


@transaction.atomic
def assegna_badge(codice, soggetto, utente, descrizione=""):
    codice = normalizza(codice)
    if not codice:
        raise OperazioneNonValida("Il codice del badge è vuoto.")
    if Badge.objects.filter(codice=codice).exists():
        raise OperazioneNonValida(f"Il badge {codice} è già assegnato.")
    b = Badge.objects.create(codice=codice, soggetto=soggetto, descrizione=descrizione,
                             creato_da=utente, modificato_da=utente)  # fmt: skip
    registra(Azione.CREAZIONE, b, utente=utente, persona=soggetto.nome_completo)
    return b
