# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Verifica delle firme digitali dei documenti (PDF firmati PAdES e buste .p7m
# *              CAdES, anche annidate), estrazione del documento contenuto nel .p7m e sigillo
# *              elettronico dell'ente sui PDF prodotti dal gestionale.
# *              La verifica controlla integrità, firmatario e validità del certificato alla
# *              data della firma; non consulta l'elenco europeo dei prestatori di fiducia né la
# *              revoca (lavoro fuori linea): «qualificata» è quanto dichiara il certificato.
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

import asyncio
import base64
import binascii
import contextlib
import hashlib
import io
import logging
import re
from datetime import UTC, datetime

from django.utils import timezone

log = logging.getLogger(__name__)
# pyHanko scrive nel registro ogni certificato non attendibile (sempre, fuori linea): rumore
for _nome in ("pyhanko", "pyhanko_certvalidator"):
    logging.getLogger(_nome).setLevel(logging.CRITICAL)

PADES, CADES = "PAdES", "CAdES"
VALIDA, NON_VALIDA, ILLEGGIBILE = "valida", "non_valida", "illeggibile"
MAX_ANNIDAMENTO = 5
# QCStatements (RFC 3739) e i tipi ETSI EN 319 412-5, cercati nel valore DER dell'estensione
_OID_QC_STATEMENTS = "1.3.6.1.5.5.7.1.3"
_QC_CONFORME = bytes.fromhex("060604008e460101")
_QC_SIGILLO = bytes.fromhex("060704008e46010602")
_RE_CF = re.compile(r"^(?:TINIT-|IT:)?([A-Z0-9]{11,16})$")


class FirmaNonLeggibile(Exception):
    pass


# --- riconoscimento -----------------------------------------------------------------------------


def e_p7m(nome, dati=None):
    return (nome or "").lower().endswith(".p7m")


def e_pdf_firmato(dati):
    return dati[:1024].lstrip().startswith(b"%PDF") and b"/ByteRange" in dati


def da_verificare(nome, dati):
    """Il file porta (probabilmente) una firma digitale da verificare."""
    return e_p7m(nome) or e_pdf_firmato(dati)


def nome_contenuto(nome):
    """«lettera.pdf.p7m.p7m» → «lettera.pdf»."""
    while nome.lower().endswith(".p7m"):
        nome = nome[:-4]
    return nome or "documento"


# --- certificati --------------------------------------------------------------------------------


def _data(valore):
    if valore is None:
        return None
    if valore.tzinfo is None:
        valore = valore.replace(tzinfo=UTC)
    return valore.isoformat()


def _descrivi_certificato(cert):
    """Dati del firmatario da un certificato asn1crypto."""
    soggetto = cert.subject.native
    emittente = cert.issuer.native
    nome = " ".join(p for p in (soggetto.get("given_name"), soggetto.get("surname")) if p)
    nome = nome or soggetto.get("common_name") or cert.subject.human_friendly
    if isinstance(nome, list):
        nome = " ".join(nome)
    seriale = soggetto.get("serial_number") or ""
    m = _RE_CF.match(str(seriale).upper())
    org = emittente.get("organization_name") or ""
    nome_emittente = emittente.get("common_name") or org or cert.issuer.human_friendly
    qc = b""
    for ext in cert["tbs_certificate"]["extensions"] or []:
        if ext["extn_id"].dotted == _OID_QC_STATEMENTS:
            qc = ext["extn_value"].contents
    testo_emittente = f"{org} {nome_emittente}".lower()
    return {
        "firmatario": str(nome)[:200],
        "codice_fiscale": m[1] if m else "",
        "organizzazione": str(soggetto.get("organization_name") or "")[:200],
        "emittente": str(nome_emittente)[:200],
        "qualificata": _QC_CONFORME in qc,
        "sigillo": _QC_SIGILLO in qc,
        "cie": "ministero dell" in testo_emittente and "intern" in testo_emittente,
        "autoemesso": cert.subject == cert.issuer,
        "valido_dal": _data(cert["tbs_certificate"]["validity"]["not_before"].native),
        "valido_al": _data(cert["tbs_certificate"]["validity"]["not_after"].native),
    }


def _illeggibile(errore, livello):
    return {
        "firmatario": "sconosciuto",
        "integra": False,
        "certificato_valido": False,
        "errore": errore,
        "livello": livello,
    }


def _valido_alla_data(info, quando):
    quando = quando or datetime.now(UTC)
    dal = datetime.fromisoformat(info["valido_dal"]) if info["valido_dal"] else None
    al = datetime.fromisoformat(info["valido_al"]) if info["valido_al"] else None
    return (dal is None or dal <= quando) and (al is None or quando <= al)


# --- CAdES (.p7m) -------------------------------------------------------------------------------


