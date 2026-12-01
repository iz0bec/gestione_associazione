# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Test dei registri e dei libri: ogni registro in anteprima, PDF e CSV; libro delle
# *              adunanze dai verbali conservati; prima nota con saldo progressivo; registro dei
# *              servizi con provenienza e copertura; richieste e violazioni della privacy; registro
# *              dei trattamenti; permessi
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

import io
from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.core.files.base import ContentFile
from django.urls import reverse
from django.utils import timezone
from django.utils.html import escape
from pypdf import PdfReader, PdfWriter

from apps.anagrafica.models import Soggetto
from apps.core import registri

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _media(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path


@pytest.fixture
def admin(client, crea_utente):
    u = crea_utente(
        "amm", ruoli=["Amministratore di sistema", "Presidente", "Segretario", "Tesoriere"]
    )
    client.force_login(u)
    return u


def _pdf(pagine):
    w = PdfWriter()
    for _ in range(pagine):
        w.add_blank_page(595, 842)
    out = io.BytesIO()
    w.write(out)
    return out.getvalue()


def test_ogni_registro_in_anteprima_pdf_e_csv(client, admin):
    from apps.tesoreria.models import Esercizio

    Esercizio.objects.get_or_create(anno=date.today().year)
    registri._carica()
    assert len(registri.ELENCO) >= 18
    indice = client.get(reverse("core:registri")).content.decode()
    for d in registri.ELENCO.values():
        if d.url:
            assert reverse(d.url) in indice
            continue
        url = reverse("core:registro", args=[d.codice])
        r = client.get(url)
        assert r.status_code == 200, d.codice
        assert escape(d.titolo) in r.content.decode()
        modulo = r.context["modulo"]
        dati = {nome: modulo[nome].value() or "" for nome in modulo.fields}
        dati = {k: (v.pk if hasattr(v, "pk") else v) for k, v in dati.items()}
        for uscita in ("pdf", "csv"):
            r = client.get(url, {**dati, "filtra": "1", "uscita": uscita})
            assert r.status_code == 200, (
                d.codice,
                uscita,
                r.context and r.context["modulo"].errors,
            )
            if uscita == "pdf":
                assert r.content.startswith(b"%PDF"), d.codice
            else:
                assert r["Content-Disposition"].startswith("attachment"), d.codice


def test_libro_delle_adunanze(client, admin):
    from apps.organi.models import Organo, Verbale
    from apps.organi.tests.test_organi import _riunione

    consiglio = Organo.objects.get(sigla="CD")
    for numero, pagine in ((1, 2), (2, 3)):
        r = _riunione(consiglio, admin)
        Verbale.objects.create(riunione=r, chiuso=True, numero=numero,
                               file=ContentFile(_pdf(pagine), f"v{numero}.pdf"))  # fmt: skip
    aperto = _riunione(consiglio, admin)
    Verbale.objects.create(riunione=aperto)
    anno = timezone.localtime(aperto.prima_convocazione).year
    r = client.get(reverse("organi:libro"), {"organo": consiglio.pk, "anno": anno})
    assert r["Content-Type"] == "application/pdf"
    libro = PdfReader(io.BytesIO(r.content))
    assert len(libro.pages) == 1 + 2 + 3  # indice + i due verbali chiusi
    indice = libro.pages[0].extract_text()
    assert "non ancora chiuso" in indice and "pagina 1 di 6" in indice
    assert "pagina 6 di 6" in libro.pages[5].extract_text()


def test_prima_nota_con_saldo_progressivo(client, admin):
    from apps.tesoreria import servizi
    from apps.tesoreria.models import Conto, Esercizio, Voce

    es = Esercizio.objects.get_or_create(anno=date.today().year)[0]
    cassa = Conto.objects.get(nome="Cassa")
    giorno = date.today().replace(day=1)
    voci = {"entrata": Voce.objects.get(codice="E.A.1"), "uscita": Voce.objects.get(codice="U.A.2")}
    for tipo, importo in (("entrata", "100"), ("uscita", "30"), ("entrata", "5")):
        servizi.registra_movimento({"data": giorno, "tipo": tipo, "importo": Decimal(importo),
                                    "conto": cassa, "descrizione": tipo, "voce": voci[tipo]}, admin)  # fmt: skip
    r = registri.definizione("tesoreria.prima_nota").costruisci(
        {"esercizio": es, "conto": cassa}, admin
    )
    assert [x["saldo"] for x in r.righe] == [Decimal("100"), Decimal("70"), Decimal("75")]
    assert r.totali == {"entrata": Decimal("105"), "uscita": Decimal("30"), "saldo": Decimal("75")}


def test_registro_dei_servizi_con_provenienza_e_copertura(admin):
    from apps.soci import servizi as soci
    from apps.soci.models import Sezione, TipologiaSocio
    from apps.volontariato import servizi as vol
    from apps.volontariato.models import Servizio

    socio = soci.ammetti_socio(Soggetto.objects.create(cognome="Rossi", nome="Mario"),
                               TipologiaSocio.objects.get(nome="Ordinario"), admin)  # fmt: skip
    soci.rilascia_tessera(socio, date.today().year, admin, importo=Decimal("20"))
    esterno = Soggetto.objects.create(cognome="Bianchi", nome="Anna")
    inizio = timezone.now() - timedelta(hours=5)
    s = Servizio.objects.create(titolo="Presidio", inizio=inizio, fine=inizio + timedelta(hours=3),
                                sezione=Sezione.predefinita(), creato_da=admin)  # fmt: skip
    vol.iscrivi_a_servizio(s, socio.soggetto, utente=admin)
    vol.chiudi_servizio(s, admin, {socio.soggetto: Decimal("3"), esterno: Decimal("2")})
    oggi = date.today()
    r = registri.definizione("volontariato.servizi").costruisci(
        {"dal": oggi - timedelta(days=1), "al": oggi, "stato": "svolto"}, admin
    )
    (g,) = r.gruppi
    righe = {x["volontario"]: x for x in g.righe}
    assert (
        righe["Rossi Mario"]["copertura"] == "sì"
        and "segreteria" in righe["Rossi Mario"]["iscrizione"]
    )
    assert righe["Bianchi Anna"]["copertura"] == "NO" and righe["Bianchi Anna"]["_evidenza"]
    assert "confermate da" in righe["Rossi Mario"]["conferma"] and r.totali == {"ore": Decimal("5")}
    s.refresh_from_db()
    assert s.presenze_confermate_da == admin


def test_privacy_richieste_violazioni_e_trattamenti(client, admin):
    from apps.privacy.models import RichiestaInteressato, Violazione

    ieri = date.today() - timedelta(days=40)
    r = client.post(reverse("privacy:richiesta_nuova"), {"ricevuta_il": ieri, "richiedente": "Mario Rossi",
                                                          "diritto": "accesso", "descrizione": "Copia dei miei dati"})  # fmt: skip
    assert r.status_code == 302
    rich = RichiestaInteressato.objects.get()
    assert (rich.numero, rich.scadenza) == (1, ieri + timedelta(days=30))
    reg = registri.definizione("privacy.richieste").costruisci(
        {"dal": ieri, "al": date.today()}, admin
    )
    assert reg.righe[0]["_evidenza"]  # oltre la scadenza senza risposta
    r = client.post(reverse("privacy:violazione_nuova"), {
        "scoperta_il": timezone.localtime().strftime("%Y-%m-%dT%H:%M"), "descrizione": "Email al destinatario sbagliato",
        "dati": "Nome e indirizzo di un socio", "rischio": "improbabile",
    })  # fmt: skip
    assert "perché la violazione non si notifica" in r.content.decode()
    assert not Violazione.objects.exists()
    pagina = client.get(reverse("privacy:trattamenti")).content.decode()
    assert "Registro delle attività di trattamento" in pagina and "[da indicare]" in pagina
    pdf = client.get(reverse("privacy:trattamenti"), {"pdf": "1"})
    assert pdf.content.startswith(b"%PDF")


def test_permessi(client, crea_utente):
    client.force_login(crea_utente("cons", ruoli=["Consigliere"]))
    assert client.get(reverse("privacy:privacy")).status_code == 403
    assert client.get(reverse("core:registro", args=["privacy.richieste"])).status_code == 403
    assert client.get(reverse("core:registro", args=["organi.delibere"])).status_code == 200
    client.force_login(crea_utente("nessuno"))
    assert client.get(reverse("core:registri")).status_code == 403
