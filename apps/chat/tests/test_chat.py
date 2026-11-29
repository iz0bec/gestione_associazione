# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Test della chat interna: conversazioni a due e di gruppo, non letti, ritiro,
# *              riservatezza (solo i partecipanti, nemmeno l'amministratore), pagine HTMX
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

import pytest
from django.test import Client
from django.urls import reverse

from apps.chat import servizi
from apps.chat.models import Messaggio

pytestmark = pytest.mark.django_db


@pytest.fixture
def anna(crea_utente):
    return crea_utente("anna", ruoli=["Segretario"], first_name="Anna", last_name="Rossi")


@pytest.fixture
def bruno(crea_utente):
    return crea_utente("bruno", ruoli=["Tesoriere"], first_name="Bruno", last_name="Verdi")


@pytest.fixture
def carla(crea_utente):
    return crea_utente("carla", ruoli=["Consigliere"], first_name="Carla", last_name="Neri")


def _client(utente):
    c = Client()
    c.force_login(utente)
    return c


def test_tutti_i_ruoli_usano_la_chat_ma_non_chi_non_ha_ruolo(anna, bruno, crea_utente):
    senza = crea_utente("senza")
    assert set(servizi.utenti_chat()) == {anna, bruno}
    with pytest.raises(servizi.OperazioneNonValida, match="non può usare la chat"):
        servizi.conversazione_diretta(anna, senza)
    assert _client(senza).get(reverse("chat:elenco")).status_code == 403


def test_conversazione_diretta_unica_e_non_letti(anna, bruno):
    c = servizi.conversazione_diretta(anna, bruno)
    assert servizi.conversazione_diretta(bruno, anna) == c
    assert c.nome_per(anna) == "Bruno Verdi" and c.nome_per(bruno) == "Anna Rossi"
    servizi.invia(c, anna, "Ciao Bruno")
    m = servizi.invia(c, anna, "  ci sei?  ")
    assert m.testo == "ci sei?"
    assert servizi.non_letti(bruno) == 2 and servizi.non_letti(anna) == 0
    assert servizi.conversazioni_di(bruno).get().non_letti == 2
    servizi.segna_letti(c, bruno)
    assert servizi.non_letti(bruno) == 0
    servizi.segna_letti(c, bruno, 0)  # il segno non torna indietro
    assert servizi.non_letti(bruno) == 0
    with pytest.raises(servizi.OperazioneNonValida, match="vuoto"):
        servizi.invia(c, bruno, "   ")
    with pytest.raises(servizi.OperazioneNonValida, match="troppo lungo"):
        servizi.invia(c, bruno, "x" * 4001)


def test_gruppo_aggiungi_ed_esci(anna, bruno, carla):
    g = servizi.crea_gruppo(anna, "Consiglio", [bruno])
    servizi.invia(g, anna, "Prima dell'arrivo di Carla")
    assert servizi.aggiungi(g, bruno, [carla]) == [carla]
    assert servizi.non_letti(carla) == 0  # vede solo i messaggi da quando entra
    servizi.invia(g, bruno, "Benvenuta")
    assert servizi.non_letti(carla) == 1 and servizi.non_letti(anna) == 1
    servizi.esci(g, carla)
    assert not servizi.conversazioni_di(carla).exists()
    with pytest.raises(servizi.OperazioneNonValida, match="Non partecipi"):
        servizi.invia(g, carla, "ci sono ancora?")
    avvisi = list(g.messaggi.filter(sistema=True).values_list("testo", flat=True))
    assert avvisi == ["Anna Rossi ha creato il gruppo.", "Bruno Verdi ha aggiunto Carla Neri.",
                      "Carla Neri ha lasciato il gruppo."]  # fmt: skip
    with pytest.raises(servizi.OperazioneNonValida, match="nome"):
        servizi.crea_gruppo(anna, " ", [bruno])
    d = servizi.conversazione_diretta(anna, bruno)
    with pytest.raises(servizi.OperazioneNonValida, match="solo ai gruppi"):
        servizi.aggiungi(d, anna, [carla])


