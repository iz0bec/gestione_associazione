# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Fascicoli del protocollo: apertura numerata per voce del titolario e anno
# *              (01.02/2026/3), inserimento dei protocolli, chiusura e riapertura, indice in PDF
# *              e documenti in ZIP. I riservati restano visibili solo a chi è autorizzato.
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

import tempfile
import zipfile

from django.db import transaction
from django.utils import timezone

from apps.core.audit import Azione, campi_modificati, registra
from apps.core.models import Organizzazione
from apps.core.numerazione import prossimo_numero
from apps.core.pdf import genera_pdf

from .models import DocumentoFascicolo, Fascicolo, Protocollo
from .servizi import OperazioneNonValida, nome_file_sicuro


def sequenza(classificazione):
    """Una numerazione annuale per ogni voce del titolario."""
    return f"fascicolo_{classificazione.pk}"


def _controlla_aperto(fascicolo):
    if not fascicolo.aperto:
        raise OperazioneNonValida(f"Il fascicolo {fascicolo.segnatura} è chiuso.")


@transaction.atomic
def apri_fascicolo(dati, utente, *, protocollo=None):
    """Apre un fascicolo (numero assegnato all'apertura); con `protocollo` vi inserisce subito
    il documento da cui nasce la pratica."""
    classificazione = dati.get("classificazione")
    if classificazione is None:
        raise OperazioneNonValida("Il fascicolo richiede una voce del titolario.")
    if not classificazione.attiva:
        raise OperazioneNonValida(f"La voce «{classificazione}» del titolario non è attiva.")
    oggetto = " ".join((dati.get("oggetto") or "").split())
    if not oggetto:
        raise OperazioneNonValida("L'oggetto del fascicolo è obbligatorio.")
    anno = timezone.localdate().year
    fascicolo = Fascicolo.objects.create(
        classificazione=classificazione,
        anno=anno,
        numero=prossimo_numero(sequenza(classificazione), anno),
        oggetto=oggetto[:500],
        descrizione=(dati.get("descrizione") or "").strip(),
        responsabile=dati.get("responsabile"),
        riservato=bool(dati.get("riservato")),
        creato_da=utente,
        modificato_da=utente,
    )
    registra(
        Azione.CREAZIONE, fascicolo, utente=utente, descrizione=f"Fascicolo {fascicolo.segnatura}"
    )
    if protocollo is not None:
        inserisci(fascicolo, protocollo, utente)
    return fascicolo


@transaction.atomic
def modifica_fascicolo(form, utente):
    """Oggetto, descrizione, responsabile e riservatezza; voce e numero non cambiano."""
    _controlla_aperto(Fascicolo.objects.get(pk=form.instance.pk))
    dettagli = campi_modificati(form)
    fascicolo = form.save(commit=False)
    fascicolo.modificato_da = utente
    fascicolo.save()
    if dettagli.get("campi"):
        registra(Azione.MODIFICA, fascicolo, utente=utente, **dettagli)
    return fascicolo


@transaction.atomic
def inserisci(fascicolo, protocollo, utente):
    """Inserisce un protocollo nel fascicolo; se il protocollo non è classificato prende la voce
    del fascicolo."""
    fascicolo = (
        Fascicolo.objects.select_for_update().select_related("classificazione").get(pk=fascicolo.pk)
    )
    _controlla_aperto(fascicolo)
    if protocollo.annullato:
        raise OperazioneNonValida(f"Il protocollo {protocollo.segnatura} è annullato.")
    _, nuovo = DocumentoFascicolo.objects.get_or_create(
        fascicolo=fascicolo, protocollo=protocollo, defaults={"aggiunto_da": utente}
    )
    if not nuovo:
        raise OperazioneNonValida(
            f"Il protocollo {protocollo.segnatura} è già nel fascicolo {fascicolo.segnatura}."
        )
    if protocollo.classificazione_id is None:
        protocollo.classificazione = fascicolo.classificazione
        protocollo.modificato_da = utente
        protocollo.save(update_fields=["classificazione", "modificato_da", "modificato_il"])
    registra(
        Azione.MODIFICA,
        fascicolo,
        utente=utente,
        descrizione=f"Inserito il protocollo {protocollo.segnatura}",
        protocollo=protocollo.segnatura,
    )
    return fascicolo


@transaction.atomic
def togli(fascicolo, protocollo, utente):
    """Toglie un protocollo inserito per errore (solo a fascicolo aperto)."""
    fascicolo = Fascicolo.objects.select_for_update().get(pk=fascicolo.pk)
    _controlla_aperto(fascicolo)
    tolti, _ = DocumentoFascicolo.objects.filter(
        fascicolo=fascicolo, protocollo=protocollo
    ).delete()
    if not tolti:
        raise OperazioneNonValida(f"Il protocollo {protocollo.segnatura} non è nel fascicolo.")
    registra(
        Azione.MODIFICA,
        fascicolo,
        utente=utente,
        descrizione=f"Tolto il protocollo {protocollo.segnatura}",
        protocollo=protocollo.segnatura,
    )


