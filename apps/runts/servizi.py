# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Pratica RUNTS: requisiti calcolati dai dati (soci, volontari, lavoratori, cariche,
# *              rendiconti, denominazione, PEC), controllo dello statuto, fascicolo, scadenze dopo
# *              l'iscrizione (deposito del rendiconto entro 180 giorni dalla chiusura, art. 48 c. 3
# *              CTS come modificato dalla L. 104/2024; variazioni entro 30 giorni, DM 106/2020).
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

import hashlib
from datetime import date, timedelta
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q

from apps.core import moduli
from apps.core.audit import Azione, campi_modificati, registra

from .models import CLAUSOLE, Documento, Pratica, Variazione

OK, NO, AVVISO, INFO = "ok", "no", "avviso", "info"
MIN_PERSONE = 7  # ODV e APS: almeno 7 persone fisiche (artt. 32 e 35 CTS)
PATRIMONIO_MINIMO = Decimal("15000")  # associazioni con personalità giuridica (art. 22 c. 4)
GIORNI_DEPOSITO = 180
GIORNI_VARIAZIONE = 30
ESTENSIONI = {".pdf", ".p7m", ".doc", ".docx", ".odt", ".jpg", ".jpeg", ".png"}


class OperazioneNonValida(ValidationError):
    """Operazione rifiutata (messaggio per l'utente)."""


def attivo():
    return moduli.attivo("runts")


def pratica():
    p, _ = Pratica.objects.get_or_create(pk=1)
    return p


@transaction.atomic
def salva(form, utente):
    dettagli = campi_modificati(form)
    p = form.save(commit=False)
    if p.stato == Pratica.Stato.ISCRITTA and not p.iscritta_il:
        raise OperazioneNonValida("Indicare la data di iscrizione.")
    if p.stato != Pratica.Stato.PREPARAZIONE and not p.presentata_il:
        raise OperazioneNonValida("Indicare la data di presentazione della domanda.")
    p.modificato_da = utente
    p.save()
    if dettagli.get("campi"):
        registra(Azione.MODIFICA, p, utente=utente, **dettagli)
    return p


@transaction.atomic
def salva_statuto(p, spunte, utente):
    chiavi = {k for k, _, _ in CLAUSOLE}
    p.statuto = {k: True for k in spunte if k in chiavi}
    p.modificato_da = utente
    p.save(update_fields=["statuto", "modificato_da", "modificato_il"])
    registra(Azione.MODIFICA, p, utente=utente, statuto=f"{len(p.statuto)}/{len(CLAUSOLE)}")


def _req(nome, esito, dettaglio, norma=""):
    return {"nome": nome, "esito": esito, "dettaglio": dettaglio, "norma": norma}


def _denominazione(p, org):
    nome = org.denominazione.lower()
    attese = {"odv": ("odv", "organizzazione di volontariato"),
              "aps": ("aps", "associazione di promozione sociale"),
              "ets": ("ets", "ente del terzo settore")}[p.sezione]  # fmt: skip
    trovata = any(a in nome.replace(".", "").split() or a in nome for a in attese)
    return _req("Denominazione", OK if trovata else AVVISO,
                org.denominazione if trovata else f"«{org.denominazione}» non contiene "
                f"«{attese[0].upper()}» o «{attese[1]}»: va nello statuto (e qui, dopo "
                "l'iscrizione).", "art. 12, 32, 35")  # fmt: skip


def _cariche():
    from apps.organi.models import Carica, Organo

    oggi = date.today()
    in_carica = (Carica.objects.filter(Q(al__isnull=True) | Q(al__gt=oggi), dal__lte=oggi,
                                       organo__attivo=True)
                 .select_related("organo", "soggetto"))  # fmt: skip
    return in_carica, Organo


