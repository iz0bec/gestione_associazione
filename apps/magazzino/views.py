# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Viste delle scorte: situazione con ricerca, scheda dell'articolo con carico,
# *              scarico e trasferimento, registro dei movimenti, luoghi, acquisti con la prima
# *              nota, conte, delegato al magazzino, stampe (situazione e conta con le firme).
# *              Ogni utente vede solo le sezioni che gli sono assegnate (sezioni.filtra).
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

import csv
import io
from datetime import date

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db.models import Q
from django.forms import formset_factory
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views import View

from apps.anagrafica.servizi import cella_sicura
from apps.core.models import Organizzazione
from apps.core.pdf import risposta_pdf
from apps.core.views import PermessoMixin
from apps.soci import sezioni

from . import servizi
from .forms import (
    AcquistoForm,
    AgganciaForm,
    AnnullaForm,
    ArticoloForm,
    CaricoForm,
    ContaForm,
    DelegatoForm,
    LuogoForm,
    PrimaNotaForm,
    RigaAcquistoForm,
    ScaricoForm,
    TrasferimentoForm,
)
from .models import Acquisto, Articolo, Conta, Delegato, Luogo, Movimento

LETTURA = "magazzino.view_articolo"
MOVIMENTI = "magazzino.movimenta_scorte"
RIGHE_ACQUISTO = 8


def _vedi(qs, utente):
    return sezioni.filtra(qs, utente)


def _errore(request, e):
    messages.error(request, " ".join(e.messages) if isinstance(e, ValidationError) else str(e))


def _errori(form):
    return " ".join(f"{form.fields[c].label if c in form.fields else ''}: {e}".lstrip(": ")
                    for c, errori in form.errors.items() for e in errori)  # fmt: skip


def _articolo(request, pk):
    return get_object_or_404(_vedi(Articolo.objects.select_related("sezione"), request.user),
                             pk=pk)  # fmt: skip


# --- situazione ----------------------------------------------------------------------------------


class ScorteView(PermessoMixin, View):
    permission_required = LETTURA

    def get(self, request):
        g = request.GET
        qs = _vedi(Articolo.objects.select_related("sezione"), request.user)
        if g.get("archiviati") != "1":
            qs = qs.filter(attivo=True)
        if g.get("categoria"):
            qs = qs.filter(categoria=g["categoria"])
        if g.get("sezione"):
            qs = qs.filter(sezione__isnull=True) if g["sezione"] == "0" else qs.filter(
                sezione_id=g["sezione"])  # fmt: skip
        for parola in (g.get("q") or "").split():
            qs = qs.filter(Q(nome__icontains=parola) | Q(codice__icontains=parola))
        righe = servizi.situazione(qs)
        problemi = g.get("vista") == "problemi"
        if problemi:
            righe = [a for a in righe if a.problemi]
        ctx = {
            "righe": righe, "problemi": problemi, "categorie": Articolo.Categoria.choices,
            "valore": servizi.valore_totale(righe),
            "da_riordinare": sum(1 for a in righe if a.da_riordinare),
            "in_scadenza": sum(len(a.scaduti) + len(a.in_scadenza) for a in righe),
            "multisezione": sezioni.multisezione(),
            "sezioni": sezioni.sezioni_di(request.user),
            "acquisti_da_registrare": _vedi(Acquisto.objects, request.user)
            .filter(stato=Acquisto.Stato.DA_REGISTRARE).count(),
            "senza_luoghi": not _vedi(Luogo.objects.filter(attivo=True), request.user).exists(),
            "senza_articoli": not _vedi(Articolo.objects, request.user).exists(),
        }  # fmt: skip
        formato = g.get("formato")
        if formato == "csv":
            return self._csv(righe)
        if formato == "pdf":
            sezione = None
            if g.get("sezione") and g["sezione"] != "0":
                sezione = sezioni.sezioni_di(request.user).filter(pk=g["sezione"]).first()
            return risposta_pdf("magazzino/pdf/situazione.html", {
                **ctx, "oggi": date.today(), "organizzazione": Organizzazione.corrente(),
                "sezione": sezione,
            }, "scorte.pdf")  # fmt: skip
        if request.htmx and not request.htmx.boosted:
            return render(request, "magazzino/scorte.html#tabella", ctx)
        return render(request, "magazzino/scorte.html", ctx)

    def _csv(self, righe):
        buffer = io.StringIO()
        w = csv.writer(buffer, delimiter=";")
        w.writerow(["Sezione", "Articolo", "Codice", "Categoria", "Giacenza", "Unità",
                    "Scorta minima", "Costo medio", "Valore", "Lotti scaduti",
                    "Lotti in scadenza"])  # fmt: skip
        for a in righe:
            riga = [a.sezione or "", a.nome, a.codice, a.get_categoria_display(), a.giacenza,
                    a.unita, a.scorta_minima if a.scorta_minima is not None else "",
                    a.costo_medio if a.costo_medio is not None else "",
                    a.valore if a.valore is not None else "",
                    ", ".join(lt.codice for lt in a.scaduti),
                    ", ".join(lt.codice for lt in a.in_scadenza)]  # fmt: skip
            w.writerow([cella_sicura(v) for v in riga])
        r = HttpResponse("﻿" + buffer.getvalue(), content_type="text/csv; charset=utf-8")
        r["Content-Disposition"] = 'attachment; filename="scorte.csv"'
        return r


