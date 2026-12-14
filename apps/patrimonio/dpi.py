# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Dispositivi di protezione individuale: scheda del bene, consegne ai volontari con
# *              restituzione, distribuzione nei servizi con ritiro ed esito (efficiente,
# *              danneggiato, smarrito), verifiche periodiche, stato (scaduto, da verificare,
# *              non idoneo), consegne forzate con motivazione e scadenze. Le viste chiamano solo
# *              queste funzioni.
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

import hashlib
from datetime import date, timedelta

from django.core.files.base import ContentFile
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from apps.core.audit import Azione, registra

from .models import Bene, ConsegnaDPI, DistribuzioneDPI, SchedaDPI, VerificaDPI
from .servizi import OperazioneNonValida

PREAVVISO = timedelta(days=60)  # scadenza o verifica vicina: «in scadenza»


class Stato:
    IDONEO = "idoneo"
    IN_SCADENZA = "in_scadenza"
    DA_VERIFICARE = "da_verificare"
    SCADUTO = "scaduto"
    DA_RIPARARE = "da_riparare"
    FUORI_USO = "fuori_uso"


ETICHETTE = {
    Stato.IDONEO: "utilizzabile",
    Stato.IN_SCADENZA: "in scadenza",
    Stato.DA_VERIFICARE: "verifica da fare",
    Stato.SCADUTO: "scaduto",
    Stato.DA_RIPARARE: "da riparare",
    Stato.FUORI_USO: "fuori uso",
}
NON_CONSEGNABILI = {Stato.DA_VERIFICARE, Stato.SCADUTO, Stato.DA_RIPARARE, Stato.FUORI_USO}


def e_dpi(bene):
    return bene.categoria.dpi


def e_collettivo(bene):
    """Dispositivo collettivo (transenne, coni, estintori…): si affida al servizio in quantità."""
    return scheda(bene).uso == SchedaDPI.Uso.COLLETTIVO


def e_monouso(bene):
    """Monouso (guanti, mascherine…): si distribuisce a persona e si consuma (scala la scorta)."""
    return scheda(bene).uso == SchedaDPI.Uso.MONOUSO


def sotto_scorta(bene, liberi=None):
    s = scheda(bene)
    if s.scorta_minima is None:
        return False
    return (disponibili(bene) if liberi is None else liberi) < s.scorta_minima


def scheda(bene):
    """La scheda DPI del bene (vuota, non salvata, se non è ancora stata compilata)."""
    try:
        return bene.dpi
    except SchedaDPI.DoesNotExist:
        return SchedaDPI(bene=bene)


def guasti_aperti(bene):
    """Pezzi dichiarati danneggiati (o smarriti, se era l'unico) nei servizi e non ancora rimessi
    in uso da una verifica."""
    return bene.distribuzioni_dpi.filter(
        esito__in=[DistribuzioneDPI.Esito.DANNEGGIATO, DistribuzioneDPI.Esito.SMARRITO],
        riparato_il__isnull=True,
    ).select_related("servizio")


def ultima_verifica(bene):
    return bene.verifiche_dpi.order_by("-data", "-pk").first()


def prossima_verifica(bene, s=None, ultima=None):
    """Data entro cui fare la prossima verifica (None: il DPI non ha verifiche periodiche).
    Senza verifiche registrate si conta dall'acquisizione o dalla fabbricazione; se non si sa
    nulla, la verifica va fatta subito (oggi)."""
    from apps.volontariato.qualifiche import aggiungi_mesi

    s = s or scheda(bene)
    if not s.verifica_mesi:
        return None
    ultima = ultima if ultima is not None else ultima_verifica(bene)
    base = ultima.data if ultima else (bene.data_acquisizione or s.fabbricato_il)
    return aggiungi_mesi(base, s.verifica_mesi) if base else date.today()


