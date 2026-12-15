# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Pagine dell'area personale del socio (accesso con collegamento via email) e
# *              gestione delle richieste
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

import time

from django import forms
from django.contrib import messages
from django.core import signing
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.utils import timezone
from django.views import View
from django.views.generic import TemplateView

from apps.core.middleware import ip_richiesta
from apps.core.models import Organizzazione
from apps.core.pdf import risposta_pdf
from apps.core.views import PermessoMixin

from . import servizi
from .models import RichiestaArea

SALE_MODULO = "area.modulo"


class EmailForm(forms.Form):
    email = forms.EmailField(label="La tua email", max_length=254)
    sito = forms.CharField(required=False)  # trappola per i programmi
    token = forms.CharField(widget=forms.HiddenInput)

    def clean(self):
        if self.cleaned_data.get("sito"):
            raise forms.ValidationError("Invio non accettato.")
        try:
            emesso = float(signing.loads(self.data.get("token", ""), salt=SALE_MODULO,
                                         max_age=3600))  # fmt: skip
        except (signing.BadSignature, TypeError, ValueError):
            raise forms.ValidationError("Il modulo è scaduto: ricaricare la pagina.") from None
        if time.time() - emesso < 2:
            raise forms.ValidationError("Invio troppo rapido: riprovare.")
        return super().clean()


class _Attiva:
    def dispatch(self, request, *args, **kwargs):
        if not servizi.attiva():
            raise Http404("Area personale non attiva.")
        return super().dispatch(request, *args, **kwargs)


class AccessoView(_Attiva, TemplateView):
    template_name = "area/accesso.html"

    def get_context_data(self, **kwargs):
        form = kwargs.pop("form", None) or EmailForm(
            initial={"token": signing.dumps(time.time(), salt=SALE_MODULO)}
        )
        return super().get_context_data(form=form, **kwargs)

    def post(self, request):
        form = EmailForm(request.POST)
        if not form.is_valid():
            return self.render_to_response(self.get_context_data(form=form))
        try:
            servizi.chiedi_accesso(form.cleaned_data["email"], base_url=servizi.base_url(request),
                                   ip=ip_richiesta(request))  # fmt: skip
        except servizi.OperazioneNonValida as e:
            form.add_error(None, " ".join(e.messages))
            return self.render_to_response(self.get_context_data(form=form))
        return redirect("area:inviato")


class InviatoView(_Attiva, TemplateView):
    template_name = "area/inviato.html"


class EntraView(_Attiva, View):
    def get(self, request, firmato):
        soggetto = servizi.entra(firmato, ip_richiesta(request))
        if soggetto is None:
            messages.error(request, "Il collegamento non è valido o è scaduto: chiedine un altro.")
            return redirect("area:accesso")
        servizi.apri_sessione(request, soggetto)
        return redirect("area:area")


class _SocioMixin(_Attiva):
    def dispatch(self, request, *args, **kwargs):
        if not servizi.attiva():
            raise Http404("Area personale non attiva.")
        self.soggetto = servizi.soggetto_in_sessione(request)
        if self.soggetto is None:
            return redirect("area:accesso")
        return super().dispatch(request, *args, **kwargs)


class AreaView(_SocioMixin, TemplateView):
    template_name = "area/area.html"

    def get_context_data(self, **kwargs):
        from apps.anagrafica.models import Consenso
        from apps.core.models import CanaleTelegram
        from apps.eventi.models import Evento

        s = self.soggetto
        socio = getattr(s, "socio", None)
        consensi = {}
        for c in Consenso.objects.filter(soggetto=s).order_by("data", "registrato_il"):
            consensi[c.get_finalita_display()] = c
        mie = {a.evento_id: a for a in s.adesioni.filter(annullata=False)}
        eventi = [
            (e, mie.get(e.pk))
            for e in Evento.objects.filter(annullato=False, inizio__gte=timezone.now()).order_by(
                "inizio"
            )
            if e.si_puo_aderire or e.pk in mie
        ]
        from apps.presenze.servizi import servizi_in_corso

        return super().get_context_data(
            **_volontariato(s), **_qualifiche(s), in_corso=servizi_in_corso(s),
            responsabile_di=_responsabile_di(s),
            soggetto=s, socio=socio,
            tessere=socio.tessere.filter(annullata=False).order_by("-anno") if socio else [],
            consensi=consensi.values(), eventi=eventi,
            telegram=CanaleTelegram.corrente().pronto,
            richieste=s.richieste_area.all()[:5], **_servizio_civile(s), **kwargs,
        )  # fmt: skip


