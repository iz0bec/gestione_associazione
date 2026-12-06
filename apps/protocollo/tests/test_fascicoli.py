# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Test dei fascicoli del protocollo: numerazione per voce e anno, inserimento,
# *              chiusura e riapertura, riservati, registrazione nel fascicolo, indice e ZIP.
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

import io
import zipfile

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from django.utils import timezone

from apps.core.models import EventoAudit
from apps.protocollo import fascicoli, servizi
from apps.protocollo.models import Classificazione, Fascicolo
from apps.protocollo.servizi import OperazioneNonValida

pytestmark = pytest.mark.django_db
ANNO = timezone.localdate().year


@pytest.fixture(autouse=True)
def cartella_media(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path


@pytest.fixture
def addetto(crea_utente):
    return crea_utente("addetto", ruoli=["Addetto protocollo"])


@pytest.fixture
def segretario(crea_utente):
    return crea_utente("segretario", ruoli=["Segretario"])


@pytest.fixture
def voce():
    return Classificazione.objects.create(codice="01.02", descrizione="Sezioni")


@pytest.fixture
def altra_voce():
    return Classificazione.objects.create(codice="03.01", descrizione="Sede")


def _registra(utente, oggetto="Dimissioni", direzione="entrata", **extra):
    ruolo = "mittente" if direzione == "entrata" else "destinatario"
    return servizi.registra_protocollo(
        {"direzione": direzione, "mezzo": "email", "oggetto": oggetto, **extra},
        [{"ruolo": ruolo, "descrizione": "Sezione di Pisticci", "indirizzo": "s@example.org"}],
        utente,
    )


def _apri(utente, voce, oggetto="Crisi della sezione", **extra):
    return fascicoli.apri_fascicolo({"classificazione": voce, "oggetto": oggetto, **extra}, utente)


class TestNumerazione:
    def test_numero_per_voce_e_anno(self, addetto, voce, altra_voce):
        f1 = _apri(addetto, voce)
        f2 = _apri(addetto, voce, "Seconda pratica")
        g1 = _apri(addetto, altra_voce, "Sede")
        assert (f1.numero, f2.numero, g1.numero) == (1, 2, 1)
        assert f1.segnatura == f"01.02/{ANNO}/1"
        assert g1.segnatura == f"03.01/{ANNO}/1"
        assert EventoAudit.objects.filter(azione="creazione", oggetto_id=str(f1.pk)).exists()

    def test_voce_obbligatoria_e_attiva(self, addetto, voce):
        with pytest.raises(OperazioneNonValida):
            fascicoli.apri_fascicolo({"oggetto": "Senza voce"}, addetto)
        voce.attiva = False
        voce.save()
        with pytest.raises(OperazioneNonValida):
            _apri(addetto, voce)
        assert not Fascicolo.objects.exists()


class TestDocumenti:
    def test_inserisci_classifica_e_non_duplica(self, addetto, voce, altra_voce):
        f = _apri(addetto, voce)
        p = _registra(addetto)
        q = _registra(addetto, "Già classificato", classificazione=altra_voce)
        fascicoli.inserisci(f, p, addetto)
        fascicoli.inserisci(f, q, addetto)
        p.refresh_from_db()
        q.refresh_from_db()
        assert p.classificazione == voce  # prende la voce del fascicolo
        assert q.classificazione == altra_voce  # la sua resta
        with pytest.raises(OperazioneNonValida, match="già nel fascicolo"):
            fascicoli.inserisci(f, p, addetto)
        assert list(fascicoli.documenti(f, addetto)) == [p, q]

    def test_un_protocollo_in_piu_fascicoli(self, addetto, voce, altra_voce):
        p = _registra(addetto)
        a, b = _apri(addetto, voce), _apri(addetto, altra_voce, "Sede")
        fascicoli.inserisci(a, p, addetto)
        fascicoli.inserisci(b, p, addetto)
        assert set(p.fascicoli.all()) == {a, b}

    def test_registrazione_nel_fascicolo(self, addetto, voce):
        f = _apri(addetto, voce)
        p = servizi.registra_protocollo(
            {"direzione": "uscita", "mezzo": "email", "oggetto": "Lettera"},
            [{"ruolo": "destinatario", "descrizione": "Masiello", "indirizzo": "m@example.org"}],
            addetto,
            fascicolo=f,
        )
        assert f in p.fascicoli.all()

    def test_annullato_non_si_inserisce(self, addetto, segretario, voce):
        f = _apri(addetto, voce)
        p = _registra(addetto)
        servizi.annulla_protocollo(p, segretario, "Registrato due volte")
        p.refresh_from_db()
        with pytest.raises(OperazioneNonValida, match="annullato"):
            fascicoli.inserisci(f, p, addetto)

    def test_togli(self, addetto, voce):
        f = _apri(addetto, voce)
        p = _registra(addetto)
        fascicoli.inserisci(f, p, addetto)
        fascicoli.togli(f, p, addetto)
        assert not f.protocolli.exists()
        with pytest.raises(OperazioneNonValida):
            fascicoli.togli(f, p, addetto)


class TestChiusura:
    def test_chiuso_immutabile_e_riapertura_con_motivo(self, addetto, segretario, voce):
        f = _apri(addetto, voce)
        p = _registra(addetto)
        fascicoli.inserisci(f, p, addetto)
        fascicoli.chiudi(f, segretario)
        f.refresh_from_db()
        assert not f.aperto and f.chiuso_da == segretario
        with pytest.raises(OperazioneNonValida, match="chiuso"):
            fascicoli.inserisci(f, _registra(addetto, "Altro"), addetto)
        with pytest.raises(OperazioneNonValida, match="chiuso"):
            fascicoli.togli(f, p, addetto)
        with pytest.raises(OperazioneNonValida, match="motivo"):
            fascicoli.riapri(f, segretario, "")
        fascicoli.riapri(f, segretario, "Arrivata la risposta del Comune")
        f.refresh_from_db()
        assert f.aperto
        evento = EventoAudit.objects.filter(oggetto_id=str(f.pk), dettagli__has_key="motivo").get()
        assert evento.dettagli["motivo"] == "Arrivata la risposta del Comune"


class TestRiservati:
    def test_fascicolo_e_documenti_riservati(self, addetto, segretario, voce, client):
        f = _apri(segretario, voce, "Pratica riservata", riservato=True)
        pubblico = _apri(segretario, voce, "Pratica normale")
        p = _registra(segretario)
        r = _registra(segretario, "Documento riservato", riservato=True)
        for x in (p, r):
            fascicoli.inserisci(pubblico, x, segretario)
        assert list(Fascicolo.objects.visibili_a(addetto)) == [pubblico]
        assert list(fascicoli.documenti(pubblico, addetto)) == [p]
        assert fascicoli.nascosti(pubblico, addetto) == 1
        client.force_login(addetto)
        assert client.get(reverse("protocollo:fascicolo", args=[f.pk])).status_code == 404
        risposta = client.get(reverse("protocollo:fascicolo", args=[pubblico.pk]))
        assert risposta.status_code == 200
        assert "Documento riservato" not in risposta.content.decode()
        assert "1 documento riservato" in risposta.content.decode()


class TestViste:
    def test_apertura_dal_protocollo_e_scheda(self, addetto, voce, client):
        p = _registra(addetto, "Rilascio immobile", classificazione=voce)
        client.force_login(addetto)
        url = reverse("protocollo:fascicolo_nuovo") + f"?protocollo={p.pk}"
        assert "Rilascio immobile" in client.get(url).content.decode()
        risposta = client.post(
            url,
            {
                "classificazione": voce.pk,
                "oggetto": "Sede di Gradinata IV Novembre",
                "responsabile": addetto.pk,
            },  # fmt: skip
        )
        f = Fascicolo.objects.get()
        assert risposta.url == f.get_absolute_url()
        assert list(f.protocolli.all()) == [p]
        scheda = client.get(reverse("protocollo:dettaglio", args=[p.pk])).content.decode()
        assert f.segnatura in scheda
        elenco = client.get(reverse("protocollo:fascicoli"), {"q": f.segnatura})
        assert "Sede di Gradinata" in elenco.content.decode()
        filtrato = client.get(reverse("protocollo:elenco"), {"fascicolo": f.pk})
        assert "Rilascio immobile" in filtrato.content.decode()

    def test_inserisci_dalla_scheda_e_nuovo_nel_fascicolo(self, addetto, voce, client):
        f = _apri(addetto, voce)
        p = _registra(addetto)
        client.force_login(addetto)
        client.post(reverse("protocollo:inserisci_fascicolo", args=[p.pk]), {"fascicolo": f.pk})
        assert f in p.fascicoli.all()
        modulo = client.get(reverse("protocollo:nuovo"), {"direzione": "uscita", "fascicolo": f.pk})
        assert modulo.context["form"].initial["fascicolo"] == f
        # la risposta propone lo stesso fascicolo
        risposta = client.get(reverse("protocollo:nuovo"), {"risposta": p.pk})
        assert risposta.context["form"].initial["fascicolo"] == f

    def test_chiudere_spetta_al_segretario(self, addetto, segretario, voce, client):
        f = _apri(addetto, voce)
        client.force_login(addetto)
        assert client.post(reverse("protocollo:fascicolo_chiudi", args=[f.pk])).status_code == 403
        client.force_login(segretario)
        client.post(reverse("protocollo:fascicolo_chiudi", args=[f.pk]))
        f.refresh_from_db()
        assert not f.aperto
        assert client.get(reverse("protocollo:fascicolo_modifica", args=[f.pk])).status_code == 404

    def test_indice_pdf_e_zip(self, addetto, voce, client):
        f = _apri(addetto, voce)
        p = servizi.registra_protocollo(
            {"direzione": "entrata", "mezzo": "email", "oggetto": "Verbale del 3 dicembre"},
            [{"ruolo": "mittente", "descrizione": "Sezione", "indirizzo": "s@example.org"}],
            addetto,
            allegati=[SimpleUploadedFile("verbale.pdf", b"%PDF-1.4 prova")],
            fascicolo=f,
        )
        client.force_login(addetto)
        pdf = client.get(reverse("protocollo:fascicolo_indice", args=[f.pk]))
        assert pdf["Content-Type"] == "application/pdf" and pdf.content.startswith(b"%PDF")
        risposta = client.get(reverse("protocollo:fascicolo_zip", args=[f.pk]))
        assert risposta["Content-Security-Policy"] == "default-src 'none'; sandbox"
        z = zipfile.ZipFile(io.BytesIO(b"".join(risposta.streaming_content)))
        nomi = z.namelist()
        assert "00_indice.pdf" in nomi
        assert f"{p.segnatura} - Verbale del 3 dicembre/verbale.pdf" in nomi
        assert EventoAudit.objects.filter(oggetto_id=str(f.pk), azione="esportazione").count() == 2
