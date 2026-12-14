# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Pagine dei mandati di pagamento: elenco, emissione, scheda con PDF da firmare,
# *              copia firmata, pagamento, annullamento e mandato a posteriori di un'uscita.
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

from django.contrib import messages
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect
from django.views import View
from django.views.generic import DetailView, FormView, ListView

from apps.anagrafica.models import Soggetto
from apps.core.audit import Azione, registra
from apps.core.views import PermessoMixin

from . import mandati
from .forms import MandatoFirmatoForm, MandatoForm, PagamentoMandatoForm
from .models import Esercizio, Mandato, Movimento
from .servizi import OperazioneNonValida

STATI = {
    "da_firmare": ("Da firmare", {"annullato": False, "firmato_il__isnull": True}),
    "da_pagare": ("Firmati da pagare",
                  {"annullato": False, "firmato_il__isnull": False, "movimento__isnull": True}),
    "pagati": ("Pagati", {"annullato": False, "movimento__isnull": False}),
    "annullati": ("Annullati", {"annullato": True}),
}  # fmt: skip


def _errore(request, e):
    messages.error(request, " ".join(getattr(e, "messages", [str(e)])))


class MandatiView(PermessoMixin, ListView):
    permission_required = "tesoreria.view_mandato"
    template_name = "tesoreria/mandati.html"
    context_object_name = "mandati"
    paginate_by = 50

    def stato(self):
        return self.request.GET.get("stato") if self.request.GET.get("stato") in STATI else ""

    def get_queryset(self):
        q = Mandato.objects.select_related("voce__padre", "conto", "movimento__esercizio")
        if s := self.stato():
            q = q.filter(**STATI[s][1])
        return q

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        esercizio = Esercizio.objects.filter(stato="aperto").order_by("-anno").first()
        ctx.update(
            stati=[(k, v[0]) for k, v in STATI.items()],
            stato=self.stato(),
            attivi=mandati.attivi(),
            avvisi=mandati.avvisi_firme(),
            esercizio=esercizio,
            senza_mandato=mandati.uscite_senza_mandato(esercizio) if esercizio else [],
        )
        return ctx


class MandatoNuovoView(PermessoMixin, FormView):
    permission_required = "tesoreria.add_mandato"
    template_name = "tesoreria/mandato_modulo.html"
    form_class = MandatoForm

    def _beneficiario(self):
        pk = self.request.GET.get("soggetto") or self.request.POST.get("soggetto")
        return Soggetto.objects.filter(pk=pk).first() if str(pk or "").isdigit() else None

    def get_initial(self):
        iniziali = super().get_initial()
        if s := self._beneficiario():
            iniziali.update(nominativo=s.nome_completo, codice_fiscale=s.codice_fiscale or "")
        return iniziali

    def get_context_data(self, **kwargs):
        return super().get_context_data(
            beneficiario=self._beneficiario(), avvisi=mandati.avvisi_firme(), **kwargs
        )

    def form_valid(self, form):
        try:
            m = mandati.emetti(
                {**form.cleaned_data, "beneficiario": self._beneficiario()}, self.request.user
            )
        except OperazioneNonValida as e:
            form.add_error(None, " ".join(e.messages))
            return self.form_invalid(form)
        messages.success(self.request, f"Mandato n. {m.codice} emesso: stampalo e fallo firmare.")
        return redirect(m)


class MandatoView(PermessoMixin, DetailView):
    permission_required = "tesoreria.view_mandato"
    model = Mandato
    template_name = "tesoreria/mandato.html"
    context_object_name = "mandato"

    def get_queryset(self):
        return Mandato.objects.select_related("voce__padre", "conto", "movimento__esercizio",
                                              "beneficiario")  # fmt: skip

    def get_context_data(self, **kwargs):
        from apps.protocollo.firme_digitali import firmatari

        m = self.object
        firme = m.firma.get("firme", []) if m.firma else []
        return super().get_context_data(
            firmato_form=MandatoFirmatoForm(),
            pagamento_form=PagamentoMandatoForm(),
            firmatari_digitali=firmatari(m.firma) if firme else "",
            **kwargs,
        )