def stato_di(bene, oggi=None):
    """(stato, motivo leggibile, prossima verifica) del DPI al giorno indicato."""
    oggi = oggi or date.today()
    s = scheda(bene)
    ultima = ultima_verifica(bene)
    prossima = prossima_verifica(bene, s, ultima or False)
    if ultima and ultima.esito == VerificaDPI.Esito.FUORI_USO:
        return Stato.FUORI_USO, f"fuori uso dalla verifica del {ultima.data:%d/%m/%Y}", prossima
    if ultima and ultima.esito == VerificaDPI.Esito.DA_RIPARARE:
        return Stato.DA_RIPARARE, f"da riparare (verifica del {ultima.data:%d/%m/%Y})", prossima
    if guasto := guasti_aperti(bene).order_by("-restituito_il").first():
        return (
            Stato.DA_RIPARARE,
            (
                f"{guasto.get_esito_display().lower()} nel servizio «{guasto.servizio.titolo}» del "
                f"{timezone.localtime(guasto.restituito_il):%d/%m/%Y}"
                + (f": {guasto.note_esito}" if guasto.note_esito else "")
            ),
            prossima,
        )
    if s.scadenza and s.scadenza < oggi:
        return Stato.SCADUTO, f"scaduto il {s.scadenza:%d/%m/%Y}", prossima
    if prossima and prossima < oggi:
        return Stato.DA_VERIFICARE, f"verifica da fare entro il {prossima:%d/%m/%Y}", prossima
    if (s.scadenza and s.scadenza - PREAVVISO <= oggi) or (
        prossima and prossima - PREAVVISO <= oggi
    ):
        quando = [f"scade il {s.scadenza:%d/%m/%Y}" if s.scadenza and
                  s.scadenza - PREAVVISO <= oggi else "",
                  f"verifica entro il {prossima:%d/%m/%Y}" if prossima and
                  prossima - PREAVVISO <= oggi else ""]  # fmt: skip
        return Stato.IN_SCADENZA, ", ".join(q for q in quando if q), prossima
    return Stato.IDONEO, "", prossima


def consegne_in_corso(bene):
    return bene.consegne_dpi.filter(restituito_il__isnull=True).select_related("soggetto")


def distribuzioni_in_corso(bene):
    return bene.distribuzioni_dpi.filter(restituito_il__isnull=True)


def in_uso_nei_servizi(bene):
    return distribuzioni_in_corso(bene).aggregate(n=Sum("quantita"))["n"] or 0


def disponibili(bene):
    """Pezzi liberi: né in dotazione personale né distribuiti in un servizio in corso."""
    return bene.quantita - consegne_in_corso(bene).count() - in_uso_nei_servizi(bene)


def _controlla_stato(bene, giorno, utente, forza):
    """Blocco per lo stato del DPI (scaduto, da verificare, da riparare, fuori uso). Si supera
    solo con il permesso «forza_dpi» e una motivazione: restituisce il motivo della forzatura."""
    stato, motivo, _ = stato_di(bene, giorno)
    if stato not in NON_CONSEGNABILI:
        return ""
    forza = (forza or "").strip()
    if not forza:
        raise OperazioneNonValida(f"{bene.nome}: non si può consegnare, {motivo}.")
    if not (utente and utente.has_perm("patrimonio.forza_dpi")):
        raise OperazioneNonValida(
            f"{bene.nome}: {motivo}. Solo chi è autorizzato (es. il presidente) può forzare "
            "la consegna."
        )
    return f"{motivo} — forzato: {forza}"[:255]


def _avviso_qualifica(bene, soggetto, giorno):
    s = scheda(bene)
    if not s.qualifica_richiesta_id:
        return None
    from apps.volontariato.models import Qualifica
    from apps.volontariato.qualifiche import valida_al

    tipo = s.qualifica_richiesta
    if any(valida_al(q, giorno) for q in Qualifica.objects.filter(soggetto=soggetto, tipo=tipo)):
        return None
    return f"{soggetto.nome_completo} non ha la qualifica valida richiesta per l'uso ({tipo})."


# --- scheda --------------------------------------------------------------------------------------