def test_ritiro_solo_dei_propri(anna, bruno):
    c = servizi.conversazione_diretta(anna, bruno)
    m = servizi.invia(c, anna, "Testo sbagliato")
    with pytest.raises(servizi.OperazioneNonValida, match="solo i tuoi"):
        servizi.ritira(m, bruno)
    servizi.ritira(m, anna)
    m.refresh_from_db()
    assert m.testo == "" and m.ritirato_il and servizi.non_letti(bruno) == 0


def test_riservatezza_anche_per_l_amministratore(anna, bruno, crea_utente):
    admin = crea_utente("capo", ruoli=["Amministratore di sistema"], is_superuser=True)
    c = servizi.conversazione_diretta(anna, bruno)
    m = servizi.invia(c, anna, "Riservato")
    a = _client(admin)
    assert a.get(reverse("chat:conversazione", args=[c.pk])).status_code == 404
    assert a.get(reverse("chat:messaggi", args=[c.pk])).status_code == 404
    assert a.post(reverse("chat:invia", args=[c.pk]), {"testo": "x"}).status_code == 404
    assert a.post(reverse("chat:ritira", args=[m.pk])).status_code == 404
    assert "Riservato" not in a.get(reverse("chat:elenco")).content.decode()


def test_pagine(anna, bruno, carla):
    a, b = _client(anna), _client(bruno)
    r = a.get(reverse("chat:con", args=[bruno.pk]))
    c = servizi.conversazioni_di(anna).get()
    assert r["Location"] == c.get_absolute_url()
    assert a.get(c.get_absolute_url()).status_code == 200
    # invio con HTMX: 204 e l'evento che fa chiedere subito i nuovi messaggi
    r = a.post(
        reverse("chat:invia", args=[c.pk]), {"testo": "Ciao <b>Bruno</b>"}, HTTP_HX_REQUEST="true"
    )
    assert r.status_code == 204 and r["HX-Trigger"] == "chat-nuovi"
    r = a.post(reverse("chat:invia", args=[c.pk]), {"testo": " "}, HTTP_HX_REQUEST="true")
    assert r.status_code == 422 and "vuoto" in r.content.decode()
    # il contatore della barra e la lettura con i messaggi nuovi
    assert ">1<" in b.get(reverse("chat:contatore")).content.decode()
    pezzo = b.get(reverse("chat:messaggi", args=[c.pk]), {"dopo": 0}).content.decode()
    assert "Ciao &lt;b&gt;Bruno&lt;/b&gt;" in pezzo and 'id="chat-coda"' in pezzo
    ultimo = Messaggio.objects.latest("pk").pk
    assert f"dopo={ultimo}" in pezzo
    assert b.get(reverse("chat:contatore")).content.decode().strip() == ""
    vuoto = b.get(reverse("chat:messaggi", args=[c.pk]), {"dopo": ultimo}).content.decode()
    assert "chat-fumetto" not in vuoto and f"dopo={ultimo}" in vuoto
    # nuovo gruppo dal modulo, aggiunta e uscita
    r = a.post(reverse("chat:nuova"), {"persone": [bruno.pk, carla.pk], "titolo": ""})
    assert r.status_code == 200 and "dai un nome al gruppo" in r.content.decode()
    r = a.post(reverse("chat:nuova"), {"persone": [bruno.pk], "titolo": "Direttivo"})
    g = servizi.conversazioni_di(anna).get(titolo="Direttivo")
    assert r["Location"] == g.get_absolute_url()
    a.post(reverse("chat:aggiungi", args=[g.pk]), {"persone": [carla.pk]})
    assert servizi.conversazioni_di(carla).filter(pk=g.pk).exists()
    assert "Direttivo" in a.get(reverse("chat:elenco")).content.decode()
    r = _client(carla).post(reverse("chat:esci", args=[g.pk]))
    assert r["Location"] == reverse("chat:elenco")


def test_contatore_consentito_con_password_da_cambiare(anna):
    anna.deve_cambiare_password = True
    anna.save()
    a = _client(anna)
    assert a.get(reverse("chat:contatore"), HTTP_HX_REQUEST="true").status_code == 200
    assert a.get(reverse("chat:elenco")).status_code == 302


