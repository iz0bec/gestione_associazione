# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Viste del cinque per mille: elenco dei contributi, scheda con spese imputate,
# *              scadenze e controlli, relazione guidata, PDF; pagina pubblica facoltativa
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

from datetime import date

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.decorators import method_decorator
from django.views import View
from django.views.decorators.cache import never_cache
from django.views.generic import CreateView, ListView, TemplateView, UpdateView

from apps.core.models import Organizzazione
from apps.core.pdf import risposta_pdf
from apps.core.views import PermessoMixin

from . import servizi
from .forms import ContributoForm, RelazioneForm
from .models import MACROVOCI, Contributo, Imputazione

LETTURA = "cinquepermille.view_contributo"
GESTIONE = "cinquepermille.change_contributo"
DOCUMENTI = {
    "rendiconto": ("cinquepermille/pdf/rendiconto.html", "rendiconto_e_relazione"),
    "giustificativi": ("cinquepermille/pdf/giustificativi.html", "elenco_giustificativi"),
    "accantonamento": ("cinquepermille/pdf/accantonamento.html", "rendiconto_accantonamento"),
}


def _errore(request, e):
    for m in getattr(e, "messages", [str(e)]):
        messages.error(request, m)


class ElencoView(PermessoMixin, ListView):
    permission_required = LETTURA
    model = Contributo
    template_name = "cinquepermille/elenco.html"
    context_object_name = "contributi"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        for c in ctx["contributi"]:
            c.dati = servizi.rendiconto(c)
            c.avvisi = servizi.controlli(c, c.dati)
        return ctx


class _FormMixin:
    model = Contributo
    form_class = ContributoForm
    template_name = "cinquepermille/modulo.html"

    def form_valid(self, form):
        try:
            self.object = servizi.salva_contributo(form, self.request.user)
        except ValidationError as e:
            form.add_error(None, e)
            return self.form_invalid(form)
        messages.success(self.request, "Contributo salvato.")
        return redirect(self.object)


class NuovoView(PermessoMixin, _FormMixin, CreateView):
    permission_required = "cinquepermille.add_contributo"

    def get_initial(self):
        return {"anno": date.today().year - 2, "data_percezione": date.today()}


class ModificaView(PermessoMixin, _FormMixin, UpdateView):
    permission_required = GESTIONE


class ContributoView(PermessoMixin, View):
    permission_required = LETTURA

    def get(self, request, pk):
        c = get_object_or_404(Contributo.objects.select_related("movimento", "delibera",
                                                                "protocollo"), pk=pk)  # fmt: skip
        dati = servizi.rendiconto(c)
        inizio, fine = servizi.periodo(c)
        ctx = {"c": c, **dati, "avvisi": servizi.controlli(c, dati),
               "scadenze": servizi.scadenze(c), "inizio": inizio, "fine": fine,
               "fine_fondo": servizi.fine_accantonamento(c), "macrovoci": MACROVOCI,
               "dicitura": servizi.DICITURA.format(anno=c.anno), "oggi": date.today()}  # fmt: skip
        if request.user.has_perm(GESTIONE):
            ctx["candidati"] = servizi.candidati(c)
        return render(request, "cinquepermille/contributo.html", ctx)


class RelazioneView(PermessoMixin, View):
    permission_required = GESTIONE

    def get(self, request, pk):
        c = get_object_or_404(Contributo, pk=pk)
        return render(request, "cinquepermille/relazione.html",
                      {"c": c, "form": RelazioneForm(contributo=c)})  # fmt: skip

    def post(self, request, pk):
        c = get_object_or_404(Contributo, pk=pk)
        form = RelazioneForm(request.POST, contributo=c)
        if not form.is_valid():
            return render(request, "cinquepermille/relazione.html", {"c": c, "form": form})
        d = form.cleaned_data
        c.relazione = {k: d[f"m_{k}"].strip() for k, _ in MACROVOCI if d[f"m_{k}"].strip()}
        c.relazione_generale = d["generale"].strip()
        c.relazione_accantonamento = d["accantonamento"].strip()
        c.modificato_da = request.user
        c.save(update_fields=["relazione", "relazione_generale", "relazione_accantonamento",
                              "modificato_da", "modificato_il"])  # fmt: skip
        servizi.registra(servizi.Azione.MODIFICA, c, utente=request.user, relazione=True)
        messages.success(request, "Relazione salvata.")
        return redirect(c)


