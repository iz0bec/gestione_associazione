# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Servizio civile: visibilità (l'OLP vede solo i suoi operatori, i dati riservati
# *              solo chi gestisce il servizio), foglio presenze mensile, import dal terminale
# *              delle Presenze, riepiloghi e controlli (ore al giorno, ore settimanali o monte ore,
# *              permessi, malattia, assenze, recuperi). I limiti sono quelli scritti nel progetto.
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

import calendar
from datetime import date, timedelta
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Count, Q

from apps.core import moduli
from apps.core.audit import Azione, campi_modificati, registra

from .models import Giornata, Operatore, Progetto

ZERO = Decimal("0")
ORE_MINIME_GIORNO = Decimal("4")
NOMI_MESI = ["", "gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto",
             "settembre", "ottobre", "novembre", "dicembre"]  # fmt: skip


class OperazioneNonValida(ValidationError):
    """Operazione rifiutata (messaggio per l'utente)."""


def attivo():
    return moduli.attivo("serviziocivile")


def gestisce(utente):
    return utente.has_perm("serviziocivile.gestisci_scu")


def progetti_di(utente):
    q = Progetto.objects.select_related("olp")
    return q if gestisce(utente) else q.filter(olp=utente)


def operatori_di(utente):
    q = Operatore.objects.select_related("soggetto", "progetto")
    return q if gestisce(utente) else q.filter(progetto__olp=utente)


def _salva(form, utente):
    nuovo = form.instance.pk is None
    dettagli = {} if nuovo else campi_modificati(form)
    obj = form.save(commit=False)
    if nuovo:
        obj.creato_da = utente
    obj.modificato_da = utente
    obj.save()
    if hasattr(form, "save_m2m"):
        form.save_m2m()
    if nuovo:
        registra(Azione.CREAZIONE, obj, utente=utente)
    elif dettagli.get("campi"):
        registra(Azione.MODIFICA, obj, utente=utente, **dettagli)
    return obj


@transaction.atomic
def salva_progetto(form, utente):
    return _salva(form, utente)


@transaction.atomic
def salva_operatore(form, utente):
    op = form.instance
    if op.dal and op.al and op.al < op.dal:
        raise OperazioneNonValida("La fine del servizio precede l'inizio.")
    if op.stato == Operatore.Stato.INTERROTTO and not op.interrotto_il:
        raise OperazioneNonValida("Indicare la data dell'interruzione.")
    return _salva(form, utente)


def fine_effettiva(op):
    return (
        op.interrotto_il if op.stato == Operatore.Stato.INTERROTTO and op.interrotto_il else op.al
    )


def in_servizio(op, giorno):
    return op.dal <= giorno <= fine_effettiva(op)


def giorni_mese(anno, mese):
    return [date(anno, mese, g) for g in range(1, calendar.monthrange(anno, mese)[1] + 1)]


@transaction.atomic
def salva_giornata(op, giorno, utente, *, tipo, ore=ZERO, attivita=""):
    """Crea o aggiorna la giornata; tipo vuoto la cancella. Permessi e malattia non hanno ore."""
    if not in_servizio(op, giorno):
        raise OperazioneNonValida(f"{giorno:%d/%m/%Y}: fuori dal periodo di servizio.")
    if not tipo:
        Giornata.objects.filter(operatore=op, data=giorno).delete()
        return None
    if tipo not in Giornata.Tipo.values:
        raise OperazioneNonValida("Tipo di giornata non valido.")
    ore = Decimal(ore or 0)
    if tipo != Giornata.Tipo.SERVIZIO:
        ore = ZERO
    elif not ZERO < ore <= 12:
        raise OperazioneNonValida(f"{giorno:%d/%m/%Y}: indicare le ore di servizio (fino a 12).")
    g, _ = Giornata.objects.update_or_create(
        operatore=op, data=giorno,
        defaults={"tipo": tipo, "ore": ore, "attivita": attivita.strip()[:255],
                  "registrata_da": utente, "dal_terminale": False},
    )  # fmt: skip
    return g


