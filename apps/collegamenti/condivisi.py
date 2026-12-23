# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Dati condivisi con federazione e sezioni collegate (ADR-030, F4): cariche
# *              (organigramma), numeri del tesseramento ed eventi condivisi letti dalla
# *              controparte, iscrizione dei propri soci agli eventi condivisi. Rieseguibile.
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

import logging
import uuid
from datetime import date

from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from apps.api.models import ClienteApi, DatiControparte
from apps.core.audit import Azione, registra

from . import client
from .trasporto import ErroreTrasporto

log = logging.getLogger(__name__)
MAX_PAGINE = 20


class OperazioneNonValida(Exception):
    pass


def _errore(risposta):
    if risposta.stato == 403:
        return "la controparte non ci ha concesso l'ambito necessario"
    return client._problema(risposta)


def _leggi(cliente, percorso):
    """GET firmato; restituisce i dati o solleva OperazioneNonValida con un messaggio chiaro."""
    try:
        risposta, _, _ = client.chiama(cliente, "GET", percorso)
    except (client.ErroreCollegamento, ErroreTrasporto) as e:
        raise OperazioneNonValida(f"controparte non raggiungibile: {e}") from e
    if risposta.stato != 200:
        raise OperazioneNonValida(_errore(risposta))
    return client.json_risposta(risposta)


def controparti():
    return ClienteApi.objects.filter(
        stato=ClienteApi.Stato.ATTIVA,
        tipo=ClienteApi.Tipo.INSTALLAZIONE,
    )  # fmt: skip  federazione, sezioni e installazioni pari (sezione ↔ sezione, F5)


# --- cariche e numeri ----------------------------------------------------------------------------


def _salva(cliente, tipo, dati=None, errore=""):
    voce, _ = DatiControparte.objects.get_or_create(cliente=cliente, tipo=tipo)
    voce.tentato_il = timezone.now()
    voce.errore = errore[:1000]
    if not errore:
        voce.dati, voce.letto_il = dati, voce.tentato_il
    voce.save()
    return voce


def aggiorna_dati(cliente):
    """Organigramma e numeri del tesseramento dell'anno in corso. L'errore resta sulla voce
    (e i dati letti prima restano validi)."""
    numeri = cliente.ruolo != ClienteApi.Ruolo.PARI  # fra sezioni pari mai i numeri dei soci
    for tipo, percorso in ((DatiControparte.Tipo.ORGANIGRAMMA, "/organigramma"),
                           (DatiControparte.Tipo.TESSERAMENTO,
                            f"/tesseramento?anno={date.today().year}")):  # fmt: skip
        if tipo == DatiControparte.Tipo.TESSERAMENTO and not numeri:
            continue
        try:
            dati = _leggi(cliente, percorso)
        except OperazioneNonValida as e:
            _salva(cliente, tipo, errore=str(e))
            continue
        _salva(cliente, tipo, dati)


def dati_di(cliente):
    return {v.tipo: v for v in cliente.dati_letti.all()}


# --- eventi condivisi ----------------------------------------------------------------------------


def _data(testo):
    return parse_datetime(testo) if testo else None


def aggiorna_eventi(cliente):
    """Copia locale degli eventi che la controparte ha segnato «condiviso», da oggi in poi
    (gli altri eventi, pur visibili via API, non si mostrano). Quelli non più
    condivisi (o cancellati) spariscono dalla copia, salvo che vi abbiamo iscritto qualcuno."""
    from apps.eventi.models import EventoCondiviso

    oggi = date.today().isoformat()
    percorso, letti = f"/eventi?dal={oggi}", {}
    for _ in range(MAX_PAGINE):
        pagina = _leggi(cliente, percorso)
        for e in pagina.get("risultati") or []:
            if e.get("condiviso"):
                letti[e["uuid"]] = e
        if not pagina.get("successivo"):
            break
        percorso = f"/eventi?dal={oggi}&cursore={pagina['successivo']}"
    adesso = timezone.now()
    copie = []
    with transaction.atomic():
        for u, e in letti.items():
            if not e.get("condiviso") or not _data(e.get("inizio")):
                continue
            condiviso, _ = EventoCondiviso.objects.update_or_create(
                cliente=cliente, uuid=u,
                defaults={"versione": e.get("versione") or 1, "titolo": e["titolo"][:200],
                          "inizio": _data(e["inizio"]), "fine": _data(e.get("fine")),
                          "luogo": (e.get("luogo") or "")[:200],
                          "annullato": bool(e.get("annullato")), "dati": e, "letto_il": adesso},
            )  # fmt: skip
            copie.append(condiviso)
        spariti = EventoCondiviso.objects.filter(cliente=cliente, inizio__date__gte=oggi).exclude(
            uuid__in=list(letti)
        )
        # con iscritti o con la copia pubblicata sul nostro sito: resta (la copia non si tocca)
        spariti.filter(adesioni_inviate__isnull=True, copia__isnull=True).delete()
        spariti.update(annullato=True, letto_il=adesso)  # con iscritti: resta, come annullato
    for condiviso in copie:  # fuori dalla transazione: legge i materiali dalla controparte
        if hasattr(condiviso, "copia"):
            try:
                allinea_copia(condiviso)
            except OperazioneNonValida as e:
                log.warning("Copia di «%s» non allineata: %s", condiviso.titolo, e)
    return len(letti)


