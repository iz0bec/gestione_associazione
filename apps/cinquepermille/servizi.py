# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Cinque per mille: imputazione delle spese di prima nota alle macrovoci,
# *              accantonamento, rendiconto (Mod. A), rendiconto dell'accantonamento (Mod. B),
# *              elenco dei giustificativi, relazione, scadenze e controlli. La prima nota resta.
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

from datetime import date, timedelta
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.db import transaction
from django.db.models import Sum

from apps.core import moduli
from apps.core.audit import Azione, campi_modificati, registra
from apps.volontariato.qualifiche import aggiungi_mesi

from .models import MACROVOCI, SOLO_TRACCIABILI, Contributo, Imputazione

ZERO = Decimal("0")
DICITURA = "Spesa sostenuta con il contributo cinque per mille, anno finanziario {anno}"
PAROLE_PROMOZIONE = ("5 per mille", "5x1000", "cinque per mille", "5 x 1000")


class OperazioneNonValida(ValidationError):
    """Operazione rifiutata (messaggio per l'utente)."""


def attivo():
    return moduli.attivo("cinquepermille")


@transaction.atomic
def salva_contributo(form, utente):
    nuovo = form.instance.pk is None
    dettagli = {} if nuovo else campi_modificati(form)
    c = form.save(commit=False)
    if c.accantonamento < 0 or c.accantonamento > c.importo:
        raise OperazioneNonValida("L'accantonamento non può superare il contributo.")
    if c.movimento_id:
        m = c.movimento
        if m.tipo != "entrata" or m.annullato:
            raise OperazioneNonValida("L'incasso deve essere un'entrata valida di prima nota.")
    if nuovo:
        c.creato_da = utente
    c.modificato_da = utente
    c.save()
    if nuovo:
        registra(Azione.CREAZIONE, c, utente=utente, importo=str(c.importo))
    elif dettagli.get("campi"):
        registra(Azione.MODIFICA, c, utente=utente, **dettagli)
    return c


def periodo(contributo):
    """Spese ammissibili: dalla pubblicazione dell'elenco (se indicata) o dalla percezione, fino a
    12 mesi dopo la percezione; per l'accantonamento fino a 36 mesi."""
    inizio = contributo.spese_dal or contributo.data_percezione
    return inizio, aggiungi_mesi(contributo.data_percezione, 12) - timedelta(days=1)


def fine_accantonamento(contributo):
    return aggiungi_mesi(contributo.data_percezione, 36) - timedelta(days=1)


def imputato_movimento(movimento, escludi=None):
    q = Imputazione.objects.filter(movimento=movimento)
    if escludi:
        q = q.exclude(pk=escludi.pk)
    return q.aggregate(s=Sum("importo"))["s"] or ZERO


@transaction.atomic
def imputa(contributo, utente, *, movimento, macrovoce, importo=None, descrizione="",
           da_accantonamento=False):  # fmt: skip
    if movimento.tipo != "uscita" or movimento.annullato:
        raise OperazioneNonValida(f"{movimento.codice}: si imputano solo uscite valide.")
    if macrovoce not in dict(MACROVOCI):
        raise OperazioneNonValida("Macrovoce non valida.")
    residuo = movimento.importo - imputato_movimento(movimento)
    importo = importo or residuo
    if importo <= 0 or importo > residuo:
        raise OperazioneNonValida(
            f"{movimento.codice}: si possono imputare al massimo {residuo} € (il resto è già "
            "imputato)."
        )
    if macrovoce in SOLO_TRACCIABILI and movimento.conto.tipo == "cassa":
        raise OperazioneNonValida(
            "Le erogazioni ad articolazioni territoriali ed enti terzi (4.2, 4.3) si pagano solo "
            "con bonifico o assegno, non in contanti."
        )
    testo = f"{movimento.descrizione} {descrizione}".lower()
    if any(p in testo for p in PAROLE_PROMOZIONE):
        raise OperazioneNonValida(
            "Le spese per promuovere il cinque per mille non si pagano con il contributo."
        )
    if da_accantonamento and not contributo.accantonamento:
        raise OperazioneNonValida("Questo contributo non ha un accantonamento.")
    inizio, fine = periodo(contributo)
    if da_accantonamento:
        fine = fine_accantonamento(contributo)
    if not (inizio <= movimento.data <= fine):
        raise OperazioneNonValida(
            f"{movimento.codice} del {movimento.data:%d/%m/%Y} è fuori dal periodo ammissibile "
            f"({inizio:%d/%m/%Y}–{fine:%d/%m/%Y})."
        )
    i = Imputazione.objects.create(
        contributo=contributo, movimento=movimento, macrovoce=macrovoce, importo=importo,
        descrizione=descrizione.strip(), da_accantonamento=da_accantonamento,
    )  # fmt: skip
    registra(Azione.MODIFICA, contributo, utente=utente, imputata=movimento.codice,
             macrovoce=macrovoce, importo=str(importo))  # fmt: skip
    return i