class AzioneView(PermessoMixin, View):
    permission_required = GESTIONE
    http_method_names = ["post"]
    AZIONI = {"imputa", "togli", "redatto", "segna"}

    def post(self, request, pk):
        c = get_object_or_404(Contributo, pk=pk)
        azione = request.POST.get("azione")
        if azione not in self.AZIONI:
            messages.error(request, "Azione non valida.")
            return redirect(c)
        try:
            getattr(self, f"_{azione}")(request, c)
        except ValidationError as e:
            _errore(request, e)
        return redirect(c)

    def _imputa(self, request, c):
        from decimal import Decimal, InvalidOperation

        from apps.tesoreria.models import Movimento

        m = get_object_or_404(Movimento, pk=request.POST.get("movimento"))
        testo = (request.POST.get("importo") or "").replace(",", ".").strip()
        try:
            importo = Decimal(testo) if testo else None
        except InvalidOperation:
            raise ValidationError("Importo non valido.") from None
        servizi.imputa(c, request.user, movimento=m, macrovoce=request.POST.get("macrovoce"),
                       importo=importo, descrizione=request.POST.get("descrizione", "")[:255],
                       da_accantonamento=bool(request.POST.get("da_accantonamento")))  # fmt: skip
        messages.success(request, f"Spesa {m.codice} imputata.")

    def _togli(self, request, c):
        servizi.togli(get_object_or_404(Imputazione, pk=request.POST.get("imputazione"),
                                        contributo=c), request.user)  # fmt: skip
        messages.success(request, "Spesa tolta dal rendiconto (la prima nota non cambia).")

    def _redatto(self, request, c):
        protocolla = bool(request.POST.get("protocolla")) and request.user.has_perm(
            "protocollo.add_protocollo"
        )
        servizi.segna_redatto(c, request.user, protocolla=protocolla)
        messages.success(request, "Rendiconto segnato come redatto.")

    def _segna(self, request, c):
        try:
            giorno = date.fromisoformat(request.POST.get("giorno", ""))
        except ValueError:
            raise ValidationError("Data non valida.") from None
        servizi.segna(c, request.user, campo=request.POST.get("campo"), giorno=giorno,
                      indirizzo=request.POST.get("indirizzo", "").strip()[:200])  # fmt: skip
        messages.success(request, "Adempimento registrato.")


class PdfView(PermessoMixin, View):
    permission_required = LETTURA

    def get(self, request, pk, documento):
        if documento not in DOCUMENTI:
            raise Http404
        c = get_object_or_404(Contributo, pk=pk)
        template, nome = DOCUMENTI[documento]
        return risposta_pdf(template, servizi.contesto_pdf(c), f"{nome}_5x1000_{c.anno}.pdf")


@method_decorator(never_cache, name="dispatch")
class PubblicaView(TemplateView):
    """Pagina pubblica: contributi ricevuti, spese per macrovoce e relazione (se scelto)."""

    template_name = "cinquepermille/pubblica.html"

    def get_context_data(self, **kwargs):
        if not servizi.attivo():
            raise Http404
        ctx = super().get_context_data(**kwargs)
        contributi = list(Contributo.objects.filter(pubblico=True))
        for c in contributi:
            c.dati = servizi.rendiconto(c)
            c.relazioni = [(e, c.relazione.get(k, "")) for k, e in MACROVOCI if c.relazione.get(k)]
        ctx["contributi"] = contributi
        ctx["organizzazione"] = Organizzazione.corrente()
        return ctx
