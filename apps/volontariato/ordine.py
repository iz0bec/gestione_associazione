"""
******************************************************
* Progetto:    Gestione Associazione
* Autore:      Bartolomeo Santoro aka IZ0BEC
* Email:       info@iz0bec.info
* Descrizione: Ordine di servizio: riepilogo in PDF di dove, quando, chi e con cosa (DPI,
*              attrezzature collettive, materiale di consumo) con le note di servizio;
*              numerazione annuale, emissione e invio ai partecipanti da parte della segreteria
*              o del responsabile del servizio
* Licenza:     CC0 1.0 Universal (pubblico dominio)
* SPDX-License-Identifier: CC0-1.0
******************************************************
"""

from datetime import date

from django.db import transaction
from django.utils import timezone

from apps.core.audit import Azione, registra
from apps.core.models import Organizzazione
from apps.core.numerazione import prossimo_numero

from .models import Servizio
from .servizi import OperazioneNonValida, puo_resocontare

SEQUENZA = "ordine_servizio"
ORIGINE = "ordine_servizio"


def materiale_di_consumo(servizio):
    """Il materiale delle scorte già scaricato per il servizio, per articolo (se il modulo
    Scorte è acceso)."""
    from apps.core import moduli

    if "magazzino" in moduli.spenti():
        return []
    from apps.magazzino.servizi import validi

    righe = {}
    for m in validi().filter(servizio=servizio).select_related("articolo", "luogo"):
        r = righe.setdefault(
            m.articolo_id, {"articolo": m.articolo, "quantita": 0, "luoghi": set()}
        )
        r["quantita"] -= m.segno * m.quantita
        r["luoghi"].add(m.luogo.nome)
    return [
        {**r, "luoghi": ", ".join(sorted(r["luoghi"]))}
        for r in sorted(righe.values(), key=lambda r: r["articolo"].nome)
        if r["quantita"]
    ]


def dati(servizio):
    """Contesto del PDF: il servizio, chi c'è e con cosa."""
    from apps.patrimonio import dpi

    beni = dpi.richiesti_dal_servizio(servizio)
    iscritti = list(servizio.iscritti().select_related("soggetto")
                    .order_by("soggetto__cognome", "soggetto__nome"))  # fmt: skip
    return {
        "servizio": servizio,
        "iscritti": iscritti,
        "dpi_individuali": [b for b in beni if not (b.collettivo or b.monouso)],
        "dpi_collettivi": [b for b in beni if b.collettivo],
        "dpi_monouso": [b for b in beni if b.monouso],
        "qualifiche": list(servizio.qualifiche_richieste.all()),
        "consumo": materiale_di_consumo(servizio),
        "organizzazione": Organizzazione.corrente(),
        "oggi": date.today(),
    }


def pdf(servizio):
    from apps.core.pdf import genera_pdf

    return genera_pdf("volontariato/pdf/ordine.html", dati(servizio))


def nome_file(servizio):
    if servizio.ordine_numero:
        return f"ordine_servizio_{servizio.ordine_anno}_{servizio.ordine_numero:04d}.pdf"
    return f"ordine_servizio_bozza_{servizio.pk}.pdf"


def _controlla(servizio, utente, soggetto):
    if not puo_resocontare(servizio, utente=utente, soggetto=soggetto):
        raise OperazioneNonValida("Solo il responsabile del servizio o la segreteria.")
    if servizio.stato != Servizio.Stato.PROGRAMMATO:
        raise OperazioneNonValida("L'ordine si emette per un servizio ancora da svolgere.")


@transaction.atomic
def emetti(servizio, *, utente=None, soggetto=None):
    """Assegna il numero (sequenza annuale dell'anno del servizio) la prima volta; le volte
    successive aggiorna solo la data di emissione: il numero non cambia."""
    servizio = Servizio.objects.select_for_update().get(pk=servizio.pk)
    _controlla(servizio, utente, soggetto)
    if not servizio.ordine_numero:
        servizio.ordine_anno = timezone.localtime(servizio.inizio).year
        servizio.ordine_numero = prossimo_numero(SEQUENZA, servizio.ordine_anno)
    servizio.ordine_emesso_il = timezone.now()
    servizio.ordine_emesso_da = utente
    servizio.save(update_fields=["ordine_anno", "ordine_numero", "ordine_emesso_il",
                                 "ordine_emesso_da"])  # fmt: skip
    registra(Azione.MODIFICA, servizio, utente=utente, ordine=servizio.codice_ordine,
             da_responsabile=bool(soggetto))  # fmt: skip
    return servizio


@transaction.atomic
def invia(servizio, *, utente=None, soggetto=None):
    """Emette l'ordine e lo invia per email, in allegato, agli iscritti e al responsabile.
    Restituisce l'invio (in coda) e il numero di destinatari raggiungibili."""
    from apps.comunicazioni import servizi as comunicazioni
    from apps.comunicazioni.models import Finalita

    servizio = emetti(servizio, utente=utente, soggetto=soggetto)
    persone = {p.soggetto_id: p.soggetto for p in servizio.iscritti().select_related("soggetto")}
    if servizio.responsabile_id:
        persone.setdefault(servizio.responsabile_id, servizio.responsabile)
    if not persone:
        raise OperazioneNonValida("Nessun iscritto a cui inviare l'ordine di servizio.")
    inizio = timezone.localtime(servizio.inizio)
    corpo = (
        f"{{{{ saluto }}}} {{{{ nome }}}},\n\n"
        f"in allegato l'ordine di servizio n. {servizio.codice_ordine} per «{servizio.titolo}» "
        f"di {inizio:%d/%m/%Y} alle {inizio:%H:%M}"
        f"{f', {servizio.luogo}' if servizio.luogo else ''}: luogo, orari, partecipanti, "
        "dotazioni e note di servizio.\n\n"
        f"{f'Responsabile del servizio: {servizio.responsabile.nome_completo}.' if servizio.responsabile_id else ''}"  # noqa: E501
        "\n\n{{ organizzazione }}"
    )
    try:
        invio = comunicazioni.crea_invio(
            utente, oggetto=f"Ordine di servizio n. {servizio.codice_ordine} – {servizio.titolo}",
            corpo=corpo, finalita=Finalita.ISTITUZIONALE, soggetti=list(persone.values()),
            allegati=[(nome_file(servizio), pdf(servizio))], origine=ORIGINE,
            origine_id=servizio.pk,
        )  # fmt: skip
        invio = comunicazioni.conferma(invio, utente)
    except comunicazioni.OperazioneNonValida as e:
        raise OperazioneNonValida(" ".join(e.messages)) from None
    Servizio.objects.filter(pk=servizio.pk).update(ordine_inviato_il=timezone.now())
    return invio, invio.destinatari.exclude(stato="escluso").count()