class MandatoPdfView(PermessoMixin, View):
    permission_required = "tesoreria.view_mandato"

    def get(self, request, pk):
        m = get_object_or_404(Mandato, pk=pk)
        registra(Azione.CONSULTAZIONE, m, descrizione=f"Mandato {m.codice} da firmare (PDF)")
        risposta = HttpResponse(mandati.pdf(m), content_type="application/pdf")
        risposta["Content-Disposition"] = f'inline; filename="mandato_{m.anno}_{m.numero:04d}.pdf"'
        return risposta


class MandatoFirmatoView(PermessoMixin, View):
    """GET: scarica la copia firmata; POST: la carica (permesso di modifica)."""

    def get_permission_required(self):
        if self.request.method == "POST":
            return ("tesoreria.change_mandato",)
        return ("tesoreria.view_mandato",)

    def get(self, request, pk):
        m = get_object_or_404(Mandato, pk=pk)
        if not m.firmato:
            raise Http404
        from apps.protocollo.servizi import tipo_file

        registra(Azione.CONSULTAZIONE, m, descrizione=f"Mandato {m.codice} firmato")
        r = FileResponse(m.firmato.open("rb"), as_attachment=True, filename=m.firmato_nome,
                         content_type=tipo_file(m.firmato_nome))  # fmt: skip
        r["Content-Security-Policy"] = "default-src 'none'; sandbox"
        return r

    def post(self, request, pk):
        m = get_object_or_404(Mandato, pk=pk)
        form = MandatoFirmatoForm(request.POST, request.FILES)
        if not form.is_valid():
            messages.error(request, "Scegliere il file del mandato firmato.")
            return redirect(m)
        try:
            mandati.carica_firmato(m, form.cleaned_data["file"], request.user,
                                   autografa=form.cleaned_data["autografa"])  # fmt: skip
        except OperazioneNonValida as e:
            _errore(request, e)
        else:
            messages.success(request, "Mandato firmato caricato.")
        return redirect(m)


class MandatoPagaView(PermessoMixin, View):
    permission_required = ("tesoreria.change_mandato", "tesoreria.add_movimento")
    http_method_names = ["post"]

    def post(self, request, pk):
        m = get_object_or_404(Mandato, pk=pk)
        form = PagamentoMandatoForm(request.POST, request.FILES)
        if not form.is_valid():
            messages.error(request, "Indicare la data del pagamento.")
            return redirect(m)
        try:
            m = mandati.paga(m, request.user, data=form.cleaned_data["data"],
                             giustificativo=form.cleaned_data.get("file"))  # fmt: skip
        except OperazioneNonValida as e:
            _errore(request, e)
        else:
            messages.success(
                request, f"Pagamento registrato in prima nota (n. {m.movimento.codice})."
            )
        return redirect(m)


class MandatoAnnullaView(PermessoMixin, View):
    permission_required = "tesoreria.change_mandato"
    http_method_names = ["post"]

    def post(self, request, pk):
        m = get_object_or_404(Mandato, pk=pk)
        try:
            mandati.annulla(m, request.user, request.POST.get("motivo", ""))
        except OperazioneNonValida as e:
            _errore(request, e)
        else:
            messages.success(request, f"Mandato n. {m.codice} annullato.")
        return redirect(m)


class MandatoPosterioriView(PermessoMixin, View):
    """Mandato a posteriori di un'uscita già registrata in prima nota."""

    permission_required = "tesoreria.add_mandato"
    http_method_names = ["post"]

    def post(self, request, pk):
        movimento = get_object_or_404(Movimento, pk=pk)
        try:
            m = mandati.a_posteriori(movimento, request.user)
        except OperazioneNonValida as e:
            _errore(request, e)
            return redirect(movimento)
        messages.success(request, f"Mandato a posteriori n. {m.codice}: stampalo e fallo firmare.")
        return redirect(m)