@transaction.atomic
def importa_presenze(op, anno, mese, utente):
    """Ore delle Presenze (terminale o banco) nelle giornate di servizio ancora vuote del mese."""
    from apps.presenze.models import Presenza

    gia = set(op.giornate.filter(data__year=anno, data__month=mese).values_list("data", flat=True))
    ore = {}
    for p in Presenza.objects.filter(soggetto=op.soggetto, entrata__year=anno, entrata__month=mese
                                     ).exclude(stato=Presenza.Stato.ANNULLATA):  # fmt: skip
        if p.durata and in_servizio(op, p.giorno) and p.giorno not in gia:
            ore[p.giorno] = ore.get(p.giorno, ZERO) + p.durata
    for giorno, totale in ore.items():
        Giornata.objects.create(operatore=op, data=giorno, tipo=Giornata.Tipo.SERVIZIO,
                                ore=min(totale, Decimal("12")), dal_terminale=True,
                                registrata_da=utente)  # fmt: skip
    if ore:
        registra(Azione.MODIFICA, op, utente=utente, importate=len(ore), mese=f"{mese}/{anno}")
    return len(ore)


def ore_giorno_teoriche(progetto):
    return (progetto.ore_settimanali / progetto.giorni_settimana).quantize(Decimal("0.01"))


def conteggi(op, fino_al=None):
    """Totali dall'inizio del servizio (fino a una data): ore, permessi, malattia, assenze."""
    q = op.giornate.all()
    if fino_al:
        q = q.filter(data__lte=fino_al)
    righe = dict(q.values_list("tipo").annotate(n=Count("pk")))
    ore = sum(q.filter(tipo=Giornata.Tipo.SERVIZIO).values_list("ore", flat=True), ZERO)
    p = op.progetto
    return {
        "ore": ore,
        "giorni_servizio": righe.get(Giornata.Tipo.SERVIZIO, 0),
        "permessi": righe.get(Giornata.Tipo.PERMESSO, 0),
        "malattia": righe.get(Giornata.Tipo.MALATTIA, 0),
        "assenze": righe.get(Giornata.Tipo.ASSENZA, 0),
        "permessi_residui": p.giorni_permesso - righe.get(Giornata.Tipo.PERMESSO, 0),
        "malattia_residua": p.giorni_malattia - righe.get(Giornata.Tipo.MALATTIA, 0),
    }


def settimane(op, anno, mese, giornate):
    """Settimane (lunedì–domenica) che toccano il mese: ore svolte e ore dovute.
    Permessi, malattia e chiusure valgono le ore teoriche del giorno (orario / giorni)."""
    p = op.progetto
    teoriche = ore_giorno_teoriche(p)
    primo = date(anno, mese, 1)
    lunedi = primo - timedelta(days=primo.weekday())
    ultimo = date(anno, mese, calendar.monthrange(anno, mese)[1])
    tutte = {
        g.data: g for g in op.giornate.filter(data__gte=lunedi, data__lte=ultimo + timedelta(6))
    }
    tutte.update(giornate)
    risultato = []
    while lunedi <= ultimo:
        giorni = [lunedi + timedelta(i) for i in range(7)]
        attivi = [d for d in giorni if in_servizio(op, d)]
        svolte = sum((tutte[d].ore for d in giorni if d in tutte), ZERO)
        giustificate = sum(
            (
                teoriche
                for d in giorni
                if d in tutte
                and tutte[d].tipo
                in (Giornata.Tipo.PERMESSO, Giornata.Tipo.MALATTIA, Giornata.Tipo.FESTIVO)
            ),
            ZERO,
        )
        intera = len(attivi) == 7
        dovute = p.ore_settimanali if intera else (teoriche * min(len(attivi), p.giorni_settimana))
        risultato.append({"dal": giorni[0], "al": giorni[-1], "svolte": svolte,
                          "giustificate": giustificate, "dovute": dovute,
                          "saldo": svolte + giustificate - dovute if attivi else ZERO,
                          "intera": intera})  # fmt: skip
        lunedi += timedelta(7)
    return risultato


def foglio(op, anno, mese):
    giornate = {g.data: g for g in op.giornate.filter(data__year=anno, data__month=mese)}
    righe = [{"data": d, "giornata": giornate.get(d), "in_servizio": in_servizio(op, d)}
             for d in giorni_mese(anno, mese)]  # fmt: skip
    mese_ore = sum((g.ore for g in giornate.values()), ZERO)
    fine = date(anno, mese, calendar.monthrange(anno, mese)[1])
    return {
        "righe": righe, "giornate": giornate, "ore_mese": mese_ore,
        "settimane": settimane(op, anno, mese, giornate),
        "totali": conteggi(op, fine), "nome_mese": NOMI_MESI[mese],
        "giorni_mese": {t: sum(1 for g in giornate.values() if g.tipo == t)
                        for t in Giornata.Tipo.values},
    }  # fmt: skip


