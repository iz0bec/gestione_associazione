# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Test del registro delle deleghe e sostituzioni: firme del delegato nel periodo e
# *              nell'ambito, carica vacante, sovrapposizioni, delega del rappresentante legale
# *              (procura protocollata, efficace solo con l'atto firmato), revoca, visibilità per
# *              sezione e pagina.
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************
from datetime import date

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from apps.anagrafica.models import Soggetto
from apps.organi import deleghe
from apps.organi.firme import Firma, firme
from apps.organi.models import Carica, Delega, Organo
from apps.organi.servizi import OperazioneNonValida
from apps.soci.models import Sezione, Socio

pytestmark = pytest.mark.django_db

DAL, AL, DENTRO, DOPO = date(2026, 6, 1), date(2026, 6, 30), date(2026, 6, 15), date(2026, 7, 1)


@pytest.fixture(autouse=True)
def media(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path


@pytest.fixture
def utente(crea_utente):
    return crea_utente("segretario", ruoli=["Segretario"])


def _persona(cognome):
    return Soggetto.objects.create(cognome=cognome, nome="Mario")


@pytest.fixture
def cd():
    return Organo.objects.get(sigla="CD")


@pytest.fixture
def rossi(cd):
    p = _persona("Rossi")
    Carica.objects.create(organo=cd, soggetto=p, ruolo="presidente", dal=date(2025, 1, 1))
    return p


@pytest.fixture
def bianchi(cd):
    p = _persona("Bianchi")
    Carica.objects.create(organo=cd, soggetto=p, ruolo="vicepresidente", dal=date(2025, 1, 1))
    return p


def _dati(**kw):
    dati = {"ruolo": "presidente", "tipo": "delega", "ambiti": ["atti"], "dal": DAL, "al": AL}
    dati.update(kw)
    return dati


class TestFirme:
    def test_sostituzione_vale_per_tutto_nel_periodo(self, utente, rossi, bianchi):
        deleghe.registra_delega(_dati(tipo="sostituzione", delegato=bianchi), utente)
        attesa = Firma("Il Vicepresidente", "Mario Bianchi", nota="facente funzione di Presidente")
        assert firme("presidente", giorno=DENTRO) == [attesa]
        assert firme("tesoriere|presidente", giorno=DENTRO, ambito="contabili") == [attesa]
        assert firme("presidente", giorno=DOPO) == [Firma("Il Presidente", "Mario Rossi")]

    def test_delega_solo_per_gli_ambiti_scelti(self, utente, rossi, bianchi):
        deleghe.registra_delega(_dati(ambiti=["contabili"], delegato=bianchi), utente)
        assert firme("presidente", giorno=DENTRO) == [Firma("Il Presidente", "Mario Rossi")]
        assert firme("presidente", giorno=DENTRO, ambito="contabili") == [
            Firma("Il Vicepresidente", "Mario Bianchi", nota="per delega del Presidente")
        ]

    def test_delegato_senza_carica_e_qualifica_indicata(self, utente, rossi):
        esterno = _persona("Verdi")
        deleghe.registra_delega(_dati(delegato=esterno), utente)
        assert firme("presidente", giorno=DENTRO)[0].qualifica == "Il Delegato"
        deleghe.registra_delega(
            _dati(ruolo="segretario", tipo="sostituzione", delegato=esterno,
                  qualifica="Il Consigliere anziano"),
            utente,
        )  # fmt: skip
        assert firme("segretario", giorno=DENTRO)[0] == Firma(
            "Il Consigliere anziano", "Mario Verdi", nota="facente funzione di Segretario"
        )


class TestControlli:
    def test_carica_vacante_solo_sostituzione(self, utente, bianchi):
        with pytest.raises(OperazioneNonValida, match="vacante"):
            deleghe.registra_delega(_dati(delegato=bianchi), utente)
        d = deleghe.registra_delega(_dati(tipo="sostituzione", delegato=bianchi), utente)
        assert d.delegante is None
        assert firme("presidente", giorno=DENTRO)[0].nome == "Mario Bianchi"

    def test_titolare_e_sovrapposizioni(self, utente, rossi, bianchi):
        with pytest.raises(OperazioneNonValida, match="già il titolare"):
            deleghe.registra_delega(_dati(delegato=rossi), utente)
        with pytest.raises(OperazioneNonValida, match="funzione"):
            deleghe.registra_delega(_dati(ambiti=[], delegato=bianchi), utente)
        deleghe.registra_delega(_dati(delegato=bianchi), utente)
        deleghe.registra_delega(_dati(ambiti=["contabili"], delegato=_persona("Neri")), utente)
        with pytest.raises(OperazioneNonValida, match="sovrappone"):
            deleghe.registra_delega(_dati(tipo="sostituzione", delegato=_persona("Gialli")), utente)

    def test_revoca(self, utente, rossi, bianchi):
        d = deleghe.registra_delega(_dati(delegato=bianchi, al=None), utente)
        with pytest.raises(OperazioneNonValida, match="motivo"):
            deleghe.revoca(d, utente, dal=DENTRO, motivo="")
        deleghe.revoca(d, utente, dal=DENTRO, motivo="Rientro del presidente")
        assert firme("presidente", giorno=date(2026, 6, 14))[0].nome == "Mario Bianchi"
        assert firme("presidente", giorno=DENTRO)[0].nome == "Mario Rossi"


class TestRappresentanteLegale:
    def test_formalita_ed_efficacia(self, utente, rossi):
        socio = _persona("Lucani")
        with pytest.raises(OperazioneNonValida, match="facente funzione"):
            deleghe.registra_delega(
                _dati(ruolo="rappresentante_legale", tipo="sostituzione", delegato=socio), utente
            )
        with pytest.raises(OperazioneNonValida, match="poteri"):
            deleghe.registra_delega(_dati(ruolo="rappresentante_legale", delegato=socio), utente)
        with pytest.raises(OperazioneNonValida, match="termine"):
            deleghe.registra_delega(
                _dati(ruolo="rappresentante_legale", delegato=socio, al=None, poteri="Firma"),
                utente,
            )
        d = deleghe.registra_delega(
            _dati(ruolo="rappresentante_legale", ambiti=["privacy"], delegato=socio,
                  poteri="Riscontro alle richieste di accesso ai dati", protocolla=False),
            utente,
        )  # fmt: skip
        assert d.protocollo is not None and d.stato == "da_firmare"
        presidente = Firma("Il Presidente", "Mario Rossi")
        assert firme("rappresentante_legale", giorno=DENTRO, ambito="privacy") == [presidente]
        from apps.protocollo import servizi as protocollo

        protocollo.carica_firmato(
            d.protocollo,
            SimpleUploadedFile("delega_firmata.pdf", b"%PDF-1.4\n%%EOF\n"),
            utente,
            autografa=True,
        )
        d.refresh_from_db()
        assert d.efficace
        assert firme("rappresentante_legale", giorno=DENTRO, ambito="privacy") == [
            Firma("Il Delegato", "Mario Lucani", nota="per delega del Legale rappresentante")
        ]
        assert firme("presidente", giorno=DENTRO) == [presidente]  # solo i poteri delegati
        deleghe.revoca(d, utente, dal=DENTRO, motivo="Fine dell'incarico")
        from apps.protocollo.models import Protocollo

        assert Protocollo.objects.filter(oggetto__startswith="Revoca della delega").exists()


class TestSezioni:
    def test_socio_di_sezione_delegato_dalla_federazione(self, utente, rossi, monkeypatch):
        sezione = Sezione.objects.create(codice="PZ1", nome="Pisticci")
        socio = _persona("Lucano")
        from apps.soci.models import TipologiaSocio

        tipologia = TipologiaSocio.objects.first() or TipologiaSocio.objects.create(
            nome="Ordinario"
        )
        Socio.objects.create(soggetto=socio, sezione=sezione, numero=1, tipologia=tipologia)
        d = deleghe.registra_delega(_dati(ambiti=["rappresentanza"], delegato=socio), utente)
        from apps.soci import sezioni

        monkeypatch.setattr(sezioni, "id_sezioni", lambda u: [sezione.pk])
        assert list(deleghe.visibili_a(utente)) == [d]
        monkeypatch.setattr(sezioni, "id_sezioni", lambda u: [])
        assert list(deleghe.visibili_a(utente)) == []


def test_pagina_nuova_e_atto(utente, rossi, bianchi, client):
    client.force_login(utente)
    r = client.post(reverse("organi:delega_nuova"), {
        "ruolo": "presidente", "tipo": "sostituzione", "delegato": bianchi.pk,
        "dal": "01/06/2026", "al": "30/06/2026", "protocolla": "on",
    }, follow=True)  # fmt: skip
    assert "protocollato" in r.content.decode()
    d = Delega.objects.get()
    assert d.protocollo.da_firmare.in_attesa
    pagina = client.get(reverse("organi:deleghe")).content.decode()
    assert "Facente funzione di presidente" in pagina and "Bianchi" in pagina
    atto = client.get(reverse("organi:delega_atto", args=[d.pk]))
    assert atto.status_code == 200 and atto["Content-Type"] == "application/pdf"
