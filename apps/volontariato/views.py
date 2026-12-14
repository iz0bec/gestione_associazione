# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Viste del volontariato: registro, iscrizioni (anche di più soci), servizi
# *              e presenze, ore, riepilogo, registro e attestato in PDF, impostazioni
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

from datetime import date
from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db.models import Count, Q, Sum
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views import View
from django.views.generic import TemplateView

from apps.anagrafica.models import Soggetto
from apps.core.models import Organizzazione
from apps.core.pdf import risposta_pdf
from apps.core.views import PermessoMixin
from apps.soci import sezioni

from . import servizi
from .forms import (
    AggiungiPersonaForm,
    CessazioneForm,
    ImpostazioniForm,
    IscriviSociForm,
    IscrizioneForm,
    OreForm,
    ServizioForm,
)
from .models import Ambito, Partecipazione, Prestazione, Servizio, Volontario
from .viste_impiego import contesto as contesto_impiego

LETTURA = "volontariato.view_volontario"
GESTIONE = "volontariato.gestisci_volontariato"


def _anno(request):
    try:
        return int(request.GET.get("anno") or date.today().year)
    except ValueError:
        return date.today().year


def _volontari(utente):
    return sezioni.filtra(Volontario.objects.select_related("soggetto", "sezione"), utente)


def _servizi(utente):
    return sezioni.filtra(Servizio.objects.select_related("ambito", "sezione"), utente)


class RegistroView(PermessoMixin, TemplateView):
    permission_required = LETTURA
    template_name = "volontariato/registro.html"

    def get_template_names(self):
        if self.request.htmx:
            return ["volontariato/registro.html#elenco"]
        return [self.template_name]

    def get_context_data(self, **kwargs):
        g = self.request.GET
        qs = _volontari(self.request.user).prefetch_related("ambiti")
        stato = g.get("stato", "attivi")
        if stato == "attivi":
            qs = qs.filter(cessato_il__isnull=True)
        elif stato == "cessati":
            qs = qs.filter(cessato_il__isnull=False)
        if g.get("q"):
            for parola in g["q"].split():
                qs = qs.filter(Q(soggetto__cognome__icontains=parola)
                               | Q(soggetto__nome__icontains=parola))  # fmt: skip
        if g.get("ambito"):
            qs = qs.filter(ambiti=g["ambito"])
        anno = date.today().year
        elenco = list(qs)
        for v in elenco:
            v.coperto, v.copertura = servizi.copertura(v.soggetto)
        ore = dict(
            Prestazione.objects
            .filter(data__year=anno, soggetto__in=[v.soggetto_id for v in elenco])
            .values_list("soggetto").annotate(t=Sum("ore"))
        )  # fmt: skip
        for v in elenco:
            v.ore_anno = ore.get(v.soggetto_id, 0)
        return super().get_context_data(
            volontari=elenco, stato=stato, ambiti=Ambito.objects.filter(attivo=True), anno=anno,
            non_coperti=sum(1 for v in elenco if v.attivo and not v.coperto), **kwargs,
        )  # fmt: skip


class VolontarioView(PermessoMixin, View):
    permission_required = LETTURA

    def get(self, request, pk):
        v = get_object_or_404(_volontari(request.user), pk=pk)
        anno = _anno(request)
        coperto, copertura = servizi.copertura(v.soggetto)
        righe = servizi.ore_di(v.soggetto, anno)
        partecipazioni = (
            Partecipazione.objects.filter(soggetto=v.soggetto).select_related("servizio")
            .order_by("-servizio__inizio")[:20]
        )  # fmt: skip
        from apps.patrimonio import dpi

        from . import qualifiche

        correnti, storico_qualifiche, proposte = qualifiche.di(v.soggetto)
        dpi_ricevuti = dpi.consegnati_a(v.soggetto) if request.user.has_perm(
            "patrimonio.view_bene") else []  # fmt: skip
        return render(request, "volontariato/volontario.html", {
            "qualifiche": correnti, "storico_qualifiche": storico_qualifiche,
            "dpi_ricevuti": dpi_ricevuti,
            "proposte": proposte,
            "v": v, "coperto": coperto, "copertura": copertura, "anno": anno, "righe": righe,
            "totale": sum((r["ore"] for r in righe), Decimal(0)),
            "partecipazioni": partecipazioni, "cessazione": CessazioneForm(),
            "storico": Volontario.objects.filter(soggetto=v.soggetto).exclude(pk=v.pk),
        })  # fmt: skip


