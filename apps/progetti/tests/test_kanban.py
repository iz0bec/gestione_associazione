# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Test della vista Kanban delle idee: colonne, filtri, spostamenti (script e menu),
# *              regole di stato e permessi.
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

import pytest
from django.urls import reverse

from apps.progetti import servizi
from apps.progetti.forms import IdeaForm
from apps.progetti.models import Idea

pytestmark = pytest.mark.django_db
AJAX = {"HTTP_X_REQUESTED_WITH": "XMLHttpRequest"}


def _idea(utente, titolo="Mostra", **extra):
    form = IdeaForm(data={"titolo": titolo, "descrizione": "x", "fonte": "interna"} | extra)
    assert form.is_valid(), form.errors
    return servizi.crea_idea(form, utente)


@pytest.fixture
def segretario(client_ruolo):
    return client_ruolo("Segretario")


class TestVista:
    def test_colonne_e_filtri(self, segretario):
        a = _idea(segretario.utente, "Viaggio a Redipuglia", priorita="")
        b = _idea(segretario.utente, "Restauro lapide")
        servizi.cambia_stato_idea(b, Idea.Stato.ACCANTONATA, segretario.utente, "Mancano fondi")
        r = segretario.get(reverse("progetti:idee_kanban"))
        testo = r.content.decode()
        assert r.status_code == 200
        for etichetta in ("Nuova", "In valutazione", "Approvata (progetto)", "Accantonata"):
            assert etichetta in testo
        assert a.codice in testo and "Mancano fondi" in testo and 'draggable="true"' in testo
        r = segretario.get(reverse("progetti:idee_kanban") + "?q=lapide")
        assert b.codice in r.content.decode() and a.codice not in r.content.decode()

    def test_consigliere_vede_ma_non_sposta(self, client_ruolo, segretario):
        idea = _idea(segretario.utente)
        c = client_ruolo("Consigliere", username="cons")
        r = c.get(reverse("progetti:idee_kanban"))
        assert r.status_code == 200 and idea.codice in r.content.decode()
        assert 'draggable="true"' not in r.content.decode()
        r = c.post(reverse("progetti:idea_sposta", args=[idea.pk]), {"stato": "valutazione"})
        assert r.status_code == 403


class TestSpostamenti:
    def test_script(self, segretario):
        idea = _idea(segretario.utente)
        url = reverse("progetti:idea_sposta", args=[idea.pk])
        r = segretario.post(url, {"stato": "valutazione"}, **AJAX)
        assert r.json() == {"ok": True, "stato": "valutazione", "etichetta": "In valutazione"}
        r = segretario.post(url, {"stato": "accantonata"}, **AJAX)
        assert r.status_code == 400 and "perché" in r.json()["messaggio"]
        r = segretario.post(url, {"stato": "approvata"}, **AJAX)
        assert r.status_code == 400 and "progetto" in r.json()["messaggio"]
        idea.refresh_from_db()
        assert idea.stato == "valutazione"

    def test_menu_senza_script(self, segretario):
        idea = _idea(segretario.utente)
        r = segretario.post(reverse("progetti:idea_sposta", args=[idea.pk]),
                            {"stato": "accantonata", "motivo": "Doppione", "ritorno": "?q=x"})  # fmt: skip
        assert r.status_code == 302 and r["Location"].endswith("/progetti/idee/kanban/?q=x")
        idea.refresh_from_db()
        assert (idea.stato, idea.motivo_stato) == ("accantonata", "Doppione")

    def test_approvata_non_si_sposta(self, segretario):
        from apps.progetti.forms import ProgettoForm

        idea = _idea(segretario.utente)
        form = ProgettoForm(
            data={"titolo": "P", "sintesi": "s", "responsabile": segretario.utente.pk}
        )
        assert form.is_valid()
        servizi.crea_progetto(form, segretario.utente, idea=idea)
        r = segretario.post(reverse("progetti:idea_sposta", args=[idea.pk]), {"stato": "nuova"},
                            **AJAX)  # fmt: skip
        assert r.status_code == 400