def _carica_cms(dati):
    from asn1crypto import cms

    candidati = [dati]
    testo = dati.strip()
    if testo.startswith(b"-----BEGIN"):
        testo = b"".join(r for r in testo.splitlines() if not r.startswith(b"-----"))
    with contextlib.suppress(binascii.Error, ValueError):
        candidati.append(base64.b64decode(testo, validate=False))
    for c in candidati:
        try:
            info = cms.ContentInfo.load(c, strict=False)
            if info["content_type"].native == "signed_data":
                info["content"]["signer_infos"]  # forza l'analisi
                return info["content"]
        except (ValueError, TypeError, KeyError):
            continue
    raise FirmaNonLeggibile("Il file .p7m non contiene una firma CAdES leggibile.")


def _certificato_di(signed_data, signer_info):
    sid = signer_info["sid"]
    for scelta in signed_data["certificates"] or []:
        cert = scelta.chosen
        if getattr(cert, "serial_number", None) is None:
            continue
        if sid.name == "issuer_and_serial_number":
            if (cert.issuer == sid.chosen["issuer"]
                    and cert.serial_number == sid.chosen["serial_number"].native):  # fmt: skip
                return cert
        elif cert.key_identifier == sid.chosen.native:
            return cert
    return None


def _ora_firma(signer_info):
    for attr in signer_info["signed_attrs"] or []:
        if attr["type"].native == "signing_time":
            return attr["values"][0].native
    return None


def _verifica_cades(dati, livello=0):
    """(firme, contenuto) di una busta .p7m, scendendo nelle buste annidate."""
    from pyhanko.sign.validation.generic_cms import validate_sig_integrity

    sd = _carica_cms(dati)
    contenuto = sd["encap_content_info"]["content"].native
    if contenuto is None:
        raise FirmaNonLeggibile(
            "Firma separata (detached): il documento firmato non è incluso nel file."
        )
    tipo = sd["encap_content_info"]["content_type"].native
    firme = []
    for si in sd["signer_infos"]:
        cert = _certificato_di(sd, si)
        if cert is None:
            firme.append(_illeggibile("Certificato del firmatario assente.", livello))
            continue
        info = _descrivi_certificato(cert)
        try:
            algoritmo = si["digest_algorithm"]["algorithm"].native
            impronta = hashlib.new(algoritmo, contenuto).digest()
            integra, valida = validate_sig_integrity(si, cert, tipo, impronta)
        except Exception as e:  # algoritmi non gestiti, strutture malformate
            log.info("firma CAdES non verificabile: %s", e)
            integra = valida = False
        quando = _ora_firma(si)
        firme.append(info | {
            "data": _data(quando),
            "integra": bool(integra and valida),
            "certificato_valido": _valido_alla_data(info, quando),
            "livello": livello,
        })  # fmt: skip
    if livello < MAX_ANNIDAMENTO:
        try:
            interne, contenuto = _verifica_cades(contenuto, livello + 1)
            firme += interne
        except FirmaNonLeggibile:
            pass  # il contenuto è il documento vero
    return firme, contenuto


def estrai_contenuto(dati):
    """Il documento dentro una busta .p7m (anche annidata)."""
    return _verifica_cades(dati)[1]


# --- PAdES --------------------------------------------------------------------------------------


def _verifica_pades(dati):
    from pyhanko.pdf_utils.reader import PdfFileReader
    from pyhanko.sign.diff_analysis import ModificationLevel
    from pyhanko.sign.validation import async_validate_pdf_signature
    from pyhanko.sign.validation.status import SignatureCoverageLevel
    from pyhanko_certvalidator import ValidationContext

    try:
        lettore = PdfFileReader(io.BytesIO(dati), strict=False)
        incorporate = list(lettore.embedded_signatures)
    except Exception as e:
        raise FirmaNonLeggibile("Il PDF non è leggibile.") from e
    if not incorporate:
        raise FirmaNonLeggibile("Il PDF non contiene firme digitali.")
    firme = []
    for i, sig in enumerate(incorporate):
        contesto = ValidationContext(trust_roots=[], allow_fetching=False)
        try:
            stato = asyncio.run(
                async_validate_pdf_signature(sig, signer_validation_context=contesto)
            )
        except Exception as e:
            log.info("firma PAdES non verificabile: %s", e)
            firme.append(_illeggibile("Firma non verificabile.", i))
            continue
        info = _descrivi_certificato(stato.signing_cert)
        quando = stato.signer_reported_dt
        coperto = stato.coverage == SignatureCoverageLevel.ENTIRE_FILE
        firme.append(info | {
            "data": _data(quando),
            "integra": bool(stato.intact and stato.valid),
            "certificato_valido": _valido_alla_data(info, quando),
            # modifiche dopo la firma: ammesse solo altre firme o annotazioni consentite
            "modificato_dopo": not coperto and (
                stato.docmdp_ok is False
                or stato.modification_level in (None, ModificationLevel.OTHER)
            ),
            "livello": i,
        })  # fmt: skip
    return firme


