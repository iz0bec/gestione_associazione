# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Firme in calce alle stampe: chi ricopriva una carica alla data del documento,
# *              dalle cariche degli Organi sociali (dell'associazione o di una sezione).
# *              Una carica vacante lascia lo spazio per la firma senza nome: mai nomi inventati.
# *              «magazzino»: il delegato al magazzino delle scorte («magazzino|tesoriere»).
# *              Durante un commissariamento il commissario firma al posto del presidente.
# *              «rappresentante_legale»: quello indicato (anche esterno), altrimenti il presidente.
# *              Deleghe e sostituzioni (Delega): nel periodo e per l'ambito del documento firma il
# *              delegato, con la dicitura «per delega del…» o «facente funzione di…».
# *              Immagini: firma della persona e timbro dell'ente se caricati e attivi; altrimenti,
# *              se richiesto in Organizzazione, firma generica (nome in corsivo) e timbro tondo.
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************
from dataclasses import dataclass, field, replace
from datetime import date, datetime

from django.db.models import Case, IntegerField, Q, Value, When
from django.utils import timezone

QUALIFICHE = {
    "presidente": "Il Presidente",
    "vicepresidente": "Il Vicepresidente",
    "segretario": "Il Segretario",
    "tesoriere": "Il Tesoriere",
    "presidente_controllo": "Il Presidente dell'organo di controllo",
    "rappresentante_legale": "Il Legale rappresentante",
    "commissario": "Il Commissario",
    "magazzino": "Il Delegato al magazzino",
}
RAPPRESENTANTE = "rappresentante_legale"
AMBITO_PREDEFINITO = "atti"  # deleghe di firma: atti, contabili, organi, privacy
NOTA_DESIGNATO = (
    "per il titolare del trattamento, soggetto designato (art. 2-quaterdecies D.Lgs. 196/2003)"
)


@dataclass(frozen=True)
class Firma:
    qualifica: str
    nome: str = ""  # vuoto: carica vacante, si firma a mano
    soggetto_id: int | None = field(default=None, compare=False)
    immagine: str = field(default="", compare=False)  # percorso in MEDIA_ROOT della firma
    generica: bool = field(default=False, compare=False)  # nome in corsivo al posto della firma
    nota: str = ""  # «per delega del Presidente», «facente funzione di Presidente»


@dataclass(frozen=True)
class TimbroStampa:
    immagine: str = ""  # percorso in MEDIA_ROOT, oppure
    svg: str = ""  # timbro generico


def _giorno(valore):
    if isinstance(valore, datetime):
        return timezone.localtime(valore).date() if timezone.is_aware(valore) else valore.date()
    if isinstance(valore, date):
        return valore
    return timezone.localdate()


def in_carica_al(ruolo, giorno=None, sezione=None):
    """Persona che ricopriva il ruolo alla data (organi dell'associazione se sezione è None).

    A parità, prima l'organo di amministrazione (es. il presidente del consiglio direttivo,
    non quello di un'altra commissione) e la nomina più recente.
    """
    from .models import Carica, Organo

    giorno = _giorno(giorno)
    carica = (
        Carica.objects.filter(ruolo=ruolo, dal__lte=giorno, organo__sezione=sezione)
        .filter(Q(al__isnull=True) | Q(al__gt=giorno))
        .select_related("soggetto")
        .annotate(
            priorita=Case(
                When(organo__tipo=Organo.Tipo.CONSIGLIO, then=Value(0)),
                When(organo__tipo=Organo.Tipo.CONTROLLO, then=Value(1)),
                default=Value(2),
                output_field=IntegerField(),
            )
        )
        .order_by("priorita", "-dal")
        .first()
    )
    return carica.soggetto if carica else None


def commissario_al(giorno=None, sezione=None):
    """Firma del commissario in carica (organi decaduti): «provvisorio» se è il presidente
    decaduto in attesa della nomina del commissario; None se non c'è."""
    from .models import Carica

    giorno = _giorno(giorno)
    carica = (
        Carica.objects.filter(ruolo="commissario", dal__lte=giorno, organo__sezione=sezione)
        .filter(Q(al__isnull=True) | Q(al__gt=giorno))
        .select_related("soggetto")
        .order_by("-dal")
        .first()
    )
    if carica is None:
        return None
    qualifica = QUALIFICHE["commissario"] + (" provvisorio" if "provvisorio" in carica.note else "")
    return Firma(qualifica, carica.soggetto.intestazione, carica.soggetto_id)


