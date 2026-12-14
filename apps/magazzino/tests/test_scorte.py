# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Test delle scorte: carichi e scarichi, lotti (prima ciò che scade prima), costo
# *              medio, trasferimenti e cessioni fra sezioni, acquisti e prima nota, conte,
# *              annullamenti, delegato o tesoriere (firme e avvisi), permessi e modulo spento.
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

from datetime import date, timedelta
from decimal import Decimal as D

import pytest
from django.urls import reverse

from apps.anagrafica.models import Soggetto
from apps.comunicazioni.models import Invio
from apps.core.models import Organizzazione
from apps.magazzino import servizi
from apps.magazzino.models import Acquisto, Articolo, Luogo, Movimento
from apps.organi.firme import firme
from apps.organi.models import Carica, Organo
from apps.soci.models import Sezione

OGGI = date.today()
C = Movimento.Causale
pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def modulo_acceso(db):
    org = Organizzazione.corrente()
    org.moduli_spenti = [m for m in org.moduli_spenti if m != "magazzino"]
    org.save()


@pytest.fixture
def segr(crea_utente):
    return crea_utente("segr", ruoli=["Segretario"])


@pytest.fixture
def deposito(segr):
    return Luogo.objects.create(nome="Deposito", creato_da=segr)


@pytest.fixture
def zaino(segr):
    return Luogo.objects.create(nome="Zaino squadra 1", tipo="zaino", creato_da=segr)


def _articolo(nome="Guanti in nitrile", **campi):
    return Articolo.objects.create(nome=nome, **{"unita": "paia", **campi})


def _persona(cognome="Bianchi", **campi):
    return Soggetto.objects.create(cognome=cognome, nome="Anna", **campi)


def test_carico_scarico_e_giacenza(segr, deposito):
    a = _articolo(scorta_minima=30)
    servizi.carica(a, deposito, 50, causale=C.INIZIALE, data=OGGI, utente=segr)
    servizi.scarica(a, deposito, 25, causale=C.CONSUMO, data=OGGI, utente=segr)
    assert servizi.giacenza(a) == 25
    (riga,) = servizi.situazione([a])
    assert riga.da_riordinare and riga.valore is None  # senza prezzi nessun valore
    with pytest.raises(servizi.OperazioneNonValida, match="solo 25"):
        servizi.scarica(a, deposito, 26, causale=C.CONSUMO, data=OGGI, utente=segr)
    with pytest.raises(servizi.OperazioneNonValida, match="futura"):
        servizi.carica(a, deposito, 1, causale=C.INIZIALE, data=OGGI + timedelta(days=1),
                       utente=segr)  # fmt: skip


def test_scarico_a_persona_vuole_persona_e_motivo(segr, deposito):
    a = _articolo("Spille")
    servizi.carica(a, deposito, 10, causale=C.INIZIALE, data=OGGI, utente=segr)
    with pytest.raises(servizi.OperazioneNonValida, match="persona e il motivo"):
        servizi.scarica(a, deposito, 1, causale=C.PERSONA, data=OGGI, utente=segr)
    p = _persona()
    (m,) = servizi.scarica(a, deposito, 2, causale=C.PERSONA, data=OGGI, utente=segr,
                           soggetto=p, motivo="Premio fedeltà")  # fmt: skip
    assert m.soggetto == p and p.movimenti_scorte.count() == 1


def test_lotti_prima_quello_che_scade_prima(segr, deposito):
    a = _articolo("Disinfettante", lotti=True)
    with pytest.raises(servizi.OperazioneNonValida, match="lotto"):
        servizi.carica(a, deposito, 5, causale=C.INIZIALE, data=OGGI, utente=segr)
    servizi.carica(a, deposito, 5, causale=C.INIZIALE, data=OGGI, utente=segr, lotto="B",
                   scadenza=OGGI + timedelta(days=400))  # fmt: skip
    servizi.carica(a, deposito, 3, causale=C.INIZIALE, data=OGGI, utente=segr, lotto="A",
                   scadenza=OGGI + timedelta(days=20))  # fmt: skip
    parti = servizi.scarica(a, deposito, 4, causale=C.CONSUMO, data=OGGI, utente=segr)
    assert [(m.lotto.codice, m.quantita) for m in parti] == [("A", 3), ("B", 1)]
    servizi.carica(a, deposito, 2, causale=C.INIZIALE, data=OGGI, utente=segr, lotto="C",
                   scadenza=OGGI + timedelta(days=10))  # fmt: skip
    (riga,) = servizi.situazione([a])
    assert [lt.codice for lt in riga.in_scadenza] == ["C"] and riga.problemi


