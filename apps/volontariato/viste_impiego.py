# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Impiego dei DPI nei servizi: tipi di servizio, distribuzione e ritiro dei DPI
# *              con l'esito, resoconto del responsabile (anche in PDF). Le stesse operazioni
# *              si fanno dall'area personale del responsabile (apps/area).
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

from datetime import date

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views import View

from apps.core.models import Organizzazione
from apps.core.pdf import risposta_pdf
from apps.core.views import PermessoMixin
from apps.patrimonio import dpi
from apps.patrimonio.models import DistribuzioneDPI

from . import consumi, ordine, servizi
from .forms import DistribuzioneForm, ResocontoForm, TipoServizioForm
from .models import Resoconto, Servizio, TipoServizio

LETTURA = "volontariato.view_servizio"
GESTIONE = "volontariato.gestisci_volontariato"
CONFIGURAZIONE = "volontariato.change_impostazioni"
ERRORI = (servizi.OperazioneNonValida, ValidationError)


def _testo(e):
    return " ".join(e.messages) if isinstance(e, ValidationError) else str(e)


def contesto(servizio, *, utente=None, soggetto=None):
    """Dati della sezione «DPI e resoconto» per la scheda del servizio o l'area personale."""
    righe, conta = dpi.riepilogo_servizio(servizio)
    gestisce = servizi.puo_resocontare(servizio, utente=utente, soggetto=soggetto)
    puo_forzare = bool(utente and utente.has_perm("patrimonio.forza_dpi"))
    richiesti = dpi.richiesti_dal_servizio(servizio)
    for b in richiesti:
        b.stato_dpi, b.motivo_dpi, _ = dpi.stato_di(b)
        b.bloccato = b.stato_dpi in dpi.NON_CONSEGNABILI
        b.liberi = dpi.disponibili(b)
    try:
        resoconto = servizio.resoconto
    except Resoconto.DoesNotExist:
        resoconto = None
    aperto = servizio.stato == Servizio.Stato.PROGRAMMATO
    scorte = consumi.riepilogo(servizio) if consumi.attivo() else []
    scorte_registrabili = (consumi.attivo() and gestisce
                           and servizio.stato != Servizio.Stato.ANNULLATO)  # fmt: skip
    return {
        "scorte_righe": scorte, "scorte_registrabili": scorte_registrabili,
        "scorte_altre": _altre_scorte(servizio, scorte) if scorte_registrabili else [],
        "dpi_righe": [d for d in righe if not d.monouso],
        "dpi_individuali": [d for d in righe if not (d.collettivo or d.monouso)],
        "dpi_collettivi": [d for d in righe if d.collettivo],
        "dpi_consumati": [d for d in righe if d.monouso],
        "dpi_conta": conta, "dpi_richiesti": richiesti,
        "dpi_gestisce": gestisce, "dpi_distribuibile": gestisce and aperto,
        "ordine_gestisce": gestisce and aperto,
        "dpi_esiti": [e for e in DistribuzioneDPI.Esito.choices
                      if e[0] != DistribuzioneDPI.Esito.CONSUMATO],
        "form_distribuzione": DistribuzioneForm(servizio=servizio, puo_forzare=puo_forzare,
                                                prefix="dis") if gestisce and aperto else None,
        "resoconto": resoconto,
        "form_resoconto": ResocontoForm(instance=resoconto, prefix="res") if gestisce else None,
        "resoconto_scrivibile": gestisce and servizio.stato != Servizio.Stato.ANNULLATO
        and servizio.inizio <= timezone.now(),
    }  # fmt: skip


def _altre_scorte(servizio, righe):
    """Articoli in giacenza non ancora fra le righe: (valore «articolo:luogo», etichetta)."""
    from collections import defaultdict
    from decimal import Decimal

    from django.db.models import Q

    from apps.magazzino.servizi import giacenze_articolo

    gia = {r["articolo"].pk for r in righe}
    scelte = []
    for a in consumi.articoli().filter(Q(sezione__isnull=True) | Q(sezione=servizio.sezione)):
        if a.pk in gia:
            continue
        per_luogo = defaultdict(Decimal)
        for g in giacenze_articolo(a):
            per_luogo[g["luogo"]] += g["quantita"]
        scelte += [(f"{a.pk}:{lu.pk}", f"{a.nome} · {lu.nome} ({q:g} {a.get_unita_display()})")
                   for lu, q in per_luogo.items() if q > 0]  # fmt: skip
    return scelte