class RichiestaScuForm(forms.Form):
    tipo = forms.ChoiceField(label="Cosa chiedi", choices=())
    dal = forms.DateField(label="Dal", widget=forms.DateInput(attrs={"type": "date"}))
    al = forms.DateField(label="Al", widget=forms.DateInput(attrs={"type": "date"}))
    note = forms.CharField(label="Note", required=False, max_length=2000,
                           widget=forms.Textarea(attrs={"rows": 2}))  # fmt: skip

    def __init__(self, *args, **kwargs):
        from apps.serviziocivile.models import Richiesta

        super().__init__(*args, **kwargs)
        self.fields["tipo"].choices = Richiesta.Tipo.choices
        for campo in self.fields.values():
            classe = "form-select" if isinstance(campo, forms.ChoiceField) else "form-control"
            campo.widget.attrs.setdefault("class", classe)


def _servizio_civile(soggetto, form=None):
    """Per l'operatore volontario in servizio: situazione, mese corrente, richieste."""
    from apps.serviziocivile import servizi as scu

    op = scu.operatore_in_servizio(soggetto)
    if op is None:
        return {}
    oggi = timezone.localdate()
    foglio = scu.foglio(op, oggi.year, oggi.month)
    return {"scu": op, "scu_totali": scu.conteggi(op), "scu_foglio": foglio,
            "scu_mese": (oggi.year, oggi.month), "scu_richieste": op.richieste.all()[:10],
            "scu_form": form or RichiestaScuForm(), "scu_monte": scu.monte_ore(op)}  # fmt: skip


class ScuRichiestaView(_SocioMixin, View):
    http_method_names = ["post"]

    def post(self, request):
        from apps.serviziocivile import servizi as scu

        op = scu.operatore_in_servizio(self.soggetto)
        if op is None:
            raise Http404
        form = RichiestaScuForm(request.POST)
        if not form.is_valid():
            messages.error(request, "Indicare cosa chiedi e le date.")
            return redirect("area:area")
        try:
            scu.chiedi(op, **form.cleaned_data)
            messages.success(request, "Richiesta inviata: te la conferma l'operatore locale di "
                             "progetto.")  # fmt: skip
        except scu.OperazioneNonValida as e:
            messages.error(request, " ".join(e.messages))
        return redirect("area:area")


class ScuFoglioView(_SocioMixin, View):
    """Il foglio presenze del mese, come lo vede l'OLP (solo il proprio)."""

    def get(self, request, anno, mese):
        from apps.serviziocivile import servizi as scu

        op = scu.operatore_in_servizio(self.soggetto)
        if op is None or not (1 <= mese <= 12 and 2000 <= anno <= 2100):
            raise Http404
        ctx = {"op": op, "p": op.progetto, "anno": anno, "mese": mese,
               **scu.foglio(op, anno, mese),
               "organizzazione": Organizzazione.corrente()}  # fmt: skip
        return risposta_pdf("serviziocivile/pdf/foglio.html", ctx,
                            f"presenze_servizio_civile_{anno}_{mese:02d}.pdf")  # fmt: skip


def _volontariato(soggetto):
    """Servizi aperti, iscrizioni e ore dell'anno, se l'area personale li prevede."""
    from datetime import date

    from apps.volontariato import servizi as vol
    from apps.volontariato.models import Partecipazione

    if not vol.impostazioni().turni_area_personale or not vol.puo_iscriversi_da_area(soggetto):
        return {"volontariato": False}
    mie = {
        p.servizio_id: p
        for p in Partecipazione.objects.filter(soggetto=soggetto).exclude(stato="ritirato")
    }
    anno = date.today().year
    righe = vol.ore_di(soggetto, anno)
    return {
        "volontariato": True,
        "servizi_aperti": [(s, mie.get(s.pk)) for s in vol.servizi_aperti(soggetto)],
        "ore_anno": sum(r["ore"] for r in righe), "anno": anno,
    }  # fmt: skip


def servizi_da_responsabile(soggetto):
    """Servizi di cui la persona è responsabile: da 7 giorni fa ai prossimi 30, più quelli con
    DPI ancora da ritirare."""
    from datetime import timedelta

    from django.db.models import Q

    from apps.volontariato.models import Servizio

    adesso = timezone.now()
    return (
        Servizio.objects.filter(responsabile=soggetto)
        .exclude(stato=Servizio.Stato.ANNULLATO)
        .filter(
            Q(inizio__gte=adesso - timedelta(days=7), inizio__lte=adesso + timedelta(days=30))
            | Q(distribuzioni_dpi__restituito_il__isnull=True, distribuzioni_dpi__isnull=False)
        )
        .distinct()
        .order_by("inizio")
    )


def _responsabile_di(soggetto):
    from apps.volontariato.viste_impiego import contesto

    return [(s, contesto(s, soggetto=soggetto)) for s in servizi_da_responsabile(soggetto)]


