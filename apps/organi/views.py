# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Viste degli organi sociali: organi e cariche, riunioni e convocazioni,
# *              presenze (HTMX), verbale e delibere, libro dei verbali, registro delibere.
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

from datetime import timedelta

from django.contrib import messages
from django.db.models import Count, F, Q
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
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
from apps.core.views import PermessoMixin

from . import deleghe, servizi
from .firme import situazione_rappresentanza
from .forms import (
    CaricaForm,
    ContrassegnoForm,
    DelegaForm,
    DeliberaForm,
    FineCaricaForm,
    ModelloConvocazioneForm,
    ModificaCaricaForm,
    ModificaRappresentanteForm,
    OrganoForm,
    RappresentanteForm,
    RevocaDelegaForm,
    RiunioneForm,
    VerbaleForm,
)
from .models import (
    Carica,
    Delega,
    Delibera,
    FirmaGrafica,
    ModelloConvocazione,
    Organo,
    Presenza,
    RappresentanteLegale,
    Riunione,
    Timbro,
    Verbale,
)
from .servizi import OperazioneNonValida


def _errore(request, e):
    messages.error(request, " ".join(e.messages))


# --- organi e cariche ------------------------------------------------------------------------


class OrganiView(PermessoMixin, ListView):
    permission_required = "organi.view_organo"
    template_name = "organi/organi.html"
    context_object_name = "organi"

    def get_queryset(self):
        oggi = timezone.localdate()
        in_carica = Q(cariche__dal__lte=oggi) & (
            Q(cariche__al__isnull=True) | Q(cariche__al__gt=oggi)
        )
        # con l'aggregazione l'ordinamento del modello non si applica: va indicato
        return (
            Organo.objects.filter(attivo=True)
            .select_related("sezione")
            .annotate(componenti=Count("cariche", filter=in_carica))
            .order_by(F("sezione__nome").asc(nulls_first=True), "ordine", "nome")
        )

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["prossime"] = (
            Riunione.objects.filter(
                stato=Riunione.Stato.CONVOCATA,
                prima_convocazione__gte=timezone.now() - timedelta(days=1),
            )
            .select_related("organo")
            .order_by("prima_convocazione")[:10]
        )
        ctx["in_preparazione"] = Riunione.objects.filter(stato=Riunione.Stato.BOZZA).select_related(
            "organo"
        )
        return ctx


class OrganigrammaView(PermessoMixin, View):
    """Organigramma dei componenti in carica, in PDF."""

    permission_required = "organi.view_organo"

    def get(self, request, pk):
        from django.utils.text import slugify

        organo = get_object_or_404(Organo, pk=pk)
        pdf = servizi.pdf_organigramma(organo, request.user)
        risposta = HttpResponse(pdf, content_type="application/pdf")
        nome = f"organigramma_{slugify(organo.sigla or organo.nome)}.pdf"
        risposta["Content-Disposition"] = f'inline; filename="{nome}"'
        return risposta


class ComposizioneView(PermessoMixin, View):
    """Stampa unica della composizione degli organi sociali (scelta e PDF)."""

    permission_required = "organi.view_organo"

    def get(self, request):
        from datetime import date

        from apps.soci import sezioni as sez
        from apps.soci.models import Sezione

        if not request.GET.get("pdf"):
            elenco = []
            if sez.multisezione():
                elenco = sez.filtra(Sezione.objects.filter(attiva=True), request.user, campo="pk")
            return render(request, "organi/composizione.html", {
                "sezioni": elenco, "oggi": timezone.localdate(),
                "contatti": request.user.has_perm("anagrafica.view_soggetto"),
            })  # fmt: skip
        scelta = request.GET.get("scelta", "tutti")
        if scelta not in ("tutti", "associazione") and not scelta.isdigit():
            scelta = "tutti"
        try:
            giorno = date.fromisoformat(request.GET.get("giorno", ""))
        except ValueError:
            giorno = timezone.localdate()
        try:
            forma = "organigramma" if request.GET.get("forma") == "organigramma" else "tabella"
            pdf = servizi.pdf_composizione_organi(
                request.user, scelta=scelta, giorno=giorno, forma=forma
            )
        except servizi.OperazioneNonValida as e:
            messages.error(request, " ".join(e.messages))
            return redirect("organi:composizione")
        risposta = HttpResponse(pdf, content_type="application/pdf")
        nome = "organigramma" if forma == "organigramma" else "organi_sociali"
        risposta["Content-Disposition"] = f'inline; filename="{nome}_{giorno:%Y%m%d}.pdf"'
        return risposta


class OrganoView(PermessoMixin, DetailView):
    permission_required = "organi.view_organo"
    model = Organo
    template_name = "organi/organo.html"
    context_object_name = "organo"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        o = self.object
        ctx["in_carica"] = o.cariche_al().select_related("soggetto")
        ctx["storico"] = o.cariche.select_related("soggetto").exclude(
            pk__in=ctx["in_carica"].values("pk")
        )
        ctx["riunioni"] = o.riunioni.select_related("verbale")[:30]
        ctx["verbali"] = (
            Verbale.objects.filter(riunione__organo=o, chiuso=True)
            .select_related("riunione")
            .order_by("-numero")
        )
        ctx["form_carica"] = CaricaForm()
        ctx["form_fine"] = FineCaricaForm()
        if self.request.user.has_perm("organi.gestisci_cariche"):
            tutte = [*ctx["in_carica"], *ctx["storico"]]
            ctx["moduli_carica"] = [(c, ModificaCaricaForm.per(c)) for c in tutte]
        return ctx


