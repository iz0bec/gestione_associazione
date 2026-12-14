# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Qualifiche dei volontari (BLSD, primo soccorso…): registrazione e rinnovo con
# *              lo storico, attestati, proposte dall'area personale da approvare, scadenze,
# *              requisiti dei servizi, avvisi periodici. Le viste chiamano solo queste funzioni.
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

import calendar
import logging
from datetime import date, timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.db import transaction
from django.urls import reverse
from django.utils import timezone

from apps.core.audit import Azione, registra
from apps.soci import sezioni

from .models import Qualifica, TipoQualifica, Volontario
from .servizi import OperazioneNonValida, impostazioni

log = logging.getLogger(__name__)
PERMESSO = "volontariato.gestisci_volontariato"
MAX_PROPOSTE = 3  # attestati in esame per persona caricati dall'area personale


class Stato:
    SENZA_SCADENZA = "senza_scadenza"
    VALIDA = "valida"
    IN_SCADENZA = "in_scadenza"
    SCADUTA = "scaduta"


ETICHETTE = {
    Stato.SENZA_SCADENZA: "senza scadenza",
    Stato.VALIDA: "valida",
    Stato.IN_SCADENZA: "in scadenza",
    Stato.SCADUTA: "scaduta",
}


def aggiungi_mesi(giorno, mesi):
    """La stessa data `mesi` mesi dopo (fine mese se il giorno non esiste: 31/01 + 1 = 28/02)."""
    totale = giorno.month - 1 + mesi
    anno, mese = giorno.year + totale // 12, totale % 12 + 1
    return date(anno, mese, min(giorno.day, calendar.monthrange(anno, mese)[1]))


def scadenza_calcolata(tipo, conseguita_il):
    if not tipo.validita_mesi:
        return None
    # valida fino al giorno prima della stessa data dopo la validità
    return aggiungi_mesi(conseguita_il, tipo.validita_mesi) - timedelta(days=1)


def stato_di(qualifica, oggi=None):
    oggi = oggi or date.today()
    if qualifica.scadenza is None:
        return Stato.SENZA_SCADENZA
    if qualifica.scadenza < oggi:
        return Stato.SCADUTA
    if qualifica.scadenza - timedelta(days=qualifica.tipo.preavviso_giorni) <= oggi:
        return Stato.IN_SCADENZA
    return Stato.VALIDA


def valida_al(qualifica, giorno):
    return (qualifica.stato == Qualifica.Stato.VALIDA and qualifica.conseguita_il <= giorno
            and (qualifica.scadenza is None or qualifica.scadenza >= giorno))  # fmt: skip


# --- registrazione -------------------------------------------------------------------------------


def _controlla(soggetto, tipo, conseguita_il, scadenza, *, nuova=True):
    if soggetto.tipo != soggetto.Tipo.PERSONA:
        raise OperazioneNonValida("Le qualifiche si registrano solo per le persone.")
    if conseguita_il > date.today():
        raise OperazioneNonValida("La data di conseguimento non può essere nel futuro.")
    if scadenza is not None and scadenza < conseguita_il:
        raise OperazioneNonValida("La scadenza non può venire prima del conseguimento.")
    if nuova and not tipo.attivo:
        raise OperazioneNonValida(f"Il tipo «{tipo}» non è più in uso.")


def _allega(qualifica, file):
    """Salva l'attestato caricato (stessi tipi e dimensioni ammessi dal protocollo)."""
    from apps.protocollo.servizi import OperazioneNonValida as FileNonValido
    from apps.protocollo.servizi import controlla_file, nome_file_sicuro

    try:
        controlla_file(file.name, file.size)
    except FileNonValido as e:
        raise OperazioneNonValida(" ".join(e.messages)) from e
    dati = file.read()
    qualifica.nome_file = nome_file_sicuro(file.name)
    qualifica.impronta = Qualifica.calcola_impronta(dati)
    qualifica.file.save(qualifica.nome_file, ContentFile(dati), save=False)


def _precedente(qualifica):
    """L'ultima qualifica registrata dello stesso tipo, conseguita prima: diventa la precedente
    (la nuova ne è il rinnovo)."""
    return (
        Qualifica.objects.filter(soggetto=qualifica.soggetto, tipo=qualifica.tipo,
                                 stato=Qualifica.Stato.VALIDA, rinnovo__isnull=True,
                                 conseguita_il__lte=qualifica.conseguita_il)
        .exclude(pk=qualifica.pk).order_by("-conseguita_il", "-pk").first()
    )  # fmt: skip