class IscrizioneView(PermessoMixin, View):
    """Nuova iscrizione nel registro, o modifica di ambiti, copertura e note."""

    permission_required = GESTIONE

    def _istanza(self, pk):
        return get_object_or_404(_volontari(self.request.user), pk=pk) if pk else None

    def _form(self, pk, dati=None):
        initial = {}
        if not pk and self.request.GET.get("soggetto"):
            initial["soggetto"] = self.request.GET["soggetto"]
        return IscrizioneForm(dati, instance=self._istanza(pk), initial=initial,
                              sezioni=sezioni.sezioni_di(self.request.user))  # fmt: skip

    def get(self, request, pk=None):
        return render(request, "volontariato/iscrizione.html",
                      {"form": self._form(pk), "v": self._istanza(pk)})  # fmt: skip

    def post(self, request, pk=None):
        form = self._form(pk, request.POST)
        if form.is_valid():
            if pk:
                v = form.save(commit=False)
                v.modificato_da = request.user
                v.save()
                form.save_m2m()
                messages.success(request, "Scheda del volontario aggiornata.")
                return redirect(v)
            d = form.cleaned_data
            try:
                if d.get("sezione"):
                    sezioni.controlla(request.user, d["sezione"].pk)
                v = servizi.iscrivi(
                    d["soggetto"], request.user, data=d["iscritto_il"], sezione=d.get("sezione"),
                    ambiti=d["ambiti"], polizza=d["polizza"],
                    polizza_scadenza=d["polizza_scadenza"], note=d["note"],
                )  # fmt: skip
            except servizi.OperazioneNonValida as e:
                form.add_error(None, str(e))
            else:
                messages.success(request, f"Iscritto nel registro con il numero {v.numero}.")
                return redirect(v)
        return render(request, "volontariato/iscrizione.html",
                      {"form": form, "v": self._istanza(pk)})  # fmt: skip


class CessaView(PermessoMixin, View):
    permission_required = GESTIONE

    def post(self, request, pk):
        v = get_object_or_404(_volontari(request.user), pk=pk)
        form = CessazioneForm(request.POST)
        if form.is_valid():
            try:
                servizi.cessa(v, request.user, data=form.cleaned_data["data"],
                              motivo=form.cleaned_data["motivo"])  # fmt: skip
                messages.success(request, "Iscrizione cessata: resta nel registro con la data.")
            except servizi.OperazioneNonValida as e:
                messages.error(request, str(e))
        return redirect(v)


class IscriviSociView(PermessoMixin, View):
    """Iscrizione di più soci insieme, con l'anteprima di chi entra."""

    permission_required = GESTIONE

    def _ctx(self, form):
        soci = []
        if form.is_valid():
            d = form.cleaned_data
            if d.get("sezione"):
                scelte = [d["sezione"]]
            elif sezioni.limitato(self.request.user):
                scelte = sezioni.sezioni_di(self.request.user)
            else:
                scelte = None
            soci = servizi.soci_iscrivibili(criterio=d["criterio"], anno=d["anno"], sezioni=scelte)
        return {"form": form, "soci": soci}

    def get(self, request):
        dati = request.GET if "criterio" in request.GET else None
        form = IscriviSociForm(dati, sezioni=sezioni.sezioni_di(request.user))
        if dati is None:
            form = IscriviSociForm({"criterio": "in_regola", "anno": date.today().year,
                                    "data": date.today().isoformat()},
                                   sezioni=sezioni.sezioni_di(request.user))  # fmt: skip
        return render(request, "volontariato/iscrivi_soci.html", self._ctx(form))

    def post(self, request):
        form = IscriviSociForm(request.POST, sezioni=sezioni.sezioni_di(request.user))
        ctx = self._ctx(form)
        if not form.is_valid():
            return render(request, "volontariato/iscrivi_soci.html", ctx)
        scelti = set(request.POST.getlist("soci"))
        soci = [s for s in ctx["soci"] if str(s.pk) in scelti]
        if not soci:
            messages.error(request, "Nessun socio scelto.")
            return render(request, "volontariato/iscrivi_soci.html", ctx)
        nuove = servizi.iscrivi_soci(soci, request.user, data=form.cleaned_data["data"])
        messages.success(request, f"Iscritti nel registro {len(nuove)} soci.")
        return redirect("volontariato:registro")