def controlli(op, anno, mese, dati=None):
    """[(grave, testo)] sul mese e sui totali. Avvisi: la decisione resta all'ente e al titolare."""
    dati = dati or foglio(op, anno, mese)
    p, t = op.progetto, dati["totali"]
    avvisi = []
    for g in dati["giornate"].values():
        if g.tipo == Giornata.Tipo.SERVIZIO and g.ore < ORE_MINIME_GIORNO:
            avvisi.append((False, f"{g.data:%d/%m}: {g.ore} ore, il minimo è 4 ore al giorno."))
    giorni_servizio = {}
    for g in dati["giornate"].values():
        if g.tipo == Giornata.Tipo.SERVIZIO:
            lun = g.data - timedelta(days=g.data.weekday())
            giorni_servizio[lun] = giorni_servizio.get(lun, 0) + 1
    for s in dati["settimane"]:
        if giorni_servizio.get(s["dal"], 0) > p.giorni_settimana:
            avvisi.append((False, f"Settimana dal {s['dal']:%d/%m}: più di {p.giorni_settimana} "
                                  "giorni di servizio."))  # fmt: skip
        if (
            p.orario == Progetto.Orario.MONTE_ORE
            and s["intera"]
            and s["svolte"]
            and not (20 <= s["svolte"] + s["giustificate"] <= 36)
        ):
            avvisi.append((False, f"Settimana dal {s['dal']:%d/%m}: con il monte ore servono fra "
                                  "20 e 36 ore."))  # fmt: skip
    saldo = sum((s["saldo"] for s in dati["settimane"]), ZERO)
    if p.orario == Progetto.Orario.SETTIMANALE and saldo:
        segno = "in più" if saldo > 0 else "in meno"
        avvisi.append((False, f"Saldo del mese: {abs(saldo)} ore {segno} rispetto a "
                              f"{p.ore_settimanali} ore a settimana; si recuperano entro il mese "
                              "successivo."))  # fmt: skip
    if t["permessi"] > p.giorni_permesso:
        avvisi.append((True, f"Permessi usati {t['permessi']} su {p.giorni_permesso}."))
    if t["malattia"] > p.giorni_malattia:
        avvisi.append((True, f"Malattia {t['malattia']} giorni su {p.giorni_malattia}: oltre il "
                             "limite si rischia l'esclusione: sentire il titolare."))  # fmt: skip
    elif t["malattia_residua"] <= 3 and t["malattia"]:
        avvisi.append((False, f"Restano {t['malattia_residua']} giorni di malattia."))
    if dati["giorni_mese"].get(Giornata.Tipo.ASSENZA):
        avvisi.append((True, "Assenze non giustificate nel mese: segnalarle all'ente titolare."))
    vuoti = [r["data"] for r in dati["righe"]
             if r["in_servizio"] and not r["giornata"] and r["data"] < date.today()
             and r["data"].weekday() < p.giorni_settimana]  # fmt: skip
    if vuoti:
        avvisi.append((False, f"{len(vuoti)} giorni feriali passati senza registrazione."))
    return avvisi


def monte_ore(op):
    """Per il monte ore: ore svolte, ore attese finora (in proporzione ai giorni) e totale."""
    p = op.progetto
    if p.orario != Progetto.Orario.MONTE_ORE or not p.monte_ore:
        return None
    t = conteggi(op)
    giorni = (op.al - op.dal).days + 1
    trascorsi = max(0, min((date.today() - op.dal).days + 1, giorni))
    attese = (Decimal(p.monte_ore) * trascorsi / giorni).quantize(Decimal("1"))
    return {"svolte": t["ore"], "attese": attese, "totale": p.monte_ore}


def riepilogo_progetto(progetto, utente):
    """Una riga per operatore: totali e avvisi del mese corrente."""
    oggi = date.today()
    righe = []
    for op in operatori_di(utente).filter(progetto=progetto):
        t = conteggi(op)
        gravi = [testo for grave, testo in controlli(op, oggi.year, oggi.month) if grave]
        righe.append({"op": op, "totali": t, "gravi": gravi})
    return righe


