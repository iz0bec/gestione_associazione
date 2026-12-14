"""
******************************************************
* Progetto:    Gestione Associazione
* Autore:      Bartolomeo Santoro aka IZ0BEC
* Email:       info@iz0bec.info
* Descrizione: Test del materiale di consumo nei servizi (fase M3): richiesto da servizio e
*              modello, consumi registrati dalla segreteria e dal responsabile come scarichi
*              delle scorte, passaggio dei DPI monouso dal Patrimonio alle Scorte.
* Licenza:     CC0 1.0 Universal (pubblico dominio)
* SPDX-License-Identifier: CC0-1.0
******************************************************
"""

import time
from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.urls import reverse
from django.utils import timezone

from apps.anagrafica.models import Soggetto
from apps.core.models import Organizzazione
from apps.magazzino import monouso
from apps.magazzino import servizi as scorte
from apps.magazzino.models import Articolo, Luogo
from apps.patrimonio import dpi
from apps.patrimonio import servizi as patrimonio
from apps.patrimonio.forms import BeneForm, SchedaDPIForm
from apps.patrimonio.models import Bene, CategoriaBene
from apps.soci.models import Sezione
from apps.volontariato import consumi, servizi
from apps.volontariato.forms import ServizioForm, TipoServizioForm
from apps.volontariato.models import (
    DpiModello,
    DpiRichiesto,
    ScortaModello,
    ScortaRichiesta,
    Servizio,
)

pytestmark = pytest.mark.django_db
OGGI = date.today()


