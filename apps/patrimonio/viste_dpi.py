# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Viste dei dispositivi di protezione individuale: situazione e scadenze, scheda del
# *              DPI, consegne e restituzioni con ricevuta, verifiche con registro, documenti
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

import csv
import io
from datetime import date

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views import View

from apps.anagrafica.servizi import cella_sicura
from apps.core.models import Organizzazione
from apps.core.pdf import risposta_pdf
from apps.core.views import PermessoMixin

from . import dpi
from .forms import ConsegnaDPIForm, RestituzioneDPIForm, SchedaDPIForm, VerificaDPIForm
from .models import Bene, ConsegnaDPI, VerificaDPI

LETTURA = "patrimonio.view_bene"
GESTIONE_DPI = (
    "patrimonio.gestisci_dpi"  # consegne, restituzioni e verifiche (non prestiti e uscite)
)
FUORI_USO = ("Il DPI è fuori uso: fatti restituire i pezzi consegnati e registra la dismissione "
             "(Prestito o uscita).")  # fmt: skip


def _bene_dpi(pk):
    bene = get_object_or_404(Bene.objects.select_related("categoria"), pk=pk)
    if not dpi.e_dpi(bene):
        raise Http404("Il bene non è un DPI.")
    return bene


def _errori(form):
    return " ".join(str(e) for errori in form.errors.values() for e in errori)


def _scarica(campo, nome):
    if not campo:
        raise Http404
    risposta = FileResponse(campo.open("rb"), as_attachment=True, filename=nome or "documento")
    risposta["Content-Security-Policy"] = "default-src 'none'; sandbox"
    return risposta


class DpiView(PermessoMixin, View):
    """Situazione dei DPI: da sistemare (scaduti, da verificare, non idonei) o tutti."""

    permission_required = LETTURA

    def get(self, request):
        tutti = request.GET.get("vista") == "tutti"
        tipo = request.GET.get("tipo", "")
        righe = dpi.situazione(solo_problemi=not tutti)
        if tipo in ("dpi", "attrezzature"):
            righe = [b for b in righe if dpi.scheda(b).protezione == (tipo == "dpi")]
        if request.GET.get("formato") == "csv":
            return self._csv(righe)
        if request.GET.get("formato") == "pdf":
            return risposta_pdf("patrimonio/pdf/dpi.html", {
                "righe": righe, "tutti": tutti, "tipo": tipo, "oggi": date.today(),
                "organizzazione": Organizzazione.corrente(),
            }, "dpi.pdf")  # fmt: skip
        return render(request, "patrimonio/dpi.html",
                      {"righe": righe, "tutti": tutti, "tipo": tipo})  # fmt: skip

    def _csv(self, righe):
        buffer = io.StringIO()
        w = csv.writer(buffer, delimiter=";")
        w.writerow(["Inventario", "Attrezzatura o DPI", "Categoria DPI", "Norma", "Taglia",
                    "Serie/lotto", "Scadenza", "Prossima verifica", "Stato", "Pezzi",
                    "Consegnati"])  # fmt: skip
        for b in righe:
            s = dpi.scheda(b)
            riga = [b.codice, b.nome, s.categoria_dpi, s.norma, s.taglia, s.numero_serie,
                    f"{s.scadenza:%d/%m/%Y}" if s.scadenza else "",
                    f"{b.prossima_verifica:%d/%m/%Y}" if b.prossima_verifica else "",
                    b.etichetta_dpi, b.quantita, b.consegnati]  # fmt: skip
            w.writerow([cella_sicura(v) for v in riga])
        r = HttpResponse("﻿" + buffer.getvalue(), content_type="text/csv; charset=utf-8")
        r["Content-Disposition"] = 'attachment; filename="attrezzature-dpi.csv"'
        return r


class SchedaDPIView(PermessoMixin, View):
    permission_required = "patrimonio.change_bene"

    def get(self, request, pk):
        bene = _bene_dpi(pk)
        return self._pagina(request, bene, SchedaDPIForm(instance=dpi.scheda(bene)))

    def post(self, request, pk):
        bene = _bene_dpi(pk)
        form = SchedaDPIForm(request.POST, request.FILES, instance=dpi.scheda(bene))
        if form.is_valid():
            try:
                dpi.salva_scheda(
                    form, request.user, istruzioni=form.cleaned_data["file_istruzioni"]
                )
                messages.success(request, "Scheda DPI salvata.")
                return redirect(bene)
            except ValidationError as e:
                form.add_error(None, e)
        return self._pagina(request, bene, form)

    def _pagina(self, request, bene, form):
        return render(request, "patrimonio/dpi_scheda.html", {"bene": bene, "form": form})


