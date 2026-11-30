# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Lettore di badge per le presenze di Gestione Associazione: programma di
# *              riferimento, autonomo (Python 3.10+ e la sola libreria «cryptography»).
# *              Abbinamento con invito, richieste firmate, letture cifrate, coda locale
# *              quando manca la rete, lettura da un lettore USB che si comporta come tastiera.
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

"""Uso:

    python3 lettore.py --cartella /var/lib/lettore inizializza \
        --url https://gestionale.example.org --nome "Ingresso sede"
    python3 lettore.py --cartella /var/lib/lettore abbina --invito ga1-....
    python3 lettore.py --cartella /var/lib/lettore prova
    python3 lettore.py --cartella /var/lib/lettore ascolta \
        [--postazione sede-ingresso] [--verso automatico]
    python3 lettore.py --cartella /var/lib/lettore invia
    python3 lettore.py --cartella /var/lib/lettore stato

`ascolta` legge una riga per ogni badge dallo standard input: i lettori RFID/NFC e di codici a
barre USB più comuni si comportano come una tastiera e «scrivono» il codice seguito da Invio.
"""

import argparse
import base64
import contextlib
import hashlib
import json
import os
import secrets
import sqlite3
import ssl
import sys
import threading
import time
import urllib.error
import urllib.request
import uuid
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ga_api import firma as f  # noqa: E402
from ga_api import jwe  # noqa: E402

WELL_KNOWN = "/.well-known/gestione-associazione"
API = "/api/v1"
LOTTO = 200
ATTESA_RETE = 5  # secondi di attesa della risposta prima di lasciare la lettura in coda


class Errore(Exception):
    pass


def _b64(dati):
    return base64.urlsafe_b64encode(dati).rstrip(b"=").decode()


def _pubblica(privata):
    return _b64(
        privata.public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw
        )
    )


def thumbprint(jwk):
    """Impronta RFC 7638 (kid) di una chiave OKP."""
    canonico = json.dumps(
        {"crv": jwk["crv"], "kty": jwk["kty"], "x": jwk["x"]}, separators=(",", ":"), sort_keys=True
    )
    return _b64(hashlib.sha256(canonico.encode()).digest())


def impronta_abbinamento(jwks_a, jwks_b):
    """Le otto cifre di quattro caratteri che le due parti confrontano a voce."""
    impronte = sorted(
        thumbprint(k) for jw in (jwks_a, jwks_b) for k in jw.get("keys", []) if "exp" not in k
    )
    esa = hashlib.sha256("\n".join(impronte).encode()).hexdigest().upper()[:32]
    return " ".join(esa[i : i + 4] for i in range(0, 32, 4))


def trasporto_urllib(ca=None):
    """Trasporto HTTP predefinito.

    (metodo, url, intestazioni, corpo) -> (stato, intestazioni in minuscolo, corpo)."""
    contesto = ssl.create_default_context(cafile=ca) if ca else ssl.create_default_context()

    def esegui(metodo, url, intestazioni, corpo):
        # l'indirizzo è solo https:// (o http:// se consentito) per il controllo in inizializza
        richiesta = urllib.request.Request(  # noqa: S310
            url, data=corpo or None, method=metodo, headers=intestazioni
        )
        try:
            with urllib.request.urlopen(  # noqa: S310
                richiesta, timeout=ATTESA_RETE, context=contesto
            ) as r:
                return r.status, {k.lower(): v for k, v in r.headers.items()}, r.read()
        except urllib.error.HTTPError as e:
            return e.code, {k.lower(): v for k, v in e.headers.items()}, e.read()

    return esegui


