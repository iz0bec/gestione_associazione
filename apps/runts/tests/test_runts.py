"""
******************************************************
* Progetto:    Gestione Associazione
* Autore:      Bartolomeo Santoro aka IZ0BEC
* Email:       info@iz0bec.info
* Descrizione: Test della pratica RUNTS: modulo spento di base, requisiti calcolati dai dati
*              (persone, lavoratori, cariche, PEC, denominazione), statuto, fascicolo con download
*              protetto, scadenze e variazioni dopo l'iscrizione, PDF.
* Licenza:     CC0 1.0 Universal (pubblico dominio)
* SPDX-License-Identifier: CC0-1.0
******************************************************
"""

from datetime import date

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from apps.core.models import Organizzazione
from apps.runts import servizi
from apps.runts.models import CLAUSOLE, Pratica
from apps.runts.servizi import OperazioneNonValida

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def media(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path


@pytest.fixture
def presidente(crea_utente):
    Organizzazione.objects.update(moduli_spenti=[], denominazione="Associazione Memoria APS",
                                  pec="", codice_fiscale="90000000000")  # fmt: skip
    return crea_utente("pres", ruoli=["Presidente"])


def _esiti(p):
    return {r["nome"]: r["esito"] for r in servizi.requisiti(p)}


def test_modulo_spento_di_base(client, crea_utente):
    assert not servizi.attivo()
    client.force_login(crea_utente("p2", ruoli=["Presidente"]))
    assert client.get(reverse("runts:pratica")).status_code == 403


def test_requisiti_calcolati(presidente):
    from apps.anagrafica.models import Soggetto
    from apps.organi.models import Carica, Organo
    from apps.soci.models import Sezione, Socio, TipologiaSocio

    p = servizi.pratica()
    esiti = _esiti(p)
    assert esiti["Denominazione"] == "ok"  # contiene APS
    assert esiti["PEC dell'ente"] == "no"
    assert esiti["Associati persone fisiche"] == "no"
    assert esiti["Fascicolo"] == "no" and esiti["Statuto"] == "avviso"

    for i in range(7):
        s = Soggetto.objects.create(tipo="persona", cognome=f"Socio{i}", nome="Prova",
                                    codice_fiscale=None)  # fmt: skip
        Socio.objects.create(soggetto=s, stato=Socio.Stato.ATTIVO, numero=1000 + i,
                             sezione=Sezione.objects.first(),
                             tipologia=TipologiaSocio.objects.first())  # fmt: skip
    consiglio = Organo.objects.filter(tipo=Organo.Tipo.CONSIGLIO).first() or Organo.objects.create(
        nome="Consiglio direttivo", sigla="CD", tipo=Organo.Tipo.CONSIGLIO
    )
    Carica.objects.create(organo=consiglio, soggetto=s, ruolo="presidente", dal=date(2024, 1, 1))
    esiti = _esiti(p)
    assert esiti["Associati persone fisiche"] == "ok"
    assert esiti["Organo di amministrazione"] == "ok"
    assert esiti["Dati delle cariche"] == "no"  # manca il codice fiscale

    p.sezione, p.lavoratori = Pratica.Sezione.ODV, 3
    p.save()
    Organizzazione.objects.update(denominazione="Associazione Memoria")
    esiti = _esiti(p)
    assert esiti["Denominazione"] == "avviso"
    p.personalita_giuridica, p.patrimonio = True, 10000
    assert _esiti(p)["Patrimonio minimo"] == "no"


def test_statuto_fascicolo_e_scadenze(client, presidente):
    client.force_login(presidente)
    url = reverse("runts:azione")
    client.post(url, {"azione": "statuto", "clausola": [k for k, _, _ in CLAUSOLE] + ["finta"]})
    p = servizi.pratica()
    assert len(p.statuto) == len(CLAUSOLE) and _esiti(p)["Statuto"] == "ok"

    for tipo in ("statuto", "atto"):
        f = SimpleUploadedFile(f"{tipo}.pdf", b"%PDF-1.4 prova", content_type="application/pdf")
        r = client.post(url, {"azione": "documento", "tipo": tipo, "file": f})
        assert r.status_code == 302
    assert _esiti(p)["Fascicolo"] == "ok"
    with pytest.raises(OperazioneNonValida, match="Formato"):
        servizi.aggiungi_documento(p, presidente, tipo="altro",
                                   file=SimpleUploadedFile("x.exe", b"MZ"))  # fmt: skip
    d = p.documenti.first()
    r = client.get(reverse("runts:documento", args=[d.pk]))
    assert r.status_code == 200 and "sandbox" in r["Content-Security-Policy"]

    r = client.post(reverse("runts:modifica"), {"sezione": "aps", "lavoratori": "0",
                                                "stato": "iscritta", "iscritta_il": "01/03/2026"})  # fmt: skip
    assert r.status_code == 200  # manca la data della domanda
    r = client.post(reverse("runts:modifica"), {
        "sezione": "aps", "lavoratori": "0", "stato": "iscritta",
        "presentata_il": "10/01/2026", "iscritta_il": "01/03/2026",
    })  # fmt: skip
    assert r.status_code == 302
    p.refresh_from_db()
    assert p.stato == Pratica.Stato.ISCRITTA

    client.post(url, {"azione": "variazione", "avvenuta_il": "01/12/2026",
                      "descrizione": "Nuovo presidente"})  # fmt: skip
    scad = servizi.scadenze(p, oggi=date(2026, 12, 15))
    nomi = [n for n, _, _ in scad]
    assert any("Deposito del rendiconto 2025" in n for n in nomi)
    assert ("Comunicare: Nuovo presidente", date(2026, 12, 31), "") in scad
    assert servizi.scadenza_deposito(2025) == date(2026, 6, 29)

    for doc in ("cariche", "requisiti"):
        r = client.get(reverse("runts:pdf", args=[doc]))
        assert r.status_code == 200 and r["Content-Type"] == "application/pdf"
    assert "Nuovo presidente" in client.get(reverse("runts:pratica")).content.decode()
