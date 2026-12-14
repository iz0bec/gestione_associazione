# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Operazioni sulle scorte: carichi e scarichi (lotti: prima ciò che scade prima),
# *              trasferimenti fra luoghi e cessioni fra sezioni, costo medio ponderato, acquisti
# *              con la proposta di prima nota, conte con rettifiche, annullamenti, delegato al
# *              magazzino (in mancanza il tesoriere), situazione e avvisi. Le giacenze si
# *              calcolano dai movimenti, mai scritte a mano.
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

import logging
from collections import defaultdict
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Case, DecimalField, F, Q, Sum, When

from apps.core.audit import Azione, campi_modificati, registra

from .models import Acquisto, Articolo, Conta, Delegato, Lotto, Luogo, Movimento

log = logging.getLogger(__name__)

PREAVVISO_SCADENZA = 60  # giorni: un lotto che scade entro questo termine è «in scadenza»
C = Movimento.Causale
SCARICHI_LIBERI = [C.CONSUMO, C.SERVIZIO, C.EVENTO, C.PERSONA, C.SCADUTO, C.DANNEGGIATO,
                   C.SMARRITO]  # fmt: skip
CARICHI_LIBERI = [C.INIZIALE, C.DONAZIONE]


class OperazioneNonValida(ValidationError):
    pass


def _testo(numero):
    """Quantità per le righe della conta (JSON): senza zeri inutili, es. «2.5», «10»."""
    testo = f"{Decimal(numero).normalize():f}"
    return "0" if testo in ("-0", "0") else testo