def rappresentante_legale_al(giorno=None, sezione=None):
    """Nomina del rappresentante legale valida alla data, o None.

    Per una sezione: la nomina della sezione, altrimenti quella dell'associazione che vale per
    tutta la struttura. Per l'associazione (sezione None): la nomina dell'associazione.
    """
    from .models import RappresentanteLegale

    giorno = _giorno(giorno)
    validi = (
        RappresentanteLegale.objects.filter(dal__lte=giorno)
        .filter(Q(al__isnull=True) | Q(al__gt=giorno))
        .select_related("soggetto")
        .order_by("-dal")
    )
    if sezione is not None:
        propria = validi.filter(sezione=sezione).first()
        if propria:
            return propria
        return validi.filter(sezione__isnull=True, tutta_la_struttura=True).first()
    return validi.filter(sezione__isnull=True).first()


def _organizzazione():
    from apps.core.models import Organizzazione

    return Organizzazione.corrente()


def qualifica_presidente(sezione=None):
    org = _organizzazione()
    if sezione is None:
        return org.qualifica_presidente or QUALIFICHE["presidente"]
    return "Il Presidente della Sezione" if org.articolazione else QUALIFICHE["presidente"]


def _designato(giorno, sezione, ambito):
    """Articolazione territoriale: firma gli atti del titolare il presidente locale (o chi lo
    sostituisce) come soggetto designato; con una procura del rappresentante legale, il
    procuratore. Mai con la qualifica di legale rappresentante."""
    nomina = rappresentante_legale_al(giorno, sezione)
    ente = nomina.sezione if nomina else sezione
    procura = delega_al(RAPPRESENTANTE, giorno, ente, ambito)
    if procura is not None:
        return firma_delegato(procura, giorno)
    firma = _firma("presidente", giorno, sezione, ambito)
    if firma is None:
        return _designato(giorno, None, ambito) if sezione is not None else None
    return replace(firma, nota=f"{firma.nota} · {NOTA_DESIGNATO}" if firma.nota else NOTA_DESIGNATO)


def titolare_trattamento(giorno=None):
    """Chi è il titolare del trattamento e chi lo rappresenta legalmente: l'ente stesso o, per
    un'articolazione territoriale, l'associazione nazionale."""
    org = _organizzazione()
    nomina = rappresentante_legale_al(giorno)
    if nomina:
        rappresentante = nomina.soggetto.intestazione + (
            f" ({nomina.qualifica})" if nomina.qualifica else ""
        )
    elif not org.articolazione and (presidente := in_carica_al("presidente", giorno)):
        rappresentante = f"{presidente.intestazione} (presidente in carica)"
    else:
        rappresentante = ""
    if org.articolazione:
        return {
            "articolazione": True, "denominazione": org.ente_nazionale,
            "codice_fiscale": org.ente_nazionale_cf, "sede": org.ente_nazionale_sede,
            "rappresentante": rappresentante, "designato": _designato(giorno, None, "privacy"),
        }  # fmt: skip
    sede = " ".join(x for x in (org.indirizzo, org.cap, org.comune) if x)
    return {"articolazione": False, "denominazione": org.denominazione,
            "codice_fiscale": org.codice_fiscale, "sede": sede,
            "rappresentante": rappresentante, "designato": None}  # fmt: skip


def legale_rappresentante(giorno=None, sezione=None, ambito=AMBITO_PREDEFINITO):
    """Firma del rappresentante legale: la persona indicata con la sua qualifica oppure, se non
    è indicato nessuno, il presidente in carica (che di solito lo è per statuto); per una
    sezione senza l'uno né l'altro, quello dell'associazione. None se manca anche quello.
    Per un'articolazione territoriale firma il soggetto designato (vedi _designato)."""
    if _organizzazione().articolazione:
        return _designato(giorno, sezione, ambito)
    nomina = rappresentante_legale_al(giorno, sezione)
    ente = nomina.sezione if nomina else sezione
    delega = delega_al(RAPPRESENTANTE, giorno, ente, ambito)
    if delega is not None:  # delega (procura) del rappresentante legale
        return firma_delegato(delega, giorno)
    if nomina:
        return Firma(
            nomina.qualifica or QUALIFICHE[RAPPRESENTANTE],
            nomina.soggetto.intestazione,
            nomina.soggetto_id,
        )
    delega = delega_al("presidente", giorno, sezione, ambito)
    if delega is not None:  # il presidente rappresenta l'ente: firma chi lo sostituisce
        return firma_delegato(delega, giorno)
    presidente = in_carica_al("presidente", giorno, sezione)
    if presidente:
        return Firma(qualifica_presidente(sezione), presidente.intestazione, presidente.pk)
    commissario = commissario_al(giorno, sezione)
    if commissario:  # organi decaduti: rappresenta l'ente il commissario
        return commissario
    if sezione is not None:  # sezione senza nomina né presidente: vale quello dell'associazione
        return legale_rappresentante(giorno, None, ambito)
    return None


