# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Viste della privacy: richieste degli interessati e violazioni (elenco, nuova,
# *              modifica), registro delle attività di trattamento (anteprima e PDF)
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

from datetime import date

from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.views import View
from django.views.generic import TemplateView

from apps.core.views import PermessoMixin

from . import servizi, trattamenti
from .forms import RichiestaForm, ViolazioneForm
from .models import RichiestaInteressato, Violazione


class PrivacyView(PermessoMixin, TemplateView):
    permission_required = "privacy.view_richiestainteressato"
    template_name = "privacy/privacy.html"

    def get_context_data(self, **kwargs):
        oggi = date.today()
        richieste = RichiestaInteressato.objects.select_related("soggetto")[:50]
        for r in richieste:
            r.in_ritardo = r.evasa_il is None and r.scadenza < oggi
        return super().get_context_data(
            richieste=richieste, violazioni=Violazione.objects.all()[:50], oggi=oggi, **kwargs
        )


class _Modulo(PermessoMixin, View):
    modello = form_class = salva = None
    template = "privacy/modulo.html"
    titolo = ""

    def _istanza(self, pk):
        return get_object_or_404(self.modello, pk=pk) if pk else None

    def get(self, request, pk=None):
        istanza = self._istanza(pk)
        iniziale = {"ricevuta_il": date.today()} if self.modello is RichiestaInteressato else {}
        return render(
            request,
            self.template,
            {
                "form": self.form_class(instance=istanza, initial=iniziale),
                "oggetto": istanza,
                "titolo": self.titolo,
            },
        )

    def post(self, request, pk=None):
        istanza = self._istanza(pk)
        form = self.form_class(request.POST, instance=istanza)
        if form.is_valid():
            o = type(self).salva(form, request.user)
            messages.success(request, f"{o} salvata.")
            return redirect("privacy:privacy")
        return render(
            request, self.template, {"form": form, "oggetto": istanza, "titolo": self.titolo}
        )


class RichiestaView(_Modulo):
    permission_required = "privacy.change_richiestainteressato"
    modello, form_class, titolo = RichiestaInteressato, RichiestaForm, "Richiesta di un interessato"
    salva = staticmethod(servizi.salva_richiesta)


class ViolazioneView(_Modulo):
    permission_required = "privacy.change_violazione"
    modello, form_class, titolo = Violazione, ViolazioneForm, "Violazione dei dati personali"
    salva = staticmethod(servizi.salva_violazione)


class TrattamentiView(PermessoMixin, View):
    permission_required = "privacy.view_richiestainteressato"

    def get(self, request):
        ctx = trattamenti.contesto()
        if request.GET.get("pdf"):
            from apps.core.audit import Azione, registra
            from apps.core.pdf import risposta_pdf

            registra(
                Azione.ESPORTAZIONE,
                utente=request.user,
                descrizione="Registro delle attività di trattamento (PDF)",
            )
            return risposta_pdf("privacy/pdf/trattamenti.html", ctx, "registro_trattamenti.pdf")
        return render(request, "privacy/trattamenti.html", ctx)