@transaction.atomic
def registra_qualifica(soggetto, tipo, conseguita_il, utente, *, scadenza=None, ente="",
                       numero_attestato="", file=None, note=""):  # fmt: skip
    """Registra una qualifica (o il suo rinnovo) inserita dalla segreteria."""
    _controlla(soggetto, tipo, conseguita_il, scadenza)
    q = Qualifica(
        soggetto=soggetto, tipo=tipo, conseguita_il=conseguita_il,
        scadenza=scadenza or scadenza_calcolata(tipo, conseguita_il),
        ente=ente.strip() or tipo.ente_abituale, numero_attestato=numero_attestato.strip(),
        note=note, creato_da=utente, modificato_da=utente,
    )  # fmt: skip
    if file:
        _allega(q, file)
    q.precedente = _precedente(q)
    q.save()
    registra(Azione.CREAZIONE, q, utente=utente, persona=soggetto.nome_completo, tipo=tipo.nome,
             scadenza=str(q.scadenza or ""),
             rinnovo_di=q.precedente_id)  # fmt: skip
    return q


@transaction.atomic
def modifica_qualifica(qualifica, utente, *, conseguita_il, scadenza=None, ente="",
                       numero_attestato="", note="", file=None):  # fmt: skip
    """Corregge una qualifica registrata (date, ente, attestato)."""
    q = Qualifica.objects.select_for_update().get(pk=qualifica.pk)
    if q.stato == Qualifica.Stato.RIFIUTATA:
        raise OperazioneNonValida("Una proposta non approvata non si modifica.")
    if (scadenza and conseguita_il != q.conseguita_il and scadenza == q.scadenza
            and q.scadenza == scadenza_calcolata(q.tipo, q.conseguita_il)):  # fmt: skip
        scadenza = None  # era quella calcolata: si ricalcola dalla nuova data
    _controlla(q.soggetto, q.tipo, conseguita_il, scadenza, nuova=False)
    prima = {"conseguita_il": str(q.conseguita_il), "scadenza": str(q.scadenza or ""),
             "ente": q.ente, "numero_attestato": q.numero_attestato, "note": q.note}  # fmt: skip
    q.conseguita_il = conseguita_il
    q.scadenza = scadenza or scadenza_calcolata(q.tipo, conseguita_il)
    q.ente, q.numero_attestato, q.note = ente.strip(), numero_attestato.strip(), note
    if str(q.scadenza or "") != prima["scadenza"]:
        q.avvisata_il = None  # nuova scadenza: si avviserà di nuovo
    if file:
        _allega(q, file)
    q.modificato_da = utente
    q.save()
    dopo = {"conseguita_il": str(q.conseguita_il), "scadenza": str(q.scadenza or ""),
            "ente": q.ente, "numero_attestato": q.numero_attestato, "note": q.note}  # fmt: skip
    campi = {k: {"prima": prima[k], "dopo": v} for k, v in dopo.items() if prima[k] != v}
    if campi or file:
        registra(Azione.MODIFICA, q, utente=utente, campi=campi, attestato_nuovo=bool(file))
    return q


# --- proposte dall'area personale ----------------------------------------------------------------


@transaction.atomic
def proponi_da_area(soggetto, tipo, conseguita_il, file, *, ente="", numero_attestato=""):
    if Qualifica.objects.filter(soggetto=soggetto, stato=Qualifica.Stato.DA_APPROVARE).count() >= (
        MAX_PROPOSTE
    ):
        raise OperazioneNonValida(
            "Hai già degli attestati in esame: attendi che la segreteria li controlli."
        )
    """Il volontario carica un attestato dall'area personale: resta da approvare."""
    if not file:
        raise OperazioneNonValida("Allega l'attestato.")
    _controlla(soggetto, tipo, conseguita_il, None)
    q = Qualifica(soggetto=soggetto, tipo=tipo, conseguita_il=conseguita_il,
                  scadenza=scadenza_calcolata(tipo, conseguita_il), ente=ente.strip(),
                  numero_attestato=numero_attestato.strip(),
                  stato=Qualifica.Stato.DA_APPROVARE)  # fmt: skip
    _allega(q, file)
    q.save()
    registra(Azione.CREAZIONE, q, descrizione=f"Qualifica proposta dall'area personale: {q}",
             tipo=tipo.nome)  # fmt: skip
    return q


@transaction.atomic
def approva(qualifica, utente, *, scadenza=None):
    q = Qualifica.objects.select_for_update().get(pk=qualifica.pk)
    if q.stato != Qualifica.Stato.DA_APPROVARE:
        raise OperazioneNonValida("La proposta è già stata esaminata.")
    if scadenza is not None:
        if scadenza < q.conseguita_il:
            raise OperazioneNonValida("La scadenza non può venire prima del conseguimento.")
        q.scadenza = scadenza
    q.stato = Qualifica.Stato.VALIDA
    q.esaminata_il, q.esaminata_da, q.modificato_da = timezone.now(), utente, utente
    q.precedente = _precedente(q)
    q.save()
    registra(Azione.MODIFICA, q, utente=utente, approvata=True, scadenza=str(q.scadenza or ""))
    return q