# --- articoli ------------------------------------------------------------------------------------


class _Modulo(PermessoMixin, View):
    """Pagina con un modulo (articolo o luogo)."""

    modello = forma = None
    titolo = ""

    def _oggetto(self, request, pk):
        if pk is None:
            return None
        return get_object_or_404(_vedi(self.modello.objects, request.user), pk=pk)

    def get(self, request, pk=None):
        oggetto = self._oggetto(request, pk)
        return self._pagina(request, self.forma(instance=oggetto, utente=request.user), oggetto)

    def post(self, request, pk=None):
        oggetto = self._oggetto(request, pk)
        form = self.forma(request.POST, instance=oggetto, utente=request.user)
        if form.is_valid():
            if form.cleaned_data.get("sezione"):
                sezioni.controlla(request.user, form.cleaned_data["sezione"].pk)
            try:
                salvato = servizi.salva(form, request.user)
                messages.success(request, "Salvato.")
                return redirect(self.dopo(salvato))
            except ValidationError as e:
                form.add_error(None, e)
        return self._pagina(request, form, oggetto)

    def _pagina(self, request, form, oggetto):
        return render(request, "magazzino/modulo.html", {
            "form": form, "oggetto": oggetto,
            "titolo": f"Modifica {oggetto}" if oggetto else self.titolo,
            "indietro": self.dopo(oggetto) if oggetto else reverse(self.elenco),
        })  # fmt: skip


class ArticoloNuovoView(_Modulo):
    permission_required = "magazzino.add_articolo"
    modello, forma, titolo, elenco = Articolo, ArticoloForm, "Nuovo articolo", "magazzino:scorte"

    def dopo(self, oggetto):
        return oggetto.get_absolute_url()


class ArticoloModificaView(ArticoloNuovoView):
    permission_required = "magazzino.change_articolo"


class ArticoloView(PermessoMixin, View):
    permission_required = LETTURA

    def get(self, request, pk):
        a = _articolo(request, pk)
        servizi.situazione([a])
        movimenti = (a.movimenti.select_related("luogo", "lotto", "soggetto", "servizio",
                                                "evento", "acquisto")
                     .order_by("-data", "-pk")[:100])  # fmt: skip
        ctx = {
            "articolo": a,
            "giacenze": servizi.giacenze_articolo(a),
            "movimenti": movimenti,
            "luoghi_vuoti": not Luogo.objects.filter(sezione=a.sezione, attivo=True).exists(),
        }
        if request.user.has_perm(MOVIMENTI):
            ctx.update(form_carico=CaricoForm(articolo=a, prefix="car"),
                       form_scarico=ScaricoForm(articolo=a, prefix="sca"),
                       form_trasferimento=TrasferimentoForm(articolo=a, utente=request.user,
                                                            prefix="tra"))  # fmt: skip
        return render(request, "magazzino/articolo.html", ctx)


class _Movimento(PermessoMixin, View):
    permission_required = MOVIMENTI
    http_method_names = ["post"]

    def post(self, request, pk):
        a = _articolo(request, pk)
        form = self.form(request, a)
        if not form.is_valid():
            messages.error(request, _errori(form))
            return redirect(a)
        try:
            self.esegui(request, a, form.cleaned_data)
            messages.success(request, "Movimento registrato.")
        except ValidationError as e:
            _errore(request, e)
        return redirect(a)


