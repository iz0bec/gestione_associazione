# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Test delle presenze: entrata e uscita automatiche, letture doppie, dimenticanze,
# *              aggancio ai servizi dei volontari, correzioni, ore di volontariato, chiusura
# *              notturna, badge e tessere (anche digitali), pagine e permessi
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.urls import reverse
from django.utils import timezone

from apps.anagrafica.models import Soggetto
from apps.presenze import servizi
from apps.presenze.models import Impostazioni, Postazione, Presenza, Timbratura
from apps.soci import servizi as soci
from apps.soci.models import Sezione, TipologiaSocio
from apps.volontariato.models import Partecipazione, Prestazione, Servizio

pytestmark = pytest.mark.django_db
ANNO = date.today().year


@pytest.fixture
def segr(crea_utente):
    return crea_utente("segr", ruoli=["Segretario"])


@pytest.fixture
def mario():
    return Soggetto.objects.create(cognome="Rossi", nome="Mario")


def _ora(**delta):
    return timezone.now().replace(microsecond=0) - timedelta(**delta)


class TestTimbrature:
    def test_entrata_uscita_e_doppie(self, mario):
        _, p, testo = servizi.timbra(mario, _ora(hours=3))
        assert p.stato == "aperta" and testo.startswith("Ciao Mario: entrata")
        t, _, testo = servizi.timbra(mario, _ora(hours=3) + timedelta(seconds=20))
        assert t.esito == "doppia" and "già registrato" in testo
        _, p2, testo = servizi.timbra(mario, _ora(minutes=30))
        assert p2 == p and "uscita" in testo and "2 h 30" in testo
        p.refresh_from_db()
        assert p.stato == "chiusa" and p.durata == Decimal("2.5")

    def test_dimenticanze(self, mario):
        _, ieri, _ = servizi.timbra(mario, _ora(hours=30))
        _, oggi, _ = servizi.timbra(mario, _ora(hours=1))  # entrata: quella di ieri è incompleta
        ieri.refresh_from_db()
        assert ieri.stato == "incompleta" and oggi.stato == "aperta" and oggi != ieri
        altro = Soggetto.objects.create(cognome="Verdi", nome="Anna")
        _, p, testo = servizi.timbra(altro, _ora(minutes=5), verso="uscita")
        assert p.stato == "incompleta" and "manca l'entrata" in testo
        assert servizi.chiudi_giornate(timezone.now() + timedelta(hours=13)) == (1, 0)

    def test_lettura_vecchia_arrivata_in_ritardo(self, mario):
        servizi.timbra(mario, _ora(hours=2))
        _, vecchia, _ = servizi.timbra(mario, _ora(hours=30))  # dalla coda di un lettore
        assert vecchia.stato == "incompleta"
        assert list(servizi.presenti_ora()) == [Presenza.objects.get(stato="aperta")]

    def test_entrata_e_uscita_arrivate_in_ritardo(self, mario):
        # coda di un lettore rimasto senza rete, o segreteria che registra ieri a posteriori
        _, entrata, _ = servizi.timbra(mario, _ora(hours=30))
        assert entrata.stato == "incompleta"  # per ora senza uscita
        _, uscita, testo = servizi.timbra(mario, _ora(hours=27))
        assert uscita == entrata and "uscita" in testo
        entrata.refresh_from_db()
        assert entrata.stato == "chiusa" and entrata.durata == 3
        assert Presenza.objects.count() == 1

    def test_postazione_solo_uscite(self, mario):
        uscite = Postazione.objects.create(codice="uscita", nome="Uscita", modo="uscita",
                                           sezione=Sezione.predefinita())  # fmt: skip
        servizi.timbra(mario, _ora(hours=2))
        _, p, _ = servizi.timbra(mario, _ora(hours=1), postazione=uscite)
        assert p.stato == "chiusa" and uscite.pk == Postazione.objects.get().pk

    def test_aggancio_al_servizio(self, mario, segr):
        from apps.volontariato import servizi as vol

        inizio = _ora(hours=1)
        s = Servizio.objects.create(titolo="Presidio", inizio=inizio, fine=inizio + timedelta(hours=3),
                                    sezione=Sezione.predefinita(), creato_da=segr)  # fmt: skip
        _, p, _ = servizi.timbra(mario, inizio - timedelta(minutes=20))
        assert p.servizio == s
        assert s.partecipazioni.get().origine == Partecipazione.Origine.PRESENZE
        servizi.timbra(mario, inizio + timedelta(hours=2))
        assert servizi.presenze_per_servizio(s) == {mario.pk: Decimal("2.25")}
        vol.chiudi_servizio(s, segr, {mario: Decimal("2.25")})
        p.refresh_from_db()
        assert p.stato == "registrata"