def _allega(oggetto, file, campo, campo_nome):
    from apps.protocollo.servizi import OperazioneNonValida as FileNonValido
    from apps.protocollo.servizi import controlla_file, nome_file_sicuro

    try:
        controlla_file(file.name, file.size)
    except FileNonValido as e:
        raise OperazioneNonValida(" ".join(e.messages)) from e
    dati = file.read()
    nome = nome_file_sicuro(file.name)
    setattr(oggetto, campo_nome, nome)
    oggetto.impronta = hashlib.sha256(dati).hexdigest()
    getattr(oggetto, campo).save(nome, ContentFile(dati), save=False)


@transaction.atomic
def salva_scheda(form, utente, *, istruzioni=None):
    """Salva la scheda DPI (form su SchedaDPI con l'istanza del bene già impostata)."""
    from apps.core.audit import campi_modificati

    s = form.instance
    if not e_dpi(s.bene):
        raise OperazioneNonValida("Il bene non è in una categoria di DPI.")
    if s.scadenza and s.fabbricato_il and s.scadenza < s.fabbricato_il:
        raise OperazioneNonValida("La scadenza non può venire prima della fabbricazione.")
    nuova = s.pk is None
    dettagli = {} if nuova else campi_modificati(form)
    s = form.save(commit=False)
    if istruzioni:
        _allega(s, istruzioni, "istruzioni", "nome_istruzioni")
        dettagli["istruzioni"] = s.nome_istruzioni
    s.save()
    registra(Azione.MODIFICA, s.bene, utente=utente, scheda_dpi=True, **dettagli)
    return s


# --- consegne ------------------------------------------------------------------------------------


def controlla_consegna(bene, soggetto, giorno=None, *, utente=None, forza=""):
    """Solleva OperazioneNonValida se il DPI non si può consegnare; restituisce (avviso, motivo
    della forzatura). L'addestramento mancante si segnala, non blocca."""
    giorno = giorno or date.today()
    if not e_dpi(bene):
        raise OperazioneNonValida("Il bene non è in una categoria di DPI.")
    if bene.stato != Bene.Stato.IN_DOTAZIONE:
        raise OperazioneNonValida(
            "Il DPI non è in dotazione (in prestito o uscito dal patrimonio)."
        )
    if e_collettivo(bene):
        raise OperazioneNonValida(
            "È un dispositivo collettivo: si affida ai servizi (o si presta), non alla persona."
        )
    if e_monouso(bene):
        raise OperazioneNonValida("È un dispositivo monouso: si distribuisce nei servizi.")
    forzatura = _controlla_stato(bene, giorno, utente, forza)
    if soggetto.tipo != soggetto.Tipo.PERSONA:
        raise OperazioneNonValida("I DPI si consegnano solo alle persone.")
    if consegne_in_corso(bene).filter(soggetto=soggetto).exists():
        raise OperazioneNonValida(f"{soggetto.nome_completo} ha già un pezzo di questo DPI.")
    if disponibili(bene) <= 0:
        raise OperazioneNonValida("Tutti i pezzi di questo DPI sono già consegnati.")
    return _avviso_qualifica(bene, soggetto, giorno), forzatura


@transaction.atomic
def consegna(bene, soggetto, utente, *, data=None, note="", forza=""):
    """Affida un pezzo del DPI alla persona. Restituisce (consegna, avviso o None). Un DPI
    bloccato si consegna solo con `forza` (motivazione) e il permesso patrimonio.forza_dpi."""
    data = data or date.today()
    bene = Bene.objects.select_for_update().select_related("categoria").get(pk=bene.pk)
    if data > date.today():
        raise OperazioneNonValida("La data di consegna non può essere nel futuro.")
    avviso, forzatura = controlla_consegna(bene, soggetto, data, utente=utente, forza=forza)
    c = ConsegnaDPI.objects.create(bene=bene, soggetto=soggetto, consegnato_il=data,
                                   note=note.strip(), motivo_forzatura=forzatura,
                                   forzata_da=utente if forzatura else None, creato_da=utente,
                                   modificato_da=utente)  # fmt: skip
    registra(Azione.CREAZIONE, c, utente=utente, bene=bene.codice, a=soggetto.nome_completo,
             **({"forzatura": forzatura} if forzatura else {}))  # fmt: skip
    return c, avviso