class CaricoView(_Movimento):
    def form(self, request, a):
        return CaricoForm(request.POST, articolo=a, prefix="car")

    def esegui(self, request, a, d):
        servizi.carica(a, d["luogo"], d["quantita"], causale=d["causale"], data=d["data"],
                       utente=request.user, lotto=d.get("lotto", ""), scadenza=d.get("scadenza"),
                       costo_unitario=d["costo_unitario"], soggetto=d["soggetto"],
                       controparte_testo=d["controparte_testo"]
                       or (d["soggetto"].intestazione if d["soggetto"] else ""),
                       motivo=d["motivo"])  # fmt: skip


class ScaricoView(_Movimento):
    def form(self, request, a):
        return ScaricoForm(request.POST, articolo=a, prefix="sca")

    def esegui(self, request, a, d):
        servizi.scarica(a, d["luogo"], d["quantita"], causale=d["causale"], data=d["data"],
                        utente=request.user, lotto=d.get("lotto"), soggetto=d["soggetto"],
                        motivo=d["motivo"], servizio=d["servizio"], evento=d["evento"],
                        progetto=d["progetto"])  # fmt: skip


class TrasferimentoView(_Movimento):
    def form(self, request, a):
        return TrasferimentoForm(request.POST, articolo=a, utente=request.user, prefix="tra")

    def esegui(self, request, a, d):
        arrivo = d["a"]
        if arrivo.sezione_id == a.sezione_id:
            servizi.trasferisci(a, d["da"], arrivo, d["quantita"], data=d["data"],
                                utente=request.user, lotto=d.get("lotto"),
                                motivo=d["motivo"])  # fmt: skip
        else:
            servizi.cedi(a, d["da"], d["quantita"], luogo_arrivo=arrivo, data=d["data"],
                         utente=request.user, lotto=d.get("lotto"), motivo=d["motivo"])  # fmt: skip


# --- movimenti -----------------------------------------------------------------------------------


class MovimentiView(PermessoMixin, View):
    permission_required = LETTURA

    def get(self, request):
        g = request.GET
        qs = sezioni.filtra(Movimento.objects, request.user, "articolo__sezione").select_related(
            "articolo", "luogo", "lotto", "soggetto", "servizio", "evento", "progetto")  # fmt: skip
        if g.get("causale"):
            qs = qs.filter(causale=g["causale"])
        if g.get("da"):
            qs = qs.filter(data__gte=g["da"])
        if g.get("a"):
            qs = qs.filter(data__lte=g["a"])
        for parola in (g.get("q") or "").split():
            qs = qs.filter(Q(articolo__nome__icontains=parola) | Q(motivo__icontains=parola)
                           | Q(soggetto__cognome__icontains=parola)
                           | Q(controparte_testo__icontains=parola))  # fmt: skip
        qs = qs.order_by("-data", "-pk")
        if g.get("formato") == "csv":
            return self._csv(qs)
        pagina = Paginator(qs, 50).get_page(g.get("page"))
        ctx = {"page_obj": pagina, "causali": Movimento.Causale.choices}
        if request.htmx and not request.htmx.boosted:
            return render(request, "magazzino/movimenti.html#tabella", ctx)
        return render(request, "magazzino/movimenti.html", ctx)

    def _csv(self, qs):
        buffer = io.StringIO()
        w = csv.writer(buffer, delimiter=";")
        w.writerow(["Data", "Articolo", "Causale", "Carico", "Scarico", "Unità", "Luogo", "Lotto",
                    "Costo unitario", "Valore", "Persona o controparte", "Riferimento", "Motivo",
                    "Annullato"])  # fmt: skip
        for m in qs:
            rif = m.servizio or m.evento or m.progetto or (m.acquisto or "")
            riga = [f"{m.data:%d/%m/%Y}", m.articolo.nome, m.get_causale_display(),
                    m.quantita if m.carico else "", "" if m.carico else m.quantita,
                    m.articolo.unita, m.luogo.nome, m.lotto.codice if m.lotto else "",
                    m.costo_unitario if m.costo_unitario is not None else "",
                    m.valore if m.valore is not None else "",
                    m.soggetto.nome_completo if m.soggetto else m.controparte_testo, rif,
                    m.motivo, m.motivo_annullamento if m.annullato else ""]  # fmt: skip
            w.writerow([cella_sicura(v) for v in riga])
        r = HttpResponse("﻿" + buffer.getvalue(), content_type="text/csv; charset=utf-8")
        r["Content-Disposition"] = 'attachment; filename="movimenti-scorte.csv"'
        return r