class ImpiegoView(_SocioMixin, View):
    """Il responsabile distribuisce e ritira i DPI e scrive il resoconto dal telefono."""

    http_method_names = ["post"]

    def post(self, request, pk, azione):
        from apps.volontariato.viste_impiego import esegui, mostra

        servizio = get_object_or_404(servizi_da_responsabile(self.soggetto), pk=pk)
        mostra(request, esegui(servizio, azione, request.POST, soggetto=self.soggetto))
        return redirect(reverse("area:area") + f"#servizio-{servizio.pk}")


class OrdineView(_SocioMixin, View):
    """Il responsabile scarica l'ordine di servizio per stamparlo."""

    def get(self, request, pk):
        from apps.volontariato import ordine

        servizio = get_object_or_404(servizi_da_responsabile(self.soggetto), pk=pk)
        return risposta_pdf("volontariato/pdf/ordine.html", ordine.dati(servizio),
                            ordine.nome_file(servizio))  # fmt: skip


def _qualifiche(soggetto, form=None):
    """Le qualifiche del volontario (iscritto nel registro) e il modulo per caricarne una."""
    from apps.volontariato import qualifiche
    from apps.volontariato import servizi as vol
    from apps.volontariato.forms import PropostaQualificaForm

    if not vol.impostazioni().turni_area_personale or vol.iscrizione_attiva(soggetto) is None:
        return {"qualifiche_area": False}
    from apps.patrimonio import dpi

    correnti, _storico, proposte = qualifiche.di(soggetto)
    return {"qualifiche_area": True, "mie_qualifiche": correnti, "mie_proposte": proposte[:5],
            "miei_dpi": dpi.consegnati_a(soggetto),
            "proposta": form or PropostaQualificaForm()}  # fmt: skip


class QualificaProponiView(_SocioMixin, View):
    """Il volontario carica un attestato: la segreteria lo esamina."""

    http_method_names = ["post"]

    def post(self, request):
        from apps.volontariato import qualifiche
        from apps.volontariato import servizi as vol
        from apps.volontariato.forms import PropostaQualificaForm

        if (
            not vol.impostazioni().turni_area_personale
            or vol.iscrizione_attiva(self.soggetto) is None
        ):
            raise Http404
        form = PropostaQualificaForm(request.POST, request.FILES)
        if form.is_valid():
            d = form.cleaned_data
            try:
                qualifiche.proponi_da_area(
                    self.soggetto, d["tipo"], d["conseguita_il"], d["file"], ente=d["ente"],
                    numero_attestato=d["numero_attestato"],
                )  # fmt: skip
                messages.success(request, "Attestato inviato: la segreteria lo controllerà.")
            except qualifiche.OperazioneNonValida as e:
                messages.error(request, str(e))
        else:
            messages.error(request, "Controlla i dati dell'attestato: " + " ".join(
                str(e) for errori in form.errors.values() for e in errori))  # fmt: skip
        return redirect("area:area")


class ServizioIscriviView(_SocioMixin, View):
    http_method_names = ["post"]

    def post(self, request, pk):
        from apps.volontariato import servizi as vol
        from apps.volontariato.models import Partecipazione

        servizio = get_object_or_404(vol.servizi_aperti(self.soggetto), pk=pk)
        if not vol.impostazioni().turni_area_personale or not vol.puo_iscriversi_da_area(
            self.soggetto
        ):
            raise Http404
        try:
            vol.iscrivi_a_servizio(servizio, self.soggetto, origine=Partecipazione.Origine.AREA)
            messages.success(request, f"Ti sei iscritto a «{servizio.titolo}». Grazie!")
        except vol.OperazioneNonValida as e:
            messages.error(request, str(e))
        return redirect("area:area")


class ServizioRitiraView(_SocioMixin, View):
    http_method_names = ["post"]

    def post(self, request, pk):
        from apps.volontariato import servizi as vol
        from apps.volontariato.models import Partecipazione

        p = get_object_or_404(
            Partecipazione, servizio__in=vol.servizi_aperti(self.soggetto), servizio_id=pk,
            soggetto=self.soggetto, stato="iscritto",
        )  # fmt: skip
        vol.ritira_da_servizio(p)
        messages.success(request, "Iscrizione al servizio ritirata.")
        return redirect("area:area")


class PresenzaView(_SocioMixin, View):
    """«Sono arrivato» / «Vado via» durante un servizio a cui il socio è iscritto."""

    http_method_names = ["post"]

    def post(self, request, pk):
        from apps.presenze import servizi as presenze
        from apps.volontariato.models import Servizio

        servizio = get_object_or_404(Servizio, pk=pk)
        try:
            _, testo = presenze.timbra_da_area(self.soggetto, servizio, request.POST.get("verso"))
            messages.success(request, testo)
        except presenze.OperazioneNonValida as e:
            messages.error(request, str(e))
        return redirect("area:area")


