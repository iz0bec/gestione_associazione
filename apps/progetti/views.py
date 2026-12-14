# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Viste del modulo Progetti (P1): idee e necessità, valutazione, progetti,
# *              finalità statutarie e criteri. Viste sottili: la logica è in servizi.py.
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

from datetime import timedelta

from django.contrib import messages
from django.db.models import Q
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.formats import localize
from django.views import View
from django.views.generic import ListView

from apps.core.views import PermessoMixin

from . import servizi
from .forms import (
    ESITI,
    AllegatoForm,
    AttivitaForm,
    AvvioForm,
    BandoForm,
    CandidaForm,
    CriterioForm,
    FinalitaForm,
    FinanziamentoForm,
    FonteForm,
    IdeaForm,
    IndicatoreForm,
    LimiteForm,
    MembroForm,
    ObiettivoForm,
    OreForm,
    ParolaForm,
    PartnerForm,
    PrioritaForm,
    ProgettoForm,
    QuadroForm,
    RequisitoForm,
    ScadenzaForm,
    SpeseGeneraliForm,
    StatoForm,
    TariffaForm,
    VarianteForm,
    VoceForm,
)
from .models import (
    Allegato,
    Attivita,
    Bando,
    BandoProposto,
    Categoria,
    ConnettoreMCP,
    CriterioValutazione,
    FinalitaStatutaria,
    FonteBandi,
    FonteFinanziamento,
    Idea,
    Imputazione,
    Indicatore,
    LimiteCategoria,
    Membro,
    Obiettivo,
    OreVolontariato,
    ParolaChiave,
    Partner,
    Progetto,
    Requisito,
    Scadenza,
    SezioneBando,
    TestoSezione,
    TokenMCP,
    VoceCosto,
)
from .servizi import OperazioneNonValida

# --- idee ----------------------------------------------------------------------------------------


def _filtra_idee(qs, g):
    """Filtri comuni a elenco e Kanban: fonte, priorità, finalità, ricerca."""
    for campo in ("fonte", "priorita"):
        if g.get(campo):
            qs = qs.filter(**{campo: g[campo]})
    if g.get("finalita"):
        qs = qs.filter(finalita=g["finalita"])
    if g.get("q"):
        qs = qs.filter(Q(titolo__icontains=g["q"]) | Q(descrizione__icontains=g["q"]))
    return qs.distinct()


class IdeeView(PermessoMixin, ListView):
    permission_required = "progetti.view_idea"
    template_name = "progetti/idee.html"
    context_object_name = "idee"
    paginate_by = 30

    def get_queryset(self):
        g = self.request.GET
        qs = Idea.objects.select_related("fonte_soggetto", "proponente").prefetch_related(
            "finalita", "valutazioni"
        )
        stato = g.get("stato", "aperte")
        if stato == "aperte":
            qs = qs.filter(stato__in=[Idea.Stato.NUOVA, Idea.Stato.IN_VALUTAZIONE])
        elif stato in Idea.Stato.values:
            qs = qs.filter(stato=stato)
        return _filtra_idee(qs, g)

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        for idea in ctx["idee"]:
            idea.media = servizi.media_idea(idea)
        ctx.update(
            stati=Idea.Stato.choices,
            fonti=Idea.Fonte.choices,
            priorita=Idea.Priorita.choices,
            finalita=FinalitaStatutaria.objects.filter(attiva=True),
            filtri=self.request.GET,
        )
        return ctx


ORDINE_PRIORITA = {Idea.Priorita.ALTA: 0, Idea.Priorita.MEDIA: 1, Idea.Priorita.BASSA: 2, "": 3}
# dove si può spostare un'idea trascinandola: «approvata» solo trasformandola in progetto
SPOSTAMENTI = {
    Idea.Stato.NUOVA: [Idea.Stato.IN_VALUTAZIONE, Idea.Stato.ACCANTONATA],
    Idea.Stato.IN_VALUTAZIONE: [Idea.Stato.NUOVA, Idea.Stato.ACCANTONATA],
    Idea.Stato.ACCANTONATA: [Idea.Stato.NUOVA, Idea.Stato.IN_VALUTAZIONE],
    Idea.Stato.APPROVATA: [],
}
PER_COLONNA = 60


class IdeeKanbanView(PermessoMixin, View):
    """Le idee in colonne per stato; chi gestisce le idee le sposta (trascinando o dal menu)."""

    permission_required = "progetti.view_idea"

    def get(self, request):
        qs = _filtra_idee(
            Idea.objects.select_related("progetto").prefetch_related("finalita", "valutazioni"),
            request.GET,
        )
        colonne = []
        for valore, etichetta in Idea.Stato.choices:
            idee = list(qs.filter(stato=valore).order_by("-modificato_il")[: PER_COLONNA + 1])
            for i in idee:
                i.media = servizi.media_idea(i)
                i.spostamenti = [(s, Idea.Stato(s).label) for s in SPOSTAMENTI[valore]]
            idee.sort(key=lambda i: (ORDINE_PRIORITA.get(i.priorita, 3), -(i.media or 0)))
            colonne.append(
                {
                    "stato": valore,
                    "etichetta": etichetta,
                    "idee": idee[:PER_COLONNA],
                    "altre": len(idee) > PER_COLONNA,
                    "totale": qs.filter(stato=valore).count(),
                }
            )
        return render(
            request,
            "progetti/idee_kanban.html",
            {
                "colonne": colonne,
                "fonti": Idea.Fonte.choices,
                "priorita": Idea.Priorita.choices,
                "finalita": FinalitaStatutaria.objects.filter(attiva=True),
                "filtri": request.GET,
                "puo_spostare": request.user.has_perm("progetti.gestisci_idee"),
                "spostamenti": {k: list(v) for k, v in SPOSTAMENTI.items()},
            },
        )


class IdeaSpostaView(PermessoMixin, View):
    """Cambio di stato dal Kanban: risponde in JSON alle richieste dello script, altrimenti
    torna al Kanban con un messaggio."""

    permission_required = "progetti.gestisci_idee"

    def post(self, request, pk):
        from django.http import JsonResponse

        idea = get_object_or_404(Idea, pk=pk)
        stato, motivo = request.POST.get("stato", ""), request.POST.get("motivo", "")
        ajax = request.headers.get("X-Requested-With") == "XMLHttpRequest"
        try:
            if stato not in SPOSTAMENTI.get(idea.stato, []):
                raise OperazioneNonValida(
                    "Un'idea diventa «approvata» solo trasformandola in progetto, dalla sua scheda."
                    if Idea.Stato.APPROVATA in (stato, idea.stato)
                    else "Spostamento non ammesso."
                )
            servizi.cambia_stato_idea(idea, stato, request.user, motivo)
        except OperazioneNonValida as e:
            if ajax:
                return JsonResponse({"ok": False, "messaggio": str(e)}, status=400)
            messages.error(request, str(e))
        else:
            if ajax:
                return JsonResponse(
                    {"ok": True, "stato": idea.stato, "etichetta": idea.get_stato_display()}
                )
            messages.success(request, f"{idea.codice}: {idea.get_stato_display()}.")
        url = reverse("progetti:idee_kanban")
        if request.POST.get("ritorno", "").startswith("?"):
            url += request.POST["ritorno"]
        return redirect(url)


