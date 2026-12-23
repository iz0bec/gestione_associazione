# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Pagine degli eventi: elenco, scheda con adesioni, esportazioni, modulo pubblico
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

from django.conf import settings
from django.contrib import messages
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.utils import timezone
from django.views import View
from django.views.generic import (
    CreateView,
    DetailView,
    FormView,
    ListView,
    TemplateView,
    UpdateView,
)

from apps.core.audit import Azione, campi_modificati, registra
from apps.core.middleware import ip_richiesta
from apps.core.models import Organizzazione
from apps.core.pdf import risposta_pdf
from apps.core.views import PermessoMixin

from . import servizi
from .forms import AdesioneForm, AdesionePubblicaForm, EventoForm, MaterialeForm
from .models import Adesione, Evento, MaterialeEvento


class EventiView(PermessoMixin, ListView):
    permission_required = "eventi.view_evento"
    template_name = "eventi/elenco.html"
    context_object_name = "eventi"
    paginate_by = 30

    def get_queryset(self):
        adesso = timezone.now()
        self.passati = self.request.GET.get("passati") == "1"
        qs = Evento.objects.all()
        if self.passati:
            return qs.filter(inizio__lt=adesso).order_by("-inizio")
        return qs.filter(inizio__gte=adesso - timezone.timedelta(hours=12)).order_by("inizio")

    def get_context_data(self, **kwargs):
        from .models import EventoCondiviso

        condivisi = EventoCondiviso.objects.select_related("cliente").filter(
            inizio__gte=timezone.now() - timezone.timedelta(hours=12)
        )
        condivisi = [] if self.passati else condivisi
        return super().get_context_data(passati=self.passati, condivisi=condivisi, **kwargs)


class EventoCondivisoView(PermessoMixin, View):
    """Evento di un'installazione collegata (F4): dettagli e iscrizione dei nostri soci."""

    permission_required = "eventi.view_evento"

    def _evento(self, pk):
        from .models import EventoCondiviso

        return get_object_or_404(EventoCondiviso.objects.select_related("cliente"), pk=pk)

    def get(self, request, pk):
        from django.shortcuts import render

        from .forms import IscrizioneCondivisoForm

        evento = self._evento(pk)
        return render(request, "eventi/condiviso.html", {
            "evento": evento, "form": IscrizioneCondivisoForm(evento=evento),
            "adesioni": evento.adesioni_inviate.select_related("soggetto", "inviata_da")
            .order_by("annullata", "cognome", "nome"),
        })  # fmt: skip

    def post(self, request, pk):
        from apps.collegamenti import condivisi

        from .forms import IscrizioneCondivisoForm
        from .models import AdesioneInviata

        if not request.user.has_perm("eventi.change_evento"):
            raise Http404
        evento = self._evento(pk)
        try:
            if "pubblica_sito" in request.POST:
                if not request.user.has_perm("eventi.add_evento"):
                    raise Http404
                copia, avvisi = condivisi.pubblica_sul_sito(evento, request.user)
                messages.success(
                    request,
                    f"«{copia}» è fra i nostri eventi, pubblicato sui "
                    "siti collegati: date, testi e materiali seguono l'originale.",
                )
                for avviso in avvisi:
                    messages.warning(request, f"Materiale non copiato ({avviso}): si riprova "
                                     "al prossimo aggiornamento.")  # fmt: skip
                return redirect(copia)
            if "annulla" in request.POST:
                adesione = get_object_or_404(AdesioneInviata, evento=evento,
                                             pk=request.POST.get("annulla"))  # fmt: skip
                condivisi.annulla(adesione, request.user)
                messages.success(request, f"Iscrizione di {adesione} annullata.")
            else:
                form = IscrizioneCondivisoForm(request.POST, evento=evento)
                if not form.is_valid():
                    messages.error(request, "; ".join(" ".join(e) for e in form.errors.values()))
                    return redirect(evento.get_absolute_url())
                d = form.cleaned_data
                for soggetto in d["soggetti"]:
                    condivisi.iscrivi(
                        evento, soggetto, request.user,
                        accompagnatori=d["accompagnatori"] or 0, note=d["note"],
                    )  # fmt: skip
                messages.success(request, f"Iscritti: {len(d['soggetti'])}.")
        except condivisi.OperazioneNonValida as e:
            messages.error(request, str(e))
        return redirect(evento.get_absolute_url())