class OrganoModificaView(PermessoMixin, UpdateView):
    permission_required = "organi.change_organo"
    model = Organo
    form_class = OrganoForm
    template_name = "organi/modulo.html"
    extra_context = {"titolo": "Regole dell'organo"}

    def form_valid(self, form):
        dettagli = campi_modificati(form)
        risposta = super().form_valid(form)
        if dettagli.get("campi"):
            registra(Azione.MODIFICA, self.object, **dettagli)
        messages.success(self.request, "Regole dell'organo salvate.")
        return risposta


class OrganoNuovoView(PermessoMixin, CreateView):
    permission_required = "organi.add_organo"
    model = Organo
    form_class = OrganoForm
    template_name = "organi/modulo.html"
    extra_context = {"titolo": "Nuovo organo"}

    def get_initial(self):
        iniziali = super().get_initial()
        sezione = self.request.GET.get("sezione")
        if sezione and sezione.isdigit():
            iniziali["sezione"] = int(sezione)
        return iniziali

    def form_valid(self, form):
        risposta = super().form_valid(form)
        registra(Azione.CREAZIONE, self.object)
        messages.success(self.request, f"Organo «{self.object}» creato.")
        return risposta


class NominaView(PermessoMixin, View):
    permission_required = "organi.gestisci_cariche"
    http_method_names = ["post"]

    def post(self, request, pk):
        organo = get_object_or_404(Organo, pk=pk)
        form = CaricaForm(request.POST)
        if not form.is_valid():
            messages.error(request, "Dati della carica non validi.")
            return redirect(organo)
        d = form.cleaned_data
        try:
            servizi.nomina(
                organo,
                d["soggetto"],
                d["ruolo"],
                d["dal"],
                request.user,
                atto=d["atto"],
                note=d["note"],
            )
            messages.success(request, "Carica registrata.")
        except OperazioneNonValida as e:
            _errore(request, e)
        return redirect(organo)


class ModificaCaricaView(PermessoMixin, View):
    permission_required = "organi.gestisci_cariche"
    http_method_names = ["post"]

    def post(self, request, pk):
        carica = get_object_or_404(Carica, pk=pk)
        form = ModificaCaricaForm.per(carica, request.POST)
        if not form.is_valid():
            errori = "; ".join(e for lista in form.errors.values() for e in lista)
            messages.error(request, f"Carica non modificata: {errori}")
            return redirect(carica.organo)
        d = form.cleaned_data
        try:
            servizi.modifica_carica(carica, request.user, dal=d["dal"], al=d["al"],
                                    atto=d["atto"], note=d["note"])  # fmt: skip
            messages.success(request, f"Carica di {carica.soggetto.nome_completo} aggiornata.")
        except OperazioneNonValida as e:
            _errore(request, e)
        return redirect(carica.organo)


class FineCaricaView(PermessoMixin, View):
    permission_required = "organi.gestisci_cariche"
    http_method_names = ["post"]

    def post(self, request, pk):
        carica = get_object_or_404(Carica, pk=pk)
        form = FineCaricaForm(request.POST)
        if form.is_valid():
            try:
                servizi.termina_carica(
                    carica, form.cleaned_data["al"], request.user, form.cleaned_data["motivo"]
                )
                messages.success(request, "Fine della carica registrata.")
            except OperazioneNonValida as e:
                _errore(request, e)
        else:
            errori = [e for lista in form.errors.values() for e in lista]
            messages.error(request, "Fine carica non registrata: " + " ".join(errori))
        return redirect(carica.organo)


# --- rappresentante legale ----------------------------------------------------------------------


class RappresentantiView(PermessoMixin, TemplateView):
    """Chi rappresenta legalmente l'associazione e le sezioni, con lo storico delle nomine."""

    permission_required = "organi.view_rappresentantelegale"
    template_name = "organi/rappresentanti.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["situazione"] = situazione_rappresentanza()
        ctx["nomine"] = RappresentanteLegale.objects.select_related("soggetto", "sezione")
        if self.request.user.has_perm("organi.gestisci_cariche"):
            ctx["form"] = kwargs.get("form") or RappresentanteForm()
            ctx["moduli"] = [(n, ModificaRappresentanteForm.per(n)) for n in ctx["nomine"]]
        return ctx


class RappresentanteNuovoView(PermessoMixin, View):
    permission_required = "organi.gestisci_cariche"
    http_method_names = ["post"]

    def post(self, request):
        form = RappresentanteForm(request.POST)
        if form.is_valid():
            d = form.cleaned_data
            try:
                servizi.nomina_rappresentante(
                    d["soggetto"], d["dal"], request.user, sezione=d["sezione"],
                    tutta_la_struttura=d["tutta_la_struttura"], qualifica=d["qualifica"],
                    atto=d["atto"], note=d["note"],
                )  # fmt: skip
                messages.success(request, "Rappresentante legale registrato.")
            except OperazioneNonValida as e:
                _errore(request, e)
        else:
            errori = "; ".join(e for lista in form.errors.values() for e in lista)
            messages.error(request, f"Rappresentante legale non registrato: {errori}")
        return redirect("organi:rappresentanti")


