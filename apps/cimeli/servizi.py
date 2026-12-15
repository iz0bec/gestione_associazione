# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Cimeli: scheda storica, stato della tutela (oltre 70 anni, verifica dell'interesse
# *              culturale), autorizzazione richiesta per prestiti e uscite dei tutelati, foto,
# *              catalogo pubblico. Il gestionale non decide sulla tutela: registra e avvisa.
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

from datetime import date

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Max

from apps.core import moduli
from apps.core.audit import Azione, campi_modificati, registra

from .models import ANNI_TUTELA, FotoCimelio, SchedaCimelio

# stato della tutela (calcolato)
DICHIARATO, IN_VERIFICA, DA_VERIFICARE, DA_DATARE, LIBERO = (
    "dichiarato", "in_verifica", "da_verificare", "da_datare", "libero",
)  # fmt: skip
ETICHETTE = {
    DICHIARATO: "bene culturale dichiarato",
    IN_VERIFICA: "verifica dell'interesse culturale in corso",
    DA_VERIFICARE: f"oltre {ANNI_TUTELA} anni: tutelato fino alla verifica",
    DA_DATARE: "da datare",
    LIBERO: "non soggetto a tutela",
}
COLORI = {DICHIARATO: "red", IN_VERIFICA: "orange", DA_VERIFICARE: "orange", DA_DATARE: "secondary",
          LIBERO: "green"}  # fmt: skip
PROTETTI = {DICHIARATO, IN_VERIFICA, DA_VERIFICARE}
# uscite per cui un cimelio tutelato richiede l'autorizzazione (artt. 48 e 56 D.Lgs. 42/2004)
USCITE_AUTORIZZATE = {"prestito", "donazione", "vendita", "dismissione"}


def attivo():
    return moduli.attivo("cimeli")


def e_cimelio(bene):
    """Il bene ha (o può avere) la scheda del cimelio: categoria «cimeli» o scheda già compilata."""
    if not attivo():
        return False
    return bene.categoria.cimeli or SchedaCimelio.objects.filter(bene=bene).exists()


def scheda(bene):
    """La scheda del cimelio (non salvata se non ancora compilata)."""
    try:
        return bene.cimelio
    except SchedaCimelio.DoesNotExist:
        return SchedaCimelio(bene=bene)


def oltre_settanta(s, oggi=None):
    oggi = oggi or date.today()
    return bool(s.anno) and not s.autore_vivente and oggi.year - s.anno > ANNI_TUTELA


def stato_tutela(s, oggi=None):
    T = SchedaCimelio.Tutela
    if s.tutela == T.DICHIARATO:
        return DICHIARATO
    if s.tutela == T.ESCLUSO:
        return LIBERO
    if s.tutela == T.IN_CORSO:
        return IN_VERIFICA
    if oltre_settanta(s, oggi):
        return DA_VERIFICARE
    if not s.anno and not s.autore_vivente:
        return DA_DATARE
    return LIBERO


def anni_alla_tutela(s, oggi=None):
    """Quanti anni mancano perché un cimelio libero superi i 70 anni (None se non si sa)."""
    oggi = oggi or date.today()
    if not s.anno or s.autore_vivente or stato_tutela(s, oggi) != LIBERO:
        return None
    resta = s.anno + ANNI_TUTELA + 1 - oggi.year
    return resta if resta > 0 else None


def protetto(bene, oggi=None):
    """Stato della tutela se il cimelio è tutelato o in attesa di verifica, altrimenti None."""
    if not attivo():
        return None
    s = SchedaCimelio.objects.filter(bene=bene).first()
    if s is None:
        return None
    stato = stato_tutela(s, oggi)
    return stato if stato in PROTETTI else None


def controlla_uscita(bene, tipo, autorizzazione):
    """Chiamata da patrimonio.servizi.registra_uscita: prestiti e uscite di un cimelio tutelato
    richiedono gli estremi dell'autorizzazione (o il motivo per cui non serve)."""
    from apps.patrimonio.servizi import OperazioneNonValida

    stato = protetto(bene)
    if stato and tipo in USCITE_AUTORIZZATE and not (autorizzazione or "").strip():
        raise OperazioneNonValida(
            f"Il cimelio è tutelato ({ETICHETTE[stato]}): indicare gli estremi "
            "dell'autorizzazione della Soprintendenza (art. 48 D.Lgs. 42/2004 per prestiti ed "
            "esposizioni, art. 56 per vendite e donazioni) o il motivo per cui non serve."
        )


