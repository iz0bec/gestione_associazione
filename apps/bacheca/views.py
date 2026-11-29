# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Bacheca avvisi: elenco, avviso (segna letto), scrittura, pubblicazione e ritiro,
# *              scaricamento degli allegati con controllo dei permessi
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

from django.contrib import messages
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views import View

from apps.core.views import PermessoMixin

from . import servizi
from .forms import AvvisoForm
from .models import AllegatoAvviso, Avviso
from .servizi import OperazioneNonValida


def _visibile(utente, pk):
    avviso = get_object_or_404(servizi.visibili(utente), pk=pk)
    if avviso.stato != Avviso.Stato.PUBBLICATO and not utente.has_perm("bacheca.pubblica_avviso"):
        raise Http404
    return avviso


class BachecaView(PermessoMixin, View):
    permission_required = "bacheca.view_avviso"

    def get(self, request):
        archivio = request.GET.get("archivio") == "1"
        visibili = servizi.visibili(request.user).prefetch_related("allegati")
        pubblicati = visibili.pubblicati()
        avvisi = pubblicati.exclude(pk__in=visibili.in_corso()) if archivio else visibili.in_corso()
        letti = set(request.user.letture_bacheca.values_list("avviso_id", flat=True))
        avvisi = list(avvisi)
        for a in avvisi:
            a.letto = a.pk in letti
        ctx = {"avvisi": avvisi, "archivio": archivio}
        if request.user.has_perm("bacheca.pubblica_avviso"):
            ctx["da_pubblicare"] = Avviso.objects.exclude(stato=Avviso.Stato.PUBBLICATO)
        return render(request, "bacheca/bacheca.html", ctx)

    def post(self, request):
        servizi.segna_tutti_letti(request.user)
        return redirect("bacheca:bacheca")


class AvvisoView(PermessoMixin, View):
    permission_required = "bacheca.view_avviso"

    def get(self, request, pk):
        avviso = _visibile(request.user, pk)
        servizi.segna_letto(avviso, request.user)
        ctx = {"avviso": avviso, "testo": servizi.testo_html(avviso)}
        if request.user.has_perm("bacheca.pubblica_avviso"):
            ctx["letture"] = avviso.letture.select_related("utente").order_by("letto_il")
        return render(request, "bacheca/avviso.html", ctx)


class AvvisoModuloView(PermessoMixin, View):
    permission_required = "bacheca.pubblica_avviso"

    def _avviso(self, pk):
        return get_object_or_404(Avviso, pk=pk) if pk else None

    def get(self, request, pk=None):
        avviso = self._avviso(pk)
        return render(
            request, "bacheca/modulo.html", {"form": AvvisoForm(instance=avviso), "avviso": avviso}
        )

    def post(self, request, pk=None):
        avviso = self._avviso(pk)
        form = AvvisoForm(request.POST, request.FILES, instance=avviso)
        if form.is_valid():
            try:
                avviso = servizi.salva(
                    form,
                    request.user,
                    allegati=form.cleaned_data["allegati"],
                    da_togliere=form.cleaned_data.get("togli_allegati") or (),
                )
            except OperazioneNonValida as e:
                form.add_error("allegati", str(e))
            else:
                if request.POST.get("pubblica") == "1" and avviso.stato != Avviso.Stato.PUBBLICATO:
                    servizi.pubblica(avviso, request.user)
                    messages.success(request, "Avviso pubblicato.")
                else:
                    messages.success(request, "Avviso salvato.")
                return redirect(avviso)
        return render(request, "bacheca/modulo.html", {"form": form, "avviso": avviso})


class AvvisoAzioneView(PermessoMixin, View):
    permission_required = "bacheca.pubblica_avviso"

    def post(self, request, pk, azione):
        avviso = get_object_or_404(Avviso, pk=pk)
        try:
            if azione == "pubblica":
                servizi.pubblica(avviso, request.user)
                messages.success(request, "Avviso pubblicato: i destinatari lo vedono in bacheca.")
            elif azione == "ritira":
                servizi.ritira(avviso, request.user)
                messages.success(request, "Avviso ritirato dalla bacheca.")
            elif azione == "togli_allegato":
                allegato = get_object_or_404(
                    AllegatoAvviso, pk=request.POST.get("allegato"), avviso=avviso
                )
                servizi.togli_allegato(allegato, request.user)
            else:
                raise Http404
        except OperazioneNonValida as e:
            messages.error(request, str(e))
        return redirect(avviso)


class AllegatoView(PermessoMixin, View):
    """Scarica un allegato (mai servito direttamente dal web server)."""

    permission_required = "bacheca.view_avviso"

    def get(self, request, pk):
        from apps.protocollo.servizi import tipo_file

        allegato = get_object_or_404(AllegatoAvviso, pk=pk)
        _visibile(request.user, allegato.avviso_id)
        r = FileResponse(
            allegato.file.open("rb"),
            as_attachment=True,
            filename=allegato.nome,
            content_type=tipo_file(allegato.nome),
        )
        r["Content-Security-Policy"] = "default-src 'none'; sandbox"
        return r
