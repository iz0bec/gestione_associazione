# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Raccolte fondi: attribuzione dei movimenti di prima nota e delle liberalità in
# *              natura alle voci dello schema di rendiconto (Allegato 1 delle Linee guida, DM
# *              9/6/2022), rendiconto e relazione illustrativa in PDF, controlli di coerenza,
# *              tracciabilità delle liberalità, chiusura con protocollo. La prima nota non cambia.
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

from datetime import date, timedelta
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.db import transaction

from apps.core import moduli
from apps.core.audit import Azione, campi_modificati, registra

from .models import CHIAVI_PROVENTI, ONERI, PROVENTI, VOCI, Raccolta, Riga

ZERO = Decimal("0")
ETICHETTE_VOCI = dict(VOCI)


class OperazioneNonValida(ValidationError):
    """Operazione rifiutata (messaggio per l'utente)."""


def attivo():
    return moduli.attivo("raccolte")


def _controlla_aperta(raccolta):
    if raccolta.chiusa:
        raise OperazioneNonValida("La raccolta è chiusa: riaprirla per modificarla.")


@transaction.atomic
def salva_raccolta(form, utente):
    nuova = form.instance.pk is None
    if not nuova:
        _controlla_aperta(Raccolta.objects.get(pk=form.instance.pk))
    dettagli = {} if nuova else campi_modificati(form)
    r = form.save(commit=False)
    if r.al < r.dal:
        raise OperazioneNonValida("La raccolta non può finire prima di cominciare.")
    if nuova:
        r.creato_da = utente
    r.modificato_da = utente
    r.save()
    if nuova:
        registra(Azione.CREAZIONE, r, utente=utente, tipo=r.tipo)
    elif dettagli.get("campi"):
        registra(Azione.MODIFICA, r, utente=utente, **dettagli)
    return r


# --- attribuzione dei movimenti ------------------------------------------------------------------


def voce_proposta(movimento):
    """Voce dello schema proposta dalla voce di prima nota (modificabile)."""
    if movimento.tipo == "entrata":
        return "liberalita"
    v = movimento.voce.voce_rendiconto if movimento.voce_id else None
    testo = (
        f"{movimento.voce.descrizione if movimento.voce_id else ''} {v.descrizione if v else ''}"
    )
    testo = testo.lower()
    for chiave, parole in (
        ("rimborsi", ("rimbors",)),
        ("noleggi", ("nolegg", "godimento", "affitt", "suolo")),
        ("promozione", ("promoz", "pubblicit", "stampa", "manifest")),
        ("lavoro", ("personale", "lavoro", "compens")),
        ("servizi", ("servizi",)),
        ("beni", ("materie", "acquist", "merci", "beni")),
    ):
        if any(p in testo for p in parole):
            return chiave
    return "altri_oneri"


def _e_raccolta(voce, numero=None):
    """La voce di prima nota è nella sezione C; numero 1 raccolte abituali, 2 occasionali."""
    if voce is None:
        return False
    v = voce.voce_rendiconto
    return v.sezione == "C" and (numero is None or v.numero == numero)


def candidati(raccolta):
    """Movimenti non ancora attribuiti: prima quelli di raccolta fondi (sezione C) degli anni della
    raccolta, poi gli altri del periodo (fino a 60 giorni dopo la fine)."""
    from apps.tesoreria.models import Movimento

    liberi = (
        Movimento.objects.validi().exclude(tipo="giroconto").filter(riga_raccolta__isnull=True)
        .select_related("voce", "voce__padre", "conto", "esercizio")
    )  # fmt: skip
    anni = range(raccolta.dal.year, raccolta.al.year + 2)
    sezione_c = [m for m in liberi.filter(data__year__in=anni).order_by("data", "numero")
                 if _e_raccolta(m.voce)]  # fmt: skip
    gia = {m.pk for m in sezione_c}
    periodo = (
        liberi.filter(
            data__gte=raccolta.dal - timedelta(days=15), data__lte=raccolta.al + timedelta(days=60)
        )
        .exclude(pk__in=gia)
        .order_by("data", "numero")
    )
    for m in (*sezione_c, *periodo):
        m.voce_proposta = voce_proposta(m)
    return sezione_c, list(periodo)


@transaction.atomic
def attribuisci(raccolta, scelte, utente):
    """`scelte`: [(movimento, voce)]. Le entrate vanno nei proventi, le uscite negli oneri."""
    raccolta = Raccolta.objects.select_for_update().get(pk=raccolta.pk)
    _controlla_aperta(raccolta)
    fatte = []
    for m, voce in scelte:
        if m.annullato or m.tipo == "giroconto":
            raise OperazioneNonValida(f"Il movimento {m.codice} non si può attribuire.")
        if Riga.objects.filter(movimento=m).exists():
            raise OperazioneNonValida(f"Il movimento {m.codice} è già in una raccolta.")
        if voce not in ETICHETTE_VOCI:
            raise OperazioneNonValida("Voce del rendiconto non valida.")
        if (m.tipo == "entrata") != (voce in CHIAVI_PROVENTI):
            raise OperazioneNonValida(
                f"Il movimento {m.codice} è un'{m.tipo}: la voce deve essere "
                f"{'un provento' if m.tipo == 'entrata' else 'un onere'}."
            )
        if voce == "non_monetarie":
            raise OperazioneNonValida(
                "Un incasso è una liberalità monetaria: i beni in natura si aggiungono a parte."
            )
        fatte.append(Riga.objects.create(raccolta=raccolta, voce=voce, movimento=m, data=m.data))
    if fatte:
        registra(Azione.MODIFICA, raccolta, utente=utente,
                 attribuiti=[r.movimento.codice for r in fatte])  # fmt: skip
    return fatte