@transaction.atomic
def restituisci(consegna_dpi, utente, *, data=None, note=""):
    c = ConsegnaDPI.objects.select_for_update().get(pk=consegna_dpi.pk)
    data = data or date.today()
    if not c.in_corso:
        raise OperazioneNonValida("Il DPI è già stato restituito.")
    if data < c.consegnato_il:
        raise OperazioneNonValida("La restituzione non può precedere la consegna.")
    c.restituito_il, c.note_restituzione, c.modificato_da = data, note.strip()[:255], utente
    c.save()
    registra(Azione.MODIFICA, c, utente=utente, restituito=str(data), note=c.note_restituzione)
    return c


# --- verifiche -----------------------------------------------------------------------------------


@transaction.atomic
def registra_verifica(bene, utente, *, data, esito, eseguita_da, note="", documento=None):
    bene = Bene.objects.select_for_update().select_related("categoria").get(pk=bene.pk)
    if not e_dpi(bene):
        raise OperazioneNonValida("Il bene non è in una categoria di DPI.")
    if not bene.in_patrimonio:
        raise OperazioneNonValida("Il bene non è più nel patrimonio.")
    if data > date.today():
        raise OperazioneNonValida("La data della verifica non può essere nel futuro.")
    if not (eseguita_da or "").strip():
        raise OperazioneNonValida("Indica chi ha fatto la verifica.")
    v = VerificaDPI(bene=bene, data=data, esito=esito, eseguita_da=eseguita_da.strip(),
                    note=note.strip(), creato_da=utente, modificato_da=utente)  # fmt: skip
    if documento:
        _allega(v, documento, "documento", "nome_documento")
    v.save()
    rimessi = 0
    if esito == VerificaDPI.Esito.IDONEO:  # i pezzi danneggiati nei servizi tornano in uso
        rimessi = guasti_aperti(bene).update(riparato_il=timezone.now())
    registra(Azione.CREAZIONE, v, utente=utente, bene=bene.codice, esito=v.get_esito_display(),
             **({"pezzi_rimessi_in_uso": rimessi} if rimessi else {}))  # fmt: skip
    return v


# --- distribuzione nei servizi -------------------------------------------------------------------


def richiesti_dal_servizio(servizio):
    """I dispositivi richiesti dal servizio (o, se non indicati, dal suo modello), ciascuno con
    `collettivo` e `richiesti` (quantità per il servizio; 1 a persona per gli individuali)."""
    from apps.volontariato.models import DpiModello, DpiRichiesto

    righe = DpiRichiesto.objects.filter(servizio=servizio)
    if not righe.exists() and servizio.tipo_id:
        righe = DpiModello.objects.filter(modello_id=servizio.tipo_id)
    beni = []
    for r in righe.exclude(bene__stato=Bene.Stato.USCITO).select_related(
            "bene__categoria", "bene__dpi").order_by("bene__nome"):  # fmt: skip
        b = r.bene
        b.collettivo, b.monouso = e_collettivo(b), e_monouso(b)
        b.richiesti = r.quantita if (b.collettivo or b.monouso) else 1
        beni.append(b)
    return beni


def distribuzioni(servizio):
    return (servizio.distribuzioni_dpi.select_related("bene", "soggetto")
            .order_by("soggetto__cognome", "soggetto__nome", "bene__nome", "pk"))  # fmt: skip