def test_pannello_laterale(anna, bruno, carla):
    from django.utils import timezone

    a = _client(anna)
    pagina = a.get(reverse("core:cruscotto")).content.decode()
    assert 'id="pannello-chat"' in pagina and "data-chat-pannello" in pagina
    # sulle pagine della chat il pannello non c'è (l'icona porta alla chat completa)
    assert 'id="pannello-chat"' not in a.get(reverse("chat:elenco")).content.decode()
    # connessi ora: solo chi ha usato il programma negli ultimi minuti
    bruno.ultima_attivita = timezone.now()
    bruno.save()
    pezzo = a.get(reverse("chat:pannello")).content.decode()
    assert "Bruno Verdi" in pezzo and "Carla Neri" not in pezzo
    # dal pannello si apre la conversazione a due, si scrive e i messaggi arrivano ogni 3 secondi
    pezzo = a.get(reverse("chat:pannello_con", args=[bruno.pk])).content.decode()
    c = servizi.conversazioni_di(anna).get()
    assert "data-chat-modulo" in pezzo and "every 3s" in pezzo and "ogni=3" in pezzo
    servizi.invia(c, bruno, "Guardi tu il protocollo 123?")
    assert ">1<" in a.get(reverse("chat:pannello")).content.decode()  # non letti in elenco
    pezzo = a.get(reverse("chat:messaggi", args=[c.pk]), {"dopo": 0, "ogni": "3"}).content.decode()
    assert "protocollo 123" in pezzo and "every 3s" in pezzo and "ti-trash" not in pezzo
    pezzo = a.get(reverse("chat:pannello_conversazione", args=[c.pk])).content.decode()
    assert "protocollo 123" in pezzo
    # chi non partecipa non la apre nemmeno dal pannello
    assert (
        _client(carla).get(reverse("chat:pannello_conversazione", args=[c.pk])).status_code == 404
    )


def test_niente_pannello_nelle_pagine_dell_account(anna):
    anna.deve_cambiare_password = True
    anna.save()
    pagina = _client(anna).get(reverse("account_change_password")).content.decode()
    assert 'id="pannello-chat"' not in pagina


def _idea(utente):
    from apps.progetti import servizi as progetti
    from apps.progetti.forms import IdeaForm

    form = IdeaForm(data={"titolo": "Mostra fotografica", "descrizione": "x", "fonte": "interna"})
    assert form.is_valid(), form.errors
    return progetti.crea_idea(form, utente)


def test_stanza_di_una_scheda(anna, bruno, carla):
    idea = _idea(anna)
    pagina = reverse("progetti:idea", args=[idea.pk])
    a, b = _client(anna), _client(bruno)
    # nel pannello, sulla scheda: la proposta di avviare la discussione
    pezzo = a.get(reverse("chat:pannello"), {"pagina": pagina}).content.decode()
    assert f"Idea {idea.codice}" in pezzo and "Avvia una discussione" in pezzo
    assert (
        "Su questa pagina"
        not in a.get(reverse("chat:pannello"), {"pagina": "/soci/"}).content.decode()
    )
    pezzo = a.post(reverse("chat:pannello_stanza"), {"pagina": pagina}).content.decode()
    stanza = servizi.stanza_esistente(idea)
    assert stanza.stanza and stanza.titolo == f"Idea {idea.codice}" and "data-chat-modulo" in pezzo
    servizi.invia(stanza, anna, "Che ne pensate?")
    # l'icona della barra segnala la discussione a chi apre la scheda; chi la apre ci entra
    assert "discussione su questa pagina" in b.get(pagina).content.decode()
    assert (
        "Apri la discussione · 1 messaggio"
        in b.get(reverse("chat:pannello"), {"pagina": pagina}).content.decode()
    )
    b.post(reverse("chat:pannello_stanza"), {"pagina": pagina})
    servizi.invia(stanza, bruno, "Mi piace")
    assert servizi.non_letti(anna) == 1
    assert servizi.conversazioni_di(anna).filter(pk=stanza.pk).count() == 1  # una sola stanza
    with pytest.raises(servizi.OperazioneNonValida, match="chi la apre"):
        servizi.aggiungi(stanza, anna, [carla])
    # la pagina intera della discussione porta alla scheda
    assert pagina in a.get(stanza.get_absolute_url()).content.decode()