class _EventoMixin:
    form_class = EventoForm
    template_name = "eventi/modulo.html"

    def form_valid(self, form):
        nuovo = form.instance.pk is None
        dettagli = {} if nuovo else campi_modificati(form)
        if nuovo:
            form.instance.creato_da = self.request.user
        form.instance.modificato_da = self.request.user
        risposta = super().form_valid(form)
        registra(Azione.CREAZIONE if nuovo else Azione.MODIFICA, self.object, **dettagli)
        messages.success(self.request, f"Evento «{self.object}» salvato.")
        return risposta


class EventoNuovoView(PermessoMixin, _EventoMixin, CreateView):
    permission_required = "eventi.add_evento"


class EventoModificaView(PermessoMixin, _EventoMixin, UpdateView):
    permission_required = "eventi.change_evento"
    model = Evento


class EventoView(PermessoMixin, DetailView):
    permission_required = "eventi.view_evento"
    model = Evento
    template_name = "eventi/evento.html"
    context_object_name = "evento"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        e = self.object
        ctx.update(
            adesioni=e.adesioni.select_related("soggetto", "cliente_api")
            .order_by("annullata", "cognome", "nome"),
            form=AdesioneForm(evento=e),
            materiali=e.materiali.all(),
            form_materiale=MaterialeForm(prefix="m"),
            link_pubblico=self.request.build_absolute_uri(
                reverse("evento_pubblico", args=[e.token])
            ) if not settings.URL_PUBBLICO else
            f"{settings.URL_PUBBLICO}{reverse('evento_pubblico', args=[e.token])}",
        )  # fmt: skip
        from apps.magazzino.servizi import contesto_consumi

        ctx.update(contesto_consumi(evento=e), causale_scorte="Uso in un evento")
        return ctx


class AdesioneNuovaView(PermessoMixin, View):
    permission_required = "eventi.change_evento"
    http_method_names = ["post"]

    def post(self, request, pk):
        evento = get_object_or_404(Evento, pk=pk)
        form = AdesioneForm(request.POST, evento=evento)
        if not form.is_valid():
            messages.error(request, "Controllare i dati dell'adesione: " + " ".join(
                str(e) for errori in form.errors.values() for e in errori))  # fmt: skip
            return redirect(evento)
        try:
            a = servizi.aderisci(evento, form.cleaned_data, origine=Adesione.Origine.SEGRETERIA,
                                 utente=request.user)  # fmt: skip
        except servizi.OperazioneNonValida as e:
            messages.error(request, " ".join(e.messages))
        else:
            messages.success(request, f"Adesione di {a} registrata.")
        return redirect(evento)


class MaterialeAggiungiView(PermessoMixin, View):
    permission_required = "eventi.change_evento"
    http_method_names = ["post"]

    def post(self, request, pk):
        evento = get_object_or_404(Evento, pk=pk)
        form = MaterialeForm(request.POST, request.FILES, prefix="m")
        if not form.is_valid():
            messages.error(request, "Scegliere un file da caricare.")
            return redirect(evento)
        try:
            m = servizi.aggiungi_materiale(evento, form.cleaned_data["file"],
                                           titolo=form.cleaned_data["titolo"],
                                           utente=request.user)  # fmt: skip
        except servizi.OperazioneNonValida as e:
            messages.error(request, " ".join(e.messages))
        else:
            locandina = m.tipo == MaterialeEvento.Tipo.LOCANDINA
            messages.success(request, "Locandina caricata." if locandina else "Documento caricato.")
        return redirect(evento)