class RappresentanteModificaView(PermessoMixin, View):
    permission_required = "organi.gestisci_cariche"
    http_method_names = ["post"]

    def post(self, request, pk):
        nomina = get_object_or_404(RappresentanteLegale, pk=pk)
        form = ModificaRappresentanteForm.per(nomina, request.POST)
        if form.is_valid():
            d = form.cleaned_data
            try:
                servizi.modifica_rappresentante(
                    nomina, request.user, qualifica=d["qualifica"], dal=d["dal"], al=d["al"],
                    tutta_la_struttura=d.get("tutta_la_struttura", False), atto=d["atto"],
                    note=d["note"],
                )  # fmt: skip
                messages.success(request, f"Nomina di {nomina.soggetto.nome_completo} aggiornata.")
            except OperazioneNonValida as e:
                _errore(request, e)
        else:
            errori = "; ".join(e for lista in form.errors.values() for e in lista)
            messages.error(request, f"Nomina non modificata: {errori}")
        return redirect("organi:rappresentanti")


# --- deleghe e sostituzioni ----------------------------------------------------------------------


class DelegheView(PermessoMixin, TemplateView):
    """Registro delle deleghe e sostituzioni: in vigore oggi e storico."""

    permission_required = "organi.view_delega"
    template_name = "organi/deleghe.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        elenco = list(deleghe.visibili_a(self.request.user))
        ctx["deleghe"] = elenco
        ctx["in_vigore"] = [d for d in elenco if d.stato == "in_vigore"]
        if self.request.user.has_perm("organi.gestisci_cariche"):
            ctx["form"] = DelegaForm()
            ctx["revocabili"] = [
                (d, RevocaDelegaForm(prefix=f"rev{d.pk}"))
                for d in elenco
                if d.stato in ("in_vigore", "futura", "da_firmare")
            ]
        return ctx


class DelegaNuovaView(PermessoMixin, View):
    permission_required = "organi.gestisci_cariche"
    http_method_names = ["post"]

    def post(self, request):
        form = DelegaForm(request.POST)
        if not form.is_valid():
            errori = "; ".join(e for lista in form.errors.values() for e in lista)
            messages.error(request, f"Delega non registrata: {errori}")
            return redirect("organi:deleghe")
        try:
            d = deleghe.registra_delega(form.cleaned_data, request.user)
        except OperazioneNonValida as e:
            _errore(request, e)
            return redirect("organi:deleghe")
        if d.protocollo_id:
            messages.success(
                request,
                f"{d.descrizione} registrata; atto protocollato con il n. "
                f"{d.protocollo.segnatura}: stampalo, fallo firmare e carica il firmato nel "
                "protocollo.",
            )
        else:
            messages.success(request, f"{d.descrizione} a {d.delegato.nome_completo} registrata.")
        return redirect("organi:deleghe")


class DelegaRevocaView(PermessoMixin, View):
    permission_required = "organi.gestisci_cariche"
    http_method_names = ["post"]

    def post(self, request, pk):
        delega = get_object_or_404(Delega, pk=pk)
        form = RevocaDelegaForm(request.POST, prefix=f"rev{pk}")
        if form.is_valid():
            try:
                deleghe.revoca(delega, request.user, dal=form.cleaned_data["dal"],
                               motivo=form.cleaned_data["motivo"])  # fmt: skip
                messages.success(request, f"Delega a {delega.delegato.nome_completo} revocata.")
            except OperazioneNonValida as e:
                _errore(request, e)
        else:
            errori = "; ".join(e for lista in form.errors.values() for e in lista)
            messages.error(request, f"Revoca non registrata: {errori}")
        return redirect("organi:deleghe")


class DelegaAttoView(PermessoMixin, View):
    """L'atto di delega in PDF (per la stampa; quello protocollato è nel protocollo)."""

    permission_required = "organi.view_delega"

    def get(self, request, pk):
        from apps.core.pdf import risposta_pdf

        delega = get_object_or_404(deleghe.visibili_a(request.user), pk=pk)
        return risposta_pdf("organi/pdf/delega.html", deleghe.contesto_atto(delega),
                            f"delega_{delega.pk}.pdf")  # fmt: skip


# --- modelli di convocazione ---------------------------------------------------------------------


class ModelliConvocazioneView(PermessoMixin, ListView):
    permission_required = "organi.view_modelloconvocazione"
    model = ModelloConvocazione
    template_name = "organi/modelli_convocazione.html"
    context_object_name = "modelli"


class ModelloConvocazioneNuovoView(PermessoMixin, CreateView):
    permission_required = "organi.add_modelloconvocazione"
    model = ModelloConvocazione
    form_class = ModelloConvocazioneForm
    template_name = "organi/modulo.html"
    extra_context = {"titolo": "Nuovo modello di convocazione"}

    def form_valid(self, form):
        risposta = super().form_valid(form)
        registra(Azione.CREAZIONE, self.object)
        messages.success(self.request, f"Modello «{self.object}» creato.")
        return risposta