def _righe_consumo(servizio, dati):
    """Dal modulo «Registra i consumi»: [(articolo, luogo, quantità)]."""
    from decimal import Decimal, InvalidOperation

    from django.db.models import Q

    from apps.magazzino.models import Articolo, Luogo

    def numero(testo):
        try:
            q = Decimal((testo or "").replace(",", ".").strip() or "0")
        except InvalidOperation:
            raise servizi.OperazioneNonValida(f"Quantità non valida: «{testo}».") from None
        if q < 0:
            raise servizi.OperazioneNonValida("Le quantità non possono essere negative.")
        return q

    articoli = Articolo.objects.filter(Q(sezione__isnull=True) | Q(sezione=servizio.sezione))
    coppie = [(k[2:], dati.get(k), dati.get(f"l_{k[2:]}")) for k in dati if k.startswith("q_")]
    if (x := dati.get("x", "")) and ":" in x:
        coppie.append((x.split(":")[0], dati.get("xq"), x.split(":")[1]))
    righe = []
    for art, q, luogo in coppie:
        q = numero(q)
        if not q:
            continue
        if not (str(art).isdigit() and str(luogo or "").isdigit()):
            raise servizi.OperazioneNonValida("Scegli il luogo da cui è stato preso il materiale.")
        a = get_object_or_404(articoli, pk=art)
        righe.append((a, get_object_or_404(Luogo, pk=luogo, sezione_id=a.sezione_id), q))
    return righe


def esegui(servizio, azione, dati, *, utente=None, soggetto=None):
    """Esegue un'azione della sezione e restituisce i messaggi [(livello, testo)]. `utente` per la
    segreteria, `soggetto` per il responsabile dall'area personale."""
    if not servizi.puo_resocontare(servizio, utente=utente, soggetto=soggetto):
        raise Http404
    msg = []
    try:
        if azione == "distribuisci":
            form = DistribuzioneForm(dati, servizio=servizio, prefix="dis",
                                     puo_forzare=bool(utente and utente.has_perm(
                                         "patrimonio.forza_dpi")))  # fmt: skip
            if not form.is_valid():
                raise servizi.OperazioneNonValida("Scegli il partecipante e il DPI.")
            d, avviso = dpi.distribuisci(servizio, form.cleaned_data["bene"],
                                         form.cleaned_data["soggetto"],
                                         quantita=form.cleaned_data["quantita"], utente=utente,
                                         da_soggetto=soggetto,
                                         forza=form.cleaned_data.get("forza", ""))  # fmt: skip
            msg.append(("success", f"{d.bene.nome}{f' ×{d.quantita}' if d.quantita > 1 else ''} "
                                   f"a {d.soggetto.nome_completo}."))  # fmt: skip
            if d.motivo_forzatura:
                msg.append(("warning", f"Distribuzione forzata: {d.motivo_forzatura}."))
            if avviso:
                msg.append(("warning", avviso))
        elif azione == "tutti":
            fatte, avvisi = dpi.distribuisci_a_tutti(servizio, utente=utente, da_soggetto=soggetto)
            msg.append(("success" if fatte else "info", f"DPI distribuiti: {fatte}."))
            msg += [("warning", a) for a in avvisi]
        elif azione == "ritiro":
            fatti = 0
            for d in servizio.distribuzioni_dpi.filter(restituito_il__isnull=True):
                esito = dati.get(f"esito_{d.pk}", "")
                if not esito:
                    continue
                try:
                    qta = dati.get(f"qta_{d.pk}", "")
                    dpi.ritira(d, esito, quantita=int(qta) if qta.isdigit() else None,
                               note=dati.get(f"note_{d.pk}", ""), utente=utente,
                               da_soggetto=soggetto)  # fmt: skip
                    fatti += 1
                except ERRORI as e:
                    msg.append(("error", _testo(e)))
            if fatti:
                msg.append(("success", f"Restituzioni registrate: {fatti}."))
            elif not msg:
                msg.append(("info", "Indica l'esito dei DPI restituiti."))
        elif azione == "resoconto":
            servizi.salva_resoconto(servizio, dati.get("res-andamento", ""),
                                    dati.get("res-criticita", ""), utente=utente,
                                    soggetto=soggetto)  # fmt: skip
            msg.append(("success", "Resoconto salvato."))
        elif azione == "consumi":
            fatti = consumi.registra(servizio, _righe_consumo(servizio, dati), utente=utente,
                                     soggetto=soggetto)  # fmt: skip
            msg.append(("success", f"Consumi registrati nelle Scorte: {fatti}."))
        elif azione == "ordine":
            s = ordine.emetti(servizio, utente=utente, soggetto=soggetto)
            msg.append(("success", f"Ordine di servizio n. {s.codice_ordine} emesso: "
                                   "scaricalo e stampalo."))  # fmt: skip
        elif azione == "ordine_invia":
            invio, quanti, avvisi = ordine.invia(servizio, utente=utente, soggetto=soggetto)
            if invio:
                msg.append(("success", f"Ordine di servizio inviato a {quanti} persone."))
            msg += [("warning", a) for a in avvisi]
        else:
            raise Http404
    except ERRORI as e:
        msg.append(("error", _testo(e)))
    return msg