# --- servizi ---------------------------------------------------------------------------------


class ServiziView(PermessoMixin, TemplateView):
    permission_required = LETTURA
    template_name = "volontariato/servizi.html"

    def get_context_data(self, **kwargs):
        qs = _servizi(self.request.user).annotate(
            n_iscritti=Count("partecipazioni",
                             filter=~Q(partecipazioni__stato=Partecipazione.Stato.RITIRATO)),
        )  # fmt: skip
        adesso = timezone.now()
        aperti = qs.filter(stato=Servizio.Stato.PROGRAMMATO).order_by("inizio")
        return super().get_context_data(
            prossimi=aperti.filter(fine__gte=adesso),
            da_chiudere=aperti.filter(fine__lt=adesso),
            svolti=qs.exclude(stato=Servizio.Stato.PROGRAMMATO)[:30],
            **kwargs,
        )  # fmt: skip


class ServizioModuloView(PermessoMixin, View):
    permission_required = GESTIONE

    def _form(self, pk, dati=None, initial=None):
        istanza = get_object_or_404(_servizi(self.request.user), pk=pk) if pk else None
        return ServizioForm(dati, instance=istanza, sezioni=sezioni.sezioni_di(self.request.user),
                            utente=self.request.user, initial=initial)  # fmt: skip

    def _iniziali(self, request):
        """?modello=<id>&giorno=AAAA-MM-GG (nuovo dal modello) o ?da=<id> (duplica)."""
        from .models import TipoServizio

        if (m := request.GET.get("modello", "")).isdigit():
            modello = get_object_or_404(TipoServizio, pk=m, attivo=True)
            try:
                giorno = date.fromisoformat(request.GET.get("giorno", ""))
            except ValueError:
                giorno = timezone.localdate()
            return servizi.iniziali_da_modello(modello, giorno), modello
        if (d := request.GET.get("da", "")).isdigit():
            origine = get_object_or_404(_servizi(request.user), pk=d)
            return servizi.iniziali_da_servizio(origine), origine
        return None, None

    def get(self, request, pk=None):
        from .models import TipoServizio

        iniziali, origine = (None, None) if pk else self._iniziali(request)
        form = self._form(pk, initial=iniziali)
        return render(request, "volontariato/servizio_modulo.html", {
            "form": form, "servizio": form.instance if pk else None, "origine": origine,
            "modelli": [] if pk else TipoServizio.objects.filter(attivo=True),
        })  # fmt: skip

    def post(self, request, pk=None):
        form = self._form(pk, request.POST)
        if form.is_valid():
            try:
                s = servizi.salva_servizio(form, request.user)
                messages.success(request, "Servizio salvato.")
                return redirect(s)
            except servizi.OperazioneNonValida as e:
                form.add_error(None, str(e))
        return render(request, "volontariato/servizio_modulo.html",
                      {"form": form, "servizio": form.instance if pk else None})  # fmt: skip