def situazione_rappresentanza(giorno=None):
    """Per l'associazione e per ogni sezione attiva: chi firma oggi come legale rappresentante
    e perché (nomina propria, nomina per tutta la struttura, presidente in carica, nessuno)."""
    from apps.soci.models import Sezione

    righe = []
    articolazione = _organizzazione().articolazione
    for sezione in [None, *Sezione.objects.filter(attiva=True)]:
        if articolazione:
            firma = legale_rappresentante(giorno, sezione, "privacy")
            righe.append({"sezione": sezione, "firma": firma,
                          "origine": "designato" if firma else "vacante"})  # fmt: skip
            continue
        nomina = rappresentante_legale_al(giorno, sezione)
        if nomina:
            propria = nomina.sezione_id == (sezione.pk if sezione else None)
            origine = "nomina" if propria else "struttura"
        elif in_carica_al("presidente", giorno, sezione):
            origine = "presidente"
        elif in_carica_al("commissario", giorno, sezione):
            origine = "commissario"
        else:
            origine = "associazione" if sezione is not None else "vacante"
        firma = legale_rappresentante(giorno, sezione)
        if firma is None:
            origine = "vacante"
        righe.append({"sezione": sezione, "firma": firma, "origine": origine})
    return righe


def delega_al(ruolo, giorno=None, sezione=None, ambito=AMBITO_PREDEFINITO):
    """Delega o sostituzione della carica valida alla data per l'ambito, o None. Una
    sostituzione (facente funzione) vale per tutti gli ambiti e prevale su una delega."""
    from .models import Delega

    giorno = _giorno(giorno)
    candidate = (
        Delega.objects.filter(ruolo=ruolo, sezione=sezione, dal__lte=giorno)
        .filter(Q(al__isnull=True) | Q(al__gte=giorno))
        .filter(Q(revocata_dal__isnull=True) | Q(revocata_dal__gt=giorno))
        .filter(Q(tipo=Delega.Tipo.SOSTITUZIONE) | Q(ambiti__contains=[ambito]))
        .select_related("delegato", "protocollo__da_firmare")
        .annotate(
            priorita=Case(
                When(tipo=Delega.Tipo.SOSTITUZIONE, then=Value(0)),
                default=Value(1),
                output_field=IntegerField(),
            )
        )
        .order_by("priorita", "-dal", "-pk")
    )
    # la delega del rappresentante legale vale solo con l'atto firmato
    return next((d for d in candidate if d.efficace), None)


def qualifica_di(soggetto, giorno=None, sezione=None):
    """Qualifica della carica che la persona ricopre alla data («Il Vicepresidente»), o ""."""
    from .models import Carica

    giorno = _giorno(giorno)
    ruoli = list(
        Carica.objects.filter(soggetto=soggetto, organo__sezione=sezione, dal__lte=giorno)
        .filter(Q(al__isnull=True) | Q(al__gt=giorno))
        .values_list("ruolo", flat=True)
    )
    for ruolo in ("presidente", "vicepresidente", "segretario", "tesoriere", "consigliere"):
        if ruolo in ruoli:
            return QUALIFICHE.get(ruolo, "Il Consigliere")
    return ""