@transaction.atomic
def distribuisci(servizio, bene, soggetto, *, quantita=1, utente=None, da_soggetto=None,
                 forza=""):  # fmt: skip
    """Dà un pezzo del DPI individuale a un partecipante, o affida `quantita` pezzi di un
    dispositivo collettivo a un partecipante (di norma il responsabile), per il servizio.
    Restituisce (distribuzione, avviso). La forzatura di un dispositivo bloccato è riservata agli
    utenti con patrimonio.forza_dpi."""
    from apps.volontariato.models import Partecipazione, Servizio

    servizio = Servizio.objects.select_for_update().get(pk=servizio.pk)
    bene = Bene.objects.select_for_update().select_related("categoria").get(pk=bene.pk)
    if servizio.stato == Servizio.Stato.ANNULLATO:
        raise OperazioneNonValida("Il servizio è annullato.")
    if servizio.stato == Servizio.Stato.SVOLTO:
        raise OperazioneNonValida("Il servizio è già chiuso.")
    fuori = [Partecipazione.Stato.RITIRATO, Partecipazione.Stato.ASSENTE]
    partecipa = servizio.partecipazioni.filter(soggetto=soggetto).exclude(stato__in=fuori)
    if not partecipa.exists() and servizio.responsabile_id != soggetto.pk:
        raise OperazioneNonValida(f"{soggetto.nome_completo} non partecipa al servizio.")
    if not e_dpi(bene):
        raise OperazioneNonValida("Il bene non è in una categoria di DPI.")
    if bene.stato != Bene.Stato.IN_DOTAZIONE:
        raise OperazioneNonValida(f"{bene.nome}: non è in dotazione.")
    collettivo, monouso = e_collettivo(bene), e_monouso(bene)
    if not (collettivo or monouso) and quantita != 1:
        raise OperazioneNonValida(f"{bene.nome}: un DPI individuale si dà un pezzo a persona.")
    if quantita < 1:
        raise OperazioneNonValida("Indica quanti pezzi.")
    giorno = timezone.localdate()
    forzatura = _controlla_stato(bene, giorno, utente, forza)
    if not (collettivo or monouso):
        if consegne_in_corso(bene).filter(soggetto=soggetto).exists():
            raise OperazioneNonValida(f"{soggetto.nome_completo} ha già {bene.nome} in dotazione.")
        if distribuzioni_in_corso(bene).filter(servizio=servizio, soggetto=soggetto).exists():
            raise OperazioneNonValida(f"{soggetto.nome_completo} ha già ricevuto {bene.nome}.")
    liberi = disponibili(bene)
    if liberi < quantita:
        raise OperazioneNonValida(
            f"{bene.nome}: non ci sono pezzi liberi."
            if liberi <= 0
            else f"{bene.nome}: solo {liberi} pezzi liberi."
        )
    adesso = timezone.now()
    if monouso:  # si consuma subito: esce dalla scorta
        bene.quantita -= quantita
        bene.save(update_fields=["quantita"])
    d = DistribuzioneDPI.objects.create(
        bene=bene, servizio=servizio, soggetto=soggetto, quantita=quantita,
        distribuito_il=adesso,
        **({"restituito_il": adesso, "esito": DistribuzioneDPI.Esito.CONSUMATO,
            "riparato_il": adesso} if monouso else {}),
        distribuito_da_soggetto=da_soggetto, motivo_forzatura=forzatura,
        forzata_da=utente if forzatura else None, creato_da=utente, modificato_da=utente,
    )  # fmt: skip
    registra(Azione.CREAZIONE, d, utente=utente, bene=bene.codice, a=soggetto.nome_completo,
             servizio=str(servizio), quantita=quantita,
             **({"da": da_soggetto.nome_completo} if da_soggetto else {}),
             **({"forzatura": forzatura} if forzatura else {}))  # fmt: skip
    avvisi = [] if collettivo else [_avviso_qualifica(bene, soggetto, giorno)]
    if sotto_scorta(bene):
        avvisi.append(f"{bene.nome}: restano {disponibili(bene)} pezzi, sotto la scorta minima.")
    return d, " ".join(a for a in avvisi if a) or None


