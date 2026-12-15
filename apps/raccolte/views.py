# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Viste delle raccolte fondi: elenco per anno con i controlli, scheda con
# *              attribuzione dei movimenti, beni in natura, rendiconto, chiusura e PDF
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

from datetime import date

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.shortcuts import get_object_or_404, redirect, render
from django.views import View
from django.views.generic import CreateView, UpdateView

from apps.core.pdf import risposta_pdf
from apps.core.views import PermessoMixin

from . import servizi
from .forms import NaturaForm, RaccoltaForm
from .models import ONERI, PROVENTI, Raccolta, Riga

LETTURA = "raccolte.view_raccolta"
GESTIONE = "raccolte.change_raccolta"
AZIONI = {"attribuisci", "natura", "togli", "voce", "chiudi", "riapri"}


def _errore(request, e):
    for m in getattr(e, "messages", [str(e)]):
        messages.error(request, m)


class ElencoView(PermessoMixin, View):
    permission_required = LETTURA

    def get(self, request):
        anni = sorted({r.dal.year for r in Raccolta.objects.only("dal")} | {date.today().year},
                      reverse=True)  # fmt: skip
        try:
            anno = int(request.GET.get("anno") or date.today().year)
        except ValueError:
            anno = date.today().year
        raccolte = list(
            Raccolta.objects.filter(dal__year=anno).select_related("evento", "progetto")
        )
        for r in raccolte:
            r.dati = servizi.rendiconto(r)
            r.avvisi = servizi.controlli(r, r.dati)
        return render(request, "raccolte/elenco.html", {
            "anni": anni, "anno": anno, "raccolte": raccolte,
            "non_attribuiti": servizi.non_attribuiti(anno),
        })  # fmt: skip


class _FormMixin:
    model = Raccolta
    form_class = RaccoltaForm
    template_name = "raccolte/modulo.html"

    def form_valid(self, form):
        try:
            self.object = servizi.salva_raccolta(form, self.request.user)
        except ValidationError as e:
            form.add_error(None, e)
            return self.form_invalid(form)
        messages.success(self.request, "Raccolta salvata.")
        return redirect(self.object)


class NuovaView(PermessoMixin, _FormMixin, CreateView):
    permission_required = "raccolte.add_raccolta"

    def get_initial(self):
        oggi = date.today()
        return {"dal": oggi, "al": oggi}


class ModificaView(PermessoMixin, _FormMixin, UpdateView):
    permission_required = GESTIONE


class RaccoltaView(PermessoMixin, View):
    permission_required = LETTURA

    def get(self, request, pk):
        r = get_object_or_404(Raccolta.objects.select_related("evento", "progetto", "protocollo"),
                              pk=pk)  # fmt: skip
        dati = servizi.rendiconto(r)
        ctx = {"r": r, **dati, "avvisi": servizi.controlli(r, dati), "proventi_voci": PROVENTI,
               "oneri_voci": ONERI, "scadenza": servizi.scadenza_rendiconto(r)}  # fmt: skip
        if not r.chiusa and request.user.has_perm(GESTIONE):
            ctx["consigliati"], ctx["altri"] = servizi.candidati(r)
            ctx["form_natura"] = NaturaForm(prefix="nat")
        return render(request, "raccolte/raccolta.html", ctx)


class AzioneView(PermessoMixin, View):
    permission_required = GESTIONE
    http_method_names = ["post"]

    def post(self, request, pk):
        r = get_object_or_404(Raccolta, pk=pk)
        azione = request.POST.get("azione")
        if azione not in AZIONI:
            messages.error(request, "Azione non valida.")
            return redirect(r)
        try:
            getattr(self, f"_{azione}")(request, r)
        except ValidationError as e:
            _errore(request, e)
        return redirect(r)

    def _attribuisci(self, request, r):
        from apps.tesoreria.models import Movimento

        scelte = []
        for pk in request.POST.getlist("movimento"):
            m = get_object_or_404(Movimento, pk=pk)
            scelte.append((m, request.POST.get(f"voce_{pk}") or servizi.voce_proposta(m)))
        if not scelte:
            raise ValidationError("Scegliere almeno un movimento.")
        fatte = servizi.attribuisci(r, scelte, request.user)
        messages.success(request, f"{len(fatte)} movimenti attribuiti alla raccolta.")

    def _natura(self, request, r):
        form = NaturaForm(request.POST, prefix="nat")
        if not form.is_valid():
            raise ValidationError([m for errori in form.errors.values() for m in errori])
        servizi.aggiungi_natura(r, request.user, **form.cleaned_data)
        messages.success(request, "Beni in natura aggiunti.")

    def _togli(self, request, r):
        servizi.togli(get_object_or_404(Riga, pk=request.POST.get("riga"), raccolta=r),
                      request.user)  # fmt: skip
        messages.success(request, "Riga tolta dalla raccolta (la prima nota non cambia).")

    def _voce(self, request, r):
        riga = get_object_or_404(Riga, pk=request.POST.get("riga"), raccolta=r)
        servizi.cambia_voce(riga, request.POST.get("voce"), request.user)
        messages.success(request, "Voce aggiornata.")

    def _chiudi(self, request, r):
        if not request.user.has_perm("raccolte.chiudi_raccolta"):
            raise ValidationError("Non hai il permesso di chiudere le raccolte.")
        protocolla = bool(request.POST.get("protocolla")) and request.user.has_perm(
            "protocollo.add_protocollo"
        )
        servizi.chiudi(r, request.user, protocolla=protocolla)
        messages.success(request, "Rendiconto chiuso.")

    def _riapri(self, request, r):
        if not request.user.has_perm("raccolte.chiudi_raccolta"):
            raise ValidationError("Non hai il permesso di riaprire le raccolte.")
        servizi.riapri(r, request.user, motivo=request.POST.get("motivo", ""))
        messages.success(request, "Raccolta riaperta.")


class PdfView(PermessoMixin, View):
    permission_required = LETTURA

    def get(self, request, pk):
        r = get_object_or_404(Raccolta, pk=pk)
        return risposta_pdf("raccolte/pdf/rendiconto.html", servizi.contesto_pdf(r),
                            f"rendiconto_raccolta_{r.pk}.pdf")  # fmt: skip