@transaction.atomic
def rifiuta(qualifica, utente, motivo):
    q = Qualifica.objects.select_for_update().get(pk=qualifica.pk)
    if q.stato != Qualifica.Stato.DA_APPROVARE:
        raise OperazioneNonValida("La proposta è già stata esaminata.")
    if not motivo.strip():
        raise OperazioneNonValida("Scrivi il motivo: lo vedrà il volontario.")
    q.stato, q.motivo_rifiuto = Qualifica.Stato.RIFIUTATA, motivo.strip()[:255]
    q.esaminata_il, q.esaminata_da, q.modificato_da = timezone.now(), utente, utente
    q.save()
    registra(Azione.MODIFICA, q, utente=utente, approvata=False, motivo=q.motivo_rifiuto)
    return q


# --- consultazione -------------------------------------------------------------------------------


def attuali(qs=None):
    """Per ogni persona e tipo, l'ultima qualifica registrata (quella che conta oggi)."""
    qs = (qs if qs is not None else Qualifica.objects.all()).filter(stato=Qualifica.Stato.VALIDA)
    ultime = {}
    for q in qs.select_related("tipo", "soggetto").order_by("conseguita_il", "pk"):
        ultime[(q.soggetto_id, q.tipo_id)] = q
    return list(ultime.values())


def di(soggetto, oggi=None):
    """Qualifiche della persona: (attuali con lo stato, storico, proposte da esaminare o
    rifiutate)."""
    oggi = oggi or date.today()
    tutte = Qualifica.objects.filter(soggetto=soggetto).select_related("tipo")
    correnti = sorted(attuali(tutte), key=lambda q: (q.tipo.ordine, q.tipo.nome))
    for q in correnti:
        q.stato_oggi = stato_di(q, oggi)
        q.etichetta = ETICHETTE[q.stato_oggi]
    ids = {q.pk for q in correnti}
    storico = [q for q in tutte.filter(stato=Qualifica.Stato.VALIDA) if q.pk not in ids]
    proposte = list(tutte.exclude(stato=Qualifica.Stato.VALIDA).order_by("-creato_il"))
    return correnti, storico, proposte


def scadenze(utente, oggi=None, *, tutte=False):
    """Qualifiche attuali dei volontari attivi (delle sezioni dell'utente) in scadenza o scadute;
    con `tutte` anche quelle valide."""
    oggi = oggi or date.today()
    volontari = sezioni.filtra(Volontario.objects.attivi(), utente).values("soggetto")
    righe = []
    for q in attuali(Qualifica.objects.filter(soggetto__in=volontari)):
        q.stato_oggi = stato_di(q, oggi)
        q.etichetta = ETICHETTE[q.stato_oggi]
        if tutte or q.stato_oggi in (Stato.IN_SCADENZA, Stato.SCADUTA):
            righe.append(q)
    righe.sort(key=lambda q: (q.scadenza or date.max, q.soggetto.cognome))
    return righe


def da_approvare(utente):
    """Proposte dall'area personale in attesa, delle persone visibili all'utente."""
    qs = Qualifica.objects.filter(stato=Qualifica.Stato.DA_APPROVARE)
    volontari = sezioni.filtra(Volontario.objects.all(), utente).values("soggetto")
    return qs.filter(soggetto__in=volontari).select_related("tipo", "soggetto")


def mancanti(servizio, soggetto):
    """Tipi richiesti dal servizio che la persona non ha validi alla data del servizio."""
    richieste = list(servizio.qualifiche_richieste.all())
    if not richieste:
        return []
    giorno = timezone.localtime(servizio.inizio).date()
    valide = {q.tipo_id for q in Qualifica.objects.filter(soggetto=soggetto, tipo__in=richieste)
              if valida_al(q, giorno)}  # fmt: skip
    return [t for t in richieste if t.pk not in valide]


def avviso_iscrizione(servizio, soggetto):
    """Testo dell'avviso se alla persona mancano qualifiche richieste (None se è in regola)."""
    if mancano := mancanti(servizio, soggetto):
        elenco = ", ".join(t.nome for t in mancano)
        return (
            f"{soggetto.nome_completo}: senza qualifica valida richiesta dal servizio ({elenco})."
        )
    return None


# --- avvisi periodici ----------------------------------------------------------------------------

OGGETTO_AVVISO = "Qualifiche da rinnovare"
TESTO_AVVISO = """{{ saluto }} {{ nome }},

ti ricordiamo che queste tue qualifiche sono in scadenza o scadute: {{ qualifica }}.
Per continuare a svolgere i servizi che le richiedono, programma il rinnovo e consegna il nuovo
attestato alla segreteria (o caricalo dalla tua area personale, se attiva).

Grazie per il tuo impegno.
{{ organizzazione }}"""