class ModelloConvocazioneModificaView(PermessoMixin, UpdateView):
    permission_required = "organi.change_modelloconvocazione"
    model = ModelloConvocazione
    form_class = ModelloConvocazioneForm
    template_name = "organi/modulo.html"
    extra_context = {"titolo": "Modello di convocazione"}

    def form_valid(self, form):
        dettagli = campi_modificati(form)
        risposta = super().form_valid(form)
        if dettagli.get("campi"):
            registra(Azione.MODIFICA, self.object, **dettagli)
        messages.success(self.request, "Modello salvato.")
        return risposta


# --- riunioni ----------------------------------------------------------------------------------


class RiunioniView(PermessoMixin, ListView):
    permission_required = "organi.view_riunione"
    template_name = "organi/riunioni.html"
    context_object_name = "riunioni"
    paginate_by = 30

    def get_queryset(self):
        qs = Riunione.objects.select_related("organo", "verbale")
        if organo := self.request.GET.get("organo"):
            qs = qs.filter(organo_id=organo)
        if anno := self.request.GET.get("anno"):
            qs = qs.filter(anno=anno) if anno.isdigit() else qs
        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["organi"] = Organo.objects.all()
        ctx["organo_scelto"] = self.request.GET.get("organo", "")
        return ctx


class _RiunioneFormMixin:
    form_class = RiunioneForm
    template_name = "organi/riunione_modulo.html"

    def form_valid(self, form):
        try:
            self.object = servizi.salva_riunione(form, form.titoli_punti(), self.request.user)
        except OperazioneNonValida as e:
            form.add_error(None, e)
            return self.form_invalid(form)
        messages.success(self.request, "Riunione salvata.")
        return redirect(self.object)


class RiunioneNuovaView(PermessoMixin, _RiunioneFormMixin, FormView):
    permission_required = "organi.add_riunione"

    def _modello(self):
        pk = self.request.GET.get("modello", "")
        if pk.isdigit():
            return ModelloConvocazione.objects.filter(pk=pk, attivo=True).first()
        return None

    def get_initial(self):
        iniziali = {"organo": self.request.GET.get("organo")}
        modello = self._modello()
        if modello:
            iniziali.update(modello.valori(timezone.localdate()))
        return iniziali

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["modelli_convocazione"] = ModelloConvocazione.objects.filter(attivo=True)
        ctx["modello_scelto"] = self._modello()
        ctx["organo_scelto"] = self.request.GET.get("organo", "")
        return ctx

    def get_form_kwargs(self):
        return {**super().get_form_kwargs(), "instance": Riunione()}


class RiunioneModificaView(PermessoMixin, _RiunioneFormMixin, UpdateView):
    permission_required = "organi.change_riunione"
    model = Riunione

    def get_object(self, queryset=None):
        r = super().get_object(queryset)
        if not r.modificabile:
            raise Http404("Riunione non modificabile.")
        return r


class RiunioneView(PermessoMixin, DetailView):
    permission_required = "organi.view_riunione"
    model = Riunione
    template_name = "organi/riunione.html"
    context_object_name = "riunione"

    def get_queryset(self):
        return Riunione.objects.select_related("organo", "protocollo_convocazione")

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        r = self.object
        ctx["punti"] = r.punti.all()
        ctx["verbale"] = getattr(r, "verbale", None)
        if r.presenze.exists():
            ctx["quorum_prima"] = servizi.quorum(r, "prima")
            ctx["quorum_seconda"] = servizi.quorum(r, "seconda") if r.seconda_convocazione else None
        ctx["aventi_diritto"] = (
            sum(1 for _ in servizi.aventi_diritto(r)) if r.stato == "bozza" else None
        )
        return ctx


class _AzioneRiunioneView(PermessoMixin, View):
    http_method_names = ["post"]

    def post(self, request, pk):
        r = get_object_or_404(Riunione, pk=pk)
        try:
            risposta = self.esegui(request, r)
        except OperazioneNonValida as e:
            _errore(request, e)
            risposta = None
        return risposta or redirect(r)


class ConvocaView(_AzioneRiunioneView):
    permission_required = "organi.convoca_riunione"

    def esegui(self, request, r):
        protocolla = request.POST.get("protocolla") == "on"
        if protocolla and not request.user.has_perm("protocollo.add_protocollo"):
            raise OperazioneNonValida("Non si ha il permesso di protocollare.")
        r = servizi.convoca(r, request.user, protocolla=protocolla)
        testo = f"Riunione convocata: {r.titolo}."
        if r.protocollo_convocazione:
            testo += f" Protocollo n. {r.protocollo_convocazione.segnatura}."
        messages.success(request, testo)


class AnnullaRiunioneView(_AzioneRiunioneView):
    permission_required = "organi.convoca_riunione"

    def esegui(self, request, r):
        servizi.annulla_riunione(r, request.user, request.POST.get("motivo", ""))
        messages.success(request, "Riunione annullata.")


class ConvocazionePdfView(PermessoMixin, View):
    permission_required = "organi.view_riunione"

    def get(self, request, pk):
        r = get_object_or_404(Riunione.objects.select_related("organo"), pk=pk)
        risposta = HttpResponse(servizi.pdf_convocazione(r), content_type="application/pdf")
        risposta["Content-Disposition"] = (
            f'inline; filename="convocazione_{r.organo.sigla}_{r.anno}.pdf"'
        )
        return risposta