class Lettore:
    """Stato del lettore in una cartella: config.json (indirizzo, identità e chiavi pubbliche del
    gestionale), chiavi.json (chiavi private: permessi 600), coda.sqlite (letture da inviare)."""

    def __init__(self, cartella, trasporto=None):
        self.cartella = Path(cartella)
        self.config = self._leggi("config.json")
        self.trasporto = trasporto or trasporto_urllib(self.config.get("ca"))
        self._invio = threading.Lock()

    # --- file di stato --------------------------------------------------------------------

    def _leggi(self, nome):
        p = self.cartella / nome
        return json.loads(p.read_text()) if p.exists() else {}

    def _scrivi(self, nome, dati, privato=False):
        self.cartella.mkdir(parents=True, exist_ok=True)
        p = self.cartella / nome
        temporaneo = p.with_suffix(".tmp")
        temporaneo.write_text(json.dumps(dati, indent=2, ensure_ascii=False))
        if privato:
            os.chmod(temporaneo, 0o600)
        temporaneo.replace(p)

    def _coda(self):
        self.cartella.mkdir(parents=True, exist_ok=True)
        db = sqlite3.connect(self.cartella / "coda.sqlite")
        db.execute(
            "CREATE TABLE IF NOT EXISTS coda (id_locale TEXT PRIMARY KEY, dati TEXT, aggiunta REAL)"
        )
        return db

    # --- chiavi -----------------------------------------------------------------------------

    def _chiavi(self):
        dati = self._leggi("chiavi.json")
        if not dati:
            raise Errore("Lettore non inizializzato: eseguire «inizializza».")
        firma_ = Ed25519PrivateKey.from_private_bytes(
            base64.urlsafe_b64decode(dati["firma"] + "==")
        )
        cifr = X25519PrivateKey.from_private_bytes(
            base64.urlsafe_b64decode(dati["cifratura"] + "==")
        )
        return firma_, cifr

    def jwks(self):
        firma_, cifr = self._chiavi()
        sig = {"kty": "OKP", "crv": "Ed25519", "x": _pubblica(firma_), "use": "sig"}
        enc = {"kty": "OKP", "crv": "X25519", "x": _pubblica(cifr), "use": "enc"}
        for jwk in (sig, enc):
            jwk["kid"] = thumbprint(jwk)
        return {"keys": [sig, enc]}

    def inizializza(self, url, nome, ca=None, consenti_http=False):
        schema = urlsplit(url).scheme
        if schema != "https" and not (schema == "http" and consenti_http):
            raise Errore(
                "L'indirizzo deve iniziare con https:// (http:// solo con "
                "--consenti-http, per prove in rete interna)."
            )
        if (self.cartella / "chiavi.json").exists():
            raise Errore("Il lettore ha già le sue chiavi (cancellare la cartella per ripartire).")

        def grezza(k):
            return _b64(
                k.private_bytes(
                    serialization.Encoding.Raw,
                    serialization.PrivateFormat.Raw,
                    serialization.NoEncryption(),
                )
            )

        self._scrivi(
            "chiavi.json",
            {
                "firma": grezza(Ed25519PrivateKey.generate()),
                "cifratura": grezza(X25519PrivateKey.generate()),
            },
            privato=True,
        )
        self.config = {"url": url.rstrip("/"), "nome": nome, "istanza": str(uuid.uuid4()), "ca": ca}
        self._scrivi("config.json", self.config)

    # --- HTTP firmato --------------------------------------------------------------------

    def _richiesta(
        self,
        metodo,
        percorso,
        corpo=None,
        *,
        tipo="application/json",
        extra=None,
        destinatario=None,
    ):
        dati = (
            b""
            if corpo is None
            else (
                corpo
                if isinstance(corpo, bytes)
                else json.dumps(corpo, ensure_ascii=False).encode()
            )
        )
        base = self.config["url"]
        percorso_firmato = urlsplit(base).path.rstrip("/") + percorso
        solo, _, query = percorso_firmato.partition("?")
        intestazioni = {
            "Destinatario-Istanza": destinatario or self.config["istanza_gestionale"],
            **(extra or {}),
        }
        if dati:
            intestazioni["Content-Type"] = tipo
            intestazioni["Content-Digest"] = f.content_digest(dati)
        msg = f.Messaggio(
            intestazioni={k.lower(): v for k, v in intestazioni.items()},
            metodo=metodo,
            percorso=solo,
            query=query,
        )
        firma_, _ = self._chiavi()
        kid = self.jwks()["keys"][0]["kid"]
        ingresso, valore = f.firma(
            msg,
            f.componenti_richiesta(bool(dati)),
            f.parametri_firma(kid, time.time(), secrets.token_urlsafe(18)),
            firma_,
        )
        intestazioni["Signature-Input"], intestazioni["Signature"] = ingresso, valore
        msg.intestazioni.update({"signature-input": ingresso, "signature": valore})
        stato, risposta_int, risposta = self.trasporto(metodo, base + percorso, intestazioni, dati)
        return stato, risposta_int, risposta, msg

    def _verifica(self, stato, intestazioni, corpo, jwks, msg_richiesta=None):
        """La risposta deve essere firmata dal gestionale (e legata alla nostra richiesta)."""
        if not f.verifica_digest(intestazioni.get("content-digest", ""), corpo):
            raise Errore("Risposta con Content-Digest assente o errato.")
        chiavi = {k["kid"]: k for k in jwks.get("keys", []) if k.get("use") == "sig"}
        msg = f.Messaggio(intestazioni=intestazioni, stato=stato, richiesta=msg_richiesta)
        try:
            f.verifica(
                msg,
                lambda kid: f.chiave_pubblica(chiavi[kid]["x"]) if kid in chiavi else None,
                richiesti=f.richiesti(f.componenti_risposta(msg_richiesta is not None)),
                adesso=time.time(),
            )
        except f.ErroreFirma as e:
            raise Errore(f"Firma della risposta non valida: {e.messaggio}") from e

    def _json(self, stato, corpo):
        try:
            dati = json.loads(corpo or b"null")
        except ValueError as e:
            raise Errore(f"Risposta non JSON (HTTP {stato}).") from e
        if stato >= 400:
            dettaglio = dati.get("detail") or dati.get("title") if isinstance(dati, dict) else ""
            raise Errore(f"HTTP {stato}: {dettaglio}")
        return dati

    def chiama(self, metodo, percorso, corpo=None, *, cifra=False, extra=None):
        jwks_g = self.config["jwks_gestionale"]
        tipo = "application/json"
        if cifra:
            enc = next(k for k in jwks_g["keys"] if k.get("use") == "enc" and "exp" not in k)
            corpo, tipo = jwe.cifra(corpo, enc).encode(), jwe.TIPO
        stato, intest, risposta, msg = self._richiesta(
            metodo, percorso, corpo, tipo=tipo, extra=extra
        )
        self._verifica(stato, intest, risposta, jwks_g, msg)
        if intest.get("content-type", "").startswith(jwe.TIPO) and stato < 400:
            _, cifr = self._chiavi()
            enc_kid = self.jwks()["keys"][1]["kid"]
            return jwe.decifra_json(
                risposta.decode("ascii"), lambda kid: cifr if kid == enc_kid else None
            )
        return self._json(stato, risposta)

    # --- abbinamento -------------------------------------------------------------------------

    def scopri(self):
        base = self.config["url"]
        s1, i1, c1 = self.trasporto("GET", base + WELL_KNOWN, {}, b"")
        s2, i2, c2 = self.trasporto("GET", base + WELL_KNOWN + "/jwks.json", {}, b"")
        if s1 != 200 or s2 != 200:
            raise Errore(f"{base} non risponde come Gestione Associazione.")
        descrizione, jwks_g = json.loads(c1), json.loads(c2)
        if "v1" not in (descrizione.get("versioni_api") or []):
            raise Errore("Il gestionale non offre l'API v1.")
        self._verifica(s1, i1, c1, jwks_g)
        self._verifica(s2, i2, c2, jwks_g)
        return descrizione, jwks_g

    def abbina(self, invito):
        descrizione, jwks_g = self.scopri()
        corpo = {
            "istanza": self.config["istanza"],
            "nome": self.config["nome"],
            "tipo": "integrazione",
            "jwks": self.jwks(),
        }
        stato, intest, risposta, msg = self._richiesta(
            "POST",
            API + "/abbinamenti",
            corpo,
            extra={"Invito": invito.strip()},
            destinatario=descrizione["istanza"],
        )
        self._verifica(stato, intest, risposta, jwks_g, msg)
        esito = self._json(stato, risposta)
        impronta = impronta_abbinamento(self.jwks(), jwks_g)
        if esito.get("impronta") != impronta:
            raise Errore("L'impronta delle due parti non coincide: abbinamento interrotto.")
        self.config.update(
            istanza_gestionale=descrizione["istanza"],
            jwks_gestionale=jwks_g,
            nome_gestionale=descrizione.get("nome", ""),
            impronta=impronta,
        )
        self._scrivi("config.json", self.config)
        return impronta

    def prova(self):
        return self.chiama("POST", API + "/prova", {})

    def postazioni(self):
        return self.chiama("GET", API + "/presenze/postazioni")["postazioni"]

    # --- riunioni (ambito «riunioni:presenze») ------------------------------------------------

    def riunioni(self):
        """Riunioni convocate di cui questo dispositivo può tenere il foglio presenze."""
        return self.chiama("GET", API + "/riunioni")["riunioni"]

    def foglio(self, riunione):
        """Foglio presenze (aventi diritto, stati, deleghe, quorum); lo prepara se manca."""
        return self.chiama("GET", f"{API}/riunioni/{int(riunione)}/presenze")

    def _scrivi_riunione(self, riunione, azione, corpo):
        return self.chiama("POST", f"{API}/riunioni/{int(riunione)}/{azione}", corpo, cifra=True,
                           extra={"Idempotency-Key": uuid.uuid4().hex})  # fmt: skip

    def segna(self, riunione, modifiche):
        """[{"presenza": id, "stato": "presente"|…, "delegato": id o None}], tutte o nessuna."""
        return self._scrivi_riunione(riunione, "presenze", {"modifiche": modifiche})

    def badge_riunione(self, riunione, badge):
        return self._scrivi_riunione(riunione, "badge", {"badge": badge.strip()})

    def convalida(self, riunione):
        return self._scrivi_riunione(riunione, "convalida", {})

    # --- letture -----------------------------------------------------------------------------

    def leggi(self, badge, *, verso="automatico", postazione=None, momento=None):
        """Mette la lettura in coda e prova subito a inviarla. Restituisce l'esito, oppure
        {"esito": "in_coda"} se il gestionale non risponde (la lettura partirà più tardi)."""
        voce = {
            "id_locale": uuid.uuid4().hex,
            "badge": badge.strip(),
            "verso": verso,
            "momento": (momento or datetime.now(UTC)).isoformat(),
        }
        if postazione:
            voce["postazione"] = postazione
        with self._coda() as db:
            db.execute(
                "INSERT INTO coda VALUES (?, ?, ?)",
                (voce["id_locale"], json.dumps(voce), time.time()),
            )
        try:
            esiti = self.invia()
        except (Errore, OSError):
            return {
                "esito": "in_coda",
                "messaggio": "Lettura salvata: sarà inviata appena possibile",
            }
        return next(
            (e for e in esiti if e.get("id_locale") == voce["id_locale"]), {"esito": "in_coda"}
        )

    def invia(self):
        """Invia le letture in coda, a lotti; toglie dalla coda quelle con un esito. Un invio
        alla volta (la lettura e il sottofondo non si sovrappongono)."""
        with self._invio:
            return self._invia()

    def _invia(self):
        tutti = []
        while True:
            with self._coda() as db:
                righe = db.execute(
                    "SELECT id_locale, dati FROM coda ORDER BY aggiunta LIMIT ?", (LOTTO,)
                ).fetchall()
            if not righe:
                return tutti
            voci = [json.loads(d) for _, d in righe]
            chiave = hashlib.sha256("".join(i for i, _ in righe).encode()).hexdigest()[:40]
            risposta = self.chiama(
                "POST",
                API + "/presenze/timbrature",
                {"timbrature": voci},
                cifra=True,
                extra={"Idempotency-Key": chiave},
            )
            esiti = risposta.get("esiti", [])
            with self._coda() as db:
                db.executemany(
                    "DELETE FROM coda WHERE id_locale = ?",
                    [(e["id_locale"],) for e in esiti if e.get("id_locale")],
                )
            tutti += esiti
            if len(righe) < LOTTO:
                return tutti

    def in_coda(self):
        with self._coda() as db:
            return db.execute("SELECT COUNT(*) FROM coda").fetchone()[0]


