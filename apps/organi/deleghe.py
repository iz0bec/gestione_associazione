# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Registro delle deleghe e sostituzioni delle cariche apicali (presidente,
# *              segretario, tesoriere) e delle deleghe del rappresentante legale: controlli,
# *              atto di delega in PDF protocollato (da firmare), revoca motivata.
# *              Le firme dei documenti ne tengono conto in apps/organi/firme.py.
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

from datetime import timedelta

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from apps.core.audit import Azione, registra
from apps.core.models import Organizzazione
from apps.core.pdf import genera_pdf

from . import firme
from .models import Delega
from .servizi import OperazioneNonValida

RL = Delega.Ruolo.RAPPRESENTANTE_LEGALE


def titolare(ruolo, giorno=None, sezione=None):
    """Chi ricopre la carica alla data (il rappresentante legale: la nomina o il presidente)."""
    if ruolo == RL:
        nomina = firme.rappresentante_legale_al(giorno, sezione)
        if nomina:
            return nomina.soggetto
        if firme._organizzazione().articolazione:
            return None  # il presidente locale non è il rappresentante legale
        return firme.in_carica_al("presidente", giorno, sezione) or firme.in_carica_al(
            "commissario", giorno, sezione
        )
    return firme.in_carica_al(ruolo, giorno, sezione)


def _nomina_rl(delega):
    return firme.rappresentante_legale_al(delega.dal, delega.sezione)


def _qualifica_delegante(delega):
    if delega.ruolo == RL:
        nomina = _nomina_rl(delega)
        return nomina.qualifica if nomina else "Il Presidente e legale rappresentante"
    return firme.QUALIFICHE.get(delega.ruolo, delega.get_ruolo_display())


def _senza_articolo(qualifica):
    for articolo in ("Il ", "La ", "L'"):
        if qualifica.startswith(articolo):
            return qualifica[len(articolo) :].lower()
    return qualifica.lower()


def _periodo(d):
    return f"dal {d.dal:%d/%m/%Y}" + (f" al {d.fine:%d/%m/%Y}" if d.fine else " fino a revoca")


def _sovrapposte(delega):
    """Deleghe non revocate della stessa carica il cui periodo e i cui ambiti si sovrappongono."""
    altre = Delega.objects.filter(ruolo=delega.ruolo, sezione=delega.sezione).exclude(pk=delega.pk)
    altre = altre.filter(Q(al__isnull=True) | Q(al__gte=delega.dal)).filter(
        Q(revocata_dal__isnull=True) | Q(revocata_dal__gt=delega.dal)
    )
    if delega.al:
        altre = altre.filter(dal__lte=delega.al)
    for altra in altre.select_related("delegato"):
        sostituzione = Delega.Tipo.SOSTITUZIONE in (altra.tipo, delega.tipo)
        if sostituzione or set(altra.ambiti) & set(delega.ambiti):
            yield altra


def pdf_atto(delega, *, revoca=False, protocollo=None):
    return genera_pdf(
        "organi/pdf/delega.html", contesto_atto(delega, revoca=revoca, protocollo=protocollo)
    )


def contesto_atto(delega, *, revoca=False, protocollo=None):
    return {
        "d": delega,
        "revoca": revoca,
        "protocollo": protocollo or delega.protocollo,
        "qualifica_delegante": _qualifica_delegante(delega),
        "carica_delegante": _senza_articolo(_qualifica_delegante(delega)),
        "organizzazione": Organizzazione.corrente(),
        "oggi": timezone.localdate(),
    }


def _protocolla(delega, utente, *, revoca=False):
    from apps.protocollo import servizi as protocollo
    from apps.protocollo.models import Protocollo

    persona = delega.delegato.nome_completo
    oggetto = (
        f"Revoca della {delega.descrizione.lower()} a {persona}"
        if revoca
        else f"{delega.descrizione} a {persona} ({_periodo(delega)})"
    )
    if delega.sezione_id:
        oggetto += f" - sezione di {delega.sezione.nome}"
    p = protocollo.registra_protocollo(
        {
            "direzione": Protocollo.Direzione.INTERNO,
            "mezzo": Protocollo.Mezzo.ALTRO,
            "oggetto": oggetto[:500],
        },
        [{"ruolo": "destinatario", "soggetto": delega.delegato, "descrizione": persona}],
        utente,
    )
    nome = f"{'revoca_' if revoca else ''}delega_{delega.pk}.pdf"
    firmatario = delega.delegante.nome_completo if delega.delegante_id else ""
    protocollo.prepara_da_firmare(
        p, pdf_atto(delega, revoca=revoca, protocollo=p), nome, utente, firmatario=firmatario
    )
    return p