class BadgeView(_SocioMixin, View):
    """Il proprio QR delle presenze (PDF o JPG) per la tessera indicata."""

    def get(self, request, pk, formato):
        from apps.soci.views import risposta_badge

        socio = getattr(self.soggetto, "socio", None)
        if socio is None:
            raise Http404
        tessera = get_object_or_404(socio.tessere.select_related("socio__soggetto", "carta"),
                                    pk=pk, annullata=False, carta__isnull=False)  # fmt: skip
        return risposta_badge(tessera, formato, None)


class AttestatoVolontariatoView(_SocioMixin, View):
    def get(self, request, anno):
        from apps.volontariato import servizi as vol
        from apps.volontariato.views import attestato

        if not vol.impostazioni().turni_area_personale:
            raise Http404
        return attestato(self.soggetto, anno)


class RicevutaView(_SocioMixin, View):
    def get(self, request, pk):
        socio = getattr(self.soggetto, "socio", None)
        if socio is None:
            raise Http404
        tessere = socio.tessere.select_related("socio__soggetto", "socio__tipologia")
        tessera = get_object_or_404(tessere, pk=pk, ricevuta_numero__isnull=False)
        nome = f"ricevuta_{tessera.ricevuta_anno}_{tessera.ricevuta_numero:04d}.pdf"
        contesto = {"tessera": tessera, "organizzazione": Organizzazione.corrente()}
        return risposta_pdf("soci/pdf/ricevuta.html", contesto, nome)


class AderisciView(_SocioMixin, View):
    http_method_names = ["post"]

    def post(self, request, pk):
        from apps.eventi import servizi as eventi
        from apps.eventi.models import Adesione, Evento

        evento = get_object_or_404(Evento, pk=pk, annullato=False)
        s = self.soggetto
        try:
            eventi.aderisci(evento, {
                "cognome": s.cognome or s.nome_completo, "nome": s.nome, "email": s.email,
                "telefono": s.cellulare or s.telefono,
                "accompagnatori": request.POST.get("accompagnatori") or 0,
            }, origine=Adesione.Origine.AREA, soggetto=s, ip=ip_richiesta(request))  # fmt: skip
            messages.success(request, f"Adesione a «{evento}» registrata.")
        except eventi.OperazioneNonValida as e:
            messages.error(request, " ".join(e.messages))
        return redirect("area:area")


class RinunciaView(_SocioMixin, View):
    http_method_names = ["post"]

    def post(self, request, pk):
        from apps.eventi import servizi as eventi

        adesione = get_object_or_404(self.soggetto.adesioni, evento_id=pk, annullata=False)
        eventi.annulla_adesione(adesione)
        messages.success(request, f"Adesione a «{adesione.evento}» annullata.")
        return redirect("area:area")


class RichiestaView(_SocioMixin, View):
    http_method_names = ["post"]

    def post(self, request):
        try:
            servizi.chiedi_correzione(self.soggetto, request.POST.get("testo", ""))
            messages.success(request, "Richiesta inviata: la segreteria la esaminerà.")
        except servizi.OperazioneNonValida as e:
            messages.error(request, " ".join(e.messages))
        return redirect("area:area")


class TelegramView(_SocioMixin, TemplateView):
    template_name = "area/telegram.html"

    def get_context_data(self, **kwargs):
        from apps.comunicazioni import telegram
        from apps.core.models import CanaleTelegram
        from apps.patrimonio.servizi import qr_svg

        if not CanaleTelegram.corrente().pronto:
            raise Http404
        link = telegram.link_invito(self.soggetto)
        return super().get_context_data(link=link, qr=qr_svg(link), **kwargs)


class EsciView(View):
    http_method_names = ["post"]

    def post(self, request):
        servizi.chiudi_sessione(request)
        messages.success(request, "Sei uscito dall'area personale.")
        return redirect("area:accesso")


# --- per la segreteria ---------------------------------------------------------------------


class RichiestaGestitaView(PermessoMixin, View):
    permission_required = "anagrafica.change_soggetto"
    http_method_names = ["post"]

    def post(self, request, pk):
        r = get_object_or_404(RichiestaArea, pk=pk, gestita_il__isnull=True)
        servizi.segna_gestita(r, request.user)
        messages.success(request, f"Richiesta di {r.soggetto} segnata come gestita.")
        return redirect(request.POST.get("torna") or r.soggetto.get_absolute_url())