@transaction.atomic
def aggiungi_natura(raccolta, utente, *, data, descrizione, importo, criterio, donatore=""):
    raccolta = Raccolta.objects.select_for_update().get(pk=raccolta.pk)
    _controlla_aperta(raccolta)
    if not (descrizione or "").strip():
        raise OperazioneNonValida("Indicare la tipologia dei beni ricevuti.")
    if not importo or importo <= 0:
        raise OperazioneNonValida("Indicare il valore dei beni ricevuti.")
    riga = Riga.objects.create(raccolta=raccolta, voce="non_monetarie", data=data,
                               descrizione=descrizione.strip(), importo=importo,
                               criterio=criterio, donatore=donatore.strip())  # fmt: skip
    registra(Azione.MODIFICA, raccolta, utente=utente, natura=riga.descrizione, valore=str(importo))
    return riga


@transaction.atomic
def togli(riga, utente):
    _controlla_aperta(riga.raccolta)
    raccolta, testo = riga.raccolta, str(riga)
    riga.delete()
    registra(Azione.MODIFICA, raccolta, utente=utente, tolta=testo)


@transaction.atomic
def cambia_voce(riga, voce, utente):
    _controlla_aperta(riga.raccolta)
    if voce not in ETICHETTE_VOCI or (riga.provento != (voce in CHIAVI_PROVENTI)):
        raise OperazioneNonValida("Voce non compatibile con il movimento.")
    if riga.movimento_id and voce == "non_monetarie":
        raise OperazioneNonValida("Un incasso è una liberalità monetaria.")
    if not riga.movimento_id:
        raise OperazioneNonValida("I beni in natura restano liberalità non monetarie.")
    riga.voce = voce
    riga.save(update_fields=["voce"])
    registra(Azione.MODIFICA, riga.raccolta, utente=utente, voce=voce,
             movimento=riga.movimento.codice)  # fmt: skip


# --- rendiconto e controlli ----------------------------------------------------------------------


def rendiconto(raccolta):
    righe = list(raccolta.righe.select_related("movimento", "movimento__conto",
                                               "movimento__esercizio"))  # fmt: skip
    per_voce = {v: ZERO for v, _ in VOCI}
    contanti = banca = altro = natura = ZERO
    for r in righe:
        per_voce[r.voce] += r.valore or ZERO
        if r.voce == "liberalita" or r.voce == "altri_proventi":
            if r.movimento.conto.tipo == "cassa":
                contanti += r.valore
            elif r.movimento.conto.tipo == "banca":
                banca += r.valore
            else:
                altro += r.valore
            r.tracciabile = r.movimento.conto.tipo != "cassa"
        elif r.voce == "non_monetarie":
            natura += r.valore
    proventi = [(v, e, per_voce[v]) for v, e in PROVENTI]
    oneri = [(v, e, per_voce[v]) for v, e in ONERI]
    totale_a = sum((x[2] for x in proventi), ZERO)
    totale_b = sum((x[2] for x in oneri), ZERO)
    denaro = contanti + banca + altro
    return {
        "righe": righe, "proventi": proventi, "oneri": oneri, "totale_a": totale_a,
        "totale_b": totale_b, "risultato": totale_a - totale_b, "denaro": denaro,
        "contanti": contanti, "banca": banca, "altro": altro, "natura": natura,
        "netto_denaro": denaro - totale_b,
        "quota_oneri": (totale_b * 100 / totale_a).quantize(Decimal("1")) if totale_a else None,
    }  # fmt: skip


def scadenza_rendiconto(raccolta):
    """Il rendiconto delle raccolte occasionali si redige entro 4 mesi dalla chiusura
    dell'esercizio (art. 20 D.P.R. 600/1973) e si allega al rendiconto annuale."""
    return date(raccolta.al.year + 1, 4, 30)


