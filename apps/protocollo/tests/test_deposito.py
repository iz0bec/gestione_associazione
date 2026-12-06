# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Test dell'archivio di deposito: anni di tenuta (generali e per voce), versamento
# *              con l'elenco protocollato, fascicoli e protocolli fuori dall'archivio corrente,
# *              richiamo con motivo, permessi e pagina del deposito.
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from apps.core.models import Organizzazione
from apps.protocollo import deposito, fascicoli, servizi
from apps.protocollo.models import Classificazione, Fascicolo, Protocollo
from apps.protocollo.servizi import OperazioneNonValida

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def ambiente(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    Organizzazione.objects.update_or_create(pk=1, defaults={"denominazione": "ANCR Prova"})


@pytest.fixture
def segretario(crea_utente):
    return crea_utente("segretario", ruoli=["Segretario"])


@pytest.fixture
def addetto(crea_utente):
    return crea_utente("addetto", ruoli=["Addetto protocollo"])


def _protocollo(utente, oggetto):
    return servizi.registra_protocollo(
        {"direzione": "entrata", "mezzo": "email", "oggetto": oggetto},
        [{"ruolo": "mittente", "descrizione": "Comune", "indirizzo": "c@example.org"}],
        utente,
    )


def _chiuso(utente, voce, oggetto, anni_fa):
    f = fascicoli.apri_fascicolo({"classificazione": voce, "oggetto": oggetto}, utente)
    fascicoli.inserisci(f, _protocollo(utente, f"Documento di {oggetto}"), utente)
    fascicoli.chiudi(f, utente)
    Fascicolo.objects.filter(pk=f.pk).update(
        chiuso_il=timezone.now() - timedelta(days=365 * anni_fa + 2)
    )
    f.refresh_from_db()
    return f


def test_tenuta_generale_e_per_voce(segretario):
    generale = Classificazione.objects.create(codice="T01", descrizione="Statuto")
    breve = Classificazione.objects.create(codice="T02", descrizione="Tessere", anni_tenuta=1)
    vecchio = _chiuso(segretario, generale, "Congresso", 3)
    recente = _chiuso(segretario, generale, "Assemblea", 1)
    tessere = _chiuso(segretario, breve, "Tesseramento", 1)
    aperto = fascicoli.apri_fascicolo(
        {"classificazione": generale, "oggetto": "Aperto"}, segretario
    )
    assert deposito.scadenza_tenuta(aperto) is None
    assert set(deposito.da_versare()) == {vecchio, tessere}
    assert recente in [f for f, _ in deposito.prossimi()]
    Organizzazione.objects.filter(pk=1).update(anni_tenuta_fascicoli=1)
    assert recente in deposito.da_versare()


def test_versamento_e_richiamo(segretario, client):
    voce = Classificazione.objects.create(codice="T08", descrizione="Sezioni")
    f = _chiuso(segretario, voce, "Crisi della sezione", 3)
    corrente = _chiuso(segretario, voce, "Ancora corrente", 0)
    p_dep = f.protocolli.get()
    v = deposito.versa([f], segretario)
    f.refresh_from_db()
    assert f.in_deposito and v.numero == 1 and v.fascicoli_versati == 1
    assert v.protocollo.direzione == Protocollo.Direzione.INTERNO
    assert v.protocollo.allegati.get().principale
    assert "Versamento n. 1/" in v.protocollo.oggetto
    with pytest.raises(OperazioneNonValida, match="già nel deposito"):
        deposito.versa([f], segretario)
    with pytest.raises(OperazioneNonValida, match="fino al"):
        deposito.versa([corrente], segretario)
    with pytest.raises(OperazioneNonValida, match="richiamato"):
        fascicoli.riapri(f, segretario, "Serve ancora")
    # fuori dall'archivio corrente, ma si trova per numero e con il filtro
    client.force_login(segretario)
    elenco = client.get(reverse("protocollo:fascicoli")).content.decode()
    assert "Crisi della sezione" not in elenco and "Ancora corrente" in elenco
    assert (
        "Crisi della sezione"
        in client.get(reverse("protocollo:fascicoli"), {"stato": "deposito"}).content.decode()
    )
    registro = client.get(reverse("protocollo:elenco")).content.decode()
    assert p_dep.oggetto not in registro and "Documento di Ancora corrente" in registro
    assert (
        p_dep.oggetto
        in client.get(reverse("protocollo:elenco"), {"q": str(p_dep.numero)}).content.decode()
    )
    assert (
        p_dep.oggetto
        in client.get(reverse("protocollo:elenco"), {"archivio": "deposito"}).content.decode()
    )
    scheda = client.get(f.get_absolute_url()).content.decode()
    assert "archivio di deposito" in scheda and v.protocollo.segnatura in scheda
    with pytest.raises(OperazioneNonValida, match="motivo"):
        deposito.richiama(f, segretario, "")
    client.post(reverse("protocollo:fascicolo_richiama", args=[f.pk]),
                {"motivo": "Ricorso al nazionale"})  # fmt: skip
    f.refresh_from_db()
    assert not f.in_deposito and not f.aperto


def test_pagina_e_permessi(segretario, addetto, client):
    voce = Classificazione.objects.create(codice="T05", descrizione="Patrimonio")
    f = _chiuso(segretario, voce, "Sede", 3)
    client.force_login(addetto)
    pagina = client.get(reverse("protocollo:deposito")).content.decode()
    assert "Sede" in pagina and "Versa nel deposito" not in pagina
    assert client.post(reverse("protocollo:deposito_versa"),
                       {"fascicoli": [f.pk]}).status_code == 403  # fmt: skip
    client.force_login(segretario)
    client.post(reverse("protocollo:deposito_tenuta"), {"anni": "4"})
    assert Organizzazione.corrente().anni_tenuta_fascicoli == 4
    assert not deposito.da_versare()
    client.post(reverse("protocollo:deposito_tenuta"), {"anni": "2"})
    r = client.post(reverse("protocollo:deposito_versa"), {"fascicoli": [f.pk]}, follow=True)
    assert "elenco di versamento protocollato" in r.content.decode()
    f.refresh_from_db()
    assert f.in_deposito