# --- evento condiviso pubblicato sul nostro sito -------------------------------------------------

CAMPI_COPIA = ("titolo", "tipo", "inizio", "fine", "luogo", "descrizione", "quota", "annullato")


def _valori_copia(condiviso):
    from apps.eventi.models import Evento

    d = condiviso.dati
    tipo = d.get("tipo") if d.get("tipo") in Evento.Tipo.values else Evento.Tipo.ALTRO
    return {
        "titolo": condiviso.titolo, "tipo": tipo, "inizio": condiviso.inizio,
        "fine": condiviso.fine, "luogo": condiviso.luogo,
        "descrizione": (d.get("descrizione") or "")[:20000],
        "quota": (d.get("quota") or "")[:100], "annullato": condiviso.annullato,
    }  # fmt: skip


def _allinea_materiali(copia, condiviso):
    """Copia locandina e PDF dell'originale (solo i nuovi) e toglie quelli non più presenti."""
    import base64

    from apps.eventi import servizi as eventi

    remoti = [m for m in condiviso.dati.get("materiali") or []
              if m.get("tipo") in ("locandina", "documento") and m.get("id")]  # fmt: skip
    ids = {str(m["id"])[:64] for m in remoti}
    for m in copia.materiali.exclude(origine=""):
        if m.origine not in ids:
            m.file.delete(save=False)
            m.delete()
    presenti = set(copia.materiali.values_list("origine", flat=True))
    errori = []
    for m in remoti:
        origine = str(m["id"])[:64]
        if origine in presenti:
            continue
        try:
            letto = _leggi(condiviso.cliente, f"/eventi/materiali/{origine}")
            dati = base64.b64decode(letto.get("dati") or "", validate=True)
            eventi.materiale_da_dati(
                copia, tipo=m["tipo"], dati=dati, titolo=m.get("titolo") or "",
                nome_file=m.get("nome_file") or "", origine=origine,
            )  # fmt: skip
        except (OperazioneNonValida, eventi.OperazioneNonValida, ValueError) as e:
            errori.append(f"{m.get('titolo') or m['tipo']}: {e}")
    return errori


def pubblica_sul_sito(condiviso, utente):
    """Fa dell'evento condiviso un nostro evento con «pubblica sui siti collegati»: dati e
    materiali (locandina, PDF) copiati e poi allineati a ogni lettura. Le adesioni dal nostro
    sito restano nostre (si iscrivono poi alla controparte con «Iscrivi i nostri soci»).
    Restituisce (evento, avvisi)."""
    from apps.eventi.models import Evento

    if hasattr(condiviso, "copia"):
        raise OperazioneNonValida("L'evento è già fra i nostri, pubblicato sul sito.")
    if condiviso.annullato:
        raise OperazioneNonValida("L'evento è annullato.")
    d = condiviso.dati
    with transaction.atomic():
        evento = Evento.objects.create(
            **_valori_copia(condiviso), pubblico=True, sito=True,
            adesioni_aperte=bool(d.get("adesioni_aperte")),
            chiusura_adesioni=_data(d.get("chiusura_adesioni")),
            accompagnatori=min(int(d.get("accompagnatori_max") or 0), 20),
            condiviso_da=condiviso, versione_origine=condiviso.versione,
            creato_da=utente, modificato_da=utente,
        )  # fmt: skip
        descrizione = f"Evento di {condiviso.cliente} pubblicato sul nostro sito"
        registra(Azione.CREAZIONE, evento, utente=utente, descrizione=descrizione)
    avvisi = _allinea_materiali(evento, condiviso)
    if evento.materiali.exists():
        evento.tocca()
    return evento, avvisi


def allinea_copia(condiviso):
    """Riporta sulla nostra copia le modifiche dell'originale (nuova versione)."""
    copia = condiviso.copia
    if condiviso.versione <= copia.versione_origine:
        return False
    for campo, valore in _valori_copia(condiviso).items():
        setattr(copia, campo, valore)
    copia.versione_origine = condiviso.versione
    copia.save()
    _allinea_materiali(copia, condiviso)
    copia.tocca()
    registra(Azione.MODIFICA, copia, descrizione=f"Allineato all'evento di {condiviso.cliente}")
    return True