@transaction.atomic
def togli(imputazione, utente):
    c, codice = imputazione.contributo, imputazione.movimento.codice
    imputazione.delete()
    registra(Azione.MODIFICA, c, utente=utente, tolta=codice)


def candidati(contributo):
    """Uscite del periodo (12 mesi, o 36 con l'accantonamento) non ancora imputate per intero."""
    from apps.tesoreria.models import Movimento

    inizio, fine = periodo(contributo)
    if contributo.accantonamento:
        fine = fine_accantonamento(contributo)
    righe = []
    for m in (Movimento.objects.validi().filter(tipo="uscita", data__gte=inizio, data__lte=fine)
              .select_related("voce", "voce__padre", "conto", "esercizio")
              .order_by("data", "numero")):  # fmt: skip
        m.residuo = m.importo - imputato_movimento(m)
        if m.residuo > 0:
            righe.append(m)
    return righe


def rendiconto(contributo):
    spese = list(contributo.spese.select_related("movimento", "movimento__conto",
                                                 "movimento__esercizio"))  # fmt: skip
    ordinarie = [s for s in spese if not s.da_accantonamento]
    del_fondo = [s for s in spese if s.da_accantonamento]
    voci = [(k, e, sum((s.importo for s in ordinarie if s.macrovoce == k), ZERO))
            for k, e in MACROVOCI]  # fmt: skip
    speso = sum((v[2] for v in voci), ZERO)
    speso_fondo = sum((s.importo for s in del_fondo), ZERO)
    totale = speso + contributo.accantonamento
    return {
        "spese": spese, "ordinarie": ordinarie, "del_fondo": del_fondo, "voci": voci,
        "speso": speso, "totale": totale, "da_imputare": contributo.importo - totale,
        "speso_fondo": speso_fondo, "residuo_fondo": contributo.accantonamento - speso_fondo,
        "voci_fondo": [(k, e, sum((s.importo for s in del_fondo if s.macrovoce == k), ZERO))
                       for k, e in MACROVOCI],
    }  # fmt: skip


def scadenze(contributo):
    """[(adempimento, data, fatto il)] secondo il DPCM 23/7/2020 e le linee guida."""
    redazione = aggiungi_mesi(contributo.data_percezione, 12)
    righe = [("Redazione di rendiconto e relazione", redazione, contributo.redatto_il)]
    if contributo.sopra_soglia:
        trasmissione = redazione + timedelta(days=30)
        pubblicazione = redazione + timedelta(days=60)
        righe += [
            ("Trasmissione al Ministero (piattaforma)", trasmissione, contributo.trasmesso_il),
            ("Pubblicazione sul sito", pubblicazione, contributo.pubblicato_il),
            ("Comunicazione dell'indirizzo di pubblicazione",
             (contributo.pubblicato_il or pubblicazione) + timedelta(days=7),
             contributo.comunicato_il),
        ]  # fmt: skip
    if contributo.accantonamento:
        righe.append(("Spesa e rendiconto dell'accantonamento (Mod. B)",
                      fine_accantonamento(contributo), None))  # fmt: skip
    return righe