def requisiti(p):
    """[{nome, esito, dettaglio, norma}] calcolati dai dati del gestionale."""
    from apps.core.models import Organizzazione
    from apps.soci.models import Socio
    from apps.tesoreria.models import Esercizio

    org = Organizzazione.corrente()
    righe = [_denominazione(p, org)]
    righe.append(_req("Codice fiscale", OK if org.codice_fiscale else NO,
                      org.codice_fiscale or "Manca in Sistema → Organizzazione."))  # fmt: skip
    righe.append(_req("PEC dell'ente", OK if org.pec else NO,
                      org.pec or "Serve un indirizzo PEC (domicilio digitale) per la domanda e le "
                      "comunicazioni dell'ufficio.", "DM 106/2020"))  # fmt: skip

    persone = Socio.objects.attivi().filter(soggetto__tipo="persona").count()
    if p.sezione in ("odv", "aps"):
        righe.append(_req("Associati persone fisiche", OK if persone >= MIN_PERSONE else NO,
                          f"{persone} soci attivi (almeno {MIN_PERSONE}).",
                          "art. 32 c. 1, 35 c. 1"))  # fmt: skip
    else:
        righe.append(_req("Associati persone fisiche", INFO, f"{persone} soci attivi."))

    volontari = None
    if moduli.attivo("volontariato"):
        from apps.volontariato.models import Volontario

        volontari = Volontario.objects.attivi().count()
    if p.sezione in ("odv", "aps"):
        if volontari is None:
            righe.append(_req("Volontari", AVVISO, "Modulo Volontari spento: il numero dei "
                              "volontari non si può calcolare.", "art. 17"))  # fmt: skip
        else:
            limite = volontari / 2
            soglia = f"al massimo il 50% dei volontari ({volontari})"
            ammesso = p.lavoratori <= limite
            if p.sezione == "aps":
                soglia += f" o il 5% degli associati ({persone})"
                ammesso = ammesso or p.lavoratori <= persone * 0.05
            righe.append(_req("Lavoratori", OK if ammesso else NO,
                              f"{p.lavoratori} lavoratori: {soglia}.",
                              "art. 33 c. 1" if p.sezione == "odv" else "art. 36"))  # fmt: skip
            righe.append(_req("Volontari", OK if volontari else NO,
                              f"{volontari} volontari iscritti nel registro: l'attività si svolge "
                              "prevalentemente con i volontari associati.",
                              "art. 32 c. 1, 35 c. 1"))  # fmt: skip

    cariche, Organo = _cariche()
    presidente = cariche.filter(ruolo="presidente", organo__tipo=Organo.Tipo.CONSIGLIO).first()
    consiglio = cariche.filter(organo__tipo=Organo.Tipo.CONSIGLIO).count()
    righe.append(_req("Organo di amministrazione",
                      OK if presidente and consiglio else NO,
                      f"Presidente: {presidente.soggetto.nome_completo if presidente else 'manca'}"
                      f"; {consiglio} componenti in carica.", "art. 26"))  # fmt: skip
    senza_cf = [c.soggetto.nome_completo for c in cariche if not c.soggetto.codice_fiscale]
    if senza_cf:
        righe.append(_req("Dati delle cariche", NO, "Codice fiscale mancante: "
                          + ", ".join(sorted(set(senza_cf))) + "."))  # fmt: skip
    controllo = cariche.filter(organo__tipo=Organo.Tipo.CONTROLLO).exists()
    righe.append(_req("Organo di controllo", OK if controllo else INFO,
                      "Presente." if controllo else "Obbligatorio solo se per due esercizi "
                      "consecutivi si superano due delle soglie dell'art. 30 (attivo 110.000 €, "
                      "entrate 220.000 €, 5 dipendenti).", "art. 30"))  # fmt: skip

    ultimo = Esercizio.objects.filter(anno__lt=date.today().year).order_by("-anno").first()
    if ultimo and ultimo.stato == Esercizio.Stato.CHIUSO and ultimo.approvazione:
        righe.append(_req("Ultimo rendiconto", OK, f"{ultimo.anno}: {ultimo.approvazione}.",
                          "art. 13"))  # fmt: skip
    else:
        anno = ultimo.anno if ultimo else date.today().year - 1
        testo = (
            f"Rendiconto {anno} non chiuso o senza gli estremi dell'approvazione "
            "(Tesoreria → esercizio)."
        )
        righe.append(_req("Ultimo rendiconto", AVVISO, testo, "art. 13"))

    if p.personalita_giuridica:
        ok = p.patrimonio is not None and p.patrimonio >= PATRIMONIO_MINIMO
        righe.append(_req("Patrimonio minimo", OK if ok else NO,
                          f"{p.patrimonio or 0} € (almeno 15.000 €, attestati dal notaio).",
                          "art. 22 c. 4"))  # fmt: skip

    spuntate = len(p.statuto)
    righe.append(_req("Statuto", OK if spuntate == len(CLAUSOLE) else AVVISO,
                      f"{spuntate} clausole su {len(CLAUSOLE)} controllate."))  # fmt: skip
    tipi = set(p.documenti.values_list("tipo", flat=True))
    mancanti = [Documento.Tipo(t).label for t in ("statuto", "atto") if t not in tipi]
    righe.append(_req("Fascicolo", NO if mancanti else OK,
                      "Mancano: " + ", ".join(mancanti) + "." if mancanti
                      else "Statuto e atto costitutivo presenti."))  # fmt: skip
    return righe


