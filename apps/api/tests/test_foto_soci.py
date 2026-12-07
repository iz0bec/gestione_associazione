# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Test delle foto dei soci fra installazioni collegate: impronta nell'elenco,
# *              endpoint cifrato per impronta, deposito controllato, verifica con le due foto
# *              affiancate, applicazione senza ricalcolare l'impronta, spinta delle sole nuove.
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

import base64
import hashlib
import io

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from PIL import Image

from apps.anagrafica.servizi import imposta_foto
from apps.api.models import VerificaSoci
from apps.collegamenti import foto
from apps.collegamenti import soci as verifica_soci
from apps.soci import allineamento

from .test_verifica_soci import (
    CF_BIANCHI,
    CF_ROSSI,
    _ambiente,  # noqa: F401 - fixture automatica
    _controparte,
    _remota,
    _socio,
)

pytestmark = pytest.mark.django_db


def _jpeg(colore=(200, 30, 30)):
    buf = io.BytesIO()
    Image.new("RGB", (80, 100), colore).save(buf, "JPEG")
    return buf.getvalue()


def _con_foto(socio, colore=(10, 120, 200)):
    p = socio.soggetto
    imposta_foto(p, SimpleUploadedFile("f.jpg", _jpeg(colore), content_type="image/jpeg"))
    p.save()
    return p.foto_impronta


@pytest.fixture
def amministratore(crea_utente):
    return crea_utente("admin", ruoli=["Amministratore di sistema"])


@pytest.fixture
def avigliano():
    from apps.soci.models import Sezione

    return Sezione.objects.create(codice="002", nome="Avigliano")


def test_impronta_nell_elenco_e_foto_per_impronta(client, amministratore, avigliano):
    from apps.soci.models import Sezione

    mio = _socio(amministratore, avigliano, "Rossi", "Mario", CF_ROSSI)
    impronta = _con_foto(mio)
    with mio.soggetto.foto.open("rb") as f:
        assert hashlib.sha256(f.read()).hexdigest() == impronta
    altro = _socio(amministratore, Sezione.objects.create(codice="003", nome="Potenza"), "Bianchi",
                   "Laura", CF_BIANCHI)  # fmt: skip
    estranea = _con_foto(altro, (0, 200, 0))
    ctp, _ = _controparte("sezione", avigliano)
    dati = ctp.decifra(ctp.chiama(client, "GET", "/api/v1/soci"))
    assert dati["soci"][0]["foto"] == impronta
    r = ctp.chiama(client, "GET", f"/api/v1/soci/foto?impronte={impronta},{estranea}")
    ricevute = ctp.decifra(r)["foto"]
    assert set(ricevute) == {impronta}  # mai le foto dei soci di un'altra sezione
    assert hashlib.sha256(base64.b64decode(ricevute[impronta])).hexdigest() == impronta


def test_deposito_accetta_solo_jpeg_integri():
    dati = _jpeg()
    impronta = hashlib.sha256(dati).hexdigest()
    assert not foto.deposita("0" * 64, dati)  # impronta sbagliata
    png = io.BytesIO()
    Image.new("RGB", (10, 10)).save(png, "PNG")
    assert not foto.deposita(hashlib.sha256(png.getvalue()).hexdigest(), png.getvalue())
    assert not foto.deposita("../../etc/passwd", dati)
    assert foto.deposita(impronta, dati) and foto.disponibile(impronta)
    assert foto.ricevi({impronta: base64.b64encode(dati).decode(), "x": "non base64!"}) == 1


def test_verifica_mostra_e_applica_la_foto(client_ruolo, monkeypatch, avigliano, amministratore):
    socio = _socio(amministratore, avigliano, "Rossi", "Mario", CF_ROSSI)
    dati = _jpeg()
    impronta = hashlib.sha256(dati).hexdigest()
    righe = [_remota("Rossi", "Mario", CF_ROSSI, foto=impronta)]
    monkeypatch.setattr(verifica_soci, "scarica", lambda c: righe)
    monkeypatch.setattr(foto, "scarica", lambda c, r: foto.deposita(impronta, dati))
    browser = client_ruolo("Amministratore di sistema", username="amm2")
    _, sezione = _controparte("sezione", avigliano)
    browser.post(reverse("api:verifica_soci_nuova", args=[sezione.pk]))
    v = VerificaSoci.objects.get()
    voce = v.proposta["voci"][0]
    assert voce["stato"] == "differenze" and voce["modifiche"][0][0] == "foto"
    pagina = browser.get(reverse("api:verifica_soci", args=[v.pk])).content.decode()
    url_foto = reverse("api:verifica_soci_foto", args=[v.pk, impronta])
    assert url_foto in pagina
    r = browser.get(url_foto)
    assert r.status_code == 200 and r["Content-Type"] == "image/jpeg"
    assert browser.get(reverse("api:verifica_soci_foto", args=[v.pk, "a" * 64])).status_code == 404
    browser.post(reverse("api:verifica_soci", args=[v.pk]), {"scelti": ["0"]})
    socio.soggetto.refresh_from_db()
    assert socio.soggetto.foto_impronta == impronta  # conservata com'è: niente ping-pong
    seconda = allineamento.confronta(righe, avigliano, da_sezione=True)
    assert seconda["voci"][0]["stato"] == "invariato"


def test_foto_non_arrivata_non_e_una_differenza(amministratore, avigliano):
    _socio(amministratore, avigliano, "Rossi", "Mario", CF_ROSSI)
    righe = [_remota("Rossi", "Mario", CF_ROSSI, foto="b" * 64)]
    assert foto.mancanti(righe) == ["b" * 64]
    proposta = allineamento.confronta(righe, avigliano, da_sezione=True)
    assert proposta["voci"][0]["stato"] == "invariato"


def test_spinta_solo_foto_nuove(amministratore, avigliano):
    socio = _socio(amministratore, avigliano, "Rossi", "Mario", CF_ROSSI)
    impronta = _con_foto(socio)
    _, federazione = _controparte("federazione")
    elenco = allineamento.elenco(avigliano)
    assert set(foto.per_spinta(federazione, elenco)) == {impronta}
    federazione.spinta_foto = [impronta]
    assert foto.per_spinta(federazione, elenco) == {}
