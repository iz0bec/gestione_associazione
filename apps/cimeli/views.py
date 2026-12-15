# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Viste dei cimeli: elenco con stato della tutela e armi (anche PDF), scheda,
# *              foto; catalogo pubblico e foto pubbliche (mai valori, ubicazioni o custodia).
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db.models import Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.decorators import method_decorator
from django.views import View
from django.views.decorators.cache import never_cache
from django.views.generic import TemplateView

from apps.core.immagini import risposta_immagine
from apps.core.models import Organizzazione
from apps.core.pdf import risposta_pdf
from apps.core.views import PermessoMixin
from apps.patrimonio.models import Bene

from . import servizi
from .forms import FotoCimelioForm, SchedaCimelioForm
from .models import FotoCimelio

LETTURA = "cimeli.view_schedacimelio"
FILTRI = [
    ("", "Tutti"),
    ("tutelati", "Tutelati o da verificare"),
    ("da_datare", "Da datare"),
    ("armi", "Armi"),
    ("catalogo", "Nel catalogo"),
]


def _errore(request, e):
    for m in getattr(e, "messages", [str(e)]):
        messages.error(request, m)


class CimeliView(PermessoMixin, TemplateView):
    permission_required = LETTURA
    template_name = "cimeli/elenco.html"

    def righe(self):
        r = self.request.GET
        beni = servizi.cimeli().exclude(stato=Bene.Stato.USCITO)
        if q := r.get("q", "").strip():
            beni = beni.filter(
                Q(nome__icontains=q) | Q(cimelio__datazione__icontains=q)
                | Q(cimelio__appartenuto_a__icontains=q) | Q(cimelio__storia__icontains=q)
            )  # fmt: skip
        filtro = r.get("filtro", "")
        if filtro == "armi":
            beni = beni.filter(cimelio__arma__gt="")
        elif filtro == "catalogo":
            beni = beni.filter(cimelio__catalogo=True, pubblico=True)
        righe = servizi.con_stato(beni.order_by("categoria__ordine", "categoria__nome", "numero"))
        for b in righe:
            b.n_foto = b.foto_cimelio.count() + (1 if b.foto else 0)
        if filtro == "tutelati":
            righe = [b for b in righe if b.stato_c in servizi.PROTETTI]
        elif filtro == "da_datare":
            righe = [b for b in righe if b.stato_c == servizi.DA_DATARE]
        return righe

    def get(self, request, *args, **kwargs):
        righe = self.righe()
        filtro = request.GET.get("filtro", "")
        if request.GET.get("formato") == "pdf":
            return risposta_pdf("cimeli/pdf/registro.html", {
                "righe": righe, "organizzazione": Organizzazione.corrente(),
                "filtro": dict(FILTRI).get(filtro, ""),
                "custodia": request.user.has_perm("cimeli.change_schedacimelio"),
            }, "registro_cimeli.pdf")  # fmt: skip
        return render(request, self.template_name, {
            "righe": righe, "filtri": FILTRI, "filtro": filtro, "q": request.GET.get("q", ""),
            "protetti": sum(b.stato_c in servizi.PROTETTI for b in righe),
        })  # fmt: skip


class SchedaView(PermessoMixin, View):
    permission_required = "cimeli.change_schedacimelio"
    template_name = "cimeli/scheda.html"

    def _bene(self, pk):
        bene = get_object_or_404(Bene.objects.select_related("categoria"), pk=pk)
        if not servizi.attivo():
            raise Http404
        return bene

    def get(self, request, pk):
        bene = self._bene(pk)
        form = SchedaCimelioForm(instance=servizi.scheda(bene))
        return render(request, self.template_name, {"bene": bene, "form": form})

    def post(self, request, pk):
        bene = self._bene(pk)
        form = SchedaCimelioForm(request.POST, instance=servizi.scheda(bene))
        if not form.is_valid():
            return render(request, self.template_name, {"bene": bene, "form": form})
        servizi.salva_scheda(form, request.user)
        messages.success(request, "Scheda del cimelio salvata.")
        return redirect(bene)


