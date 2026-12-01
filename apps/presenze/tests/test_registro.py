# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Test del registro delle presenze: provenienza di entrata e uscita (lettore, banco
# *              della segreteria, correzione), formati cronologico, per persona e griglia, PDF, CSV,
# *              incomplete, permessi
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from apps.anagrafica.models import Soggetto
from apps.api.models import ClienteApi
from apps.presenze import registro, servizi
from apps.presenze.models import Postazione, Presenza, Timbratura
from apps.soci.models import Sezione

pytestmark = pytest.mark.django_db


@pytest.fixture
def scena(crea_utente):
    segr = crea_utente("segr", ruoli=["Segretario"], first_name="Sara", last_name="Bianchi")
    lettore = ClienteApi.objects.create(nome="Terminale ingresso", tipo="integrazione",
                                        origine="invito_nostro")  # fmt: skip
    ingresso = Postazione.objects.create(codice="ingresso", nome="Ingresso della sede",
                                         sezione=Sezione.predefinita(), cliente_api=lettore)  # fmt: skip
    mario = Soggetto.objects.create(cognome="Rossi", nome="Mario")
    anna = Soggetto.objects.create(cognome="Verdi", nome="Anna")
    oggi = timezone.localtime().replace(hour=9, minute=0, second=0, microsecond=0)
    if oggi > timezone.now():
        oggi -= timedelta(days=1)
    # Mario: entra dal lettore, esce dal banco della segreteria
    servizi.timbra(mario, oggi, postazione=ingresso, origine=Timbratura.Origine.LETTORE,
                   cliente_api=lettore, id_locale="lettura-0001")  # fmt: skip
    servizi.timbra(mario, oggi + timedelta(hours=3), verso="uscita", utente=segr)
    # Anna: entra dal banco, dimentica l'uscita; poi la segreteria corregge
    _, p_anna, _ = servizi.timbra(anna, oggi + timedelta(minutes=30), utente=segr)
    return {"segr": segr, "mario": mario, "anna": anna, "p_anna": p_anna, "oggi": oggi}


def test_provenienza(scena):
    p = Presenza.objects.get(soggetto=scena["mario"])
    assert registro.provenienza(p, p.timbratura_entrata, p.entrata) == (
        "lettore «Terminale ingresso» · Ingresso della sede"
    )
    assert registro.provenienza(p, p.timbratura_uscita, p.uscita) == (
        "banco della segreteria (Sara Bianchi)"
    )
    pa = scena["p_anna"]
    servizi.correggi(pa, scena["segr"], entrata=pa.entrata, uscita=pa.entrata + timedelta(hours=2),
                     nota="Uscita dimenticata")  # fmt: skip
    pa.refresh_from_db()
    assert registro.provenienza(pa, pa.timbratura_entrata, pa.entrata).startswith("banco della")
    assert registro.provenienza(pa, pa.timbratura_uscita, pa.uscita) == "correzione di Sara Bianchi"


def test_pagina_formati_pdf_e_csv(client, scena):
    client.force_login(scena["segr"])
    giorno = scena["oggi"].date().isoformat()
    base = {"dal": giorno, "al": giorno}
    r = client.get(reverse("presenze:registro"), {**base, "formato": "cronologico"})
    testo = r.content.decode()
    assert r.status_code == 200 and "lettore «Terminale ingresso»" in testo
    assert "banco della segreteria (Sara Bianchi)" in testo
    assert "1 presenza incompleta" in testo  # Anna senza uscita
    r = client.get(reverse("presenze:registro"), {**base, "formato": "persona"})
    assert "Rossi Mario" in r.content.decode() and "· 3 ore" in r.content.decode()
    r = client.get(reverse("presenze:registro"), {**base, "formato": "griglia"})
    assert "griglia-presenze" in r.content.decode()
    pdf = client.get(
        reverse("presenze:registro"), {**base, "formato": "cronologico", "uscita": "pdf"}
    )
    assert pdf["Content-Type"] == "application/pdf" and pdf.content.startswith(b"%PDF")
    csv = client.get(reverse("presenze:registro"), {**base, "formato": "persona", "uscita": "csv"})
    contenuto = csv.content.decode("utf-8-sig")
    assert (
        csv["Content-Disposition"].startswith("attachment")
        and "sandbox" in csv["Content-Security-Policy"]
    )
    assert contenuto.splitlines()[0].startswith("giorno;persona;entrata;uscita;ore;entrata da")
    assert "lettore «Terminale ingresso» · Ingresso della sede" in contenuto
    from apps.core.models import EventoAudit

    assert (
        EventoAudit.objects.filter(
            oggetto_descrizione__startswith="Registro delle presenze"
        ).count()
        == 2
    )


def test_griglia_solo_un_mese_e_permessi(client, scena, crea_utente):
    client.force_login(scena["segr"])
    r = client.get(reverse("presenze:registro"),
                   {"dal": "2026-01-01", "al": "2026-02-10", "formato": "griglia"})  # fmt: skip
    assert "stesso mese" in r.content.decode()
    client.force_login(crea_utente("cons", ruoli=["Consigliere"]))
    assert client.get(reverse("presenze:registro")).status_code == 200
    client.force_login(crea_utente("prot", ruoli=["Addetto protocollo"]))
    assert client.get(reverse("presenze:registro")).status_code == 403