def distribuisci_a_tutti(servizio, *, utente=None, da_soggetto=None):
    """Distribuisce i dispositivi richiesti: gli individuali a ogni partecipante che non li ha
    ancora (né in dotazione personale), i collettivi al responsabile fino alla quantità richiesta.
    Mai forzature. Restituisce (quante distribuzioni, messaggi sui saltati)."""
    from apps.volontariato.models import Partecipazione

    fatte, messaggi = 0, []
    persone = [p.soggetto for p in servizio.partecipazioni.exclude(
        stato__in=[Partecipazione.Stato.RITIRATO, Partecipazione.Stato.ASSENTE]
    ).select_related("soggetto")]  # fmt: skip
    for bene in richiesti_dal_servizio(servizio):
        if bene.monouso:
            gia = set(
                servizio.distribuzioni_dpi.filter(bene=bene).values_list("soggetto_id", flat=True)
            )
            richieste = [(p, bene.richiesti) for p in persone if p.pk not in gia]
        elif bene.collettivo:
            gia = distribuzioni_in_corso(bene).filter(servizio=servizio).aggregate(
                n=Sum("quantita"))["n"] or 0  # fmt: skip
            mancano = bene.richiesti - gia
            if mancano <= 0:
                continue
            if not servizio.responsabile_id:
                messaggi.append(f"{bene.nome}: indica il responsabile del servizio o affidalo "
                                "a mano a un partecipante.")  # fmt: skip
                continue
            mancano = min(mancano, max(disponibili(bene), 0)) or mancano
            richieste = [(servizio.responsabile, mancano)]
        else:
            richieste = [(p, 1) for p in persone
                         if not consegne_in_corso(bene).filter(soggetto=p).exists()
                         and not distribuzioni_in_corso(bene).filter(
                             servizio=servizio, soggetto=p).exists()]  # fmt: skip
        for soggetto, quantita in richieste:
            try:
                _, avviso = distribuisci(servizio, bene, soggetto, quantita=quantita,
                                         utente=utente, da_soggetto=da_soggetto)  # fmt: skip
            except OperazioneNonValida as e:
                messaggi.append(" ".join(e.messages))
                continue
            fatte += 1
            if bene.collettivo and quantita < bene.richiesti:
                messaggi.append(f"{bene.nome}: affidati {quantita} pezzi su {bene.richiesti} "
                                "richiesti (gli altri non sono liberi).")  # fmt: skip
            if avviso:
                messaggi.append(avviso)
    return fatte, list(dict.fromkeys(messaggi))


@transaction.atomic
def ritira(distribuzione, esito, *, quantita=None, note="", utente=None, da_soggetto=None):
    """Registra la restituzione a fine servizio con la dichiarazione: efficiente, danneggiato
    (il dispositivo resta bloccato finché una verifica non lo rimette idoneo) o smarrito (i pezzi
    escono dalla quantità; se erano tutti, resta bloccato finché la segreteria non decide).
    Per i collettivi `quantita` indica quanti pezzi hanno quell'esito: gli altri restano da
    ritirare (es. 9 efficienti, poi 1 smarrito)."""
    d = DistribuzioneDPI.objects.select_for_update().get(pk=distribuzione.pk)
    if not d.in_corso:
        raise OperazioneNonValida(f"{d.bene.nome} di {d.soggetto.nome_completo}: già ritirato.")
    if esito not in DistribuzioneDPI.Esito.values:
        raise OperazioneNonValida("Esito non valido.")
    quantita = d.quantita if quantita in (None, "") else int(quantita)
    if not 1 <= quantita <= d.quantita:
        raise OperazioneNonValida(f"{d.bene.nome}: quantità da 1 a {d.quantita}.")
    note = (note or "").strip()[:255]
    if esito != DistribuzioneDPI.Esito.EFFICIENTE and not note:
        raise OperazioneNonValida(
            f"{d.bene.nome} di {d.soggetto.nome_completo}: descrivi il danno o lo smarrimento."
        )
    if quantita < d.quantita:  # il resto resta da ritirare in una riga a parte
        resto = DistribuzioneDPI.objects.get(pk=d.pk)
        resto.pk = None
        resto.quantita = d.quantita - quantita
        resto.save()
        d.quantita = quantita
    d.restituito_il, d.esito, d.note_esito = timezone.now(), esito, note
    d.ritirato_da_soggetto, d.modificato_da = da_soggetto, utente
    dettagli = {}
    if esito == DistribuzioneDPI.Esito.SMARRITO:
        bene = Bene.objects.select_for_update().get(pk=d.bene_id)
        if bene.quantita > quantita:
            bene.quantita -= quantita
            bene.save(update_fields=["quantita"])
            d.riparato_il = d.restituito_il  # nulla da riparare: i pezzi non ci sono più
            dettagli["quantita"] = bene.quantita
    d.save()
    registra(Azione.MODIFICA, d, utente=utente, esito=d.get_esito_display(), note=note,
             pezzi=quantita, **({"da": da_soggetto.nome_completo} if da_soggetto else {}),
             **dettagli)  # fmt: skip
    if esito == DistribuzioneDPI.Esito.SMARRITO and dettagli:
        registra(Azione.MODIFICA, d.bene, utente=utente, quantita=dettagli["quantita"],
                 motivo=f"{quantita} pezzi smarriti nel servizio {d.servizio}")  # fmt: skip
    return d


