# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Test della rubrica condivisa federazione → sezioni: pacchetto senza soci né
# *              dati non di contatto, ricezione rieseguibile (nuove, aggiornate, staccate,
# *              correzioni locali sostituite), adozione senza doppioni, liste in sola lettura,
# *              file con anteprima, API solo alle sezioni, giro automatico dalla federazione.
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

import json
import uuid
from datetime import date

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from django.utils import timezone

from apps.anagrafica.models import Categoria, Soggetto
from apps.api.models import ClienteApi
from apps.api.tests.aiuti import Controparte
from apps.comunicazioni import rubrica_condivisa as rc
from apps.comunicazioni.models import Lista, SchedaRicevuta
from apps.core.models import Organizzazione
from apps.soci import servizi as soci
from apps.soci.models import TipologiaSocio

pytestmark = pytest.mark.django_db
FONTE = str(uuid.uuid4())


@pytest.fixture(autouse=True)
def ambiente(settings, tmp_path):
    from apps.core.cifratura import nuova_chiave

    settings.MEDIA_ROOT = tmp_path
    settings.CHIAVE_CIFRATURA = nuova_chiave()
    settings.API_TLS_CERTIFICATO = ""
    Organizzazione.objects.update_or_create(
        pk=1, defaults={"denominazione": "ANCR Sezione di Prova", "email": "sezione@example.org"}
    )


@pytest.fixture
def admin(crea_utente):
    return crea_utente("admin", ruoli=["Amministratore di sistema"])


def _socio(utente, cognome, nome, **anagrafica):
    p = Soggetto.objects.create(cognome=cognome, nome=nome, **anagrafica)
    return soci.ammetti_socio(p, TipologiaSocio.objects.get(nome="Ordinario"), utente,
                              data_ammissione=date(2020, 1, 1))  # fmt: skip


def _scheda(chiave, cognome="", nome="", **campi):
    riga = {"chiave": str(chiave), "tipo": "persona", "titolo": "", "nome": nome,
            "cognome": cognome, "denominazione": "", "qualifica": "", "email": "", "pec": "",
            "telefono": "", "cellulare": "", "indirizzo": "", "cap": "", "comune": "",
            "provincia": "", "nazione": "IT", "categorie": ["Autorità"]}  # fmt: skip
    riga.update(campi)
    return riga


def _pacchetto(schede, liste=None):
    liste = liste if liste is not None else [
        {"chiave": "7", "nome": "Autorità", "descrizione": "Autorità della regione",
         "categorie": [], "membri": [s["chiave"] for s in schede]}
    ]  # fmt: skip
    return {"formato": rc.FORMATO, "versione": rc.VERSIONE,
            "fonte": {"istanza": FONTE, "denominazione": "Federazione di Prova"},
            "generato_il": timezone.now().isoformat(), "liste": liste, "schede": schede}  # fmt: skip


def test_pacchetto_solo_liste_condivise_e_mai_soci(admin):
    autorita, fornitore = (
        Categoria.objects.get_or_create(nome=n)[0] for n in ("Autorità", "Fornitore")
    )
    prefetto = Soggetto.objects.create(
        cognome="Verdi", nome="Anna", qualifica="Prefetto", email="prefetto@example.org",
        note="riservato", data_nascita=date(1970, 1, 1), luogo_nascita="Roma",
    )  # fmt: skip
    prefetto.categorie.add(autorita, fornitore)
    comune = Soggetto.objects.create(tipo="ente", denominazione="Comune di Prova",
                                     codice_fiscale="80000010764")  # fmt: skip
    comune.categorie.add(autorita)
    sindaco = Soggetto.objects.create(cognome="Neri", nome="Luca", qualifica="Sindaco")
    socio = _socio(admin, "Rossi", "Mario", email="mario@example.org").soggetto
    socio.categorie.add(autorita)
    archiviata = Soggetto.objects.create(cognome="Gialli", nome="Ex", attivo=False)
    archiviata.categorie.add(autorita)
    lista = Lista.objects.create(nome="Autorità", condivisa=True)
    lista.categorie.add(autorita)
    lista.soggetti.add(sindaco, socio)
    Lista.objects.create(nome="Interna").soggetti.add(sindaco)
    dati = rc.pacchetto()
    assert [r["nome"] for r in dati["liste"]] == ["Autorità"]
    schede = {r["chiave"]: r for r in dati["schede"]}
    assert set(schede) == {str(prefetto.pk), str(comune.pk), str(sindaco.pk)}
    assert rc.soci_esclusi(lista) == 1
    p = schede[str(prefetto.pk)]
    assert p["categorie"] == ["Autorità"] and p["email"] == "prefetto@example.org"
    assert not {"note", "data_nascita", "luogo_nascita", "codice_fiscale"} & set(p)
    assert schede[str(comune.pk)]["codice_fiscale"] == "80000010764"
    assert "mario@example.org" not in json.dumps(dati)