class AnnullaView(PermessoMixin, View):
    permission_required = MOVIMENTI

    def _movimento(self, request, pk):
        qs = sezioni.filtra(Movimento.objects, request.user, "articolo__sezione")
        return get_object_or_404(qs.select_related("articolo", "luogo"), pk=pk)

    def get(self, request, pk):
        m = self._movimento(request, pk)
        return render(request, "magazzino/annulla.html", {"movimento": m, "form": AnnullaForm()})

    def post(self, request, pk):
        m = self._movimento(request, pk)
        form = AnnullaForm(request.POST)
        if form.is_valid():
            try:
                servizi.annulla(m, form.cleaned_data["motivo"], request.user)
                messages.success(request, "Movimento annullato.")
                return redirect(m.articolo)
            except ValidationError as e:
                form.add_error(None, e)
        return render(request, "magazzino/annulla.html", {"movimento": m, "form": form})


# --- luoghi --------------------------------------------------------------------------------------


class LuoghiView(PermessoMixin, View):
    permission_required = "magazzino.view_luogo"

    def get(self, request):
        luoghi = _vedi(Luogo.objects.select_related("sezione"), request.user).order_by(
            "-attivo", "sezione__nome", "nome")  # fmt: skip
        return render(request, "magazzino/luoghi.html", {
            "luoghi": luoghi, "multisezione": sezioni.multisezione()})  # fmt: skip


class LuogoNuovoView(_Modulo):
    permission_required = "magazzino.add_luogo"
    modello, forma, titolo, elenco = Luogo, LuogoForm, "Nuovo luogo", "magazzino:luoghi"

    def dopo(self, oggetto):
        return reverse("magazzino:luoghi")


class LuogoModificaView(LuogoNuovoView):
    permission_required = "magazzino.change_luogo"


# --- acquisti ------------------------------------------------------------------------------------


RigheAcquisto = formset_factory(RigaAcquistoForm, extra=RIGHE_ACQUISTO, max_num=40)


class AcquistiView(PermessoMixin, View):
    permission_required = "magazzino.view_acquisto"

    def get(self, request):
        qs = _vedi(Acquisto.objects.select_related("movimento__esercizio"), request.user)
        da_registrare = request.GET.get("stato") == "da_registrare"
        if da_registrare:
            qs = qs.filter(stato=Acquisto.Stato.DA_REGISTRARE)
        pagina = Paginator(qs.order_by("-data", "-pk"), 30).get_page(request.GET.get("page"))
        return render(
            request, "magazzino/acquisti.html", {"page_obj": pagina, "da_registrare": da_registrare}
        )


class AcquistoNuovoView(PermessoMixin, View):
    permission_required = MOVIMENTI

    def _righe(self, request, data=None):
        articoli = _vedi(Articolo.objects.filter(attivo=True).select_related("sezione"),
                         request.user).order_by("sezione__nome", "nome")  # fmt: skip
        luoghi = _vedi(Luogo.objects.filter(attivo=True).select_related("sezione"),
                       request.user).order_by("sezione__nome", "nome")  # fmt: skip
        return RigheAcquisto(data, prefix="righe",
                             form_kwargs={"articoli": articoli, "luoghi": luoghi})  # fmt: skip

    def get(self, request):
        return self._pagina(request, AcquistoForm(utente=request.user), self._righe(request))

    def post(self, request):
        form = AcquistoForm(request.POST, utente=request.user)
        righe = self._righe(request, request.POST)
        if form.is_valid() and righe.is_valid():
            d = form.cleaned_data
            sezione = d.get("sezione")
            if sezione:
                sezioni.controlla(request.user, sezione.pk)
            elenco = [r.cleaned_data for r in righe if r.cleaned_data.get("articolo")]
            try:
                acquisto = servizi.registra_acquisto({
                    "sezione": sezione, "data": d["data"], "fornitore": d["fornitore"],
                    "fornitore_testo": d["fornitore_testo"][:200], "documento": d["documento"],
                    "note": d["note"],
                }, elenco, request.user)  # fmt: skip
                messages.success(request, "Acquisto registrato: la prima nota è proposta alla "
                                 "tesoreria.")  # fmt: skip
                return redirect(acquisto)
            except ValidationError as e:
                form.add_error(None, e)
        return self._pagina(request, form, righe)

    def _pagina(self, request, form, righe):
        return render(request, "magazzino/acquisto_nuovo.html", {"form": form, "righe": righe})