def riepilogo_servizio(servizio):
    """Righe (individuali e collettivi a parte) e conteggi in pezzi per scheda e resoconto."""
    righe = list(distribuzioni(servizio).select_related("bene__dpi"))
    conta = {"distribuiti": 0, "in_corso": 0, "efficiente": 0, "danneggiato": 0,
             "smarrito": 0, "consumato": 0, "forzati": 0}  # fmt: skip
    for d in righe:
        d.collettivo, d.monouso = e_collettivo(d.bene), e_monouso(d.bene)
        conta["distribuiti"] += d.quantita
        conta["in_corso" if d.in_corso else d.esito] += d.quantita
        conta["forzati"] += bool(d.motivo_forzatura)
    return righe, conta


# --- consultazione -------------------------------------------------------------------------------


def situazione(oggi=None, *, solo_problemi=False):
    """I DPI nel patrimonio con stato, motivo, prossima verifica, pezzi consegnati e liberi."""
    oggi = oggi or date.today()
    righe = []
    beni = (Bene.objects.filter(categoria__dpi=True).exclude(stato=Bene.Stato.USCITO)
            .select_related("categoria", "dpi"))  # fmt: skip
    for b in beni:
        b.stato_dpi, b.motivo_dpi, b.prossima_verifica = stato_di(b, oggi)
        b.etichetta_dpi = ETICHETTE[b.stato_dpi]
        b.consegnati = consegne_in_corso(b).count()
        b.distribuiti = in_uso_nei_servizi(b)
        b.liberi = b.quantita - b.consegnati - b.distribuiti
        b.sotto_scorta = sotto_scorta(b, b.liberi)
        if not solo_problemi or b.stato_dpi != Stato.IDONEO or b.sotto_scorta:
            righe.append(b)
    ordine = [Stato.FUORI_USO, Stato.DA_RIPARARE, Stato.SCADUTO, Stato.DA_VERIFICARE,
              Stato.IN_SCADENZA, Stato.IDONEO]  # fmt: skip
    righe.sort(key=lambda b: (ordine.index(b.stato_dpi), b.numero))
    return righe


def consegnati_a(soggetto):
    """DPI in mano alla persona (consegne in corso)."""
    return list(soggetto.dpi_ricevuti.filter(restituito_il__isnull=True)
                .select_related("bene", "bene__dpi"))  # fmt: skip


def scadenze_calendario(dal, al):
    """(bene, giorno, cosa) per le scadenze e le verifiche dei DPI nel periodo."""
    for b in situazione():
        s = scheda(b)
        if s.scadenza and dal <= s.scadenza <= al:
            yield b, s.scadenza, "scadenza"
        if b.prossima_verifica and dal <= b.prossima_verifica <= al:
            yield b, b.prossima_verifica, "verifica"
