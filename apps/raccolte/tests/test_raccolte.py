"""
******************************************************
* Progetto:    Gestione Associazione
* Autore:      Bartolomeo Santoro aka IZ0BEC
* Email:       info@iz0bec.info
* Descrizione: Test delle raccolte fondi: modulo spento di base, attribuzione dei movimenti con
*              la voce dello schema, beni in natura, rendiconto (Allegato 1), tracciabilità,
*              controlli, chiusura con protocollo, riapertura, PDF.
* Licenza:     CC0 1.0 Universal (pubblico dominio)
* SPDX-License-Identifier: CC0-1.0
******************************************************
"""

from datetime import date
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.urls import reverse

from apps.core.models import Organizzazione
from apps.raccolte import servizi
from apps.raccolte.forms import RaccoltaForm
from apps.raccolte.servizi import OperazioneNonValida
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


def _mov(utente, tipo, importo, conto, codice, giorno=8, descrizione=""):
    return tesoreria.registra_movimento(
        {"data": date(ANNO, 11, giorno), "tipo": tipo, "importo": D(importo),
         "conto": Conto.objects.get(nome=conto), "voce": Voce.objects.get(codice=codice),
         "descrizione": descrizione or f"{tipo} {importo}"},
        utente,
    )  # fmt: skip


def _raccolta(utente, **campi):
    dati = {"nome": "Coccarde del 4 Novembre", "tipo": "occasionale",
            "occasione": "Giornata dell'Unità nazionale e delle Forze armate",
            "dal": date(ANNO, 11, 1), "al": date(ANNO, 11, 4),
            "finalita": "Restauro del monumento ai caduti", **campi}  # fmt: skip
    form = RaccoltaForm(dati)
    assert form.is_valid(), form.errors
    return servizi.salva_raccolta(form, utente)


def test_modulo_spento_di_base(client, crea_utente):
    u = crea_utente("t2", ruoli=["Tesoriere"])
    assert not servizi.attivo()
    client.force_login(u)
    assert client.get(reverse("raccolte:elenco")).status_code == 403


def test_rendiconto_completo(client, tesoriere, crea_utente):
    offerte_cassa = _mov(tesoriere, "entrata", "300", "Cassa", "E.C.2", descrizione="Offerte")
    offerte_banca = _mov(tesoriere, "entrata", "200", "Banca", "E.C.2", descrizione="Bonifici")
    coccarde = _mov(tesoriere, "uscita", "120", "Banca", "U.C.2", descrizione="Coccarde")
    stand = _mov(tesoriere, "uscita", "50", "Cassa", "U.E.3", descrizione="Noleggio gazebo")
    r = _raccolta(tesoriere, attivita="Tutela del patrimonio storico (art. 5 c. 1 lett. f)",
                  costi="200 coccarde a 0,60 €; gazebo")  # fmt: skip
    assert servizi.non_attribuiti(ANNO) == [offerte_cassa, offerte_banca, coccarde]
    consigliati, altri = servizi.candidati(r)
    assert {m.pk for m in consigliati} == {offerte_cassa.pk, offerte_banca.pk, coccarde.pk}
    assert [m.voce_proposta for m in altri if m.pk == stand.pk] == ["noleggi"]

    # un'uscita non può andare nei proventi
    with pytest.raises(OperazioneNonValida, match="onere"):
        servizi.attribuisci(r, [(coccarde, "liberalita")], tesoriere)
    client.force_login(tesoriere)
    risposta = client.post(reverse("raccolte:azione", args=[r.pk]), {
        "azione": "attribuisci", "movimento": [offerte_cassa.pk, offerte_banca.pk, coccarde.pk, stand.pk],
        f"voce_{coccarde.pk}": "beni", f"voce_{stand.pk}": "noleggi",
    })  # fmt: skip
    assert risposta.status_code == 302 and r.righe.count() == 4
    assert servizi.non_attribuiti(ANNO) == []
    with pytest.raises(OperazioneNonValida, match="già in una raccolta"):
        servizi.attribuisci(r, [(coccarde, "beni")], tesoriere)
    servizi.aggiungi_natura(r, tesoriere, data=date(ANNO, 11, 3), descrizione="10 kg di dolci",
                            importo=D("80"), criterio="normale", donatore="Pasticceria Rossi")  # fmt: skip

    dati = servizi.rendiconto(r)
    assert {v: i for v, _, i in dati["proventi"]} == {
        "liberalita": D("500"),
        "non_monetarie": D("80"),
        "altri_proventi": D("0"),
    }
    assert dati["totale_a"] == D("580") and dati["totale_b"] == D("170")
    assert dati["risultato"] == D("410")
    assert (dati["contanti"], dati["banca"], dati["netto_denaro"]) == (D("300"), D("200"), D("330"))
    avvisi = servizi.controlli(r, dati)
    assert not [t for b, t in avvisi if b]
    assert any("U.E.3" not in t and stand.codice in t for b, t in avvisi)  # voce fuori da C.2

    pagina = client.get(r.get_absolute_url()).content.decode()
    assert "Liberalità monetarie" in pagina and "tracciabile" in pagina
    pdf = client.get(reverse("raccolte:pdf", args=[r.pk]))
    assert pdf.status_code == 200 and pdf["Content-Type"] == "application/pdf"

    with pytest.raises(ValidationError, match="protocollare"):
        servizi.chiudi(r, tesoriere, protocolla=True)  # il tesoriere non protocolla
    servizi.chiudi(
        r, crea_utente("prot", ruoli=["Tesoriere", "Addetto protocollo"]), protocolla=True
    )
    r.refresh_from_db()
    assert r.chiusa and r.protocollo_id
    with pytest.raises(OperazioneNonValida, match="chiusa"):
        servizi.togli(r.righe.first(), tesoriere)
    with pytest.raises(OperazioneNonValida, match="motivo"):
        servizi.riapri(r, tesoriere, motivo="")
    servizi.riapri(r, tesoriere, motivo="Manca una spesa")
    r.refresh_from_db()
    assert not r.chiusa
    elenco = client.get(reverse("raccolte:elenco")).content.decode()
    assert "Coccarde del 4 Novembre" in elenco


def test_disavanzo_richiede_motivazione(tesoriere):
    r = _raccolta(tesoriere)
    with pytest.raises(OperazioneNonValida, match="Nessun movimento"):
        servizi.chiudi(r, tesoriere)
    servizi.attribuisci(r, [(_mov(tesoriere, "entrata", "40", "Cassa", "E.C.2"), "liberalita"),
                            (_mov(tesoriere, "uscita", "90", "Banca", "U.C.2"), "promozione")],
                        tesoriere)  # fmt: skip
    with pytest.raises(OperazioneNonValida, match="disavanzo"):
        servizi.chiudi(r, tesoriere)
    r.motivazione_disavanzo = "Pioggia: piazza deserta."
    r.save()
    servizi.chiudi(r, tesoriere)
    assert r.__class__.objects.get(pk=r.pk).chiusa