# --- presenze ----------------------------------------------------------------------------------


class PresenzeView(PermessoMixin, TemplateView):
    permission_required = "organi.view_riunione"
    template_name = "organi/presenze.html"

    def dispatch(self, request, *args, **kwargs):
        self.riunione = get_object_or_404(
            Riunione.objects.select_related("organo"), pk=kwargs["pk"]
        )
        return super().dispatch(request, *args, **kwargs)

    def post(self, request, pk):
        if not request.user.has_perm("organi.verbalizza"):
            return self.handle_no_permission()
        try:
            n = servizi.apri_presenze(self.riunione)
            messages.success(request, f"Elenco degli aventi diritto aggiornato ({n} aggiunti).")
        except OperazioneNonValida as e:
            _errore(request, e)
        return redirect("organi:presenze", pk=pk)

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        r = self.riunione
        ctx["riunione"] = r
        ctx["presenze"] = r.presenze.select_related("delegato").annotate(
            n_deleghe=Count("deleghe_ricevute")
        )
        ctx["stati"] = Presenza.Stato.choices
        ctx["intervenuti"] = [p for p in ctx["presenze"] if p.intervenuto and p.vota]
        ctx["apribile"] = r.stato == Riunione.Stato.CONVOCATA and not (
            hasattr(r, "verbale") and r.verbale.chiuso
        )
        ctx["modificabile"] = ctx["apribile"] and not r.presenze_convalidate_il
        ctx["quorum_prima"] = servizi.quorum(r, "prima")
        ctx["quorum_seconda"] = servizi.quorum(r, "seconda") if r.seconda_convocazione else None
        return ctx


class PresenzaView(PermessoMixin, View):
    """Aggiorna una presenza e restituisce la pagina delle presenze (o la parte, con HTMX)."""

    permission_required = "organi.verbalizza"
    http_method_names = ["post"]

    def post(self, request, pk):
        p = get_object_or_404(Presenza.objects.select_related("riunione"), pk=pk)
        delegato = None
        if request.POST.get("delegato"):
            delegato = Presenza.objects.filter(
                pk=request.POST["delegato"], riunione=p.riunione
            ).first()
        stato = request.POST.get("stato", "")
        # scegliere un delegato (diverso da quello attuale) vale come «rappresentato per delega»
        if (
            delegato
            and delegato.pk != p.delegato_id
            and stato in (Presenza.Stato.ASSENTE, Presenza.Stato.GIUSTIFICATO)
        ):
            stato = Presenza.Stato.DELEGA
        if stato != Presenza.Stato.DELEGA:
            delegato = None
        try:
            servizi.imposta_presenza(p, stato, delegato)
        except OperazioneNonValida as e:
            _errore(request, e)
        if request.htmx:
            vista = PresenzeView()
            vista.setup(request, pk=p.riunione_id)
            vista.riunione = p.riunione
            return render(request, "organi/presenze.html#elenco", vista.get_context_data())
        return redirect("organi:presenze", pk=p.riunione_id)


class ConvalidaPresenzeView(PermessoMixin, View):
    """Convalida il foglio presenze (o lo riapre): convalidato non si modifica più."""

    permission_required = "organi.verbalizza"
    http_method_names = ["post"]

    def post(self, request, pk):
        r = get_object_or_404(Riunione, pk=pk)
        try:
            if request.POST.get("azione") == "riapri":
                servizi.riapri_presenze(r, request.user)
                messages.success(request, "Foglio presenze riaperto.")
            else:
                nome = request.user.get_full_name() or request.user.get_username()
                servizi.convalida_presenze(r, da=nome, utente=request.user)
                messages.success(request, "Foglio presenze convalidato.")
        except OperazioneNonValida as e:
            _errore(request, e)
        return redirect("organi:presenze", pk=pk)


# --- verbale e delibere --------------------------------------------------------------------------


class VerbaleView(PermessoMixin, TemplateView):
    permission_required = "organi.view_verbale"
    template_name = "organi/verbale.html"

    def dispatch(self, request, *args, **kwargs):
        self.riunione = get_object_or_404(
            Riunione.objects.select_related("organo"), pk=kwargs["pk"]
        )
        return super().dispatch(request, *args, **kwargs)

    def _verbale(self, crea=False):
        v = Verbale.objects.filter(riunione=self.riunione).first()
        if v is None and crea:
            v = servizi.apri_verbale(self.riunione, self.request.user)
        return v

    def get(self, request, *args, **kwargs):
        v = self._verbale(crea=request.user.has_perm("organi.verbalizza"))
        if v is None:
            raise Http404("Verbale non ancora redatto.")
        return self.render_to_response(self.get_context_data(verbale=v))

    def post(self, request, pk):
        if not request.user.has_perm("organi.verbalizza"):
            return self.handle_no_permission()
        v = self._verbale(crea=True)
        form = VerbaleForm(request.POST, instance=v)
        discussioni = {
            p.pk: request.POST.get(f"punto-{p.pk}", "") for p in self.riunione.punti.all()
        }
        if form.is_valid():
            try:
                servizi.salva_verbale(form, discussioni, request.user)
                messages.success(request, "Verbale salvato.")
                return redirect("organi:verbale", pk=pk)
            except OperazioneNonValida as e:
                form.add_error(None, e)
        return self.render_to_response(self.get_context_data(verbale=v, form=form))

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        v = ctx["verbale"]
        ctx["riunione"] = self.riunione
        ctx["firma"] = servizi.firma_verbale(v) if v.chiuso else None
        ctx.setdefault("form", VerbaleForm(instance=v))
        ctx["punti"] = self.riunione.punti.prefetch_related("delibere")
        ctx["delibere_senza_punto"] = v.delibere.filter(punto__isnull=True)
        ctx["form_delibera"] = DeliberaForm(riunione=self.riunione, prefix="nuova")
        ctx["quorum"] = servizi.quorum(self.riunione, v.convocazione)
        ctx["ha_presenze"] = self.riunione.presenze.exists()
        return ctx


