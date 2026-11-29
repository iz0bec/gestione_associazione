# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Test della bacheca avvisi: destinatari per ruolo, bozze e ritiro, scadenza,
# *              letture e contatore, allegati protetti, avviso ai destinatari, permessi.
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

from datetime import date, timedelta
from unittest import mock

import pytest
from django.contrib.auth.models import Group
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from apps.bacheca import servizi
from apps.bacheca.forms import AvvisoForm
from apps.bacheca.models import Avviso

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _media(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path


@pytest.fixture
def presidente(crea_utente):
    return crea_utente("presidente", ruoli=["Presidente"])


def _avviso(utente, pubblica=True, allegati=(), **extra):
    dati = {"titolo": "Assemblea del 15 dicembre", "testo": "Siete **convocati**.",
            "firma": "Il Consiglio direttivo"} | extra  # fmt: skip
    form = AvvisoForm(data=dati)
    assert form.is_valid(), form.errors
    a = servizi.salva(form, utente, allegati=allegati)
    if pubblica:
        with mock.patch("apps.core.avvisi.avvisa"):
            servizi.pubblica(a, utente)
    return a


class TestServizi:
    def test_destinatari_e_bozze(self, presidente, crea_utente):
        consigliere = crea_utente("cons", ruoli=["Consigliere"])
        tesoriere = crea_utente("tes", ruoli=["Tesoriere"])
        per_tutti = _avviso(presidente)
        solo_consiglieri = _avviso(presidente, titolo="Per i consiglieri",
                                   destinatari=[Group.objects.get(name="Consigliere").pk])  # fmt: skip
        bozza = _avviso(presidente, pubblica=False, titolo="Bozza")
        assert set(servizi.visibili(consigliere).in_corso()) == {per_tutti, solo_consiglieri}
        assert set(servizi.visibili(tesoriere).in_corso()) == {per_tutti}
        assert bozza not in servizi.visibili(presidente).in_corso()
        assert servizi.non_letti(consigliere) == 2
        assert servizi.non_letti(presidente) == 2  # anche chi pubblica li trova da leggere
        servizi.segna_letto(per_tutti, consigliere)
        assert servizi.non_letti(consigliere) == 1
        servizi.segna_tutti_letti(consigliere)
        assert servizi.non_letti(consigliere) == 0

    def test_scadenza_e_ritiro(self, presidente, crea_utente):
        cons = crea_utente("cons", ruoli=["Consigliere"])
        scaduto = _avviso(presidente, scade_il=date.today() - timedelta(days=1))
        valido = _avviso(presidente, titolo="Ancora valido")
        assert list(servizi.visibili(cons).in_corso()) == [valido]
        assert scaduto in servizi.visibili(cons).pubblicati()
        servizi.ritira(valido, presidente)
        assert not servizi.visibili(cons).in_corso().exists()
        with pytest.raises(servizi.OperazioneNonValida):
            servizi.ritira(valido, presidente)

    def test_avviso_solo_ai_destinatari(
        self, presidente, crea_utente, django_capture_on_commit_callbacks
    ):
        cons = crea_utente("cons", ruoli=["Consigliere"])
        tes = crea_utente("tes", ruoli=["Tesoriere"])
        a = _avviso(presidente, pubblica=False,
                    destinatari=[Group.objects.get(name="Consigliere").pk])  # fmt: skip
        with (
            mock.patch("apps.core.avvisi.avvisa") as avvisa,
            django_capture_on_commit_callbacks(execute=True),
        ):
            servizi.pubblica(a, presidente)
        tipo, testo = avvisa.call_args.args
        filtro = avvisa.call_args.kwargs["filtro"]
        assert tipo == "bacheca" and a.titolo in testo
        assert filtro(cons) and not filtro(tes) and not filtro(presidente)

    def test_testo_sicuro(self, presidente):
        a = _avviso(presidente, testo="**Importante** <script>alert(1)</script>")
        html = servizi.testo_html(a)
        assert "<strong>Importante</strong>" in html and "<script>" not in html

    def test_allegati(self, presidente):
        f = SimpleUploadedFile("convocazione.pdf", b"%PDF-1.4")
        a = _avviso(presidente, allegati=[f])
        assert a.allegati.get().nome == "convocazione.pdf"
        with pytest.raises(servizi.OperazioneNonValida, match="non ammesso"):
            _avviso(presidente, allegati=[SimpleUploadedFile("virus.exe", b"MZ")])


class TestPagine:
    def test_percorso_completo(self, client, presidente, crea_utente):
        client.force_login(presidente)
        r = client.post(reverse("bacheca:nuovo"), {
            "titolo": "Pranzo sociale", "testo": "Domenica alle 13.", "firma": "Il Presidente",
            "pubblica": "1", "allegati": [SimpleUploadedFile("menu.pdf", b"%PDF-1.4")],
        }, follow=True)  # fmt: skip
        assert "Avviso pubblicato" in r.content.decode()
        a = Avviso.objects.get()
        assert a.stato == "pubblicato" and a.allegati.count() == 1
        cons = crea_utente("cons", ruoli=["Consigliere"])
        client.force_login(cons)
        r = client.get(reverse("core:cruscotto"))
        assert "Pranzo sociale" in r.content.decode()
        r = client.get(reverse("bacheca:bacheca"))
        assert "da leggere" in r.content.decode()
        client.get(a.get_absolute_url())
        r = client.get(reverse("bacheca:allegato", args=[a.allegati.get().pk]))
        assert r.status_code == 200 and "sandbox" in r["Content-Security-Policy"]
        r = client.get(reverse("bacheca:bacheca"))
        assert "da leggere" not in r.content.decode()

    def test_permessi(self, client, presidente, crea_utente):
        bozza = _avviso(presidente, pubblica=False)
        solo_cons = _avviso(presidente, titolo="Riservato ai consiglieri",
                            destinatari=[Group.objects.get(name="Consigliere").pk])  # fmt: skip
        tes = crea_utente("tes", ruoli=["Tesoriere"])
        client.force_login(tes)
        assert client.get(reverse("bacheca:nuovo")).status_code == 403
        assert client.get(bozza.get_absolute_url()).status_code == 404
        assert client.get(solo_cons.get_absolute_url()).status_code == 404
        r = client.post(reverse("bacheca:azione", args=[bozza.pk, "pubblica"]))
        assert r.status_code == 403

    def test_numero_nel_menu_e_cruscotto(self, client, presidente):
        a = _avviso(presidente, in_evidenza=True)
        client.force_login(presidente)
        r = client.get(reverse("core:cruscotto")).content.decode()
        assert 'title="Avvisi non letti">1</span>' in r  # menu
        assert "Bacheca avvisi" in r and "1 da leggere" in r and "nuovo" in r  # cruscotto
        client.get(a.get_absolute_url())
        r = client.get(reverse("core:cruscotto")).content.decode()
        assert 'title="Avvisi non letti"' not in r and a.titolo in r  # resta nel cruscotto, letto

    def test_modifica_toglie_e_sostituisce_allegati(self, client, presidente):
        a = _avviso(presidente, allegati=[SimpleUploadedFile("vecchio.pdf", b"%PDF-1.4 v")])
        vecchio = a.allegati.get()
        client.force_login(presidente)
        r = client.get(reverse("bacheca:modifica", args=[a.pk]))
        assert "Allegati da eliminare" in r.content.decode() and "vecchio.pdf" in r.content.decode()
        r = client.post(reverse("bacheca:modifica", args=[a.pk]), {
            "titolo": a.titolo, "testo": a.testo, "firma": a.firma,
            "togli_allegati": [vecchio.pk],
            "allegati": [SimpleUploadedFile("nuovo.pdf", b"%PDF-1.4 n")],
        })  # fmt: skip
        assert r.status_code == 302
        assert [x.nome for x in a.allegati.all()] == ["nuovo.pdf"]
        assert not vecchio.file.storage.exists(vecchio.file.name)
