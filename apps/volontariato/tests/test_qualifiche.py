# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Test delle qualifiche dei volontari: scadenza calcolata e rinnovo con lo storico,
# *              stati, requisiti dei servizi, proposte dall'area personale, avvisi, pagine,
# *              attestati, esportazioni CSV/PDF e calendario.
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

import io
import os
import time
import zipfile
from datetime import date, timedelta

import pytest
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from django.utils import timezone

from apps.anagrafica.models import Soggetto
from apps.comunicazioni.models import Invio
from apps.core.models import EventoAudit, Organizzazione
from apps.soci.models import Sezione
from apps.volontariato import qualifiche, servizi
from apps.volontariato.models import Impostazioni, Qualifica, Servizio, TipoQualifica

pytestmark = pytest.mark.django_db
OGGI = date.today()


@pytest.fixture(autouse=True)
def ambiente(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    settings.MAILERS = {"default": {"BACKEND": "django.core.mail.backends.locmem.EmailBackend"}}
    Organizzazione.objects.update_or_create(pk=1, defaults={"invio_email": True})


@pytest.fixture
def segr(crea_utente):
    return crea_utente("segr", ruoli=["Segretario"])


@pytest.fixture
def blsd():
    return TipoQualifica.objects.get(nome="BLSD/DAE")


def _volontario(utente, cognome="Bianchi", email="anna@example.org"):
    s = Soggetto.objects.create(cognome=cognome, nome="Anna", email=email, sesso="F")
    servizi.iscrivi(s, utente)
    return s


def _pdf(nome="attestato.pdf"):
    return SimpleUploadedFile(nome, b"%PDF-1.4 attestato", content_type="application/pdf")


def test_tipi_iniziali_e_date():
    assert TipoQualifica.objects.get(nome="Patente di servizio").validita_mesi is None
    assert qualifiche.aggiungi_mesi(date(2026, 1, 31), 1) == date(2026, 2, 28)
    assert qualifiche.aggiungi_mesi(date(2024, 2, 29), 24) == date(2026, 2, 28)
    blsd = TipoQualifica.objects.get(nome="BLSD/DAE")
    assert qualifiche.scadenza_calcolata(blsd, date(2025, 3, 10)) == date(2027, 3, 9)


def test_registrazione_rinnovo_e_stati(segr, blsd):
    s = _volontario(segr)
    vecchia = qualifiche.registra_qualifica(s, blsd, OGGI - timedelta(days=740), segr,
                                            file=_pdf())  # fmt: skip
    assert vecchia.scadenza < OGGI and qualifiche.stato_di(vecchia) == qualifiche.Stato.SCADUTA
    assert (
        vecchia.ente == "" and vecchia.nome_file == "attestato.pdf" and len(vecchia.impronta) == 64
    )
    nuova = qualifiche.registra_qualifica(s, blsd, OGGI - timedelta(days=700), segr,
                                          ente="ASP Potenza")  # fmt: skip
    assert nuova.precedente == vecchia  # rinnovo: lo storico resta
    assert qualifiche.stato_di(nuova) == qualifiche.Stato.IN_SCADENZA  # nel preavviso di 60 giorni
    correnti, storico, proposte = qualifiche.di(s)
    assert correnti == [nuova] and storico == [vecchia] and proposte == []
    assert EventoAudit.objects.filter(azione="creazione", dettagli__rinnovo_di=vecchia.pk).exists()
    with pytest.raises(servizi.OperazioneNonValida, match="futuro"):
        qualifiche.registra_qualifica(s, blsd, OGGI + timedelta(days=1), segr)
    with pytest.raises(servizi.OperazioneNonValida, match="prima del conseguimento"):
        qualifiche.registra_qualifica(s, blsd, OGGI, segr, scadenza=OGGI - timedelta(days=1))
    with pytest.raises(servizi.OperazioneNonValida, match="tipo di file"):
        qualifiche.registra_qualifica(s, blsd, OGGI, segr,
                                      file=SimpleUploadedFile("x.exe", b"MZ"))  # fmt: skip


def test_requisiti_dei_servizi(segr, blsd):
    s = _volontario(segr)
    inizio = timezone.now() + timedelta(days=3)
    servizio = Servizio.objects.create(titolo="Presidio sanitario", inizio=inizio,
                                       fine=inizio + timedelta(hours=3),
                                       sezione=Sezione.predefinita())  # fmt: skip
    servizio.qualifiche_richieste.add(blsd)
    _p, avviso = servizi.iscrivi_a_servizio(servizio, s, utente=segr)
    assert (
        "senza qualifica valida richiesta dal servizio (BLSD/DAE)" in avviso
    )  # avviso, non blocco
    qualifiche.registra_qualifica(s, blsd, OGGI - timedelta(days=10), segr)
    assert qualifiche.mancanti(servizio, s) == []
    # una qualifica che scade prima del servizio non basta
    altro = _volontario(segr, "Verdi", "marco@example.org")
    qualifiche.registra_qualifica(altro, blsd, OGGI - timedelta(days=10), segr,
                                  scadenza=OGGI + timedelta(days=1))  # fmt: skip
    assert qualifiche.mancanti(servizio, altro) == [blsd]


def test_area_personale_e_approvazione(client, segr, blsd):
    Organizzazione.objects.update_or_create(pk=1, defaults={"area_soci": True})
    s = _volontario(segr)
    from apps.area import servizi as area

    sessione = client.session
    sessione[area.CHIAVE] = s.pk
    sessione[area.SCADENZA] = time.time() + 3600
    sessione.save()
    # con le iscrizioni dall'area personale spente la sezione non c'è
    assert "Le tue qualifiche" not in client.get(reverse("area:area")).content.decode()
    assert client.post(reverse("area:qualifica_proponi")).status_code == 404
    Impostazioni.objects.update_or_create(pk=1, defaults={"turni_area_personale": True})
    assert "Le tue qualifiche" in client.get(reverse("area:area")).content.decode()
    r = client.post(reverse("area:qualifica_proponi"), {
        "tipo": blsd.pk, "conseguita_il": OGGI.strftime("%d/%m/%Y"), "ente": "ASP",
        "file": _pdf("mio.pdf"),
    })  # fmt: skip
    assert r.status_code == 302
    q = Qualifica.objects.get(soggetto=s)
    assert q.stato == "da_approvare"
    assert "in esame" in client.get(reverse("area:area")).content.decode()
    # la segreteria la vede, scarica l'attestato e la approva
    client.force_login(segr)
    pagina = client.get(reverse("volontariato:qualifiche")).content.decode()
    assert "da esaminare" in pagina and "Bianchi" in pagina
    r = client.get(reverse("volontariato:qualifica_attestato", args=[q.pk]))
    assert r.status_code == 200 and r["Content-Security-Policy"] == "default-src 'none'; sandbox"
    assert b"".join(r.streaming_content) == b"%PDF-1.4 attestato"
    client.post(reverse("volontariato:qualifica_azione", args=[q.pk, "approva"]))
    q.refresh_from_db()
    assert q.stato == "valida" and q.esaminata_da == segr
    # una seconda proposta si può rifiutare solo con un motivo
    seconda = qualifiche.proponi_da_area(s, blsd, OGGI, _pdf())
    with pytest.raises(servizi.OperazioneNonValida, match="motivo"):
        qualifiche.rifiuta(seconda, segr, " ")
    qualifiche.rifiuta(seconda, segr, "Attestato illeggibile")
    assert Qualifica.objects.get(pk=seconda.pk).motivo_rifiuto == "Attestato illeggibile"


def test_avvisi_una_volta_sola(segr, blsd):
    s = _volontario(segr)
    qualifiche.registra_qualifica(s, blsd, OGGI - timedelta(days=700), segr)
    # senza l'opzione: solo il riepilogo a chi gestisce il volontariato
    assert qualifiche.avvisa_scadenze() == (1, 0)
    assert "BLSD/DAE" in mail.outbox[0].body and mail.outbox[0].to == ["segr@example.org"]
    assert qualifiche.avvisa_scadenze() == (0, 0)  # rieseguibile
    # con l'opzione anche il volontario, tramite le comunicazioni
    Impostazioni.objects.update_or_create(pk=1, defaults={"avvisa_volontari_qualifiche": True})
    altro = _volontario(segr, "Verdi", "marco@example.org")
    qualifiche.registra_qualifica(altro, blsd, OGGI - timedelta(days=740), segr)
    assert qualifiche.avvisa_scadenze() == (1, 1)
    invio = Invio.objects.get(origine="qualifiche")
    assert invio.stato == "in_coda" and invio.destinatari.get().email == "marco@example.org"


def test_pagine_e_permessi(client, segr, crea_utente, blsd):
    s = _volontario(segr)
    client.force_login(segr)
    v = s.iscrizioni_volontariato.get()
    url = reverse("volontariato:qualifica_nuova") + f"?soggetto={s.pk}&tipo={blsd.pk}"
    assert client.get(url).status_code == 200
    r = client.post(url, {"tipo": blsd.pk, "conseguita_il": OGGI.strftime("%d/%m/%Y"),
                          "file": _pdf()})  # fmt: skip
    assert r.status_code == 302 and r["Location"] == v.get_absolute_url()
    q = Qualifica.objects.get(soggetto=s)
    pagina = client.get(v.get_absolute_url()).content.decode()
    assert "BLSD/DAE" in pagina and "valida" in pagina
    r = client.post(reverse("volontariato:qualifica_modifica", args=[q.pk]), {
        "conseguita_il": OGGI.strftime("%d/%m/%Y"), "scadenza": "", "ente": "CRI", "note": "",
    })  # fmt: skip
    q.refresh_from_db()
    assert r.status_code == 302 and q.ente == "CRI"
    assert client.get(reverse("volontariato:qualifiche") + "?vista=tutte").status_code == 200
    # tipi di qualifica: solo chi configura il volontariato
    admin = crea_utente("admin", ruoli=["Amministratore di sistema"])
    client.force_login(admin)
    r = client.post(reverse("volontariato:tipi_qualifica"), {
        "nome": "Radio", "validita_mesi": "", "preavviso_giorni": 30, "ordine": 70, "attivo": "on",
    })  # fmt: skip
    assert r.status_code == 302 and TipoQualifica.objects.filter(nome="Radio").exists()
    estraneo = crea_utente("estraneo")
    client.force_login(estraneo)
    assert client.get(reverse("volontariato:qualifiche")).status_code == 403
    assert client.get(reverse("volontariato:qualifica_attestato", args=[q.pk])).status_code == 403


def test_esportazioni_e_calendario(client, segr, blsd):
    from apps.calendario import servizi as calendario

    s = _volontario(segr)
    q = qualifiche.registra_qualifica(s, blsd, OGGI - timedelta(days=700), segr, ente="ASP")
    client.force_login(segr)
    r = client.get(reverse("volontariato:qualifiche") + "?formato=csv")
    testo = r.content.decode("utf-8-sig")
    assert r["Content-Disposition"].endswith('qualifiche_da_rinnovare.csv"')
    assert "Bianchi;Anna;anna@example.org" in testo and "in scadenza" in testo
    r = client.get(reverse("volontariato:qualifiche") + "?vista=tutte&formato=pdf")
    assert r.status_code == 200 and r["Content-Type"] == "application/pdf"
    voci = calendario.eventi(segr, dal=q.scadenza - timedelta(days=1), al=q.scadenza)
    assert any(e.uid == f"qualifica-{q.pk}" and e.inizio == q.scadenza for e in voci)
    assert not any(
        e.uid.startswith("qualifica-")
        for e in calendario.eventi(
            segr, dal=q.scadenza + timedelta(days=1), al=q.scadenza + timedelta(days=30)
        )
    )


def test_correzioni_dalla_revisione(client, segr, blsd):
    from apps.anagrafica import gdpr
    from apps.volontariato.forms import ServizioForm

    s = _volontario(segr)
    # le qualifiche richieste scelte nel modulo del servizio si salvano
    inizio = timezone.localtime() + timedelta(days=5)
    form = ServizioForm({
        "titolo": "Presidio", "sezione": Sezione.predefinita().pk, "posti": "",
        "inizio": inizio.strftime("%Y-%m-%dT%H:%M"),
        "fine": (inizio + timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M"),
        "qualifiche_richieste": [blsd.pk], "ore_viaggio": "0",
    }, sezioni=Sezione.objects.all())  # fmt: skip
    assert form.is_valid(), form.errors
    assert list(servizi.salva_servizio(form, segr).qualifiche_richieste.all()) == [blsd]
    # una qualifica già rinnovata non si avvisa come scaduta
    vecchia = qualifiche.registra_qualifica(s, blsd, OGGI - timedelta(days=800), segr)
    nuova = qualifiche.registra_qualifica(s, blsd, OGGI - timedelta(days=700), segr)
    assert qualifiche.da_avvisare() == [nuova]
    Qualifica.objects.filter(pk=nuova.pk).update(avvisata_il=timezone.now())
    assert qualifiche.da_avvisare() == []
    # correggendo il conseguimento si ricalcola la scadenza che era calcolata
    q = qualifiche.modifica_qualifica(
        nuova, segr, conseguita_il=OGGI - timedelta(days=100), scadenza=nuova.scadenza,
    )  # fmt: skip
    assert q.scadenza == qualifiche.scadenza_calcolata(blsd, OGGI - timedelta(days=100))
    # un tipo non più in uso: la qualifica si corregge lo stesso
    TipoQualifica.objects.filter(pk=blsd.pk).update(attivo=False)
    qualifiche.modifica_qualifica(vecchia, segr, conseguita_il=vecchia.conseguita_il, ente="ASP")
    TipoQualifica.objects.filter(pk=blsd.pk).update(attivo=True)
    # niente formule nel CSV
    Qualifica.objects.filter(pk=q.pk).update(ente="=HYPERLINK(1)")
    client.force_login(segr)
    testo = client.get(reverse("volontariato:qualifiche") + "?vista=tutte&formato=csv").content
    assert "'=HYPERLINK(1)" in testo.decode("utf-8-sig")
    # GDPR: l'esportazione porta gli attestati, l'anonimizzazione li cancella
    con_file = qualifiche.registra_qualifica(
        s, TipoQualifica.objects.get(nome="HACCP"), OGGI, segr, file=_pdf(), numero_attestato="X1"
    )  # fmt: skip
    assert "qualifiche" in gdpr.dati(s)
    nomi = zipfile.ZipFile(io.BytesIO(gdpr.esporta(s, segr))).namelist()
    assert any(n.startswith("attestati/") for n in nomi)
    percorso = con_file.file.path
    gdpr.anonimizza(s, segr, motivo="Richiesta", conferma=gdpr.PAROLA_CONFERMA)
    con_file.refresh_from_db()
    assert not con_file.file and con_file.numero_attestato == ""
    assert not os.path.exists(percorso)
