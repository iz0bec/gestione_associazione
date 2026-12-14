# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Test del rendiconto per cassa in forma aggregata (Modello E, D.M. 18/02/2026):
# *              soglia di 60.000 €, scelta del modello, annotazione, pagina, PDF e CSV.
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

from datetime import date
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.urls import reverse

from apps.core.models import EventoAudit
from apps.tesoreria import servizi
from apps.tesoreria.models import Conto, Voce

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture(autouse=True)
def cartella_media(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path


@pytest.fixture
def tesoriere(crea_utente):
    return crea_utente("tesoriere", ruoli=["Tesoriere"])


def mov(utente, anno, tipo, importo, codice, conto="Banca"):
    return servizi.registra_movimento(
        {"data": date(anno, 3, 1), "tipo": tipo, "importo": D(importo),
         "conto": Conto.objects.get(nome=conto), "voce": Voce.objects.get(codice=codice),
         "descrizione": f"{tipo} {importo}"},
        utente,
    )  # fmt: skip


def test_soglia_e_scelta(tesoriere):
    e2025 = servizi.apri_esercizio(2025, tesoriere)
    assert not servizi.verifica_modello_e(e2025)["ammesso"]  # prima del 2026
    e2026 = servizi.apri_esercizio(2026, tesoriere)
    mov(tesoriere, 2025, "entrata", "59000", "E.A.1")
    mov(tesoriere, 2025, "entrata", "5000", "E.INV.1")  # i disinvestimenti non contano
    v = servizi.verifica_modello_e(e2026)
    assert v["ammesso"] and v["entrate_prec"] == D("59000")
    servizi.scegli_modello_rendiconto(e2026, "E", tesoriere, annotazione=" Attività secondarie. ")
    e2026.refresh_from_db()
    assert e2026.modello_rendiconto == "E"
    assert e2026.annotazione_attivita_diverse == "Attività secondarie."
    assert EventoAudit.objects.filter(dettagli__modello_rendiconto="E").exists()
    mov(tesoriere, 2025, "entrata", "1500", "E.C.1")
    assert not servizi.verifica_modello_e(e2026)["ammesso"]
    with pytest.raises(ValidationError, match="superano 60.000"):
        servizi.scegli_modello_rendiconto(e2026, "E", tesoriere)
    with pytest.raises(ValidationError):
        servizi.scegli_modello_rendiconto(e2026, "X", tesoriere)


def test_pagina_pdf_e_csv(client, tesoriere):
    e = servizi.apri_esercizio(2026, tesoriere)
    mov(tesoriere, 2026, "entrata", "1000", "E.A.1")
    mov(tesoriere, 2026, "uscita", "300", "U.A.2")
    mov(tesoriere, 2026, "entrata", "200", "E.B.1")
    mov(tesoriere, 2026, "uscita", "50", "U.IMP.1")
    client.force_login(tesoriere)
    url = reverse("tesoreria:rendiconto", args=[2026])
    r = client.post(reverse("tesoreria:rendiconto_modello", args=[2026]),
                    {"modello_rendiconto": "E", "annotazione_attivita_diverse": ""})  # fmt: skip
    assert r.status_code == 302
    e.refresh_from_db()
    assert e.modello_rendiconto == "E"
    pagina = client.get(url).content.decode()
    assert (
        "in forma aggregata" in pagina and "A) Entrate da attività di interesse generale" in pagina
    )
    assert "art. 13 c. 6 CTS" in pagina  # sezione B senza annotazione: avviso
    assert "Entrate da quote associative" not in pagina  # niente voci di dettaglio
    assert "Entrate da quote associative" in client.get(url + "?modello=D").content.decode()
    r = client.get(url + "?formato=pdf")
    assert r.status_code == 200 and "aggregato" in r["Content-Disposition"]
    righe = client.get(url + "?formato=csv").content.decode("utf-8-sig").splitlines()
    assert "A;entrate;A) Entrate da attività di interesse generale;1000,00;0,00" in righe
    assert "IMP;uscite;Imposte;50,00;0,00" in righe
    ctx = client.get(url).context
    assert ctx["avanzo_complessivo"] == D("850")


def test_solo_chi_chiude_gli_esercizi(client, crea_utente, tesoriere):
    servizi.apri_esercizio(2026, tesoriere)
    lettore = crea_utente("segretario", ruoli=["Segretario"])
    client.force_login(lettore)
    r = client.post(
        reverse("tesoreria:rendiconto_modello", args=[2026]), {"modello_rendiconto": "E"}
    )
    assert r.status_code == 403
