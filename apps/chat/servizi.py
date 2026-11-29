# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Operazioni della chat interna: chi può chattare, conversazioni dirette e di gruppo,
# *              invio e ritiro dei messaggi, messaggi non letti. Solo utenti del gestionale.
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.contrib.contenttypes.models import ContentType
from django.db import transaction
from django.db.models import Count, F, OuterRef, Prefetch, Q, Subquery, Value
from django.db.models.functions import Coalesce
from django.utils import timezone

from apps.core.audit import Azione, registra

from . import stanze
from .models import MAX_TESTO, Conversazione, Messaggio, Partecipazione

PERMESSO = "chat.usa_chat"


class OperazioneNonValida(Exception):
    pass


def _nome(utente):
    return utente.get_full_name() or utente.get_username()


def utenti_chat(escluso=None):
    """Utenti attivi che possono usare la chat (per ruolo, permesso diretto o superutente)."""
    perm = Permission.objects.get(content_type__app_label="chat", codename="usa_chat")
    qs = (
        get_user_model()
        .objects.filter(is_active=True)
        .filter(Q(groups__permissions=perm) | Q(user_permissions=perm) | Q(is_superuser=True))
        .distinct()
        .order_by("last_name", "first_name", "username")
    )
    return qs.exclude(pk=escluso.pk) if escluso else qs


def _controlla_destinatari(utente, altri):
    ammessi = set(utenti_chat(escluso=utente).values_list("pk", flat=True))
    for a in altri:
        if a.pk not in ammessi:
            raise OperazioneNonValida(f"{_nome(a)} non può usare la chat.")


def stanza_visibile(conversazione, utente):
    """Per le stanze: l'utente vede ancora la scheda? Se non più (es. protocollo diventato
    riservato), esce dalla discussione. Le conversazioni normali sono sempre «visibili»."""
    if not conversazione.stanza:
        return True
    oggetto = conversazione.oggetto
    if oggetto is not None and stanze.puo_vedere(utente, oggetto):
        return True
    Partecipazione.objects.filter(
        conversazione=conversazione, utente=utente, uscito_il__isnull=True
    ).update(uscito_il=timezone.now())
    return False


def solo_visibili(utente, conversazioni):
    return [c for c in conversazioni if stanza_visibile(c, utente)]


def stanza_esistente(oggetto):
    """La discussione già aperta sulla scheda, se c'è."""
    return Conversazione.objects.filter(
        oggetto_tipo=ContentType.objects.get_for_model(oggetto), oggetto_id=oggetto.pk
    ).first()


@transaction.atomic
def entra_in_stanza(oggetto, utente):
    """La discussione legata alla scheda (aperta la prima volta): chi la apre ne fa parte."""
    if not utente.has_perm(PERMESSO) or not stanze.puo_vedere(utente, oggetto):
        raise OperazioneNonValida("Non puoi vedere questa scheda.")
    c, nuova = Conversazione.objects.get_or_create(
        oggetto_tipo=ContentType.objects.get_for_model(oggetto),
        oggetto_id=oggetto.pk,
        defaults={"gruppo": True, "titolo": stanze.etichetta(oggetto)[:120], "creata_da": utente},
    )
    if nuova:
        registra(Azione.CREAZIONE, c, utente=utente, stanza=c.titolo)
    p, entrato = Partecipazione.objects.get_or_create(conversazione=c, utente=utente)
    if not entrato and p.uscito_il is not None:
        p.uscito_il = None
        p.save(update_fields=["uscito_il"])
    return c


def partecipazione(conversazione, utente):
    """La partecipazione attiva dell'utente, oppure OperazioneNonValida: chi non partecipa non
    vede nulla (nemmeno l'amministratore)."""
    if not stanza_visibile(conversazione, utente):
        raise OperazioneNonValida("Non puoi più vedere la scheda di questa discussione.")
    p = Partecipazione.objects.filter(
        conversazione=conversazione, utente=utente, uscito_il__isnull=True
    ).first()
    if p is None:
        raise OperazioneNonValida("Non partecipi a questa conversazione.")
    return p