def test_costo_medio_ponderato(segr, deposito):
    a = _articolo()
    servizi.carica(a, deposito, 10, causale=C.DONAZIONE, data=OGGI, utente=segr,
                   costo_unitario=D("2"))  # fmt: skip
    servizi.carica(a, deposito, 30, causale=C.INIZIALE, data=OGGI, utente=segr,
                   costo_unitario=D("4"))  # fmt: skip
    a.refresh_from_db()
    assert a.costo_medio == D("3.5000")
    (m,) = servizi.scarica(a, deposito, 4, causale=C.CONSUMO, data=OGGI, utente=segr)
    assert m.costo_unitario == D("3.5000") and m.valore == D("14.00")
    (riga,) = servizi.situazione([a])
    assert riga.valore == D("126.00")


def test_trasferimento_e_annullamento(segr, deposito, zaino):
    a = _articolo()
    servizi.carica(a, deposito, 20, causale=C.INIZIALE, data=OGGI, utente=segr)
    (partenza,) = servizi.trasferisci(a, deposito, zaino, 5, data=OGGI, utente=segr)
    assert servizi.giacenza(a, deposito) == 15 and servizi.giacenza(a, zaino) == 5
    assert servizi.giacenza(a) == 20
    servizi.annulla(partenza, "Errore", segr)
    assert servizi.giacenza(a, zaino) == 0 and servizi.giacenza(a, deposito) == 20
    # un carico già consumato non si annulla
    (carico,) = Movimento.objects.filter(causale=C.INIZIALE)
    servizi.scarica(a, deposito, 15, causale=C.CONSUMO, data=OGGI, utente=segr)
    with pytest.raises(servizi.OperazioneNonValida, match="già stato scaricato"):
        servizi.annulla(carico, "Errore", segr)


def test_cessione_a_un_altra_sezione(segr):
    nord = Sezione.objects.create(codice="N", nome="Nord")
    sud = Sezione.objects.create(codice="S", nome="Sud")
    da = Luogo.objects.create(nome="Sede", sezione=nord)
    a_luogo = Luogo.objects.create(nome="Sede", sezione=sud)
    a = Articolo.objects.create(nome="Bandierine", sezione=nord)
    servizi.carica(a, da, 100, causale=C.INIZIALE, data=OGGI, utente=segr,
                   costo_unitario=D("0.50"))  # fmt: skip
    servizi.cedi(a, da, 40, luogo_arrivo=a_luogo, data=OGGI, utente=segr)
    gemello = Articolo.objects.get(sezione=sud, nome="Bandierine")
    assert servizi.giacenza(a) == 60 and servizi.giacenza(gemello) == 40
    assert gemello.movimenti.get().causale == C.RICEVUTO
    gemello.refresh_from_db()
    assert gemello.costo_medio == D("0.5000")


def test_acquisto_e_prima_nota(segr, deposito, crea_utente):
    from apps.tesoreria import servizi as tesoreria
    from apps.tesoreria.models import Conto, Voce

    tesoriere = crea_utente("tes", ruoli=["Tesoriere"])
    tesoreria.apri_esercizio(OGGI.year, tesoriere)
    a, b = _articolo(), _articolo("Mascherine FFP2", unita="pezzi")
    acquisto = servizi.registra_acquisto(
        {"sezione": None, "data": OGGI, "fornitore": None, "fornitore_testo": "Farmacia Rossi",
         "documento": "Fattura 12", "note": ""},
        [{"articolo": a, "luogo": deposito, "quantita": 10, "costo_unitario": D("3.20")},
         {"articolo": b, "luogo": deposito, "quantita": 20, "costo_unitario": D("0.90")}],
        segr,
    )  # fmt: skip
    assert acquisto.importo == D("50.00") and acquisto.stato == Acquisto.Stato.DA_REGISTRARE
    with pytest.raises(servizi.OperazioneNonValida, match="tesoreria"):
        servizi.registra_in_prima_nota(acquisto, data=OGGI, conto=Conto.objects.get(nome="Cassa"),
                                       voce=Voce.objects.get(codice="U.A.1"), utente=segr)  # fmt: skip
    m = servizi.registra_in_prima_nota(acquisto, data=OGGI, conto=Conto.objects.get(nome="Cassa"),
                                       voce=Voce.objects.get(codice="U.A.1"), utente=tesoriere)  # fmt: skip
    acquisto.refresh_from_db()
    assert acquisto.stato == Acquisto.Stato.REGISTRATO and m.importo == D("50.00")
    assert m.tipo == "uscita" and m.documento == "Fattura 12"
    with pytest.raises(servizi.OperazioneNonValida, match="prima nota"):
        servizi.annulla(acquisto.righe.first(), "Errore", segr)


