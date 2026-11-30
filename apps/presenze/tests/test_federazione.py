# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Postazioni di tutta la federazione (senza sezione): presenze nella sezione del
# *              socio, scelta riservata a chi non è limitato ad alcune sezioni
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************
from datetime import date

import pytest
from django.utils import timezone

from apps.anagrafica.models import Soggetto
from apps.presenze import servizi
from apps.presenze.forms import PostazioneForm
from apps.presenze.models import Postazione
from apps.soci import servizi as soci
from apps.soci.models import Sezione, TipologiaSocio

pytestmark = pytest.mark.django_db


def test_presenza_nella_sezione_del_socio(crea_utente):
    segretario = crea_utente("segr", ruoli=["Segretario"])
    ruoti = Sezione.objects.create(codice="RUO", nome="Ruoti")
    federazione = Postazione.objects.create(codice="fed", nome="Federazione", sezione=None)
    socio = Soggetto.objects.create(cognome="Rossi", nome="Mario")
    soci.ammetti_socio(socio, TipologiaSocio.objects.get(nome="Ordinario"), segretario,
                       data_ammissione=date(2020, 1, 1), sezione=ruoti)  # fmt: skip
    _, presenza, _ = servizi.timbra(socio, timezone.now(), postazione=federazione)
    assert presenza.sezione == ruoti and presenza.postazione == federazione
    ospite = Soggetto.objects.create(cognome="Bianchi", nome="Anna")
    _, presenza, _ = servizi.timbra(ospite, timezone.now(), postazione=federazione)
    assert presenza.sezione == Sezione.predefinita()


def test_tutta_la_federazione_solo_senza_limiti_di_sezione():
    tutte = Sezione.objects.all()
    dati = {"nome": "Banco", "codice": "banco", "modo": "automatico", "attiva": "on"}
    modulo = PostazioneForm(dati, sezioni=tutte, tutte=True)
    assert modulo.is_valid(), modulo.errors
    assert modulo.fields["sezione"].empty_label == "Tutta la federazione"
    assert not PostazioneForm(dati, sezioni=tutte, tutte=False).is_valid()