class IdeaNuovaView(PermessoMixin, View):
    """Nuova idea; con ?protocollo= o ?messaggio= nasce da una sollecitazione esterna."""

    permission_required = "progetti.add_idea"

    def _origine(self, request):
        from apps.protocollo.models import MessaggioRicevuto, Protocollo

        protocollo = messaggio = None
        if pk := request.GET.get("protocollo") or request.POST.get("protocollo"):
            protocollo = get_object_or_404(Protocollo.objects.visibili_a(request.user), pk=pk)
        if pk := request.GET.get("messaggio") or request.POST.get("messaggio"):
            if not request.user.has_perm("protocollo.view_messaggioricevuto"):
                raise Http404
            messaggio = get_object_or_404(MessaggioRicevuto, pk=pk)
        return protocollo, messaggio

    def get(self, request):
        protocollo, messaggio = self._origine(request)
        iniziali = {}
        if protocollo:
            iniziali = servizi.dati_da_protocollo(protocollo)
        elif messaggio:
            iniziali = servizi.dati_da_messaggio(messaggio)
        return render(
            request,
            "progetti/idea_modulo.html",
            {
                "form": IdeaForm(initial=iniziali),
                "protocollo": protocollo,
                "messaggio": messaggio,
            },
        )

    def post(self, request):
        protocollo, messaggio = self._origine(request)
        form = IdeaForm(request.POST)
        if form.is_valid():
            idea = servizi.crea_idea(form, request.user, protocollo=protocollo, messaggio=messaggio)
            messages.success(request, f"Idea {idea.codice} registrata.")
            return redirect(idea)
        return render(
            request,
            "progetti/idea_modulo.html",
            {"form": form, "protocollo": protocollo, "messaggio": messaggio},
        )


class IdeaModificaView(PermessoMixin, View):
    permission_required = "progetti.change_idea"

    def get(self, request, pk):
        idea = get_object_or_404(Idea, pk=pk)
        return render(
            request, "progetti/idea_modulo.html", {"form": IdeaForm(instance=idea), "idea": idea}
        )

    def post(self, request, pk):
        idea = get_object_or_404(Idea, pk=pk)
        form = IdeaForm(request.POST, instance=idea)
        if form.is_valid():
            try:
                servizi.modifica_idea(form, request.user)
            except OperazioneNonValida as e:
                messages.error(request, str(e))
            else:
                messages.success(request, "Idea aggiornata.")
            return redirect(idea)
        return render(request, "progetti/idea_modulo.html", {"form": form, "idea": idea})


class IdeaView(PermessoMixin, View):
    permission_required = "progetti.view_idea"

    def get(self, request, pk):
        idea = get_object_or_404(
            Idea.objects.select_related(
                "fonte_soggetto", "protocollo", "messaggio", "proponente", "delibera_priorita"
            ),
            pk=pk,
        )
        mia = idea.valutazioni.filter(utente=request.user).first()
        return render(
            request,
            "progetti/idea.html",
            {
                "idea": idea,
                "riepilogo": servizi.riepilogo_valutazioni(idea),
                "criteri": servizi.criteri(),
                "mia": mia,
                "priorita_form": PrioritaForm(
                    initial={"priorita": idea.priorita, "delibera": idea.delibera_priorita}
                ),
                "allegato_form": AllegatoForm(),
                "progetto": getattr(idea, "progetto", None),
            },
        )


class IdeaAzioneView(PermessoMixin, View):
    """Azioni sull'idea: valuta, commenta, allega, stato, priorità."""

    permission_required = "progetti.view_idea"
    PERMESSI = {
        "valuta": "progetti.valuta_idea",
        "commenta": "progetti.view_idea",
        "allega": "progetti.change_idea",
        "stato": "progetti.gestisci_idee",
        "priorita": "progetti.gestisci_idee",
    }

    def post(self, request, pk, azione):
        if azione not in self.PERMESSI or not request.user.has_perm(self.PERMESSI[azione]):
            raise Http404
        idea = get_object_or_404(Idea, pk=pk)
        p = request.POST
        try:
            if azione == "valuta":
                punteggi = {
                    k.removeprefix("criterio_"): v
                    for k, v in p.items()
                    if k.startswith("criterio_")
                }
                v = servizi.valuta(idea, request.user, punteggi, p.get("commento", ""))
                messages.success(request, f"Valutazione registrata (media {localize(v.media)}).")
            elif azione == "commenta":
                servizi.commenta(idea, request.user, p.get("testo", ""))
            elif azione == "allega":
                form = AllegatoForm(p, request.FILES)
                if not form.is_valid():
                    raise OperazioneNonValida("Scegliere il file da allegare.")
                servizi.allega(
                    idea, form.cleaned_data["file"], request.user, form.cleaned_data["descrizione"]
                )
                messages.success(request, "Documento allegato.")
            elif azione == "stato":
                servizi.cambia_stato_idea(
                    idea, p.get("stato", ""), request.user, p.get("motivo", "")
                )
                messages.success(request, f"Stato: {idea.get_stato_display()}.")
            elif azione == "priorita":
                form = PrioritaForm(p)
                if not form.is_valid():
                    raise OperazioneNonValida("Priorità non valida.")
                servizi.imposta_priorita(
                    idea,
                    form.cleaned_data["priorita"],
                    request.user,
                    delibera=form.cleaned_data["delibera"],
                )
                messages.success(request, "Priorità aggiornata.")
        except OperazioneNonValida as e:
            messages.error(request, str(e))
        return redirect(idea)


# --- progetti ------------------------------------------------------------------------------------


class ProgettiView(PermessoMixin, ListView):
    permission_required = "progetti.view_progetto"
    template_name = "progetti/progetti.html"
    context_object_name = "progetti"
    paginate_by = 30

    def get_queryset(self):
        g = self.request.GET
        qs = Progetto.objects.select_related("responsabile").prefetch_related("finalita")
        stato = g.get("stato", "aperti")
        if stato == "aperti":
            qs = qs.exclude(stato__in=[Progetto.Stato.CHIUSO, Progetto.Stato.ACCANTONATO])
        elif stato in Progetto.Stato.values:
            qs = qs.filter(stato=stato)
        if g.get("finalita"):
            qs = qs.filter(finalita=g["finalita"])
        if g.get("q"):
            qs = qs.filter(Q(titolo__icontains=g["q"]) | Q(sintesi__icontains=g["q"]))
        return qs.distinct()

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        oggi = timezone.localdate()
        for p in ctx["progetti"]:
            p.prossima = p.scadenze.filter(fatta=False, data__gte=oggi).order_by("data").first()
        ctx.update(
            stati=Progetto.Stato.choices,
            finalita=FinalitaStatutaria.objects.filter(attiva=True),
            filtri=self.request.GET,
        )
        return ctx


class ProgettoNuovoView(PermessoMixin, View):
    """Nuovo progetto, eventualmente da un'idea (?idea=): titolo, finalità e sintesi proposti."""

    permission_required = "progetti.add_progetto"

    def _idea(self, request):
        pk = request.GET.get("idea") or request.POST.get("idea")
        return get_object_or_404(Idea, pk=pk) if pk else None

    def get(self, request):
        idea = self._idea(request)
        iniziali = {"responsabile": request.user}
        if idea:
            iniziali.update(
                titolo=idea.titolo, sintesi=idea.descrizione, finalita=list(idea.finalita.all())
            )
        return render(
            request,
            "progetti/progetto_modulo.html",
            {"form": ProgettoForm(initial=iniziali), "avvio": AvvioForm(), "idea": idea},
        )

    def post(self, request):
        idea = self._idea(request)
        form, avvio = ProgettoForm(request.POST), AvvioForm(request.POST)
        if form.is_valid() and avvio.is_valid():
            try:
                progetto = servizi.crea_progetto(
                    form, request.user, idea=idea, delibera=avvio.cleaned_data["delibera"]
                )
            except OperazioneNonValida as e:
                messages.error(request, str(e))
            else:
                messages.success(request, f"Progetto {progetto.codice} avviato.")
                return redirect(progetto)
        return render(
            request, "progetti/progetto_modulo.html", {"form": form, "avvio": avvio, "idea": idea}
        )


