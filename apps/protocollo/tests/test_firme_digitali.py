# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Test delle firme digitali: verifica PAdES e .p7m (annidati, base64), documento
# *              alterato, certificato scaduto, CIE e firma qualificata, percorso «da firmare»
# *              dalla stampa al protocollo, sigillo dell'ente sui PDF e copia con il timbro.
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

import asyncio
import base64
import io
from datetime import UTC, datetime, timedelta

import pytest
from asn1crypto import keys as akeys
from asn1crypto import x509 as ax509
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from pyhanko.pdf_utils.incremental_writer import IncrementalPdfFileWriter
from pyhanko.pdf_utils.reader import PdfFileReader
from pyhanko.sign import signers
from pyhanko_certvalidator.registry import SimpleCertificateStore

from apps.anagrafica.models import Soggetto
from apps.core.cifratura import nuova_chiave
from apps.core.models import Organizzazione
from apps.core.pdf import genera_pdf
from apps.documenti import servizi as documenti
from apps.documenti.models import ModelloStampa
from apps.protocollo import firme_digitali, segnatura, servizi, spedizioni
from apps.protocollo.models import DocumentoDaFirmare
from apps.protocollo.servizi import OperazioneNonValida

pytestmark = pytest.mark.django_db
# QCStatements con la sola dichiarazione di conformità (certificato qualificato)
QC_CONFORME = bytes.fromhex("300a3008060604008e460101")


def _pdf(testo="Lettera di prova"):
    return genera_pdf("protocollo/pdf/timbro.html", {"righe": [testo], "larghezza": 595,
                                                     "altezza": 842})  # fmt: skip


def _nome(cn, **altri):
    attributi = [x509.NameAttribute(NameOID.COMMON_NAME, cn)]
    for oid, valore in altri.items():
        attributi.append(x509.NameAttribute(getattr(NameOID, oid), valore))
    return x509.Name(attributi)


class Firmatario:
    """Certificato di prova emesso da una CA di prova, con firma PAdES e CAdES."""

    def __init__(self, cn="Mario Rossi", cf="RSSMRA80A01H501U", *, qualificato=False,
                 emittente="CA di prova", organizzazione_ca="Prestatore di prova",
                 scaduto=False):  # fmt: skip
        ora = datetime.now(UTC)
        self.ca_chiave = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        ca_nome = _nome(emittente, ORGANIZATION_NAME=organizzazione_ca)
        self.ca = (
            x509.CertificateBuilder().subject_name(ca_nome).issuer_name(ca_nome)
            .public_key(self.ca_chiave.public_key()).serial_number(1)
            .not_valid_before(ora - timedelta(days=400)).not_valid_after(ora + timedelta(days=400))
            .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
            .sign(self.ca_chiave, hashes.SHA256())
        )  # fmt: skip
        self.chiave = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        inizio, fine = (ora - timedelta(days=300), ora - timedelta(days=10)) if scaduto else (
            ora - timedelta(days=1), ora + timedelta(days=300))  # fmt: skip
        costruttore = (
            x509.CertificateBuilder()
            .subject_name(_nome(cn, SERIAL_NUMBER=f"TINIT-{cf}"))
            .issuer_name(ca_nome).public_key(self.chiave.public_key()).serial_number(2)
            .not_valid_before(inizio).not_valid_after(fine)
        )  # fmt: skip
        if qualificato:
            costruttore = costruttore.add_extension(
                x509.UnrecognizedExtension(x509.ObjectIdentifier("1.3.6.1.5.5.7.1.3"),
                                           QC_CONFORME), critical=False)  # fmt: skip
        self.cert = costruttore.sign(self.ca_chiave, hashes.SHA256())
        self._scaduto = scaduto

    def _signer(self):
        der = [ax509.Certificate.load(c.public_bytes(serialization.Encoding.DER))
               for c in (self.cert, self.ca)]  # fmt: skip
        chiave = akeys.PrivateKeyInfo.load(self.chiave.private_bytes(
            serialization.Encoding.DER, serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption()))  # fmt: skip
        return signers.SimpleSigner(
            signing_cert=der[0],
            signing_key=chiave,
            cert_registry=SimpleCertificateStore.from_certs(der[1:]),
        )

    def pades(self, pdf, campo="Firma"):
        scrittore = IncrementalPdfFileWriter(io.BytesIO(pdf), strict=False)
        firmato = signers.sign_pdf(scrittore, signers.PdfSignatureMetadata(field_name=campo),
                                   signer=self._signer())  # fmt: skip
        return firmato.getvalue()

    def cades(self, dati):
        firma = asyncio.run(self._signer().async_sign_general_data(dati, "sha256", detached=False))
        return firma.dump()


