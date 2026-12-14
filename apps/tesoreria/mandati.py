# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Mandati di pagamento con doppia firma congiunta: emissione numerata (sequenza
# *              annuale «mandato_pagamento»), PDF da firmare, copia firmata (firme digitali
# *              verificate o scansione firmata a mano), pagamento in prima nota, mandato a
# *              posteriori per le spese già pagate (es. fuori sede) e annullamento.
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

from datetime import date

from django.db import transaction
from django.utils import timezone

from apps.core.audit import Azione, registra
from apps.core.models import Organizzazione
from apps.core.numerazione import prossimo_numero

from .models import Conto, Mandato, Movimento
from .servizi import OperazioneNonValida, registra_movimento

SEQ_MANDATO = "mandato_pagamento"  # annuale
AMBITO_FIRMA = "contabili"  # le deleghe di firma che valgono per i mandati


def attivi():
    """L'associazione autorizza i pagamenti con i mandati (Sistema → Organizzazione)."""
    return Organizzazione.corrente().mandati_pagamento


def ruoli_firma():
    org = Organizzazione.corrente()
    return org.mandato_firma_1 or "presidente", org.mandato_firma_2 or "tesoriere|segretario"


def firme_attese(giorno=None):
    """Le due firme del mandato alla data indicata (deleghe di firma contabili comprese)."""
    from apps.organi import firme

    return firme.firme(*ruoli_firma(), giorno=giorno, immagini=False, ambito=AMBITO_FIRMA)


def _descrivi_firmatari(giorno):
    elenco = firme_attese(giorno)
    return " e ".join(f"{f.qualifica} {f.nome}".strip() for f in elenco)[:255]


def avvisi_firme(giorno=None):
    """Perché la doppia firma potrebbe non essere possibile (cariche vacanti o una persona sola)."""
    elenco = firme_attese(giorno)
    avvisi = [f"Manca chi firma come «{f.qualifica}»." for f in elenco if not f.nome]
    persone = {f.soggetto_id or f.nome for f in elenco if f.nome}
    if len(elenco) < 2 or (len(persone) < 2 and not avvisi):
        avvisi.append("Le due firme sono della stessa persona: indicare chi firma per secondo "
                      "(Sistema → Organizzazione) o una delega di firma.")  # fmt: skip
    return avvisi


def _controlla(dati):
    if not dati.get("importo") or dati["importo"] <= 0:
        raise OperazioneNonValida("L'importo deve essere maggiore di zero.")
    if not (dati.get("nominativo") or "").strip():
        raise OperazioneNonValida("Indicare il beneficiario.")
    if not (dati.get("causale") or "").strip():
        raise OperazioneNonValida("Indicare la causale.")
    voce = dati.get("voce")
    if voce is None or voce.tipo != "uscita":
        raise OperazioneNonValida("Scegliere una voce di uscita del rendiconto.")
    conto = dati.get("conto")
    if conto is None or not conto.attivo:
        raise OperazioneNonValida("Scegliere il conto da cui pagare.")


@transaction.atomic
def emetti(dati, utente):
    """Mandato da firmare. `dati`: data, beneficiario (Soggetto o None), nominativo,
    codice_fiscale, importo, modalita, riferimento, causale, documento, voce, conto."""
    dati = dict(dati)
    beneficiario = dati.get("beneficiario")
    if beneficiario is not None:
        dati["nominativo"] = dati.get("nominativo") or beneficiario.nome_completo
        dati["codice_fiscale"] = dati.get("codice_fiscale") or (beneficiario.codice_fiscale or "")
    _controlla(dati)
    giorno = dati["data"]
    m = Mandato(
        **dati,
        anno=giorno.year,
        numero=prossimo_numero(SEQ_MANDATO, giorno.year),
        firmatari=_descrivi_firmatari(giorno),
        creato_da=utente,
        modificato_da=utente,
    )
    m.save()
    registra(Azione.CREAZIONE, m, utente=utente, importo=str(m.importo),
             beneficiario=m.nominativo, firmatari=m.firmatari)  # fmt: skip
    return m