def _acquisto(request, pk):
    return get_object_or_404(_vedi(Acquisto.objects.select_related("movimento__esercizio"),
                                   request.user), pk=pk)  # fmt: skip


class AcquistoView(PermessoMixin, View):
    permission_required = "magazzino.view_acquisto"

    def get(self, request, pk):
        a = _acquisto(request, pk)
        ctx = {"acquisto": a, "righe": a.righe.select_related("articolo", "luogo", "lotto")}
        if a.stato == Acquisto.Stato.DA_REGISTRARE and request.user.has_perm(
                "tesoreria.add_movimento"):  # fmt: skip
            ctx["form_prima_nota"] = PrimaNotaForm(prefix="pn", initial={
                "data": a.data,
                "descrizione": f"Acquisto di materiale: {a.fornitore_testo}"})  # fmt: skip
            ctx["form_aggancia"] = AgganciaForm(acquisto=a, prefix="ag")
        return render(request, "magazzino/acquisto.html", ctx)


class PrimaNotaView(PermessoMixin, View):
    permission_required = "tesoreria.add_movimento"
    http_method_names = ["post"]

    def post(self, request, pk, modo):
        a = _acquisto(request, pk)
        try:
            if modo == "registra":
                form = PrimaNotaForm(request.POST, prefix="pn")
                if not form.is_valid():
                    raise ValidationError(_errori(form))
                d = form.cleaned_data
                m = servizi.registra_in_prima_nota(a, data=d["data"], conto=d["conto"],
                                                   voce=d["voce"], utente=request.user,
                                                   descrizione=d["descrizione"])  # fmt: skip
                messages.success(request, f"Registrato in prima nota: movimento {m.codice}.")
            elif modo == "aggancia":
                form = AgganciaForm(request.POST, acquisto=a, prefix="ag")
                if not form.is_valid():
                    raise ValidationError(_errori(form))
                servizi.aggancia_movimento(a, form.cleaned_data["movimento"], request.user)
                messages.success(request, "Acquisto agganciato al movimento di prima nota.")
            else:
                raise Http404
        except ValidationError as e:
            _errore(request, e)
        return redirect(a)


# --- conte ---------------------------------------------------------------------------------------


class ConteView(PermessoMixin, View):
    permission_required = "magazzino.view_conta"

    def get(self, request):
        conte = _vedi(Conta.objects.select_related("luogo"), request.user)[:100]
        luoghi = _vedi(Luogo.objects.filter(attivo=True), request.user)
        return render(request, "magazzino/conte.html", {"conte": conte, "luoghi": luoghi})


class ContaNuovaView(PermessoMixin, View):
    permission_required = MOVIMENTI

    def _luogo(self, request):
        pk = request.GET.get("luogo") or request.POST.get("luogo")
        if not pk or not str(pk).isdigit():
            raise Http404
        return get_object_or_404(_vedi(Luogo.objects.filter(attivo=True), request.user), pk=pk)

    def get(self, request):
        luogo = self._luogo(request)
        form = ContaForm(righe=servizi.righe_da_contare(luogo))
        return render(request, "magazzino/conta_nuova.html", {"luogo": luogo, "form": form})

    def post(self, request):
        luogo = self._luogo(request)
        form = ContaForm(request.POST, righe=servizi.righe_da_contare(luogo))
        if form.is_valid():
            try:
                conta = servizi.registra_conta(
                    luogo, data=form.cleaned_data["data"],
                    eseguita_da=form.cleaned_data["eseguita_da"], conteggi=form.conteggi(),
                    note=form.cleaned_data["note"], utente=request.user,
                )  # fmt: skip
                messages.success(request, f"Conta registrata: {len(conta.differenze)} "
                                 "differenze rettificate.")  # fmt: skip
                return redirect("magazzino:conte")
            except ValidationError as e:
                form.add_error(None, e)
        return render(request, "magazzino/conta_nuova.html", {"luogo": luogo, "form": form})


