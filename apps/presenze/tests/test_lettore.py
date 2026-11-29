# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Prova completa del lettore di badge con il programma di riferimento
# *              (integrazioni/lettore-presenze): abbinamento con invito, attivazione, letture firmate
# *              e cifrate, coda senza rete, ripetizioni, badge sconosciuti, orologio fuori misura
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

import importlib.util
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from django.conf import settings
from django.test import Client

from apps.anagrafica.models import Soggetto
from apps.api import servizi as api
from apps.core.cifratura import nuova_chiave
from apps.presenze import servizi
from apps.presenze.models import Postazione, Presenza, Timbratura
from apps.soci.models import Sezione

pytestmark = pytest.mark.django_db
CARTELLA = Path(settings.BASE_DIR) / "integrazioni" / "lettore-presenze"


def _modulo():
    spec = importlib.util.spec_from_file_location("lettore_presenze", CARTELLA / "lettore.py")
    modulo = importlib.util.module_from_spec(spec)
    sys.modules["lettore_presenze"] = modulo
    spec.loader.exec_module(modulo)
    return modulo


@pytest.fixture(autouse=True)
def _api(settings):
    settings.CHIAVE_CIFRATURA = nuova_chiave()
    settings.API_TLS_CERTIFICATO = ""


class Rete:
    """Trasporto del lettore verso il client di prova di Django; si può «staccare»."""

    def __init__(self):
        self.client = Client()
        self.staccata = False

    def __call__(self, metodo, url, intestazioni, corpo):
        if self.staccata:
            raise OSError("rete assente")
        percorso = url.removeprefix("http://testserver")
        intestazioni = dict(intestazioni)
        tipo = intestazioni.pop("Content-Type", "application/json")
        r = self.client.generic(metodo, percorso, data=corpo, content_type=tipo,
                                headers=intestazioni)  # fmt: skip
        return r.status_code, {k.lower(): v for k, v in r.headers.items()}, r.content


@pytest.fixture
def lettore(tmp_path, crea_utente):
    modulo = _modulo()
    admin = crea_utente("admin", ruoli=["Amministratore di sistema"])
    cliente, codice = api.crea_invito(admin, nome="Lettore ingresso", tipo="integrazione",
                                      ambiti=["presenze:lettori"])  # fmt: skip
    rete = Rete()
    l = modulo.Lettore(tmp_path / "stato", trasporto=rete)  # noqa: E741
    l.inizializza("http://testserver", "Lettore ingresso", consenti_http=True)
    impronta = l.abbina(codice)
    cliente.refresh_from_db()
    assert cliente.impronta == impronta  # le due parti vedono la stessa impronta
    api.attiva(cliente, admin, impronta_confermata=True)
    Postazione.objects.create(codice="sede-ingresso", nome="Ingresso della sede",
                              sezione=Sezione.predefinita(), cliente_api=cliente)  # fmt: skip
    l.rete, l.modulo = rete, modulo
    return l


def test_copie_della_firma_identiche():
    for nome in ("firma.py", "jwe.py"):
        assert (CARTELLA / "ga_api" / nome).read_bytes() == (
            Path(settings.BASE_DIR) / "apps" / "api" / nome
        ).read_bytes(), f"aggiornare integrazioni/lettore-presenze/ga_api/{nome}"


def test_lettore_completo(lettore, crea_utente):
    mario = Soggetto.objects.create(cognome="Rossi", nome="Mario")
    servizi.assegna_badge("04A21F", mario, crea_utente("segr", ruoli=["Segretario"]))
    assert lettore.prova()["controparte"]["stato"] == "attiva"
    assert [p["codice"] for p in lettore.postazioni()] == ["sede-ingresso"]
    adesso = datetime.now(UTC).replace(microsecond=0)
    esito = lettore.leggi("04a21f", momento=adesso - timedelta(hours=3))
    assert esito["esito"] == "registrata" and esito["verso"] == "entrata"
    assert esito["nome"] == "Mario" and esito["messaggio"].startswith("Ciao Mario")
    # senza rete: la lettura resta in coda e parte dopo
    lettore.rete.staccata = True
    assert lettore.leggi("04A21F", momento=adesso - timedelta(hours=1))["esito"] == "in_coda"
    assert lettore.in_coda() == 1
    lettore.rete.staccata = False
    (esito,) = lettore.invia()
    assert esito["verso"] == "uscita" and lettore.in_coda() == 0
    p = Presenza.objects.get()
    assert p.stato == "chiusa" and p.durata == 2 and p.postazione.codice == "sede-ingresso"
    # badge sconosciuto: registrato per la segreteria; orologio sbagliato: rifiutata
    assert lettore.leggi("FFFF")["esito"] == "badge_sconosciuto"
    futuro = lettore.leggi("04A21F", momento=adesso + timedelta(hours=2))
    assert futuro["esito"] == "rifiutata" and "orologio" in futuro["motivo"]
    assert Timbratura.objects.filter(esito="sconosciuto", codice_letto="FFFF").exists()


def test_ripetizione_e_dati_cifrati(lettore, crea_utente):
    from apps.api.models import ChiamataApi

    mario = Soggetto.objects.create(cognome="Rossi", nome="Mario")
    servizi.assegna_badge("ABC", mario, crea_utente("segr", ruoli=["Segretario"]))
    voce = {"id_locale": "lettura-0001", "badge": "ABC",
            "momento": datetime.now(UTC).isoformat()}  # fmt: skip
    primo = lettore.chiama("POST", "/api/v1/presenze/timbrature", {"timbrature": [voce]},
                           cifra=True, extra={"Idempotency-Key": "chiave-0001"})  # fmt: skip
    # lo stesso lotto ripetuto (es. risposta persa): stessa risposta, nessuna nuova timbratura
    di_nuovo = lettore.chiama("POST", "/api/v1/presenze/timbrature", {"timbrature": [voce]},
                              cifra=True, extra={"Idempotency-Key": "chiave-0001"})  # fmt: skip
    assert primo == di_nuovo and Timbratura.objects.count() == 1
    # stessa lettura in un altro lotto: «già ricevuta»
    altro = lettore.chiama("POST", "/api/v1/presenze/timbrature", {"timbrature": [voce]},
                           cifra=True, extra={"Idempotency-Key": "chiave-0002"})  # fmt: skip
    assert altro["esiti"][0]["esito"] == "gia_ricevuta"
    # in chiaro no: i codici dei badge viaggiano solo cifrati
    with pytest.raises(lettore.modulo.Errore, match="415"):
        lettore.chiama("POST", "/api/v1/presenze/timbrature", {"timbrature": [voce]},
                       extra={"Idempotency-Key": "chiave-0003"})  # fmt: skip
    assert ChiamataApi.objects.exists()


def test_senza_ambito_niente_presenze(tmp_path, crea_utente):
    modulo = _modulo()
    admin = crea_utente("admin", ruoli=["Amministratore di sistema"])
    cliente, codice = api.crea_invito(admin, nome="Sito", tipo="integrazione",
                                      ambiti=["eventi:lettura"])  # fmt: skip
    l = modulo.Lettore(tmp_path / "s", trasporto=Rete())  # noqa: E741
    l.inizializza("http://testserver", "Sito", consenti_http=True)
    l.abbina(codice)
    cliente.refresh_from_db()
    api.attiva(cliente, admin, impronta_confermata=True)
    with pytest.raises(modulo.Errore, match="403"):
        l.postazioni()