class ServizioView(PermessoMixin, View):
    permission_required = LETTURA

    def get(self, request, pk):
        s = get_object_or_404(_servizi(request.user), pk=pk)
        giorno = timezone.localtime(s.inizio).date()
        partecipanti = list(s.partecipazioni.select_related("soggetto"))
        from . import qualifiche

        for p in partecipanti:
            p.coperto, p.copertura = servizi.copertura(p.soggetto, giorno)
            p.mancanti = qualifiche.mancanti(s, p.soggetto)
            p.nel_registro = servizi.iscrizione_attiva(p.soggetto) is not None
        presenti = {p.soggetto_id: p.ore for p in s.prestazioni.all()}
        from apps.presenze.servizi import presenze_per_servizio

        timbrate = presenze_per_servizio(s)
        for p in partecipanti:
            p.ore = presenti.get(p.soggetto_id)
            p.timbrato = p.soggetto_id in timbrate
            p.ore_proposte = (timbrate.get(p.soggetto_id) or s.ore_previste) + s.ore_viaggio
        return render(request, "volontariato/servizio.html", {
            "servizio": s, "partecipanti": partecipanti,
            "aggiungi": AggiungiPersonaForm(escludi=[p.soggetto_id for p in partecipanti
                                                     if p.stato != "ritirato"]),
            "si_chiude": s.stato == Servizio.Stato.PROGRAMMATO and s.inizio <= timezone.now(),
            "con_timbrature": bool(timbrate),
            "imp": servizi.impostazioni(),
            "avvisi": servizi.avvisi_servizio(s),
            **contesto_impiego(s, utente=request.user),
        })  # fmt: skip


class ServizioAzioneView(PermessoMixin, View):
    permission_required = GESTIONE

    def post(self, request, pk, azione):
        s = get_object_or_404(_servizi(request.user), pk=pk)
        try:
            if azione == "iscrivi":
                form = AggiungiPersonaForm(request.POST)
                if not form.is_valid():
                    raise servizi.OperazioneNonValida("Scegli una persona.")
                _, avviso = servizi.iscrivi_a_servizio(s, form.cleaned_data["soggetto"],
                                                       utente=request.user)  # fmt: skip
                messages.success(request, "Iscrizione registrata.")
                if avviso:
                    messages.warning(request, avviso)
            elif azione == "ritira":
                p = get_object_or_404(s.partecipazioni, pk=request.POST.get("partecipazione"))
                servizi.ritira_da_servizio(p, request.user)
            elif azione == "annulla":
                servizi.annulla_servizio(s, request.user, request.POST.get("motivo", ""))
                messages.success(request, "Servizio annullato.")
            elif azione == "chiudi":
                ore = {}
                for p in s.partecipazioni.select_related("soggetto"):
                    if request.POST.get(f"presente_{p.pk}"):
                        ore[p.soggetto] = _ore(request.POST.get(f"ore_{p.pk}"), s)
                avvisi = servizi.chiudi_servizio(s, request.user, ore)
                messages.success(request, f"Presenze confermate: {len(ore)}, ore registrate.")
                for a in avvisi:
                    messages.warning(request, a)
            else:
                raise Http404
        except servizi.OperazioneNonValida as e:
            messages.error(request, str(e))
        return redirect(s)


def _ore(valore, servizio):
    try:
        ore = Decimal((valore or "").replace(",", "."))
    except InvalidOperation:
        ore = servizio.ore_previste
    if not Decimal("0.25") <= ore <= 24:
        raise servizi.OperazioneNonValida("Le ore di ciascuno vanno da 0,25 a 24.")
    return ore


# --- ore e riepiloghi ------------------------------------------------------------------------


class OreView(PermessoMixin, View):
    permission_required = LETTURA

    def _ctx(self, form):
        qs = sezioni.filtra(Prestazione.objects.select_related("soggetto", "ambito", "servizio"),
                            self.request.user)  # fmt: skip
        return {"form": form, "ore": qs[:100]}

    def get(self, request):
        iniziale = (
            {"soggetto": request.GET.get("soggetto")} if request.GET.get("soggetto") else None
        )
        return render(request, "volontariato/ore.html", self._ctx(OreForm(initial=iniziale)))

    def post(self, request):
        if not request.user.has_perm(GESTIONE):
            raise PermissionDenied
        if request.POST.get("elimina"):
            p = get_object_or_404(sezioni.filtra(Prestazione.objects.all(), request.user),
                                  pk=request.POST["elimina"])  # fmt: skip
            try:
                servizi.elimina_ore(p, request.user)
                messages.success(request, "Ore eliminate.")
            except servizi.OperazioneNonValida as e:
                messages.error(request, str(e))
            return redirect("volontariato:ore")
        form = OreForm(request.POST)
        if form.is_valid():
            p = servizi.registra_ore(form, request.user)
            messages.success(request, f"Registrate {p.ore} ore per {p.soggetto.nome_completo}.")
            if p.occasionale:
                messages.warning(request, f"{p.soggetto.nome_completo} non è nel registro dei "
                                 "volontari: ore occasionali.")  # fmt: skip
            coperto, perche = servizi.copertura(p.soggetto, p.data)
            if not coperto:
                messages.warning(request, f"{p.soggetto.nome_completo}: {perche}.")
            return redirect("volontariato:ore")
        return render(request, "volontariato/ore.html", self._ctx(form))