def test_conta_con_rettifiche(segr, deposito):
    a, b = _articolo(), _articolo("Risme A4", unita="risme")
    servizi.carica(a, deposito, 10, causale=C.INIZIALE, data=OGGI, utente=segr,
                   costo_unitario=D("2"))  # fmt: skip
    righe = servizi.righe_da_contare(deposito)
    assert {(r["articolo"].nome, r["attesa"]) for r in righe} == {("Guanti in nitrile", 10),
                                                                 ("Risme A4", 0)}  # fmt: skip
    conta = servizi.registra_conta(deposito, data=OGGI, eseguita_da="Mario", utente=segr,
                                   conteggi={(a.pk, None): 8, (b.pk, None): 3})  # fmt: skip
    assert servizi.giacenza(a) == 8 and servizi.giacenza(b) == 3
    assert len(conta.differenze) == 2 and conta.rettifiche.count() == 2
    riga = next(r for r in conta.righe if r["articolo"] == "Guanti in nitrile")
    assert riga["differenza"] == "-2" and riga["valore_differenza"] == "-4.00"


def test_delegato_o_tesoriere_firme_e_avvisi(segr, deposito, settings):
    tesoriere = _persona("Verdi", email="verdi@example.org")
    Carica.objects.create(organo=Organo.objects.get(sigla="CD"), soggetto=tesoriere,
                          ruolo="tesoriere", dal=OGGI - timedelta(days=100))  # fmt: skip
    assert servizi.responsabile() == (tesoriere, "Tesoriere")
    assert firme("magazzino|tesoriere", immagini=False)[0].nome == tesoriere.intestazione
    delegato = _persona("Neri", email="neri@example.org")
    servizi.nomina_delegato(sezione=None, soggetto=delegato, dal=OGGI - timedelta(days=5),
                            utente=segr)  # fmt: skip
    assert servizi.responsabile() == (delegato, "Delegato al magazzino")
    (f,) = firme("magazzino|tesoriere", immagini=False)
    assert f.nome == delegato.intestazione and f.qualifica == "Il Delegato al magazzino"
    a = _articolo(scorta_minima=10)
    servizi.carica(a, deposito, 5, causale=C.INIZIALE, data=OGGI, utente=segr)
    assert servizi.avvisa() == 1
    invio = Invio.objects.get(origine="scorte")
    assert invio.destinatari.get().soggetto == delegato
    assert servizi.avvisa() == 0  # una volta sola


def test_viste_permessi_e_modulo(client_ruolo, crea_utente, client, deposito):
    a = _articolo()
    c = client_ruolo("Magazziniere")
    for nome in ("scorte", "movimenti", "luoghi", "acquisti", "conte", "delegato",
                 "articolo_nuovo", "acquisto_nuovo"):  # fmt: skip
        assert c.get(reverse(f"magazzino:{nome}")).status_code == 200, nome
    assert c.get(a.get_absolute_url()).status_code == 200
    assert c.get(reverse("magazzino:conta_nuova") + f"?luogo={deposito.pk}").status_code == 200
    assert c.get(reverse("magazzino:scorte") + "?formato=pdf").status_code == 200
    r = c.post(reverse("magazzino:carico", args=[a.pk]), {
        "car-causale": "iniziale", "car-luogo": deposito.pk, "car-quantita": 7,
        "car-data": OGGI.isoformat()})  # fmt: skip
    assert r.status_code == 302 and servizi.giacenza(a) == 7
    assert not c.utente.has_perm("tesoreria.add_movimento")
    # consigliere: solo lettura
    lettore = crea_utente("cons", ruoli=["Consigliere"])
    client.force_login(lettore)
    assert client.get(reverse("magazzino:scorte")).status_code == 200
    assert client.post(reverse("magazzino:scarico", args=[a.pk]), {}).status_code == 403
    # modulo spento: sparisce per tutti
    org = Organizzazione.corrente()
    org.moduli_spenti = ["magazzino"]
    org.save()
    assert client.get(reverse("magazzino:scorte")).status_code == 403


def test_modulo_da_organizzazione(client_ruolo):
    org = Organizzazione.corrente()
    org.moduli_spenti = ["magazzino"]
    org.save()
    c = client_ruolo("Amministratore di sistema")
    pagina = c.get(reverse("core:organizzazione")).content.decode()
    assert 'name="mod_magazzino"' in pagina