class ContaPdfView(PermessoMixin, View):
    permission_required = "magazzino.view_conta"

    def get(self, request, pk):
        conta = get_object_or_404(_vedi(Conta.objects.select_related("luogo", "sezione"),
                                        request.user), pk=pk)  # fmt: skip
        return risposta_pdf("magazzino/pdf/conta.html", {
            "conta": conta, "organizzazione": Organizzazione.corrente()},
            f"conta_{conta.data:%Y%m%d}_{conta.pk}.pdf")  # fmt: skip


# --- delegato ------------------------------------------------------------------------------------


class DelegatoView(PermessoMixin, View):
    permission_required = "magazzino.view_delegato"

    def _contesto(self, request, form=None):
        oggi = date.today()
        ambiti = [None] if not sezioni.limitato(request.user) else []
        if sezioni.multisezione():
            ambiti += list(sezioni.sezioni_di(request.user))
        responsabili = []
        for s in ambiti:
            persona, ruolo = servizi.responsabile(oggi, s)
            responsabili.append({"sezione": s, "persona": persona, "ruolo": ruolo})
        ctx = {"responsabili": responsabili, "multisezione": sezioni.multisezione(),
               "storico": _vedi(Delegato.objects.select_related("soggetto", "sezione"),
                                request.user)[:50]}  # fmt: skip
        if request.user.has_perm("magazzino.add_delegato"):
            ctx["form"] = form or DelegatoForm(utente=request.user)
        return ctx

    def get(self, request):
        return render(request, "magazzino/delegato.html", self._contesto(request))

    def post(self, request):
        if not request.user.has_perm("magazzino.add_delegato"):
            raise Http404
        form = DelegatoForm(request.POST, utente=request.user)
        if form.is_valid():
            d = form.cleaned_data
            if d.get("sezione"):
                sezioni.controlla(request.user, d["sezione"].pk)
            try:
                servizi.nomina_delegato(sezione=d.get("sezione"), soggetto=d["soggetto"],
                                        dal=d["dal"], note=d["note"],
                                        utente=request.user)  # fmt: skip
                messages.success(request, "Delegato al magazzino nominato.")
                return redirect("magazzino:delegato")
            except ValidationError as e:
                form.add_error(None, e)
        return render(request, "magazzino/delegato.html", self._contesto(request, form))


class TerminaDelegatoView(PermessoMixin, View):
    permission_required = "magazzino.change_delegato"
    http_method_names = ["post"]

    def post(self, request, pk):
        d = get_object_or_404(_vedi(Delegato.objects, request.user), pk=pk)
        try:
            al = date.fromisoformat(request.POST.get("al") or date.today().isoformat())
            servizi.termina_delegato(d, al, request.user)
            messages.success(request, "Incarico terminato: risponde il tesoriere.")
        except ValueError:
            messages.error(request, "Data non valida.")
        except ValidationError as e:
            _errore(request, e)
        return redirect("magazzino:delegato")


# --- DPI monouso dal Patrimonio ------------------------------------------------------------------


class MonousoView(PermessoMixin, View):
    """Anteprima e passaggio dei DPI monouso del Patrimonio nelle Scorte."""

    permission_required = ("magazzino.movimenta_scorte", "patrimonio.change_bene")

    def _luoghi(self, request):
        return _vedi(Luogo.objects.filter(attivo=True), request.user).order_by("nome")

    def get(self, request):
        from . import monouso

        luoghi = self._luoghi(request)
        scelto = luoghi.filter(pk=request.GET.get("luogo") or 0).first() or luoghi.first()
        return render(request, "magazzino/monouso.html", {
            "righe": monouso.anteprima(scelto.sezione if scelto else None),
            "luoghi": luoghi, "scelto": scelto,
        })  # fmt: skip

    def post(self, request):
        from . import monouso

        luogo = get_object_or_404(self._luoghi(request), pk=request.POST.get("luogo") or 0)
        fatti, errori = monouso.porta(request.user, luogo=luogo)
        if fatti:
            messages.success(request, f"Passati nelle Scorte: {len(fatti)} articoli.")
        for e in errori:
            messages.error(request, e)
        if not fatti and not errori:
            messages.info(request, "Nessun DPI monouso da passare.")
        return redirect("magazzino:scorte")