def test_ricezione_rieseguibile_correzioni_e_stacchi():
    schede = [
        _scheda(1, "Verdi", "Anna", qualifica="Prefetto", email="prefetto@example.org"),
        _scheda(2, tipo="ente", denominazione="Comune di Prova", codice_fiscale="80000010764",
                categorie=["Autorità", "Enti"]),
    ]  # fmt: skip
    esito = rc.ricevi(_pacchetto(schede))
    assert esito.schede_nuove == 2 and esito.liste_nuove == ["Autorità"]
    lista = Lista.objects.get(nome="Autorità")
    assert lista.ricevuta and lista.fonte == FONTE and lista.soggetti.count() == 2
    prefetto = SchedaRicevuta.objects.get(fonte=FONTE, chiave="1").soggetto
    assert prefetto.qualifica == "Prefetto" and prefetto.categorie.get().nome == "Autorità"
    assert not rc.ricevi(_pacchetto(schede)).cambiamenti  # rieseguibile
    # correzione locale: la sostituisce il giro successivo, e viene segnalata
    Soggetto.objects.filter(pk=prefetto.pk).update(email="altro@example.org")
    schede[0]["telefono"] = "0971 000000"
    esito = rc.ricevi(_pacchetto(schede))
    prefetto.refresh_from_db()
    assert esito.correzioni_sostituite == [str(prefetto)] and esito.schede_aggiornate == 1
    assert (prefetto.email, prefetto.telefono) == ("prefetto@example.org", "0971 000000")
    # non più condivise: la scheda e la lista restano come locali
    esito = rc.ricevi(_pacchetto(schede[1:], liste=[]))
    assert esito.schede_staccate == 1 and esito.liste_staccate == ["Autorità"]
    assert Soggetto.objects.filter(pk=prefetto.pk).exists()
    lista.refresh_from_db()
    assert not lista.ricevuta


def test_adozione_senza_doppioni_mai_soci_ne_se_stessi(admin):
    landi = Soggetto.objects.create(
        cognome="Landi", nome="Antonio", qualifica="Presidente nazionale"
    )
    locale = Lista.objects.create(nome="Organi centrali")
    locale.soggetti.add(landi)
    con_soci = Lista.objects.create(nome="Autorità", soci_attivi=True)
    socio = _socio(admin, "Rossi", "Mario")
    schede = [
        _scheda(1, "LANDI", "Antonio", qualifica="Presidente nazionale", email="p@example.org"),
        _scheda(2, "Rossi", "Mario"),
        _scheda(3, tipo="ente", denominazione="ANCR Sezione di Prova", email="sezione@example.org"),
    ]  # fmt: skip
    liste = [{"chiave": "1", "nome": "Organi centrali", "descrizione": "", "categorie": [],
              "membri": ["1"]},
             {"chiave": "2", "nome": "Autorità", "descrizione": "", "categorie": [],
              "membri": ["2", "3"]}]  # fmt: skip
    esito = rc.ricevi(_pacchetto(schede, liste))
    assert esito.schede_adottate == 1 and esito.schede_nuove == 1
    assert any("questa installazione" in s for s in esito.saltate)
    assert esito.liste_prese_in_carico == ["Organi centrali"]
    assert esito.liste_affiancate == ["Autorità (Federazione di Prova)"]
    landi.refresh_from_db()
    assert landi.cognome == "LANDI" and landi.email == "p@example.org"
    assert Soggetto.objects.filter(cognome__iexact="landi").count() == 1
    locale.refresh_from_db()
    assert locale.ricevuta and list(locale.soggetti.all()) == [landi]
    assert socio.soggetto.ricevuta_da.count() == 0  # il socio omonimo non si tocca
    assert Soggetto.objects.filter(cognome="Rossi", socio__isnull=True).count() == 1
    con_soci.refresh_from_db()
    assert not con_soci.ricevuta and con_soci.soci_attivi
    assert Lista.objects.get(nome="Autorità (Federazione di Prova)").ricevuta


