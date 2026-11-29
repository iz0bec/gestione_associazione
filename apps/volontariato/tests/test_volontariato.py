# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Test del volontariato: registro (numeri, cessazione, rientro), copertura assicurativa
# *              dei soci e degli esterni, iscrizione di più soci e automatica, servizi con presenze e
# *              ore occasionali, area personale, riepilogo con le ore dei progetti, pagine e permessi
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

import time
from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.urls import reverse
from django.utils import timezone

from apps.anagrafica.models import Soggetto
from apps.core.models import Organizzazione
from apps.soci import servizi as soci
from apps.soci.models import TipologiaSocio
from apps.volontariato import servizi
from apps.volontariato.models import Impostazioni, Servizio, Volontario

pytestmark = pytest.mark.django_db
ANNO = date.today().year


@pytest.fixture
def segr(crea_utente):
    return crea_utente("segr", ruoli=["Segretario"])


def _socio(utente, cognome="Rossi", tessera=True):
    s = soci.ammetti_socio(Soggetto.objects.create(cognome=cognome, nome="Mario"),
                           TipologiaSocio.objects.get(nome="Ordinario"), utente)  # fmt: skip
    if tessera:
        soci.rilascia_tessera(s, ANNO, utente, importo=Decimal("20"))
    return s


def _esterno(cognome="Bianchi"):
    return Soggetto.objects.create(cognome=cognome, nome="Anna")


def _imposta(**valori):
    Impostazioni.objects.update_or_create(pk=1, defaults=valori)


def _servizio(utente, ore_fa=None, **extra):
    inizio = timezone.now() + (timedelta(days=2) if ore_fa is None else -timedelta(hours=ore_fa))
    from apps.soci.models import Sezione

    return Servizio.objects.create(
        titolo="Presidio al monumento", inizio=inizio, fine=inizio + timedelta(hours=4),
        sezione=Sezione.predefinita(), creato_da=utente, **extra,
    )  # fmt: skip


class TestRegistro:
    def test_numeri_cessazione_e_rientro(self, segr):
        a = servizi.iscrivi(_esterno("Bianchi"), segr)
        b = servizi.iscrivi(_socio(segr).soggetto, segr)
        assert (a.numero, b.numero) == (1, 2) and b.sezione == b.socio.sezione
        with pytest.raises(servizi.OperazioneNonValida, match="già nel registro"):
            servizi.iscrivi(a.soggetto, segr)
        servizi.cessa(a, segr, motivo="Trasferito")
        c = servizi.iscrivi(a.soggetto, segr)  # rientra: nuova riga, nuovo numero
        assert c.numero == 3 and Volontario.objects.filter(soggetto=a.soggetto).count() == 2
        ente = Soggetto.objects.create(tipo=Soggetto.Tipo.ENTE, denominazione="Comune")
        with pytest.raises(servizi.OperazioneNonValida, match="solo persone"):
            servizi.iscrivi(ente, segr)

    def test_copertura(self, segr):
        tesserato, senza = _socio(segr), _socio(segr, "Verdi", tessera=False)
        assert servizi.copertura(tesserato.soggetto)[0] is True
        coperto, perche = servizi.copertura(senza.soggetto)
        assert not coperto and f"senza la tessera {ANNO}" in perche
        esterno = _esterno()
        assert servizi.copertura(esterno)[0] is False
        servizi.iscrivi(esterno, segr, polizza="Assicura n. 1",
                        polizza_scadenza=date.today() + timedelta(days=30))  # fmt: skip
        assert servizi.copertura(esterno) == (True, "polizza Assicura n. 1")
        assert servizi.copertura(esterno, date.today() + timedelta(days=60))[0] is False
        _imposta(soci_assicurati=False)
        assert servizi.copertura(tesserato.soggetto)[0] is False