def olp_sovraccarichi():
    """OLP con più di 6 operatori in servizio oggi (in Italia 1 ogni 6)."""
    oggi = date.today()
    attivi = Q(operatori__stato=Operatore.Stato.IN_SERVIZIO, operatori__dal__lte=oggi,
               operatori__al__gte=oggi)  # fmt: skip
    return (Progetto.objects.values("olp_nome").annotate(n=Count("operatori", filter=attivi))
            .filter(n__gt=6))  # fmt: skip


# ---------------------------------------------------------------- area personale dell'operatore


def operatore_in_servizio(soggetto, giorno=None):
    """L'operatore volontario in servizio oggi (per l'area personale), se il modulo è acceso."""
    if not attivo():
        return None
    giorno = giorno or date.today()
    for op in Operatore.objects.filter(soggetto=soggetto, stato=Operatore.Stato.IN_SERVIZIO,
                                       dal__lte=giorno, al__gte=giorno
                                       ).select_related("progetto"):  # fmt: skip
        if in_servizio(op, giorno):
            return op
    return None


@transaction.atomic
def chiedi(op, *, tipo, dal, al, note=""):
    from .models import Richiesta

    if tipo not in Richiesta.Tipo.values:
        raise OperazioneNonValida("Tipo di richiesta non valido.")
    if al < dal:
        raise OperazioneNonValida("La fine precede l'inizio.")
    if (al - dal).days > 60:
        raise OperazioneNonValida("Al massimo 60 giorni per richiesta.")
    if not (in_servizio(op, dal) and in_servizio(op, al)):
        raise OperazioneNonValida("Le date sono fuori dal periodo di servizio.")
    if tipo == Richiesta.Tipo.PERMESSO:
        chiesti = len(giorni_lavorativi(op, dal, al))
        if chiesti > conteggi(op)["permessi_residui"]:
            raise OperazioneNonValida(f"Restano {conteggi(op)['permessi_residui']} giorni di "
                                      "permesso.")  # fmt: skip
    r = Richiesta.objects.create(operatore=op, tipo=tipo, dal=dal, al=al, note=note.strip()[:2000])
    registra(Azione.CREAZIONE, op, utente=None, richiesta=str(r))
    return r


def giorni_lavorativi(op, dal, al):
    """Giorni di servizio previsti nel periodo (dal lunedì per i giorni del progetto)."""
    giorni, d = [], dal
    while d <= al:
        if d.weekday() < op.progetto.giorni_settimana and in_servizio(op, d):
            giorni.append(d)
        d += timedelta(days=1)
    return giorni


@transaction.atomic
def decidi(richiesta, utente, *, accolta, risposta=""):
    """Accolta: permessi e malattia entrano nel foglio presenze (i giorni di servizio previsti)."""
    from django.utils import timezone

    from .models import Richiesta

    if richiesta.stato != Richiesta.Stato.IN_ATTESA:
        raise OperazioneNonValida("Richiesta già decisa.")
    richiesta.stato = Richiesta.Stato.ACCOLTA if accolta else Richiesta.Stato.RESPINTA
    richiesta.risposta = risposta.strip()[:255]
    richiesta.decisa_il, richiesta.decisa_da = timezone.now(), utente
    richiesta.save()
    if accolta and richiesta.tipo in (Richiesta.Tipo.PERMESSO, Richiesta.Tipo.MALATTIA):
        for giorno in giorni_lavorativi(richiesta.operatore, richiesta.dal, richiesta.al):
            salva_giornata(richiesta.operatore, giorno, utente, tipo=richiesta.tipo,
                           attivita="da richiesta dall'area personale")  # fmt: skip
    registra(Azione.MODIFICA, richiesta.operatore, utente=utente,
             richiesta=str(richiesta), esito=richiesta.get_stato_display())  # fmt: skip
    return richiesta


def richieste_da_decidere(utente):
    from .models import Richiesta

    return (Richiesta.objects.filter(stato=Richiesta.Stato.IN_ATTESA,
                                     operatore__in=operatori_di(utente))
            .select_related("operatore__soggetto", "operatore__progetto"))  # fmt: skip
