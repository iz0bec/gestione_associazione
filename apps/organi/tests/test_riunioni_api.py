# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Foglio presenze delle riunioni dai dispositivi (ambito «riunioni:presenze») con
# *              il lettore di riferimento: elenco con numero, aventi diritto, spunte e deleghe,
# *              quorum, badge, convalida e riapertura dal gestionale
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

from datetime import date

import pytest
from django.urls import reverse

from apps.anagrafica.models import Soggetto
from apps.api import servizi as api
from apps.core.cifratura import nuova_chiave
from apps.organi import servizi
from apps.organi.models import Organo, Presenza
from apps.organi.tests.test_organi import _riunione
from apps.presenze import servizi as presenze
from apps.presenze.models import Postazione
from apps.presenze.tests.test_lettore import Rete, _modulo
from apps.soci import servizi as soci
from apps.soci.models import Sezione, TipologiaSocio

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _api(settings, tmp_path):
    settings.CHIAVE_CIFRATURA = nuova_chiave()
    settings.API_TLS_CERTIFICATO = ""
    settings.MEDIA_ROOT = tmp_path


@pytest.fixture
def segretario(crea_utente):
    return crea_utente("segretario", ruoli=["Segretario"])


def _dispositivo(tmp_path, crea_utente, ambiti):
    modulo = _modulo()
    admin = crea_utente("admin", ruoli=["Amministratore di sistema"])
    cliente, codice = api.crea_invito(admin, nome="Tablet assemblea", tipo="integrazione",
                                      ambiti=ambiti, dati_personali_confermati=True)  # fmt: skip
    rete = Rete()
    d = modulo.Lettore(tmp_path / "stato", trasporto=rete)
    d.inizializza("http://testserver", "Tablet assemblea", consenti_http=True)
    d.abbina(codice)
    cliente.refresh_from_db()
    api.attiva(cliente, admin, impronta_confermata=True)
    d.rete, d.modulo, d.cliente = rete, modulo, cliente
    return d


@pytest.fixture
def assemblea_convocata(segretario):
    organo = Organo.objects.get(sigla="ASS")
    organo.solo_soci_in_regola = False
    organo.max_deleghe = 1
    organo.save()
    ordinario = TipologiaSocio.objects.get(nome="Ordinario")
    for i in range(10):
        persona = Soggetto.objects.create(cognome=f"S{i}", nome="Prova")
        soci.ammetti_socio(persona, ordinario, segretario, data_ammissione=date(2020, 1, 1))
    return servizi.convoca(_riunione(organo, segretario, giorni=1), segretario)


def test_serve_l_ambito(tmp_path, crea_utente, assemblea_convocata):
    d = _dispositivo(tmp_path, crea_utente, ["presenze:lettori"])
    with pytest.raises(d.modulo.Errore, match="403"):
        d.riunioni()


def test_foglio_presenze_dal_dispositivo(tmp_path, crea_utente, segretario, assemblea_convocata):
    r = assemblea_convocata
    d = _dispositivo(tmp_path, crea_utente, ["riunioni:presenze"])
    (voce,) = d.riunioni()
    assert voce["id"] == r.pk and voce["assemblea"] and voce["numero"] == r.numero
    assert voce["anno"] == r.anno and voce["max_deleghe"] == 1 and voce["convalidate_il"] is None

    foglio = d.foglio(r.pk)  # lo prepara: dieci aventi diritto
    assert len(foglio["presenze"]) == 10 and foglio["quorum"]["prima"]["aventi_diritto"] == 10
    assert {s["valore"] for s in foglio["stati"]} >= {"presente", "delega", "assente"}
    ids = [p["id"] for p in foglio["presenze"]]
    foglio = d.segna(r.pk, [{"presenza": i, "stato": "presente"} for i in ids[:5]])
    assert foglio["quorum"]["prima"]["totale"] == 5 and not foglio["quorum"]["prima"]["valido"]
    foglio = d.segna(r.pk, [{"presenza": ids[5], "stato": "delega", "delegato": ids[0]}])
    q = foglio["quorum"]["prima"]
    assert (q["intervenuti"], q["rappresentati"], q["valido"]) == (5, 1, True)
    # una regola violata annulla tutto il gruppo di modifiche
    with pytest.raises(d.modulo.Errore, match="deleghe"):
        d.segna(r.pk, [{"presenza": ids[6], "stato": "presente"},
                       {"presenza": ids[7], "stato": "delega", "delegato": ids[0]}])  # fmt: skip
    assert Presenza.objects.get(pk=ids[6]).stato == "assente"

    # badge all'ingresso
    socio = Presenza.objects.get(pk=ids[8]).soggetto
    presenze.assegna_badge("04A21F", socio, segretario)
    esito = d.badge_riunione(r.pk, "04a21f")
    assert esito["esito"] == "registrata" and esito["presenza"]["stato"] == "presente"
    assert esito["quorum"]["prima"]["intervenuti"] == 6
    assert d.badge_riunione(r.pk, "04A21F")["esito"] == "gia_presente"
    assert d.badge_riunione(r.pk, "FFFF")["esito"] == "badge_sconosciuto"
    estraneo = Soggetto.objects.create(cognome="Esterno", nome="Ospite")
    presenze.assegna_badge("BEEF", estraneo, segretario)
    assert d.badge_riunione(r.pk, "BEEF")["esito"] == "non_avente_diritto"

    # convalida: poi nessuna modifica, finché il gestionale non riapre
    foglio = d.convalida(r.pk)
    assert foglio["riunione"]["convalidate_il"]
    assert foglio["riunione"]["convalidate_da"] == "Tablet assemblea (dispositivo)"
    with pytest.raises(d.modulo.Errore, match="convalidato"):
        d.segna(r.pk, [{"presenza": ids[9], "stato": "presente"}])
    servizi.riapri_presenze(r, segretario)
    assert (
        d.segna(r.pk, [{"presenza": ids[9], "stato": "presente"}])["quorum"]["prima"]["intervenuti"]
        == 7
    )


