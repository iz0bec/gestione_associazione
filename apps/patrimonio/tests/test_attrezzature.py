"""
******************************************************
* Progetto:    Gestione Associazione
* Autore:      Bartolomeo Santoro aka IZ0BEC
* Email:       info@iz0bec.info
* Descrizione: Test di attrezzature e DPI (M4) e delle integrazioni delle Scorte (M5): scheda
*              per le attrezzature non DPI, filtri e menu, passaggio di consegne con attrezzature
*              e scorte, materiale delle Scorte nelle schede di eventi e progetti.
* Licenza:     CC0 1.0 Universal (pubblico dominio)
* SPDX-License-Identifier: CC0-1.0
******************************************************
"""

from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.urls import reverse
from django.utils import timezone

from apps.core.models import Organizzazione
from apps.magazzino import servizi as scorte
from apps.magazzino.models import Articolo, Luogo
from apps.patrimonio import dpi, servizi
from apps.patrimonio.forms import BeneForm, SchedaDPIForm
from apps.patrimonio.models import Bene, CategoriaBene

pytestmark = pytest.mark.django_db
OGGI = date.today()


@pytest.fixture(autouse=True)
def media(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path


@pytest.fixture
def segr(crea_utente):
    return crea_utente("segr", ruoli=["Segretario"])


def _bene(utente, nome, categoria, **scheda):
    form = BeneForm({"nome": nome, "categoria": categoria.pk, "quantita": 2,
                     "conservazione": "buono", "acquisizione": "acquisto",
                     "data_acquisizione": OGGI - timedelta(days=10),
                     "valore_acquisizione": "100"})  # fmt: skip
    assert form.is_valid(), form.errors
    b = servizi.salva_bene(form, utente)
    if scheda:
        f = SchedaDPIForm(scheda, instance=dpi.scheda(b))
        assert f.is_valid(), f.errors
        dpi.salva_scheda(f, utente)
    return Bene.objects.get(pk=b.pk)


def test_attrezzature_non_dpi_e_filtri(client, segr):
    cat_dpi = CategoriaBene.objects.get(dpi=True)
    arredi = CategoriaBene.objects.get_or_create(nome="Arredi")[0]
    casco = _bene(segr, "Casco", cat_dpi, protezione="True", categoria_dpi="II")
    radio = _bene(segr, "Radio portatile", cat_dpi, protezione="False", categoria_dpi="II",
                  uso="collettivo", verifica_mesi=12)  # fmt: skip
    tavolo = _bene(segr, "Tavolo", arredi)
    assert radio.dpi.protezione is False and radio.dpi.categoria_dpi == ""  # niente categoria
    assert casco.dpi.protezione is True and casco.dpi.categoria_dpi == "II"
    # la scheda salvata senza indicare il tipo lo lascia com'è
    f = SchedaDPIForm({"norma": "EN 300"}, instance=radio.dpi)
    assert f.is_valid(), f.errors
    dpi.salva_scheda(f, segr)
    radio.refresh_from_db()
    assert radio.dpi.protezione is False and radio.dpi.norma == "EN 300"

    client.force_login(segr)
    pagina = client.get(reverse("patrimonio:dpi") + "?vista=tutti").content.decode()
    assert "Attrezzature e DPI" in pagina and "Casco" in pagina and "Radio portatile" in pagina
    pagina = client.get(reverse("patrimonio:dpi") + "?vista=tutti&tipo=attrezzature").content
    assert b"Radio portatile" in pagina and b"Casco" not in pagina
    r = client.get(reverse("patrimonio:dpi") + "?vista=tutti&tipo=dpi&formato=csv")
    assert b"Casco" in r.content and b"Radio" not in r.content
    assert client.get(reverse("patrimonio:dpi") + "?formato=pdf").status_code == 200
    menu = client.get(reverse("patrimonio:inventario")).content.decode()
    assert reverse("patrimonio:dpi") in menu
    elenco = client.get(reverse("patrimonio:inventario") + "?tipo=beni").content.decode()
    assert tavolo.nome in elenco and "Radio portatile" not in elenco
    r = client.get(reverse("patrimonio:dpi_ricevuta", args=[
        dpi.consegna(casco, _socio(), segr)[0].pk]))  # fmt: skip
    assert r.status_code == 200


def _socio():
    from apps.anagrafica.models import Soggetto

    return Soggetto.objects.create(cognome="Rossi", nome="Anna")


def test_passaggio_con_attrezzature_e_scorte(segr):
    Organizzazione.objects.update(moduli_spenti=[])
    _bene(segr, "Labaro", CategoriaBene.objects.get_or_create(nome="Cimeli")[0])
    _bene(segr, "Generatore", CategoriaBene.objects.get(dpi=True), protezione="False")
    deposito = Luogo.objects.create(nome="Deposito")
    guanti = Articolo.objects.create(nome="Guanti", unita="paia", scorta_minima=50)
    scorte.carica(guanti, deposito, Decimal(20), causale="iniziale", data=OGGI, utente=segr,
                  costo_unitario=Decimal("0.5"))  # fmt: skip
    p = servizi.crea_passaggio(segr, data=OGGI, consegnante="Rossi", consegnante_ruolo="Uscente",
                               ricevente="Verdi", ricevente_ruolo="Entrante")  # fmt: skip
    assert {(b["nome"], b["attrezzatura"]) for b in p.beni} == {("Labaro", False),
                                                               ("Generatore", True)}  # fmt: skip
    assert p.scorte == [{"sezione": "", "articolo": "Guanti", "unita": "paia", "giacenza": "20",
                         "luoghi": "Deposito 20", "valore": "10.00", "da_riordinare": True,
                         "scaduti": ""}]  # fmt: skip


def test_materiale_in_eventi_e_progetti(client, segr):
    from apps.eventi.models import Evento
    from apps.progetti.models import Progetto

    Organizzazione.objects.update(moduli_spenti=[])
    deposito = Luogo.objects.create(nome="Deposito")
    spille = Articolo.objects.create(nome="Spille", categoria="gadget")
    scorte.carica(spille, deposito, Decimal(100), causale="iniziale", data=OGGI, utente=segr,
                  costo_unitario=Decimal("1.20"))  # fmt: skip
    evento = Evento.objects.create(titolo="Festa del 4 novembre", inizio=timezone.now())
    progetto = Progetto.objects.create(titolo="Memoria nelle scuole", anno=OGGI.year, numero=1)
    scorte.scarica(spille, deposito, Decimal(30), causale="evento", evento=evento,
                   progetto=progetto, data=OGGI, utente=segr)  # fmt: skip
    righe, valore = scorte.consumi_di(evento=evento)
    assert [(r["articolo"], r["quantita"]) for r in righe] == [(spille, 30)]
    assert valore == Decimal("36.00")

    client.force_login(segr)
    pagina = client.get(evento.get_absolute_url()).content.decode()
    assert "Materiale dalle Scorte" in pagina and "36,00" in pagina
    Organizzazione.objects.update(moduli_spenti=["magazzino"])
    assert "Materiale dalle Scorte" not in client.get(evento.get_absolute_url()).content.decode()
    Organizzazione.objects.update(moduli_spenti=[])
    pagina = client.get(reverse("progetti:progetto", args=[progetto.pk])).content.decode()
    assert "Materiale dalle Scorte" in pagina