def test_lista_ricevuta_in_sola_lettura_e_pagine(admin, client):
    rc.ricevi(_pacchetto([_scheda(1, "Verdi", "Anna", qualifica="Prefetto")]))
    lista = Lista.objects.get(nome="Autorità")
    scheda = SchedaRicevuta.objects.get().soggetto
    client.force_login(admin)
    r = client.get(reverse("comunicazioni:lista_modifica", args=[lista.pk]))
    assert r.status_code == 302 and r.url == lista.get_absolute_url()
    pagina = client.get(lista.get_absolute_url()).content.decode()
    assert "Lista ricevuta da" in pagina and "lista_modifica" not in pagina
    assert "/modifica/" not in pagina
    assert "rubrica condivisa" in client.get(scheda.get_absolute_url()).content.decode()
    pagina = client.get(reverse("comunicazioni:rubrica_condivisa")).content.decode()
    assert "Da Federazione di Prova" in pagina
    pagina = client.get(lista.get_absolute_url()).content.decode()
    assert "Rendi locale" in pagina
    client.post(reverse("comunicazioni:lista_ricezione", args=[lista.pk]), {"azione": "locale"})
    lista.refresh_from_db()
    assert lista.resa_locale and not lista.ricevuta
    assert client.get(reverse("comunicazioni:lista_modifica", args=[lista.pk])).status_code == 200
    assert "Ricevi di nuovo" in client.get(lista.get_absolute_url()).content.decode()
    client.post(reverse("comunicazioni:lista_ricezione", args=[lista.pk]), {"azione": "ricevi"})
    lista.refresh_from_db()
    assert lista.ricevuta
    assert "da Federazione di Prova" in client.get(reverse("comunicazioni:liste")).content.decode()


def test_file_esportato_e_importazione_con_anteprima(admin, client):
    from apps.soci.models import Sezione

    Sezione.objects.create(codice="002", nome="Altra")  # federazione: più sezioni
    client.force_login(admin)
    modulo = client.get(reverse("comunicazioni:lista_nuova")).content.decode()
    assert 'name="condivisa"' in modulo
    lista = Lista.objects.create(nome="Enti", condivisa=True)
    lista.soggetti.add(Soggetto.objects.create(tipo="ente", denominazione="Prefettura"))
    r = client.get(reverse("comunicazioni:rubrica_condivisa_file"))
    assert "sandbox" in r["Content-Security-Policy"]
    esportato = json.loads(r.content)
    assert (
        esportato["formato"] == rc.FORMATO
        and esportato["schede"][0]["denominazione"] == "Prefettura"
    )
    proprio = SimpleUploadedFile("r.json", r.content)
    r = client.post(reverse("comunicazioni:rubrica_condivisa"), {"file": proprio})
    assert "stessa installazione" in r.content.decode()
    file = SimpleUploadedFile(
        "r.json", json.dumps(_pacchetto([_scheda(9, "Bianchi", "Ugo")])).encode()
    )
    r = client.post(reverse("comunicazioni:rubrica_condivisa"), {"file": file})
    assert "Anteprima" in r.content.decode() and "1 schede nuove" in r.content.decode()
    assert not SchedaRicevuta.objects.exists()
    client.post(reverse("comunicazioni:rubrica_condivisa"), {"azione": "esegui"})
    assert SchedaRicevuta.objects.get().soggetto.cognome == "Bianchi"


def _cliente(ruolo, ambiti=("rubrica:lettura",)):
    ctp = Controparte()
    cliente = ClienteApi.objects.create(
        nome=f"Controparte {ruolo}", tipo="installazione", origine="invito_nostro", stato="attiva",
        istanza=ctp.uuid, jwks=ctp.jwks, ambiti=list(ambiti), ruolo=ruolo,
        abbinata_il=timezone.now(),
    )  # fmt: skip
    return ctp, cliente


def test_api_solo_alle_sezioni_con_ambito(client):
    lista = Lista.objects.create(nome="Enti", condivisa=True)
    lista.soggetti.add(Soggetto.objects.create(tipo="ente", denominazione="Prefettura"))
    ctp, _ = _cliente("sezione")
    dati = ctp.decifra(ctp.chiama(client, "GET", "/api/v1/rubrica"))
    assert dati["formato"] == rc.FORMATO and dati["liste"][0]["nome"] == "Enti"
    pari, _ = _cliente("pari")
    assert pari.chiama(client, "GET", "/api/v1/rubrica").status_code == 403
    senza, _ = _cliente("sezione", ambiti=())
    assert senza.chiama(client, "GET", "/api/v1/rubrica").status_code == 403


def test_giro_automatico_dalla_federazione(monkeypatch):
    from apps.collegamenti import condivisi

    _, federazione = _cliente("federazione")
    pacchetto = _pacchetto([_scheda(1, "Verdi", "Anna", qualifica="Prefetto")])
    monkeypatch.setattr(condivisi, "_leggi",
                        lambda cliente, percorso: pacchetto if percorso == "/rubrica" else {})  # fmt: skip
    testo = condivisi.aggiorna(federazione)
    assert "rubrica: 1 liste nuove" in testo
    lista = Lista.objects.get(nome="Autorità")
    assert lista.fonte == str(federazione.istanza) and lista.fonte_nome == federazione.nome
    _, sezione = _cliente("sezione")
    assert "rubrica" not in condivisi.aggiorna(sezione)  # solo dalla nostra federazione


