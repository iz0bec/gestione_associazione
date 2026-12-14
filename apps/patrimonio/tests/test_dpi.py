# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Test dei dispositivi di protezione individuale: scheda, stato (scaduto, verifica
# *              da fare, da riparare, fuori uso), consegne con pezzi e addestramento, restituzioni,
# *              uscita bloccata, pagine, ricevuta, registro, calendario e permessi.
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from apps.anagrafica.models import Soggetto
from apps.patrimonio import dpi, servizi
from apps.patrimonio.forms import BeneForm, SchedaDPIForm
from apps.patrimonio.models import Bene, CategoriaBene
from apps.volontariato import qualifiche
from apps.volontariato import servizi as volontariato
from apps.volontariato.models import TipoQualifica

pytestmark = pytest.mark.django_db
OGGI = date.today()


@pytest.fixture(autouse=True)
def cartella_media(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path


@pytest.fixture
def segr(crea_utente):
    return crea_utente("segr", ruoli=["Segretario"])


def _dpi(utente, nome="Imbracatura anticaduta", quantita=1, **scheda):
    categoria = CategoriaBene.objects.get(dpi=True)
    form = BeneForm({"nome": nome, "categoria": categoria.pk, "quantita": quantita,
                     "conservazione": "buono", "acquisizione": "acquisto",
                     "data_acquisizione": OGGI - timedelta(days=30),
                     "valore_acquisizione": "120"})  # fmt: skip
    assert form.is_valid(), form.errors
    b = servizi.salva_bene(form, utente)
    dati = {"categoria_dpi": "III", **scheda}
    f = SchedaDPIForm(dati, instance=dpi.scheda(b))
    assert f.is_valid(), f.errors
    dpi.salva_scheda(f, utente)
    return Bene.objects.get(pk=b.pk)


def _persona(utente, cognome="Bianchi"):
    s = Soggetto.objects.create(cognome=cognome, nome="Anna")
    volontariato.iscrivi(s, utente)
    return s


def test_categoria_iniziale_e_stati(segr):
    assert CategoriaBene.objects.filter(dpi=True).count() == 1
    b = _dpi(segr, verifica_mesi=12)
    assert dpi.stato_di(b)[0] == dpi.Stato.IDONEO
    # prossima verifica dall'acquisizione: fra 11 mesi
    assert dpi.stato_di(b)[2] > OGGI
    assert dpi.stato_di(b, OGGI + timedelta(days=340))[0] == dpi.Stato.DA_VERIFICARE
    assert dpi.stato_di(b, OGGI + timedelta(days=300))[0] == dpi.Stato.IN_SCADENZA
    scaduto = _dpi(segr, "Casco", scadenza=OGGI - timedelta(days=1))
    assert dpi.stato_di(scaduto)[0] == dpi.Stato.SCADUTO
    dpi.registra_verifica(b, segr, data=OGGI, esito="riparare", eseguita_da="Ditta Rossi")
    assert dpi.stato_di(b)[0] == dpi.Stato.DA_RIPARARE
    dpi.registra_verifica(b, segr, data=OGGI, esito="idoneo", eseguita_da="Mario, formato",
                          documento=SimpleUploadedFile("verbale.pdf", b"%PDF-1.4 v"))  # fmt: skip
    assert dpi.stato_di(b)[0] == dpi.Stato.IDONEO
    with pytest.raises(ValidationError, match="chi ha fatto"):
        dpi.registra_verifica(b, segr, data=OGGI, esito="idoneo", eseguita_da=" ")


def test_consegne_pezzi_addestramento_e_uscita(segr):
    blsd = TipoQualifica.objects.get(nome="Antincendio (rischio basso)")
    b = _dpi(segr, "Giacca alta visibilità", quantita=2, qualifica_richiesta=blsd.pk)
    anna, marco, rita = _persona(segr), _persona(segr, "Verdi"), _persona(segr, "Neri")
    c, avviso = dpi.consegna(b, anna, segr, note="taglia M")
    assert "non ha la qualifica valida richiesta" in avviso
    qualifiche.registra_qualifica(marco, blsd, OGGI - timedelta(days=10), segr)
    _c2, avviso = dpi.consegna(b, marco, segr)
    assert avviso is None and dpi.disponibili(b) == 0
    with pytest.raises(ValidationError, match="già consegnati"):
        dpi.consegna(b, rita, segr)
    with pytest.raises(ValidationError, match="ha già un pezzo"):
        dpi.consegna(b, anna, segr)
    assert [x.bene for x in dpi.consegnati_a(anna)] == [b]
    with pytest.raises(ValidationError, match="ancora consegnato"):
        servizi.registra_uscita(b, segr, tipo="dismissione", data=OGGI, motivo="Usurata")
    dpi.restituisci(c, segr, note="da lavare")
    with pytest.raises(ValidationError, match="già stato restituito"):
        dpi.restituisci(c, segr)
    dpi.consegna(b, rita, segr)
    # un DPI non idoneo non si consegna
    dpi.registra_verifica(b, segr, data=OGGI, esito="fuori_uso", eseguita_da="Ditta")
    with pytest.raises(ValidationError, match="fuori uso"):
        dpi.consegna(b, anna, segr)


def test_pagine_ricevuta_registro_calendario_permessi(client, segr, crea_utente):
    from apps.calendario import servizi as calendario

    b = _dpi(segr, verifica_mesi=12, scadenza=OGGI + timedelta(days=20), norma="EN 361")
    anna = _persona(segr)
    client.force_login(segr)
    pagina = client.get(b.get_absolute_url()).content.decode()
    assert "Dispositivo di protezione individuale" in pagina and "in scadenza" in pagina
    r = client.post(reverse("patrimonio:dpi_consegna", args=[b.pk]), {
        "cons-soggetto": anna.pk, "cons-data": OGGI.isoformat(), "cons-note": "taglia L",
    })  # fmt: skip
    assert r.status_code == 302
    c = dpi.consegne_in_corso(b).get()
    r = client.get(reverse("patrimonio:dpi_ricevuta", args=[c.pk]))
    assert r.status_code == 200 and r["Content-Type"] == "application/pdf"
    r = client.post(reverse("patrimonio:dpi_verifica", args=[b.pk]), {
        "ver-data": OGGI.isoformat(), "ver-esito": "idoneo", "ver-eseguita_da": "Ditta Rossi",
        "ver-file_documento": SimpleUploadedFile("v.pdf", b"%PDF-1.4 v"),
    })  # fmt: skip
    v = b.verifiche_dpi.get()
    assert r.status_code == 302 and v.nome_documento == "v.pdf"
    r = client.get(reverse("patrimonio:dpi_documento", args=[v.pk]))
    assert r["Content-Security-Policy"] == "default-src 'none'; sandbox"
    assert client.get(reverse("patrimonio:dpi_registro", args=[b.pk]))["Content-Type"] == (
        "application/pdf"
    )
    r = client.post(reverse("patrimonio:dpi_restituzione", args=[c.pk]), {
        f"rest{c.pk}-data": OGGI.isoformat(), f"rest{c.pk}-note": "integro",
    })  # fmt: skip
    c.refresh_from_db()
    assert r.status_code == 302 and c.restituito_il == OGGI and c.note_restituzione == "integro"
    elenco = client.get(reverse("patrimonio:dpi")).content.decode()
    assert b.codice in elenco
    csv = client.get(reverse("patrimonio:dpi") + "?vista=tutti&formato=csv").content.decode(
        "utf-8-sig"
    )
    assert "EN 361" in csv
    assert (
        client.get(reverse("patrimonio:dpi") + "?formato=pdf")["Content-Type"] == "application/pdf"
    )
    r = client.post(reverse("patrimonio:dpi_scheda", args=[b.pk]), {
        "categoria_dpi": "III", "norma": "EN 361", "verifica_mesi": 12, "taglia": "",
        "numero_serie": "AB12", "scadenza": (OGGI + timedelta(days=20)).isoformat(),
        "file_istruzioni": SimpleUploadedFile("nota.pdf", b"%PDF-1.4 n"),
    })  # fmt: skip
    assert r.status_code == 302 and dpi.scheda(b).nome_istruzioni == "nota.pdf"
    assert client.get(reverse("patrimonio:dpi_istruzioni", args=[b.pk])).status_code == 200
    voci = calendario.eventi(segr, dal=OGGI, al=OGGI + timedelta(days=30))
    assert any(e.uid == f"dpi-scadenza-{b.pk}" for e in voci)
    # un bene che non è un DPI non ha le pagine dei DPI
    labaro = Bene.objects.create(
        numero=999, nome="Labaro", categoria=CategoriaBene.objects.filter(dpi=False).first(),
        valore=Decimal("0"), valore_acquisizione=Decimal("0"), creato_da=segr, modificato_da=segr,
    )  # fmt: skip
    assert client.get(reverse("patrimonio:dpi_scheda", args=[labaro.pk])).status_code == 404
    client.force_login(crea_utente("estraneo"))
    assert client.get(reverse("patrimonio:dpi")).status_code == 403
    assert client.post(reverse("patrimonio:dpi_consegna", args=[b.pk])).status_code == 403


def test_presidente_consegna_dpi_ma_non_presta(client, segr, crea_utente):
    pres = crea_utente("pres", ruoli=["Presidente"])
    assert pres.has_perm("patrimonio.gestisci_dpi") and pres.has_perm("patrimonio.forza_dpi")
    assert not pres.has_perm("patrimonio.movimenta_bene")
    casco = _dpi(segr, "Casco", quantita=2, scadenza=OGGI - timedelta(days=1))
    s = _persona(segr)
    client.force_login(pres)
    pagina = client.get(casco.get_absolute_url()).content.decode()
    assert 'data-bs-target="#consegna-dpi"' in pagina
    assert "Forza la consegna: motivazione" in pagina
    assert 'data-bs-target="#uscita"' not in pagina
    url = reverse("patrimonio:dpi_consegna", args=[casco.pk])
    client.post(url, {"cons-soggetto": s.pk, "cons-data": OGGI, "cons-forza": "Unico disponibile"})
    c = casco.consegne_dpi.get()
    assert c.forzata_da == pres and "Unico disponibile" in c.motivo_forzatura
    assert client.post(reverse("patrimonio:uscita", args=[casco.pk]), {}).status_code == 403