def controlli(raccolta, dati=None):
    """Avvisi sulla singola raccolta: [(bloccante, testo)]."""
    dati = dati or rendiconto(raccolta)
    avvisi = []
    if not dati["righe"]:
        avvisi.append((True, "Nessun movimento attribuito: il rendiconto sarebbe vuoto."))
    if dati["risultato"] < 0 and not raccolta.motivazione_disavanzo.strip():
        avvisi.append((True, "Le uscite superano le entrate: indicare la motivazione del "
                             "disavanzo (Linee guida, art. 7 CTS)."))  # fmt: skip
    if dati["totale_b"] and not raccolta.costi.strip():
        avvisi.append((False, "Manca il dettaglio dei costi per la relazione illustrativa."))
    if raccolta.tipo == Raccolta.Tipo.OCCASIONALE and not raccolta.attivita.strip():
        avvisi.append((False, "Indicare le attività di interesse generale (art. 5 CTS) in cui si "
                              "impiega il netto."))  # fmt: skip
    if dati["quota_oneri"] is not None and dati["quota_oneri"] >= 80 and dati["risultato"] >= 0:
        avvisi.append((False, f"Gli oneri sono il {dati['quota_oneri']}% delle entrate: le Linee "
                              "guida chiedono costi ragionevoli."))  # fmt: skip
    annullati = [
        r.movimento.codice for r in dati["righe"] if r.movimento_id and r.movimento.annullato
    ]
    if annullati:
        avvisi.append((True, f"Movimenti annullati in prima nota: {', '.join(annullati)}. "
                             "Toglierli dalla raccolta."))  # fmt: skip
    numero = 2 if raccolta.tipo == Raccolta.Tipo.OCCASIONALE else 1
    fuori = [r.movimento.codice for r in dati["righe"]
             if r.movimento_id and not _e_raccolta(r.movimento.voce, numero)]  # fmt: skip
    if fuori:
        voce = "C.2 (raccolte occasionali)" if numero == 2 else "C.1 (raccolte abituali)"
        avvisi.append((False, f"Nel rendiconto annuale questi movimenti non sono nella voce "
                              f"{voce}: {', '.join(fuori)}. Valutare di correggere la voce in "
                              "prima nota."))  # fmt: skip
    if (raccolta.tipo == Raccolta.Tipo.OCCASIONALE and not raccolta.chiusa
            and date.today() > raccolta.al):  # fmt: skip
        avvisi.append((False, f"Raccolta conclusa: chiudere il rendiconto entro il "
                              f"{scadenza_rendiconto(raccolta):%d/%m/%Y}."))  # fmt: skip
    return avvisi


def non_attribuiti(anno):
    """Movimenti dell'anno in raccolta fondi occasionale (C.2) non attribuiti a una raccolta."""
    from apps.tesoreria.models import Movimento

    return [
        m for m in Movimento.objects.validi().filter(data__year=anno, riga_raccolta__isnull=True)
        .exclude(tipo="giroconto").select_related("voce", "voce__padre", "esercizio")
        .order_by("data", "numero")
        if _e_raccolta(m.voce, 2)
    ]  # fmt: skip


# --- chiusura ------------------------------------------------------------------------------------


def contesto_pdf(raccolta):
    from apps.core.models import Organizzazione

    return {"r": raccolta, "organizzazione": Organizzazione.corrente(), **rendiconto(raccolta)}


def pdf(raccolta):
    from apps.core.pdf import genera_pdf

    return genera_pdf("raccolte/pdf/rendiconto.html", contesto_pdf(raccolta))


@transaction.atomic
def chiudi(raccolta, utente, *, protocolla=False):
    raccolta = Raccolta.objects.select_for_update().get(pk=raccolta.pk)
    _controlla_aperta(raccolta)
    bloccanti = [t for b, t in controlli(raccolta) if b]
    if bloccanti:
        raise OperazioneNonValida(bloccanti)
    if protocolla and raccolta.protocollo_id is None:
        raccolta.protocollo = _protocolla(raccolta, pdf(raccolta), utente)
    raccolta.chiusa = True
    raccolta.modificato_da = utente
    raccolta.save(update_fields=["chiusa", "protocollo", "modificato_da", "modificato_il"])
    registra(Azione.MODIFICA, raccolta, utente=utente, chiusa=True,
             protocollo=str(raccolta.protocollo) if raccolta.protocollo_id else "")  # fmt: skip
    return raccolta


@transaction.atomic
def riapri(raccolta, utente, *, motivo):
    if not (motivo or "").strip():
        raise OperazioneNonValida("Indicare il motivo della riapertura.")
    raccolta = Raccolta.objects.select_for_update().get(pk=raccolta.pk)
    raccolta.chiusa = False
    raccolta.modificato_da = utente
    raccolta.save(update_fields=["chiusa", "modificato_da", "modificato_il"])
    registra(Azione.MODIFICA, raccolta, utente=utente, riaperta=motivo.strip())


def _protocolla(raccolta, contenuto, utente):
    from apps.protocollo import servizi as protocollo
    from apps.protocollo.models import Protocollo

    pr = protocollo.registra_protocollo(
        {
            "direzione": Protocollo.Direzione.INTERNO,
            "mezzo": Protocollo.Mezzo.MANO,
            "oggetto": f"Rendiconto e relazione della raccolta fondi «{raccolta.nome}» "
            f"({raccolta.dal:%d/%m/%Y}–{raccolta.al:%d/%m/%Y})",
        },
        [],
        utente,
    )
    protocollo.aggiungi_allegato(
        pr, ContentFile(contenuto, name="rendiconto_raccolta.pdf"), utente,
        principale=True, controlla=False,
    )  # fmt: skip
    return pr