class DeliberaView(PermessoMixin, View):
    permission_required = "organi.verbalizza"
    http_method_names = ["post"]

    def post(self, request, pk, delibera=None):
        riunione = get_object_or_404(Riunione, pk=pk)
        v = get_object_or_404(Verbale, riunione=riunione)
        istanza = get_object_or_404(Delibera, pk=delibera, verbale=v) if delibera else None
        try:
            if request.POST.get("elimina") and istanza:
                servizi.elimina_delibera(istanza)
                messages.success(request, "Delibera eliminata.")
            else:
                prefisso = f"d{istanza.pk}" if istanza else "nuova"
                form = DeliberaForm(
                    request.POST, instance=istanza, riunione=riunione, prefix=prefisso
                )
                if form.is_valid():
                    servizi.salva_delibera(form, v)
                    messages.success(request, "Delibera salvata.")
                else:
                    errori = [
                        f"{form.fields[c].label if c in form.fields else ''}: {m}"
                        for c, ms in form.errors.items()
                        for m in ms
                    ]
                    messages.error(request, "Delibera non salvata. " + " ".join(errori))
        except OperazioneNonValida as e:
            _errore(request, e)
        return redirect(reverse("organi:verbale", args=[pk]) + "#delibere")


class ChiudiVerbaleView(PermessoMixin, View):
    permission_required = "organi.verbalizza"
    http_method_names = ["post"]

    def post(self, request, pk):
        v = get_object_or_404(Verbale, riunione_id=pk)
        protocolla = request.POST.get("protocolla") == "on"
        firma_digitale = request.POST.get("firma_digitale") == "on"
        try:
            if (protocolla or firma_digitale) and not request.user.has_perm(
                "protocollo.add_protocollo"
            ):
                raise OperazioneNonValida("Non si ha il permesso di protocollare.")
            v = servizi.chiudi_verbale(
                v, request.user, protocolla=protocolla, firma_digitale=firma_digitale
            )
            if firma_digitale:
                messages.success(
                    request,
                    f"Verbale n. {v.numero} chiuso e protocollato ({v.protocollo.segnatura}) in "
                    "attesa della firma digitale di presidente e segretario.",
                )
            else:
                messages.success(request, f"Verbale n. {v.numero} chiuso.")
        except OperazioneNonValida as e:
            _errore(request, e)
        return redirect("organi:verbale", pk=pk)


class VerbalePdfView(PermessoMixin, View):
    """Verbale chiuso: il PDF conservato. Verbale aperto: bozza generata al momento."""

    permission_required = "organi.view_verbale"

    def get(self, request, pk):
        v = get_object_or_404(Verbale.objects.select_related("riunione__organo"), riunione_id=pk)
        if v.chiuso:
            try:
                f = v.file.open("rb")
            except FileNotFoundError:
                raise Http404 from None
            return FileResponse(
                f, filename=f"verbale_{v.numero}.pdf", content_type="application/pdf"
            )
        risposta = HttpResponse(servizi.pdf_verbale(v), content_type="application/pdf")
        risposta["Content-Disposition"] = 'inline; filename="verbale_bozza.pdf"'
        return risposta


class DelibereView(PermessoMixin, ListView):
    permission_required = "organi.view_delibera"
    template_name = "organi/delibere.html"
    context_object_name = "delibere"
    paginate_by = 50

    def get_queryset(self):
        qs = servizi.delibere_registro()
        if organo := self.request.GET.get("organo"):
            qs = qs.filter(verbale__riunione__organo_id=organo)
        if q := self.request.GET.get("q", "").strip():
            qs = qs.filter(Q(oggetto__icontains=q) | Q(testo__icontains=q))
        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["organi"] = Organo.objects.all()
        ctx["organo_scelto"] = self.request.GET.get("organo", "")
        ctx["q"] = self.request.GET.get("q", "")
        return ctx


# --- firme e timbri per le stampe ------------------------------------------------------------