def conversazioni_di(utente):
    """Le conversazioni dell'utente con «non_letti», dalla più recente."""
    mie = Partecipazione.objects.filter(conversazione=OuterRef("pk"), utente=utente)
    non_letti = (
        Messaggio.objects.filter(conversazione=OuterRef("pk"), sistema=False, ritirato_il=None)
        .filter(pk__gt=OuterRef("letto"))
        .exclude(autore=utente)
        .values("conversazione")
        .annotate(n=Count("pk"))
        .values("n")
    )
    return (
        Conversazione.objects.filter(
            partecipazioni__utente=utente, partecipazioni__uscito_il__isnull=True
        )
        .annotate(letto=Subquery(mie.values("letto_fino")[:1]))
        .annotate(non_letti=Coalesce(Subquery(non_letti), Value(0)))
        .prefetch_related(
            Prefetch(
                "partecipazioni",
                queryset=Partecipazione.objects.select_related("utente").order_by("pk"),
            )
        )
    )


def non_letti(utente):
    """Totale dei messaggi non letti dall'utente in tutte le sue conversazioni."""
    return (
        Messaggio.objects.filter(
            conversazione__partecipazioni__utente=utente,
            conversazione__partecipazioni__uscito_il__isnull=True,
            pk__gt=F("conversazione__partecipazioni__letto_fino"),
            sistema=False,
            ritirato_il=None,
        )
        .exclude(autore=utente)
        .count()
    )


@transaction.atomic
def conversazione_diretta(utente, altro):
    """La conversazione a due con «altro» (la stessa di sempre, se esiste già)."""
    if altro.pk == utente.pk:
        raise OperazioneNonValida("Scegli un'altra persona.")
    _controlla_destinatari(utente, [altro])
    esistente = (
        Conversazione.objects.filter(gruppo=False, partecipazioni__utente=utente)
        .filter(partecipazioni__utente=altro)
        .first()
    )
    if esistente:
        return esistente
    c = Conversazione.objects.create(gruppo=False, creata_da=utente)
    Partecipazione.objects.bulk_create(
        [Partecipazione(conversazione=c, utente=u) for u in (utente, altro)]
    )
    registra(Azione.CREAZIONE, c, utente=utente, partecipanti=[utente.username, altro.username])
    return c


@transaction.atomic
def crea_gruppo(utente, titolo, altri):
    titolo = (titolo or "").strip()
    altri = [a for a in altri if a.pk != utente.pk]
    if not titolo:
        raise OperazioneNonValida("Un gruppo ha bisogno di un nome.")
    if not altri:
        raise OperazioneNonValida("Scegli almeno una persona.")
    _controlla_destinatari(utente, altri)
    c = Conversazione.objects.create(gruppo=True, titolo=titolo[:120], creata_da=utente)
    Partecipazione.objects.bulk_create(
        [Partecipazione(conversazione=c, utente=u) for u in [utente, *altri]]
    )
    _avviso(c, f"{_nome(utente)} ha creato il gruppo.")
    registra(Azione.CREAZIONE, c, utente=utente,
             partecipanti=[u.username for u in [utente, *altri]])  # fmt: skip
    return c


def _avviso(conversazione, testo):
    m = Messaggio.objects.create(conversazione=conversazione, testo=testo, sistema=True)
    Conversazione.objects.filter(pk=conversazione.pk).update(ultimo_messaggio_il=m.inviato_il)
    return m


@transaction.atomic
def invia(conversazione, utente, testo):
    p = partecipazione(conversazione, utente)
    testo = (testo or "").strip()
    if not testo:
        raise OperazioneNonValida("Il messaggio è vuoto.")
    if len(testo) > MAX_TESTO:
        raise OperazioneNonValida(
            f"Il messaggio è troppo lungo (al massimo {MAX_TESTO} caratteri)."
        )
    precedente = (
        conversazione.messaggi.filter(sistema=False).order_by("-pk")
        .values_list("pk", flat=True).first() or 0
    )  # fmt: skip
    m = Messaggio.objects.create(conversazione=conversazione, autore=utente, testo=testo)
    Conversazione.objects.filter(pk=conversazione.pk).update(ultimo_messaggio_il=m.inviato_il)
    Partecipazione.objects.filter(pk=p.pk).update(letto_fino=m.pk)  # i propri sono letti
    _avvisa_chi_non_e_connesso(conversazione, utente, precedente)
    return m


