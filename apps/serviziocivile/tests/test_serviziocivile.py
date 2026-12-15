"""
******************************************************
* Progetto:    Gestione Associazione
* Autore:      Bartolomeo Santoro aka IZ0BEC
* Email:       info@iz0bec.info
* Descrizione: Test del servizio civile: modulo spento di base, visibilità dell'OLP, foglio presenze
*              (servizio, permessi, malattia), controlli dei limiti, saldo settimanale, import dalle
*              Presenze, PDF del foglio.
* Licenza:     CC0 1.0 Universal (pubblico dominio)
* SPDX-License-Identifier: CC0-1.0
******************************************************
"""

from datetime import date, datetime, timedelta
from decimal import Decimal

import pytest
from django.urls import reverse
from django.utils import timezone

from apps.anagrafica.models import Soggetto
from apps.core.models import Organizzazione
from apps.serviziocivile import servizi
from apps.serviziocivile.models import Giornata, Operatore, Progetto
from apps.serviziocivile.servizi import OperazioneNonValida

pytestmark = pytest.mark.django_db
D = Decimal
INIZIO = date(2026, 3, 2)  # un lunedì


@pytest.fixture
def scu(crea_utente):
    Organizzazione.objects.update(moduli_spenti=[])
    resp = crea_utente("resp", ruoli=["Responsabile servizio civile"])
    olp = crea_utente("olp", ruoli=["OLP servizio civile"])
    altro = crea_utente("olp2", ruoli=["OLP servizio civile"])
    p = Progetto.objects.create(
        titolo="Memoria dei Caduti", ente_titolare="CSV", sede="Sede sociale", dal=INIZIO,
        al=date(2027, 3, 1), olp=olp, olp_nome="Rossi Anna", giorni_permesso=20,
        giorni_malattia=15,
    )  # fmt: skip
    s = Soggetto.objects.create(tipo=Soggetto.Tipo.PERSONA, cognome="Bianchi", nome="Luca")
    op = Operatore.objects.create(progetto=p, soggetto=s, dal=INIZIO, al=date(2027, 3, 1),
                                  minori_opportunita=True)  # fmt: skip
    return {"resp": resp, "olp": olp, "altro": altro, "p": p, "op": op}


def test_modulo_spento_di_base(client, crea_utente):
    assert not servizi.attivo()
    client.force_login(crea_utente("r", ruoli=["Responsabile servizio civile"]))
    assert client.get(reverse("serviziocivile:elenco")).status_code == 403


def test_visibilita_olp(client, scu):
    op = scu["op"]
    assert list(servizi.operatori_di(scu["olp"])) == [op]
    assert not servizi.operatori_di(scu["altro"]).exists()
    client.force_login(scu["altro"])
    assert client.get(reverse("serviziocivile:operatore", args=[op.pk])).status_code == 404
    client.force_login(scu["olp"])
    pagina = client.get(reverse("serviziocivile:foglio", args=[op.pk, 2026, 3])).content.decode()
    assert "Bianchi Luca" in pagina and "Minori opportunità" not in pagina
    assert client.get(reverse("serviziocivile:operatore_modifica", args=[op.pk])).status_code == 403
    client.force_login(scu["resp"])
    pagina = client.get(reverse("serviziocivile:foglio", args=[op.pk, 2026, 3])).content.decode()
    assert "Minori opportunità" in pagina


def test_foglio_e_controlli(client, scu):
    op, olp = scu["op"], scu["olp"]
    client.force_login(olp)
    dati = {}
    for i in range(5):  # settimana 2–6 marzo: 5 giorni da 5 ore = 25
        dati[f"tipo_{2 + i}"] = "servizio"
        dati[f"ore_{2 + i}"] = "5"
    dati["tipo_9"], dati["ore_9"] = "servizio", "3"  # meno di 4 ore
    dati["tipo_10"] = "permesso"
    dati["tipo_11"], dati["ore_11"] = "malattia", "6"  # le ore della malattia non contano
    r = client.post(reverse("serviziocivile:foglio", args=[op.pk, 2026, 3]), dati)
    assert r.status_code == 302
    assert op.giornate.count() == 8
    assert op.giornate.get(data=date(2026, 3, 11)).ore == 0

    f = servizi.foglio(op, 2026, 3)
    prima = next(s for s in f["settimane"] if s["dal"] == INIZIO)  # il 1° marzo è domenica
    assert prima["svolte"] == D("25") and prima["saldo"] == 0
    assert f["totali"]["permessi"] == 1 and f["totali"]["malattia_residua"] == 14
    avvisi = [t for _, t in servizi.controlli(op, 2026, 3, f)]
    assert any("09/03: 3" in t for t in avvisi)
    assert any("Saldo del mese" in t for t in avvisi)

    with pytest.raises(OperazioneNonValida, match="fuori dal periodo"):
        servizi.salva_giornata(op, date(2026, 2, 27), olp, tipo="servizio", ore=5)
    with pytest.raises(OperazioneNonValida, match="ore di servizio"):
        servizi.salva_giornata(op, date(2026, 3, 12), olp, tipo="servizio", ore=0)

    for i in range(15):  # oltre i 15 giorni di malattia
        servizi.salva_giornata(op, date(2026, 4, 1) + timedelta(i), olp, tipo="malattia")
    gravi = [t for g, t in servizi.controlli(op, 2026, 4) if g]
    assert any("Malattia 16 giorni su 15" in t for t in gravi)

    r = client.get(reverse("serviziocivile:foglio_pdf", args=[op.pk, 2026, 3]))
    assert r.status_code == 200 and r["Content-Type"] == "application/pdf"
    pagina = client.get(reverse("serviziocivile:progetto", args=[scu["p"].pk])).content.decode()
    assert "Malattia 16 giorni su 15" in pagina


def test_importa_dalle_presenze(scu):
    from apps.presenze.models import Presenza
    from apps.soci.models import Sezione

    op, olp = scu["op"], scu["olp"]
    entrata = timezone.make_aware(datetime(2026, 3, 3, 9, 0))
    Presenza.objects.create(soggetto=op.soggetto, sezione=Sezione.objects.first(),
                            entrata=entrata, uscita=entrata + timedelta(hours=5, minutes=10),
                            stato=Presenza.Stato.CHIUSA)  # fmt: skip
    servizi.salva_giornata(op, date(2026, 3, 4), olp, tipo="permesso")
    assert servizi.importa_presenze(op, 2026, 3, olp) == 1
    g = op.giornate.get(data=date(2026, 3, 3))
    assert g.dal_terminale and g.ore == D("5.25") and g.tipo == Giornata.Tipo.SERVIZIO
    assert servizi.importa_presenze(op, 2026, 3, olp) == 0  # rieseguibile


def test_presidente_e_amministratore_gestiscono(crea_utente):
    Organizzazione.objects.update(moduli_spenti=[])
    for ruolo in ("Presidente", "Amministratore di sistema"):
        assert servizi.gestisce(crea_utente(ruolo.split()[0].lower(), ruoli=[ruolo]))
