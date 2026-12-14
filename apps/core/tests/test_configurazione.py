# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Test della configurazione iniziale guidata e della personalizzazione
# *              dell'interfaccia (colore, menu, logo).
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

import io
from datetime import date
from decimal import Decimal

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from PIL import Image

from apps.core import moduli
from apps.core.models import Organizzazione
from apps.organi.firme import in_carica_al, legale_rappresentante
from apps.soci import servizi as soci
from apps.soci.models import Sezione, TipologiaSocio
from apps.tesoreria.models import Conto, Esercizio

pytestmark = pytest.mark.django_db
ANNO = date.today().year


@pytest.fixture(autouse=True)
def cartella_media(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path


@pytest.fixture
def admin_client(client, crea_utente):
    client.force_login(crea_utente("capo", ruoli=["Amministratore di sistema"]))
    return client


def png(colore=(200, 30, 30, 128), lato=1200):
    buf = io.BytesIO()
    Image.new("RGBA", (lato, lato), colore).save(buf, "PNG")
    return SimpleUploadedFile("logo.png", buf.getvalue(), content_type="image/png")


def passo(nome):
    return reverse("configurazione", args=[nome])


class TestConfigurazione:
    def test_primo_accesso_porta_al_wizard(self, admin_client, client_ruolo):
        Organizzazione.objects.update(configurata=False)
        r = admin_client.get(reverse("core:cruscotto"))
        assert r.status_code == 302 and r.url == passo("ente")
        # chi non può configurare vede il cruscotto
        assert client_ruolo("Consigliere", username="c").get("/").status_code == 200

    def test_percorso_completo(self, admin_client):
        Organizzazione.objects.update(configurata=False)
        for p in ["ente", "aspetto", "sezioni", "moduli", "organi", "tesseramento", "tesoreria",
                  "riepilogo"]:  # fmt: skip
            assert admin_client.get(passo(p)).status_code == 200, p
        r = admin_client.post(passo("ente"), {"denominazione": "ANCR Sezione di Prova",
                                               "provincia": "pz", "comune": "Avigliano"})  # fmt: skip
        assert r.url == passo("aspetto")
        r = admin_client.post(passo("aspetto"), {"colore_primario": "#AA3300", "stile_menu": "colorato",
                                                  "nuovo_logo": png()})  # fmt: skip
        assert r.url == passo("sezioni")
        r = admin_client.post(passo("sezioni"), {"struttura": "federazione",
                                                  "elenco": "085; Avigliano; Avigliano; pz\n086; Potenza"})  # fmt: skip
        assert r.url == passo("moduli")
        moduli_scelti = {f"mod_{e}": "on" for e in moduli.ETICHETTE if e != "patrimonio"}
        r = admin_client.post(passo("moduli"), {**moduli_scelti, "iscrizioni_online": "on"})
        assert r.url == passo("organi")
        assert Organizzazione.corrente().moduli_spenti == ["patrimonio"]
        r = admin_client.post(passo("organi"), {
            "presidente_cognome": "Rossi", "presidente_nome": "Mario",
            "segretario_cognome": "Bianchi", "segretario_nome": "Anna",
            "rappresentante": "altra", "rl_cognome": "Verdi", "rl_nome": "Luigi",
            "rl_qualifica": "Il Presidente nazionale", "rl_tutta": "on",
        })  # fmt: skip
        assert r.url == passo("tesseramento")
        assert in_carica_al("presidente").cognome == "Rossi"
        assert legale_rappresentante(ambito="privacy").nome == "Luigi Verdi"
        assert list(Sezione.objects.values_list("codice", "nome", "provincia")) == [
            ("085", "Avigliano", "PZ"), ("086", "Potenza", ""),
        ]  # fmt: skip
        dati = {"anno": ANNO, "costo_acquisto": "3.50", "note": ""}
        for t in TipologiaSocio.objects.filter(attiva=True):
            dati[f"quota_{t.pk}"] = "25" if t.nome == "Ordinario" else "0"
        assert admin_client.post(passo("tesseramento"), dati).url == passo("tesoreria")
        assert soci.quota_per(TipologiaSocio.objects.get(nome="Ordinario"), ANNO) == Decimal("25")
        dati = {"anno": ANNO}
        for c in Conto.objects.filter(attivo=True):
            dati[f"saldo_{c.pk}"] = "100" if c.e_cassa else "1500"
            if not c.e_cassa:
                dati[f"iban_{c.pk}"] = "it60 x054 2811 1010 0000 0123 456"
        assert admin_client.post(passo("tesoreria"), dati).url == passo("riepilogo")
        e = Esercizio.objects.get(anno=ANNO)
        assert sorted(s.iniziale for s in e.saldi.all()) == [Decimal("100"), Decimal("1500")]
        html = admin_client.get(passo("riepilogo")).content.decode()
        assert "ANCR Sezione di Prova" in html and "Potenza" in html and "Luigi Verdi" in html
        assert "Patrimonio · spento" in html
        assert admin_client.post(passo("riepilogo")).url == reverse("core:cruscotto")
        org = Organizzazione.corrente()
        assert org.configurata and org.provincia == "PZ" and org.colore_primario == "#aa3300"

    def test_sezione_singola_e_salta(self, admin_client):
        r = admin_client.post(passo("sezioni"), {"struttura": "singola", "codice": "085",
                                                  "nome": "Sezione di Avigliano"})  # fmt: skip
        assert r.status_code == 302
        assert Sezione.objects.get().codice == "085"
        assert admin_client.post(passo("tesseramento"), {"salta": "1"}).url == passo("tesoreria")
        r = admin_client.post(passo("sezioni"), {"struttura": "federazione",
                                                  "elenco": "085; Avigliano; Avigliano, pz"})  # fmt: skip
        s = Sezione.objects.get(codice="085")
        assert (s.comune, s.provincia) == ("Avigliano", "PZ")
        r = admin_client.post(passo("sezioni"), {"struttura": "federazione",
                                                  "elenco": "1; A; Ruoti\n2; B; RUOTI, PZ"})  # fmt: skip
        assert "una sola sezione" in r.content.decode()
        r = admin_client.post(passo("sezioni"), {"struttura": "federazione", "elenco": "solo nome"})
        assert r.status_code == 200 and "codice e nome" in r.content.decode()

    def test_permesso(self, client_ruolo):
        assert client_ruolo("Tesoriere").get(passo("ente")).status_code == 403
        assert client_ruolo("Tesoriere", username="t2").get(passo("inesistente")).status_code == 404


class TestAspetto:
    def test_colore_menu_e_logo(self, admin_client, client):
        r = admin_client.post(reverse("core:aspetto"), {"colore_primario": "#ffdd00",
                                                         "stile_menu": "chiaro", "nuovo_logo": png()})  # fmt: skip
        assert r.status_code == 302
        org = Organizzazione.corrente()
        assert org.colore_testo_primario == "#182433"  # giallo: testo scuro
        img = Image.open(org.logo.open("rb"))
        assert img.format == "PNG" and max(img.size) == 512 and img.mode == "RGBA"
        css = client.get(reverse("aspetto_css") + "?v=1")
        assert "--tblr-primary: #ffdd00" in css.content.decode()
        assert "immutable" in css["Cache-Control"]
        pagina = admin_client.get(reverse("core:aspetto")).content.decode()
        assert 'data-bs-theme="light"' in pagina and reverse("logo") in pagina
        admin_client.logout()
        assert client.get(reverse("logo")).status_code == 200  # pubblico: pagina di accesso
        r = client.post(reverse("account_login"))
        assert reverse("logo") in r.content.decode()

    def test_colore_non_valido(self, admin_client):
        r = admin_client.post(
            reverse("core:aspetto"), {"colore_primario": "red;}", "stile_menu": "scuro"}
        )
        assert r.status_code == 200 and Organizzazione.corrente().colore_primario == "#1d4e89"
        r = admin_client.post(reverse("core:aspetto"), {"colore_primario": "#112233", "stile_menu": "scuro",
                                                         "nuovo_logo": SimpleUploadedFile("x.png", b"no")})  # fmt: skip
        assert r.status_code == 200 and not Organizzazione.corrente().logo


class TestLogoModulo:
    def test_caricato_e_usato_nel_pdf(self, admin_client):
        from apps.core.forms import OrganizzazioneCompletaForm

        dati = {
            f: getattr(Organizzazione.corrente(), f) for f in OrganizzazioneCompletaForm.Meta.fields
        }
        dati = {k: v for k, v in dati.items() if v not in (None, False)}
        r = admin_client.post(reverse("core:organizzazione"), {**dati, "nuovo_logo_modulo": png()})
        assert r.status_code == 302
        org = Organizzazione.corrente()
        assert org.modulo_logo and admin_client.get(reverse("core:logo_modulo")).status_code == 200
        assert admin_client.get(reverse("soci:modulo_vuoto")).content.startswith(b"%PDF")


class TestInizializza:
    def test_conferma_obbligatoria(self):
        from django.core.management import CommandError, call_command

        from apps.anagrafica.models import Soggetto

        Soggetto.objects.create(cognome="Resta")
        with pytest.raises(CommandError, match="nome del database"):
            call_command("inizializza", conferma="sbagliato", stdout=io.StringIO())
        assert Soggetto.objects.filter(cognome="Resta").exists()

    def test_senza_backup_non_cancella(self, monkeypatch, settings):
        from django.core.management import CommandError, call_command

        from apps.anagrafica.models import Soggetto

        Soggetto.objects.create(cognome="Resta")
        monkeypatch.setattr("shutil.which", lambda _: None)
        nome = settings.DATABASES["default"]["NAME"]
        with pytest.raises(CommandError, match="pg_dump"):
            call_command("inizializza", conferma=nome, stdout=io.StringIO())
        assert Soggetto.objects.filter(cognome="Resta").exists()


class TestModuliFacoltativi:
    def test_modulo_spento_niente_permessi_ne_menu(self, admin_client):
        assert admin_client.get(reverse("patrimonio:inventario")).status_code == 200
        Organizzazione.objects.update(moduli_spenti=["patrimonio", "chat"])
        assert admin_client.get(reverse("patrimonio:inventario")).status_code == 403
        html = admin_client.get(reverse("core:cruscotto")).content.decode()
        assert reverse("patrimonio:inventario") not in html and 'id="pannello-chat"' not in html
        assert reverse("protocollo:elenco") in html  # i moduli di base restano

    def test_predefinito_tutti_accesi_e_lavori(self, monkeypatch):
        # accesi tutti tranne i più recenti, che l'ente accende quando vuole
        assert moduli.spenti() == set(moduli.SPENTI_DI_BASE)
        from apps.core.management.commands.pianificatore import Command

        eseguiti = []
        monkeypatch.setattr(
            "apps.core.management.commands.pianificatore.call_command",
            lambda nome, **k: eseguiti.append(nome),
        )
        monkeypatch.setattr(
            "apps.core.management.commands.pianificatore.close_old_connections", lambda: None
        )
        Organizzazione.objects.update(moduli_spenti=["progetti"])
        comando = Command()
        comando._esegui("raccogli_bandi")
        comando._esegui("invia_coda")
        assert eseguiti == ["invia_coda"]

    def test_rappresentante_torna_al_presidente(self, admin_client):
        dati = {"presidente_cognome": "Rossi", "presidente_nome": "Mario",
                "rappresentante": "altra", "rl_cognome": "Verdi", "rl_nome": "Luigi"}  # fmt: skip
        admin_client.post(passo("organi"), dati)
        assert legale_rappresentante(ambito="privacy").nome == "Luigi Verdi"
        admin_client.post(passo("organi"), {**dati, "rappresentante": "presidente"})
        from datetime import timedelta

        from django.utils import timezone

        domani = timezone.localdate() + timedelta(days=1)
        assert legale_rappresentante(domani, ambito="privacy").nome == "Mario Rossi"


def test_articolazione_territoriale_dalla_configurazione(admin_client):
    r = admin_client.post(passo("organi"), {
        "presidente_cognome": "Rossi", "presidente_nome": "Mario",
        "rappresentante": "nazionale", "naz_denominazione": "Associazione nazionale di prova",
        "naz_cf": "80000000000", "rl_cognome": "Verdi", "rl_nome": "Luigi",
        "rl_qualifica": "Il Presidente nazionale",
        "qualifica_presidente": "Il Presidente della Federazione",
    })  # fmt: skip
    assert r.status_code == 302
    org = Organizzazione.corrente()
    assert org.articolazione and org.ente_nazionale == "Associazione nazionale di prova"
    firma = legale_rappresentante(ambito="privacy")
    assert (firma.qualifica, firma.nome) == ("Il Presidente della Federazione", "Mario Rossi")
    html = admin_client.get(passo("riepilogo")).content.decode()
    assert "Luigi Verdi" in html and "soggetto designato" in html