class ProgettoModificaView(PermessoMixin, View):
    permission_required = "progetti.change_progetto"

    def get(self, request, pk):
        progetto = get_object_or_404(Progetto, pk=pk)
        return render(
            request,
            "progetti/progetto_modulo.html",
            {"form": ProgettoForm(instance=progetto), "progetto": progetto},
        )

    def post(self, request, pk):
        progetto = get_object_or_404(Progetto, pk=pk)
        form = ProgettoForm(request.POST, instance=progetto)
        if form.is_valid():
            try:
                servizi.modifica_progetto(form, request.user)
            except OperazioneNonValida as e:
                messages.error(request, str(e))
            else:
                messages.success(request, "Progetto aggiornato.")
            return redirect(progetto)
        return render(
            request, "progetti/progetto_modulo.html", {"form": form, "progetto": progetto}
        )


def _consumi_scorte(progetto):
    from apps.magazzino.servizi import contesto_consumi

    return {**contesto_consumi(progetto=progetto),
            "causale_scorte": "qualsiasi scarico con il progetto indicato"}  # fmt: skip


class ProgettoView(PermessoMixin, View):
    permission_required = "progetti.view_progetto"

    def get(self, request, pk):
        progetto = get_object_or_404(Progetto.objects.select_related("responsabile", "idea"), pk=pk)
        allegati = Allegato.objects.filter(
            Q(progetto=progetto) | Q(idea_id=progetto.idea_id)
            if progetto.idea_id
            else Q(progetto=progetto)
        )
        return render(
            request,
            "progetti/progetto.html",
            {
                "progetto": progetto,
                "passaggi": progetto.passaggi.select_related("utente", "delibera"),
                "membri": progetto.membri.select_related("utente", "soggetto"),
                "scadenze": progetto.scadenze.all(),
                "allegati": allegati,
                "commenti": progetto.commenti.select_related("utente"),
                "stato_form": StatoForm(progetto=progetto),
                "membro_form": MembroForm(),
                "scadenza_form": ScadenzaForm(),
                "allegato_form": AllegatoForm(),
                "candida_form": CandidaForm(progetto=progetto),
                "oggi": timezone.localdate(),
                **_consumi_scorte(progetto),
            },
        )


class ProgettoAzioneView(PermessoMixin, View):
    """Azioni sul progetto: stato, gruppo, scadenze, commenti, allegati."""

    permission_required = "progetti.view_progetto"

    def post(self, request, pk, azione):
        progetto = get_object_or_404(Progetto, pk=pk)
        gestione = request.user.has_perm("progetti.gestisci_progetti")
        if azione != "commenta" and not gestione:
            raise Http404
        p = request.POST
        try:
            if azione == "stato":
                form = StatoForm(p, progetto=progetto)
                if not form.is_valid():
                    raise OperazioneNonValida("Scegliere uno stato ammesso.")
                servizi.cambia_stato(
                    progetto,
                    form.cleaned_data["stato"],
                    request.user,
                    motivo=form.cleaned_data["motivo"],
                    delibera=form.cleaned_data["delibera"],
                )
                messages.success(request, "Stato del progetto aggiornato.")
            elif azione == "membro":
                form = MembroForm(p)
                if not form.is_valid():
                    raise OperazioneNonValida("Dati del membro non validi.")
                d = form.cleaned_data
                servizi.aggiungi_membro(
                    progetto,
                    request.user,
                    ruolo=d["ruolo"],
                    membro_utente=d["utente"],
                    soggetto=d["soggetto"],
                    volontario=d["volontario"],
                )
            elif azione == "togli_membro":
                servizi.togli_membro(
                    get_object_or_404(Membro, pk=p.get("membro"), progetto=progetto), request.user
                )
            elif azione == "scadenza":
                form = ScadenzaForm(p)
                if not form.is_valid():
                    raise OperazioneNonValida("Indicare titolo e data della scadenza.")
                servizi.aggiungi_scadenza(progetto, request.user, **form.cleaned_data)
            elif azione == "segna":
                s = get_object_or_404(Scadenza, pk=p.get("scadenza"), progetto=progetto)
                servizi.segna_scadenza(s, request.user, fatta=p.get("fatta") == "1")
            elif azione == "commenta":
                servizi.commenta(progetto, request.user, p.get("testo", ""))
            elif azione == "candida":
                form = CandidaForm(p, progetto=progetto)
                if not form.is_valid():
                    raise OperazioneNonValida("Scegliere un bando aperto.")
                servizi.candida(
                    progetto,
                    form.cleaned_data["bando"],
                    request.user,
                    delibera=form.cleaned_data["delibera"],
                )
                messages.success(request, f"Progetto candidato al bando «{progetto.bando}».")
            elif azione == "allega":
                form = AllegatoForm(p, request.FILES)
                if not form.is_valid():
                    raise OperazioneNonValida("Scegliere il file da allegare.")
                servizi.allega(
                    progetto,
                    form.cleaned_data["file"],
                    request.user,
                    form.cleaned_data["descrizione"],
                )
                messages.success(request, "Documento allegato.")
            else:
                raise Http404
        except OperazioneNonValida as e:
            messages.error(request, str(e))
        return redirect(progetto)


# --- bandi ---------------------------------------------------------------------------------------


class BandiView(PermessoMixin, ListView):
    permission_required = "progetti.view_bando"
    template_name = "progetti/bandi.html"
    context_object_name = "bandi"
    paginate_by = 30

    def get_queryset(self):
        g = self.request.GET
        oggi = timezone.localdate()
        qs = Bando.objects.select_related("finanziatore").prefetch_related("finalita", "progetti")
        stato = g.get("stato", "aperti")
        if stato == "aperti":
            qs = qs.exclude(stato=Bando.Stato.SCARTATO).filter(
                Q(scadenza__gte=oggi) | Q(scadenza__isnull=True)
            )
        elif stato == "scaduti":
            qs = qs.filter(scadenza__lt=oggi)
        elif stato in Bando.Stato.values:
            qs = qs.filter(stato=stato)
        if g.get("finalita"):
            qs = qs.filter(finalita=g["finalita"])
        if g.get("q"):
            qs = qs.filter(
                Q(titolo__icontains=g["q"])
                | Q(descrizione__icontains=g["q"])
                | Q(finanziatore_testo__icontains=g["q"])
                | Q(finanziatore__denominazione__icontains=g["q"])
            )
        return qs.distinct()

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        oggi = timezone.localdate()
        for b in ctx["bandi"]:
            b.giorni = b.giorni_alla_scadenza(oggi)
        ctx.update(
            stati=Bando.Stato.choices,
            finalita=FinalitaStatutaria.objects.filter(attiva=True),
            filtri=self.request.GET,
            da_vagliare=BandoProposto.objects.filter(stato=BandoProposto.Stato.NUOVO).count(),
        )
        return ctx


class BandoNuovoView(PermessoMixin, View):
    permission_required = "progetti.add_bando"

    def get(self, request):
        return render(request, "progetti/bando_modulo.html", {"form": BandoForm()})

    def post(self, request):
        form = BandoForm(request.POST)
        if form.is_valid():
            bando = servizi.crea_bando(form, request.user)
            messages.success(request, "Bando registrato: ora si aggiungono i requisiti.")
            return redirect(bando)
        return render(request, "progetti/bando_modulo.html", {"form": form})


class BandoModificaView(PermessoMixin, View):
    permission_required = "progetti.change_bando"

    def get(self, request, pk):
        bando = get_object_or_404(Bando, pk=pk)
        return render(
            request,
            "progetti/bando_modulo.html",
            {"form": BandoForm(instance=bando), "bando": bando},
        )

    def post(self, request, pk):
        bando = get_object_or_404(Bando, pk=pk)
        form = BandoForm(request.POST, instance=bando)
        if form.is_valid():
            servizi.modifica_bando(form, request.user)
            messages.success(request, "Bando aggiornato.")
            return redirect(bando)
        return render(request, "progetti/bando_modulo.html", {"form": form, "bando": bando})


