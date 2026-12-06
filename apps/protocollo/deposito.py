# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Archivio di deposito: dopo gli anni di tenuta (per voce del titolario o generali)
# *              i fascicoli chiusi passano dall'archivio corrente al deposito con un versamento
# *              numerato e l'elenco di versamento protocollato; si richiamano con un motivo.
# *              I documenti non si spostano né si cancellano: cambia solo dove si vedono.
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

from datetime import date

from django.db import transaction
from django.utils import timezone

from apps.core.audit import Azione, registra
from apps.core.models import Organizzazione
from apps.core.numerazione import prossimo_numero
from apps.core.pdf import genera_pdf

from .models import SEQ_VERSAMENTO, Fascicolo, Protocollo, VersamentoDeposito
from .servizi import OperazioneNonValida


def anni_tenuta(classificazione, org=None):
    if classificazione.anni_tenuta is not None:
        return classificazione.anni_tenuta
    return (org or Organizzazione.corrente()).anni_tenuta_fascicoli


def _piu_anni(giorno, anni):
    try:
        return giorno.replace(year=giorno.year + anni)
    except ValueError:  # 29 febbraio
        return giorno.replace(year=giorno.year + anni, day=28)


def scadenza_tenuta(fascicolo, org=None):
    """Da quando il fascicolo chiuso si può versare nel deposito (None se è aperto)."""
    if fascicolo.chiuso_il is None:
        return None
    chiuso = timezone.localtime(fascicolo.chiuso_il).date()
    return _piu_anni(chiuso, anni_tenuta(fascicolo.classificazione, org))


def da_versare(utente=None, oggi=None):
    """Fascicoli chiusi, ancora nell'archivio corrente, con la tenuta scaduta."""
    oggi = oggi or timezone.localdate()
    org = Organizzazione.corrente()
    qs = Fascicolo.objects.correnti().filter(chiuso_il__isnull=False)
    if utente is not None:
        qs = qs.visibili_a(utente)
    qs = qs.select_related("classificazione", "responsabile").order_by(
        "classificazione__codice", "anno", "numero"
    )
    return [f for f in qs if scadenza_tenuta(f, org) <= oggi]


def _elenco_pdf(versamento, elenco):
    return genera_pdf(
        "protocollo/pdf/versamento.html",
        {
            "versamento": versamento,
            "fascicoli": elenco,
            "organizzazione": Organizzazione.corrente(),
            "adesso": timezone.localtime(),
        },
        sigilla=True,
    )


@transaction.atomic
def versa(fascicoli, utente, *, oggi=None):
    """Versa nel deposito i fascicoli scelti (chiusi e con la tenuta scaduta): numera il
    versamento e protocolla l'elenco di versamento come documento interno."""
    from django.core.files.base import ContentFile

    from . import servizi

    oggi = oggi or timezone.localdate()
    pk = [f.pk for f in fascicoli]
    elenco = list(
        Fascicolo.objects.select_for_update(of=("self",))
        .filter(pk__in=pk)
        .select_related("classificazione", "responsabile")
        .order_by("classificazione__codice", "anno", "numero")
    )
    if not elenco:
        raise OperazioneNonValida("Scegliere almeno un fascicolo da versare.")
    org = Organizzazione.corrente()
    for f in elenco:
        if f.in_deposito:
            raise OperazioneNonValida(f"Il fascicolo {f.segnatura} è già nel deposito.")
        if f.aperto:
            raise OperazioneNonValida(f"Il fascicolo {f.segnatura} è ancora aperto.")
        if scadenza_tenuta(f, org) > oggi:
            raise OperazioneNonValida(
                f"Il fascicolo {f.segnatura} resta nell'archivio corrente fino al "
                f"{scadenza_tenuta(f, org):%d/%m/%Y}."
            )
    anno = oggi.year
    versamento = VersamentoDeposito.objects.create(
        anno=anno, numero=prossimo_numero(SEQ_VERSAMENTO, anno), versato_da=utente,
        fascicoli_versati=len(elenco),
    )  # fmt: skip
    Fascicolo.objects.filter(pk__in=pk).update(versamento=versamento)
    for f in elenco:
        f.versamento = versamento
        f.n_documenti = f.protocolli.count()
        f.scadenza = scadenza_tenuta(f, org)
    protocollo = servizi.registra_protocollo(
        {
            "direzione": Protocollo.Direzione.INTERNO,
            "mezzo": Protocollo.Mezzo.ALTRO,
            "oggetto": f"Versamento n. {versamento.numero}/{anno} nell'archivio di deposito "
            f"({len(elenco)} fascicol{'o' if len(elenco) == 1 else 'i'})",
        },
        [{"ruolo": "mittente", "descrizione": org.denominazione}],
        utente,
    )
    nome = f"versamento_{versamento.numero}_{anno}.pdf"
    servizi.aggiungi_allegato(
        protocollo, ContentFile(_elenco_pdf(versamento, elenco), name=nome), utente,
        principale=True, controlla=False,
    )  # fmt: skip
    versamento.protocollo = protocollo
    versamento.save(update_fields=["protocollo"])
    for f in elenco:
        registra(Azione.MODIFICA, f, utente=utente,
                 descrizione=f"Versato nell'archivio di deposito ({versamento})",
                 protocollo=protocollo.segnatura)  # fmt: skip
    return versamento


@transaction.atomic
def richiama(fascicolo, utente, motivo):
    """Riporta un fascicolo dal deposito all'archivio corrente (resta chiuso)."""
    motivo = (motivo or "").strip()
    if len(motivo) < 5:
        raise OperazioneNonValida("Indicare il motivo del richiamo.")
    fascicolo = Fascicolo.objects.select_for_update().get(pk=fascicolo.pk)
    if not fascicolo.in_deposito:
        raise OperazioneNonValida("Il fascicolo non è nell'archivio di deposito.")
    versamento = fascicolo.versamento
    fascicolo.versamento = None
    fascicolo.modificato_da = utente
    fascicolo.save(update_fields=["versamento", "modificato_da", "modificato_il"])
    registra(Azione.MODIFICA, fascicolo, utente=utente,
             descrizione=f"Richiamato dall'archivio di deposito ({versamento})",
             motivo=motivo)  # fmt: skip
    return fascicolo


def prossimi(oggi=None, giorni=365):
    """Fascicoli chiusi che diventeranno versabili entro `giorni` (per la pagina del deposito)."""
    oggi = oggi or timezone.localdate()
    org = Organizzazione.corrente()
    limite = date.fromordinal(oggi.toordinal() + giorni)
    qs = (
        Fascicolo.objects.correnti()
        .filter(chiuso_il__isnull=False)
        .select_related("classificazione")
        .order_by("chiuso_il")
    )
    return [(f, s) for f in qs if oggi < (s := scadenza_tenuta(f, org)) <= limite]