class ConsegnaDPIView(PermessoMixin, View):
    permission_required = GESTIONE_DPI
    http_method_names = ["post"]

    def post(self, request, pk):
        bene = _bene_dpi(pk)
        forzare = request.user.has_perm("patrimonio.forza_dpi")
        form = ConsegnaDPIForm(request.POST, prefix="cons", puo_forzare=forzare)
        if not form.is_valid():
            messages.error(request, _errori(form))
            return redirect(bene)
        d = form.cleaned_data
        try:
            c, avviso = dpi.consegna(bene, d["soggetto"], request.user, data=d["data"],
                                     note=d["note"], forza=d.get("forza", ""))  # fmt: skip
        except ValidationError as e:
            messages.error(request, " ".join(e.messages))
            return redirect(bene)
        messages.success(request, f"Consegnato a {c.soggetto.nome_completo}: stampa la ricevuta "
                                  "da far firmare.")  # fmt: skip
        if c.motivo_forzatura:
            messages.warning(request, f"Consegna forzata: {c.motivo_forzatura}.")
        if avviso:
            messages.warning(request, avviso)
        return redirect(bene)


class RestituzioneDPIView(PermessoMixin, View):
    permission_required = GESTIONE_DPI
    http_method_names = ["post"]

    def post(self, request, pk):
        c = get_object_or_404(ConsegnaDPI.objects.select_related("bene"), pk=pk)
        form = RestituzioneDPIForm(request.POST, prefix=f"rest{c.pk}")
        try:
            if not form.is_valid():
                raise ValidationError(_errori(form))
            dpi.restituisci(c, request.user, data=form.cleaned_data["data"],
                            note=form.cleaned_data["note"])  # fmt: skip
            messages.success(request, f"Restituzione di {c.soggetto.nome_completo} registrata.")
        except ValidationError as e:
            messages.error(request, " ".join(e.messages))
        return redirect(c.bene)


class RicevutaDPIView(PermessoMixin, View):
    permission_required = LETTURA

    def get(self, request, pk):
        c = get_object_or_404(ConsegnaDPI.objects.select_related("bene", "soggetto"), pk=pk)
        return risposta_pdf("patrimonio/pdf/ricevuta_dpi.html", {
            "c": c, "scheda": dpi.scheda(c.bene), "organizzazione": Organizzazione.corrente(),
        }, f"ricevuta_dpi_{c.bene.numero}_{c.pk}.pdf")  # fmt: skip


class VerificaDPIView(PermessoMixin, View):
    permission_required = GESTIONE_DPI
    http_method_names = ["post"]

    def post(self, request, pk):
        bene = _bene_dpi(pk)
        form = VerificaDPIForm(request.POST, request.FILES, prefix="ver")
        try:
            if not form.is_valid():
                raise ValidationError(_errori(form))
            d = form.cleaned_data
            v = dpi.registra_verifica(
                bene, request.user, data=d["data"], esito=d["esito"],
                eseguita_da=d["eseguita_da"], note=d["note"], documento=d["file_documento"],
            )  # fmt: skip
            messages.success(request, f"Verifica registrata: {v.get_esito_display()}.")
            if v.esito == VerificaDPI.Esito.FUORI_USO:
                messages.warning(request, FUORI_USO)
        except ValidationError as e:
            messages.error(request, " ".join(e.messages))
        return redirect(bene)


class RegistroDPIView(PermessoMixin, View):
    """Registro dei controlli del DPI (verifiche e consegne) in PDF."""

    permission_required = LETTURA

    def get(self, request, pk):
        bene = _bene_dpi(pk)
        stato, motivo, prossima = dpi.stato_di(bene)
        return risposta_pdf("patrimonio/pdf/registro_dpi.html", {
            "bene": bene, "scheda": dpi.scheda(bene), "etichetta": dpi.ETICHETTE[stato],
            "motivo": motivo, "prossima": prossima, "oggi": date.today(),
            "verifiche": bene.verifiche_dpi.order_by("data", "pk"),
            "consegne": bene.consegne_dpi.select_related("soggetto").order_by("consegnato_il"),
            "organizzazione": Organizzazione.corrente(),
        }, f"registro_dpi_{bene.numero}.pdf")  # fmt: skip


class IstruzioniDPIView(PermessoMixin, View):
    permission_required = LETTURA

    def get(self, request, pk):
        s = dpi.scheda(_bene_dpi(pk))
        return _scarica(s.istruzioni, s.nome_istruzioni)


class DocumentoVerificaView(PermessoMixin, View):
    permission_required = LETTURA

    def get(self, request, pk):
        v = get_object_or_404(VerificaDPI, pk=pk)
        return _scarica(v.documento, v.nome_documento)
