# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Test dell'avviso «le email non partono» (nessun server generale né di riserva)
# *              e del pulsante che indica un servizio come server generale.
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************
import pytest
from django.urls import reverse

from apps.core import invio
from apps.core.models import Organizzazione, ServizioInvio

pytestmark = pytest.mark.django_db


@pytest.fixture
def smtp_reale(monkeypatch):
    monkeypatch.setattr(invio, "invio_reale", lambda: True)
    monkeypatch.setattr(invio, "stato_env", lambda: {"configurato": False})
    Organizzazione.objects.filter(pk=Organizzazione.corrente().pk).update(invio_email=True)


def _servizio(nome, **kw):
    dati = {"nome": nome, "tipo": "email", "indirizzo": f"{nome}@example.org",
            "server": "smtp.example.org", "porta": 587}  # fmt: skip
    dati.update(kw)
    return ServizioInvio.objects.create(**dati)


def test_avviso_e_servizio_unico(smtp_reale, admin_client):
    assert invio.senza_server() == {"unico": None, "servizi": 0}
    _servizio("pec", tipo="pec")
    s = _servizio("segreteria")
    assert invio.senza_server() == {"unico": s, "servizi": 1}
    pagina = admin_client.get(reverse("core:cruscotto")).content.decode()
    assert "Le email non partono" in pagina and "Usa «segreteria»" in pagina
    admin_client.post(reverse("core:servizio_generale", args=[s.pk]), {"torna": "cruscotto"})
    s.refresh_from_db()
    assert s.generale and invio.senza_server() is None
    assert (
        "Le email non partono" not in admin_client.get(reverse("core:cruscotto")).content.decode()
    )


def test_niente_avviso_con_riserva_o_invio_spento(smtp_reale, monkeypatch):
    Organizzazione.objects.update(invio_email=False)
    assert invio.senza_server() is None
    Organizzazione.objects.update(invio_email=True)
    monkeypatch.setattr(invio, "stato_env", lambda: {"configurato": True})
    assert invio.senza_server() is None


def test_rendi_generale_sposta_e_rifiuta_la_pec(smtp_reale):
    a, b = _servizio("a", generale=True), _servizio("b")
    invio.rendi_generale(b)
    a.refresh_from_db()
    assert not a.generale and ServizioInvio.objects.get(generale=True) == b
    with pytest.raises(ValueError):
        invio.rendi_generale(_servizio("p", tipo="pec"))