class BandoView(PermessoMixin, View):
    permission_required = "progetti.view_bando"

    def get(self, request, pk):
        from . import requisiti

        bando = get_object_or_404(Bando.objects.select_related("finanziatore"), pk=pk)
        return render(
            request,
            "progetti/bando.html",
            {
                "bando": bando,
                "giorni": bando.giorni_alla_scadenza(),
                "riepilogo": requisiti.riepilogo(bando),
                "progetti": bando.progetti.select_related("responsabile"),
                "requisito_form": RequisitoForm(),
                "candida_form": CandidaForm(bando=bando),
                "stati": Bando.Stato.choices,
                "esiti": ESITI,
                "categorie": Categoria.choices,
            },
        )


class BandoAzioneView(PermessoMixin, View):
    """Azioni sul bando: stato, requisiti ed esiti, candidatura di un progetto."""

    permission_required = "progetti.gestisci_bandi"

    def post(self, request, pk, azione):
        bando = get_object_or_404(Bando, pk=pk)
        p = request.POST
        try:
            if azione == "stato":
                servizi.cambia_stato_bando(
                    bando, p.get("stato", ""), request.user, p.get("motivo", "")
                )
                messages.success(request, f"Stato: {bando.get_stato_display()}.")
            elif azione == "requisito":
                form = RequisitoForm(p)
                if not form.is_valid():
                    raise OperazioneNonValida("Requisito non valido.")
                servizi.aggiungi_requisito(bando, request.user, **form.cleaned_data)
            elif azione == "esito":
                r = get_object_or_404(Requisito, pk=p.get("requisito"), bando=bando)
                servizi.indica_esito(
                    r, request.user, esito=p.get("esito", ""), nota=p.get("nota", "")
                )
            elif azione == "limite":
                form = LimiteForm(p)
                if not form.is_valid():
                    raise OperazioneNonValida("Indicare categoria e percentuale (0-100).")
                servizi.imposta_limite(bando, request.user, **form.cleaned_data)
            elif azione == "sezione":
                servizi.aggiungi_sezione_bando(
                    bando,
                    request.user,
                    titolo=p.get("titolo", ""),
                    domande=p.get("domande", ""),
                    massimo=p.get("massimo_caratteri", ""),
                )
            elif azione == "togli_sezione":
                s = get_object_or_404(SezioneBando, pk=p.get("sezione"), bando=bando)
                servizi.togli_sezione_bando(s, request.user)
            elif azione == "togli_limite":
                limite = get_object_or_404(LimiteCategoria, pk=p.get("limite"), bando=bando)
                servizi.togli_limite(limite, request.user)
            elif azione == "togli_requisito":
                r = get_object_or_404(Requisito, pk=p.get("requisito"), bando=bando)
                servizi.togli_requisito(r, request.user)
            elif azione == "candida":
                if not request.user.has_perm("progetti.gestisci_progetti"):
                    raise Http404
                form = CandidaForm(p, bando=bando)
                if not form.is_valid():
                    raise OperazioneNonValida("Scegliere un progetto in progettazione.")
                progetto = servizi.candida(
                    form.cleaned_data["progetto"],
                    bando,
                    request.user,
                    delibera=form.cleaned_data["delibera"],
                )
                messages.success(request, f"{progetto.codice} candidato al bando.")
            else:
                raise Http404
        except OperazioneNonValida as e:
            messages.error(request, str(e))
        return redirect(bando)


class AllegatoView(PermessoMixin, View):
    """Scarica un allegato (mai servito direttamente dal web server)."""

    permission_required = "progetti.view_idea"

    def get(self, request, pk):
        from apps.protocollo.servizi import tipo_file

        a = get_object_or_404(Allegato, pk=pk)
        if a.progetto_id and not request.user.has_perm("progetti.view_progetto"):
            raise Http404
        r = FileResponse(
            a.file.open("rb"), as_attachment=True, filename=a.nome, content_type=tipo_file(a.nome)
        )
        r["Content-Security-Policy"] = "default-src 'none'; sandbox"
        return r


# --- configurazione: finalità statutarie e criteri ------------------------------------------------


class _ElencoConfigurazione(PermessoMixin, View):
    modello = form_class = None
    template_name = "progetti/configurazione.html"
    titolo = ""
    url = ""

    def _render(self, request, form, modifica=None):
        return render(
            request,
            self.template_name,
            {
                "titolo": self.titolo,
                "voci": self.modello.objects.all(),
                "form": form,
                "modifica": modifica,
                "url": self.url,
            },
        )

    def get(self, request):
        modifica = None
        if pk := request.GET.get("modifica"):
            modifica = get_object_or_404(self.modello, pk=pk)
        return self._render(request, self.form_class(instance=modifica), modifica)

    def post(self, request):
        from apps.core.audit import Azione, registra

        modifica = None
        if pk := request.POST.get("pk"):
            modifica = get_object_or_404(self.modello, pk=pk)
        form = self.form_class(request.POST, instance=modifica)
        if form.is_valid():
            voce = form.save()
            registra(Azione.MODIFICA if modifica else Azione.CREAZIONE, voce, utente=request.user)
            messages.success(request, f"«{voce}» salvato.")
            return redirect(self.url)
        return self._render(request, form, modifica)


class FinalitaView(_ElencoConfigurazione):
    permission_required = "progetti.change_finalitastatutaria"
    modello, form_class = FinalitaStatutaria, FinalitaForm
    titolo, url = "Finalità statutarie", "progetti:finalita"


class CriteriView(_ElencoConfigurazione):
    permission_required = "progetti.change_criteriovalutazione"
    modello, form_class = CriterioValutazione, CriterioForm
    titolo, url = "Criteri di valutazione delle idee", "progetti:criteri"


# --- raccolta dei bandi (P3) ---------------------------------------------------------------------


class ProposteView(PermessoMixin, View):
    """Novità raccolte dalle fonti, da vagliare: accogliere (diventa un bando) o scartare."""

    permission_required = "progetti.gestisci_bandi"

    def get(self, request):
        stato = request.GET.get("stato", BandoProposto.Stato.NUOVO)
        if stato not in BandoProposto.Stato.values:
            stato = BandoProposto.Stato.NUOVO
        proposte = BandoProposto.objects.filter(stato=stato).select_related("fonte", "bando")
        return render(
            request,
            "progetti/proposte.html",
            {
                "proposte": proposte[:200],
                "stato": stato,
                "stati": BandoProposto.Stato.choices,
                "fonti": FonteBandi.objects.count(),
            },
        )

    def post(self, request):
        from . import raccolta

        azione = request.POST.get("azione")
        scelte = BandoProposto.objects.filter(pk__in=request.POST.getlist("proposta"))
        if pk := request.POST.get("accogli"):
            try:
                bando = raccolta.accogli(get_object_or_404(BandoProposto, pk=pk), request.user)
            except raccolta.ErroreRaccolta as e:
                messages.error(request, str(e))
                return redirect("progetti:proposte")
            messages.success(request, "Bando registrato: completarne i dati e i requisiti.")
            return redirect("progetti:bando_modifica", pk=bando.pk)
        if azione == "scarta" and scelte:
            n = raccolta.scarta(scelte, request.user)
            messages.success(request, f"Scartat{'a' if n == 1 else 'e'}: {n}.")
        return redirect("progetti:proposte")