def test_nomi_solo_cifrati(tmp_path, crea_utente, assemblea_convocata):
    d = _dispositivo(tmp_path, crea_utente, ["riunioni:presenze"])
    risposte = []
    originale = d.rete.__call__

    class Spia:
        def __call__(self, *a):
            risultato = originale(*a)
            risposte.append(risultato)
            return risultato

    d.trasporto = d.rete = Spia()
    d.foglio(assemblea_convocata.pk)
    stato, intestazioni, corpo = risposte[-1]
    assert (
        intestazioni["content-type"].startswith("application/jose") and b"descrizione" not in corpo
    )


def test_riunioni_di_altre_sezioni_non_visibili(tmp_path, crea_utente, assemblea_convocata):
    altra = Sezione.objects.create(codice="ALTRA", nome="Altra")
    organo = assemblea_convocata.organo
    organo.sezione = altra
    organo.save()
    d = _dispositivo(tmp_path, crea_utente, ["riunioni:presenze"])
    assert d.riunioni() == []
    with pytest.raises(d.modulo.Errore, match="404"):
        d.foglio(assemblea_convocata.pk)


def test_convalida_dal_gestionale(client, segretario, assemblea_convocata):
    r = assemblea_convocata
    servizi.apri_presenze(r)
    client.force_login(segretario)
    url = reverse("organi:convalida_presenze", args=[r.pk])
    client.post(url, {"azione": "convalida"})
    r.refresh_from_db()
    assert r.presenze_convalidate_il and r.presenze_convalidate_da
    pagina = client.get(reverse("organi:presenze", args=[r.pk])).content.decode()
    assert "Presenze convalidate il" in pagina and "Riapri il foglio presenze" in pagina
    with pytest.raises(servizi.OperazioneNonValida):
        servizi.imposta_presenza(r.presenze.first(), Presenza.Stato.PRESENTE)
    client.post(url, {"azione": "riapri"})
    r.refresh_from_db()
    assert r.presenze_convalidate_il is None


def _riunione_di_sezione(sezione, segretario):
    organo = Organo.objects.create(nome=f"Consiglio {sezione.nome}", sigla="CS",
                                   tipo=Organo.Tipo.CONSIGLIO, sezione=sezione)  # fmt: skip
    return servizi.convoca(_riunione(organo, segretario, giorni=2), segretario)


def test_postazione_di_tutta_la_federazione_vede_tutte_le_riunioni(
    tmp_path, crea_utente, segretario, assemblea_convocata
):
    sezione = Sezione.objects.create(codice="RUO", nome="Ruoti")
    di_sezione = _riunione_di_sezione(sezione, segretario)
    d = _dispositivo(tmp_path, crea_utente, ["riunioni:presenze"])
    # postazione di sezione (in una federazione): solo gli organi di quella sezione
    Postazione.objects.create(codice="ruoti", nome="Ruoti", sezione=sezione, cliente_api=d.cliente)
    assert [r["id"] for r in d.riunioni()] == [di_sezione.pk]
    with pytest.raises(d.modulo.Errore, match="404"):
        d.foglio(assemblea_convocata.pk)  # l'assemblea della federazione non è sua
    # postazione di tutta la federazione: tutte le riunioni
    Postazione.objects.create(codice="federazione", nome="Federazione", sezione=None,
                              cliente_api=d.cliente)  # fmt: skip
    assert {r["id"] for r in d.riunioni()} == {assemblea_convocata.pk, di_sezione.pk}
    assert len(d.foglio(assemblea_convocata.pk)["presenze"]) == 10
