# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Test dei mandati di pagamento con doppia firma: emissione numerata, PDF,
# *              copia firmata (due firme digitali o a mano), pagamento in prima nota, mandato
# *              a posteriori, annullamento, importo in lettere, pagine e permessi.
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from apps.anagrafica.models import Soggetto
from apps.core.models import Organizzazione
from apps.organi.models import Carica, Organo
from apps.tesoreria import mandati, servizi
from apps.tesoreria.models import Conto, Mandato, Movimento, Voce
from apps.tesoreria.servizi import OperazioneNonValida

pytestmark = pytest.mark.django_db
OGGI = date.today()
D = Decimal


@pytest.fixture(autouse=True)
def ambiente(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    Organizzazione.objects.update_or_create(
        pk=1, defaults={"denominazione": "ANCR Prova", "comune": "Potenza",
                        "mandati_pagamento": True},
    )  # fmt: skip
    cd = Organo.objects.get(sigla="CD", sezione__isnull=True)
    for ruolo, cognome in (("presidente", "Rossi"), ("tesoriere", "Bianchi")):
        Carica.objects.create(organo=cd, ruolo=ruolo, dal=OGGI - timedelta(days=400),
                              soggetto=Soggetto.objects.create(cognome=cognome, nome="Anna"))  # fmt: skip


@pytest.fixture
def tesoriere(crea_utente):
    u = crea_utente("tesoriere", ruoli=["Tesoriere"])
    servizi.apri_esercizio(OGGI.year, u)
    return u


def _dati(**extra):
    return {
        "data": OGGI, "nominativo": "Fioreria Lucana", "codice_fiscale": "01234567890",
        "importo": D("123.45"), "modalita": "bonifico", "riferimento": "IT60X0542811101000000123456",
        "causale": "Corona per il 4 novembre", "documento": "fattura n. 7/2026",
        "voce": Voce.objects.filter(tipo="uscita", padre__isnull=True).first(),
        "conto": Conto.objects.get(nome="Banca"), **extra,
    }  # fmt: skip


def _pdf_firmato(m, *firmatari):
    from apps.protocollo.tests.test_firme_digitali import Firmatario

    pdf = mandati.pdf(m)
    for i, (cn, cf) in enumerate(firmatari):
        pdf = Firmatario(cn=cn, cf=cf).pades(pdf, campo=f"Firma{i}")
    return SimpleUploadedFile("mandato.pdf", pdf, content_type="application/pdf")


def test_emissione_numerata_con_firmatari(tesoriere):
    m1 = mandati.emetti(_dati(), tesoriere)
    m2 = mandati.emetti(_dati(importo=D("10")), tesoriere)
    assert (m1.anno, m1.numero, m2.numero) == (OGGI.year, 1, 2)
    assert "Rossi" in m1.firmatari and "Bianchi" in m1.firmatari
    assert m1.stato == "da_firmare" and not mandati.avvisi_firme()
    assert mandati.pdf(m1).startswith(b"%PDF")
    with pytest.raises(OperazioneNonValida, match="voce di uscita"):
        mandati.emetti(_dati(voce=Voce.objects.filter(tipo="entrata").first()), tesoriere)


def test_firma_digitale_doppia_e_pagamento(tesoriere):
    m = mandati.emetti(_dati(), tesoriere)
    with pytest.raises(OperazioneNonValida, match="firmato da entrambi"):
        mandati.paga(m, tesoriere, data=OGGI)
    with pytest.raises(OperazioneNonValida, match="una sola"):
        mandati.carica_firmato(m, _pdf_firmato(m, ("Anna Rossi", "RSSNNA80A41H501X")),
                               tesoriere)  # fmt: skip
    m = mandati.carica_firmato(
        m,
        _pdf_firmato(m, ("Anna Rossi", "RSSNNA80A41H501X"), ("Anna Bianchi", "BNCNNA80A41H501Y")),
        tesoriere,
    )
    assert m.stato == "firmato" and len(m.firma["firme"]) == 2
    with pytest.raises(OperazioneNonValida, match="già stato caricato"):
        mandati.carica_firmato(m, SimpleUploadedFile("x.pdf", b"%PDF-1.4"), tesoriere,
                               autografa=True)  # fmt: skip
    with pytest.raises(OperazioneNonValida, match="precedere"):
        mandati.paga(m, tesoriere, data=OGGI - timedelta(days=1))
    m = mandati.paga(m, tesoriere, data=OGGI)
    mov = m.movimento
    assert m.stato == "pagato" and mov.tipo == "uscita" and mov.importo == D("123.45")
    assert mov.documento.startswith(f"mandato n. {m.codice}") and mov.conto.nome == "Banca"
    with pytest.raises(OperazioneNonValida, match="già pagato"):
        mandati.paga(m, tesoriere, data=OGGI)
    with pytest.raises(OperazioneNonValida, match="annullare prima il movimento"):
        mandati.annulla(m, tesoriere, "Errore")
    servizi.annulla_movimento(mov, tesoriere, "Bonifico respinto")
    assert mandati.annulla(m, tesoriere, "Bonifico respinto").stato == "annullato"


def test_firma_autografa_e_senza_firme(tesoriere):
    m = mandati.emetti(_dati(), tesoriere)
    with pytest.raises(OperazioneNonValida, match="firmato a mano"):
        mandati.carica_firmato(m, SimpleUploadedFile("scansione.pdf", mandati.pdf(m)), tesoriere)
    m = mandati.carica_firmato(m, SimpleUploadedFile("scansione.pdf", b"%PDF-1.4 scansione"),
                               tesoriere, autografa=True)  # fmt: skip
    assert m.firma == {"autografa": True} and m.impronta and m.stato == "firmato"


def test_a_posteriori_e_uscite_senza_mandato(tesoriere):
    e = servizi.esercizio_di(OGGI)
    uscita = servizi.registra_movimento({
        "data": OGGI, "tipo": "uscita", "conto": Conto.objects.get(nome="Cassa"),
        "importo": D("80"), "voce": Voce.objects.filter(tipo="uscita").first(),
        "descrizione": "Pranzo del consiglio a Roma", "controparte_testo": "Trattoria Roma",
    }, tesoriere)  # fmt: skip
    assert list(mandati.uscite_senza_mandato(e)) == [uscita]
    m = mandati.a_posteriori(uscita, tesoriere)
    assert m.a_posteriori and m.stato == "pagato_da_firmare" and m.modalita == "contanti"
    assert m.nominativo == "Trattoria Roma" and not mandati.uscite_senza_mandato(e).exists()
    with pytest.raises(OperazioneNonValida, match="già un mandato"):
        mandati.a_posteriori(uscita, tesoriere)
    mandati.annulla(m, tesoriere, "Importo sbagliato")
    assert list(mandati.uscite_senza_mandato(e)) == [uscita]
    m2 = mandati.a_posteriori(uscita, tesoriere)
    m2 = mandati.carica_firmato(m2, SimpleUploadedFile("m.pdf", b"%PDF-1.4"), tesoriere,
                                autografa=True)  # fmt: skip
    assert m2.stato == "pagato" and m2.numero == m.numero + 1


def test_avvisi_se_firma_una_persona_sola(tesoriere):
    Carica.objects.filter(ruolo="tesoriere").delete()
    Organizzazione.objects.filter(pk=1).update(mandato_firma_2="tesoriere")
    assert any("tesoriere" in a.lower() for a in mandati.avvisi_firme())
    Organizzazione.objects.filter(pk=1).update(mandato_firma_2="presidente")
    assert any("stessa persona" in a for a in mandati.avvisi_firme())


def test_importo_in_lettere():
    assert mandati.in_lettere(D("123.45")) == "centoventitré/45"
    assert mandati.in_lettere(D("1081")) == "milleottantuno/00"
    assert mandati.in_lettere(D("21000.5")) == "ventunomila/50"


def test_pagine_e_permessi(tesoriere, crea_utente, client):
    m = mandati.emetti(_dati(), tesoriere)
    client.force_login(tesoriere)
    assert "Mandati di pagamento" in client.get(reverse("tesoreria:cruscotto")).content.decode()
    elenco = client.get(reverse("tesoreria:mandati")).content.decode()
    assert m.codice in elenco and "Fioreria Lucana" in elenco
    assert "Carica il mandato firmato" in client.get(m.get_absolute_url()).content.decode()
    pdf = client.get(reverse("tesoreria:mandato_pdf", args=[m.pk]))
    assert pdf["Content-Type"] == "application/pdf"
    r = client.post(reverse("tesoreria:mandato_nuovo"), {
        "data": OGGI.isoformat(), "nominativo": "Tipografia", "importo": "50", "modalita": "contanti",
        "causale": "Manifesti", "voce": _dati()["voce"].pk, "conto": Conto.objects.get(nome="Cassa").pk,
    })  # fmt: skip
    nuovo = Mandato.objects.get(nominativo="Tipografia")
    assert r.status_code == 302 and nuovo.numero == 2
    client.post(reverse("tesoreria:mandato_firmato", args=[nuovo.pk]),
                {"file": SimpleUploadedFile("s.pdf", b"%PDF-1.4"), "autografa": "on"})  # fmt: skip
    client.post(reverse("tesoreria:mandato_paga", args=[nuovo.pk]), {"data": OGGI.isoformat()})
    nuovo.refresh_from_db()
    assert nuovo.stato == "pagato"
    scarico = client.get(reverse("tesoreria:mandato_firmato", args=[nuovo.pk]))
    assert "sandbox" in scarico["Content-Security-Policy"]
    uscita = Movimento.objects.create(
        esercizio=servizi.esercizio_di(OGGI),
        numero=99,
        data=OGGI,
        tipo="uscita",
        conto=Conto.objects.get(nome="Cassa"),
        importo=D("5"),
        voce=_dati()["voce"],
        descrizione="Francobolli",
    )
    assert "Mandato a posteriori" in client.get(uscita.get_absolute_url()).content.decode()
    # chi consulta soltanto non emette, non carica e non paga
    lettore = crea_utente("revisore", ruoli=["Revisore"])
    client.force_login(lettore)
    assert client.get(m.get_absolute_url()).status_code == 200
    assert client.get(reverse("tesoreria:mandato_nuovo")).status_code == 403
    assert client.post(reverse("tesoreria:mandato_paga", args=[m.pk]), {}).status_code == 403
    assert client.post(reverse("tesoreria:mandato_firmato", args=[m.pk]), {}).status_code == 403
    # senza l'opzione: niente collegamento nel cruscotto né mandato a posteriori
    Organizzazione.objects.filter(pk=1).update(mandati_pagamento=False)
    client.force_login(tesoriere)
    assert "Mandati di pagamento" not in client.get(reverse("tesoreria:cruscotto")).content.decode()
    assert "Mandato a posteriori" not in client.get(uscita.get_absolute_url()).content.decode()