@transaction.atomic
def a_posteriori(movimento, utente):
    """Mandato per un'uscita già pagata (spese fuori sede, urgenze): si emette oggi e si firma
    dopo, con lo stesso importo, voce e conto del movimento."""
    movimento = Movimento.objects.select_for_update().get(pk=movimento.pk)
    if movimento.tipo != Movimento.Tipo.USCITA:
        raise OperazioneNonValida("Il mandato si emette solo per le uscite.")
    if movimento.annullato:
        raise OperazioneNonValida("Il movimento è annullato.")
    if Mandato.objects.filter(movimento=movimento).exists():
        raise OperazioneNonValida("Il movimento ha già un mandato.")
    oggi = date.today()
    m = Mandato(
        data=oggi,
        anno=oggi.year,
        numero=prossimo_numero(SEQ_MANDATO, oggi.year),
        beneficiario=movimento.controparte,
        nominativo=(movimento.controparte_testo or movimento.descrizione)[:200],
        codice_fiscale=(movimento.controparte.codice_fiscale or "")
        if movimento.controparte
        else "",
        importo=movimento.importo,
        modalita="contanti" if movimento.conto.e_cassa else "bonifico",
        causale=movimento.descrizione,
        documento=movimento.documento,
        voce=movimento.voce,
        conto=movimento.conto,
        a_posteriori=True,
        movimento=movimento,
        firmatari=_descrivi_firmatari(oggi),
        creato_da=utente,
        modificato_da=utente,
    )
    m.save()
    registra(Azione.CREAZIONE, m, utente=utente, importo=str(m.importo), a_posteriori=True,
             movimento=movimento.codice)  # fmt: skip
    return m


def pdf(mandato):
    from apps.core.pdf import genera_pdf

    return genera_pdf("tesoreria/pdf/mandato.html", contesto_pdf(mandato))


def contesto_pdf(mandato):
    return {
        "mandato": mandato,
        "organizzazione": Organizzazione.corrente(),
        "ruoli": ruoli_firma(),
        "in_lettere": in_lettere(mandato.importo),
    }


_UNITA = ["", "uno", "due", "tre", "quattro", "cinque", "sei", "sette", "otto", "nove", "dieci",
          "undici", "dodici", "tredici", "quattordici", "quindici", "sedici", "diciassette",
          "diciotto", "diciannove"]  # fmt: skip
_DECINE = ["", "", "venti", "trenta", "quaranta", "cinquanta", "sessanta", "settanta", "ottanta",
           "novanta"]  # fmt: skip


def _fino_a_mille(n):
    centinaia, resto = divmod(n, 100)
    testo = "" if not centinaia else ("cento" if centinaia == 1 else _UNITA[centinaia] + "cento")
    if resto < 20:
        parte = _UNITA[resto]
    else:
        decine, unita = divmod(resto, 10)
        parte = _DECINE[decine]
        if unita in (1, 8):  # ventuno, ventotto
            parte = parte[:-1]
        parte += _UNITA[unita]
    if testo and parte.startswith("o"):  # centotto, centottanta
        testo = testo[:-1]
    return testo + parte


def _intero_in_lettere(n):
    if n == 0:
        return "zero"
    parti = []
    scale = ((10**9, "unmiliardo", "miliardi"), (10**6, "unmilione", "milioni"),
             (1000, "mille", "mila"))  # fmt: skip
    for valore, singolare, plurale in scale:
        quanti, n = divmod(n, valore)
        if quanti == 1:
            parti.append(singolare)
        elif quanti:
            parti.append(_intero_in_lettere(quanti) + plurale)
    parti.append(_fino_a_mille(n))
    testo = "".join(parti)
    return testo[:-3] + "tré" if testo.endswith("tre") and testo != "tre" else testo


def in_lettere(importo):
    """«centoventitré/45»: l'importo in lettere come negli assegni e nei mandati."""
    centesimi = int((importo * 100).quantize(1))
    euro, cent = divmod(centesimi, 100)
    return f"{_intero_in_lettere(euro)}/{cent:02d}"


def _firme_digitali(file, nome):
    from apps.protocollo import firme_digitali

    file.seek(0)
    dati = file.read()
    file.seek(0)
    esito = firme_digitali.verifica(dati, nome)
    if not esito or esito["esito"] == firme_digitali.ILLEGGIBILE:
        raise OperazioneNonValida(
            (esito or {}).get("messaggio")
            or "Il file non porta firme digitali (PDF firmato o .p7m). Se è la scansione del "
            "mandato firmato a mano, indicarlo."
        )
    if any(not f["integra"] for f in esito["firme"]):
        raise OperazioneNonValida(esito["messaggio"])
    persone = {(f.get("codice_fiscale") or f.get("firmatario") or "").upper()
               for f in esito["firme"] if not f.get("sigillo")}  # fmt: skip
    if len(persone) < 2:
        raise OperazioneNonValida(
            "Il mandato richiede la doppia firma congiunta: il file ne porta "
            f"{'una sola' if persone else 'nessuna'} ({firme_digitali.firmatari(esito) or '-'})."
        )
    return esito