class RiepilogoView(PermessoMixin, TemplateView):
    permission_required = LETTURA
    template_name = "volontariato/riepilogo.html"

    def get_context_data(self, **kwargs):
        anno = _anno(self.request)
        ids = sezioni.id_sezioni(self.request.user)
        return super().get_context_data(
            anno=anno, r=servizi.riepilogo(anno, sezioni=ids),
            anni=range(date.today().year, date.today().year - 6, -1), **kwargs,
        )  # fmt: skip


class RegistroPdfView(PermessoMixin, View):
    permission_required = LETTURA

    def get(self, request):
        volontari = _volontari(request.user).order_by("numero")
        return risposta_pdf("volontariato/pdf/registro.html", {
            "volontari": volontari, "organizzazione": Organizzazione.corrente(),
            "oggi": date.today(),
        }, "registro_volontari.pdf")  # fmt: skip


class AttestatoView(PermessoMixin, View):
    permission_required = LETTURA

    def get(self, request, soggetto, anno):
        s = get_object_or_404(Soggetto, pk=soggetto)
        # chi vede solo la propria sezione: persone del suo registro o con ore nella sezione
        if sezioni.limitato(request.user) and not (
            _volontari(request.user).filter(soggetto=s).exists()
            or sezioni.filtra(Prestazione.objects.filter(soggetto=s), request.user).exists()
        ):
            raise Http404
        return attestato(s, anno)


def attestato(soggetto, anno):
    righe = servizi.ore_di(soggetto, anno)
    if not righe:
        raise Http404
    return risposta_pdf("volontariato/pdf/attestato.html", {
        "soggetto": soggetto, "anno": anno, "righe": righe,
        "totale": sum((r["ore"] for r in righe), Decimal(0)),
        "organizzazione": Organizzazione.corrente(), "oggi": date.today(),
    }, f"attestato_volontariato_{anno}.pdf")  # fmt: skip


class ImpostazioniView(PermessoMixin, View):
    permission_required = "volontariato.change_impostazioni"

    def get(self, request):
        form = ImpostazioniForm(instance=servizi.impostazioni())
        return render(request, "volontariato/impostazioni.html", {"form": form})

    def post(self, request):
        form = ImpostazioniForm(request.POST, instance=servizi.impostazioni())
        if form.is_valid():
            servizi.salva_impostazioni(form, request.user)
            messages.success(request, "Impostazioni del volontariato salvate.")
            return redirect("volontariato:registro")
        return render(request, "volontariato/impostazioni.html", {"form": form})


class FoglioFirmeView(PermessoMixin, View):
    """Foglio firme da stampare prima del servizio: iscritti, ora di entrata e uscita, firma; righe
    vuote per chi si aggiunge."""

    permission_required = LETTURA

    def get(self, request, pk):
        s = get_object_or_404(_servizi(request.user), pk=pk)
        iscritti = list(
            s.iscritti().select_related("soggetto").order_by("soggetto__cognome", "soggetto__nome")
        )
        vuote = max(4, (s.posti or 0) - len(iscritti))
        return risposta_pdf("volontariato/pdf/foglio_firme.html", {
            "servizio": s, "iscritti": iscritti, "vuote": range(vuote),
            "organizzazione": Organizzazione.corrente(), "oggi": date.today(),
        }, f"foglio_firme_{s.pk}.pdf")  # fmt: skip