def test_ente_per_codice_fiscale_senza_violare_l_unicita():
    comune = Soggetto.objects.create(tipo="ente", denominazione="Comune di Avigliano (PZ)",
                                     codice_fiscale="80000010764")  # fmt: skip
    altro = Soggetto.objects.create(
        tipo="ente",
        denominazione="Prefettura (vecchia)",
        codice_fiscale="96000000000",
        attivo=False,
    )
    schede = [
        _scheda(1, tipo="ente", denominazione="Comune di Avigliano", codice_fiscale="80000010764"),
        _scheda(2, tipo="ente", denominazione="Prefettura di Potenza", codice_fiscale="96000000000"),
    ]  # fmt: skip
    esito = rc.ricevi(_pacchetto(schede))
    assert esito.schede_adottate == 1 and esito.schede_nuove == 1
    assert SchedaRicevuta.objects.get(chiave="1").soggetto == comune
    prefettura = SchedaRicevuta.objects.get(chiave="2").soggetto
    assert prefettura != altro and prefettura.codice_fiscale is None
    assert any("96000000000" in a for a in esito.avvisi)
    assert not rc.ricevi(_pacchetto(schede)).correzioni_sostituite  # stabile ai giri successivi


def test_lista_locale_presa_in_carico_solo_senza_perdite():
    prefetto = Soggetto.objects.create(cognome="Verdi", nome="Anna", qualifica="Prefetto")
    sindaco = Soggetto.objects.create(cognome="Neri", nome="Luca", qualifica="Sindaco")
    vicini = Categoria.objects.create(nome="Vicini")
    autorita = Lista.objects.create(nome="Autorità")  # ha anche il sindaco del paese
    autorita.soggetti.add(prefetto, sindaco)
    enti = Lista.objects.create(nome="Enti")  # una categoria che la federazione non ha
    enti.categorie.add(vicini)
    prefetti = Lista.objects.create(nome="Prefetti")  # nessuno ne uscirebbe
    prefetti.soggetti.add(prefetto)
    righe = [{"chiave": str(i), "nome": n, "descrizione": "", "categorie": [], "membri": ["1"]}
             for i, n in enumerate(["Autorità", "Enti", "Prefetti"])]  # fmt: skip
    pacchetto = _pacchetto([_scheda(1, "Verdi", "Anna", qualifica="Prefetto")], righe)
    anteprima = rc.anteprima(pacchetto)
    assert anteprima.liste_prese_in_carico == ["Prefetti"]
    assert not Lista.objects.exclude(fonte="").exists()  # l'anteprima non salva
    esito = rc.ricevi(pacchetto)
    assert esito.liste_prese_in_carico == ["Prefetti"]
    assert sorted(esito.liste_affiancate) == ["Autorità (Federazione di Prova)",
                                              "Enti (Federazione di Prova)"]  # fmt: skip
    autorita.refresh_from_db()
    assert not autorita.ricevuta and set(autorita.soggetti.all()) == {prefetto, sindaco}
    assert list(enti.categorie.all()) == [vicini]
    assert Lista.objects.get(nome="Prefetti").ricevuta
    # un altro giro non cambia nulla e non crea altri doppioni
    assert not rc.ricevi(pacchetto).cambiamenti
    assert Lista.objects.filter(nome__startswith="Autorità").count() == 2


def test_rendi_locale_e_ricevi_di_nuovo():
    schede = [_scheda(1, "Verdi", "Anna"), _scheda(2, "Neri", "Luca")]
    righe = [
        {"chiave": "7", "nome": "Autorità", "descrizione": "", "categorie": [], "membri": ["1"]}
    ]
    rc.ricevi(_pacchetto(schede, righe))
    lista = rc.rendi_locale(Lista.objects.get(nome="Autorità"), None)
    locale = Soggetto.objects.create(cognome="Bianchi", nome="Ugo")
    lista.soggetti.add(locale)
    righe[0]["membri"] = ["1", "2"]
    esito = rc.ricevi(_pacchetto(schede, righe))
    assert not esito.liste_aggiornate and not esito.liste_nuove
    assert {s.cognome for s in lista.soggetti.all()} == {"Verdi", "Bianchi"}
    rc.ricevi_di_nuovo(lista, None)
    assert rc.ricevi(_pacchetto(schede, righe)).liste_aggiornate == ["Autorità"]
    assert {s.cognome for s in lista.soggetti.all()} == {"Verdi", "Neri"}
    # resa locale e poi non più condivisa: si stacca senza avvisi
    rc.rendi_locale(lista, None)
    esito = rc.ricevi(_pacchetto(schede, []))
    lista.refresh_from_db()
    assert not esito.liste_staccate and lista.fonte == "" and not lista.resa_locale