class FirmeView(PermessoMixin, TemplateView):
    """Firme (per persona) e timbri (per ente) da stampare in calce ai documenti."""

    permission_required = "organi.gestisci_firme"
    template_name = "organi/firme.html"

    def get_context_data(self, **kwargs):
        from apps.core.models import Organizzazione

        from . import timbro_generico

        org = Organizzazione.corrente()
        utente = self.request.user
        timbri = [
            (sezione, timbro, timbro_generico.svg(org, sezione))
            for sezione, timbro in servizi.timbri_per_ente(utente)
        ]
        return super().get_context_data(
            firmatari=servizi.firmatari(utente=utente),
            timbri=timbri,
            organizzazione=org,
            tutto=servizi.gestisce_tutto(utente),
            **kwargs,
        )


def _contrassegno(tipo, pk, utente):
    from django.core.exceptions import PermissionDenied

    modello = {"firma": FirmaGrafica, "timbro": Timbro}.get(tipo)
    if modello is None:
        raise Http404
    oggetto = get_object_or_404(modello, pk=pk)
    if not servizi.puo_gestire_contrassegno(utente, oggetto):
        raise PermissionDenied("Firma o timbro di un'altra sezione.")
    return oggetto


def _ritorno(tipo):
    """Firme in Organi sociali; timbri in Sistema → Organizzazione."""
    from django.urls import reverse

    if tipo == "timbro":
        return redirect(reverse("core:organizzazione") + "#timbri")
    return redirect("organi:firme")


class _PermessoPerTipoMixin:
    """Firma: organi.gestisci_firme; timbro: organi.gestisci_timbri (amministratore)."""

    def get_permission_required(self):
        if self.kwargs.get("tipo") == "timbro":
            return ("organi.gestisci_timbri",)
        return ("organi.gestisci_firme",)


def _vietato(messaggio):
    from django.core.exceptions import PermissionDenied

    raise PermissionDenied(messaggio)


class CaricaFirmaView(PermessoMixin, View):
    permission_required = "organi.gestisci_firme"
    http_method_names = ["post"]

    def post(self, request, soggetto):
        from apps.anagrafica.models import Soggetto

        persona = get_object_or_404(Soggetto, pk=soggetto)
        if not servizi.puo_gestire_firma(request.user, persona):
            _vietato("La persona non ha cariche nella sezione.")
        form = ContrassegnoForm(request.POST, request.FILES)
        if not form.is_valid():
            messages.error(request, "Scegliere un'immagine PNG o JPEG valida.")
            return redirect("organi:firme")
        try:
            servizi.carica_firma(
                persona, form.cleaned_data["immagine"], request.user,
                sfondo_trasparente=form.cleaned_data["sfondo_trasparente"],
                autorizzazione=form.cleaned_data["autorizzazione"],
            )  # fmt: skip
            messages.success(request, f"Firma di {persona.nome_completo} caricata.")
        except OperazioneNonValida as e:
            _errore(request, e)
        return redirect("organi:firme")


class CaricaTimbroView(PermessoMixin, View):
    permission_required = "organi.gestisci_timbri"
    http_method_names = ["post"]

    def post(self, request, sezione):
        from apps.soci.models import Sezione

        ente = get_object_or_404(Sezione, pk=sezione) if sezione else None
        if not servizi.puo_gestire_timbro(request.user, ente):
            _vietato("Timbro di un altro ente.")
        form = ContrassegnoForm(request.POST, request.FILES)
        if not form.is_valid():
            messages.error(request, "Scegliere un'immagine PNG o JPEG valida.")
            return _ritorno("timbro")
        try:
            servizi.carica_timbro(
                ente, form.cleaned_data["immagine"], request.user,
                sfondo_trasparente=form.cleaned_data["sfondo_trasparente"],
            )  # fmt: skip
            messages.success(request, "Timbro caricato.")
        except OperazioneNonValida as e:
            _errore(request, e)
        return _ritorno("timbro")


class UsoContrassegnoView(_PermessoPerTipoMixin, PermessoMixin, View):
    """Accende o spegne l'uso nelle stampe, oppure toglie l'immagine."""

    http_method_names = ["post"]

    def post(self, request, tipo, pk):
        oggetto = _contrassegno(tipo, pk, request.user)
        azione = request.POST.get("azione")
        if azione == "togli":
            servizi.togli_contrassegno(oggetto, request.user)
            messages.success(request, f"{oggetto} tolto.")
        elif azione in ("attiva", "disattiva"):
            servizi.imposta_uso(oggetto, azione == "attiva", request.user)
        return _ritorno(tipo)


class GenericiView(PermessoMixin, View):
    permission_required = "organi.gestisci_firme"
    http_method_names = ["post"]

    def post(self, request):
        if not servizi.gestisce_tutto(request.user):
            _vietato("Impostazione dell'intera associazione.")
        servizi.imposta_generici(
            request.user, firma_generica=request.POST.get("firma_generica") == "on"
        )
        messages.success(request, "Impostazioni salvate.")
        return redirect("organi:firme")


class TimbroGenericoView(PermessoMixin, View):
    permission_required = "organi.gestisci_timbri"
    http_method_names = ["post"]

    def post(self, request):
        servizi.imposta_generici(
            request.user, timbro_generico=request.POST.get("timbro_generico") == "on"
        )
        messages.success(request, "Impostazione del timbro salvata.")
        return _ritorno("timbro")