@pytest.fixture(autouse=True)
def ambiente(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    settings.CHIAVE_CIFRATURA = nuova_chiave()
    settings.MAILERS = {"default": {"BACKEND": "django.core.mail.backends.locmem.EmailBackend"}}
    Organizzazione.objects.update_or_create(
        pk=1, defaults={"denominazione": "ANCR Sezione di Prova", "comune": "Avigliano"}
    )


@pytest.fixture
def utente(crea_utente):
    return crea_utente("segretario", ruoli=["Segretario"])


class TestVerifica:
    def test_pdf_firmato_valido_e_qualificato(self):
        pdf = Firmatario(qualificato=True).pades(_pdf())
        esito = firme_digitali.verifica(pdf, "lettera.pdf")
        assert esito["esito"] == "valida" and esito["formato"] == "PAdES"
        f = esito["firme"][0]
        assert (f["firmatario"], f["codice_fiscale"]) == ("Mario Rossi", "RSSMRA80A01H501U")
        assert f["qualificata"] and not f["cie"] and not f["autoemesso"]

    def test_pdf_alterato(self):
        pdf = bytearray(Firmatario().pades(_pdf()))
        i = pdf.index(b"/Producer")  # dentro la parte firmata
        pdf[i + 1 : i + 2] = b"Q"
        esito = firme_digitali.verifica(bytes(pdf), "lettera.pdf")
        assert esito["esito"] == "non_valida"
        assert not esito["firme"][0]["integra"] and "modificato" in esito["messaggio"]

    def test_pdf_non_firmato(self):
        assert firme_digitali.verifica(_pdf(), "lettera.pdf") is None

    def test_p7m_annidato_base64_ed_estrazione(self):
        pdf = _pdf()
        interna = Firmatario("Anna Bianchi", "BNCNNA70A41H501X").cades(pdf)
        esterna = Firmatario(qualificato=True).cades(interna)
        for dati in (esterna, base64.b64encode(esterna)):
            esito = firme_digitali.verifica(dati, "lettera.pdf.p7m.p7m")
            assert esito["esito"] == "valida" and esito["formato"] == "CAdES"
            assert [f["firmatario"] for f in esito["firme"]] == ["Mario Rossi", "Anna Bianchi"]
            assert esito["contenuto"]["nome"] == "lettera.pdf"
            assert firme_digitali.estrai_contenuto(dati) == pdf

    def test_p7m_alterato_e_illeggibile(self):
        dati = bytearray(Firmatario().cades(_pdf()))
        i = dati.index(b"Lettera di prova"[:3]) if b"Let" in dati else len(dati) // 2
        dati[i] ^= 0x01
        esito = firme_digitali.verifica(bytes(dati), "x.pdf.p7m")
        assert esito["esito"] in ("non_valida", "illeggibile")
        esito = firme_digitali.verifica(b"non sono una busta", "x.pdf.p7m")
        assert esito["esito"] == "illeggibile"

    def test_certificato_scaduto_alla_firma(self):
        esito = firme_digitali.verifica(Firmatario(scaduto=True).cades(b"testo"), "a.txt.p7m")
        assert esito["esito"] == "non_valida"
        assert esito["firme"][0]["integra"] and not esito["firme"][0]["certificato_valido"]

    def test_cie_riconosciuta(self):
        cie = Firmatario(emittente="CA del Ministero dell'Interno per la CIE",
                         organizzazione_ca="Ministero dell'Interno")  # fmt: skip
        esito = firme_digitali.verifica(cie.pades(_pdf()), "lettera.pdf")
        assert esito["firme"][0]["cie"]


class TestProtocollo:
    def _protocollo(self, utente):
        rossi = Soggetto.objects.create(nome="Vito", cognome="Masiello", email="v@example.org")
        return servizi.registra_protocollo(
            {"direzione": "uscita", "mezzo": "email", "oggetto": "Lettera"},
            [servizi.corrispondente_da_soggetto(rossi, "destinatario")], utente,
        )  # fmt: skip

    def test_verifica_al_caricamento_e_contenuto_p7m(self, utente, client):
        p = self._protocollo(utente)
        pdf = _pdf()
        busta = Firmatario().cades(pdf)
        a = servizi.aggiungi_allegato(p, SimpleUploadedFile("nota.pdf.p7m", busta), utente)
        semplice = servizi.aggiungi_allegato(p, SimpleUploadedFile("b.pdf", pdf), utente)
        assert a.firma_valida and a.e_p7m and semplice.firma is None
        assert servizi.contenuto_p7m(a) == ("nota.pdf", pdf)
        client.force_login(utente)
        r = client.get(reverse("protocollo:contenuto_p7m", args=[a.pk]))
        assert b"".join(r.streaming_content) == pdf and "nota.pdf" in r["Content-Disposition"]
        pagina = client.get(p.get_absolute_url()).content.decode()
        assert "firmato digitalmente" in pagina and "Mario Rossi" in pagina
        client.post(reverse("protocollo:verifica_firma", args=[semplice.pk]))
        semplice.refresh_from_db()
        assert semplice.firma is None

    def test_percorso_da_firmare(self, utente, client):
        modello = ModelloStampa.objects.create(
            nome="Lettera da firmare", tipo=ModelloStampa.Tipo.LETTERA, titolo="Procedura",
            corpo="Testo della lettera.", firma_ruolo="Il Presidente", firma_nome="Mario Rossi",
        )  # fmt: skip
        destinatario = Soggetto.objects.create(nome="Vito", cognome="Masiello",
                                               email="v@example.org")  # fmt: skip
        bozza, p = documenti.stampa(modello, [destinatario], utente, protocolla=True,
                                    mezzo="email", firma_digitale=True)  # fmt: skip
        from pypdf import PdfReader

        testo = PdfReader(io.BytesIO(bozza)).pages[0].extract_text()
        assert "firmato digitalmente" in testo and not p.allegati.exists()
        doc = DocumentoDaFirmare.objects.get(protocollo=p)
        assert doc.in_attesa and doc.firmatario == "Mario Rossi"
        with doc.file.open("rb") as f:
            assert f.read() == bozza
        destinatari = [(None, "Masiello", "v@example.org")]
        with pytest.raises(OperazioneNonValida, match="attesa della firma"):
            spedizioni.prepara_spedizione(p, utente, servizio=None, destinatari=destinatari,
                                          testo="Si trasmette.", allegati=[])  # fmt: skip
        with pytest.raises(OperazioneNonValida, match="firma digitale"):
            servizi.carica_firmato(p, SimpleUploadedFile("l.pdf", bozza), utente)
        rossi = Firmatario(qualificato=True)
        altro = rossi.pades(_pdf("Un altro testo"))
        with pytest.raises(OperazioneNonValida, match="non corrisponde"):
            servizi.carica_firmato(p, SimpleUploadedFile("l.pdf", altro), utente)
        client.force_login(utente)
        assert "In attesa della firma" in client.get(p.get_absolute_url()).content.decode()
        r = client.get(reverse("protocollo:da_firmare", args=[p.pk]))
        assert b"".join(r.streaming_content) == bozza
        firmato = rossi.pades(bozza)
        client.post(reverse("protocollo:carica_firmato", args=[p.pk]),
                    {"firmato": SimpleUploadedFile("lettera.pdf", firmato)})  # fmt: skip
        doc.refresh_from_db()
        a = p.allegati.get()
        assert not doc.in_attesa and doc.firmato == a and a.principale and a.firma_valida
        s = spedizioni.prepara_spedizione(p, utente, servizio=None, destinatari=destinatari,
                                          testo="Si trasmette.", allegati=[a])  # fmt: skip
        assert s.pk

    def test_firma_autografa_e_documento_corretto(self, utente):
        p = self._protocollo(utente)
        servizi.prepara_da_firmare(p, _pdf(), "lettera.pdf", utente, firmatario="Presidente")
        with pytest.raises(OperazioneNonValida, match="già un documento"):
            servizi.prepara_da_firmare(p, _pdf(), "lettera.pdf", utente)
        scansione = SimpleUploadedFile("scansione.pdf", _pdf("firmata a mano"))
        a = servizi.carica_firmato(p, scansione, utente, autografa=True)
        assert a.principale and a.firma is None
        q = self._protocollo(utente)
        servizi.prepara_da_firmare(q, _pdf(), "lettera.pdf", utente)
        corretto = Firmatario().cades(_pdf("corretta prima della firma"))
        a = servizi.carica_firmato(q, SimpleUploadedFile("l.pdf.p7m", corretto), utente,
                                   diverso=True)  # fmt: skip
        assert a.firma_valida


class TestSigillo:
    def test_sigillo_sui_pdf_solo_se_attivo(self):
        assert b"/ByteRange" not in genera_pdf("protocollo/pdf/timbro.html",
                                               {"righe": ["x"], "larghezza": 595, "altezza": 842},
                                               sigilla=True)  # fmt: skip
        Organizzazione.objects.filter(pk=1).update(sigilla_pdf=True)
        sigillato = genera_pdf("protocollo/pdf/timbro.html",
                               {"righe": ["x"], "larghezza": 595, "altezza": 842},
                               sigilla=True)  # fmt: skip
        esito = firme_digitali.verifica(sigillato, "x.pdf")
        f = esito["firme"][0]
        assert esito["esito"] == "valida" and f["autoemesso"]
        assert f["firmatario"] == "ANCR Sezione di Prova"
        # la firma del presidente sopra il sigillo non lo invalida
        doppio = Firmatario().pades(sigillato, campo="Presidente")
        esito = firme_digitali.verifica(doppio, "x.pdf")
        assert esito["esito"] == "valida" and len(esito["firme"]) == 2

    def test_stampa_sigillata_ma_non_la_bozza(self, utente):
        Organizzazione.objects.filter(pk=1).update(sigilla_pdf=True)
        modello = ModelloStampa.objects.create(nome="Attestato sigillato", tipo=ModelloStampa.Tipo.DOCUMENTO,
                                               titolo="Attestato", corpo="Testo.")  # fmt: skip
        pdf, _ = documenti.stampa(modello, [], utente)
        assert firme_digitali.verifica(pdf, "a.pdf")["esito"] == "valida"
        bozza, _ = documenti.stampa(modello, [], utente, firma_digitale=True)
        assert firme_digitali.verifica(bozza, "a.pdf") is None

    def test_copia_con_timbro_senza_firme(self, utente):
        p = TestProtocollo()._protocollo(utente)
        firmato = Firmatario().pades(_pdf())
        a = servizi.aggiungi_allegato(p, SimpleUploadedFile("l.pdf", firmato), utente)
        copia = segnatura.copia_con_timbro(a)
        assert not list(PdfFileReader(io.BytesIO(copia), strict=False).embedded_signatures)
        with a.file.open("rb") as f:
            assert f.read() == firmato

    def test_interruttore(self, client_ruolo):
        admin = client_ruolo("Amministratore di sistema")
        admin.post(reverse("protocollo:sigillo"), {"azione": "sigilla_pdf", "attivo": "1"})
        assert Organizzazione.corrente().sigilla_pdf
        admin.post(reverse("protocollo:sigillo"), {"azione": "sigilla_pdf", "attivo": "0"})
        assert not Organizzazione.corrente().sigilla_pdf