class FotoAggiungiView(PermessoMixin, View):
    permission_required = "cimeli.add_fotocimelio"
    http_method_names = ["post"]

    def post(self, request, pk):
        bene = get_object_or_404(Bene, pk=pk)
        form = FotoCimelioForm(request.POST, request.FILES, prefix="fc")
        if not form.is_valid():
            messages.error(request, "Foto non valida: scegliere un'immagine JPEG o PNG.")
            return redirect(bene)
        try:
            servizi.aggiungi_foto(bene, request.user, file=form.cleaned_data["file"],
                                  didascalia=form.cleaned_data["didascalia"],
                                  pubblica=form.cleaned_data["pubblica"])  # fmt: skip
            messages.success(request, "Foto aggiunta.")
        except ValidationError as e:
            _errore(request, e)
        return redirect(bene)


class SchedaPdfView(PermessoMixin, View):
    """Scheda del cimelio in PDF. «completa» per uso interno (inventario, tutela, armi; la custodia
    solo a chi gestisce le schede), «esposizione» con i soli dati e le foto pubblicati."""

    permission_required = LETTURA

    def get(self, request, pk):
        bene = get_object_or_404(Bene.objects.select_related("categoria", "luogo"), pk=pk)
        if not servizi.e_cimelio(bene):
            raise Http404
        esposizione = request.GET.get("per") == "esposizione"
        foto_c = bene.foto_cimelio.all()
        if esposizione:
            foto_c = foto_c.filter(pubblica=True)
        foto = [{"nome": f.file.name, "didascalia": f.didascalia} for f in foto_c]
        if bene.foto and (bene.foto_pubblica or not esposizione):
            foto.append({"nome": bene.foto.name, "didascalia": ""})
        s = servizi.scheda(bene)
        nome = f"cimelio_{bene.numero}{'_esposizione' if esposizione else ''}.pdf"
        return risposta_pdf("cimeli/pdf/scheda.html", {
            "bene": bene, "s": s, "foto": foto, "esposizione": esposizione,
            "etichetta": servizi.ETICHETTE[servizi.stato_tutela(s)],
            "custodia": request.user.has_perm("cimeli.change_schedacimelio"),
            "organizzazione": Organizzazione.corrente(),
        }, nome)  # fmt: skip


class FotoView(PermessoMixin, View):
    permission_required = LETTURA

    def get(self, request, pk):
        return risposta_immagine(get_object_or_404(FotoCimelio, pk=pk).file)


class FotoModificaView(PermessoMixin, View):
    permission_required = "cimeli.change_fotocimelio"
    http_method_names = ["post"]

    def post(self, request, pk):
        foto = get_object_or_404(FotoCimelio.objects.select_related("bene"), pk=pk)
        servizi.cambia_foto(foto, request.user,
                            didascalia=request.POST.get("didascalia", "").strip()[:200],
                            pubblica=bool(request.POST.get("pubblica")))  # fmt: skip
        messages.success(request, "Foto aggiornata.")
        return redirect(foto.bene)


class FotoSpostaView(PermessoMixin, View):
    permission_required = "cimeli.change_fotocimelio"
    http_method_names = ["post"]

    def post(self, request, pk):
        foto = get_object_or_404(FotoCimelio.objects.select_related("bene"), pk=pk)
        servizi.sposta_foto(foto, request.user, request.POST.get("direzione", ""))
        return redirect(foto.bene)


class FotoTogliView(PermessoMixin, View):
    permission_required = "cimeli.delete_fotocimelio"
    http_method_names = ["post"]

    def post(self, request, pk):
        foto = get_object_or_404(FotoCimelio.objects.select_related("bene"), pk=pk)
        bene = foto.bene
        servizi.togli_foto(foto, request.user)
        messages.success(request, "Foto tolta.")
        return redirect(bene)


# --- pagine pubbliche --------------------------------------------------------------------------


@method_decorator(never_cache, name="dispatch")
class CatalogoView(TemplateView):
    """Catalogo pubblico dei cimeli: solo quelli con scheda pubblica e «nel catalogo»."""

    template_name = "cimeli/catalogo.html"

    def get_context_data(self, **kwargs):
        if not servizi.attivo():
            raise Http404
        ctx = super().get_context_data(**kwargs)
        beni = list(servizi.catalogo())
        for b in beni:
            b.prima_foto = servizi.foto_pubbliche(b).first()
        ctx["beni"] = beni
        ctx["organizzazione"] = Organizzazione.corrente()
        return ctx


class FotoPubblicaView(View):
    def get(self, request, token):
        if not servizi.attivo():
            raise Http404
        foto = get_object_or_404(FotoCimelio, token=token, pubblica=True, bene__pubblico=True)
        return risposta_immagine(foto.file, privata=False)