class MaterialeTogliView(PermessoMixin, View):
    permission_required = "eventi.change_evento"
    http_method_names = ["post"]

    def post(self, request, pk):
        m = get_object_or_404(MaterialeEvento.objects.select_related("evento"), pk=pk)
        evento = m.evento
        servizi.togli_materiale(m, request.user)
        messages.success(request, f"«{m}» tolto.")
        return redirect(evento)


class MaterialeView(PermessoMixin, View):
    permission_required = "eventi.view_evento"

    def get(self, request, pk):
        return servizi.risposta_materiale(get_object_or_404(MaterialeEvento, pk=pk))


class AdesioneAnnullaView(PermessoMixin, View):
    permission_required = "eventi.change_evento"
    http_method_names = ["post"]

    def post(self, request, pk):
        a = get_object_or_404(Adesione.objects.select_related("evento"), pk=pk)
        try:
            servizi.annulla_adesione(a, request.user)
            messages.success(request, f"Adesione di {a} annullata.")
        except servizi.OperazioneNonValida as e:
            messages.error(request, " ".join(e.messages))
        return redirect(a.evento)


class AderentiView(PermessoMixin, View):
    """Elenco degli aderenti in Excel o foglio presenze in PDF."""

    permission_required = "eventi.view_evento"

    def get(self, request, pk, formato):
        evento = get_object_or_404(Evento, pk=pk)
        registra(Azione.ESPORTAZIONE, evento, descrizione=f"Aderenti a «{evento}»", formato=formato)
        if formato == "xlsx":
            risposta = HttpResponse(servizi.aderenti_xlsx(evento), content_type=(
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"))  # fmt: skip
            risposta["Content-Disposition"] = f'attachment; filename="aderenti_{evento.pk}.xlsx"'
            risposta["Content-Security-Policy"] = "default-src 'none'; sandbox"
            return risposta
        if formato == "pdf":
            return risposta_pdf("eventi/pdf/presenze.html", {
                "evento": evento, "adesioni": evento.adesioni_valide(),
                "organizzazione": Organizzazione.corrente(),
            }, f"presenze_{evento.pk}.pdf")  # fmt: skip
        raise Http404


# --- modulo pubblico -------------------------------------------------------------------------


class EventoPubblicoView(FormView):
    template_name = "eventi/pubblico/evento.html"
    form_class = AdesionePubblicaForm

    def dispatch(self, request, *args, **kwargs):
        self.evento = get_object_or_404(Evento, token=kwargs["token"], pubblico=True)
        return super().dispatch(request, *args, **kwargs)

    def get_form_kwargs(self):
        return {**super().get_form_kwargs(), "evento": self.evento,
                "ip": ip_richiesta(self.request)}  # fmt: skip

    def get_context_data(self, **kwargs):
        return super().get_context_data(evento=self.evento, materiali=self.evento.materiali.all(),
                                        **kwargs)  # fmt: skip

    def form_valid(self, form):
        if not self.evento.si_puo_aderire:
            form.add_error(None, "Le adesioni sono chiuse o i posti sono esauriti.")
            return self.form_invalid(form)
        dati = {k: v for k, v in form.cleaned_data.items() if k not in ("sito", "token")}
        try:
            servizi.aderisci(self.evento, dati, origine=Adesione.Origine.PUBBLICO, ip=form.ip)
        except servizi.OperazioneNonValida as e:
            form.add_error(None, " ".join(e.messages))
            return self.form_invalid(form)
        return redirect("evento_pubblico_inviato", self.evento.token)


class EventoPubblicoInviatoView(TemplateView):
    template_name = "eventi/pubblico/inviata.html"

    def get_context_data(self, **kwargs):
        evento = get_object_or_404(Evento, token=kwargs["token"], pubblico=True)
        return super().get_context_data(evento=evento, **kwargs)


class MaterialePubblicoView(View):
    """Locandina e documenti di un evento con modulo pubblico (per token, come la pagina)."""

    def get(self, request, token, materiale):
        m = get_object_or_404(MaterialeEvento, token=materiale, evento__token=token,
                              evento__pubblico=True)  # fmt: skip
        return servizi.risposta_materiale(m, pubblica=True)