def aggiorna_rubrica(cliente):
    """Rubrica condivisa dalla nostra federazione (liste e schede non di soci)."""
    from apps.comunicazioni import rubrica_condivisa

    dati = _leggi(cliente, "/rubrica")
    try:
        return rubrica_condivisa.ricevi(dati, fonte=cliente.istanza, fonte_nome=cliente.nome)
    except rubrica_condivisa.FileNonValido as e:
        raise OperazioneNonValida(" ".join(e.messages)) from e


def aggiorna(cliente):
    """Un giro di lettura: cariche, numeri, eventi e (dalla federazione) rubrica condivisa.
    Restituisce un riepilogo testuale."""
    aggiorna_dati(cliente)
    try:
        testo = f"{aggiorna_eventi(cliente)} eventi condivisi"
    except OperazioneNonValida as e:
        testo = f"eventi: {e}"
    if cliente.ruolo == ClienteApi.Ruolo.FEDERAZIONE and cliente.istanza:
        try:
            testo += f"; rubrica: {aggiorna_rubrica(cliente).riepilogo()}"
        except OperazioneNonValida as e:
            testo += f"; rubrica: {e}"
    return testo


def aggiorna_tutti():
    from . import trasferimenti

    esiti = {c.nome: aggiorna(c) for c in controparti() if c.abbinata}
    if inviati := trasferimenti.invia_esiti_sospesi():
        esiti["trasferimenti"] = f"{inviati} esiti inviati"
    return esiti


# --- iscrizione dei propri soci a un evento condiviso --------------------------------------------


def iscrivi(evento, soggetto, utente, *, accompagnatori=0, note=""):
    """Iscrive un nostro socio (o una persona dell'anagrafica) all'evento della controparte."""
    from apps.eventi.models import AdesioneInviata

    if evento.annullato:
        raise OperazioneNonValida("L'evento è annullato.")
    if evento.adesioni_valide().filter(soggetto=soggetto).exists():
        raise OperazioneNonValida(f"{soggetto.nome_completo} è già iscritto.")
    corpo = {"cognome": soggetto.cognome or soggetto.nome_completo, "nome": soggetto.nome or "",
             "accompagnatori": accompagnatori, "note": note[:255],
             "riferimento_esterno": f"soggetto:{soggetto.pk}"}  # fmt: skip
    try:
        risposta, _, _ = client.chiama(
            evento.cliente, "POST", f"/eventi/{evento.uuid}/adesioni", corpo, cifra=True,
            extra={"Idempotency-Key": uuid.uuid4().hex},
        )  # fmt: skip
    except (client.ErroreCollegamento, ErroreTrasporto) as e:
        raise OperazioneNonValida(f"Controparte non raggiungibile: {e}") from e
    if risposta.stato != 201:
        raise OperazioneNonValida(f"Iscrizione rifiutata: {_errore(risposta)}")
    dati = client.json_risposta(risposta)
    adesione = AdesioneInviata.objects.create(
        evento=evento, soggetto=soggetto, cognome=corpo["cognome"], nome=corpo["nome"],
        accompagnatori=accompagnatori, note=corpo["note"], uuid_remoto=dati.get("uuid"),
        versione_remota=dati.get("versione") or 1, inviata_da=utente,
    )  # fmt: skip
    descrizione = f"Iscrizione all'evento «{evento.titolo}» di {evento.cliente}"
    registra(Azione.CREAZIONE, adesione, utente=utente, descrizione=descrizione)
    return adesione


def annulla(adesione, utente):
    if adesione.annullata:
        return adesione
    if adesione.uuid_remoto:
        try:
            risposta, _, _ = client.chiama(
                adesione.evento.cliente, "DELETE", f"/adesioni/{adesione.uuid_remoto}",
                extra={"If-Match": f'"{adesione.versione_remota}"'},
            )  # fmt: skip
        except (client.ErroreCollegamento, ErroreTrasporto) as e:
            raise OperazioneNonValida(f"Controparte non raggiungibile: {e}") from e
        if risposta.stato not in (204, 404):
            raise OperazioneNonValida(f"Annullamento rifiutato: {_errore(risposta)}")
    adesione.annullata = True
    adesione.save(update_fields=["annullata"])
    registra(Azione.MODIFICA, adesione, utente=utente,
             descrizione=f"Iscrizione all'evento «{adesione.evento.titolo}» annullata")  # fmt: skip
    return adesione
