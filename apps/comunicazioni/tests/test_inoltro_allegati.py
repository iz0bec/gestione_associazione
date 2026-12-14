# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Test dell'inoltro di un protocollo come comunicazione (documenti ed email
# *              originale allegati, riservati, registro) e degli allegati nella modifica delle bozze.
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

import pytest
from django.contrib.auth.models import Permission
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from apps.anagrafica.models import Soggetto
from apps.comunicazioni import servizi
from apps.comunicazioni.models import Invio, Lista
from apps.core.models import EventoAudit, Organizzazione
from apps.protocollo import servizi as protocollo
from apps.protocollo.models import CasellaPosta
from apps.protocollo.posta import salva_messaggio

pytestmark = pytest.mark.django_db

EML = (
    b"From: Prefettura <prefettura@example.org>\r\nTo: sezione@example.org\r\n"
    b"Subject: Cerimonia del 4 Novembre\r\nMessage-ID: <cerimonia@example.org>\r\n"
    b"Date: Mon, 23 Nov 2026 10:00:00 +0100\r\n\r\nTesto della convocazione.\r\n"
)


@pytest.fixture(autouse=True)
def ambiente(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    settings.MAILERS = {"default": {"BACKEND": "django.core.mail.backends.locmem.EmailBackend"}}
    Organizzazione.objects.update_or_create(pk=1, defaults={"invio_email": True})


@pytest.fixture
def admin(crea_utente):
    return crea_utente("admin", ruoli=["Amministratore di sistema"])


def _protocollo(utente, *, riservato=False, testo="Si invita la sezione {{ prova }}."):
    p = protocollo.registra_protocollo(
        {"direzione": "entrata", "mezzo": "email", "oggetto": "Cerimonia del 4 Novembre",
         "testo": testo, "riservato": riservato},
        [{"ruolo": "mittente", "descrizione": "Prefettura di Potenza",
          "indirizzo": "prefettura@example.org"}],
        utente,
        allegati=[SimpleUploadedFile("programma.pdf", b"%PDF-1.4 programma", "application/pdf"),
                  SimpleUploadedFile("invito.txt", b"invito", "text/plain")],
        principale=0,
    )  # fmt: skip
    casella = CasellaPosta.objects.create(nome="Sezione", server="imap.example.org",
                                          utente="sezione@example.org")  # fmt: skip
    m = salva_messaggio(casella, EML)
    m.protocollo = p
    m.save()
    return p


def test_inoltro_con_documenti_ed_email_originale(client, admin):
    p = _protocollo(admin)
    socio = Soggetto.objects.create(tipo="persona", cognome="Bianchi", nome="Luca",
                                    email="luca@example.org")  # fmt: skip
    lista = Lista.objects.create(nome="Consiglio")
    lista.soggetti.add(socio)
    client.force_login(admin)
    pagina = client.get(reverse("protocollo:dettaglio", args=[p.pk])).content.decode()
    assert f"?inoltra={p.pk}" in pagina
    url = reverse("comunicazioni:nuovo") + f"?inoltra={p.pk}"
    pagina = client.get(url).content.decode()
    assert "programma.pdf" in pagina and "Messaggio email originale" in pagina
    assert f"Inoltro: Cerimonia del 4 Novembre (prot. {p.segnatura})" in pagina
    form = client.get(url).context["form"]
    documenti = [k for k, _ in form.fields["documenti"].choices]
    assert len(documenti) == 3  # due documenti protocollati + l'email originale
    dati = {
        "inoltra": p.pk, "oggetto": form.initial["oggetto"], "corpo": form.initial["corpo"],
        "finalita": "istituzionale", "liste": [lista.pk], "indirizzi": "altro@example.org",
        "documenti": [d for d in documenti if not d.endswith(str(p.allegati.get(
            nome="invito.txt").pk))],
        "allegati": [SimpleUploadedFile("nota.txt", b"nota in piu")],
    }  # fmt: skip
    r = client.post(reverse("comunicazioni:nuovo"), dati)
    invio = Invio.objects.get(origine="protocollo_inoltro")
    assert r.status_code == 302 and r["Location"] == invio.get_absolute_url()
    assert invio.origine_id == p.pk and invio.stato == "bozza" and not invio.riservato
    assert sorted(invio.allegati.values_list("nome", flat=True)) == [
        "messaggio-originale.eml", "nota.txt", "programma.pdf"]  # fmt: skip
    assert sorted(invio.destinatari.values_list("email", flat=True)) == [
        "altro@example.org", "luca@example.org"]  # fmt: skip
    # il testo originale è citato senza diventare un segnaposto: la conferma non lo rifiuta
    assert "{ {" in invio.corpo and servizi.segnaposto_sconosciuti(invio.corpo) == []
    servizi.conferma(invio, admin)
    assert EventoAudit.objects.filter(
        azione="consultazione", dettagli__comunicazione=invio.pk,
    ).exists()  # fmt: skip
    pagina = client.get(invio.get_absolute_url()).content.decode()
    assert f'inoltro del <a href="{p.get_absolute_url()}">prot. {p.segnatura}</a>' in pagina


def test_riservato_e_annullato(client, admin, crea_utente):
    riservato = _protocollo(admin, riservato=True)
    client.force_login(admin)
    url = reverse("comunicazioni:nuovo") + f"?inoltra={riservato.pk}"
    assert client.get(url).status_code == 200
    client.post(reverse("comunicazioni:nuovo"), {
        "inoltra": riservato.pk, "oggetto": "Inoltro", "corpo": "Testo",
        "finalita": "istituzionale", "indirizzi": "incaricato@example.org",
    })  # fmt: skip
    assert Invio.objects.get(origine="protocollo_inoltro").riservato
    # chi non vede i riservati non può inoltrarli
    altro = crea_utente("operatore")
    altro.user_permissions.add(
        *Permission.objects.filter(codename__in=["add_invio", "view_protocollo"])
    )
    client.force_login(altro)
    assert client.get(url).status_code == 404
    # un protocollo annullato non si inoltra
    client.force_login(admin)
    normale = _protocollo(admin, testo="")
    normale.annullato = True
    normale.save()
    r = client.get(reverse("comunicazioni:nuovo") + f"?inoltra={normale.pk}")
    assert r.status_code == 302 and r["Location"] == normale.get_absolute_url()


def test_allegati_nella_modifica_della_bozza(client, admin):
    invio = servizi.crea_invio(admin, oggetto="Avviso", corpo="Testo", finalita="istituzionale",
                               indirizzi=[("Prova", "prova@example.org")],
                               allegati=[("uno.txt", b"1"), ("due.txt", b"2")])  # fmt: skip
    uno = invio.allegati.get(nome="uno.txt")
    client.force_login(admin)
    url = reverse("comunicazioni:modifica", args=[invio.pk])
    pagina = client.get(url).content.decode()
    assert 'enctype="multipart/form-data"' in pagina and "uno.txt" in pagina
    r = client.post(url, {
        "oggetto": "Avviso", "corpo": "Testo", "togli_allegati": [uno.pk],
        "nuovi_allegati": [SimpleUploadedFile("tre.txt", b"3"), SimpleUploadedFile("quattro.txt", b"4")],
    })  # fmt: skip
    assert r.status_code == 302
    assert sorted(invio.allegati.values_list("nome", flat=True)) == [
        "due.txt", "quattro.txt", "tre.txt"]  # fmt: skip
    evento = EventoAudit.objects.filter(azione="modifica").latest("pk")
    assert evento.dettagli["allegati_tolti"] == ["uno.txt"]
    assert sorted(evento.dettagli["allegati_aggiunti"]) == ["quattro.txt", "tre.txt"]


def test_anteprima_del_modulo_e_della_bozza(client, admin):
    socio = Soggetto.objects.create(tipo="persona", cognome="Bianchi", nome="Luca", sesso="M",
                                    email="luca@example.org")  # fmt: skip
    client.force_login(admin)
    assert (
        'formtarget="anteprima-email"'
        in client.get(reverse("comunicazioni:nuovo")).content.decode()
    )
    url = reverse("comunicazioni:anteprima_modulo")
    r = client.post(url, {"oggetto": "Festa per {{ nome }}", "corpo": "{{ saluto }} {{ nome }},\nci vediamo. {{ boh }}",
                          "finalita": "istituzionale", "soggetti": [socio.pk]})  # fmt: skip
    pagina = r.content.decode()
    assert r.status_code == 200 and "sandbox" in r["Content-Security-Policy"]
    assert r["X-Frame-Options"] == "SAMEORIGIN" and "<script" not in pagina
    assert "Festa per Luca" in pagina and "Caro Luca" in pagina and "luca@example.org" in pagina
    assert "Segnaposto sconosciuti" in pagina and "boh" in pagina
    assert Invio.objects.count() == 0  # l'anteprima non salva nulla
    # senza destinatari: una persona d'esempio
    r = client.post(url, {"oggetto": "Avviso", "corpo": "{{ saluto }} {{ nome }},"})
    assert "Caro Mario" in r.content.decode() and "esempio" in r.content.decode()
    # una bozza salvata: primo destinatario, anche dalla pagina di modifica
    invio = servizi.crea_invio(admin, oggetto="Ciao {{ nome }}", corpo="Testo",
                               finalita="istituzionale", soggetti=[socio])  # fmt: skip
    r = client.get(reverse("comunicazioni:anteprima", args=[invio.pk]))
    assert r.status_code == 200 and "Ciao Luca" in r.content.decode()
    r = client.post(url, {"invio": invio.pk, "oggetto": "Nuovo {{ nome }}", "corpo": "Testo"})
    assert "Nuovo Luca" in r.content.decode()
    assert "data-carica" in client.get(invio.get_absolute_url()).content.decode()
    modifica = client.get(reverse("comunicazioni:modifica", args=[invio.pk])).content.decode()
    assert reverse("comunicazioni:anteprima_modulo") in modifica
