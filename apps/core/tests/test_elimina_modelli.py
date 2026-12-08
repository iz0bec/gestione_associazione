# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Test dell'eliminazione dei modelli (stampa, email, protocollo): conferma,
# *              lucchetto contro l'eliminazione accidentale, modelli usati da invii automatici,
# *              permessi e registro attività.
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

import pytest
from django.urls import reverse

from apps.comunicazioni.models import Automazione, Modello
from apps.core.models import EventoAudit
from apps.documenti.models import ModelloStampa
from apps.protocollo.models import ModelloProtocollo

pytestmark = pytest.mark.django_db


def _nuovi():
    return [
        (ModelloStampa.objects.create(nome="Prova stampa", titolo="T", corpo="Testo"),
         "documenti:elimina", "documenti:modifica"),
        (Modello.objects.create(nome="Prova email", oggetto="O", corpo="Testo"),
         "comunicazioni:modello_elimina", "comunicazioni:modello"),
        (ModelloProtocollo.objects.create(nome="Prova protocollo", oggetto="O"),
         "protocollo:modello_elimina", "protocollo:modello"),
    ]  # fmt: skip


def test_elimina_con_lucchetto(crea_utente, client):
    client.force_login(crea_utente("admin", ruoli=["Amministratore di sistema"]))
    for obj, elimina, modifica in _nuovi():
        pagina = client.get(reverse(modifica, args=[obj.pk])).content.decode()
        assert "Elimina" in pagina
        obj.protetto = True
        obj.save()
        pagina = client.get(reverse(modifica, args=[obj.pk])).content.decode()
        assert "ti-lock" in pagina and reverse(elimina, args=[obj.pk]) not in pagina
        assert "data-conferma-sblocco" in pagina  # togliere il lucchetto chiede conferma
        client.post(reverse(elimina, args=[obj.pk]))
        assert type(obj).objects.filter(pk=obj.pk).exists()  # protetto: resta
        obj.protetto = False
        obj.save()
        assert client.post(reverse(elimina, args=[obj.pk])).status_code == 302
        assert not type(obj).objects.filter(pk=obj.pk).exists()
        assert EventoAudit.objects.filter(
            azione="eliminazione", oggetto_descrizione__contains=obj.nome
        ).exists()


def test_modello_usato_da_invio_automatico(crea_utente, client):
    client.force_login(crea_utente("admin", ruoli=["Amministratore di sistema"]))
    m = Modello.objects.create(nome="Auguri", oggetto="Auguri", corpo="Auguri")
    a = Automazione.objects.first()
    if a is None:
        pytest.skip("nessuna automazione predefinita")
    a.modello, a.attiva = m, True
    a.save()
    client.post(reverse("comunicazioni:modello_elimina", args=[m.pk]))
    assert Modello.objects.filter(pk=m.pk).exists()
    a.attiva = False
    a.save()
    client.post(reverse("comunicazioni:modello_elimina", args=[m.pk]))
    assert not Modello.objects.filter(pk=m.pk).exists()


def test_senza_permesso(crea_utente, client):
    obj = ModelloStampa.objects.create(nome="Da tenere", titolo="T", corpo="Testo")
    client.force_login(crea_utente("lettore", ruoli=["Revisore"]))
    assert client.post(reverse("documenti:elimina", args=[obj.pk])).status_code == 403
    assert ModelloStampa.objects.filter(pk=obj.pk).exists()
