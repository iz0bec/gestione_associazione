# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Test dell'impiego dei DPI nei servizi: modelli di servizio e duplicazione,
# *              distribuzione e ritiro con esito (danneggiato blocca, smarrito toglie il pezzo),
# *              forzatura con motivazione, resoconto, area personale del responsabile, PDF.
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

import time
from datetime import date, timedelta

import pytest
from django.core.exceptions import ValidationError
from django.urls import reverse
from django.utils import timezone

from apps.anagrafica.models import Soggetto
from apps.core.models import Organizzazione
from apps.patrimonio import dpi
from apps.patrimonio import servizi as patrimonio
from apps.patrimonio.forms import BeneForm, SchedaDPIForm
from apps.patrimonio.models import Bene, CategoriaBene, DistribuzioneDPI
from apps.soci.models import Sezione
from apps.volontariato import servizi
from apps.volontariato.forms import ServizioForm, TipoServizioForm
from apps.volontariato.models import Servizio, TipoServizio

pytestmark = pytest.mark.django_db
OGGI = date.today()


@pytest.fixture(autouse=True)
def cartella_media(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path


@pytest.fixture
def segr(crea_utente):
    return crea_utente("segr", ruoli=["Segretario"])


def _dpi(utente, nome="Giacca alta visibilità", quantita=3, **scheda):
    categoria = CategoriaBene.objects.get(dpi=True)
    form = BeneForm({"nome": nome, "categoria": categoria.pk, "quantita": quantita,
                     "conservazione": "buono", "acquisizione": "acquisto",
                     "data_acquisizione": OGGI - timedelta(days=30),
                     "valore_acquisizione": "40"})  # fmt: skip
    assert form.is_valid(), form.errors
    b = patrimonio.salva_bene(form, utente)
    f = SchedaDPIForm({"categoria_dpi": "II", **scheda}, instance=dpi.scheda(b))
    assert f.is_valid(), f.errors
    dpi.salva_scheda(f, utente)
    return Bene.objects.get(pk=b.pk)


def _persona(utente, cognome):
    s = Soggetto.objects.create(cognome=cognome, nome="Anna", email=f"{cognome}@example.org")
    servizi.iscrivi(s, utente)
    return s


def _servizio(utente, responsabile=None, ore_fa=1, **extra):
    inizio = timezone.now() - timedelta(hours=ore_fa)
    s = Servizio.objects.create(titolo="Assistenza alla corsa", inizio=inizio,
                                fine=inizio + timedelta(hours=3), sezione=Sezione.predefinita(),
                                responsabile=responsabile, **extra)  # fmt: skip
    return s


def test_modelli_e_duplicazione(client, segr):
    giacca = _dpi(segr)
    resp = _persona(segr, "Rossi")
    f = TipoServizioForm({"nome": "Presidio del sabato", "titolo": "Presidio al monumento",
                          "luogo": "Piazza", "testo": "Ritrovo in sede", "ora_inizio": "09:30",
                          "durata_ore": "3.5", "posti": 4, "ore_viaggio": "0",
                          "aperto_area": "on", "responsabile": resp.pk,
                          "responsabile_richiesto": "on", "dpi_richiesti": [giacca.pk],
                          "ordine": 0, "attivo": "on"})  # fmt: skip
    assert f.is_valid(), f.errors
    modello = servizi.salva_tipo_servizio(f, segr)
    giorno = OGGI + timedelta(days=5)
    iniziali = servizi.iniziali_da_modello(modello, giorno)
    assert iniziali["titolo"] == "Presidio al monumento"
    assert timezone.localtime(iniziali["inizio"]).strftime("%H:%M") == "09:30"
    assert (iniziali["fine"] - iniziali["inizio"]) == timedelta(hours=3.5)
    assert iniziali["dpi_richiesti"] == [giacca.pk] and iniziali["responsabile"] == resp.pk

    client.force_login(segr)
    url = reverse("volontariato:servizio_nuovo")
    pagina = client.get(url).content.decode()
    assert "Parti da un modello" in pagina and "Presidio del sabato" in pagina
    pagina = client.get(f"{url}?modello={modello.pk}&giorno={giorno}").content.decode()
    assert "Presidio al monumento" in pagina and "Dati proposti da" in pagina

    # servizio nuovo dal modello senza DPI scelti: prende quelli del modello
    dati = {"titolo": "Presidio", "tipo": modello.pk, "sezione": Sezione.predefinita().pk,
            "inizio": f"{giorno}T09:30", "fine": f"{giorno}T13:00", "aperto_area": "on",
            "ore_viaggio": "0"}  # fmt: skip
    form = ServizioForm(dati, sezioni=Sezione.objects.all(), utente=segr)
    assert form.is_valid(), form.errors
    s = servizi.salva_servizio(form, segr)
    assert list(s.dpi_richiesti.all()) == [giacca]
    assert "richiede un responsabile" in " ".join(servizi.avvisi_servizio(s))

    # duplica: stesso giorno della settimana, nel futuro
    dup = servizi.iniziali_da_servizio(s)
    assert dup["inizio"] > timezone.now()
    assert timezone.localtime(dup["inizio"]).weekday() == timezone.localtime(s.inizio).weekday()
    assert "Dati proposti da" in client.get(f"{url}?da={s.pk}").content.decode()
    # crea modello da un servizio
    pagina = client.get(reverse("volontariato:tipi_servizio") + f"?da={s.pk}").content.decode()
    assert 'value="Presidio"' in pagina


def test_distribuzione_ritiro_e_blocchi(segr):
    giacca = _dpi(segr, quantita=2)
    casco = _dpi(segr, "Casco", quantita=1)
    a, b, c = (_persona(segr, n) for n in ("Rossi", "Verdi", "Neri"))
    s = _servizio(segr, responsabile=a)
    s.dpi_richiesti.add(giacca)
    for p in (a, b, c):
        servizi.iscrivi_a_servizio(s, p, utente=segr)
    # c ha già una giacca in dotazione personale: si salta
    dpi.consegna(giacca, c, segr)
    fatte, avvisi = dpi.distribuisci_a_tutti(s, utente=segr)
    assert fatte == 1 and any("non ci sono pezzi liberi" in m for m in avvisi)
    assert dpi.disponibili(giacca) == 0
    with pytest.raises(ValidationError, match="non partecipa"):
        dpi.distribuisci(s, casco, _persona(segr, "Gialli"), utente=segr)
    d_casco, _ = dpi.distribuisci(s, casco, b, da_soggetto=a)
    assert d_casco.distribuito_da_soggetto == a

    d_giacca = s.distribuzioni_dpi.get(bene=giacca)
    with pytest.raises(ValidationError, match="descrivi"):
        dpi.ritira(d_giacca, "danneggiato")
    dpi.ritira(d_giacca, "danneggiato", note="Strappo sulla manica", da_soggetto=a)
    stato, motivo, _ = dpi.stato_di(giacca)
    assert stato == dpi.Stato.DA_RIPARARE and "Strappo" in motivo
    # bloccato: niente distribuzione senza forzatura
    s2 = _servizio(segr, ore_fa=-24)
    servizi.iscrivi_a_servizio(s2, a, utente=segr)
    with pytest.raises(ValidationError, match="non si può consegnare"):
        dpi.distribuisci(s2, giacca, a, utente=segr)
    # la verifica «idoneo» lo rimette in uso
    dpi.registra_verifica(giacca, segr, data=OGGI, esito="idoneo", eseguita_da="Mario")
    assert dpi.stato_di(giacca)[0] == dpi.Stato.IDONEO
    assert DistribuzioneDPI.objects.get(pk=d_giacca.pk).riparato_il is not None

    # smarrito con un solo pezzo: resta bloccato; con più pezzi si toglie dalla quantità
    dpi.ritira(d_casco, "smarrito", note="Perso durante la corsa")
    casco.refresh_from_db()
    assert casco.quantita == 1 and dpi.stato_di(casco)[0] == dpi.Stato.DA_RIPARARE
    d3, _ = dpi.distribuisci(s2, giacca, a, utente=segr)
    dpi.ritira(d3, "smarrito", note="Non riconsegnata")
    giacca.refresh_from_db()
    assert giacca.quantita == 1 and dpi.stato_di(giacca)[0] == dpi.Stato.IDONEO
    with pytest.raises(ValidationError, match="già ritirato"):
        dpi.ritira(d3, "efficiente")

    # chiusura del servizio con DPI ancora fuori: avviso
    altro = _dpi(segr, "Guanti", quantita=5)
    dpi.distribuisci(s, altro, a, utente=segr)
    avvisi = servizi.chiudi_servizio(s, segr, {a: 3})
    assert any("non sono ancora stati ritirati" in x for x in avvisi)
    with pytest.raises(ValidationError, match="già chiuso"):
        dpi.distribuisci(s, altro, b, utente=segr)


def test_forzatura_con_motivazione(client, segr, crea_utente):
    scaduto = _dpi(segr, "Casco", quantita=2, scadenza=OGGI - timedelta(days=3))
    a = _persona(segr, "Rossi")
    s = _servizio(segr, ore_fa=-2)
    servizi.iscrivi_a_servizio(s, a, utente=segr)
    with pytest.raises(ValidationError, match="Solo chi è autorizzato"):
        dpi.distribuisci(s, scaduto, a, utente=segr, forza="Nessun altro disponibile")
    pres = crea_utente("pres", ruoli=["Presidente"])
    assert pres.has_perm("patrimonio.forza_dpi") and not segr.has_perm("patrimonio.forza_dpi")
    with pytest.raises(ValidationError, match="non si può consegnare"):
        dpi.distribuisci(s, scaduto, a, utente=pres)
    d, _ = dpi.distribuisci(s, scaduto, a, utente=pres, forza="Nessun altro casco, uso breve")
    assert "scaduto" in d.motivo_forzatura and "uso breve" in d.motivo_forzatura
    assert d.forzata_da == pres
    # il responsabile dall'area personale non può forzare
    with pytest.raises(ValidationError):
        dpi.distribuisci(s, scaduto, a, da_soggetto=a, forza="provo")

    # dalla pagina del servizio: il campo «Forza» solo a chi può
    client.force_login(pres)
    pagina = client.get(s.get_absolute_url()).content.decode()
    assert "Forza: motivazione" in pagina and "forzato" in pagina
    client.force_login(segr)
    assert "Forza: motivazione" not in client.get(s.get_absolute_url()).content.decode()


def test_resoconto_area_responsabile_e_pdf(client, segr):
    Organizzazione.objects.update_or_create(pk=1, defaults={"area_soci": True})
    giacca = _dpi(segr)
    resp, altro = _persona(segr, "Rossi"), _persona(segr, "Verdi")
    s = _servizio(segr, responsabile=resp)
    s.dpi_richiesti.add(giacca)
    servizi.iscrivi_a_servizio(s, altro, utente=segr)
    with pytest.raises(servizi.OperazioneNonValida, match="Solo il responsabile"):
        servizi.salva_resoconto(s, "Tutto bene", soggetto=altro)
    futuro = _servizio(segr, responsabile=resp, ore_fa=-48)
    with pytest.raises(servizi.OperazioneNonValida, match="dopo l'inizio"):
        servizi.salva_resoconto(futuro, "Tutto bene", soggetto=resp)

    from apps.area import servizi as area

    sessione = client.session
    sessione[area.CHIAVE] = resp.pk
    sessione[area.SCADENZA] = time.time() + 3600
    sessione.save()
    pagina = client.get(reverse("area:area")).content.decode()
    assert "Sei responsabile: Assistenza alla corsa" in pagina
    r = client.post(reverse("area:impiego", args=[s.pk, "tutti"]))
    assert r.status_code == 302
    d = s.distribuzioni_dpi.get()
    assert d.soggetto == altro and d.distribuito_da_soggetto == resp
    client.post(reverse("area:impiego", args=[s.pk, "ritiro"]),
                {f"esito_{d.pk}": "efficiente"})  # fmt: skip
    d.refresh_from_db()
    assert d.esito == "efficiente" and d.ritirato_da_soggetto == resp
    client.post(reverse("area:impiego", args=[s.pk, "resoconto"]),
                {"res-andamento": "Servizio regolare", "res-criticita": "Un malore lieve"})  # fmt: skip
    s.refresh_from_db()
    assert s.resoconto.andamento == "Servizio regolare"
    assert s.resoconto.compilato_da_soggetto == resp
    # un altro volontario non è responsabile: 404
    sessione[area.CHIAVE] = altro.pk
    sessione.save()
    assert client.post(reverse("area:impiego", args=[s.pk, "tutti"])).status_code == 404

    client.force_login(segr)
    pagina = client.get(s.get_absolute_url()).content.decode()
    assert "Servizio regolare" in pagina and "Un malore lieve" in pagina  # nel modulo
    r = client.get(reverse("volontariato:resoconto_pdf", args=[s.pk]))
    assert r.status_code == 200 and r["Content-Type"] == "application/pdf"
    assert client.get(reverse("volontariato:tipi_servizio")).status_code == 200
    assert TipoServizio.objects.count() == 0


def test_collettivi_e_monouso(client, segr):
    coni = _dpi(segr, "Coni stradali", quantita=10, uso="collettivo", categoria_dpi="")
    guanti = _dpi(segr, "Guanti monouso", quantita=20, uso="monouso", scorta_minima=15)
    resp, a, b = (_persona(segr, n) for n in ("Rossi", "Verdi", "Neri"))
    with pytest.raises(ValidationError, match="collettivo"):
        dpi.consegna(coni, a, segr)
    with pytest.raises(ValidationError, match="monouso"):
        dpi.consegna(guanti, a, segr)

    # modello con quantità: 8 coni per il servizio, 2 paia di guanti a persona
    f = TipoServizioForm({"nome": "Gara", "ore_viaggio": "0", "ordine": 0, "attivo": "on",
                          "dpi_richiesti": [coni.pk, guanti.pk], f"qta_{coni.pk}": 8,
                          f"qta_{guanti.pk}": 2})  # fmt: skip
    assert f.is_valid(), f.errors
    modello = servizi.salva_tipo_servizio(f, segr)
    assert servizi.iniziali_da_modello(modello, OGGI)["quantita_dpi"] == {coni.pk: 8, guanti.pk: 2}
    s = _servizio(segr, ore_fa=-1, tipo=modello)
    for p in (a, b):
        servizi.iscrivi_a_servizio(s, p, utente=segr)
    richiesti = {x.pk: x.richiesti for x in dpi.richiesti_dal_servizio(s)}
    assert richiesti == {coni.pk: 8, guanti.pk: 2}

    # senza responsabile i collettivi non partono da soli
    fatte, avvisi = dpi.distribuisci_a_tutti(s, utente=segr)
    assert fatte == 2 and any("indica il responsabile" in m for m in avvisi)
    guanti.refresh_from_db()
    assert guanti.quantita == 16 and dpi.disponibili(guanti) == 16
    s.responsabile = resp
    s.save()
    fatte, avvisi = dpi.distribuisci_a_tutti(s, utente=segr)
    assert fatte == 1  # i coni al responsabile; i guanti già dati non si ripetono
    d = s.distribuzioni_dpi.get(bene=coni)
    assert d.soggetto == resp and d.quantita == 8 and dpi.disponibili(coni) == 2
    with pytest.raises(ValidationError, match="solo 2 pezzi"):
        dpi.distribuisci(s, coni, a, quantita=3, utente=segr)
    with pytest.raises(ValidationError, match="un pezzo a persona"):
        dpi.distribuisci(s, _dpi(segr, "Casco"), a, quantita=2, utente=segr)

    # ritiro parziale: 7 efficienti, poi 1 smarrito
    dpi.ritira(d, "efficiente", quantita=7)
    resto = s.distribuzioni_dpi.get(bene=coni, restituito_il__isnull=True)
    assert resto.quantita == 1
    dpi.ritira(resto, "smarrito", note="Investito da un'auto")
    coni.refresh_from_db()
    assert coni.quantita == 9 and dpi.disponibili(coni) == 9
    assert dpi.stato_di(coni)[0] == dpi.Stato.IDONEO

    # sotto scorta dopo un'altra distribuzione di guanti
    c = _persona(segr, "Bruni")
    servizi.iscrivi_a_servizio(s, c, utente=segr)
    _, avviso = dpi.distribuisci(s, guanti, c, quantita=2, utente=segr)
    assert "sotto la scorta minima" in avviso
    assert any(x.pk == guanti.pk and x.sotto_scorta for x in dpi.situazione(solo_problemi=True))
    _, conta = dpi.riepilogo_servizio(s)
    assert conta["consumato"] == 6 and conta["efficiente"] == 7 and conta["smarrito"] == 1

    client.force_login(segr)
    pagina = client.get(s.get_absolute_url()).content.decode()
    assert "Attrezzatura del servizio" in pagina and "Monouso consumati" in pagina
    r = client.get(reverse("volontariato:resoconto_pdf", args=[s.pk]))
    assert r.status_code == 200
    assert "da riordinare" in client.get(reverse("patrimonio:dpi")).content.decode()
