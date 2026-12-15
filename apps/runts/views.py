# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Viste della pratica RUNTS: requisiti, statuto, fascicolo, iscrizione e scadenze
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

from datetime import date

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views import View

from apps.core.models import Organizzazione
from apps.core.pdf import risposta_pdf
from apps.core.views import PermessoMixin

from . import servizi
from .forms import DocumentoForm, PraticaForm, VariazioneForm
from .models import CLAUSOLE, Documento, Variazione

LETTURA = "runts.view_pratica"
GESTIONE = "runts.change_pratica"


def _contesto():
    p = servizi.pratica()
    return {"p": p, "requisiti": servizi.requisiti(p), "documenti": p.documenti.all(),
            "variazioni": p.variazioni.all(), "scadenze": servizi.scadenze(p),
            "oggi": date.today()}  # fmt: skip


class PraticaView(PermessoMixin, View):
    permission_required = LETTURA

    def get(self, request):
        ctx = _contesto()
        p = ctx["p"]
        ctx["clausole"] = [(k, e, n, p.statuto.get(k, False)) for k, e, n in CLAUSOLE]
        ctx["form_documento"] = DocumentoForm()
        ctx["form_variazione"] = VariazioneForm()
        ctx["mancano"] = sum(1 for r in ctx["requisiti"] if r["esito"] == servizi.NO)
        return render(request, "runts/pratica.html", ctx)


class ModificaView(PermessoMixin, View):
    permission_required = GESTIONE

    def get(self, request):
        form = PraticaForm(instance=servizi.pratica(), utente=request.user)
        return render(request, "runts/modifica.html", {"form": form})

    def post(self, request):
        form = PraticaForm(request.POST, instance=servizi.pratica(), utente=request.user)
        if form.is_valid():
            try:
                servizi.salva(form, request.user)
            except ValidationError as e:
                form.add_error(None, e)
            else:
                messages.success(request, "Pratica salvata.")
                return redirect("runts:pratica")
        return render(request, "runts/modifica.html", {"form": form})


class AzioneView(PermessoMixin, View):
    permission_required = GESTIONE
    http_method_names = ["post"]
    AZIONI = {"statuto", "documento", "togli_documento", "variazione", "comunicata"}

    def post(self, request):
        azione = request.POST.get("azione")
        if azione not in self.AZIONI:
            messages.error(request, "Azione non valida.")
            return redirect("runts:pratica")
        try:
            getattr(self, f"_{azione}")(request, servizi.pratica())
        except ValidationError as e:
            for m in e.messages:
                messages.error(request, m)
        return redirect("runts:pratica")

    def _statuto(self, request, p):
        servizi.salva_statuto(p, request.POST.getlist("clausola"), request.user)
        messages.success(request, "Controllo dello statuto salvato.")

    def _documento(self, request, p):
        form = DocumentoForm(request.POST, request.FILES)
        if not form.is_valid():
            raise ValidationError("Scegliere tipo e file del documento.")
        servizi.aggiungi_documento(p, request.user, **form.cleaned_data)
        messages.success(request, "Documento aggiunto al fascicolo.")

    def _togli_documento(self, request, p):
        servizi.togli_documento(get_object_or_404(Documento, pk=request.POST.get("documento")),
                                request.user)  # fmt: skip
        messages.success(request, "Documento tolto dal fascicolo.")

    def _variazione(self, request, p):
        form = VariazioneForm(request.POST)
        if not form.is_valid():
            raise ValidationError("Indicare data e descrizione della variazione.")
        servizi.aggiungi_variazione(p, request.user, **form.cleaned_data)
        messages.success(request, "Variazione registrata: va comunicata entro 30 giorni.")

    def _comunicata(self, request, p):
        v = get_object_or_404(Variazione, pk=request.POST.get("variazione"))
        servizi.comunica_variazione(v, request.user, date.today())
        messages.success(request, "Variazione segnata come comunicata.")


class DocumentoView(PermessoMixin, View):
    permission_required = LETTURA

    def get(self, request, pk):
        from apps.protocollo.servizi import tipo_file

        d = get_object_or_404(Documento, pk=pk)
        r = FileResponse(d.file.open("rb"), as_attachment=True, filename=d.nome_originale,
                         content_type=tipo_file(d.nome_originale))  # fmt: skip
        r["Content-Security-Policy"] = "default-src 'none'; sandbox"
        return r


class PdfView(PermessoMixin, View):
    permission_required = LETTURA
    DOCUMENTI = {"cariche": "runts/pdf/cariche.html", "requisiti": "runts/pdf/requisiti.html"}

    def get(self, request, documento):
        if documento not in self.DOCUMENTI:
            raise Http404
        ctx = {**_contesto(), "cariche": servizi.elenco_cariche(), "clausole_pdf": CLAUSOLE,
               "organizzazione": Organizzazione.corrente()}  # fmt: skip
        return risposta_pdf(self.DOCUMENTI[documento], ctx, f"runts_{documento}.pdf")