# --- esito --------------------------------------------------------------------------------------


def verifica(dati, nome=""):
    """Esito della verifica, salvabile come JSON. `None` se il file non è firmato."""
    if not da_verificare(nome, dati):
        return None
    formato = CADES if e_p7m(nome) or not dati.lstrip().startswith(b"%PDF") else PADES
    esito = {"formato": formato, "verificata_il": timezone.now().isoformat(), "firme": []}
    try:
        if formato == CADES:
            firme, contenuto = _verifica_cades(dati)
            esito["contenuto"] = {
                "nome": nome_contenuto(nome),
                "dimensione": len(contenuto),
                "impronta": hashlib.sha256(contenuto).hexdigest(),
            }
        else:
            firme = _verifica_pades(dati)
    except FirmaNonLeggibile as e:
        return esito | {"esito": ILLEGGIBILE, "messaggio": str(e)}
    esito["firme"] = firme
    buone = all(f["integra"] and f["certificato_valido"] and not f.get("modificato_dopo")
                for f in firme)  # fmt: skip
    esito["esito"] = VALIDA if firme and buone else NON_VALIDA
    esito["messaggio"] = _messaggio(firme) if not buone else ""
    return esito


def _messaggio(firme):
    if any(not f["integra"] for f in firme):
        return "Il documento è stato modificato dopo la firma o la firma è danneggiata."
    if any(f.get("modificato_dopo") for f in firme):
        return "Il PDF contiene modifiche successive alla firma."
    return "Il certificato non era valido alla data della firma (scaduto o non ancora valido)."


def verifica_file(file, nome=""):
    """Come `verifica`, da un file Django; non solleva mai (la registrazione non si blocca)."""
    try:
        file.seek(0)
        dati = file.read()
        file.seek(0)
        return verifica(dati, nome or getattr(file, "name", ""))
    except Exception:
        log.exception("verifica della firma digitale non riuscita")
        return None


def firmatari(esito):
    """«Mario Rossi, Anna Bianchi» per gli elenchi."""
    return ", ".join(dict.fromkeys(f["firmatario"] for f in (esito or {}).get("firme", [])))


# --- corrispondenza con la bozza ----------------------------------------------------------------


def corrisponde_alla_bozza(dati_firmati, nome, bozza):
    """Il documento firmato è la bozza preparata dal gestionale: per il .p7m il contenuto è
    identico, per il PDF firmato la bozza è la prima revisione (la firma si aggiunge in coda)."""
    if e_p7m(nome):
        try:
            return estrai_contenuto(dati_firmati) == bozza
        except FirmaNonLeggibile:
            return False
    return dati_firmati.startswith(bozza)


# --- sigillo dell'ente sui PDF ------------------------------------------------------------------


def sigilla_pdf(pdf):
    """Firma PAdES invisibile con il sigillo dell'ente. Restituisce il PDF invariato se il sigillo
    non è attivo o non è disponibile: un PDF senza sigillo è meglio di nessun PDF."""
    from apps.core.models import Organizzazione

    try:
        if not Organizzazione.corrente().sigilla_pdf:
            return pdf
        return _sigilla(pdf)
    except Exception:
        log.exception("sigillo del PDF non apposto")
        return pdf


def _sigilla(pdf):
    from asn1crypto import keys as akeys
    from asn1crypto import x509 as ax509
    from cryptography.hazmat.primitives import serialization
    from pyhanko.pdf_utils.incremental_writer import IncrementalPdfFileWriter
    from pyhanko.sign import fields, signers
    from pyhanko_certvalidator.registry import SimpleCertificateStore

    from apps.core.cifratura import cifratura_disponibile

    from .segnatura import _materiale, sigillo_attivo

    if not cifratura_disponibile():
        return pdf
    sigillo = sigillo_attivo()
    chiave, certificati = _materiale(sigillo)
    der = [ax509.Certificate.load(c.public_bytes(serialization.Encoding.DER)) for c in certificati]
    firmatario = signers.SimpleSigner(
        signing_cert=der[0],
        signing_key=akeys.PrivateKeyInfo.load(
            chiave.private_bytes(
                serialization.Encoding.DER,
                serialization.PrivateFormat.PKCS8,
                serialization.NoEncryption(),
            )
        ),  # fmt: skip
        cert_registry=SimpleCertificateStore.from_certs(der[1:]),
    )
    scrittore = IncrementalPdfFileWriter(io.BytesIO(pdf), strict=False)
    uscita = signers.sign_pdf(
        scrittore,
        signers.PdfSignatureMetadata(
            field_name="SigilloEnte",
            reason="Documento prodotto dal gestionale",
            subfilter=fields.SigSeedSubFilter.PADES,
        ),
        signer=firmatario,
    )
    return uscita.getvalue()
