# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Foto dei soci fra installazioni collegate. L'elenco dei soci porta solo
# *              l'impronta SHA-256 della foto; le foto che qui non ci sono si scaricano cifrate
# *              (GET /soci/foto) o arrivano con la consegna a spinta (solo quelle non ancora
# *              inviate). Le foto ricevute restano in un deposito per impronta (MEDIA_ROOT,
# *              mai servito direttamente) finché la verifica non le applica; poi si puliscono.
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

import base64
import hashlib
import io
import logging
import re
from datetime import timedelta

from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.utils import timezone

log = logging.getLogger(__name__)
CARTELLA = "collegamenti/foto"
MAX_BYTE = 2 * 1024 * 1024  # una foto ripulita (600 px) ne pesa meno di 100 kB
PER_RICHIESTA = 20
MAX_PER_GIRO = 200  # le altre al giro successivo
GIORNI_DEPOSITO = 30
_IMPRONTA = re.compile(r"^[0-9a-f]{64}$")


def valida(impronta):
    return isinstance(impronta, str) and bool(_IMPRONTA.match(impronta))


def _percorso(impronta):
    if not valida(impronta):
        raise ValueError("impronta non valida")
    return f"{CARTELLA}/{impronta}.jpg"


def disponibile(impronta):
    return valida(impronta) and default_storage.exists(_percorso(impronta))


def leggi(impronta):
    with default_storage.open(_percorso(impronta), "rb") as f:
        return f.read()


def _immagine_valida(dati):
    from PIL import Image, UnidentifiedImageError

    try:
        with Image.open(io.BytesIO(dati)) as img:
            img.verify()
            return img.format == "JPEG"
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError, SyntaxError):
        return False


def deposita(impronta, dati):
    """Conserva una foto ricevuta se è un JPEG integro con quell'impronta; False altrimenti."""
    if not valida(impronta) or not isinstance(dati, bytes) or len(dati) > MAX_BYTE:
        return False
    if hashlib.sha256(dati).hexdigest() != impronta or not _immagine_valida(dati):
        return False
    if not default_storage.exists(_percorso(impronta)):
        default_storage.save(_percorso(impronta), ContentFile(dati))
    return True


def da_codificare(impronte):
    """{impronta: base64} delle foto dei soggetti qui con quelle impronte."""
    from apps.anagrafica.models import Soggetto

    risultato = {}
    for s in Soggetto.objects.filter(foto_impronta__in=list(impronte)).exclude(foto=""):
        try:
            with s.foto.open("rb") as f:
                dati = f.read()
        except OSError:
            continue
        if hashlib.sha256(dati).hexdigest() == s.foto_impronta:
            risultato[s.foto_impronta] = base64.b64encode(dati).decode()
    return risultato


def ricevi(codificate):
    """Deposita le foto ricevute {impronta: base64}; restituisce quante sono valide."""
    if not isinstance(codificate, dict):
        return 0
    valide = 0
    for impronta, testo in list(codificate.items())[:MAX_PER_GIRO]:
        try:
            dati = base64.b64decode(testo, validate=True)
        except (ValueError, TypeError):
            continue
        valide += deposita(impronta, dati)
    return valide


def mancanti(righe):
    """Impronte delle foto ricevute nell'elenco che qui non ci sono (né nei soggetti né nel
    deposito), al massimo MAX_PER_GIRO."""
    from apps.anagrafica.models import Soggetto

    remote = {r.get("foto") for r in righe if isinstance(r, dict) and valida(r.get("foto"))}
    if not remote:
        return []
    note = set(Soggetto.objects.filter(foto_impronta__in=remote)
               .values_list("foto_impronta", flat=True))  # fmt: skip
    return sorted(i for i in remote - note if not disponibile(i))[:MAX_PER_GIRO]


def scarica(cliente, righe):
    """Lettura: chiede alla controparte le foto che mancano (cifrate, a gruppi). Un errore non
    ferma la verifica: la foto arriverà al giro successivo."""
    from . import client
    from .trasporto import ErroreTrasporto

    elenco = mancanti(righe)
    for i in range(0, len(elenco), PER_RICHIESTA):
        gruppo = elenco[i : i + PER_RICHIESTA]
        try:
            risposta, _, _ = client.chiama(
                cliente, "GET", "/soci/foto?impronte=" + ",".join(gruppo)
            )
            if risposta.stato != 200:
                log.warning("Foto dei soci da %s: risposta %s", cliente, risposta.stato)
                return
            ricevi((client.json_risposta(risposta) or {}).get("foto"))
        except (client.ErroreCollegamento, ErroreTrasporto, ValueError) as e:
            log.warning("Foto dei soci da %s non scaricate: %s", cliente, e)
            return


def per_spinta(cliente, elenco):
    """Spinta: le foto dell'elenco non ancora inviate a questa controparte."""
    inviate = set(cliente.spinta_foto or [])
    nuove = sorted({r["foto"] for r in elenco if valida(r.get("foto"))} - inviate)
    return da_codificare(nuove[:MAX_PER_GIRO])


def pulizia(giorni=GIORNI_DEPOSITO):
    """Toglie dal deposito le foto ricevute da più di `giorni` (rieseguibile)."""
    try:
        _, nomi = default_storage.listdir(CARTELLA)
    except (FileNotFoundError, NotADirectoryError):
        return 0
    limite = timezone.now() - timedelta(days=giorni)
    tolte = 0
    for nome in nomi:
        percorso = f"{CARTELLA}/{nome}"
        if default_storage.get_modified_time(percorso) < limite:
            default_storage.delete(percorso)
            tolte += 1
    return tolte