class FontiView(PermessoMixin, View):
    """Fonti sorvegliate e parole chiave della raccolta automatica."""

    permission_required = "progetti.gestisci_bandi"

    def _render(self, request, form=None, parola_form=None, modifica=None):
        from . import raccolta

        presenti = set(FonteBandi.objects.values_list("indirizzo", flat=True))
        portali = [
            {
                "chiave": k,
                "nome": v[0],
                "indirizzo": v[1],
                "descrizione": v[3],
                "presente": v[1] in presenti,
            }
            for k, v in raccolta.PORTALI.items()
        ]
        return render(
            request,
            "progetti/fonti.html",
            {
                "fonti": FonteBandi.objects.all(),
                "portali": portali,
                "modifica": modifica,
                "form": form or FonteForm(instance=modifica),
                "parola_form": parola_form or ParolaForm(),
                "incluse": ParolaChiave.objects.filter(esclusa=False),
                "escluse": ParolaChiave.objects.filter(esclusa=True),
            },
        )

    def get(self, request):
        modifica = None
        if pk := request.GET.get("modifica"):
            modifica = get_object_or_404(FonteBandi, pk=pk)
        return self._render(request, modifica=modifica)

    def post(self, request):
        from apps.core.audit import Azione, registra

        from . import raccolta

        p, azione = request.POST, request.POST.get("azione")
        if azione == "fonte":
            modifica = get_object_or_404(FonteBandi, pk=p["pk"]) if p.get("pk") else None
            form = FonteForm(p, instance=modifica)
            if not form.is_valid():
                return self._render(request, form=form, modifica=modifica)
            fonte = form.save()
            registra(Azione.MODIFICA if modifica else Azione.CREAZIONE, fonte, utente=request.user)
            messages.success(request, f"Fonte «{fonte}» salvata.")
        elif azione == "portale":
            try:
                fonte, nuova = raccolta.aggiungi_portale(p.get("portale", ""), request.user)
            except raccolta.ErroreRaccolta as e:
                messages.error(request, str(e))
            else:
                messages.success(
                    request, f"Fonte «{fonte}» {'aggiunta' if nuova else 'già presente'}."
                )
        elif azione == "controlla":
            fonte = get_object_or_404(FonteBandi, pk=p.get("fonte"))
            n = raccolta.raccogli(fonte)
            livello = messages.success if fonte.errori == 0 else messages.error
            livello(request, f"{fonte}: {fonte.ultimo_esito}")
            if n:
                return redirect("progetti:proposte")
        elif azione == "togli_fonte":
            fonte = get_object_or_404(FonteBandi, pk=p.get("fonte"))
            registra(Azione.ELIMINAZIONE, fonte, utente=request.user)
            fonte.delete()
        elif azione == "parola":
            form = ParolaForm(p)
            if not form.is_valid():
                return self._render(request, parola_form=form)
            form.save()
        elif azione == "togli_parola":
            ParolaChiave.objects.filter(pk=p.get("parola")).delete()
        elif azione == "suggerite":
            n = raccolta.aggiungi_parole_suggerite(request.user)
            messages.success(request, f"Parole aggiunte: {n}.")
        return redirect("progetti:fonti")


# --- progettazione (P4) --------------------------------------------------------------------------


class ProgettazioneView(PermessoMixin, View):
    """Quadro, cronoprogramma, partner e piano economico del progetto (una pagina per sezione)."""

    permission_required = "progetti.view_progetto"
    SEZIONI = {
        "quadro": ("Quadro del progetto", ["quadro", "obiettivo", "indicatore"]),
        "cronoprogramma": ("Attività e cronoprogramma", ["attivita"]),
        "partner": ("Partner", ["partner"]),
        "piano": ("Piano economico", ["voce", "fonte", "spese"]),
    }
    TIPI = {  # tipo: (modulo, modello, sezione) - modello None = campi del progetto
        "quadro": (QuadroForm, None, "quadro"),
        "obiettivo": (ObiettivoForm, Obiettivo, "quadro"),
        "indicatore": (IndicatoreForm, Indicatore, "quadro"),
        "attivita": (AttivitaForm, Attivita, "cronoprogramma"),
        "partner": (PartnerForm, Partner, "partner"),
        "voce": (VoceForm, VoceCosto, "piano"),
        "fonte": (FinanziamentoForm, FonteFinanziamento, "piano"),
        "spese": (SpeseGeneraliForm, None, "piano"),
    }

    def _modulo(self, tipo, progetto, dati=None, istanza=None):
        classe, modello, _ = self.TIPI[tipo]
        extra = {"progetto": progetto} if classe in (IndicatoreForm, AttivitaForm) else {}
        if modello is None:
            istanza = progetto
        return classe(dati, instance=istanza, prefix=tipo, **extra)

    def _istanza(self, tipo, progetto, pk):
        modello = self.TIPI[tipo][1]
        return get_object_or_404(modello, pk=pk, progetto=progetto) if pk and modello else None

    def _render(self, request, progetto, sezione, legato=None, modifica=None):
        from . import piano

        titolo, tipi = self.SEZIONI[sezione]
        moduli = {}
        for tipo in tipi:
            if legato and legato.prefix == tipo:
                moduli[tipo] = legato
            else:
                istanza = modifica[1] if modifica and modifica[0] == tipo else None
                moduli[tipo] = self._modulo(tipo, progetto, istanza=istanza)
        ctx = {
            "progetto": progetto,
            "sezione": sezione,
            "titolo": titolo,
            "moduli": moduli,
            "modifica": modifica,
            "sezioni": [(k, v[0]) for k, v in self.SEZIONI.items()],
            "modificabile": request.user.has_perm("progetti.gestisci_progetti")
            and servizi.modificabile(progetto, sezione),
        }
        if sezione == "quadro":
            ctx["obiettivi"] = progetto.obiettivi.prefetch_related("indicatori")
            ctx["senza_obiettivo"] = progetto.indicatori.filter(obiettivo__isnull=True)
        elif sezione == "cronoprogramma":
            ctx["attivita"] = progetto.attivita.select_related("responsabile", "dopo", "obiettivo")
            ctx["gantt"] = gantt(ctx["attivita"])
        elif sezione == "partner":
            ctx["partner"] = progetto.partner.select_related("soggetto")
        else:
            ctx["piano"] = piano.calcola(progetto)
            ctx["bando"] = progetto.bando
        return render(request, f"progetti/progettazione_{sezione}.html", ctx)

    def get(self, request, pk, sezione):
        if sezione not in self.SEZIONI:
            raise Http404
        progetto = get_object_or_404(Progetto.objects.select_related("bando"), pk=pk)
        modifica = None
        if valore := request.GET.get("modifica"):
            tipo, _, voce = valore.partition(":")
            if tipo in self.SEZIONI[sezione][1] and voce.isdigit():
                modifica = (tipo, self._istanza(tipo, progetto, int(voce)))
        return self._render(request, progetto, sezione, modifica=modifica)

    def post(self, request, pk, sezione):
        if sezione not in self.SEZIONI or not request.user.has_perm("progetti.gestisci_progetti"):
            raise Http404
        progetto = get_object_or_404(Progetto.objects.select_related("bando"), pk=pk)
        azione, _, tipo = request.POST.get("azione", "").partition("_")
        if tipo not in self.SEZIONI[sezione][1]:
            raise Http404
        istanza = self._istanza(tipo, progetto, request.POST.get("pk"))
        try:
            if azione == "togli" and istanza is not None:
                servizi.togli_da_progetto(istanza, request.user, sezione)
            elif azione == "salva":
                form = self._modulo(tipo, progetto, request.POST, istanza)
                if not form.is_valid():
                    modifica = (tipo, istanza) if istanza else None
                    return self._render(request, progetto, sezione, legato=form, modifica=modifica)
                servizi.salva_in_progetto(progetto, form, request.user, sezione)
                messages.success(request, "Salvato.")
            else:
                raise Http404
        except OperazioneNonValida as e:
            messages.error(request, str(e))
        return redirect("progetti:progettazione", pk=progetto.pk, sezione=sezione)


