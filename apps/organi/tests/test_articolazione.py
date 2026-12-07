# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Test dell'articolazione territoriale di un'associazione nazionale: un solo
# *              rappresentante legale (nazionale, titolare del trattamento), il presidente locale
# *              firma gli atti privacy come soggetto designato e non è mai «legale rappresentante».
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

from datetime import date

import pytest
from django.urls import reverse

from apps.anagrafica.models import Soggetto
from apps.core.models import Organizzazione
from apps.organi import deleghe, servizi
from apps.organi.firme import NOTA_DESIGNATO, legale_rappresentante, titolare_trattamento
from apps.organi.models import Carica, Organo
from apps.organi.servizi import OperazioneNonValida

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def ambiente(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path


@pytest.fixture
def utente(crea_utente):
    return crea_utente("segretario", ruoli=["Segretario"])


@pytest.fixture
def presidente():
    p = Soggetto.objects.create(cognome="Galasso", nome="Rocco")
    Carica.objects.create(organo=Organo.objects.get(sigla="CD"), soggetto=p,
                          ruolo="presidente", dal=date(2025, 1, 1))  # fmt: skip
    return p


def _articolazione():
    Organizzazione.objects.update_or_create(pk=1, defaults={
        "denominazione": "Associazione di prova, Federazione di Potenza",
        "articolazione": True, "ente_nazionale": "Associazione nazionale di prova",
        "ente_nazionale_cf": "80000000000", "ente_nazionale_sede": "Roma",
        "qualifica_presidente": "Il Presidente della Federazione",
    })  # fmt: skip


def test_ente_autonomo_come_prima(presidente):
    firma = legale_rappresentante(ambito="privacy")
    assert firma.qualifica == "Il Presidente" and firma.nota == ""
    assert titolare_trattamento()["rappresentante"] == "Rocco Galasso (presidente in carica)"


def test_presidente_locale_soggetto_designato(presidente, utente):
    _articolazione()
    nazionale = Soggetto.objects.create(cognome="Nazionale", nome="Presidente")
    servizi.nomina_rappresentante(nazionale, date(2024, 1, 1), utente, tutta_la_struttura=True,
                                  qualifica="Il Presidente nazionale")  # fmt: skip
    firma = legale_rappresentante(ambito="privacy")
    assert firma.nome == "Rocco Galasso" and firma.nota == NOTA_DESIGNATO
    assert firma.qualifica == "Il Presidente della Federazione"
    t = titolare_trattamento()
    assert t["denominazione"] == "Associazione nazionale di prova"
    assert t["rappresentante"] == "Presidente Nazionale (Il Presidente nazionale)"


def test_senza_nomina_nessun_legale_rappresentante_locale(presidente, utente, client):
    _articolazione()
    assert titolare_trattamento()["rappresentante"] == ""  # mai il presidente locale
    assert deleghe.titolare("rappresentante_legale") is None
    delegato = Soggetto.objects.create(cognome="Procuratore", nome="Anna")
    with pytest.raises(OperazioneNonValida, match="associazione nazionale"):
        deleghe.registra_delega({"ruolo": "rappresentante_legale", "tipo": "delega",
                                 "ambiti": ["privacy"], "delegato": delegato,
                                 "dal": date(2026, 6, 1), "al": date(2026, 6, 30),
                                 "poteri": "Firma degli atti privacy."}, utente)  # fmt: skip


def test_registro_trattamenti_e_pagina(presidente, client_ruolo):
    _articolazione()
    admin = client_ruolo("Amministratore di sistema")
    registro = admin.get(reverse("privacy:trattamenti")).content.decode()
    assert "Associazione nazionale di prova" in registro and "Soggetto designato" in registro
    pagina = admin.get(reverse("organi:rappresentanti")).content.decode()
    assert "non è rappresentante legale" in pagina and "soggetto designato" in pagina
