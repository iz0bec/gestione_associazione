# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Viste delle qualifiche dei volontari: scadenze e proposte da approvare, nuova
# *              qualifica o rinnovo, correzione, attestato, tipi di qualifica
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

import csv
import io
from datetime import date

from django.contrib import messages
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views import View

from apps.anagrafica.models import Soggetto
from apps.anagrafica.servizi import cella_sicura
from apps.core.models import Organizzazione
from apps.core.pdf import risposta_pdf
from apps.core.views import PermessoMixin
from apps.soci import sezioni

from . import qualifiche
from .forms import QualificaForm, RifiutoQualificaForm, TipoQualificaForm
from .models import Qualifica, TipoQualifica, Volontario
from .servizi import OperazioneNonValida

LETTURA = "volontariato.view_volontario"
GESTIONE = "volontariato.gestisci_volontariato"
CONFIGURAZIONE = "volontariato.change_impostazioni"


def _persone(utente):
    """Persone del registro dei volontari (anche cessate) visibili all'utente."""
    iscritti = sezioni.filtra(Volontario.objects.all(), utente).values("soggetto")
    return Soggetto.objects.filter(pk__in=iscritti)


def _qualifiche(utente):
    return Qualifica.objects.filter(soggetto__in=_persone(utente)).select_related(
        "tipo", "soggetto"
    )


def _scheda(soggetto, utente):
    v = sezioni.filtra(Volontario.objects.filter(soggetto=soggetto), utente).order_by("-pk").first()
    return v.get_absolute_url() if v else None


class QualificheView(PermessoMixin, View):
    """Scadenze dei volontari attivi e proposte dall'area personale da esaminare."""

    permission_required = LETTURA

    def get(self, request):
        tutte = request.GET.get("vista") == "tutte"
        righe = qualifiche.scadenze(request.user, tutte=tutte)
        formato = request.GET.get("formato")
        if formato == "csv":
            return self._csv(righe, tutte)
        if formato == "pdf":
            return risposta_pdf("volontariato/pdf/qualifiche.html", {
                "righe": righe, "tutte": tutte, "oggi": date.today(),
                "organizzazione": Organizzazione.corrente(),
            }, "qualifiche_volontari.pdf" if tutte else "qualifiche_da_rinnovare.pdf")  # fmt: skip
        return render(request, "volontariato/qualifiche.html", {
            "righe": righe, "tutte": tutte,
            "proposte": qualifiche.da_approvare(request.user),
            "rifiuto": RifiutoQualificaForm(),
            "n_scadute": sum(1 for q in righe if q.stato_oggi == qualifiche.Stato.SCADUTA),
            "n_in_scadenza": sum(1 for q in righe if q.stato_oggi == qualifiche.Stato.IN_SCADENZA),
        })  # fmt: skip

    def _csv(self, righe, tutte):
        buffer = io.StringIO()
        w = csv.writer(buffer, delimiter=";")
        w.writerow(["Cognome", "Nome", "Email", "Telefono", "Qualifica", "Conseguita il",
                    "Scadenza", "Stato", "Ente", "Numero attestato"])  # fmt: skip
        for q in righe:
            s = q.soggetto
            riga = [s.cognome, s.nome, s.email, s.cellulare or s.telefono, q.tipo.nome,
                    f"{q.conseguita_il:%d/%m/%Y}",
                    f"{q.scadenza:%d/%m/%Y}" if q.scadenza else "", q.etichetta, q.ente,
                    q.numero_attestato]  # fmt: skip
            w.writerow([cella_sicura(v) for v in riga])
        r = HttpResponse("\ufeff" + buffer.getvalue(), content_type="text/csv; charset=utf-8")
        nome = "qualifiche_volontari" if tutte else "qualifiche_da_rinnovare"
        r["Content-Disposition"] = f'attachment; filename="{nome}.csv"'
        return r


class QualificaNuovaView(PermessoMixin, View):
    """Nuova qualifica o rinnovo per una persona del registro (?soggetto=<id>&tipo=<id>)."""

    permission_required = GESTIONE

    def _soggetto(self, request):
        pk = request.GET.get("soggetto", "")
        return get_object_or_404(_persone(request.user), pk=pk if pk.isdigit() else 0)

    def get(self, request):
        soggetto = self._soggetto(request)
        iniziali = {}
        tipo = request.GET.get("tipo", "")
        if tipo.isdigit() and (t := TipoQualifica.objects.filter(pk=tipo).first()):
            iniziali = {"tipo": t, "ente": t.ente_abituale}
        return self._pagina(request, soggetto, QualificaForm(initial=iniziali))

    def post(self, request):
        soggetto = self._soggetto(request)
        form = QualificaForm(request.POST, request.FILES)
        if form.is_valid():
            d = form.cleaned_data
            try:
                q = qualifiche.registra_qualifica(
                    soggetto, d["tipo"], d["conseguita_il"], request.user, scadenza=d["scadenza"],
                    ente=d["ente"], numero_attestato=d["numero_attestato"], file=d["file"],
                    note=d["note"],
                )  # fmt: skip
                testo = "Rinnovo registrato" if q.precedente_id else "Qualifica registrata"
                messages.success(request, f"{testo}: {q.tipo}.")
                return redirect(_scheda(soggetto, request.user) or "volontariato:qualifiche")
            except OperazioneNonValida as e:
                form.add_error(None, str(e))
        return self._pagina(request, soggetto, form)

    def _pagina(self, request, soggetto, form):
        return render(request, "volontariato/qualifica_modulo.html", {
            "soggetto": soggetto, "form": form, "titolo": "Nuova qualifica o rinnovo",
            "indietro": _scheda(soggetto, request.user),
        })  # fmt: skip