def _avvisa_chi_non_e_connesso(conversazione, utente, precedente):
    """Avviso (Telegram, SMS…) a chi ha scelto di riceverlo, non è connesso e aveva già letto
    tutto: uno per conversazione finché non legge. Mai il testo del messaggio."""
    da_avvisare = [
        p.utente_id
        for p in Partecipazione.objects.filter(
            conversazione=conversazione, uscito_il__isnull=True, letto_fino__gte=precedente
        )
        .exclude(utente=utente)
        .select_related("utente")
        if not p.utente.connesso
    ]
    if not da_avvisare:
        return
    from django.conf import settings
    from django.urls import reverse

    dove = (
        f" nella discussione «{conversazione.titolo}»" if conversazione.stanza
        else f" nel gruppo «{conversazione.titolo}»" if conversazione.gruppo else ""
    )  # fmt: skip
    righe = [f"{_nome(utente)} ti ha scritto in chat{dove}."]
    if settings.URL_PUBBLICO:
        righe.append(
            f"{settings.URL_PUBBLICO}{reverse('chat:conversazione', args=[conversazione.pk])}"
        )

    def avvisa():
        from apps.core import avvisi

        avvisi.avvisa("chat", "\n".join(righe), filtro=lambda u: u.pk in da_avvisare)

    transaction.on_commit(avvisa)


def ritira(messaggio, utente):
    """L'autore ritira un proprio messaggio: il testo si cancella, resta la traccia."""
    partecipazione(messaggio.conversazione, utente)
    if messaggio.autore_id != utente.pk or messaggio.sistema:
        raise OperazioneNonValida("Puoi ritirare solo i tuoi messaggi.")
    if messaggio.ritirato_il is None:
        messaggio.testo = ""
        messaggio.ritirato_il = timezone.now()
        messaggio.save(update_fields=["testo", "ritirato_il"])
    return messaggio


def segna_letti(conversazione, utente, fino_a=None):
    """Segna letti i messaggi fino a «fino_a» (o fino all'ultimo). Il segno non torna indietro."""
    if fino_a is None:
        fino_a = conversazione.messaggi.order_by("-pk").values_list("pk", flat=True).first() or 0
    Partecipazione.objects.filter(
        conversazione=conversazione, utente=utente, letto_fino__lt=fino_a
    ).update(letto_fino=fino_a)


@transaction.atomic
def aggiungi(conversazione, utente, altri):
    partecipazione(conversazione, utente)
    if not conversazione.gruppo:
        raise OperazioneNonValida("Si aggiungono persone solo ai gruppi.")
    if conversazione.stanza:
        raise OperazioneNonValida(
            "Alla discussione di una scheda partecipa chi la apre: mandagli il collegamento."
        )
    _controlla_destinatari(utente, altri)
    aggiunti = []
    for a in altri:
        p, nuova = Partecipazione.objects.get_or_create(conversazione=conversazione, utente=a)
        if not nuova and p.uscito_il is None:
            continue
        if not nuova:  # rientra: vede i messaggi da quando rientra
            p.uscito_il = None
        p.letto_fino = (
            conversazione.messaggi.order_by("-pk").values_list("pk", flat=True).first() or 0
        )
        p.save()
        aggiunti.append(a)
    if aggiunti:
        _avviso(
            conversazione, f"{_nome(utente)} ha aggiunto {', '.join(_nome(a) for a in aggiunti)}."
        )
        registra(Azione.MODIFICA, conversazione, utente=utente,
                 aggiunti=[a.username for a in aggiunti])  # fmt: skip
    return aggiunti


@transaction.atomic
def esci(conversazione, utente):
    p = partecipazione(conversazione, utente)
    if not conversazione.gruppo:
        raise OperazioneNonValida("Da una conversazione a due non si esce.")
    p.uscito_il = timezone.now()
    p.save(update_fields=["uscito_il"])
    _avviso(conversazione, f"{_nome(utente)} ha lasciato "
            f"{'la discussione' if conversazione.stanza else 'il gruppo'}.")  # fmt: skip
    registra(Azione.MODIFICA, conversazione, utente=utente, uscito=utente.username)