def _q(valore):
    return (valore or Decimal("0")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


# --- giacenze ------------------------------------------------------------------------------------


def _con_segno():
    return Sum(Case(When(causale__in=Movimento.CARICHI, then=F("quantita")),
                    default=-F("quantita"),
                    output_field=DecimalField(max_digits=15, decimal_places=3)))  # fmt: skip


def validi():
    return Movimento.objects.filter(annullato=False)


def giacenza(articolo, luogo=None, lotto=None):
    qs = validi().filter(articolo=articolo)
    if luogo is not None:
        qs = qs.filter(luogo=luogo)
    if lotto is not None:
        qs = qs.filter(lotto=lotto)
    return qs.aggregate(q=_con_segno())["q"] or 0


def giacenze_articolo(articolo):
    """Righe (luogo, lotto, quantità) con quantità diversa da zero."""
    righe = (
        validi().filter(articolo=articolo)
        .values("luogo", "lotto").annotate(q=_con_segno()).exclude(q=0)
    )  # fmt: skip
    luoghi = Luogo.objects.in_bulk({r["luogo"] for r in righe})
    lotti = Lotto.objects.in_bulk({r["lotto"] for r in righe if r["lotto"]})
    elenco = [{"luogo": luoghi[r["luogo"]], "lotto": lotti.get(r["lotto"]), "quantita": r["q"]}
              for r in righe]  # fmt: skip
    return sorted(elenco, key=lambda r: (r["luogo"].nome, _ordine_lotto(r["lotto"])))


def _ordine_lotto(lotto):
    if lotto is None:
        return (date.max, "")
    return (lotto.scadenza or date.max, lotto.codice)


def totali(articoli):
    """{pk articolo: giacenza totale} per un insieme di articoli."""
    righe = (validi().filter(articolo__in=articoli).values("articolo")
             .annotate(q=_con_segno()))  # fmt: skip
    return {r["articolo"]: r["q"] or 0 for r in righe}


def ripartisci(articolo, luogo, quantita, lotto=None):
    """[(lotto, quantità)] da scaricare: il lotto indicato o, per gli articoli con i lotti, prima
    quelli che scadono prima. Errore se nel luogo non ce n'è abbastanza."""
    if lotto is not None or not articolo.lotti:
        disponibili = giacenza(articolo, luogo, lotto)
        if disponibili < quantita:
            raise OperazioneNonValida(
                f"In {luogo} ci sono solo {disponibili} {articolo.unita} di {articolo}"
                + (f" del lotto {lotto.codice}" if lotto else "")
                + "."
            )
        return [(lotto, quantita)]
    per_lotto = (validi().filter(articolo=articolo, luogo=luogo).values("lotto")
                 .annotate(q=_con_segno()).filter(q__gt=0))  # fmt: skip
    lotti = Lotto.objects.in_bulk({r["lotto"] for r in per_lotto if r["lotto"]})
    disponibili = sorted(((lotti.get(r["lotto"]), r["q"]) for r in per_lotto),
                         key=lambda x: _ordine_lotto(x[0]))  # fmt: skip
    totale = sum(q for _, q in disponibili)
    if totale < quantita:
        raise OperazioneNonValida(
            f"In {luogo} ci sono solo {totale} {articolo.unita} di {articolo}."
        )
    parti, resto = [], quantita
    for lt, q in disponibili:
        presi = min(q, resto)
        parti.append((lt, presi))
        resto -= presi
        if not resto:
            break
    return parti


# --- costo medio ---------------------------------------------------------------------------------


def ricalcola_costo(articolo):
    """Costo medio ponderato mobile: ogni carico con un prezzo o un valore lo aggiorna; i carichi
    senza valore entrano al costo medio del momento; trasferimenti e scarichi non lo cambiano."""
    quantita, costo = 0, None
    for m in validi().filter(articolo=articolo).order_by("data", "pk"):
        if m.causale in (C.ARRIVO, C.PARTENZA):
            continue
        if m.carico:
            if m.costo_unitario is not None:
                if costo is None or quantita <= 0:
                    costo = m.costo_unitario
                else:
                    costo = (costo * quantita + m.costo_unitario * m.quantita) / (
                        quantita + m.quantita
                    )
            quantita += m.quantita
        else:
            quantita -= m.quantita
    articolo.costo_medio = costo.quantize(Decimal("0.0001")) if costo is not None else None
    Articolo.objects.filter(pk=articolo.pk).update(costo_medio=articolo.costo_medio)
    return articolo.costo_medio


# --- controlli comuni ----------------------------------------------------------------------------


def _controlla(articolo, luogo, quantita, data):
    if not articolo.attivo:
        raise OperazioneNonValida(f"L'articolo «{articolo}» non è più in uso.")
    if not luogo.attivo:
        raise OperazioneNonValida(f"Il luogo «{luogo}» non è più in uso.")
    if articolo.sezione_id != luogo.sezione_id:
        raise OperazioneNonValida("Il luogo appartiene a un'altra sezione.")
    if not quantita or quantita <= 0:
        raise OperazioneNonValida("Indicare una quantità maggiore di zero.")
    if data > date.today():
        raise OperazioneNonValida("La data non può essere futura.")


def _lotto(articolo, codice, scadenza):
    codice = (codice or "").strip()
    if not articolo.lotti:
        return None
    if not codice:
        raise OperazioneNonValida(f"«{articolo}» segue i lotti: indicare il lotto.")
    lotto, creato = Lotto.objects.get_or_create(articolo=articolo, codice=codice,
                                                defaults={"scadenza": scadenza})  # fmt: skip
    if not creato and scadenza and lotto.scadenza != scadenza:
        raise OperazioneNonValida(
            f"Il lotto {codice} è già registrato con scadenza {lotto.scadenza:%d/%m/%Y}."
            if lotto.scadenza
            else f"Il lotto {codice} è già registrato senza scadenza."
        )
    return lotto


def _salva(utente, **campi):
    m = Movimento(**campi, creato_da=utente, modificato_da=utente)
    m.full_clean(exclude=["collegato", "lotto", "acquisto", "conta"])
    m.save()
    return m


# --- carichi e scarichi --------------------------------------------------------------------------


@transaction.atomic
def carica(articolo, luogo, quantita, *, causale, data, utente, lotto="", scadenza=None,
           costo_unitario=None, soggetto=None, controparte_testo="", motivo="", acquisto=None,
           sezione_controparte=None, conta=None, audit=True):  # fmt: skip
    """Carico di un articolo in un luogo (lotto e scadenza per gli articoli con i lotti)."""
    if causale not in Movimento.CARICHI:
        raise OperazioneNonValida("Causale di carico non valida.")
    articolo = Articolo.objects.select_for_update().get(pk=articolo.pk)
    _controlla(articolo, luogo, quantita, data)
    if costo_unitario is not None and costo_unitario < 0:
        raise OperazioneNonValida("Il costo non può essere negativo.")
    lotto_ogg = lotto if isinstance(lotto, Lotto) else _lotto(articolo, lotto, scadenza)
    m = _salva(utente, articolo=articolo, luogo=luogo, lotto=lotto_ogg, data=data,
               causale=causale, quantita=quantita, costo_unitario=costo_unitario,
               soggetto=soggetto, controparte_testo=controparte_testo[:200], motivo=motivo[:255],
               acquisto=acquisto, sezione_controparte=sezione_controparte,
               conta=conta)  # fmt: skip
    ricalcola_costo(articolo)
    if audit:
        registra(Azione.CREAZIONE, m, utente=utente, causale=causale, quantita=str(quantita))
    return m


@transaction.atomic
def scarica(articolo, luogo, quantita, *, causale, data, utente, lotto=None, soggetto=None,
            controparte_testo="", motivo="", servizio=None, evento=None, progetto=None,
            sezione_controparte=None, conta=None, audit=True):  # fmt: skip
    """Scarico (uno per lotto toccato). Lo scarico a una persona vuole la persona e il motivo."""
    if causale in Movimento.CARICHI:
        raise OperazioneNonValida("Causale di scarico non valida.")
    if causale == C.PERSONA and (soggetto is None or not (motivo or "").strip()):
        raise OperazioneNonValida("Per il materiale dato a una persona servono la persona e il "
                                  "motivo.")  # fmt: skip
    if causale == C.SERVIZIO and servizio is None:
        raise OperazioneNonValida("Indicare il servizio.")
    if causale == C.EVENTO and evento is None:
        raise OperazioneNonValida("Indicare l'evento.")
    articolo = Articolo.objects.select_for_update().get(pk=articolo.pk)
    _controlla(articolo, luogo, quantita, data)
    movimenti = []
    for lt, q in ripartisci(articolo, luogo, quantita, lotto):
        movimenti.append(_salva(
            utente, articolo=articolo, luogo=luogo, lotto=lt, data=data, causale=causale,
            quantita=q, costo_unitario=articolo.costo_medio, soggetto=soggetto,
            controparte_testo=controparte_testo[:200], motivo=motivo[:255], servizio=servizio,
            evento=evento, progetto=progetto, sezione_controparte=sezione_controparte,
            conta=conta,
        ))  # fmt: skip
    if audit:
        registra(Azione.MODIFICA, articolo, utente=utente, descrizione="Scarico",
                 causale=causale, quantita=str(quantita), luogo=str(luogo))  # fmt: skip
    return movimenti


@transaction.atomic
def trasferisci(articolo, da, a, quantita, *, data, utente, lotto=None, motivo=""):
    """Da un luogo all'altro della stessa sezione: partenza e arrivo collegati."""
    if da == a:
        raise OperazioneNonValida("Scegliere un luogo diverso da quello di partenza.")
    if a.sezione_id != articolo.sezione_id:
        raise OperazioneNonValida("Il luogo di arrivo appartiene a un'altra sezione: usare la "
                                  "cessione.")  # fmt: skip
    partenze = scarica(articolo, da, quantita, causale=C.PARTENZA, data=data, utente=utente,
                       lotto=lotto, motivo=motivo, controparte_testo=str(a),
                       audit=False)  # fmt: skip
    for p in partenze:
        arrivo = carica(articolo, a, p.quantita, causale=C.ARRIVO, data=data, utente=utente,
                        lotto=p.lotto, motivo=motivo, controparte_testo=str(da),
                        costo_unitario=p.costo_unitario, audit=False)  # fmt: skip
        p.collegato = arrivo
        p.save(update_fields=["collegato"])
    registra(Azione.MODIFICA, articolo, utente=utente, descrizione="Trasferimento",
             quantita=str(quantita), da=str(da), a=str(a))  # fmt: skip
    return partenze


@transaction.atomic
def cedi(articolo, da, quantita, *, luogo_arrivo, data, utente, lotto=None, motivo=""):
    """Cessione a un'altra sezione: scarico «ceduto a» qui e carico «ricevuto da» là, nello
    stesso passaggio, sull'articolo omonimo dell'altra sezione (creato se manca)."""
    altra = luogo_arrivo.sezione
    if luogo_arrivo.sezione_id == articolo.sezione_id:
        raise OperazioneNonValida("Il luogo di arrivo è della stessa sezione: usare il "
                                  "trasferimento.")  # fmt: skip
    partenze = scarica(articolo, da, quantita, causale=C.CEDUTO, data=data, utente=utente,
                       lotto=lotto, motivo=motivo, sezione_controparte=altra,
                       controparte_testo=str(altra or "Ente"), audit=False)  # fmt: skip
    gemello, _ = Articolo.objects.get_or_create(
        sezione=altra, nome=articolo.nome,
        defaults={"categoria": articolo.categoria, "unita": articolo.unita,
                  "lotti": articolo.lotti, "codice": articolo.codice,
                  "creato_da": utente, "modificato_da": utente},
    )  # fmt: skip
    if gemello.unita != articolo.unita:
        raise OperazioneNonValida(f"Nell'altra sezione «{gemello}» si conta in {gemello.unita}.")
    for p in partenze:
        lt = None
        if gemello.lotti:
            codice = p.lotto.codice if p.lotto else "senza lotto"
            lt, _ = Lotto.objects.get_or_create(articolo=gemello, codice=codice, defaults={
                "scadenza": p.lotto.scadenza if p.lotto else None})  # fmt: skip
        arrivo = carica(gemello, luogo_arrivo, p.quantita, causale=C.RICEVUTO, data=data,
                        utente=utente, lotto=lt, motivo=motivo,
                        costo_unitario=p.costo_unitario,
                        sezione_controparte=articolo.sezione,
                        controparte_testo=str(articolo.sezione or "Ente"), audit=False)  # fmt: skip
        p.collegato = arrivo
        p.save(update_fields=["collegato"])
    registra(Azione.MODIFICA, articolo, utente=utente, descrizione="Cessione a un'altra sezione",
             quantita=str(quantita), a=str(altra or "Ente"))  # fmt: skip
    return partenze


@transaction.atomic
def annulla(movimento, motivo, utente):
    """Annulla un movimento (e quello collegato): mai se la giacenza diventerebbe negativa."""
    if not (motivo or "").strip():
        raise OperazioneNonValida("Indicare il motivo dell'annullamento.")
    m = Movimento.objects.select_for_update().get(pk=movimento.pk)
    if m.annullato:
        raise OperazioneNonValida("Il movimento è già annullato.")
    if m.acquisto_id and m.acquisto.stato == Acquisto.Stato.REGISTRATO:
        raise OperazioneNonValida("L'acquisto è già in prima nota: annullare prima il movimento "
                                  "di tesoreria.")  # fmt: skip
    coppia = [m]
    if m.collegato_id:
        coppia.append(m.collegato)
    else:
        coppia += list(Movimento.objects.filter(collegato=m))
    for x in coppia:
        if x.carico and giacenza(x.articolo, x.luogo, x.lotto) < x.quantita:
            raise OperazioneNonValida(
                f"Non si può annullare: il materiale di «{x.articolo}» in {x.luogo} è già stato "
                "scaricato."
            )
    for x in coppia:
        x.annullato, x.motivo_annullamento = True, motivo.strip()[:255]
        x.modificato_da = utente
        x.save(update_fields=["annullato", "motivo_annullamento", "modificato_da", "modificato_il"])
        ricalcola_costo(x.articolo)
    if m.acquisto_id:
        _aggiorna_importo(m.acquisto)
    registra(Azione.ANNULLAMENTO, m, utente=utente, motivo=motivo.strip())
    return m


# --- acquisti e prima nota -----------------------------------------------------------------------


def _aggiorna_importo(acquisto):
    totale = sum((r.valore or 0) for r in acquisto.righe.filter(annullato=False))
    Acquisto.objects.filter(pk=acquisto.pk).update(importo=_q(totale))


@transaction.atomic
def registra_acquisto(testata, righe, utente):
    """testata: dict (sezione, data, fornitore, fornitore_testo, documento, note); righe:
    [{articolo, luogo, quantita, costo_unitario, lotto, scadenza}]. Carichi + proposta di prima
    nota «da registrare» per la tesoreria."""
    if not righe:
        raise OperazioneNonValida("Indicare almeno un articolo.")
    acquisto = Acquisto.objects.create(**testata, creato_da=utente, modificato_da=utente)
    for r in righe:
        if r["articolo"].sezione_id != acquisto.sezione_id:
            raise OperazioneNonValida(f"«{r['articolo']}» è di un'altra sezione.")
        if r.get("costo_unitario") is None:
            raise OperazioneNonValida(f"Indicare il prezzo di «{r['articolo']}».")
        carica(r["articolo"], r["luogo"], r["quantita"], causale=C.ACQUISTO,
               data=acquisto.data, utente=utente, lotto=r.get("lotto", ""),
               scadenza=r.get("scadenza"), costo_unitario=r["costo_unitario"],
               soggetto=acquisto.fornitore, controparte_testo=acquisto.fornitore_testo,
               motivo=acquisto.documento, acquisto=acquisto, audit=False)  # fmt: skip
    _aggiorna_importo(acquisto)
    acquisto.refresh_from_db()
    registra(Azione.CREAZIONE, acquisto, utente=utente, importo=str(acquisto.importo),
             righe=len(righe))  # fmt: skip
    return acquisto


def _controlla_tesoreria(utente):
    if not utente.has_perm("tesoreria.add_movimento"):
        raise OperazioneNonValida("Solo la tesoreria registra i movimenti di prima nota.")


@transaction.atomic
def registra_in_prima_nota(acquisto, *, data, conto, voce, utente, descrizione=""):
    """La tesoreria registra l'uscita proposta dall'acquisto (importo = totale delle righe)."""
    from apps.tesoreria import servizi as tesoreria
    from apps.tesoreria.models import Movimento as MovimentoTesoreria

    _controlla_tesoreria(utente)
    acquisto = Acquisto.objects.select_for_update().get(pk=acquisto.pk)
    if acquisto.stato == Acquisto.Stato.REGISTRATO:
        raise OperazioneNonValida("L'acquisto è già in prima nota.")
    if acquisto.importo <= 0:
        raise OperazioneNonValida("L'acquisto non ha un importo da registrare.")
    try:
        movimento = tesoreria.registra_movimento({
            "data": data, "tipo": MovimentoTesoreria.Tipo.USCITA, "conto": conto,
            "importo": acquisto.importo, "voce": voce,
            "descrizione": (descrizione
                            or f"Acquisto di materiale: {acquisto.fornitore_testo}")[:255],
            "controparte": acquisto.fornitore, "controparte_testo": acquisto.fornitore_testo,
            "documento": acquisto.documento[:100],
        }, utente)  # fmt: skip
    except ValidationError as e:
        raise OperazioneNonValida(e.messages) from e
    acquisto.movimento, acquisto.stato = movimento, Acquisto.Stato.REGISTRATO
    acquisto.modificato_da = utente
    acquisto.save(update_fields=["movimento", "stato", "modificato_da", "modificato_il"])
    registra(Azione.MODIFICA, acquisto, utente=utente, descrizione="Registrato in prima nota",
             movimento=movimento.codice)  # fmt: skip
    return movimento


@transaction.atomic
def aggancia_movimento(acquisto, movimento, utente):
    """L'acquisto è già stato pagato e registrato (es. una fattura con più articoli)."""
    _controlla_tesoreria(utente)
    acquisto = Acquisto.objects.select_for_update().get(pk=acquisto.pk)
    if acquisto.stato == Acquisto.Stato.REGISTRATO:
        raise OperazioneNonValida("L'acquisto è già in prima nota.")
    if movimento.annullato or movimento.tipo != movimento.Tipo.USCITA:
        raise OperazioneNonValida("Scegliere un'uscita valida della prima nota.")
    acquisto.movimento, acquisto.stato = movimento, Acquisto.Stato.REGISTRATO
    acquisto.modificato_da = utente
    acquisto.save(update_fields=["movimento", "stato", "modificato_da", "modificato_il"])
    registra(Azione.MODIFICA, acquisto, utente=utente, descrizione="Agganciato alla prima nota",
             movimento=movimento.codice)  # fmt: skip
    return acquisto


# --- conte ---------------------------------------------------------------------------------------


def righe_da_contare(luogo):
    """Articoli (e lotti) del luogo con la giacenza attesa, più gli articoli attivi della sezione
    senza giacenza (per registrare ciò che si trova)."""
    righe = (validi().filter(luogo=luogo).values("articolo", "lotto")
             .annotate(q=_con_segno()))  # fmt: skip
    articoli = Articolo.objects.in_bulk({r["articolo"] for r in righe})
    lotti = Lotto.objects.in_bulk({r["lotto"] for r in righe if r["lotto"]})
    elenco = [{"articolo": articoli[r["articolo"]], "lotto": lotti.get(r["lotto"]),
               "attesa": r["q"] or 0} for r in righe if r["q"]]  # fmt: skip
    presenti = {r["articolo"].pk for r in elenco}
    for a in Articolo.objects.filter(sezione=luogo.sezione, attivo=True, lotti=False).exclude(
        pk__in=presenti
    ):
        elenco.append({"articolo": a, "lotto": None, "attesa": 0})
    return sorted(elenco, key=lambda r: (r["articolo"].nome, _ordine_lotto(r["lotto"])))


@transaction.atomic
def registra_conta(luogo, *, data, eseguita_da, conteggi, utente, note=""):
    """conteggi: {(pk articolo, pk lotto o None): quantità contata}. Le differenze diventano
    rettifiche (valorizzate al costo medio) legate alla conta, che resta come fotografia."""
    if not (eseguita_da or "").strip():
        raise OperazioneNonValida("Indicare chi ha contato.")
    conta = Conta.objects.create(sezione=luogo.sezione, luogo=luogo, data=data,
                                 eseguita_da=eseguita_da.strip()[:200], note=note,
                                 creato_da=utente, modificato_da=utente)  # fmt: skip
    righe = []
    for r in righe_da_contare(luogo):
        chiave = (r["articolo"].pk, r["lotto"].pk if r["lotto"] else None)
        if chiave not in conteggi:
            continue
        contata, attesa, a = conteggi[chiave], r["attesa"], r["articolo"]
        if contata is None or contata < 0:
            raise OperazioneNonValida(f"Quantità contata non valida per «{a}».")
        diff = contata - attesa
        if diff > 0:
            carica(a, luogo, diff, causale=C.RETTIFICA_PIU, data=data, utente=utente,
                   lotto=r["lotto"] or "", costo_unitario=None, conta=conta,
                   motivo="Conta", audit=False)  # fmt: skip
        elif diff < 0:
            scarica(a, luogo, -diff, causale=C.RETTIFICA_MENO, data=data, utente=utente,
                    lotto=r["lotto"], conta=conta, motivo="Conta", audit=False)  # fmt: skip
        a.refresh_from_db()
        righe.append({"articolo": a.nome, "unita": a.unita,
                      "lotto": str(r["lotto"]) if r["lotto"] else "", "attesa": _testo(attesa),
                      "contata": _testo(contata), "differenza": _testo(diff) if diff else "",
                      "valore_differenza": str(_q((a.costo_medio or 0) * diff))
                      if a.costo_medio is not None and diff else ""})  # fmt: skip
    if not righe:
        raise OperazioneNonValida("Nessuna quantità contata.")
    conta.righe = righe
    conta.save(update_fields=["righe"])
    registra(Azione.CREAZIONE, conta, utente=utente, differenze=len(conta.differenze))
    return conta


# --- articoli, luoghi, delegato ------------------------------------------------------------------


@transaction.atomic
def salva(form, utente):
    """Articolo o luogo, nuovo o modificato."""
    nuovo = form.instance.pk is None
    dettagli = {} if nuovo else campi_modificati(form)
    oggetto = form.save(commit=False)
    if nuovo:
        oggetto.creato_da = utente
    oggetto.modificato_da = utente
    if isinstance(oggetto, Articolo) and not nuovo and not oggetto.lotti and \
            Movimento.objects.filter(articolo=oggetto, lotto__isnull=False).exists():  # fmt: skip
        raise OperazioneNonValida("L'articolo ha già lotti registrati: non si può togliere.")
    oggetto.save()
    if nuovo or dettagli.get("campi"):
        registra(Azione.CREAZIONE if nuovo else Azione.MODIFICA, oggetto, utente=utente,
                 **dettagli)  # fmt: skip
    return oggetto


def delegato_al(giorno=None, sezione=None):
    """Delegato al magazzino in carica alla data, o None."""
    giorno = giorno or date.today()
    d = (Delegato.objects.filter(sezione=sezione, dal__lte=giorno)
         .filter(Q(al__isnull=True) | Q(al__gte=giorno)).select_related("soggetto")
         .order_by("-dal", "-pk").first())  # fmt: skip
    return d.soggetto if d else None


def responsabile(giorno=None, sezione=None):
    """(persona, qualifica): il delegato o, in mancanza, il tesoriere; (None, "") se nessuno."""
    from apps.organi.firme import in_carica_al

    persona = delegato_al(giorno, sezione)
    if persona:
        return persona, "Delegato al magazzino"
    persona = in_carica_al("tesoriere", giorno, sezione)
    return (persona, "Tesoriere") if persona else (None, "")


@transaction.atomic
def nomina_delegato(*, sezione, soggetto, dal, utente, note=""):
    """Nuovo delegato: l'incarico precedente termina il giorno prima."""
    if soggetto.tipo != soggetto.Tipo.PERSONA:
        raise OperazioneNonValida("Il delegato è una persona.")
    for d in Delegato.objects.filter(sezione=sezione, al__isnull=True):
        if d.dal >= dal:
            raise OperazioneNonValida("C'è già un delegato nominato da quella data.")
        d.al, d.modificato_da = dal - timedelta(days=1), utente
        d.save(update_fields=["al", "modificato_da", "modificato_il"])
    d = Delegato.objects.create(sezione=sezione, soggetto=soggetto, dal=dal, note=note,
                                creato_da=utente, modificato_da=utente)  # fmt: skip
    registra(Azione.CREAZIONE, d, utente=utente)
    return d


@transaction.atomic
def termina_delegato(delegato, al, utente):
    if delegato.al is not None:
        raise OperazioneNonValida("L'incarico è già terminato.")
    if al < delegato.dal:
        raise OperazioneNonValida("La fine non può precedere l'inizio.")
    delegato.al, delegato.modificato_da = al, utente
    delegato.save(update_fields=["al", "modificato_da", "modificato_il"])
    registra(Azione.MODIFICA, delegato, utente=utente, descrizione="Fine dell'incarico")
    return delegato


# --- situazione e avvisi -------------------------------------------------------------------------


def stato_lotto(lotto, oggi=None):
    oggi = oggi or date.today()
    if lotto is None or lotto.scadenza is None:
        return ""
    if lotto.scadenza < oggi:
        return "scaduto"
    if lotto.scadenza <= oggi + timedelta(days=PREAVVISO_SCADENZA):
        return "in_scadenza"
    return ""


def situazione(articoli, oggi=None):
    """Articoli con giacenza, valore, «da riordinare» e lotti scaduti o in scadenza."""
    oggi = oggi or date.today()
    articoli = list(articoli)
    tot = totali(articoli)
    per_lotto = (validi().filter(articolo__in=articoli, lotto__isnull=False)
                 .values("articolo", "lotto").annotate(q=_con_segno()).filter(q__gt=0))  # fmt: skip
    lotti = Lotto.objects.in_bulk({r["lotto"] for r in per_lotto})
    lotti_di = defaultdict(list)
    for r in per_lotto:
        lt = lotti[r["lotto"]]
        lt.giacenza, lt.stato = r["q"], stato_lotto(lt, oggi)
        lotti_di[r["articolo"]].append(lt)
    for a in articoli:
        a.giacenza = tot.get(a.pk, 0)
        a.valore = _q(a.costo_medio * a.giacenza) if a.costo_medio is not None else None
        a.da_riordinare = a.scorta_minima is not None and a.giacenza < a.scorta_minima
        a.lotti_attivi = sorted(lotti_di[a.pk], key=_ordine_lotto)
        a.scaduti = [lt for lt in a.lotti_attivi if lt.stato == "scaduto"]
        a.in_scadenza = [lt for lt in a.lotti_attivi if lt.stato == "in_scadenza"]
        a.problemi = a.da_riordinare or bool(a.scaduti or a.in_scadenza)
    return articoli


def fotografia():
    """Giacenze per articolo e luogo (per il passaggio di consegne): righe JSON."""
    articoli = situazione(Articolo.objects.select_related("sezione").order_by("sezione__nome",
                                                                               "nome"))  # fmt: skip
    righe = []
    for a in articoli:
        if not a.giacenza:
            continue
        per_luogo = defaultdict(Decimal)
        for g in giacenze_articolo(a):
            per_luogo[g["luogo"].nome] += g["quantita"]
        righe.append({
            "sezione": str(a.sezione or ""), "articolo": a.nome, "unita": a.get_unita_display(),
            "giacenza": _testo(a.giacenza),
            "luoghi": ", ".join(f"{n} {_testo(q)}" for n, q in sorted(per_luogo.items())),
            "valore": str(a.valore) if a.valore is not None else "",
            "da_riordinare": a.da_riordinare,
            "scaduti": ", ".join(str(lt) for lt in a.scaduti),
        })  # fmt: skip
    return righe


def consumi_di(**filtro):
    """Materiale scaricato (al netto degli annullamenti) per un evento o un progetto, per
    articolo, con il valore al costo medio del momento: (righe, valore totale o None)."""
    righe = {}
    for m in validi().filter(**filtro).select_related("articolo").order_by("articolo__nome"):
        r = righe.setdefault(m.articolo_id, {"articolo": m.articolo, "quantita": Decimal(0),
                                             "valore": None})  # fmt: skip
        r["quantita"] -= m.segno * m.quantita
        if m.costo_unitario is not None:
            r["valore"] = (r["valore"] or Decimal(0)) - m.segno * m.quantita * m.costo_unitario
    elenco = [r for r in righe.values() if r["quantita"]]
    for r in elenco:
        r["valore"] = _q(r["valore"]) if r["valore"] is not None else None
    valori = [r["valore"] for r in elenco if r["valore"] is not None]
    return elenco, (_q(sum(valori)) if valori else None)


def contesto_consumi(**filtro):
    """Per le schede di eventi e progetti: {} se il modulo Scorte è spento."""
    from apps.core import moduli

    if "magazzino" in moduli.spenti():
        return {}
    righe, valore = consumi_di(**filtro)
    return {"consumi_scorte": righe, "valore_scorte": valore}


def valore_totale(righe):
    valori = [a.valore for a in righe if a.valore is not None]
    return _q(sum(valori)) if valori else None


def da_avvisare(oggi=None):
    """{sezione: [testi]} delle novità: articoli scesi sotto la scorta minima e lotti scaduti
    o in scadenza non ancora segnalati."""
    oggi = oggi or date.today()
    novita = defaultdict(list)
    articoli = situazione(Articolo.objects.filter(attivo=True).select_related("sezione"), oggi)
    for a in articoli:
        if a.da_riordinare and a.avvisato_scorta_il is None:
            novita[a.sezione].append(
                f"{a.nome}: {a.giacenza} {a.unita}, sotto la scorta minima di {a.scorta_minima}"
            )
            a.da_segnare = True
        for lt in a.scaduti + a.in_scadenza:
            if lt.avvisato_il is None or (lt.stato == "scaduto" and lt.avvisato_il <= lt.scadenza):
                stato = "scaduto" if lt.stato == "scaduto" else "in scadenza"
                novita[a.sezione].append(f"{a.nome}, lotto {lt.codice}: {lt.giacenza} {a.unita} "
                                         f"{stato} il {lt.scadenza:%d/%m/%Y}")  # fmt: skip
                lt.da_segnare = True
    return novita, articoli


def avvisa(oggi=None):
    """Lavoro giornaliero (rieseguibile): un'email al delegato al magazzino (o al tesoriere) di
    ogni sezione con le novità. Restituisce il numero di avvisi preparati."""
    from apps.comunicazioni import servizi as comunicazioni
    from apps.comunicazioni.models import Destinatario, Finalita, Invio

    oggi = oggi or date.today()
    novita, articoli = da_avvisare(oggi)
    inviati = 0
    for sezione, voci in novita.items():
        persona, _ = responsabile(oggi, sezione)
        if persona is None or not persona.email:
            log.info("Scorte di %s: nessun delegato o tesoriere con email", sezione or "ente")
            continue
        invio = comunicazioni.crea_invio(
            None, oggetto="Scorte da controllare",
            corpo="Buongiorno {{ nome }},\n\nnel magazzino ci sono materiali da controllare:\n\n"
            + "\n".join(f"- {v}" for v in voci) + "\n",
            finalita=Finalita.ISTITUZIONALE, soggetti=[persona], origine="scorte",
        )  # fmt: skip
        if invio.destinatari.filter(stato=Destinatario.Stato.IN_ATTESA).exists():
            comunicazioni.conferma(invio, None)
            inviati += 1
        else:
            invio.stato = Invio.Stato.ANNULLATO
            invio.save(update_fields=["stato"])
    for a in articoli:
        if getattr(a, "da_segnare", False):
            Articolo.objects.filter(pk=a.pk).update(avvisato_scorta_il=oggi)
        elif not a.da_riordinare and a.avvisato_scorta_il:
            Articolo.objects.filter(pk=a.pk).update(avvisato_scorta_il=None)  # si riavviserà
        for lt in a.scaduti + a.in_scadenza:
            if getattr(lt, "da_segnare", False):
                Lotto.objects.filter(pk=lt.pk).update(avvisato_il=oggi)
    return inviati