class QualificaModificaView(PermessoMixin, View):
    permission_required = GESTIONE

    def _iniziali(self, q):
        return {"conseguita_il": q.conseguita_il, "scadenza": q.scadenza, "ente": q.ente,
                "numero_attestato": q.numero_attestato, "note": q.note}  # fmt: skip

    def get(self, request, pk):
        q = get_object_or_404(_qualifiche(request.user), pk=pk)
        return self._pagina(request, q, QualificaForm(initial=self._iniziali(q), modifica=True))

    def post(self, request, pk):
        q = get_object_or_404(_qualifiche(request.user), pk=pk)
        form = QualificaForm(request.POST, request.FILES, modifica=True)
        if form.is_valid():
            d = form.cleaned_data
            try:
                qualifiche.modifica_qualifica(
                    q, request.user, conseguita_il=d["conseguita_il"], scadenza=d["scadenza"],
                    ente=d["ente"], numero_attestato=d["numero_attestato"], note=d["note"],
                    file=d["file"],
                )  # fmt: skip
                messages.success(request, "Qualifica aggiornata.")
                return redirect(_scheda(q.soggetto, request.user) or "volontariato:qualifiche")
            except OperazioneNonValida as e:
                form.add_error(None, str(e))
        return self._pagina(request, q, form)

    def _pagina(self, request, q, form):
        return render(request, "volontariato/qualifica_modulo.html", {
            "soggetto": q.soggetto, "form": form, "qualifica": q,
            "titolo": f"Correggi: {q.tipo}", "indietro": _scheda(q.soggetto, request.user),
        })  # fmt: skip


class QualificaAzioneView(PermessoMixin, View):
    """Approvazione o rifiuto di una proposta dall'area personale."""

    permission_required = GESTIONE
    http_method_names = ["post"]

    def post(self, request, pk, azione):
        q = get_object_or_404(_qualifiche(request.user), pk=pk)
        try:
            if azione == "approva":
                qualifiche.approva(q, request.user)
                messages.success(request, f"Approvata: {q.tipo} di {q.soggetto.nome_completo}.")
            elif azione == "rifiuta":
                form = RifiutoQualificaForm(request.POST)
                motivo = form.cleaned_data["motivo"] if form.is_valid() else ""
                qualifiche.rifiuta(q, request.user, motivo)
                messages.success(request, "Proposta non approvata: il volontario vede il motivo.")
            else:
                raise Http404
        except OperazioneNonValida as e:
            messages.error(request, str(e))
        return redirect("volontariato:qualifiche")


class AttestatoQualificaView(PermessoMixin, View):
    permission_required = LETTURA

    def get(self, request, pk):
        q = get_object_or_404(_qualifiche(request.user), pk=pk)
        if not q.file:
            raise Http404
        risposta = FileResponse(q.file.open("rb"), as_attachment=True,
                                filename=q.nome_file or "attestato")  # fmt: skip
        risposta["Content-Security-Policy"] = "default-src 'none'; sandbox"
        return risposta


class TipiQualificaView(PermessoMixin, View):
    """Elenco dei tipi di qualifica con la loro validità; ?modifica=<id> per correggerne uno."""

    permission_required = CONFIGURAZIONE

    def _istanza(self, request):
        pk = request.GET.get("modifica", "")
        return get_object_or_404(TipoQualifica, pk=pk) if pk.isdigit() else None

    def get(self, request):
        istanza = self._istanza(request)
        return self._pagina(request, TipoQualificaForm(instance=istanza), istanza)

    def post(self, request):
        istanza = self._istanza(request)
        form = TipoQualificaForm(request.POST, instance=istanza)
        if form.is_valid():
            tipo = qualifiche.salva_tipo(form, request.user)
            messages.success(request, f"Tipo di qualifica «{tipo}» salvato.")
            return redirect("volontariato:tipi_qualifica")
        return self._pagina(request, form, istanza)

    def _pagina(self, request, form, istanza):
        return render(request, "volontariato/tipi_qualifica.html", {
            "tipi": TipoQualifica.objects.all(), "form": form, "istanza": istanza,
        })  # fmt: skip
