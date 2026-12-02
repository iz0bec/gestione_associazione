# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Test delle presenze agli eventi esterni: badge predefinito (anno e numero della
# *              tessera), QR delle presenze in PDF e JPG, presenza dall'area personale, codice letto
# *              al banco, invito protocollato, ore di viaggio, promemoria dei servizi da chiudere,
# *              tessera digitale con foto e identità visiva
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.core import mail
from django.urls import reverse
from django.utils import timezone

from apps.anagrafica.models import Soggetto
from apps.area.tests.test_area import _entra
from apps.core import registri
from apps.core.models import Organizzazione
from apps.presenze import servizi
from apps.presenze.models import Impostazioni, Presenza, Timbratura
from apps.soci import servizi as soci
from apps.soci.models import Sezione, TipologiaSocio
from apps.volontariato import promemoria
from apps.volontariato.models import Servizio

pytestmark = pytest.mark.django_db
ANNO = date.today().year


@pytest.fixture(autouse=True)
def ambiente(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    settings.URL_PUBBLICO = "https://gestione.example.it"
    settings.MAILERS = {"default": {"BACKEND": "django.core.mail.backends.locmem.EmailBackend"}}
    Organizzazione.objects.update_or_create(pk=1, defaults={
        "denominazione": "ANCR Avigliano", "invio_email": True, "area_soci": True})  # fmt: skip


@pytest.fixture
def segr(crea_utente):
    return crea_utente("segretario", ruoli=["Segretario"])


@pytest.fixture
def socio(segr):
    tipo = TipologiaSocio.objects.get(nome="Ordinario")
    s = soci.ammetti_socio(Soggetto.objects.create(cognome="Rossi", nome="Mario",
                                                   email="mario@example.org"), tipo, segr)  # fmt: skip
    t = soci.rilascia_tessera(s, ANNO, segr, importo=Decimal("20"))
    soci.registra_pagamento(t, segr, pagata_il=date.today(), metodo="contanti")
    return s


def _con_carta(socio_, segr, numero="000502"):
    sez = socio_.sezione or Sezione.predefinita()
    soci.carica_lotto(segr, anno=ANNO, numero_da=500, numero_a=505, cifre=6, sezione=sez)
    t = socio_.tessere.get(anno=ANNO)
    return soci.attribuisci_carta(t, segr, numero)


def _servizio(segr, titolo="Commemorazione al Comune", **extra):
    inizio = timezone.now().replace(microsecond=0) - timedelta(minutes=30)
    return Servizio.objects.create(titolo=titolo, inizio=inizio,
                                   fine=inizio + timedelta(hours=3), sezione=Sezione.predefinita(),
                                   creato_da=segr, **extra)  # fmt: skip


def test_badge_predefinito_anno_e_numero_tessera(socio, segr):
    t = _con_carta(socio, segr)
    assert servizi.badge_predefinito(socio) == f"{ANNO}-000502"
    for codice in (f"{ANNO}-000502", f"{ANNO}*000502", f" {ANNO}/000502 "):
        assert servizi.soggetto_da_codice(codice) == socio.soggetto
    assert servizi.soggetto_da_codice(f"{ANNO - 1}-000502") is None  # stesso numero, altro anno
    Impostazioni.objects.update_or_create(pk=1, defaults={"tessera_come_badge": False})
    assert servizi.soggetto_da_codice(f"{ANNO}-000502") == socio.soggetto  # vale comunque
    socio.stato = socio.Stato.SOSPESO
    socio.save(update_fields=["stato"])
    assert servizi.soggetto_da_codice(f"{ANNO}-000502") is None  # solo i soci attivi
    assert t.carta.codice == "000502"


def test_qr_delle_presenze_dal_socio_e_dall_area(client, socio, segr):
    t = _con_carta(socio, segr)
    client.force_login(segr)
    pdf = client.get(reverse("soci:badge_presenze", args=[t.pk, "pdf"]))
    assert pdf["Content-Type"] == "application/pdf" and pdf.content.startswith(b"%PDF")
    jpg = client.get(reverse("soci:badge_presenze", args=[t.pk, "jpg"]))
    assert jpg["Content-Type"] == "image/jpeg" and jpg.content[:3] == b"\xff\xd8\xff"
    assert client.get(reverse("soci:badge_presenze", args=[t.pk, "gif"])).status_code == 404
    client.logout()
    client.get(_entra(client))
    pagina = client.get(reverse("area:area")).content.decode()
    assert reverse("area:badge", args=[t.pk, "jpg"]) in pagina
    assert client.get(reverse("area:badge", args=[t.pk, "pdf"])).content.startswith(b"%PDF")


def test_presenza_dall_area_personale(client, socio, segr):
    from apps.volontariato import servizi as vol

    s = _servizio(segr)
    altro = _servizio(segr, titolo="Altro servizio")
    vol.iscrivi_a_servizio(s, socio.soggetto, utente=segr)
    client.get(_entra(client))
    pagina = client.get(reverse("area:area")).content.decode()
    assert "Sono arrivato" in pagina and "Commemorazione al Comune" in pagina
    client.post(reverse("area:presenza", args=[s.pk]), {"verso": "entrata"})
    p = Presenza.objects.get(soggetto=socio.soggetto)
    assert p.servizio == s and p.timbratura_entrata.origine == Timbratura.Origine.AREA
    assert "Vado via" in client.get(reverse("area:area")).content.decode()
    prima = timezone.now() - timedelta(minutes=20)  # l'uscita non è una lettura ripetuta
    Timbratura.objects.update(momento=prima)
    Presenza.objects.update(entrata=prima)
    client.post(reverse("area:presenza", args=[s.pk]), {"verso": "uscita"})
    p.refresh_from_db()
    assert p.stato == Presenza.Stato.CHIUSA
    r = client.post(reverse("area:presenza", args=[altro.pk]), {"verso": "entrata"}, follow=True)
    assert "non sei iscritto" in r.content.decode()
    Impostazioni.objects.update_or_create(pk=1, defaults={"presenza_da_area": False})
    assert "Sono arrivato" not in client.get(reverse("area:area")).content.decode()


def test_codice_letto_al_banco(client, socio, segr):
    _con_carta(socio, segr)
    client.force_login(segr)
    adesso = timezone.localtime().strftime("%Y-%m-%dT%H:%M")
    r = client.post(reverse("presenze:oggi"), {"codice": f"{ANNO}-000502", "momento": adesso})
    assert r.status_code == 302
    assert Presenza.objects.get().soggetto == socio.soggetto
    r = client.post(reverse("presenze:oggi"), {"codice": "NESSUNO", "momento": adesso})
    assert "Codice non riconosciuto" in r.content.decode()


def test_invito_protocollato_e_ore_di_viaggio(client, segr):
    from apps.protocollo import servizi as protocollo
    from apps.volontariato import servizi as vol

    comune = Soggetto.objects.create(denominazione="Comune di Avigliano", tipo=Soggetto.Tipo.ENTE)
    prot = protocollo.registra_protocollo(
        {"direzione": "entrata", "oggetto": "Invito alla commemorazione"},
        [protocollo.corrispondente_da_soggetto(comune, "mittente")], segr,
    )  # fmt: skip
    s = _servizio(segr, protocollo_invito=prot, ore_viaggio=Decimal("1.5"))
    mario = Soggetto.objects.create(cognome="Verdi", nome="Ugo")
    vol.iscrivi_a_servizio(s, mario, utente=segr)
    client.force_login(segr)
    pagina = client.get(reverse("volontariato:servizio", args=[s.pk])).content.decode()
    assert prot.segnatura in pagina and 'value="4.50"' in pagina  # 3 ore + 1,5 di viaggio
    oggi = date.today()
    r = registri.definizione("volontariato.servizi").costruisci(
        {"dal": oggi, "al": oggi, "stato": "tutti"}, segr
    )
    assert f"su invito prot. {prot.segnatura}" in r.gruppi[0].intestazione
    assert "viaggio 1.5 h" in r.gruppi[0].intestazione


def test_promemoria_dei_servizi_da_chiudere(segr):
    s = _servizio(segr)
    Servizio.objects.filter(pk=s.pk).update(inizio=s.inizio - timedelta(days=3),
                                            fine=s.fine - timedelta(days=3))  # fmt: skip
    assert promemoria.invia() >= 1
    assert "Commemorazione al Comune" in mail.outbox[-1].body
    n = len(mail.outbox)
    assert promemoria.invia() == 0 and len(mail.outbox) == n


def test_tessera_digitale_con_foto(client, socio, segr):
    import io

    from django.core.files.base import ContentFile
    from PIL import Image

    t = _con_carta(socio, segr)
    buf = io.BytesIO()
    Image.new("RGB", (60, 80), "gray").save(buf, "JPEG")
    socio.soggetto.foto.save("foto.jpg", ContentFile(buf.getvalue()))
    client.force_login(segr)

    def testo():
        from pypdf import PdfReader

        r = client.get(reverse("soci:tessera_digitale", args=[t.pk]))
        assert r.content.startswith(b"%PDF")
        return " ".join(p.extract_text() for p in PdfReader(io.BytesIO(r.content)).pages)

    assert "fa fede la tessera ufficiale" in testo()
    Organizzazione.objects.filter(pk=1).update(tessere_proprie=True)
    assert "fa fede" not in testo() and "Tessera digitale" in testo()


def test_qr_sempre_normale_mai_micro():
    """Con un testo corto segno farebbe un Micro QR, che webcam e telefoni non leggono."""
    import re

    from apps.patrimonio.servizi import qr_svg

    lato = int(re.search(r'width="(\d+)"', qr_svg("2027-000141", scala=1)).group(1))
    assert lato >= 21 + 2 * 2  # QR versione 1 (21 moduli) con il margine; il Micro QR ne ha 11-17


def test_stampa_dei_badge_in_blocco(client, socio, segr):
    from apps.presenze.stampa_badge import FOGLI

    _con_carta(socio, segr)
    f = FOGLI["a4_10"]
    assert f.posizione(0) == (15.0, 13.5) and f.posizione(1) == (110.0, 13.5)
    assert f.posizione(0, retro=True) == (110.0, 13.5)  # retro: colonne ribaltate per il duplex
    assert f.posizione(0, sposta=(1.5, -1)) == (16.5, 12.5)
    client.force_login(segr)
    url = reverse("presenze:stampa_badge")
    assert "Fogli pretagliati" in client.get(url).content.decode()
    for modo in ("fogli_fronte", "fogli_fronte_retro", "tipografia"):
        r = client.get(url, {"anno": ANNO, "modo": modo, "sposta_x": "0", "sposta_y": "0"})
        assert r["Content-Type"] == "application/pdf" and r.content.startswith(b"%PDF"), modo
    vuoto = client.get(url, {"anno": ANNO - 5, "modo": "fogli_fronte"})
    assert "Nessun socio attivo" in vuoto.content.decode()


def test_badge_con_la_foto(socio, segr):
    """La foto della scheda anagrafica va anche sui badge stampati, come sulla tessera digitale."""
    import io

    from django.core.files.base import ContentFile
    from PIL import Image
    from pypdf import PdfReader

    from apps.presenze import qr, stampa_badge

    t = _con_carta(socio, segr)
    senza, _ = stampa_badge.pdf(segr, anno=ANNO, modo="fogli_fronte")
    buf = io.BytesIO()
    Image.new("RGB", (60, 80), "gray").save(buf, "JPEG")
    socio.soggetto.foto.save("foto.jpg", ContentFile(buf.getvalue()))
    con, _ = stampa_badge.pdf(segr, anno=ANNO, modo="fogli_fronte")

    def immagini(pdf):
        return sum(len(p.images) for p in PdfReader(io.BytesIO(pdf)).pages)

    assert immagini(con) == immagini(senza) + 1
    from apps.soci.models import Tessera

    t = Tessera.objects.select_related("socio__soggetto", "carta").get(pk=t.pk)  # con la foto
    assert immagini(qr.pdf(t, segr)) >= 1
    assert Image.open(io.BytesIO(qr.jpg(t, segr))).height > 1300  # spazio per la foto