class TestIscrizioneSoci:
    def test_massiva(self, segr):
        in_regola, senza = _socio(segr), _socio(segr, "Verdi", tessera=False)
        gia = _socio(segr, "Neri")
        servizi.iscrivi(gia.soggetto, segr)
        assert list(servizi.soci_iscrivibili(anno=ANNO)) == [in_regola]
        assert set(servizi.soci_iscrivibili(criterio="attivi")) == {in_regola, senza}
        nuove = servizi.iscrivi_soci(servizi.soci_iscrivibili(criterio="attivi"), segr)
        assert len(nuove) == 2 and all(v.origine == "massiva" for v in nuove)

    def test_massiva_dalla_pagina(self, client, segr):
        a, _ = _socio(segr), _socio(segr, "Verdi")
        client.force_login(segr)
        dati = {"criterio": "in_regola", "anno": ANNO, "sezione": "", "data": date.today()}
        r = client.get(reverse("volontariato:iscrivi_soci"), dati)
        assert "2 soci da iscrivere" in r.content.decode()
        r = client.post(reverse("volontariato:iscrivi_soci"), {**dati, "soci": [a.pk]})
        assert r.status_code == 302
        assert Volontario.objects.attivi().get().soggetto == a.soggetto

    def test_automatica_al_rilascio_della_tessera(self, segr, django_capture_on_commit_callbacks):
        _imposta(iscrizione_automatica="tessera")
        s = _socio(segr, tessera=False)
        with django_capture_on_commit_callbacks(execute=True):
            soci.rilascia_tessera(s, ANNO, segr, importo=Decimal("20"))
        v = Volontario.objects.get(soggetto=s.soggetto)
        assert v.origine == "automatica"
        _imposta(iscrizione_automatica="no")
        altro = _socio(segr, "Verdi", tessera=False)
        with django_capture_on_commit_callbacks(execute=True):
            soci.rilascia_tessera(altro, ANNO, segr, importo=Decimal("20"))
        assert not Volontario.objects.filter(soggetto=altro.soggetto).exists()


class TestServizi:
    def test_iscrizioni_posti_e_presenze(self, segr):
        _imposta(iscrizione_automatica="servizio")
        s = _servizio(segr, posti=2)
        socio, esterno = _socio(segr), _esterno()
        _, avviso = servizi.iscrivi_a_servizio(s, socio.soggetto)
        assert avviso is None
        _, avviso = servizi.iscrivi_a_servizio(s, esterno)
        assert "nessuna copertura" in avviso
        with pytest.raises(servizi.OperazioneNonValida, match="posti"):
            servizi.iscrivi_a_servizio(s, _esterno("Gialli"))
        avvisi = servizi.chiudi_servizio(s, segr, {socio.soggetto: Decimal("4"),
                                                    esterno: Decimal("2.5")})  # fmt: skip
        s.refresh_from_db()
        assert s.stato == "svolto" and s.prestazioni.count() == 2
        # il socio entra nel registro al primo servizio; l'esterno resta occasionale
        assert Volontario.objects.get(soggetto=socio.soggetto).origine == "automatica"
        assert s.prestazioni.get(soggetto=esterno).occasionale
        assert any("occasionali" in a for a in avvisi) and any("copertura" in a for a in avvisi)
        with pytest.raises(servizi.OperazioneNonValida):
            servizi.chiudi_servizio(s, segr, {socio.soggetto: Decimal("1")})

    def test_chiusura_dalla_pagina_e_assenti(self, client, segr):
        s = _servizio(segr, ore_fa=5)
        a, b = _socio(segr), _socio(segr, "Verdi")
        pa, _ = servizi.iscrivi_a_servizio(s, a.soggetto)
        pb, _ = servizi.iscrivi_a_servizio(s, b.soggetto)
        client.force_login(segr)
        assert "Conferma le presenze" in client.get(s.get_absolute_url()).content.decode()
        client.post(reverse("volontariato:servizio_azione", args=[s.pk, "chiudi"]),
                    {f"presente_{pa.pk}": "1", f"ore_{pa.pk}": "3,5"})  # fmt: skip
        pa.refresh_from_db()
        pb.refresh_from_db()
        assert (pa.stato, pb.stato) == ("presente", "assente")
        assert s.prestazioni.get().ore == Decimal("3.5")

    def test_ore_libere_e_riepilogo_con_i_progetti(self, client, segr):
        from apps.progetti.models import OreVolontariato

        _imposta(tariffa_oraria=Decimal("20"))
        socio, esterno = _socio(segr), _esterno()
        client.force_login(segr)
        r = client.post(reverse("volontariato:ore"), {
            "soggetto": socio.soggetto.pk, "data": date.today(), "ore": "2",
            "descrizione": "Riordino archivio",
        }, follow=True)  # fmt: skip
        assert "Registrate 2" in r.content.decode()
        from apps.progetti import servizi as progetti
        from apps.progetti.forms import ProgettoForm

        form = ProgettoForm(data={"titolo": "Mostra", "sintesi": "s", "responsabile": segr.pk})
        assert form.is_valid(), form.errors
        p = progetti.crea_progetto(form, segr)
        OreVolontariato.objects.create(progetto=p, soggetto=esterno, data=date.today(),
                                       ore=Decimal("3"))  # fmt: skip
        r = servizi.riepilogo(ANNO)
        assert (r["persone"], r["soci"], r["non_soci"]) == (2, 1, 1)
        assert r["ore"] == Decimal("5") and r["valore"] == Decimal("100")
        pagina = client.get(reverse("volontariato:riepilogo")).content.decode()
        assert "occasionale" in pagina
        pdf = client.get(reverse("volontariato:attestato", args=[esterno.pk, ANNO]))
        assert pdf.status_code == 200 and pdf["Content-Type"] == "application/pdf"


