# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Viste del servizio civile: progetti, operatori, foglio presenze mensile
# *              (compilazione, import dal terminale, PDF da firmare). L'OLP vede solo i suoi.
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

from datetime import date

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views import View

from apps.core import moduli
from apps.core.models import Organizzazione
from apps.core.pdf import risposta_pdf
from apps.core.views import PermessoMixin

from . import servizi
from .forms import OperatoreForm, ProgettoForm
from .models import Giornata, Progetto

GESTIONE = "serviziocivile.gestisci_scu"


def _mese(anno, mese):
    if not (2000 <= anno <= 2100 and 1 <= mese <= 12):
        raise Http404
    return anno, mese


class ElencoView(PermessoMixin, View):
    permission_required = "serviziocivile.view_operatore"

    def get(self, request):
        progetti = list(servizi.progetti_di(request.user).prefetch_related("operatori__soggetto"))
        ctx = {
            "progetti": progetti,
            "gestisce": servizi.gestisce(request.user),
            "richieste": servizi.richieste_da_decidere(request.user),
        }
        if ctx["gestisce"]:
            ctx["sovraccarichi"] = list(servizi.olp_sovraccarichi())
        return render(request, "serviziocivile/elenco.html", ctx)


class _ModuloView(PermessoMixin, View):
    permission_required = GESTIONE
    template_name = "serviziocivile/modulo.html"

    def _render(self, request, form, **ctx):
        return render(request, self.template_name, {"form": form, **ctx})


class ProgettoNuovoView(_ModuloView):
    def get(self, request):
        return self._render(request, ProgettoForm(), titolo="Nuovo progetto")

    def post(self, request):
        form = ProgettoForm(request.POST)
        if form.is_valid():
            p = servizi.salva_progetto(form, request.user)
            messages.success(request, "Progetto salvato.")
            return redirect(p)
        return self._render(request, form, titolo="Nuovo progetto")


class ProgettoModificaView(_ModuloView):
    def get(self, request, pk):
        p = get_object_or_404(Progetto, pk=pk)
        return self._render(request, ProgettoForm(instance=p), titolo=f"Modifica: {p}", indietro=p)

    def post(self, request, pk):
        p = get_object_or_404(Progetto, pk=pk)
        form = ProgettoForm(request.POST, instance=p)
        if form.is_valid():
            servizi.salva_progetto(form, request.user)
            messages.success(request, "Progetto salvato.")
            return redirect(p)
        return self._render(request, form, titolo=f"Modifica: {p}", indietro=p)


class ProgettoView(PermessoMixin, View):
    permission_required = "serviziocivile.view_progetto"

    def get(self, request, pk):
        p = get_object_or_404(servizi.progetti_di(request.user), pk=pk)
        return render(request, "serviziocivile/progetto.html", {
            "p": p, "righe": servizi.riepilogo_progetto(p, request.user),
            "gestisce": servizi.gestisce(request.user),
        })  # fmt: skip


class OperatoreNuovoView(_ModuloView):
    def get(self, request, pk):
        p = get_object_or_404(Progetto, pk=pk)
        return self._render(request, OperatoreForm(progetto=p), titolo="Nuovo operatore volontario",
                            indietro=p)  # fmt: skip

    def post(self, request, pk):
        p = get_object_or_404(Progetto, pk=pk)
        form = OperatoreForm(request.POST, progetto=p)
        if form.is_valid():
            try:
                op = servizi.salva_operatore(form, request.user)
            except ValidationError as e:
                form.add_error(None, e)
            else:
                messages.success(request, "Operatore volontario inserito.")
                return redirect(op)
        return self._render(request, form, titolo="Nuovo operatore volontario", indietro=p)


class OperatoreModificaView(_ModuloView):
    def _op(self, pk):
        return get_object_or_404(servizi.operatori_di(self.request.user), pk=pk)

    def get(self, request, pk):
        op = self._op(pk)
        return self._render(request, OperatoreForm(instance=op, progetto=op.progetto),
                            titolo=f"Modifica: {op}", indietro=op)  # fmt: skip

    def post(self, request, pk):
        op = self._op(pk)
        form = OperatoreForm(request.POST, instance=op, progetto=op.progetto)
        if form.is_valid():
            try:
                servizi.salva_operatore(form, request.user)
            except ValidationError as e:
                form.add_error(None, e)
            else:
                messages.success(request, "Operatore volontario salvato.")
                return redirect(op)
        return self._render(request, form, titolo=f"Modifica: {op}", indietro=op)