@transaction.atomic
def registra_delega(dati, utente):
    """Registra una delega o sostituzione. `dati`: sezione, ruolo, tipo, ambiti, delegato,
    qualifica, dal, al, poteri, atto, note, protocolla."""
    ruolo, tipo = dati["ruolo"], dati.get("tipo") or Delega.Tipo.DELEGA
    sezione, delegato, dal, al = dati.get("sezione"), dati["delegato"], dati["dal"], dati.get("al")
    ambiti = [a for a in dati.get("ambiti") or [] if a in Delega.Ambito.values]
    poteri = (dati.get("poteri") or "").strip()
    protocolla = bool(dati.get("protocolla"))
    if not delegato.is_persona or delegato.data_decesso:
        raise OperazioneNonValida("Il delegato deve essere una persona in vita.")
    if al is not None and al < dal:
        raise OperazioneNonValida("La fine della delega non può precedere l'inizio.")
    if tipo == Delega.Tipo.SOSTITUZIONE:
        ambiti = []
    elif not ambiti:
        raise OperazioneNonValida("Indicare almeno una funzione delegata.")
    if ruolo == RL:
        if tipo != Delega.Tipo.DELEGA:
            raise OperazioneNonValida(
                "Il rappresentante legale non ha un facente funzione: lo sostituisce una nuova "
                "nomina (statuto, delibera). Si può solo delegare funzioni determinate."
            )
        if not poteri:
            raise OperazioneNonValida(
                "Per la delega del rappresentante legale vanno descritti i poteri e i limiti."
            )
        if al is None:
            raise OperazioneNonValida("La delega del rappresentante legale deve avere un termine.")
        protocolla = True
    delegante = titolare(ruolo, dal, sezione)
    if ruolo == RL and delegante is None and firme._organizzazione().articolazione:
        raise OperazioneNonValida(
            "Indicare prima il rappresentante legale dell'associazione nazionale (Organi sociali → "
            "Rappresentanza): la procura la conferisce lui."
        )
    if delegante is not None and delegante.pk == delegato.pk:
        raise OperazioneNonValida(f"{delegato.nome_completo} è già il titolare della carica.")
    if delegante is None and tipo == Delega.Tipo.DELEGA:
        raise OperazioneNonValida(
            "La carica è vacante: nessuno può delegarla. Serve una sostituzione (facente funzione)."
        )
    delega = Delega(
        sezione=sezione, ruolo=ruolo, tipo=tipo, ambiti=ambiti, delegante=delegante,
        delegato=delegato, qualifica=(dati.get("qualifica") or "").strip()[:100], dal=dal, al=al,
        poteri=poteri, atto=(dati.get("atto") or "").strip()[:200],
        note=(dati.get("note") or "").strip()[:255], creato_da=utente, modificato_da=utente,
    )  # fmt: skip
    list(Delega.objects.select_for_update().filter(ruolo=ruolo, sezione=sezione).order_by("pk"))
    altra = next(_sovrapposte(delega), None)
    if altra:
        raise OperazioneNonValida(
            f"Si sovrappone a: {altra.descrizione.lower()} a {altra.delegato.nome_completo} "
            f"{_periodo(altra)}. Revocarla o cambiare le date."
        )
    delega.save()
    if protocolla:
        delega.protocollo = _protocolla(delega, utente)
        if not delega.atto:
            delega.atto = f"atto di delega prot. {delega.protocollo.segnatura}"
        delega.save(update_fields=["protocollo", "atto"])
    registra(Azione.CREAZIONE, delega, utente=utente, ente=delega.ente,
             periodo=_periodo(delega), ambiti=delega.nomi_ambiti,
             delegante=str(delegante or "vacante"))  # fmt: skip
    return delega


@transaction.atomic
def revoca(delega, utente, *, dal=None, motivo=""):
    """Revoca la delega dal giorno indicato (oggi se vuoto). Per il rappresentante legale
    l'atto di revoca si protocolla (da firmare), come l'atto di delega."""
    motivo = (motivo or "").strip()
    if len(motivo) < 5:
        raise OperazioneNonValida("Indicare il motivo della revoca.")
    delega = Delega.objects.select_for_update().get(pk=delega.pk)
    if delega.revocata_dal:
        raise OperazioneNonValida("La delega è già revocata.")
    dal = dal or timezone.localdate()
    if dal < delega.dal:
        dal = delega.dal
    if delega.fine and dal > delega.fine:
        raise OperazioneNonValida("La delega è già scaduta: non serve revocarla.")
    delega.revocata_dal, delega.motivo_revoca = dal, motivo[:255]
    delega.modificato_da = utente
    delega.save()
    protocollo = None
    if delega.protocollo_id:
        protocollo = _protocolla(delega, utente, revoca=True)
    registra(Azione.MODIFICA, delega, utente=utente, descrizione="Delega revocata",
             dal=str(dal), motivo=motivo,
             protocollo=protocollo.segnatura if protocollo else "")  # fmt: skip
    return delega


def in_vigore(giorno=None, sezione=...):
    """Deleghe efficaci alla data (tutte, o di un ente se `sezione` è indicata)."""
    giorno = giorno or timezone.localdate()
    qs = (
        Delega.objects.filter(dal__lte=giorno)
        .filter(Q(al__isnull=True) | Q(al__gte=giorno))
        .filter(Q(revocata_dal__isnull=True) | Q(revocata_dal__gt=giorno))
        .select_related("delegato", "delegante", "sezione", "protocollo__da_firmare")
    )
    if sezione is not ...:
        qs = qs.filter(sezione=sezione)
    return [d for d in qs if d.efficace]


def in_scadenza(giorni=15, oggi=None):
    oggi = oggi or timezone.localdate()
    limite = oggi + timedelta(days=giorni)
    return [d for d in in_vigore(oggi) if d.fine and d.fine <= limite]


def visibili_a(utente):
    """Chi è limitato a delle sezioni vede le deleghe di quelle sezioni e quelle ricevute dai
    loro soci (anche dall'associazione)."""
    from apps.soci import sezioni

    qs = Delega.objects.select_related("delegato", "delegante", "sezione", "protocollo__da_firmare")
    ids = sezioni.id_sezioni(utente)
    if ids is None:
        return qs
    return qs.filter(Q(sezione__in=ids) | Q(delegato__socio__sezione__in=ids)).distinct()
