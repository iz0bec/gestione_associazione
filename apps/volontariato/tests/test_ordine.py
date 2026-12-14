"""
******************************************************
* Progetto:    Gestione Associazione
* Autore:      Bartolomeo Santoro aka IZ0BEC
* Email:       info@iz0bec.info
* Descrizione: Test dell'ordine di servizio: note dal modello, numero annuale stabile,
*              invio con il PDF allegato, materiale di consumo dalle scorte, permessi e area
*              personale del responsabile.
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
from apps.comunicazioni.models import Invio
from apps.core.models import Organizzazione
from apps.soci.models import Sezione
from apps.volontariato import ordine, servizi
from apps.volontariato.models import Servizio, TipoServizio

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def cartella_media(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path


@pytest.fixture
def segr(crea_utente):
    return crea_utente("segr", ruoli=["Segretario"])


def _persona(utente, cognome):
    s = Soggetto.objects.create(cognome=cognome, nome="Anna", email=f"{cognome}@example.org",
                                cellulare="3330000000")  # fmt: skip
    servizi.iscrivi(s, utente)
    return s


def _servizio(responsabile=None, giorni=2, **extra):
    inizio = timezone.now() + timedelta(days=giorni)
    return Servizio.objects.create(titolo="Presidio alla sfilata", inizio=inizio,
                                   fine=inizio + timedelta(hours=3), luogo="Piazza Grande",
                                   sezione=Sezione.predefinita(), responsabile=responsabile,
                                   **extra)  # fmt: skip


def test_note_di_servizio_dal_modello():
    modello = TipoServizio.objects.create(nome="Presidio", note_servizio="Radio sul canale 3")
    iniziali = servizi.iniziali_da_modello(modello, date.today())
    assert iniziali["note_servizio"] == "Radio sul canale 3"
    s = _servizio(tipo=modello, note_servizio="Radio sul canale 3")
    assert servizi.iniziali_da_servizio(s)["note_servizio"] == "Radio sul canale 3"
    assert servizi.modello_da_servizio(s)["note_servizio"] == "Radio sul canale 3"


def test_emissione_numero_stabile_e_invio(segr):
    resp, altro = _persona(segr, "Rossi"), _persona(segr, "Verdi")
    s = _servizio(responsabile=resp, note_servizio="Portare il cartellino")
    servizi.iscrivi_a_servizio(s, altro, utente=segr)

    with pytest.raises(servizi.OperazioneNonValida, match="Solo il responsabile"):
        ordine.emetti(s, soggetto=altro)
    s = ordine.emetti(s, utente=segr)
    assert s.codice_ordine == f"1/{s.inizio.year}"
    s = ordine.emetti(s, soggetto=resp)  # riemesso dal responsabile: stesso numero
    assert s.ordine_numero == 1
    secondo = ordine.emetti(_servizio(responsabile=resp), utente=segr)
    assert secondo.ordine_numero == 2

    invio, quanti, avvisi = ordine.invia(s, soggetto=resp)
    assert quanti == 2 and avvisi == []  # l'iscritto e il responsabile
    assert invio.stato == Invio.Stato.IN_CODA and invio.origine == ordine.ORIGINE
    assert invio.allegati.get().nome == f"ordine_servizio_{s.inizio.year}_0001.pdf"
    s.refresh_from_db()
    assert s.ordine_inviato_il is not None

    # non bloccante: senza iscritti o senza email l'ordine è comunque emesso
    vuoto = _servizio()
    invio, quanti, avvisi = ordine.invia(vuoto, utente=segr)
    vuoto.refresh_from_db()
    assert invio is None and vuoto.ordine_numero and "Nessun iscritto" in avvisi[0]
    senza = Soggetto.objects.create(cognome="Bianchi", nome="Leo")
    servizi.iscrivi(senza, segr)
    s3 = _servizio(responsabile=senza)
    invio, quanti, avvisi = ordine.invia(s3, utente=segr)
    s3.refresh_from_db()
    assert invio is None and s3.ordine_numero and "non inviato" in avvisi[0]
    servizi.iscrivi_a_servizio(s3, resp, utente=segr)
    invio, quanti, avvisi = ordine.invia(s3, utente=segr)
    assert invio and quanti == 1 and "Bianchi" in avvisi[0]

    servizi.annulla_servizio(s, segr, "maltempo")
    with pytest.raises(servizi.OperazioneNonValida, match="ancora da svolgere"):
        ordine.emetti(s, utente=segr)


def test_materiale_di_consumo_dalle_scorte(segr):
    from apps.magazzino import servizi as scorte
    from apps.magazzino.models import Articolo, Luogo

    s = _servizio()
    assert ordine.materiale_di_consumo(s) == []  # modulo spento
    Organizzazione.objects.update(moduli_spenti=[])
    luogo = Luogo.objects.create(nome="Deposito")
    guanti = Articolo.objects.create(nome="Guanti in nitrile", unita="paia")
    scorte.carica(guanti, luogo, Decimal(50), causale="iniziale", data=date.today(), utente=segr)
    scorte.scarica(guanti, luogo, Decimal(20), causale="servizio", servizio=s,
                   data=date.today(), utente=segr)  # fmt: skip
    righe = ordine.materiale_di_consumo(s)
    assert [(r["articolo"].nome, r["quantita"], r["luoghi"]) for r in righe] == [
        ("Guanti in nitrile", Decimal(20), "Deposito")
    ]


def test_viste_e_area_del_responsabile(client, segr, crea_utente):
    Organizzazione.objects.update_or_create(pk=1, defaults={"area_soci": True})
    resp = _persona(segr, "Rossi")
    s = _servizio(responsabile=resp, note_servizio="Ritrovo in sede alle 8")

    client.force_login(segr)
    pagina = client.get(s.get_absolute_url()).content.decode()
    assert "Ordine di servizio" in pagina and "Anteprima" in pagina
    r = client.get(reverse("volontariato:ordine_pdf", args=[s.pk]))
    assert r.status_code == 200 and r["Content-Type"] == "application/pdf"
    r = client.post(reverse("volontariato:impiego", args=[s.pk, "ordine"]))
    assert r.status_code == 302
    s.refresh_from_db()
    assert s.ordine_numero == 1 and s.ordine_emesso_da == segr

    lettore = crea_utente("cons", ruoli=["Consigliere"])
    client.force_login(lettore)
    assert client.get(reverse("volontariato:ordine_pdf", args=[s.pk])).status_code == 200
    assert client.post(reverse("volontariato:impiego", args=[s.pk, "ordine"])).status_code in (
        403, 404,
    )  # fmt: skip

    from apps.area import servizi as area

    client.logout()
    sessione = client.session
    sessione[area.CHIAVE] = resp.pk
    sessione[area.SCADENZA] = time.time() + 3600
    sessione.save()
    pagina = client.get(reverse("area:area")).content.decode()
    assert reverse("area:ordine", args=[s.pk]) in pagina
    r = client.get(reverse("area:ordine", args=[s.pk]))
    assert r.status_code == 200 and r["Content-Type"] == "application/pdf"
    r = client.post(reverse("area:impiego", args=[s.pk, "ordine_invia"]))
    assert r.status_code == 302
    assert Invio.objects.filter(origine=ordine.ORIGINE, origine_id=s.pk).exists()