def elenco_cariche():
    cariche, _ = _cariche()
    return list(cariche.order_by("organo__ordine", "organo__nome", "ruolo", "soggetto__cognome"))


@transaction.atomic
def aggiungi_documento(p, utente, *, tipo, file, descrizione=""):
    from pathlib import Path

    if Path(file.name).suffix.lower() not in ESTENSIONI:
        raise OperazioneNonValida("Formato non ammesso: PDF, P7M, documenti o immagini.")
    if tipo not in Documento.Tipo.values:
        raise OperazioneNonValida("Tipo di documento non valido.")
    sha = hashlib.sha256()
    for blocco in file.chunks():
        sha.update(blocco)
    d = Documento.objects.create(pratica=p, tipo=tipo, descrizione=descrizione.strip()[:200],
                                 file=file, nome_originale=Path(file.name).name[:255],
                                 caricato_da=utente)  # fmt: skip
    registra(Azione.MODIFICA, p, utente=utente, documento=d.get_tipo_display(),
             impronta=sha.hexdigest())  # fmt: skip
    return d


@transaction.atomic
def togli_documento(d, utente):
    p, nome = d.pratica, str(d)
    d.file.delete(save=False)
    d.delete()
    registra(Azione.MODIFICA, p, utente=utente, documento_tolto=nome)


@transaction.atomic
def aggiungi_variazione(p, utente, *, avvenuta_il, descrizione):
    if not descrizione.strip():
        raise OperazioneNonValida("Descrivere la variazione.")
    v = Variazione.objects.create(
        pratica=p,
        avvenuta_il=avvenuta_il,
        descrizione=descrizione.strip()[:255],
        registrata_da=utente,
    )
    registra(Azione.MODIFICA, p, utente=utente, variazione=v.descrizione)
    return v


@transaction.atomic
def comunica_variazione(v, utente, giorno):
    v.comunicata_il = giorno
    v.save(update_fields=["comunicata_il"])
    registra(Azione.MODIFICA, v.pratica, utente=utente, variazione_comunicata=v.descrizione)


def scadenza_deposito(anno):
    """Deposito del rendiconto dell'esercizio (anno solare): 180 giorni dalla chiusura."""
    return date(anno, 12, 31) + timedelta(days=GIORNI_DEPOSITO)


def scadenze(p, oggi=None):
    """[(adempimento, entro il, fatto)] dopo l'iscrizione."""
    oggi = oggi or date.today()
    if p.stato != Pratica.Stato.ISCRITTA:
        return []
    from apps.tesoreria.models import Esercizio

    righe = []
    anno = oggi.year - 1
    if p.iscritta_il and p.iscritta_il.year <= anno + 1:
        es = Esercizio.objects.filter(anno=anno).first()
        fatto = bool(es and es.stato == Esercizio.Stato.CHIUSO and es.approvazione)
        righe.append((f"Deposito del rendiconto {anno} (con la relazione, se dovuta)",
                      scadenza_deposito(anno), "approvato" if fatto else ""))  # fmt: skip
    for v in p.variazioni.filter(comunicata_il__isnull=True):
        righe.append((f"Comunicare: {v.descrizione}", v.avvenuta_il + timedelta(GIORNI_VARIAZIONE),
                      ""))  # fmt: skip
    if moduli.attivo("cinquepermille"):
        righe.append(("Cinque per mille: domanda di accreditamento dal portale RUNTS, poi "
                      "elenco permanente (DPCM 23/7/2020)", None, ""))  # fmt: skip
    return sorted(righe, key=lambda r: r[1] or date.max)