class FoglioView(PermessoMixin, View):
    """Foglio presenze del mese: una riga per giorno."""

    permission_required = "serviziocivile.view_giornata"

    def _contesto(self, op, anno, mese):
        dati = servizi.foglio(op, anno, mese)
        prec = (anno - 1, 12) if mese == 1 else (anno, mese - 1)
        succ = (anno + 1, 1) if mese == 12 else (anno, mese + 1)
        return {
            "op": op, "p": op.progetto, "anno": anno, "mese": mese, **dati,
            "avvisi": servizi.controlli(op, anno, mese, dati), "tipi": Giornata.Tipo.choices,
            "prec": prec, "succ": succ, "monte": servizi.monte_ore(op),
            "gestisce": servizi.gestisce(self.request.user),
            "teoriche": servizi.ore_giorno_teoriche(op.progetto),
            "presenze": moduli.attivo("presenze"),
            "richieste": op.richieste.all()[:20],
        }  # fmt: skip

    def _op_mese(self, pk, anno, mese):
        op = get_object_or_404(servizi.operatori_di(self.request.user), pk=pk)
        if anno is None:
            oggi = date.today()
            giorno = min(max(oggi, op.dal), servizi.fine_effettiva(op))
            anno, mese = giorno.year, giorno.month
        return op, *_mese(anno, mese)

    def get(self, request, pk, anno=None, mese=None):
        op, anno, mese = self._op_mese(pk, anno, mese)
        return render(request, "serviziocivile/foglio.html", self._contesto(op, anno, mese))

    def post(self, request, pk, anno=None, mese=None):
        if not request.user.has_perm("serviziocivile.change_giornata"):
            raise Http404
        op, anno, mese = self._op_mese(pk, anno, mese)
        errori, salvate = [], 0
        for giorno in servizi.giorni_mese(anno, mese):
            n = giorno.day
            if f"tipo_{n}" not in request.POST or not servizi.in_servizio(op, giorno):
                continue
            tipo = request.POST.get(f"tipo_{n}", "")
            ore = (request.POST.get(f"ore_{n}") or "0").replace(",", ".")
            try:
                servizi.salva_giornata(op, giorno, request.user, tipo=tipo, ore=ore,
                                       attivita=request.POST.get(f"att_{n}", ""))  # fmt: skip
                salvate += 1
            except (ValidationError, ArithmeticError, ValueError) as e:
                errori.extend(getattr(e, "messages", [f"{giorno:%d/%m}: ore non valide."]))
        for e in errori:
            messages.error(request, e)
        if not errori:
            messages.success(request, "Foglio presenze salvato.")
        return redirect(reverse("serviziocivile:foglio", args=[op.pk, anno, mese]))


class DecidiView(PermessoMixin, View):
    """L'OLP (o il responsabile) accoglie o respinge una richiesta dall'area personale."""

    permission_required = "serviziocivile.change_giornata"
    http_method_names = ["post"]

    def post(self, request, pk):
        r = get_object_or_404(servizi.richieste_da_decidere(request.user), pk=pk)
        accolta = request.POST.get("esito") == "accolta"
        try:
            servizi.decidi(r, request.user, accolta=accolta,
                           risposta=request.POST.get("risposta", ""))  # fmt: skip
        except ValidationError as e:
            for m in e.messages:
                messages.error(request, m)
        else:
            nel_foglio = accolta and r.tipo != "altro"
            messages.success(request, "Richiesta accolta: giorni segnati nel foglio presenze."
                             if nel_foglio else "Risposta registrata.")  # fmt: skip
        if request.POST.get("torna") == "foglio":
            return redirect(r.operatore)
        return redirect("serviziocivile:elenco")


class ImportaView(PermessoMixin, View):
    permission_required = "serviziocivile.change_giornata"
    http_method_names = ["post"]

    def post(self, request, pk, anno, mese):
        op = get_object_or_404(servizi.operatori_di(request.user), pk=pk)
        anno, mese = _mese(anno, mese)
        n = servizi.importa_presenze(op, anno, mese, request.user)
        messages.success(request, f"Giornate importate dalle Presenze: {n}.")
        return redirect(reverse("serviziocivile:foglio", args=[op.pk, anno, mese]))


class FoglioPdfView(PermessoMixin, View):
    permission_required = "serviziocivile.view_giornata"

    def get(self, request, pk, anno, mese):
        op = get_object_or_404(servizi.operatori_di(request.user), pk=pk)
        anno, mese = _mese(anno, mese)
        dati = servizi.foglio(op, anno, mese)
        ctx = {"op": op, "p": op.progetto, "anno": anno, "mese": mese, **dati,
               "organizzazione": Organizzazione.corrente()}  # fmt: skip
        nome = f"presenze_scu_{op.soggetto.cognome}_{anno}_{mese:02d}.pdf".replace(" ", "_")
        return risposta_pdf("serviziocivile/pdf/foglio.html", ctx, nome)
