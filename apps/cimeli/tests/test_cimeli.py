"""
******************************************************
* Progetto:    Gestione Associazione
* Autore:      Bartolomeo Santoro aka IZ0BEC
* Email:       info@iz0bec.info
* Descrizione: Test dei cimeli: modulo spento di base, scheda e stato della tutela (70 anni),
*              autorizzazione per le uscite dei tutelati, armi, foto, catalogo e scheda pubblica,
*              verbale di prestito, registro PDF.
* Licenza:     CC0 1.0 Universal (pubblico dominio)
* SPDX-License-Identifier: CC0-1.0
******************************************************
"""

import io
from datetime import date, timedelta

import pytest
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from apps.cimeli import servizi
from apps.cimeli.forms import SchedaCimelioForm
from apps.cimeli.models import SchedaCimelio
from apps.core.models import Organizzazione
from apps.patrimonio import servizi as patrimonio
from apps.patrimonio.forms import BeneForm
from apps.patrimonio.models import Bene, CategoriaBene, Uscita
from apps.patrimonio.servizi import OperazioneNonValida

pytestmark = pytest.mark.django_db
OGGI = date.today()


@pytest.fixture(autouse=True)
def media(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path


@pytest.fixture
def acceso():
    Organizzazione.objects.update(moduli_spenti=[])


@pytest.fixture
def segr(crea_utente):
    return crea_utente("segr", ruoli=["Segretario"])


def _jpeg():
    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGB", (40, 30), (120, 20, 20)).save(buf, "JPEG")
    return SimpleUploadedFile("foto.jpg", buf.getvalue(), content_type="image/jpeg")


def _bene(utente, nome="Bandiera del reggimento", **campi):
    cat = CategoriaBene.objects.get(nome="Bandiere, labari e gagliardetti")
    form = BeneForm({"nome": nome, "categoria": cat.pk, "quantita": 1, "conservazione": "buono",
                     "acquisizione": "donazione", "data_acquisizione": OGGI - timedelta(days=30),
                     "valore_acquisizione": "500", **campi})  # fmt: skip
    assert form.is_valid(), form.errors
    return patrimonio.salva_bene(form, utente)


def _scheda(bene, utente, **campi):
    form = SchedaCimelioForm(campi, instance=servizi.scheda(bene))
    assert form.is_valid(), form.errors
    return servizi.salva_scheda(form, utente)


def test_modulo_spento_di_base(client, segr):
    assert not servizi.attivo()
    assert CategoriaBene.objects.get(nome="Medaglie e decorazioni").cimeli
    b = _bene(segr)
    client.force_login(segr)
    assert client.get(reverse("cimeli:elenco")).status_code == 403
    assert "Cimelio" not in client.get(b.get_absolute_url()).content.decode()
    assert client.get(reverse("catalogo_cimeli")).status_code == 404
    # spento: le uscite non chiedono autorizzazioni
    patrimonio.registra_uscita(b, segr, tipo="prestito", data=OGGI, motivo="Mostra",
                               controparte_testo="Comune")  # fmt: skip


def test_tutela_settanta_anni():
    s = SchedaCimelio(anno=OGGI.year - 71)
    assert servizi.stato_tutela(s) == servizi.DA_VERIFICARE
    s.anno = OGGI.year - 70
    assert servizi.stato_tutela(s) == servizi.LIBERO
    assert servizi.anni_alla_tutela(s) == 1
    s.autore_vivente, s.anno = True, 1900
    assert servizi.stato_tutela(s) == servizi.LIBERO
    assert servizi.stato_tutela(SchedaCimelio()) == servizi.DA_DATARE
    s = SchedaCimelio(anno=1900, tutela=SchedaCimelio.Tutela.ESCLUSO)
    assert servizi.stato_tutela(s) == servizi.LIBERO
    s.tutela = SchedaCimelio.Tutela.DICHIARATO
    assert servizi.stato_tutela(s) == servizi.DICHIARATO


def test_scheda_uscite_e_armi(client, segr, acceso):
    b = _bene(segr)
    # una verifica conclusa senza estremi non si salva; un'arma senza estremi neppure
    form = SchedaCimelioForm({"tutela": "dichiarato"}, instance=servizi.scheda(b))
    assert not form.is_valid() and "tutela_estremi" in form.errors
    form = SchedaCimelioForm({"tutela": "non_richiesta", "arma": "antica"},
                             instance=servizi.scheda(b))  # fmt: skip
    assert not form.is_valid() and "arma_estremi" in form.errors
    _scheda(b, segr, datazione="1915-1918", anno=1918, tutela="non_richiesta",
            appartenuto_a="Brigata Sassari", storia="Donata dal nipote.", arma="")  # fmt: skip
    assert servizi.protetto(b) == servizi.DA_VERIFICARE
    with pytest.raises(OperazioneNonValida, match="autorizzazione"):
        patrimonio.registra_uscita(b, segr, tipo="prestito", data=OGGI, motivo="Mostra",
                                   controparte_testo="Comune")  # fmt: skip
    u = patrimonio.registra_uscita(b, segr, tipo="prestito", data=OGGI, motivo="Mostra",
                                   controparte_testo="Comune",
                                   autorizzazione="Soprintendenza prot. 123/2026")  # fmt: skip
    assert u.autorizzazione == "Soprintendenza prot. 123/2026"
    client.force_login(segr)
    r = client.get(reverse("patrimonio:prestito_pdf", args=[u.pk]))
    assert r.status_code == 200 and r["Content-Type"] == "application/pdf"
    pagina = client.get(b.get_absolute_url()).content.decode()
    assert "Brigata Sassari" in pagina and "tutelato fino alla verifica" in pagina
    assert reverse("cimeli:elenco") in pagina  # voce di menu
    # lo smarrimento non chiede autorizzazioni
    patrimonio.restituzione(u, segr, data=OGGI, rientro=Uscita.Rientro.INTEGRO)
    patrimonio.registra_uscita(Bene.objects.get(pk=b.pk), segr, tipo="smarrimento", data=OGGI,
                               motivo="Furto denunciato")  # fmt: skip

    fucile = _bene(segr, nome="Fucile Carcano")
    _scheda(fucile, segr, anno=1941, tutela="non_richiesta", arma="disattivata",
            arma_estremi="Certificato BNP 2019/55", arma_custodia="Armadio blindato, chiave al presidente")  # fmt: skip
    elenco = client.get(reverse("cimeli:elenco") + "?filtro=armi").content.decode()
    assert "Fucile Carcano" in elenco and "Bandiera" not in elenco
    r = client.get(reverse("cimeli:elenco") + "?formato=pdf")
    assert r.status_code == 200


def test_foto_catalogo_e_scheda_pubblica(client, segr, acceso):
    b = _bene(segr, pubblico="on", descrizione_pubblica="Bandiera della sezione dal 1946.")
    _scheda(b, segr, datazione="1946", anno=1946, tutela="non_richiesta", arma="",
            catalogo="on", arma_custodia="")  # fmt: skip
    pubblica = servizi.aggiungi_foto(b, segr, file=_jpeg(), didascalia="Retro", pubblica=True)
    privata = servizi.aggiungi_foto(b, segr, file=_jpeg(), didascalia="Danno")
    assert pubblica.ordine == 0 and privata.ordine == 1

    catalogo = client.get(reverse("catalogo_cimeli")).content.decode()
    assert "Bandiera del reggimento" in catalogo and "1946" in catalogo
    scheda = client.get(reverse("bene_pubblico", args=[b.token])).content.decode()
    assert "Retro" in scheda and "Danno" not in scheda and "500" not in scheda
    assert client.get(reverse("cimelio_foto", args=[pubblica.token])).status_code == 200
    assert client.get(reverse("cimelio_foto", args=[privata.token])).status_code == 404
    Bene.objects.filter(pk=b.pk).update(pubblico=False)
    assert client.get(reverse("cimelio_foto", args=[pubblica.token])).status_code == 404
    assert "Bandiera" not in client.get(reverse("catalogo_cimeli")).content.decode()

    client.force_login(segr)
    assert client.get(reverse("cimeli:foto", args=[privata.pk])).status_code == 200
    r = client.post(reverse("cimeli:foto_togli", args=[privata.pk]))
    assert r.status_code == 302 and b.foto_cimelio.count() == 1
    r = client.post(reverse("cimeli:foto_aggiungi", args=[b.pk]),
                    {"fc-file": _jpeg(), "fc-didascalia": "Fronte"})  # fmt: skip
    assert r.status_code == 302 and b.foto_cimelio.filter(didascalia="Fronte").exists()
    r = client.post(reverse("cimeli:scheda", args=[b.pk]), {"tutela": "in_corso",
                    "tutela_estremi": "Richiesta prot. 45/2026", "anno": "1946"})  # fmt: skip
    assert r.status_code == 302
    assert servizi.protetto(Bene.objects.get(pk=b.pk)) == servizi.IN_VERIFICA


def test_ordine_delle_foto_e_codice_per_il_sito(client, segr, acceso):
    from apps.api import rappresentazioni
    from apps.patrimonio.models import Bene

    b = _bene(segr, "Medagliere")
    _scheda(b, segr, catalogo="on", tutela="non_richiesta")
    Bene.objects.filter(pk=b.pk).update(pubblico=True)
    b.refresh_from_db()
    a, c, d = (servizi.aggiungi_foto(b, segr, file=_jpeg(), didascalia=n, pubblica=True)
               for n in ("A", "C", "D"))  # fmt: skip
    client.force_login(segr)
    client.post(reverse("cimeli:foto_sposta", args=[d.pk]), {"direzione": "prima"})
    client.post(reverse("cimeli:foto_sposta", args=[a.pk]), {"direzione": "giu"})
    assert [f.didascalia for f in b.foto_cimelio.all()] == ["D", "C", "A"]
    servizi.sposta_foto(d, segr, "su")  # già prima: resta
    assert b.foto_cimelio.first().pk == d.pk
    with pytest.raises(ValidationError):
        servizi.sposta_foto(d, segr, "lato")

    pagina = client.get(b.get_absolute_url()).content.decode()
    assert f'[ga_foto_cimelio id="c-{d.token}"]' in pagina and "copertina" in pagina
    voce = next(x for x in rappresentazioni.catalogo_cimeli() if x["nome"] == "Medagliere")
    assert [f["didascalia"] for f in voce["foto"]] == ["D", "C", "A"]
    catalogo = client.get(reverse("catalogo_cimeli")).content.decode()
    assert reverse("cimelio_foto", args=[d.token]) in catalogo  # la copertina


def test_collegamento_dalla_pagina_pubblica(client, segr, acceso):
    from apps.core.models import Organizzazione
    from apps.patrimonio.models import Bene

    Organizzazione.objects.update(pagina_pubblica=True)
    url = reverse("catalogo_cimeli")
    assert url not in client.get(reverse("presentazione")).content.decode()  # catalogo vuoto
    b = _bene(segr, "Gagliardetto")
    _scheda(b, segr, catalogo="on", tutela="non_richiesta")
    Bene.objects.filter(pk=b.pk).update(pubblico=True)
    pagina = client.get(reverse("presentazione")).content.decode()
    assert pagina.count(f'href="{url}"') == 2  # riquadro e piè di pagina
    assert f'href="{url}"' in client.get(reverse("verifica_tessera")).content.decode()
    Organizzazione.objects.update(moduli_spenti=["cimeli"])
    assert url not in client.get(reverse("presentazione")).content.decode()


def test_scheda_in_pdf(client, segr, acceso, django_user_model):
    from django.contrib.auth.models import Permission

    b = _bene(segr, "Sciabola d'ordinanza")
    _scheda(b, segr, tutela="non_richiesta", arma="disattivata", arma_estremi="Cert. 12/1990",
            arma_custodia="Armadio blindato sala 2", storia="Donata dal reduce.")  # fmt: skip
    servizi.aggiungi_foto(b, segr, file=_jpeg(), didascalia="Lama", pubblica=True)
    servizi.aggiungi_foto(b, segr, file=_jpeg(), didascalia="Danno all'elsa")
    client.force_login(segr)
    assert "scheda.pdf" in client.get(b.get_absolute_url()).content.decode()
    contesti = []
    from apps.cimeli import views

    originale = views.risposta_pdf
    views.risposta_pdf = lambda t, c, n: contesti.append((t, c, n)) or originale(t, c, n)
    try:
        r = client.get(reverse("cimeli:scheda_pdf", args=[b.pk]))
        assert r.status_code == 200 and r["Content-Type"] == "application/pdf"
        r = client.get(reverse("cimeli:scheda_pdf", args=[b.pk]) + "?per=esposizione")
        assert r.status_code == 200
        lettore = django_user_model.objects.create_user("lettore", password="x")
        lettore.user_permissions.add(Permission.objects.get(codename="view_schedacimelio"))
        client.force_login(lettore)
        assert client.get(reverse("cimeli:scheda_pdf", args=[b.pk])).status_code == 200
    finally:
        views.risposta_pdf = originale
    (_, completa, nome), (_, mostra, _), (_, letta, _) = contesti
    assert nome.endswith(".pdf") and completa["custodia"] and not letta["custodia"]
    assert [f["didascalia"] for f in completa["foto"]] == ["Lama", "Danno all'elsa"]
    assert [f["didascalia"] for f in mostra["foto"]] == ["Lama"] and mostra["esposizione"]