@transaction.atomic
def carica_firmato(mandato, file, utente, *, autografa=False):
    """La copia firmata da entrambi: PDF con due firme digitali integre (o .p7m), oppure la
    scansione del mandato firmato a mano (`autografa`, confermata da chi carica)."""
    from apps.protocollo.servizi import controlla_file, impronta_file, nome_file_sicuro

    m = Mandato.objects.select_for_update().get(pk=mandato.pk)
    if m.annullato:
        raise OperazioneNonValida("Il mandato è annullato.")
    if m.firmato_il:
        raise OperazioneNonValida("Il mandato firmato è già stato caricato.")
    nome = nome_file_sicuro(getattr(file, "name", "") or f"mandato_{m.anno}_{m.numero}.pdf")
    controlla_file(nome, file.size)
    esito = {"autografa": True} if autografa else _firme_digitali(file, nome)
    m.impronta = impronta_file(file)
    m.firmato_nome = nome
    m.firmato.save(nome, file, save=False)
    m.firmato_il = timezone.now()
    m.firma = esito
    m.modificato_da = utente
    m.save()
    from apps.protocollo.firme_digitali import firmatari

    registra(Azione.MODIFICA, m, utente=utente,
             descrizione="Caricato il mandato firmato" + (" a mano" if autografa else ""),
             documento=nome, firmatari="" if autografa else firmatari(esito))  # fmt: skip
    return m


@transaction.atomic
def paga(mandato, utente, *, data, giustificativo=None):
    """Pagamento del mandato firmato: uscita in prima nota (basta una firma per il pagamento)."""
    m = Mandato.objects.select_for_update().get(pk=mandato.pk)
    if m.annullato:
        raise OperazioneNonValida("Il mandato è annullato.")
    if m.movimento_id:
        raise OperazioneNonValida("Il mandato è già pagato.")
    if not m.firmato_il:
        raise OperazioneNonValida("Prima del pagamento serve il mandato firmato da entrambi.")
    if data < m.data:
        raise OperazioneNonValida("Il pagamento non può precedere il mandato.")
    if not Conto.objects.filter(pk=m.conto_id, attivo=True).exists():
        raise OperazioneNonValida("Il conto del mandato non è più attivo.")
    documento = f"mandato n. {m.codice}" + (f" - {m.documento}" if m.documento else "")
    m.movimento = registra_movimento({
        "data": data, "tipo": Movimento.Tipo.USCITA, "conto": m.conto, "importo": m.importo,
        "voce": m.voce, "descrizione": m.causale[:255], "controparte": m.beneficiario,
        "controparte_testo": m.nominativo[:200], "documento": documento[:100],
    }, utente, giustificativo=giustificativo)  # fmt: skip
    m.modificato_da = utente
    m.save(update_fields=["movimento", "modificato_da", "modificato_il"])
    registra(Azione.MODIFICA, m, utente=utente, descrizione="Mandato pagato",
             movimento=m.movimento.codice, data=str(data))  # fmt: skip
    return m


@transaction.atomic
def annulla(mandato, utente, motivo):
    if not (motivo or "").strip():
        raise OperazioneNonValida("Indicare il motivo dell'annullamento.")
    m = (
        Mandato.objects.select_for_update(of=("self",))
        .select_related("movimento")
        .get(pk=mandato.pk)
    )
    if m.annullato:
        raise OperazioneNonValida("Il mandato è già annullato.")
    pagato = m.movimento_id and not m.movimento.annullato
    if pagato and not m.a_posteriori:
        raise OperazioneNonValida(
            f"Il mandato è pagato: annullare prima il movimento n. {m.movimento.codice} "
            "in prima nota."
        )
    dettagli = {}
    if m.a_posteriori and m.movimento_id:
        # l'uscita torna fra quelle senza mandato: se ne potrà emettere uno corretto
        dettagli["movimento"] = m.movimento.codice
        m.movimento = None
    m.annullato = True
    m.motivo_annullamento = motivo.strip()[:255]
    m.modificato_da = utente
    m.save()
    registra(Azione.ANNULLAMENTO, m, utente=utente, motivo=m.motivo_annullamento, **dettagli)
    return m


def uscite_senza_mandato(esercizio):
    """Uscite valide dell'esercizio non autorizzate da un mandato (né a posteriori)."""
    return (
        Movimento.objects.validi()
        .filter(esercizio=esercizio, tipo=Movimento.Tipo.USCITA, mandato__isnull=True)
        .select_related("conto", "voce__padre")
        .order_by("data", "numero")
    )


def da_firmare():
    return Mandato.objects.filter(annullato=False, firmato_il__isnull=True)


def da_pagare():
    return Mandato.objects.filter(annullato=False, firmato_il__isnull=False, movimento__isnull=True)