@transaction.atomic
def chiudi(fascicolo, utente):
    fascicolo = Fascicolo.objects.select_for_update().get(pk=fascicolo.pk)
    _controlla_aperto(fascicolo)
    fascicolo.chiuso_il = timezone.now()
    fascicolo.chiuso_da = utente
    fascicolo.modificato_da = utente
    fascicolo.save()
    registra(Azione.MODIFICA, fascicolo, utente=utente, descrizione="Fascicolo chiuso", chiuso=True)
    return fascicolo


@transaction.atomic
def riapri(fascicolo, utente, motivo):
    motivo = (motivo or "").strip()
    if len(motivo) < 5:
        raise OperazioneNonValida("Indicare il motivo della riapertura.")
    fascicolo = Fascicolo.objects.select_for_update().get(pk=fascicolo.pk)
    if fascicolo.aperto:
        raise OperazioneNonValida("Il fascicolo è già aperto.")
    if fascicolo.in_deposito:
        raise OperazioneNonValida(
            "Il fascicolo è nell'archivio di deposito: va prima richiamato nell'archivio corrente."
        )
    fascicolo.chiuso_il = None
    fascicolo.chiuso_da = None
    fascicolo.modificato_da = utente
    fascicolo.save()
    registra(
        Azione.MODIFICA, fascicolo, utente=utente, descrizione="Fascicolo riaperto", motivo=motivo
    )
    return fascicolo


def documenti(fascicolo, utente):
    """Protocolli del fascicolo visibili all'utente, in ordine di registrazione."""
    return (
        Protocollo.objects.visibili_a(utente)
        .filter(fascicoli=fascicolo)
        .select_related("classificazione")
        .prefetch_related("corrispondenti", "allegati")
        .order_by("registrato_il", "anno", "numero")
    )


def nascosti(fascicolo, utente):
    """Quanti documenti riservati del fascicolo l'utente non vede."""
    return fascicolo.protocolli.count() - documenti(fascicolo, utente).count()


def _contesto_indice(fascicolo, utente):
    return {
        "fascicolo": fascicolo,
        "documenti": documenti(fascicolo, utente),
        "nascosti": nascosti(fascicolo, utente),
        "organizzazione": Organizzazione.corrente(),
        "adesso": timezone.localtime(),
    }


def nome_base(fascicolo):
    return nome_file_sicuro(f"fascicolo_{fascicolo.segnatura.replace('/', '_')}")


def pdf_indice(fascicolo, utente):
    registra(
        Azione.ESPORTAZIONE, fascicolo, utente=utente, descrizione="Indice del fascicolo (PDF)"
    )
    return genera_pdf(
        "protocollo/pdf/fascicolo.html", _contesto_indice(fascicolo, utente), sigilla=True
    )


def archivio_zip(fascicolo, utente):
    """ZIP con l'indice in PDF e i documenti di ogni protocollo in una cartella «numero - oggetto».
    Restituisce un file temporaneo aperto, posizionato all'inizio."""
    elenco = list(documenti(fascicolo, utente))
    contesto = _contesto_indice(fascicolo, utente) | {"documenti": elenco}
    temporaneo = tempfile.SpooledTemporaryFile(max_size=20 * 1024 * 1024)  # noqa: SIM115 - lo chiude la risposta
    with zipfile.ZipFile(temporaneo, "w", zipfile.ZIP_DEFLATED) as z:
        indice = genera_pdf("protocollo/pdf/fascicolo.html", contesto, sigilla=True)
        z.writestr("00_indice.pdf", indice)
        for p in elenco:
            cartella = nome_file_sicuro(f"{p.segnatura} - {p.oggetto[:60]}")
            usati = set()
            for a in p.allegati.all():
                nome = nome_file_sicuro(a.nome)
                if nome in usati:
                    nome = f"{a.pk}_{nome}"
                usati.add(nome)
                try:
                    with a.file.open("rb") as f:
                        z.writestr(f"{cartella}/{nome}", f.read())
                except FileNotFoundError:
                    z.writestr(f"{cartella}/{nome}.MANCANTE.txt", "File non trovato sul server.")
    riservati = [p.segnatura for p in elenco if p.riservato]
    registra(
        Azione.ESPORTAZIONE,
        fascicolo,
        utente=utente,
        descrizione="Documenti del fascicolo (ZIP)",
        protocolli=len(elenco),
        **({"riservati": riservati} if riservati else {}),
    )
    temporaneo.seek(0)
    return temporaneo