class TestPagine:
    def test_pagine_e_permessi(self, client, segr, crea_utente):
        v = servizi.iscrivi(_socio(segr).soggetto, segr)
        s = _servizio(segr)
        client.force_login(segr)
        for url in [reverse("volontariato:registro"), v.get_absolute_url(),
                    reverse("volontariato:servizi"), s.get_absolute_url(),
                    reverse("volontariato:ore"), reverse("volontariato:riepilogo"),
                    reverse("volontariato:impostazioni"), reverse("volontariato:iscrivi"),
                    reverse("volontariato:servizio_nuovo")]:  # fmt: skip
            assert client.get(url).status_code == 200, url
        r = client.get(reverse("volontariato:registro_pdf"))
        assert r["Content-Type"] == "application/pdf"
        from apps.calendario import servizi as calendario

        impegni = calendario.eventi(segr, dal=date.today(), al=date.today() + timedelta(days=7))
        assert any(e.titolo == "Volontari: Presidio al monumento" for e in impegni)
        cons = crea_utente("cons", ruoli=["Consigliere"])
        client.force_login(cons)
        assert client.get(reverse("volontariato:registro")).status_code == 200
        assert client.get(reverse("volontariato:iscrivi")).status_code == 403
        assert client.post(reverse("volontariato:ore"), {}).status_code == 403
        prog = crea_utente("prog", ruoli=["Addetto protocollo"])
        client.force_login(prog)
        assert client.get(reverse("volontariato:registro")).status_code == 403

    def test_area_personale(self, client, segr):
        Organizzazione.objects.update_or_create(pk=1, defaults={"area_soci": True})
        socio = _socio(segr)
        s = _servizio(segr)
        from apps.area import servizi as area

        sessione = client.session
        sessione[area.CHIAVE] = socio.soggetto.pk
        sessione[area.SCADENZA] = time.time() + 3600
        sessione.save()
        assert "Volontariato" not in client.get(reverse("area:area")).content.decode()
        assert client.post(reverse("area:servizio_iscrivi", args=[s.pk])).status_code == 404
        _imposta(turni_area_personale=True)
        assert "Presidio al monumento" in client.get(reverse("area:area")).content.decode()
        client.post(reverse("area:servizio_iscrivi", args=[s.pk]))
        p = s.partecipazioni.get()
        assert p.soggetto == socio.soggetto and p.origine == "area"
        client.post(reverse("area:servizio_ritira", args=[s.pk]))
        p.refresh_from_db()
        assert p.stato == "ritirato"

    def test_dalla_scheda_del_socio(self, client, segr):
        socio = _socio(segr)
        client.force_login(segr)
        pagina = client.get(reverse("soci:dettaglio", args=[socio.pk])).content.decode()
        assert f"/volontariato/iscrivi/?soggetto={socio.soggetto_id}" in pagina
        r = client.get(reverse("volontariato:iscrivi"), {"soggetto": socio.soggetto_id})
        assert f'value="{socio.soggetto_id}" selected' in r.content.decode()
        v = servizi.iscrivi(socio.soggetto, segr)
        pagina = client.get(reverse("soci:dettaglio", args=[socio.pk])).content.decode()
        assert f"Volontario n. {v.numero}" in pagina