def controlli(contributo, dati=None):
    """[(bloccante, testo)]: i bloccanti impediscono di segnare il rendiconto come redatto."""
    dati = dati or rendiconto(contributo)
    avvisi = []
    if dati["da_imputare"] > 0:
        avvisi.append((True, f"Restano {dati['da_imputare']} € da imputare o da accantonare: "
                             "il rendiconto deve coprire tutto il contributo."))  # fmt: skip
    if dati["da_imputare"] < 0:
        avvisi.append((True, f"Spese e accantonamento superano il contributo di "
                             f"{-dati['da_imputare']} €."))  # fmt: skip
    if contributo.accantonamento and not (contributo.delibera_id or contributo.delibera_testo):
        avvisi.append((True, "L'accantonamento richiede la delibera dell'organo competente."))
    if contributo.accantonamento and not contributo.finalita_accantonamento.strip():
        avvisi.append((True, "Indicare il progetto per cui si accantona."))
    if dati["speso_fondo"] > contributo.accantonamento:
        avvisi.append((True, "Le spese dell'accantonamento superano la quota accantonata."))
    annullati = {s.movimento.codice for s in dati["spese"] if s.movimento.annullato}
    if annullati:
        avvisi.append((True, f"Movimenti annullati in prima nota: {', '.join(sorted(annullati))}."))
    usate = {s.macrovoce for s in dati["ordinarie"]}
    mancanti = [k for k in sorted(usate) if not (contributo.relazione.get(k) or "").strip()]
    if mancanti:
        avvisi.append((False, f"Relazione da completare per le macrovoci {', '.join(mancanti)}."))
    if not contributo.movimento_id:
        avvisi.append(
            (False, "Collegare l'incasso di prima nota (voce «Entrate del 5 per mille»).")
        )
    oggi = date.today()
    for nome, giorno, fatto in scadenze(contributo):
        if not fatto and nome != "Spesa e rendiconto dell'accantonamento (Mod. B)":
            if oggi > giorno:
                avvisi.append((False, f"Scaduto il {giorno:%d/%m/%Y}: {nome.lower()}."))
            elif (giorno - oggi).days <= 60:
                avvisi.append((False, f"Entro il {giorno:%d/%m/%Y}: {nome.lower()}."))
    return avvisi


@transaction.atomic
def segna_redatto(contributo, utente, *, giorno=None, protocolla=False):
    contributo = Contributo.objects.select_for_update().get(pk=contributo.pk)
    bloccanti = [t for b, t in controlli(contributo) if b]
    if bloccanti:
        raise OperazioneNonValida(bloccanti)
    contributo.redatto_il = giorno or date.today()
    if protocolla and not contributo.protocollo_id:
        contributo.protocollo = _protocolla(contributo, utente)
    contributo.modificato_da = utente
    contributo.save(update_fields=["redatto_il", "protocollo", "modificato_da", "modificato_il"])
    registra(Azione.MODIFICA, contributo, utente=utente, redatto=str(contributo.redatto_il))
    return contributo


@transaction.atomic
def segna(contributo, utente, *, campo, giorno, indirizzo=""):
    if campo not in ("trasmesso_il", "pubblicato_il", "comunicato_il"):
        raise OperazioneNonValida("Adempimento non valido.")
    setattr(contributo, campo, giorno)
    campi = [campo, "modificato_da", "modificato_il"]
    if campo == "pubblicato_il" and indirizzo:
        contributo.indirizzo_pubblicazione = indirizzo
        campi.append("indirizzo_pubblicazione")
    contributo.modificato_da = utente
    contributo.save(update_fields=campi)
    registra(Azione.MODIFICA, contributo, utente=utente, **{campo: str(giorno)})


def contesto_pdf(contributo):
    from apps.core.models import Organizzazione

    return {"c": contributo, "organizzazione": Organizzazione.corrente(),
            "dicitura": DICITURA.format(anno=contributo.anno),
            "relazioni": [(k, e, contributo.relazione.get(k, ""))
                          for k, e in MACROVOCI],
            **rendiconto(contributo)}  # fmt: skip


def _protocolla(contributo, utente):
    from apps.core.pdf import genera_pdf
    from apps.protocollo import servizi as protocollo
    from apps.protocollo.models import Protocollo

    pdf = genera_pdf("cinquepermille/pdf/rendiconto.html", contesto_pdf(contributo))
    pr = protocollo.registra_protocollo(
        {"direzione": Protocollo.Direzione.INTERNO, "mezzo": Protocollo.Mezzo.MANO,
         "oggetto": f"Rendiconto e relazione del contributo cinque per mille, anno finanziario "
                    f"{contributo.anno}"},
        [], utente,
    )  # fmt: skip
    nome = f"cinque_per_mille_{contributo.anno}.pdf"
    protocollo.aggiungi_allegato(pr, ContentFile(pdf, name=nome), utente, principale=True,
                                 controlla=False)  # fmt: skip
    return pr