def firma_delegato(delega, giorno=None):
    carica = delega.get_ruolo_display()
    if delega.ruolo == delega.Ruolo.RAPPRESENTANTE_LEGALE:
        carica = "Legale rappresentante"
    if delega.tipo == delega.Tipo.SOSTITUZIONE:
        nota = f"facente funzione di {carica}"
    elif delega.ruolo == delega.Ruolo.RAPPRESENTANTE_LEGALE and _organizzazione().articolazione:
        nota = f"su procura speciale del {carica}"
    else:
        nota = f"per delega del {carica}"
    qualifica = (
        delega.qualifica or qualifica_di(delega.delegato, giorno, delega.sezione) or "Il Delegato"
    )
    return Firma(qualifica, delega.delegato.intestazione, delega.delegato_id, nota=nota)


def _firma(ruolo, giorno, sezione, ambito=AMBITO_PREDEFINITO):
    if ruolo == RAPPRESENTANTE:
        return legale_rappresentante(giorno, sezione, ambito)
    if ruolo == "magazzino":  # delegato al magazzino (scorte): «magazzino|tesoriere»
        from apps.magazzino.servizi import delegato_al

        persona = delegato_al(_giorno(giorno), sezione)
        return Firma(QUALIFICHE[ruolo], persona.intestazione, persona.pk) if persona else None
    if ruolo in ("presidente", "segretario", "tesoriere"):
        delega = delega_al(ruolo, giorno, sezione, ambito)
        if delega is not None:
            return firma_delegato(delega, giorno)
    persona = in_carica_al(ruolo, giorno, sezione)
    if persona is None and ruolo == "presidente":  # commissariamento: firma il commissario
        commissario = commissario_al(giorno, sezione)
        if commissario is not None:
            return commissario
    if persona is None:
        return None
    qualifica = (
        qualifica_presidente(sezione)
        if ruolo == "presidente"
        else QUALIFICHE.get(ruolo, ruolo.capitalize())
    )
    return Firma(qualifica, persona.intestazione, persona.pk)


def firme(*ruoli, giorno=None, sezione=None, immagini=True, ambito=AMBITO_PREDEFINITO):
    """Firme per i ruoli indicati. «tesoriere|presidente» = il primo in carica fra i due
    (es. ricevute del tesoriere, firmate dal presidente se il tesoriere non c'è);
    «rappresentante_legale» = chi rappresenta l'ente (vedi legale_rappresentante);
    «tesoriere?» = solo se la carica è coperta (altrimenti nessuna firma).
    `ambito` (atti, contabili, organi): quale delega di firma vale per il documento."""
    risultato = []
    for voce in ruoli:
        facoltativa = voce.endswith("?")
        alternative = [r.strip() for r in voce.rstrip("?").split("|") if r.strip()]
        firma = None
        for ruolo in alternative:
            firma = _firma(ruolo, giorno, sezione, ambito)
            if firma:
                break
        if firma is None and facoltativa:
            continue
        if firma is None:  # vacante: la qualifica di chi dovrebbe firmare, senza nome
            primo = alternative[-1] if len(alternative) > 1 else alternative[0]
            firma = Firma(QUALIFICHE.get(primo, primo.capitalize()))
        if firma not in risultato:
            risultato.append(firma)
    return con_immagini(risultato) if immagini else risultato


def con_immagini(elenco):
    """Aggiunge a ogni firma l'immagine caricata (se attiva) o il segno della firma generica."""
    from apps.core.models import Organizzazione

    from .models import FirmaGrafica

    ids = [f.soggetto_id for f in elenco if f.soggetto_id]
    caricate = dict(
        FirmaGrafica.objects.filter(soggetto_id__in=ids, attiva=True).values_list(
            "soggetto_id", "immagine"
        )
    )
    generica = Organizzazione.corrente().firma_generica
    return [
        replace(f, immagine=caricate.get(f.soggetto_id, ""))
        if f.soggetto_id in caricate
        else replace(f, generica=generica and bool(f.nome))
        for f in elenco
    ]


def timbro(sezione=None):
    """Timbro dell'ente (associazione o sezione) per le stampe, o None.

    Quello caricato e attivo; altrimenti il timbro generico se richiesto. Una sezione senza
    timbro proprio non prende quello dell'associazione (riporterebbe un altro ente).
    """
    from apps.core.models import Organizzazione

    from . import timbro_generico
    from .models import Timbro

    caricato = Timbro.objects.filter(sezione=sezione, attiva=True).first()
    if caricato:
        return TimbroStampa(immagine=caricato.immagine.name)
    org = Organizzazione.corrente()
    if org.timbro_generico:
        return TimbroStampa(svg=timbro_generico.svg(org, sezione))
    return None