def mostra(request, msg):
    for livello, testo in msg:
        getattr(messages, livello)(request, testo)


class ImpiegoAzioneView(PermessoMixin, View):
    permission_required = GESTIONE
    http_method_names = ["post"]

    def post(self, request, pk, azione):
        from .views import _servizi

        s = get_object_or_404(_servizi(request.user), pk=pk)
        mostra(request, esegui(s, azione, request.POST, utente=request.user))
        return redirect(s.get_absolute_url() + "#dpi")


class OrdinePdfView(PermessoMixin, View):
    permission_required = LETTURA

    def get(self, request, pk):
        from .views import _servizi

        s = get_object_or_404(_servizi(request.user), pk=pk)
        return risposta_pdf("volontariato/pdf/ordine.html", ordine.dati(s), ordine.nome_file(s))


class ResocontoPdfView(PermessoMixin, View):
    permission_required = LETTURA

    def get(self, request, pk):
        from .views import _servizi

        s = get_object_or_404(_servizi(request.user), pk=pk)
        return risposta_pdf("volontariato/pdf/resoconto.html", dati_pdf(s),
                            f"resoconto_servizio_{s.pk}.pdf")  # fmt: skip


def dati_pdf(servizio):
    righe, conta = dpi.riepilogo_servizio(servizio)
    try:
        resoconto = servizio.resoconto
    except Resoconto.DoesNotExist:
        resoconto = None
    presenti = list(servizio.partecipazioni.filter(stato="presente").select_related("soggetto"))
    ore = {p.soggetto_id: p.ore for p in servizio.prestazioni.all()}
    for p in presenti:
        p.ore = ore.get(p.soggetto_id)
    iscritti = list(servizio.iscritti().select_related("soggetto"))
    return {
        "servizio": servizio, "resoconto": resoconto, "righe": righe, "conta": conta,
        "presenti": presenti, "iscritti": iscritti, "organizzazione": Organizzazione.corrente(),
        "consumo": consumi.riepilogo(servizio),
        "oggi": date.today(),
    }  # fmt: skip


class TipiServizioView(PermessoMixin, View):
    """Modelli di servizio; ?modifica=<id> per correggerne uno, ?da=<servizio> per crearne uno
    da un servizio già fatto."""

    permission_required = CONFIGURAZIONE

    def _istanza(self, request):
        pk = request.GET.get("modifica", "")
        return get_object_or_404(TipoServizio, pk=pk) if pk.isdigit() else None

    def get(self, request):
        istanza = self._istanza(request)
        iniziali = None
        if not istanza and (da := request.GET.get("da", "")).isdigit():
            from .views import _servizi

            iniziali = servizi.modello_da_servizio(get_object_or_404(_servizi(request.user), pk=da))
        return self._pagina(request, TipoServizioForm(instance=istanza, initial=iniziali), istanza)

    def post(self, request):
        istanza = self._istanza(request)
        form = TipoServizioForm(request.POST, instance=istanza)
        if form.is_valid():
            tipo = servizi.salva_tipo_servizio(form, request.user)
            messages.success(request, f"Modello «{tipo}» salvato.")
            return redirect("volontariato:tipi_servizio")
        return self._pagina(request, form, istanza)

    def _pagina(self, request, form, istanza):
        tipi = TipoServizio.objects.prefetch_related("dpi_richiesti", "qualifiche_richieste")
        return render(request, "volontariato/tipi_servizio.html",
                      {"tipi": tipi, "form": form, "istanza": istanza})  # fmt: skip