@transaction.atomic
def salva_scheda(form, utente):
    nuova = form.instance.pk is None
    dettagli = {} if nuova else campi_modificati(form)
    s = form.save(commit=False)
    s.modificata_da = utente
    s.save()
    if nuova or dettagli.get("campi"):
        registra(Azione.MODIFICA, s.bene, utente=utente,
                 scheda_cimelio="creata" if nuova else "modificata", **dettagli)  # fmt: skip
    return s


@transaction.atomic
def aggiungi_foto(bene, utente, *, file, didascalia="", pubblica=False):
    from apps.patrimonio.servizi import foto_ripulita

    pulita = foto_ripulita(file)
    ultimo = bene.foto_cimelio.aggregate(m=Max("ordine"))["m"]
    f = FotoCimelio(bene=bene, didascalia=didascalia, pubblica=pubblica,
                    ordine=0 if ultimo is None else ultimo + 1)  # fmt: skip
    f.file.save("foto.jpg", pulita, save=False)
    f.save()
    registra(Azione.MODIFICA, bene, utente=utente, foto_cimelio="aggiunta", didascalia=didascalia)
    return f


@transaction.atomic
def cambia_foto(foto, utente, *, didascalia, pubblica):
    foto.didascalia, foto.pubblica = didascalia, pubblica
    foto.save(update_fields=["didascalia", "pubblica"])
    registra(Azione.MODIFICA, foto.bene, utente=utente, foto_cimelio="modificata",
             didascalia=didascalia, pubblica=pubblica)  # fmt: skip


@transaction.atomic
def sposta_foto(foto, utente, direzione):
    """Cambia l'ordine delle foto del cimelio: «su», «giu» o «prima» (copertina del catalogo:
    la prima foto pubblicata)."""
    if direzione not in ("su", "giu", "prima"):
        raise ValidationError("Spostamento non valido.")
    foto_bene = list(FotoCimelio.objects.select_for_update().filter(bene_id=foto.bene_id)
                     .order_by("ordine", "pk"))  # fmt: skip
    i = next(n for n, f in enumerate(foto_bene) if f.pk == foto.pk)
    corrente = foto_bene.pop(i)
    nuovo = {"su": max(i - 1, 0), "giu": min(i + 1, len(foto_bene)), "prima": 0}[direzione]
    foto_bene.insert(nuovo, corrente)
    for n, f in enumerate(foto_bene):
        if f.ordine != n:
            f.ordine = n
            f.save(update_fields=["ordine"])
    registra(Azione.MODIFICA, foto.bene, utente=utente, foto_cimelio="ordine",
             didascalia=foto.didascalia, posizione=nuovo + 1)  # fmt: skip


def codice_sito(foto):
    """Identificativo della foto per il sito collegato (shortcode [ga_foto_cimelio])."""
    return f"c-{foto.token}"


@transaction.atomic
def togli_foto(foto, utente):
    bene, didascalia = foto.bene, foto.didascalia
    foto.file.delete(save=False)
    foto.delete()
    registra(Azione.MODIFICA, bene, utente=utente, foto_cimelio="tolta", didascalia=didascalia)


def cimeli():
    """I beni che sono cimeli (categoria «cimeli» o con la scheda), con la scheda già caricata."""
    from django.db.models import Q

    from apps.patrimonio.models import Bene

    return (
        Bene.objects.filter(Q(categoria__cimeli=True) | Q(cimelio__isnull=False))
        .select_related("categoria", "cimelio")
        .distinct()
    )


def con_stato(beni, oggi=None):
    """Aggiunge a ogni bene `scheda_c`, `stato_c`, `etichetta_c`, `colore_c`."""
    righe = []
    for b in beni:
        s = scheda(b)
        b.scheda_c = s
        b.stato_c = stato_tutela(s, oggi)
        b.etichetta_c = ETICHETTE[b.stato_c]
        b.colore_c = COLORI[b.stato_c]
        righe.append(b)
    return righe


def catalogo():
    """Cimeli pubblicati: nel patrimonio, scheda pubblica attiva e «nel catalogo»."""
    from apps.patrimonio.models import Bene

    return (
        Bene.objects.filter(pubblico=True, cimelio__catalogo=True)
        .exclude(stato=Bene.Stato.USCITO)
        .select_related("categoria", "cimelio")
        .order_by("categoria__ordine", "categoria__nome", "nome")
    )


def foto_pubbliche(bene):
    return bene.foto_cimelio.filter(pubblica=True) if bene.pubblico else FotoCimelio.objects.none()