def gantt(attivita, larghezza=1000, riga=28):
    """Coordinate per il diagramma a barre (SVG, senza stili in linea)."""
    attivita = list(attivita)
    if not attivita:
        return None
    inizio = min(a.inizio for a in attivita)
    fine = max(a.fine for a in attivita)
    giorni = max((fine - inizio).days + 1, 1)

    def x(data):
        return round((data - inizio).days * larghezza / giorni, 1)

    righe = []
    for i, a in enumerate(attivita):
        righe.append(
            {
                "a": a,
                "y": i * riga + 24,
                "x": x(a.inizio),
                "w": max(round(((a.fine - a.inizio).days + 1) * larghezza / giorni, 1), 3),
            }
        )
    mesi, giorno = [], inizio.replace(day=1)
    while giorno <= fine:
        if giorno >= inizio:
            mesi.append({"x": x(giorno), "etichetta": giorno.strftime("%m/%y")})
        giorno = (giorno.replace(day=28) + timedelta(days=4)).replace(day=1)
    collegamenti = []
    posizioni = {r["a"].pk: r for r in righe}
    for r in righe:
        if r["a"].dopo_id in posizioni:
            p = posizioni[r["a"].dopo_id]
            collegamenti.append(
                {"x1": p["x"] + p["w"], "y1": p["y"] + 9, "x2": r["x"], "y2": r["y"] + 9}
            )
    return {
        "righe": righe,
        "mesi": mesi,
        "collegamenti": collegamenti,
        "larghezza": larghezza,
        "altezza": len(righe) * riga + 30,
    }


# --- candidatura (P4b) ---------------------------------------------------------------------------


def _scarica(contenuto, nome, tipo):
    from django.http import HttpResponse

    r = HttpResponse(contenuto, content_type=tipo)
    r["Content-Disposition"] = f'attachment; filename="{nome}"'
    r["Content-Security-Policy"] = "default-src 'none'; sandbox"
    return r


class PropostaView(PermessoMixin, View):
    """Scrittura guidata della proposta: sezioni con domande guida, testi composti dai dati del
    progetto, riuso dei testi di altri progetti, limite di caratteri."""

    permission_required = "progetti.view_progetto"

    def _puo(self, request, progetto):
        return (
            request.user.has_perm("progetti.gestisci_progetti")
            and progetto.stato == Progetto.Stato.PROGETTAZIONE
        )

    def get(self, request, pk):
        from . import proposta

        progetto = get_object_or_404(Progetto.objects.select_related("bando"), pk=pk)
        modificabile = self._puo(request, progetto)
        sezioni = proposta.prepara_sezioni(progetto) if modificabile else progetto.sezioni_proposta
        for s in sezioni:
            s.simili = proposta.testi_simili(s) if modificabile else []
            s.componibile = s.chiave in proposta.COMPONIBILI
        return render(
            request,
            "progetti/progettazione_proposta.html",
            {
                "progetto": progetto,
                "sezione": "proposta",
                "titolo": "Proposta",
                "sezioni": sezioni,
                "modificabile": modificabile,
                "schema_bando": bool(progetto.bando_id and progetto.bando.sezioni.exists()),
            },
        )

    def post(self, request, pk):
        from . import proposta

        progetto = get_object_or_404(Progetto, pk=pk)
        if not self._puo(request, progetto):
            raise Http404
        p = request.POST
        sezione = get_object_or_404(TestoSezione, pk=p.get("sezione"), progetto=progetto)
        try:
            if p.get("azione") == "componi":
                testo = proposta.componi(progetto, sezione.chiave)
            elif p.get("azione") == "riusa":
                testo = get_object_or_404(TestoSezione, pk=p.get("da")).testo
            else:
                testo = p.get("testo", "")
            proposta.salva_testo(sezione, testo, request.user)
            messages.success(request, f"Sezione «{sezione}» salvata.")
        except proposta.ErroreProposta as e:
            messages.error(request, str(e))
        url = reverse("progetti:proposta", args=[progetto.pk])
        return redirect(f"{url}#sezione-{sezione.pk}")


class CandidaturaView(PermessoMixin, View):
    """Verifica prima dell'invio, documenti (proposta, piano, lettere), protocollo e spedizione."""

    permission_required = "progetti.view_progetto"

    def get(self, request, pk):
        from apps.documenti.models import ModelloStampa
        from apps.protocollo.models import Protocollo

        from . import proposta

        progetto = get_object_or_404(
            Progetto.objects.select_related("bando__finanziatore", "protocollo_candidatura"),
            pk=pk,
        )
        delibera = (
            progetto.passaggi.filter(a=Progetto.Stato.CANDIDATO, delibera__isnull=False)
            .select_related("delibera")
            .last()
        )
        return render(
            request,
            "progetti/progettazione_candidatura.html",
            {
                "progetto": progetto,
                "sezione": "candidatura",
                "titolo": "Candidatura",
                "verifica": proposta.verifica(progetto),
                "delibera": delibera.delibera if delibera else None,
                "partner": progetto.partner.select_related("soggetto"),
                "modelli": ModelloStampa.objects.filter(attivo=True).order_by("nome"),
                "allegati": proposta.allegati_progetto(progetto),
                "mezzi": [
                    (m, e)
                    for m, e in Protocollo.Mezzo.choices
                    if m in ("pec", "email", "raccomandata", "posta", "mano")
                ],
                "puo_protocollare": request.user.has_perm("protocollo.add_protocollo")
                and request.user.has_perm("progetti.gestisci_progetti"),
            },
        )


