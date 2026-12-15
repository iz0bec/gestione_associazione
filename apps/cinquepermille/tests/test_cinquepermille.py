"""
******************************************************
* Progetto:    Gestione Associazione
* Autore:      Bartolomeo Santoro aka IZ0BEC
* Email:       info@iz0bec.info
* Descrizione: Test del cinque per mille: modulo spento di base, imputazione delle spese con le
*              regole (periodo, contanti per 4.2/4.3, promozione, residuo), accantonamento con
*              delibera, controlli, scadenze, redazione con protocollo, PDF e pagina pubblica.
* Licenza:     CC0 1.0 Universal (pubblico dominio)
* SPDX-License-Identifier: CC0-1.0
******************************************************
"""

from datetime import date
from decimal import Decimal

import pytest
from django.urls import reverse

from apps.cinquepermille import servizi
from apps.cinquepermille.forms import ContributoForm
from apps.cinquepermille.servizi import OperazioneNonValida
from apps.core.models import Organizzazione
from apps.tesoreria import servizi as tesoreria
from apps.tesoreria.models import Conto, Voce

pytestmark = pytest.mark.django_db
ANNO = date.today().year
D = Decimal


@pytest.fixture(autouse=True)
def media(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path


@pytest.fixture
def tesoriere(crea_utente):
    Organizzazione.objects.update(moduli_spenti=[])
    u = crea_utente("tesoriere", ruoli=["Tesoriere"])
    tesoreria.apri_esercizio(ANNO, u)
    return u


def _mov(utente, tipo, importo, conto, codice, mese=3, descrizione=""):
    return tesoreria.registra_movimento(
        {"data": date(ANNO, mese, 10), "tipo": tipo, "importo": D(importo),
         "conto": Conto.objects.get(nome=conto), "voce": Voce.objects.get(codice=codice),
         "descrizione": descrizione or f"{tipo} {importo}"},
        utente,
    )  # fmt: skip


def _contributo(utente, incasso, **campi):
    form = ContributoForm({"anno": ANNO - 2, "importo": "1000", "scelte": "42",
                           "data_percezione": date(ANNO, 2, 1), "movimento": incasso.pk,
                           "accantonamento": "0", **campi})  # fmt: skip
    assert form.is_valid(), form.errors
    return servizi.salva_contributo(form, utente)


def test_modulo_spento_di_base(client, crea_utente):
    assert not servizi.attivo()
    client.force_login(crea_utente("t2", ruoli=["Tesoriere"]))
    assert client.get(reverse("cinquepermille:elenco")).status_code == 403
    assert client.get(reverse("cinque_per_mille_pubblico")).status_code == 404


def test_rendiconto_completo(client, tesoriere, crea_utente):
    incasso = _mov(tesoriere, "entrata", "1000", "Banca", "E.A.5", mese=2)
    c = _contributo(tesoriere, incasso, accantonamento="300",
                    finalita_accantonamento="Restauro del labaro", delibera_testo="Delibera CD 3/2026",
                    pubblico="on")  # fmt: skip
    affitto = _mov(tesoriere, "uscita", "500", "Banca", "U.E.3", descrizione="Affitto sede")
    contanti = _mov(tesoriere, "uscita", "100", "Cassa", "U.A.5", descrizione="Contributo sezione")
    volantini = _mov(tesoriere, "uscita", "50", "Banca", "U.E.2",
                     descrizione="Volantini per il 5 per mille")  # fmt: skip
    prima = tesoreria.registra_movimento(
        {"data": date(ANNO, 1, 5), "tipo": "uscita", "importo": D("80"),
         "conto": Conto.objects.get(nome="Banca"), "voce": Voce.objects.get(codice="U.E.2"),
         "descrizione": "Spesa di gennaio"}, tesoriere,
    )  # fmt: skip

    with pytest.raises(OperazioneNonValida, match="contanti"):
        servizi.imputa(c, tesoriere, movimento=contanti, macrovoce="4.2")
    with pytest.raises(OperazioneNonValida, match="promuovere"):
        servizi.imputa(c, tesoriere, movimento=volantini, macrovoce="3")
    with pytest.raises(OperazioneNonValida, match="fuori dal periodo"):
        servizi.imputa(c, tesoriere, movimento=prima, macrovoce="3")
    servizi.imputa(c, tesoriere, movimento=affitto, macrovoce="2", importo=D("400"))
    with pytest.raises(OperazioneNonValida, match="al massimo 100"):
        servizi.imputa(c, tesoriere, movimento=affitto, macrovoce="2", importo=D("150"))
    assert [m.pk for m in servizi.candidati(c) if m.pk == affitto.pk]  # restano 100 €

    avvisi = servizi.controlli(c)
    assert any(b and "300" in t for b, t in avvisi)  # 1000 - 400 - 300
    client.force_login(tesoriere)
    r = client.post(reverse("cinquepermille:azione", args=[c.pk]),
                    {"azione": "imputa", "movimento": contanti.pk, "macrovoce": "4.5"})  # fmt: skip
    assert r.status_code == 302
    servizi.imputa(c, tesoriere, movimento=affitto, macrovoce="2")  # il residuo di 100
    dati = servizi.rendiconto(c)
    assert (
        dati["speso"] == D("600") and dati["totale"] == D("900") and dati["da_imputare"] == D("100")
    )
    servizi.imputa(c, tesoriere, movimento=_mov(tesoriere, "uscita", "100", "Banca", "U.A.2",
                                                 mese=4), macrovoce="3")  # fmt: skip
    assert not [t for b, t in servizi.controlli(c) if b]

    nomi = [n for n, _, _ in servizi.scadenze(c)]
    assert nomi[0].startswith("Redazione") and any("accantonamento" in n for n in nomi)
    assert not any("Trasmissione" in n for n in nomi)  # sotto 20.000 €

    pagina = client.get(c.get_absolute_url()).content.decode()
    assert "2. Spese di funzionamento" in pagina and "Restauro del labaro" in pagina
    for doc in ("rendiconto", "giustificativi", "accantonamento"):
        r = client.get(reverse("cinquepermille:pdf", args=[c.pk, doc]))
        assert r.status_code == 200 and r["Content-Type"] == "application/pdf"
    r = client.post(reverse("cinquepermille:relazione", args=[c.pk]),
                    {"m_2": "Affitto della sede sociale.", "generale": "Attività 2026."})  # fmt: skip
    assert r.status_code == 302
    c.refresh_from_db()
    assert c.relazione == {"2": "Affitto della sede sociale."}

    prot = crea_utente("prot", ruoli=["Tesoriere", "Addetto protocollo"])
    servizi.segna_redatto(c, prot, protocolla=True)
    c.refresh_from_db()
    assert c.redatto_il == date.today() and c.protocollo_id
    pubblica = client.get(reverse("cinque_per_mille_pubblico")).content.decode()
    assert "Affitto della sede sociale." in pubblica and "Restauro del labaro" in pubblica


def test_accantonamento_senza_delibera_e_soglia(tesoriere):
    incasso = _mov(tesoriere, "entrata", "25000", "Banca", "E.A.5", mese=2)
    c = _contributo(tesoriere, incasso, importo="25000", accantonamento="25000",
                    finalita_accantonamento="Sede nuova")  # fmt: skip
    assert any(b and "delibera" in t for b, t in servizi.controlli(c))
    with pytest.raises(OperazioneNonValida):
        servizi.segna_redatto(c, tesoriere)
    nomi = [n for n, _, _ in servizi.scadenze(c)]
    assert any("Trasmissione" in n for n in nomi) and any("Pubblicazione" in n for n in nomi)