class TestCorrezioniEOre:
    def test_correzione_e_ore(self, mario, segr):
        _, p, _ = servizi.timbra(mario, _ora(hours=30))
        servizi.timbra(mario, _ora(hours=2))  # la presenza di ieri diventa incompleta
        p.refresh_from_db()
        entrata = p.entrata
        servizi.correggi(p, segr, entrata=entrata, uscita=entrata + timedelta(hours=4),
                         nota="Uscita dimenticata")  # fmt: skip
        assert p.stato == "chiusa" and p.durata == 4
        with pytest.raises(servizi.OperazioneNonValida):
            servizi.correggi(p, segr, entrata=entrata, uscita=entrata - timedelta(hours=1))
        assert servizi.registra_ore(Presenza.objects.all(), segr) == 1
        p.refresh_from_db()
        assert p.stato == "registrata" and p.prestazione.ore == 4
        assert p.prestazione.descrizione == "Presenza in sede"
        assert servizi.registra_ore(Presenza.objects.all(), segr) == 0  # non due volte
        with pytest.raises(servizi.OperazioneNonValida):
            servizi.annulla(p, segr)

    def test_ore_automatiche_di_notte(self, mario):
        Impostazioni.objects.update_or_create(pk=1, defaults={"ore_automatiche": True})
        servizi.timbra(mario, _ora(hours=5))
        servizi.timbra(mario, _ora(hours=2))
        assert servizi.chiudi_giornate() == (0, 1)
        assert Prestazione.objects.get().ore == 3


class TestBadge:
    def test_badge_tessera_e_tessera_digitale(self, segr, mario):
        from apps.soci import tessera_digitale

        servizi.assegna_badge(" 04:a2 1f ", mario, segr)
        assert servizi.soggetto_da_codice("04:A21F") == mario
        with pytest.raises(servizi.OperazioneNonValida, match="già assegnato"):
            servizi.assegna_badge("04:A21F", mario, segr)
        sez = Sezione.predefinita()
        socio = soci.ammetti_socio(Soggetto.objects.create(cognome="Bianchi", nome="Anna"),
                                   TipologiaSocio.objects.get(nome="Ordinario"), segr, sezione=sez)  # fmt: skip
        soci.carica_lotto(segr, anno=ANNO, numero_da=500, numero_a=505, cifre=6, sezione=sez)
        t = soci.rilascia_tessera(socio, ANNO, segr, pagata_il=date.today(), metodo="contanti")
        t = soci.attribuisci_carta(t, segr, "000502")
        assert servizi.soggetto_da_codice(t.carta.codice) == socio.soggetto
        qr = "https://gestione.example.it/verifica-tessera/" + tessera_digitale.token_di(t) + "/"
        assert servizi.soggetto_da_codice(qr) == socio.soggetto
        Impostazioni.objects.update_or_create(pk=1, defaults={"tessera_come_badge": False})
        assert servizi.soggetto_da_codice(t.carta.codice) is None
        assert servizi.soggetto_da_codice("SCONOSCIUTO") is None


class TestPagine:
    def test_pagine_e_permessi(self, client, segr, mario, crea_utente):
        client.force_login(segr)
        r = client.post(reverse("presenze:oggi"), {
            "soggetto": mario.pk, "verso": "", "momento": timezone.localtime().strftime("%Y-%m-%dT%H:%M"),
        }, follow=True)  # fmt: skip
        assert "Ciao Mario: entrata" in r.content.decode()
        p = Presenza.objects.get()
        assert "Rossi Mario" in client.get(reverse("presenze:oggi")).content.decode()
        for nome in ("elenco", "badge", "postazioni", "impostazioni"):
            assert client.get(reverse(f"presenze:{nome}")).status_code == 200, nome
        assert client.get(p.get_absolute_url()).status_code == 200
        r = client.post(reverse("presenze:badge"), {"codice": "123", "soggetto": mario.pk})
        assert r.status_code == 302
        r = client.post(reverse("presenze:postazioni"), {
            "nome": "Ingresso", "codice": "sede-ingresso", "sezione": Sezione.predefinita().pk,
            "modo": "automatico", "attiva": "on",
        })  # fmt: skip
        assert r.status_code == 302 and Postazione.objects.filter(codice="sede-ingresso").exists()
        cons = crea_utente("cons", ruoli=["Consigliere"])
        client.force_login(cons)
        assert client.get(reverse("presenze:oggi")).status_code == 200
        assert client.post(reverse("presenze:oggi"), {}).status_code == 403
        assert client.get(reverse("presenze:impostazioni")).status_code == 403
        prot = crea_utente("prot", ruoli=["Addetto protocollo"])
        client.force_login(prot)
        assert client.get(reverse("presenze:oggi")).status_code == 403
        assert Timbratura.objects.count() == 1