class ImmagineContrassegnoView(PermessoMixin, View):
    """Anteprima per chi gestisce firme o timbri: mai raggiungibile senza permesso. Il timbro si
    vede anche fra le firme (sola lettura) e si gestisce in Sistema → Organizzazione."""

    def has_permission(self):
        u = self.request.user
        if self.kwargs.get("tipo") == "timbro":
            return u.has_perm("organi.gestisci_timbri") or u.has_perm("organi.gestisci_firme")
        return u.has_perm("organi.gestisci_firme")

    def get(self, request, tipo, pk):
        from apps.core.immagini import risposta_immagine

        if tipo == "timbro" and request.user.has_perm("organi.gestisci_timbri"):
            oggetto = get_object_or_404(Timbro, pk=pk)
        else:
            oggetto = _contrassegno(tipo, pk, request.user)
        risposta = risposta_immagine(oggetto.immagine)
        risposta["Cache-Control"] = "private, no-store"
        return risposta


class ProvaFirmeView(PermessoMixin, View):
    """PDF di prova: il blocco firme di oggi per l'associazione o una sezione."""

    permission_required = "organi.gestisci_firme"

    def get(self, request):
        from apps.core.models import Organizzazione
        from apps.core.pdf import risposta_pdf
        from apps.soci.models import Sezione

        sezione = None
        if request.GET.get("sezione"):
            sezione = get_object_or_404(Sezione, pk=request.GET["sezione"])
        elif not servizi.gestisce_tutto(request.user):  # presidente di sezione: la sua
            enti = servizi.timbri_per_ente(request.user)
            sezione = enti[0][0] if enti else None
        if not servizi.puo_gestire_timbro(request.user, sezione):
            _vietato("Sezione non consentita.")
        return risposta_pdf(
            "organi/pdf/prova_firme.html",
            {"organizzazione": Organizzazione.corrente(), "sezione": sezione},
            "prova_firme.pdf",
        )


class FoglioAcquisizioneView(PermessoMixin, View):
    """Foglio A4 da stampare al 100%: riquadri della misura giusta per firma o timbro, istruzioni
    per lo scanner e, per la firma, l'autorizzazione all'uso da firmare."""

    permission_required = "organi.gestisci_firme"

    def get(self, request, tipo):
        from apps.anagrafica.models import Soggetto
        from apps.core.models import Organizzazione
        from apps.core.pdf import risposta_pdf
        from apps.soci.models import Sezione

        contesto = {
            "organizzazione": Organizzazione.corrente(),
            "tipo": tipo,
            "oggi": timezone.localdate(),
        }
        if tipo == "firma":
            persona = None
            if request.GET.get("soggetto"):
                persona = get_object_or_404(Soggetto, pk=request.GET["soggetto"], tipo="persona")
                if not servizi.puo_gestire_firma(request.user, persona):
                    _vietato("La persona non ha cariche nella sezione.")
                contesto["ruoli"] = next(
                    (r["ruoli"] for r in servizi.firmatari(utente=request.user)
                     if r["soggetto"].pk == persona.pk), [],
                )  # fmt: skip
            contesto.update(persona=persona, riquadri=range(1, 7))
        elif tipo == "timbro":
            if not request.user.has_perm("organi.gestisci_timbri"):
                _vietato("I timbri si gestiscono in Sistema → Organizzazione.")
            sezione = None
            if request.GET.get("sezione"):
                sezione = get_object_or_404(Sezione, pk=request.GET["sezione"])
            if not servizi.puo_gestire_timbro(request.user, sezione):
                _vietato("Timbro di un altro ente.")
            contesto.update(sezione=sezione, riquadri=range(1, 7))
        else:
            raise Http404
        return risposta_pdf("organi/pdf/foglio_acquisizione.html", contesto, f"foglio_{tipo}.pdf")


class LibroView(PermessoMixin, View):
    """Libro delle adunanze di un organo per un anno: i verbali chiusi conservati, con indice e
    numerazione continua."""

    permission_required = "organi.view_verbale"

    def get(self, request):
        from datetime import date

        from django import forms as f

        from apps.core.forms import StileMixin

        from . import libri
        from .models import Organo

        class Modulo(StileMixin, f.Form):
            organo = f.ModelChoiceField(
                queryset=Organo.objects.filter(attivo=True).order_by("ordine", "nome")
            )
            anno = f.IntegerField(min_value=2000, max_value=2100, initial=date.today().year)

        modulo = Modulo(request.GET if "organo" in request.GET else None)
        if modulo.is_valid():
            o, anno = modulo.cleaned_data["organo"], modulo.cleaned_data["anno"]
            if o.sezione_id:
                from apps.soci import sezioni

                sezioni.controlla(request.user, o.sezione_id)
            contenuto, voci = libri.componi(o, anno)
            from apps.core.audit import Azione, registra

            registra(Azione.ESPORTAZIONE, utente=request.user,
                     descrizione=f"{libri.titolo(o)} {anno} (PDF)",
                     verbali=sum(1 for v in voci if v["incluso"]))  # fmt: skip
            risposta = HttpResponse(contenuto, content_type="application/pdf")
            risposta["Content-Disposition"] = f'inline; filename="libro_{o.pk}_{anno}.pdf"'
            return risposta
        return render(request, "organi/libro.html", {"modulo": modulo})