class DocumentoCandidaturaView(PermessoMixin, View):
    """Proposta in PDF e piano economico in Excel."""

    permission_required = "progetti.view_progetto"

    def get(self, request, pk, tipo):
        from . import proposta

        progetto = get_object_or_404(Progetto.objects.select_related("bando"), pk=pk)
        if tipo == "proposta.pdf":
            r = _scarica(
                proposta.proposta_pdf(progetto),
                proposta.nome_file(progetto, "proposta", "pdf"),
                "application/pdf",
            )
        elif tipo == "piano.xlsx":
            r = _scarica(
                proposta.piano_excel(progetto),
                proposta.nome_file(progetto, "piano-economico", "xlsx"),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        else:
            raise Http404
        from apps.core.audit import Azione, registra

        registra(Azione.ESPORTAZIONE, progetto, utente=request.user, documento=tipo)
        return r


class AzioneCandidaturaView(PermessoMixin, View):
    """Lettera o dichiarazione da un modello di stampa; protocollo in uscita della candidatura."""

    permission_required = "progetti.gestisci_progetti"

    def post(self, request, pk, azione):
        from apps.documenti import servizi as documenti
        from apps.documenti.models import ModelloStampa
        from apps.protocollo import servizi as prot

        from . import proposta

        progetto = get_object_or_404(Progetto.objects.select_related("bando"), pk=pk)
        p = request.POST
        try:
            if azione == "lettera":
                if not request.user.has_perm("documenti.stampa_documento"):
                    raise Http404
                modello = get_object_or_404(ModelloStampa, pk=p.get("modello"), attivo=True)
                partner = (
                    get_object_or_404(Partner, pk=p["partner"], progetto=progetto)
                    if p.get("partner")
                    else None
                )
                bando = progetto.bando
                extra = {
                    "progetto": progetto.titolo,
                    "codice_progetto": progetto.codice,
                    "bando": str(bando) if bando else "",
                    "finanziatore": bando.ente if bando else "",
                    "ruolo_partner": partner.get_ruolo_display().lower() if partner else "",
                }
                soggetti = [partner.soggetto] if partner else []
                pdf, _ = documenti.stampa(modello, soggetti, request.user, extra=extra)
                return _scarica(
                    pdf, f"{progetto.codice}-{documenti.nome_file(modello)}", "application/pdf"
                )
            if azione == "protocolla":
                if not request.user.has_perm("protocollo.add_protocollo"):
                    raise Http404
                scelti = proposta.allegati_progetto(progetto).filter(pk__in=p.getlist("allegato"))
                protocollo = proposta.protocolla(
                    progetto,
                    request.user,
                    mezzo=p.get("mezzo", "pec"),
                    allegati=scelti,
                    proposta=p.get("proposta") == "1",
                    excel=p.get("excel") == "1",
                )
                messages.success(
                    request, f"Candidatura protocollata ({protocollo.segnatura}): ora si spedisce."
                )
                return redirect("protocollo:spedisci", pk=protocollo.pk)
            raise Http404
        except (
            proposta.ErroreProposta,
            prot.OperazioneNonValida,
            documenti.OperazioneNonValida,
        ) as e:
            messages.error(request, " ".join(getattr(e, "messages", None) or [str(e)]))
        return redirect("progetti:candidatura", pk=progetto.pk)


# --- connettore MCP ------------------------------------------------------------------------------


class AssistenteView(PermessoMixin, View):
    """Connettore MCP: attivazione (amministratore) e token personali (mostrati una volta)."""

    permission_required = "progetti.usa_mcp"

    def get(self, request):
        from . import mcp

        nuovo = request.session.pop("token_mcp_nuovo", None)
        return render(request, "progetti/assistente.html", {
            "connettore": ConnettoreMCP.corrente(),
            "token": TokenMCP.objects.filter(utente=request.user),
            "nuovo": nuovo,
            "indirizzo": request.build_absolute_uri(reverse("progetti:mcp")),
            "strumenti": mcp.STRUMENTI,
        })  # fmt: skip

    def post(self, request):
        from apps.core.audit import Azione, registra

        from . import mcp

        p, azione = request.POST, request.POST.get("azione")
        connettore = ConnettoreMCP.corrente()
        if azione == "impostazioni":
            if not request.user.has_perm("progetti.gestisci_mcp"):
                raise Http404
            connettore.attivo = p.get("attivo") == "1"
            connettore.commenti_ammessi = p.get("commenti_ammessi") == "1"
            connettore.save()
            registra(
                Azione.MODIFICA,
                connettore,
                utente=request.user,
                attivo=connettore.attivo,
                commenti=connettore.commenti_ammessi,
            )
            messages.success(request, "Impostazioni del connettore salvate.")
        elif azione == "crea":
            scade = p.get("scade_il") or None
            try:
                scade = timezone.datetime.fromisoformat(scade).date() if scade else None
            except ValueError:
                messages.error(request, "Data di scadenza non valida.")
                return redirect("progetti:assistente")
            token, valore = mcp.crea_token(
                request.user, p.get("nome", ""), commenti=p.get("commenti") == "1", scade_il=scade
            )
            request.session["token_mcp_nuovo"] = valore
        elif azione == "revoca":
            token = get_object_or_404(TokenMCP, pk=p.get("token"), utente=request.user)
            mcp.revoca(token, request.user)
            messages.success(request, f"Token «{token.nome}» revocato.")
        return redirect("progetti:assistente")


# --- esecuzione (P5) -----------------------------------------------------------------------------


class EsecuzioneView(PermessoMixin, View):
    """Centro di costo, consuntivo, volontariato, avanzamento, varianti ed eventi del progetto."""

    permission_required = "progetti.view_progetto"

    def _render(self, request, progetto, ore_form=None, variante_form=None):
        from apps.eventi.models import Evento

        from . import esecuzione

        gestione = request.user.has_perm("progetti.gestisci_progetti")
        attivo = esecuzione.in_esecuzione(progetto)
        imputabili = []
        if gestione and attivo and request.user.has_perm("tesoreria.view_movimento"):
            imputabili = esecuzione.movimenti_imputabili(progetto, request.GET.get("q", ""))
        return render(request, "progetti/progettazione_esecuzione.html", {
            "progetto": progetto, "sezione": "esecuzione", "titolo": "Esecuzione",
            "attivo": attivo, "gestione": gestione and attivo,
            "avanzamento": esecuzione.avanzamento(progetto),
            "consuntivo": esecuzione.consuntivo(progetto),
            "imputazioni": progetto.imputazioni.select_related("movimento", "voce"),
            "imputabili": imputabili, "q": request.GET.get("q", ""),
            "voci": progetto.voci.exclude(categoria=Categoria.VOLONTARIATO),
            "attivita": progetto.attivita.all(), "indicatori": progetto.indicatori.all(),
            "ore": progetto.ore.select_related("soggetto", "attivita")[:200],
            "ore_form": ore_form or OreForm(progetto=progetto, prefix="ore"),
            "tariffa_form": TariffaForm(instance=progetto, prefix="tariffa"),
            "varianti": progetto.varianti.select_related("delibera", "utente"),
            "variante_aperta": esecuzione.variante_aperta(progetto),
            "variante_form": variante_form or VarianteForm(prefix="variante"),
            "eventi": progetto.eventi.all(),
            "eventi_scelta": Evento.objects.exclude(progetti=progetto).order_by("-inizio")[:50],
        })  # fmt: skip

    def get(self, request, pk):
        progetto = get_object_or_404(Progetto.objects.select_related("bando"), pk=pk)
        return self._render(request, progetto)

    def post(self, request, pk):
        from apps.eventi.models import Evento
        from apps.tesoreria.models import Movimento

        from . import esecuzione

        if not request.user.has_perm("progetti.gestisci_progetti"):
            raise Http404
        progetto = get_object_or_404(Progetto.objects.select_related("bando"), pk=pk)
        p, azione = request.POST, request.POST.get("azione")
        try:
            if azione == "imputa":
                if not request.user.has_perm("tesoreria.view_movimento"):
                    raise Http404
                voce = (
                    get_object_or_404(VoceCosto, pk=p["voce"], progetto=progetto)
                    if p.get("voce")
                    else None
                )
                esecuzione.imputa(
                    progetto,
                    get_object_or_404(Movimento, pk=p.get("movimento")),
                    request.user,
                    voce=voce,
                    importo=p.get("importo") or None,
                    contributo=p.get("contributo") == "1",
                    nota=p.get("nota", ""),
                )
                messages.success(request, "Movimento imputato al progetto.")
            elif azione == "togli_imputazione":
                esecuzione.togli_imputazione(
                    get_object_or_404(Imputazione, pk=p.get("imputazione"), progetto=progetto),
                    request.user,
                )
            elif azione == "ore":
                form = OreForm(p, progetto=progetto, prefix="ore")
                if not form.is_valid():
                    return self._render(request, progetto, ore_form=form)
                esecuzione.registra_ore(progetto, request.user, **form.cleaned_data)
                messages.success(request, "Ore registrate.")
            elif azione == "togli_ore":
                esecuzione.togli_ore(
                    get_object_or_404(OreVolontariato, pk=p.get("ore"), progetto=progetto),
                    request.user,
                )
            elif azione == "tariffa":
                form = TariffaForm(p, instance=progetto, prefix="tariffa")
                if form.is_valid():
                    form.save()
                    messages.success(request, "Tariffa del volontariato salvata.")
            elif azione == "attivita":
                a = get_object_or_404(Attivita, pk=p.get("attivita"), progetto=progetto)
                esecuzione.segna_attivita(a, request.user, completata=p.get("completata") == "1")
            elif azione == "indicatore":
                x = get_object_or_404(Indicatore, pk=p.get("indicatore"), progetto=progetto)
                esecuzione.aggiorna_indicatore(x, request.user, valore=p.get("valore", ""))
            elif azione == "apri_variante":
                form = VarianteForm(p, prefix="variante")
                if not form.is_valid():
                    return self._render(request, progetto, variante_form=form)
                esecuzione.apri_variante(progetto, request.user, **form.cleaned_data)
                messages.success(request, "Variante aperta: il piano economico è modificabile.")
                return redirect("progetti:progettazione", pk=progetto.pk, sezione="piano")
            elif azione == "chiudi_variante":
                esecuzione.chiudi_variante(progetto, request.user)
                messages.success(request, "Variante chiusa.")
            elif azione in ("collega_evento", "scollega_evento"):
                evento = get_object_or_404(Evento, pk=p.get("evento"))
                esecuzione.collega_evento(
                    progetto, evento, request.user, collega=azione == "collega_evento"
                )
            else:
                raise Http404
        except (esecuzione.ErroreEsecuzione, ArithmeticError, ValueError) as e:
            messages.error(request, str(e) or "Valore non valido.")
        return redirect("progetti:esecuzione", pk=progetto.pk)


# --- relazioni e rendiconto (P6) -----------------------------------------------------------------


DOCUMENTI_GUIDATI = {
    # documento: (titolo, scheda attiva, introduzione)
    "consiglio": (
        "Relazione al consiglio",
        "consiglio",
        "La relazione da portare in consiglio prima di una decisione sul progetto (avvio, "
        "candidatura, variante, chiusura): si stampa o si invia ai partecipanti della "
        "riunione insieme alla convocazione.",
    ),
    "relazione": (
        "Relazione finale",
        "rendiconto",
        "La relazione finale per il finanziatore e per l'archivio: si scrive durante "
        "l'esecuzione e la rendicontazione.",
    ),
}


class RelazioneView(PermessoMixin, View):
    """Scrittura guidata della relazione al consiglio o della relazione finale."""

    permission_required = "progetti.view_progetto"

    def _moduli(self, documento):
        from . import consiglio, rendiconto

        if documento == "consiglio":
            return (
                consiglio.prepara,
                consiglio.componi,
                consiglio.COMPONIBILI,
                (consiglio.ErroreConsiglio),
            )
        return (
            rendiconto.prepara_relazione,
            rendiconto.componi,
            rendiconto.COMPONIBILI,
            rendiconto.ErroreRendiconto,
        )

    def _modificabile(self, request, progetto, documento):
        if not request.user.has_perm("progetti.gestisci_progetti"):
            return False
        if documento == "consiglio":
            return progetto.aperto
        return progetto.stato in (
            Progetto.Stato.FINANZIATO,
            Progetto.Stato.IN_CORSO,
            Progetto.Stato.RENDICONTAZIONE,
        )

    def get(self, request, pk, documento):
        from . import consiglio, proposta

        if documento not in DOCUMENTI_GUIDATI:
            raise Http404
        progetto = get_object_or_404(Progetto.objects.select_related("bando", "idea"), pk=pk)
        prepara, _, componibili, _ = self._moduli(documento)
        modificabile = self._modificabile(request, progetto, documento)
        sezioni = (
            prepara(progetto) if modificabile else progetto.sezioni.filter(documento=documento)
        )
        for s in sezioni:
            s.simili = proposta.testi_simili(s) if modificabile else []
            s.componibile = s.chiave in componibili
        titolo, scheda, introduzione = DOCUMENTI_GUIDATI[documento]
        return render(
            request,
            "progetti/relazione.html",
            {
                "progetto": progetto,
                "sezione": scheda,
                "titolo": titolo,
                "documento": documento,
                "introduzione": introduzione,
                "sezioni": sezioni,
                "modificabile": modificabile,
                "riunioni": consiglio.riunioni_utili() if documento == "consiglio" else [],
                "puo_inviare": request.user.has_perm("comunicazioni.add_invio"),
            },
        )

    def post(self, request, pk, documento):
        from . import consiglio, proposta

        if documento not in DOCUMENTI_GUIDATI:
            raise Http404
        progetto = get_object_or_404(Progetto, pk=pk)
        if not self._modificabile(request, progetto, documento):
            raise Http404
        _, componi, _, errore = self._moduli(documento)
        p = request.POST
        url = reverse("progetti:relazione", args=[progetto.pk, documento])
        if p.get("azione") == "invia":
            from apps.organi.models import Riunione

            if documento != "consiglio" or not request.user.has_perm("comunicazioni.add_invio"):
                raise Http404
            riunione = get_object_or_404(Riunione, pk=p.get("riunione"))
            try:
                invio = consiglio.invia(
                    progetto, riunione, request.user, punto=p.get("punto") == "1"
                )
            except (consiglio.ErroreConsiglio, ValueError) as e:
                messages.error(request, " ".join(getattr(e, "messages", None) or [str(e)]))
                return redirect(url)
            messages.success(request, "Bozza di invio preparata: controllare e confermare.")
            return redirect("comunicazioni:invio", pk=invio.pk)
        sezione = get_object_or_404(
            TestoSezione, pk=p.get("sezione"), progetto=progetto, documento=documento
        )
        try:
            if p.get("azione") == "componi":
                testo = componi(progetto, sezione.chiave)
            elif p.get("azione") == "riusa":
                testo = get_object_or_404(TestoSezione, pk=p.get("da")).testo
            else:
                testo = p.get("testo", "")
            proposta.salva_testo(sezione, testo, request.user)
            messages.success(request, f"Sezione «{sezione}» salvata.")
        except (errore, proposta.ErroreProposta) as e:
            messages.error(request, str(e))
        return redirect(f"{url}#sezione-{sezione.pk}")


class RendicontoView(PermessoMixin, View):
    """Rendiconto per il finanziatore, verifica prima della chiusura, riuso come modello."""

    permission_required = "progetti.view_progetto"

    def get(self, request, pk):
        from . import rendiconto

        progetto = get_object_or_404(Progetto.objects.select_related("bando"), pk=pk)
        return render(
            request,
            "progetti/progettazione_rendiconto.html",
            {
                "progetto": progetto,
                "sezione": "rendiconto",
                "titolo": "Rendiconto",
                "rendiconto": rendiconto.calcola(progetto),
                "verifica": rendiconto.verifica_chiusura(progetto),
                "puo_scaricare": request.user.has_perm("progetti.gestisci_progetti")
                and request.user.has_perm("tesoreria.view_movimento"),
            },
        )

    def post(self, request, pk):
        from . import rendiconto

        if not request.user.has_perm("progetti.add_progetto"):
            raise Http404
        progetto = get_object_or_404(Progetto, pk=pk)
        try:
            nuovo = rendiconto.riusa(progetto, request.user, titolo=request.POST.get("titolo", ""))
        except rendiconto.ErroreRendiconto as e:
            messages.error(request, str(e))
            return redirect("progetti:rendiconto", pk=progetto.pk)
        messages.success(request, f"Nuovo progetto {nuovo.codice} creato da {progetto.codice}.")
        return redirect(nuovo)


class DocumentoRelazioniView(PermessoMixin, View):
    """PDF della relazione al consiglio (stampa) e documenti del rendiconto (PDF, Excel, ZIP)."""

    permission_required = "progetti.view_progetto"

    def get(self, request, pk, tipo):
        from apps.core.audit import Azione, registra

        from . import consiglio, rendiconto

        progetto = get_object_or_404(Progetto.objects.select_related("bando"), pk=pk)
        if tipo == "consiglio.pdf":
            r = HttpResponse(consiglio.pdf(progetto), content_type="application/pdf")
            modo = "attachment" if request.GET.get("scarica") else "inline"  # inline = stampa
            r["Content-Disposition"] = f'{modo}; filename="{consiglio.nome_file(progetto)}"'
            r["Content-Security-Policy"] = "default-src 'none'; sandbox"
            registra(Azione.ESPORTAZIONE, progetto, utente=request.user, documento=tipo)
            return r
        if not (
            request.user.has_perm("progetti.gestisci_progetti")
            and request.user.has_perm("tesoreria.view_movimento")
        ):
            raise Http404
        nome = f"{progetto.codice}-"
        if tipo == "rendiconto.pdf":
            r = _scarica(
                rendiconto.rendiconto_pdf(progetto), nome + "rendiconto.pdf", "application/pdf"
            )
        elif tipo == "relazione.pdf":
            r = _scarica(
                rendiconto.relazione_pdf(progetto), nome + "relazione-finale.pdf", "application/pdf"
            )
        elif tipo == "rendiconto.xlsx":
            r = _scarica(
                rendiconto.rendiconto_excel(progetto),
                nome + "rendiconto.xlsx",
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        elif tipo == "archivio.zip":
            return _scarica(
                rendiconto.archivio_zip(progetto, request.user),
                nome + "rendiconto.zip",
                "application/zip",
            )
        else:
            raise Http404
        registra(Azione.ESPORTAZIONE, progetto, utente=request.user, documento=tipo)
        return r