def test_stanza_solo_a_chi_vede_la_scheda(anna, bruno, carla):
    from unittest import mock

    from django.contrib.auth.models import Group

    from apps.bacheca import servizi as bacheca
    from apps.bacheca.forms import AvvisoForm

    form = AvvisoForm(data={"titolo": "Riservato", "testo": "x", "firma": "Il direttivo",
                            "destinatari": [Group.objects.get(name="Segretario").pk]})  # fmt: skip
    assert form.is_valid()
    avviso = bacheca.salva(form, anna)
    with mock.patch("apps.core.avvisi.avvisa"):
        bacheca.pubblica(avviso, anna)
    pagina = reverse("bacheca:avviso", args=[avviso.pk])
    stanza = servizi.entra_in_stanza(avviso, anna)
    # Carla (consigliere) non vede l'avviso: né la proposta nel pannello, né la stanza
    c = _client(carla)
    assert (
        "Su questa pagina"
        not in c.get(reverse("chat:pannello"), {"pagina": pagina}).content.decode()
    )
    assert c.post(reverse("chat:pannello_stanza"), {"pagina": pagina}).status_code == 404
    with pytest.raises(servizi.OperazioneNonValida):
        servizi.entra_in_stanza(avviso, carla)
    # se la scheda smette di essere visibile, si esce dalla discussione
    servizi.entra_in_stanza(avviso, anna)
    anna.groups.clear()
    anna.groups.add(Group.objects.get(name="Consigliere"))
    anna = type(anna).objects.get(pk=anna.pk)  # permessi ricaricati
    assert _client(anna).get(stanza.get_absolute_url()).status_code == 404
    assert not servizi.conversazioni_di(anna).filter(pk=stanza.pk).exists()


def test_avviso_a_chi_non_e_connesso(anna, bruno, carla, django_capture_on_commit_callbacks):
    from unittest import mock

    from django.utils import timezone

    c = servizi.crea_gruppo(anna, "Direttivo", [bruno, carla])
    carla.ultima_attivita = timezone.now()  # Carla è connessa: non serve avvisarla
    carla.save()
    with (
        mock.patch("apps.core.avvisi.avvisa") as avvisa,
        django_capture_on_commit_callbacks(execute=True),
    ):
        servizi.invia(c, anna, "Testo riservato della riunione")
    tipo, testo = avvisa.call_args.args
    filtro = avvisa.call_args.kwargs["filtro"]
    assert tipo == "chat" and "Anna Rossi ti ha scritto in chat nel gruppo «Direttivo»" in testo
    assert "riservato" not in testo  # mai il testo del messaggio
    assert filtro(bruno) and not filtro(carla) and not filtro(anna)
    # finché Bruno non legge, i messaggi successivi non lo avvisano di nuovo
    with (
        mock.patch("apps.core.avvisi.avvisa") as avvisa,
        django_capture_on_commit_callbacks(execute=True),
    ):
        servizi.invia(c, anna, "Altro")
    assert not avvisa.called
    servizi.segna_letti(c, bruno)
    with (
        mock.patch("apps.core.avvisi.avvisa") as avvisa,
        django_capture_on_commit_callbacks(execute=True),
    ):
        servizi.invia(c, anna, "Di nuovo")
    assert avvisa.called


def test_avvisi_della_chat_su_richiesta(anna):
    from apps.core import avvisi

    assert avvisi.TIPI["chat"].automatico is False
    r = _client(anna).get("/avvisi/")
    assert r.status_code == 200
    assert "chat" in [riga["tipo"].chiave for riga in r.context["righe"]]
    pezzo = _client(anna).get(reverse("chat:pannello_con", args=[anna.pk]))
    assert pezzo.status_code == 404  # con sé stessi no