@pytest.fixture(autouse=True)
def scorte_accese(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    Organizzazione.objects.update(moduli_spenti=[])


@pytest.fixture
def segr(crea_utente):
    return crea_utente("segr", ruoli=["Segretario"])


def _persona(utente, cognome):
    s = Soggetto.objects.create(cognome=cognome, nome="Anna", email=f"{cognome}@example.org")
    servizi.iscrivi(s, utente)
    return s


def _servizio(ore_fa=1, **extra):
    inizio = timezone.now() - timedelta(hours=ore_fa)
    return Servizio.objects.create(titolo="Presidio", inizio=inizio,
                                   fine=inizio + timedelta(hours=3),
                                   sezione=Sezione.predefinita(), **extra)  # fmt: skip


def _magazzino(segr):
    deposito = Luogo.objects.create(nome="Deposito")
    zaino = Luogo.objects.create(nome="Zaino squadra 1", tipo="zaino")
    guanti = Articolo.objects.create(nome="Guanti in nitrile", unita="paia", categoria="monouso")
    disinf = Articolo.objects.create(nome="Disinfettante", unita="litri", categoria="pulizia")
    scorte.carica(guanti, deposito, Decimal(100), causale="iniziale", data=OGGI, utente=segr)
    scorte.carica(guanti, zaino, Decimal(10), causale="iniziale", data=OGGI, utente=segr)
    scorte.carica(disinf, deposito, Decimal(5), causale="iniziale", data=OGGI, utente=segr)
    return deposito, zaino, guanti, disinf


def test_modello_servizio_e_moduli(segr):
    _deposito, _zaino, guanti, disinf = _magazzino(segr)
    f = TipoServizioForm({"nome": "Presidio", "ore_viaggio": "0", "ordine": 0, "attivo": "on",
                          "scorte_richieste": [guanti.pk, disinf.pk], f"sq_{guanti.pk}": "2",
                          f"sq_{disinf.pk}": "0.5"})  # fmt: skip
    assert f.is_valid(), f.errors
    modello = servizi.salva_tipo_servizio(f, segr)
    righe = {r.articolo: (r.quantita, r.a_persona) for r in ScortaModello.objects.all()}
    assert righe == {guanti: (Decimal(2), True), disinf: (Decimal("0.5"), False)}
    assert servizi.iniziali_da_modello(modello, OGGI)["quantita_scorte"] == {
        guanti.pk: Decimal(2), disinf.pk: Decimal("0.5")}  # fmt: skip

    inizio = timezone.localtime() + timedelta(days=1)
    dati = {"titolo": "Presidio", "tipo": modello.pk, "sezione": Sezione.predefinita().pk,
            "inizio": inizio.strftime("%Y-%m-%dT%H:%M"),
            "fine": (inizio + timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M"),
            "ore_viaggio": "0"}  # fmt: skip
    f = ServizioForm(dati, sezioni=Sezione.objects.all(), utente=segr)
    assert f.is_valid(), f.errors
    s = servizi.salva_servizio(f, segr)  # vuoto: dal modello
    assert {r.articolo for r in s.scorte_richieste.all()} == {guanti, disinf}
    f = ServizioForm({**dati, "scorte_richieste": [guanti.pk], f"sq_{guanti.pk}": "3"},
                     instance=s, sezioni=Sezione.objects.all(), utente=segr)  # fmt: skip
    assert f.is_valid(), f.errors
    servizi.salva_servizio(f, segr)
    assert [(r.articolo, r.quantita) for r in s.scorte_richieste.all()] == [(guanti, 3)]
    assert servizi.iniziali_da_servizio(s)["scorte_richieste"] == [guanti.pk]

    Organizzazione.objects.update(moduli_spenti=["magazzino"])  # modulo spento: niente campi
    assert "scorte_richieste" not in ServizioForm(sezioni=Sezione.objects.all()).fields


def test_registra_consumi_segreteria_e_responsabile(client, segr):
    Organizzazione.objects.update(area_soci=True)
    deposito, zaino, guanti, disinf = _magazzino(segr)
    resp, altro = _persona(segr, "Rossi"), _persona(segr, "Verdi")
    s = _servizio(responsabile=resp)
    for p in (resp, altro):
        servizi.iscrivi_a_servizio(s, p, utente=segr)
    ScortaRichiesta.objects.create(servizio=s, articolo=guanti, quantita=2, a_persona=True)
    ScortaRichiesta.objects.create(servizio=s, articolo=disinf, quantita=1, a_persona=False)
    righe = {r["articolo"]: r for r in consumi.riepilogo(s)}
    assert righe[guanti]["previsto"] == 4 and righe[guanti]["da_registrare"] == 4
    assert [lu for lu, _q in righe[guanti]["luoghi"]] == [deposito, zaino]  # più pieno prima

    client.force_login(segr)
    pagina = client.get(s.get_absolute_url()).content.decode()
    assert "Registra i consumi" in pagina and 'name="q_' in pagina
    r = client.post(reverse("volontariato:impiego", args=[s.pk, "consumi"]),
                    {f"q_{guanti.pk}": "4", f"l_{guanti.pk}": zaino.pk,
                     f"q_{disinf.pk}": "0,5", f"l_{disinf.pk}": deposito.pk},
                    follow=True)  # fmt: skip
    print([str(m) for m in r.context["messages"]])
    assert scorte.giacenza(guanti, zaino) == 6 and scorte.giacenza(disinf) == Decimal("4.5")
    righe = {r["articolo"]: r for r in consumi.riepilogo(s)}
    assert righe[guanti]["da_registrare"] == 0 and righe[disinf]["consumato"] == Decimal("0.5")

    with pytest.raises(servizi.OperazioneNonValida, match="Solo il responsabile"):
        consumi.registra(s, [(guanti, deposito, 1)], soggetto=altro)
    with pytest.raises(servizi.OperazioneNonValida, match="guanti|Guanti"):
        consumi.registra(s, [(guanti, zaino, 50)], utente=segr)  # più della giacenza

    from apps.area import servizi as area

    client.logout()
    sessione = client.session
    sessione[area.CHIAVE] = resp.pk
    sessione[area.SCADENZA] = time.time() + 3600
    sessione.save()
    assert "Registra i consumi" in client.get(reverse("area:area")).content.decode()
    client.post(reverse("area:impiego", args=[s.pk, "consumi"]),
                {"x": f"{disinf.pk}:{deposito.pk}", "xq": "1"})  # fmt: skip
    m = scorte.validi().filter(servizio=s, articolo=disinf).order_by("-pk").first()
    assert m.quantita == 1 and "Rossi" in m.motivo and m.creato_da is None
    assert scorte.giacenza(disinf) == Decimal("3.5")


def _dpi_monouso(segr, quantita=20):
    form = BeneForm({"nome": "Guanti monouso", "categoria": CategoriaBene.objects.get(dpi=True).pk,
                     "quantita": quantita, "conservazione": "buono", "acquisizione": "acquisto",
                     "data_acquisizione": OGGI - timedelta(days=30),
                     "valore_acquisizione": "0.20"})  # fmt: skip
    assert form.is_valid(), form.errors
    b = patrimonio.salva_bene(form, segr)
    f = SchedaDPIForm({"categoria_dpi": "II", "uso": "monouso", "scorta_minima": 15},
                      instance=dpi.scheda(b))  # fmt: skip
    assert f.is_valid(), f.errors
    dpi.salva_scheda(f, segr)
    return Bene.objects.get(pk=b.pk)


def test_monouso_dal_patrimonio_alle_scorte(client, segr):
    guanti = _dpi_monouso(segr)
    a = _persona(segr, "Verdi")
    s = _servizio()
    servizi.iscrivi_a_servizio(s, a, utente=segr)
    DpiRichiesto.objects.create(servizio=s, bene=guanti, quantita=2)
    from apps.volontariato.models import TipoServizio

    modello = TipoServizio.objects.create(nome="Gara")
    DpiModello.objects.create(modello=modello, bene=guanti, quantita=3)
    dpi.distribuisci(s, guanti, a, quantita=2, utente=segr)  # consumati: restano 18
    deposito = Luogo.objects.create(nome="Deposito")

    righe = monouso.anteprima()
    assert [(r["bene"], r["giacenza"], r["consumato"], r["servizi"], r["modelli"])
            for r in righe] == [(guanti, 18, 2, 1, 1)]  # fmt: skip
    fatti, errori = monouso.porta(segr, luogo=deposito)
    assert errori == [] and len(fatti) == 1
    art = fatti[0]
    art.refresh_from_db()
    assert art.bene_origine == guanti and art.categoria == "monouso" and art.scorta_minima == 15
    assert scorte.giacenza(art, deposito) == 18
    scarico = scorte.validi().get(articolo=art, servizio=s)
    assert scarico.quantita == 2 and scarico.causale == "servizio"
    assert art.costo_medio == Decimal("0.2")
    assert ScortaRichiesta.objects.get(servizio=s).articolo == art
    assert ScortaModello.objects.get(modello=modello).quantita == 3
    assert not DpiRichiesto.objects.exists() and not DpiModello.objects.exists()
    guanti.refresh_from_db()
    assert guanti.stato == Bene.Stato.USCITO and guanti.uscite.get().tipo == "scorte"
    # rieseguibile: niente da fare la seconda volta
    assert monouso.porta(segr, luogo=deposito) == ([], [])

    client.force_login(segr)
    assert client.get(reverse("magazzino:monouso")).status_code == 200