def da_avvisare(oggi=None):
    """Qualifiche attuali dei volontari attivi entrate nel preavviso e non ancora avvisate."""
    oggi = oggi or date.today()
    volontari = Volontario.objects.attivi().values("soggetto")
    # prima l'ultima per persona e tipo, poi solo se non ancora avvisata: una qualifica già
    # rinnovata (superata da una più recente) non si avvisa mai
    return [q for q in attuali(Qualifica.objects.filter(soggetto__in=volontari))
            if q.avvisata_il is None
            and stato_di(q, oggi) in (Stato.IN_SCADENZA, Stato.SCADUTA)]  # fmt: skip


def _riepilogo_responsabili(elenco, org):
    from django.core.mail import EmailMessage

    from apps.core import veste_email

    inviati = 0
    for utente in get_user_model().objects.filter(is_active=True).exclude(email=""):
        if not utente.has_perm(PERMESSO):
            continue
        propri = set(sezioni.filtra(Volontario.objects.attivi(), utente)
                     .values_list("soggetto_id", flat=True))  # fmt: skip
        mie = [q for q in elenco if q.soggetto_id in propri]
        if not mie:
            continue
        indirizzo = f"{settings.URL_PUBBLICO}{reverse('volontariato:qualifiche')}"
        righe = ["Qualifiche dei volontari in scadenza o scadute:", ""]
        righe += [f"- {q.soggetto.nome_completo}: {q.tipo} ({ETICHETTE[stato_di(q)]}, "
                  f"{q.scadenza:%d/%m/%Y})" for q in mie]  # fmt: skip
        righe += ["", f"Elenco completo: {indirizzo}"]
        try:
            email = EmailMessage(subject=f"Qualifiche in scadenza - {org.denominazione}",
                                 body="\n".join(righe), to=[utente.email])  # fmt: skip
            veste_email.veste(email, org, titolo="Qualifiche dei volontari in scadenza",
                              markdown=False).send()  # fmt: skip
            inviati += 1
        except OSError as e:  # posta non raggiungibile: si riprova al giro dopo
            log.warning("Avviso delle qualifiche non inviato a %s: %s", utente, e)
            raise
    return inviati


def avvisa_scadenze(oggi=None):
    """Lavoro giornaliero (rieseguibile): un riepilogo a chi gestisce il volontariato e, se
    attivo nelle impostazioni, un'email al volontario; ogni qualifica si avvisa una volta.
    Restituisce (riepiloghi, email ai volontari)."""
    from apps.comunicazioni import servizi as comunicazioni
    from apps.comunicazioni.models import Destinatario, Finalita, Invio
    from apps.core.models import Organizzazione

    oggi = oggi or date.today()
    elenco = da_avvisare(oggi)
    if not elenco:
        return 0, 0
    org = Organizzazione.corrente()
    try:
        riepiloghi = _riepilogo_responsabili(elenco, org)
    except OSError:
        return 0, 0
    volontari = 0
    if impostazioni().avvisa_volontari_qualifiche:
        per_persona = {}
        for q in elenco:
            if q.soggetto.email:
                per_persona.setdefault(q.soggetto, []).append(
                    f"{q.tipo.nome} (scade il {q.scadenza:%d/%m/%Y})"
                )
        if per_persona:
            invio = comunicazioni.crea_invio(
                None, oggetto=OGGETTO_AVVISO, corpo=TESTO_AVVISO,
                finalita=Finalita.ISTITUZIONALE, soggetti=list(per_persona),
                origine="qualifiche",
                contesti_soggetto={s.pk: {"qualifica": "; ".join(voci)}
                                   for s, voci in per_persona.items()},
            )  # fmt: skip
            if invio.destinatari.filter(stato=Destinatario.Stato.IN_ATTESA).exists():
                comunicazioni.conferma(invio, None)
                volontari = invio.destinatari.filter(stato=Destinatario.Stato.IN_ATTESA).count()
            else:
                invio.stato = Invio.Stato.ANNULLATO
                invio.save(update_fields=["stato"])
    Qualifica.objects.filter(pk__in=[q.pk for q in elenco]).update(avvisata_il=oggi)
    return riepiloghi, volontari


def tipi_attivi():
    return TipoQualifica.objects.filter(attivo=True)


@transaction.atomic
def salva_tipo(form, utente):
    """Nuovo tipo di qualifica o modifica (validità, preavviso…): le scadenze già registrate non
    cambiano."""
    from apps.core.audit import campi_modificati

    nuovo = form.instance.pk is None
    dettagli = {} if nuovo else campi_modificati(form)
    tipo = form.save()
    registra(Azione.CREAZIONE if nuovo else Azione.MODIFICA, tipo, utente=utente, **dettagli)
    return tipo