def _svuota_coda(lettore, ogni=60):
    """In sottofondo: ogni minuto riprova a inviare le letture rimaste in coda."""
    while True:
        time.sleep(ogni)
        if lettore.in_coda():
            with contextlib.suppress(Errore, OSError):
                lettore.invia()


def _ascolta(lettore, postazione, verso):
    threading.Thread(target=_svuota_coda, args=(lettore,), daemon=True).start()
    print("In ascolto: avvicina un badge (Ctrl+C per uscire).", flush=True)
    for riga in sys.stdin:
        codice = riga.strip()
        if codice:
            esito = lettore.leggi(codice, verso=verso, postazione=postazione)
            print(esito.get("messaggio") or esito.get("esito"), flush=True)


def main(argv=None):
    p = argparse.ArgumentParser(description="Lettore di badge per Gestione Associazione")
    p.add_argument("--cartella", default=os.environ.get("LETTORE_CARTELLA", "./stato-lettore"))
    sotto = p.add_subparsers(dest="comando", required=True)
    s = sotto.add_parser("inizializza")
    s.add_argument("--url", required=True)
    s.add_argument("--nome", required=True)
    s.add_argument("--ca", help="certificato della CA interna (PEM), se il gestionale ne usa una")
    s.add_argument(
        "--consenti-http",
        action="store_true",
        help="ammette http:// (solo per prove: firma e cifratura restano attive)",
    )
    s = sotto.add_parser("abbina")
    s.add_argument("--invito", required=True)
    sotto.add_parser("prova")
    sotto.add_parser("postazioni")
    s = sotto.add_parser("ascolta")
    s.add_argument("--postazione")
    s.add_argument("--verso", default="automatico", choices=["automatico", "entrata", "uscita"])
    sotto.add_parser("invia")
    sotto.add_parser("stato")
    a = p.parse_args(argv)
    lettore = Lettore(a.cartella)
    try:
        if a.comando == "inizializza":
            lettore.inizializza(a.url, a.nome, a.ca, a.consenti_http)
            print("Chiavi create. Ora: abbina --invito <codice ricevuto dall'amministratore>")
        elif a.comando == "abbina":
            impronta = lettore.abbina(a.invito)
            print(f"Abbinato. Impronta da confrontare con l'amministratore:\n  {impronta}")
        elif a.comando == "prova":
            print(json.dumps(lettore.prova(), indent=2, ensure_ascii=False))
        elif a.comando == "postazioni":
            for x in lettore.postazioni():
                print(f"{x['codice']}: {x['nome']} ({x['modo']})")
        elif a.comando == "ascolta":
            _ascolta(lettore, a.postazione, a.verso)
        elif a.comando == "invia":
            print(f"Inviate {len(lettore.invia())} letture; in coda {lettore.in_coda()}.")
        elif a.comando == "stato":
            c = lettore.config
            print(f"Gestionale: {c.get('url')} ({c.get('nome_gestionale', 'non abbinato')})")
            print(f"Impronta: {c.get('impronta', '-')}\nLetture in coda: {lettore.in_coda()}")
    except Errore as e:
        print(f"Errore: {e}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
