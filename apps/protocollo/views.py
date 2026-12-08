# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Viste del protocollo: registro con ricerca, registrazione, scheda,
# *              allegati (scaricati solo con permesso), annullamento, ricevuta, registri
# *              giornalieri, posta da protocollare, caselle e titolario.
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

import io
from datetime import date

from django.conf import settings
from django.contrib import messages
from django.contrib.contenttypes.models import ContentType
from django.core.files.storage import default_storage
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse, reverse_lazy
from django.views import View
from django.views.generic import (
    CreateView,
    DetailView,
    FormView,
    ListView,
    TemplateView,
    UpdateView,
)
from django_filters.views import FilterView

from apps.anagrafica.models import Soggetto
from apps.core import invio
from apps.core.audit import Azione, campi_modificati, registra
from apps.core.models import EventoAudit, Organizzazione
from apps.core.pdf import risposta_pdf
from apps.core.views import EliminaModelloView, PermessoMixin

from . import buste, deposito, fascicoli, segnatura, servizi, spedizioni
from .filtri import FascicoloFilter, ProtocolloFilter
from .forms import (
    AllegatiForm,
    ClassificazioneForm,
    FascicoloForm,
    ManualeGestioneForm,
    ModelloProtocolloForm,
    ModificaForm,
    ProtocollaMessaggioForm,
    ProtocolloForm,
    SigilloForm,
    SpedizioneForm,
    imposta_fascicoli,
)
from .models import (
    Allegato,
    CasellaPosta,
    Classificazione,
    DocumentoDaFirmare,
    Fascicolo,
    ManualeGestione,
    MessaggioRicevuto,
    ModelloProtocollo,
    Protocollo,
    RegistroGiornaliero,
    SigilloSegnatura,
    Spedizione,
)
from .servizi import OperazioneNonValida


def _errore(request, e):
    messages.error(request, " ".join(e.messages))


def _scarica(file_field, nome, tipo, *, in_linea=False):
    """Risposta di download sicura: nome ripulito, tipo dedotto dal server, niente esecuzione."""
    try:
        f = file_field.open("rb")
    except FileNotFoundError:
        raise Http404("File non trovato.") from None
    risposta = FileResponse(f, as_attachment=not in_linea, filename=nome, content_type=tipo)
    risposta["Content-Security-Policy"] = "default-src 'none'; sandbox"
    risposta["X-Content-Type-Options"] = "nosniff"
    return risposta


class _ProtocolloVisibileMixin:
    """Recupera il protocollo solo se visibile all'utente (i riservati richiedono il permesso)."""

    def protocollo(self, pk):
        return get_object_or_404(Protocollo.objects.visibili_a(self.request.user), pk=pk)


# --- registro --------------------------------------------------------------------------------


class ElencoView(PermessoMixin, FilterView):
    permission_required = "protocollo.view_protocollo"
    filterset_class = ProtocolloFilter
    paginate_by = 30
    template_name = "protocollo/elenco.html"

    def get_queryset(self):
        return (
            Protocollo.objects.visibili_a(self.request.user)
            .select_related("classificazione")
            .prefetch_related("corrispondenti", "allegati")
        )

    def get_template_names(self):
        if self.request.htmx and not self.request.htmx.boosted:
            return ["protocollo/elenco.html#tabella"]
        return [self.template_name]


class DettaglioView(PermessoMixin, _ProtocolloVisibileMixin, DetailView):
    permission_required = "protocollo.view_protocollo"
    template_name = "protocollo/dettaglio.html"
    context_object_name = "protocollo"

    def get_object(self, queryset=None):
        p = self.protocollo(self.kwargs["pk"])
        if p.riservato:
            registra(Azione.CONSULTAZIONE, p, descrizione=f"Protocollo riservato {p.segnatura}")
        return p

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        p = self.object
        ctx["risposte"] = p.risposte.visibili_a(self.request.user)
        utente = self.request.user
        ctx["fascicoli"] = p.fascicoli.visibili_a(utente).select_related("classificazione")
        if utente.has_perm("protocollo.change_fascicolo") and not p.annullato:
            ctx["fascicoli_aperti"] = (
                Fascicolo.objects.visibili_a(utente).aperti().exclude(protocolli=p)
                .select_related("classificazione")
            )  # fmt: skip
        ctx["form_allegati"] = AllegatiForm()
        ctx["da_firmare"] = DocumentoDaFirmare.objects.filter(protocollo=p).first()
        if buste.con_buste(p):
            righe = buste.righe_destinatari(p)
            ctx["spedizione"] = [r for r in righe if r["Avviso"]]
            ctx["su_carta"] = len(righe) if buste.solo_senza_email(p) else None
        ctx["spedizioni"] = p.spedizioni.select_related("servizio", "creato_da").prefetch_related(
            "destinatari", "allegati"
        )
        ctx["puo_spedire"] = spedizioni.puo_spedire(p) and self.request.user.has_perm(
            spedizioni.PERMESSO
        )
        ctx["invio_attivo"] = spedizioni.invio_attivo()
        if self.request.user.has_perm("core.view_eventoaudit"):
            ctx["storia"] = EventoAudit.objects.filter(
                oggetto_tipo=ContentType.objects.get_for_model(Protocollo), oggetto_id=str(p.pk)
            )[:30]
        return ctx


class NuovoView(PermessoMixin, FormView):
    permission_required = "protocollo.add_protocollo"
    form_class = ProtocolloForm
    template_name = "protocollo/nuovo.html"

    def _modello(self):
        pk = self.request.GET.get("modello", "")
        if pk.isdigit():
            return ModelloProtocollo.objects.filter(pk=pk, attivo=True).first()
        return None

    def get_initial(self):
        iniziali = {"direzione": self.request.GET.get("direzione", Protocollo.Direzione.ENTRATA)}
        if modello := self._modello():
            iniziali.update(modello.valori())
        if risposta := self.request.GET.get("risposta"):
            p = Protocollo.objects.visibili_a(self.request.user).filter(pk=risposta).first()
            if p:
                iniziali.update(
                    in_risposta_a=p.segnatura,
                    oggetto=f"Risposta: {p.oggetto}"[:500],
                    direzione=Protocollo.Direzione.USCITA,
                    mezzo=p.mezzo,  # si risponde con lo stesso mezzo (PEC a una PEC)
                    classificazione=p.classificazione,
                    destinatari=[c.soggetto for c in p.mittenti if c.soggetto],
                    destinatari_altri="\n".join(
                        _riga_corrispondente(c) for c in p.mittenti if not c.soggetto
                    ),
                )
            if p and (f := p.fascicoli.visibili_a(self.request.user).aperti().first()):
                iniziali["fascicolo"] = f  # la risposta va nella stessa pratica
        if (pk := self.request.GET.get("fascicolo", "")).isdigit():
            f = Fascicolo.objects.visibili_a(self.request.user).aperti().filter(pk=pk).first()
            if f:
                iniziali["fascicolo"] = f
                if not iniziali.get("classificazione"):
                    iniziali["classificazione"] = f.classificazione
        if soggetto := self.request.GET.get("soggetto"):
            s = Soggetto.objects.filter(pk=soggetto).first()
            if s:
                campo = "destinatari" if iniziali["direzione"] == "uscita" else "mittenti"
                iniziali[campo] = [s]
        return iniziali

    def get_form(self, form_class=None):
        form = super().get_form(form_class)
        imposta_fascicoli(form, self.request.user)
        return form

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        form = ctx["form"]
        for campo in ("mittenti", "destinatari"):
            valore = form[campo].value() or []
            ids = [getattr(v, "pk", v) for v in valore]
            ctx[f"scelti_{campo}"] = Soggetto.objects.filter(pk__in=ids)
        ctx["modelli"] = ModelloProtocollo.objects.filter(attivo=True)
        ctx["modello_scelto"] = self._modello()
        ctx["estensioni"] = ", ".join(sorted(settings.PROTOCOLLO_ESTENSIONI))
        ctx["max_mb"] = settings.PROTOCOLLO_ALLEGATO_MAX_MB
        return ctx

    def form_valid(self, form):
        try:
            p = servizi.registra_protocollo(
                form.dati_protocollo(),
                form.corrispondenti,
                self.request.user,
                allegati=form.cleaned_data["allegati"],
                fascicolo=form.cleaned_data.get("fascicolo"),
            )
        except OperazioneNonValida as e:
            form.add_error(None, e)
            return self.form_invalid(form)
        messages.success(self.request, f"Registrato il protocollo n. {p.segnatura}.")
        return redirect(p)


class CercaSoggettiView(PermessoMixin, TemplateView):
    """Risultati della ricerca in anagrafica per scegliere i corrispondenti (HTMX)."""

    permission_required = "protocollo.add_protocollo"
    template_name = "protocollo/_cerca_soggetti.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        campo = self.request.GET.get("campo")
        if campo not in ("mittenti", "destinatari"):
            raise Http404
        q = self.request.GET.get(f"cerca_{campo}", "").strip()
        ctx["campo"] = campo
        ctx["risultati"] = Soggetto.objects.attivi().ricerca(q)[:10] if len(q) >= 2 else []
        return ctx


class SceltaSoggettoView(PermessoMixin, TemplateView):
    """Etichetta del soggetto scelto, con la casella che lo invia nel modulo (HTMX)."""

    permission_required = "protocollo.add_protocollo"
    template_name = "protocollo/_soggetto_scelto.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        campo = self.request.GET.get("campo")
        if campo not in ("mittenti", "destinatari"):
            raise Http404
        ctx["campo"] = campo
        ctx["s"] = get_object_or_404(Soggetto, pk=self.request.GET.get("id"))
        return ctx


class ModificaView(PermessoMixin, _ProtocolloVisibileMixin, UpdateView):
    permission_required = "protocollo.change_protocollo"
    form_class = ModificaForm
    template_name = "protocollo/modifica.html"
    context_object_name = "protocollo"

    def get_object(self, queryset=None):
        p = self.protocollo(self.kwargs["pk"])
        if p.annullato:
            raise Http404("Protocollo annullato.")
        return p

    def form_valid(self, form):
        self.object = servizi.modifica_protocollo(form, self.request.user)
        messages.success(self.request, "Dati aggiornati.")
        return redirect(self.object)


class _AzioneView(PermessoMixin, _ProtocolloVisibileMixin, View):
    http_method_names = ["post"]

    def post(self, request, pk):
        p = self.protocollo(pk)
        try:
            self.esegui(request, p)
        except OperazioneNonValida as e:
            _errore(request, e)
        return redirect(p)


class AnnullaView(_AzioneView):
    permission_required = "protocollo.annulla_protocollo"

    def esegui(self, request, p):
        servizi.annulla_protocollo(p, request.user, request.POST.get("motivo", ""))
        messages.success(request, f"Protocollo {p.segnatura} annullato.")


class AllegatiView(_AzioneView):
    permission_required = "protocollo.change_protocollo"

    def esegui(self, request, p):
        form = AllegatiForm(request.POST, request.FILES)
        if not form.is_valid() or not form.cleaned_data["allegati"]:
            raise OperazioneNonValida("Scegliere almeno un file.")
        nuovi = servizi.carica_allegati(p, form.cleaned_data["allegati"], request.user)
        messages.success(request, f"Aggiunti {len(nuovi)} documenti.")


class ScaricaAllegatoView(PermessoMixin, View):
    permission_required = "protocollo.view_protocollo"

    def get(self, request, pk):
        a = get_object_or_404(
            Allegato.objects.select_related("protocollo"),
            pk=pk,
            protocollo__in=Protocollo.objects.visibili_a(request.user),
        )
        if a.protocollo.riservato:
            registra(Azione.CONSULTAZIONE, a.protocollo, descrizione=f"Allegato «{a.nome}»")
        in_linea = request.GET.get("vedi") == "1" and a.tipo in (
            "application/pdf",
            "image/png",
            "image/jpeg",
        )
        return _scarica(a.file, a.nome, a.tipo, in_linea=in_linea)


def _allegato_visibile(request, pk):
    return get_object_or_404(
        Allegato.objects.select_related("protocollo"),
        pk=pk,
        protocollo__in=Protocollo.objects.visibili_a(request.user),
    )


class ContenutoP7mView(PermessoMixin, View):
    """Il documento contenuto in una busta firmata .p7m, da leggere senza programmi di firma."""

    permission_required = "protocollo.view_protocollo"

    def get(self, request, pk):
        a = _allegato_visibile(request, pk)
        try:
            nome, dati = servizi.contenuto_p7m(a)
        except OperazioneNonValida as e:
            _errore(request, e)
            return redirect(a.protocollo)
        if a.protocollo.riservato:
            registra(Azione.CONSULTAZIONE, a.protocollo, descrizione=f"Contenuto di «{a.nome}»")
        tipo = servizi.tipo_file(nome)
        in_linea = request.GET.get("vedi") == "1" and tipo == "application/pdf"
        return _scarica_dati(dati, nome, tipo or "application/octet-stream", in_linea=in_linea)


class VerificaFirmaView(PermessoMixin, View):
    permission_required = "protocollo.view_protocollo"
    http_method_names = ["post"]

    def post(self, request, pk):
        a = _allegato_visibile(request, pk)
        esito = servizi.verifica_firma(a, request.user)
        if esito is None:
            messages.info(request, f"«{a.nome}» non porta firme digitali.")
        elif esito["esito"] == "valida":
            messages.success(request, f"«{a.nome}»: firma valida.")
        else:
            messages.warning(request, f"«{a.nome}»: {esito.get('messaggio') or 'firma non valida'}")
        return redirect(a.protocollo)


class DaFirmareView(PermessoMixin, _ProtocolloVisibileMixin, View):
    """La bozza da firmare digitalmente."""

    permission_required = "protocollo.view_protocollo"

    def get(self, request, pk):
        p = self.protocollo(pk)
        doc = get_object_or_404(DocumentoDaFirmare, protocollo=p)
        return _scarica(doc.file, doc.nome, "application/pdf",
                        in_linea=request.GET.get("vedi") == "1")  # fmt: skip


class CaricaFirmatoView(_AzioneView):
    permission_required = "protocollo.change_protocollo"

    def esegui(self, request, p):
        file = request.FILES.get("firmato")
        if file is None:
            raise OperazioneNonValida("Scegliere il file firmato.")
        a = servizi.carica_firmato(
            p, file, request.user,
            autografa=request.POST.get("autografa") == "1",
            diverso=request.POST.get("diverso") == "1",
        )  # fmt: skip
        messages.success(request, f"Documento firmato caricato: {a.nome}.")
        from apps.organi.models import Verbale
        from apps.organi.servizi import firma_verbale

        verbale = Verbale.objects.filter(protocollo=p).first()
        stato = firma_verbale(verbale) if verbale else None
        if stato and stato["mancanti"]:
            messages.warning(
                request,
                f"Verbale n. {verbale.numero}: manca la firma di {' e '.join(stato['mancanti'])}.",
            )


class RicevutaView(PermessoMixin, _ProtocolloVisibileMixin, View):
    """Ricevuta di protocollazione (es. per chi consegna un documento a mano)."""

    permission_required = "protocollo.view_protocollo"

    def get(self, request, pk):
        p = self.protocollo(pk)
        return risposta_pdf(
            "protocollo/pdf/ricevuta.html",
            {"p": p, "organizzazione": Organizzazione.corrente()},
            f"protocollo_{p.anno}_{p.numero:05d}.pdf",
            sigilla=True,
        )


class SpedizioneView(PermessoMixin, _ProtocolloVisibileMixin, View):
    """Destinatari in CSV, buste DL in Word ed etichette adesive in PDF per la carta."""

    permission_required = "protocollo.view_protocollo"
    TIPI = {
        "csv": "text/csv; charset=utf-8",
        "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "pdf": "application/pdf",
    }

    def get(self, request, pk, formato):
        p = self.protocollo(pk)
        if formato not in ("csv", "stampa-unione", "buste", "etichette") or not buste.con_buste(p):
            raise Http404("Nessuna spedizione su carta per questo protocollo.")
        if formato == "etichette":
            foglio = buste.formato_etichette(request.GET.get("foglio"))
            inizio = buste.posizione_iniziale(request.GET.get("inizio"), foglio)
            dati, nome = buste.etichette_protocollo(p, request.user, foglio, inizio)
            tipo = self.TIPI["pdf"]
        elif formato == "csv":
            dati, nome = buste.csv_destinatari(p, request.user)
            tipo = self.TIPI["csv"]
        else:
            dati, nome = buste.docx_buste(p, request.user, compilate=formato == "buste")
            tipo = self.TIPI["docx"]
        risposta = HttpResponse(dati, content_type=tipo)
        risposta["Content-Disposition"] = f'attachment; filename="{nome}"'
        risposta["Content-Security-Policy"] = "default-src 'none'; sandbox"
        risposta["X-Content-Type-Options"] = "nosniff"
        return risposta


class SpedisciView(PermessoMixin, _ProtocolloVisibileMixin, TemplateView):
    """Spedizione per email o PEC di un protocollo in uscita."""

    permission_required = spedizioni.PERMESSO
    template_name = "protocollo/spedisci.html"

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated and request.user.has_perm(self.permission_required):
            self.p = self.protocollo(kwargs["pk"])
            if not spedizioni.puo_spedire(self.p):
                messages.error(request, "Si spediscono solo i protocolli in uscita non annullati.")
                return redirect(self.p)
        return super().dispatch(request, *args, **kwargs)

    def _servizio(self, valore):
        servizi = list(invio.servizi_attivi())
        if valore is None:
            return servizi, spedizioni.servizio_proposto(self.p, servizi)
        return servizi, next((s for s in servizi if str(s.pk) == str(valore)), None)

    def _form(self, dati=None, valore=None):
        servizi, servizio = self._servizio(valore)
        proposti = spedizioni.indirizzi_proposti(self.p, pec=bool(servizio and servizio.pec))
        iniziali = {
            "da": str(servizio.pk) if servizio else "",
            "testo": spedizioni.testo_proposto(self.p),
            "documenti": list(self.p.allegati.values_list("pk", flat=True)),
        }
        if self.request.htmx and dati is None:  # ricarica per il cambio di servizio
            iniziali["testo"] = self.request.GET.get("testo") or iniziali["testo"]
            iniziali["documenti"] = self.request.GET.getlist("documenti") or iniziali["documenti"]
        form = SpedizioneForm(
            dati, initial=iniziali, protocollo=self.p, servizi=servizi, proposti=proposti,
            url_ricarica=reverse("protocollo:spedisci", args=[self.p.pk]),
        )  # fmt: skip
        return form, servizio

    def _avviso(self, servizio):
        destinatari = [
            (r["corrispondente"], r["nome"], r["indirizzo"])
            for r in spedizioni.indirizzi_proposti(self.p, pec=bool(servizio and servizio.pec))
            if r["indirizzo"]
        ]
        return spedizioni.controllo_canale(self.p, servizio or invio.servizio_generale(),
                                           destinatari)  # fmt: skip

    def get(self, request, *args, **kwargs):
        form, servizio = self._form(valore=request.GET.get("da"))
        return self.render_to_response(
            self.get_context_data(form=form, avviso_canale=self._avviso(servizio))
        )

    def post(self, request, *args, **kwargs):
        form, servizio = self._form(request.POST, valore=request.POST.get("da", ""))
        if form.is_valid():
            try:
                sped = spedizioni.prepara_spedizione(
                    self.p, request.user, servizio=servizio, destinatari=form.destinatari(),
                    testo=form.cleaned_data["testo"], allegati=form.cleaned_data["documenti"],
                    email_ordinaria=form.cleaned_data["email_ordinaria"],
                )  # fmt: skip
            except OperazioneNonValida as e:
                _errore(request, e)
            else:
                _esito_spedizione(request, sped)
                return redirect(self.p)
        return self.render_to_response(
            self.get_context_data(form=form, avviso_canale=self._avviso(servizio))
        )

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx.update(
            protocollo=self.p,
            invio_attivo=spedizioni.invio_attivo(),
            massimo_mb=settings.PROTOCOLLO_SPEDIZIONE_MAX_MB,
        )
        return ctx


def _riga_corrispondente(c):
    """Riga «Nome <indirizzo>» rileggibile da leggi_corrispondenti_liberi.

    La descrizione dei messaggi protocollati contiene già «<indirizzo>»: non va ripetuto, e un
    nome con «:» o «@» va tra virgolette, altrimenti l'indirizzo non si rilegge più.
    """
    if "@" not in c.indirizzo:
        return c.descrizione
    nome = c.descrizione.strip()
    if nome.endswith(f"<{c.indirizzo}>"):
        nome = nome[: -len(c.indirizzo) - 2].strip()
    nome = nome.strip('"').replace('"', "'")
    if not nome or nome == c.indirizzo:
        return c.indirizzo
    return f'"{nome}" <{c.indirizzo}>'


def _esito_spedizione(request, sped):
    """Invio immediato (se l'invio è acceso), con l'esito per l'utente."""
    totale = sped.destinatari.count()
    if not spedizioni.invio_attivo():
        messages.warning(request, f"Spedizione in coda ({totale} destinatari): l'invio delle "
                                  "email è spento in Sistema → Servizi di posta.")  # fmt: skip
        return
    inviati, errori = spedizioni.spedisci(sped)
    if errori:
        messages.error(request, f"Spediti {inviati} messaggi su {totale}; {errori} non riusciti: "
                                "si riprova in automatico, l'errore è nella scheda.")  # fmt: skip
    else:
        canale = sped.get_canale_display()
        seguito = " Le ricevute di accettazione e consegna si aggiungono da sole." if sped.canale \
            == Spedizione.Canale.PEC else ""  # fmt: skip
        messages.success(request, f"{canale} spedita a {inviati} destinatari.{seguito}")


class RiprovaSpedizioneView(PermessoMixin, View):
    permission_required = spedizioni.PERMESSO
    http_method_names = ["post"]

    def post(self, request, pk):
        sped = get_object_or_404(
            Spedizione.objects.select_related("protocollo"),
            pk=pk,
            protocollo__in=Protocollo.objects.visibili_a(request.user),
        )
        try:
            spedizioni.riprova(sped, request.user)
        except OperazioneNonValida as e:
            _errore(request, e)
        else:
            _esito_spedizione(request, sped)
        return redirect(sped.protocollo)


class EsportaView(PermessoMixin, View):
    permission_required = "protocollo.esporta_protocollo"

    def get(self, request):
        qs = Protocollo.objects.visibili_a(request.user)
        filtro = ProtocolloFilter(request.GET, queryset=qs)
        buffer = io.StringIO()
        servizi.esporta_csv(filtro.qs.order_by("anno", "numero"), buffer, request.user)
        risposta = HttpResponse("﻿" + buffer.getvalue(), content_type="text/csv; charset=utf-8")
        risposta["Content-Disposition"] = (
            f'attachment; filename="protocollo_{date.today():%Y%m%d}.csv"'
        )
        return risposta


# --- registri giornalieri --------------------------------------------------------------------


class RegistriView(PermessoMixin, ListView):
    permission_required = "protocollo.view_registrogiornaliero"
    template_name = "protocollo/registri.html"
    context_object_name = "registri"
    paginate_by = 31
    model = RegistroGiornaliero

    def post(self, request):
        if not request.user.has_perm("protocollo.esporta_protocollo"):
            return self.handle_no_permission()
        creati = servizi.genera_registri_mancanti()
        messages.success(request, f"Registri generati: {len(creati)}.")
        return redirect("protocollo:registri")


class ScaricaRegistroView(PermessoMixin, View):
    permission_required = "protocollo.view_registrogiornaliero"

    def get(self, request, pk):
        r = get_object_or_404(RegistroGiornaliero, pk=pk)
        return _scarica(
            r.file, f"registro_protocollo_{r.data:%Y%m%d}.pdf", "application/pdf", in_linea=True
        )


# --- posta da protocollare -------------------------------------------------------------------


class PostaView(PermessoMixin, ListView):
    permission_required = "protocollo.view_messaggioricevuto"
    template_name = "protocollo/posta.html"
    context_object_name = "messaggi"
    paginate_by = 30

    def get_queryset(self):
        stato = self.request.GET.get("stato", MessaggioRicevuto.Stato.NUOVO)
        qs = MessaggioRicevuto.objects.visibili().select_related("casella", "protocollo")
        if stato == MessaggioRicevuto.Stato.SCARTATO:
            return scartati_filtrati(self.request.GET)
        return qs if stato == "tutti" else qs.filter(stato=stato)

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["stato"] = self.request.GET.get("stato", MessaggioRicevuto.Stato.NUOVO)
        ctx["stati"] = [*MessaggioRicevuto.Stato.choices, ("tutti", "Tutti")]
        if ctx["stato"] == MessaggioRicevuto.Stato.SCARTATO:
            ctx["motivi"] = (
                MessaggioRicevuto.objects.visibili()
                .filter(stato=MessaggioRicevuto.Stato.SCARTATO)
                .values_list("motivo_scarto", flat=True)
                .distinct()
                .order_by("motivo_scarto")
            )
            ctx["filtro_motivo"] = self.request.GET.get("motivo", "")
            ctx["filtro_prima_del"] = self.request.GET.get("prima_del", "")
            ctx["filtrati"] = ctx["paginator"].count if ctx.get("paginator") else 0
        ctx["caselle"] = CasellaPosta.objects.filter(attiva=True)
        from apps.soci.estrazione import probabile_iscrizione

        ctx["iscrizioni"] = {
            m.pk
            for m in ctx["messaggi"]
            if m.stato == MessaggioRicevuto.Stato.NUOVO and probabile_iscrizione(m)
        }
        return ctx

    def post(self, request):
        """Scarica subito la posta (oltre al comando pianificato)."""
        if not request.user.has_perm("protocollo.gestisci_posta"):
            return self.handle_no_permission()
        from apps.core.models import Organizzazione

        from .posta import scarica_tutte

        if not Organizzazione.corrente().ricezione_posta:
            messages.warning(request, "La lettura della posta è disattivata (Sistema → Servizi "
                                      "di posta).")  # fmt: skip
            return redirect("protocollo:posta")
        for casella, esito in scarica_tutte().items():
            if isinstance(esito, int):
                messages.info(request, f"{casella}: {esito} nuovi messaggi.")
            else:
                messages.error(request, f"{casella}: {esito}")
        return redirect("protocollo:posta")


def scartati_filtrati(dati):
    """Messaggi scartati (non ripuliti) filtrati per motivo e per data dello scarto."""
    from datetime import date

    qs = (
        MessaggioRicevuto.objects.visibili()
        .filter(stato=MessaggioRicevuto.Stato.SCARTATO)
        .select_related("casella", "protocollo")
    )
    if motivo := (dati.get("motivo") or "").strip():
        qs = qs.filter(motivo_scarto=motivo)
    try:
        prima_del = date.fromisoformat(dati.get("prima_del") or "")
    except ValueError:
        prima_del = None
    if prima_del:
        qs = qs.filter(gestito_il__date__lt=prima_del)
    return qs


class MessaggioView(PermessoMixin, DetailView):
    permission_required = "protocollo.view_messaggioricevuto"
    queryset = MessaggioRicevuto.objects.visibili()
    template_name = "protocollo/messaggio.html"
    context_object_name = "messaggio"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        m = self.object
        ctx["form"] = ProtocollaMessaggioForm(initial={"oggetto": m.oggetto})
        imposta_fascicoli(ctx["form"], self.request.user)
        ctx["mittente_noto"] = servizi.soggetto_per_indirizzo(m.mittente_email)
        from apps.soci.estrazione import probabile_iscrizione

        ctx["probabile_iscrizione"] = probabile_iscrizione(m)
        if m.stato == MessaggioRicevuto.Stato.NUOVO:
            from apps.soci import modulo_tessere

            ctx["modulo_tessere"] = modulo_tessere.cerca_nel_messaggio(m)
        return ctx


class ProtocollaMessaggioView(PermessoMixin, View):
    permission_required = ("protocollo.gestisci_posta", "protocollo.add_protocollo")
    http_method_names = ["post"]

    def post(self, request, pk):
        m = get_object_or_404(MessaggioRicevuto, pk=pk)
        form = ProtocollaMessaggioForm(request.POST)
        imposta_fascicoli(form, request.user)
        if not form.is_valid():
            messages.error(request, "Indicare l'oggetto.")
            return redirect(m)
        try:
            p = servizi.protocolla_messaggio(m, request.user, **form.cleaned_data)
        except OperazioneNonValida as e:
            _errore(request, e)
            return redirect(m)
        messages.success(request, f"Messaggio protocollato con il n. {p.segnatura}.")
        return redirect(p)


class ScartaMessaggioView(PermessoMixin, View):
    permission_required = "protocollo.gestisci_posta"
    http_method_names = ["post"]

    def post(self, request, pk):
        m = get_object_or_404(MessaggioRicevuto, pk=pk)
        try:
            servizi.scarta_messaggio(m, request.user, request.POST.get("motivo", ""))
            messages.success(request, "Messaggio scartato.")
        except OperazioneNonValida as e:
            _errore(request, e)
            return redirect(m)
        return redirect("protocollo:posta")


class AzionePostaView(PermessoMixin, View):
    """Azioni sui messaggi selezionati nell'elenco: scarto (con motivo) o ripristino."""

    permission_required = "protocollo.gestisci_posta"
    http_method_names = ["post"]

    def post(self, request):
        ids = [i for i in request.POST.getlist("messaggi") if i.isdigit()]
        azione = request.POST.get("azione")
        torna = request.POST.get("stato", MessaggioRicevuto.Stato.NUOVO)
        indietro = redirect(f"{reverse('protocollo:posta')}?stato={torna}")
        if azione == "ripulisci_filtrati":  # tutti quelli che rispondono ai filtri
            ids = [str(pk) for pk in scartati_filtrati(request.POST).values_list("pk", flat=True)]
            azione = "ripulisci"
        if not ids:
            messages.warning(request, "Nessun messaggio selezionato.")
            return indietro
        scelti = MessaggioRicevuto.objects.filter(pk__in=ids).order_by("pk")
        try:
            if azione == "scarta":
                motivo = request.POST.get("motivo", "")
                fatti, saltati = servizi.scarta_messaggi(scelti, request.user, motivo)
                testo = f"{fatti} messaggi scartati."
            elif azione == "ripristina":
                fatti, saltati = servizi.ripristina_messaggi(scelti, request.user)
                testo = f"{fatti} messaggi riportati tra quelli da esaminare."
            elif azione == "ripulisci":
                dal_server = request.POST.get("dal_server") == "on"
                fatti, saltati = servizi.ripulisci_messaggi(scelti, request.user, dal_server)
                testo = f"{fatti} messaggi scartati eliminati definitivamente."
                if dal_server:
                    pec = scelti.filter(casella__pec=True, ripulito_il__isnull=False).count()
                    testo += (" Sulla casella vanno nel cestino al prossimo scaricamento"
                              + (f" (non le {pec} PEC, che restano)." if pec else "."))  # fmt: skip
            else:
                return indietro
        except OperazioneNonValida as e:
            _errore(request, e)
            return indietro
        if saltati:
            testo += f" {saltati} saltati perché già gestiti da altri o non nello stato giusto."
        messages.success(request, testo)
        return indietro


class RipristinaMessaggioView(PermessoMixin, View):
    permission_required = "protocollo.gestisci_posta"
    http_method_names = ["post"]

    def post(self, request, pk):
        m = get_object_or_404(MessaggioRicevuto, pk=pk)
        try:
            servizi.ripristina_messaggio(m, request.user)
            messages.success(request, "Messaggio riportato tra quelli da esaminare.")
        except OperazioneNonValida as e:
            _errore(request, e)
        return redirect(m)


class ScaricaMessaggioView(PermessoMixin, View):
    """Il messaggio originale (.eml) o uno dei suoi allegati."""

    permission_required = "protocollo.view_messaggioricevuto"

    def get(self, request, pk, indice=None):
        m = get_object_or_404(MessaggioRicevuto.objects.visibili(), pk=pk)
        if indice is None:
            return _scarica(m.file_eml, "messaggio.eml", "message/rfc822")
        try:
            a = m.allegati[indice]
        except IndexError:
            raise Http404 from None
        f = default_storage.open(a["percorso"], "rb")
        tipo = servizi.tipo_file(a["nome"])
        risposta = FileResponse(f, as_attachment=True, filename=a["nome"], content_type=tipo)
        risposta["Content-Security-Policy"] = "default-src 'none'; sandbox"
        return risposta


# --- configurazione: caselle e titolario -----------------------------------------------------


class CaselleView(PermessoMixin, ListView):
    permission_required = "protocollo.view_casellaposta"
    model = CasellaPosta
    template_name = "protocollo/caselle.html"
    context_object_name = "caselle"


class _ConfigMixin:
    def form_valid(self, form):
        nuovo = form.instance.pk is None
        dettagli = {} if nuovo else campi_modificati(form)
        dettagli.get("campi", {}).pop("nuova_password", None)
        risposta = super().form_valid(form)
        if nuovo:
            registra(Azione.CREAZIONE, self.object)
        elif dettagli.get("campi") or form.cleaned_data.get("nuova_password"):
            registra(Azione.MODIFICA, self.object, **dettagli)
        messages.success(self.request, f"«{self.object}» salvato.")
        return risposta


class CasellaUsoView(PermessoMixin, View):
    """Abilita o no una casella al protocollo (configurata in Sistema → Servizi di posta)."""

    permission_required = "protocollo.change_casellaposta"
    http_method_names = ["post"]

    def post(self, request, pk):
        casella = get_object_or_404(CasellaPosta, pk=pk)
        casella.attiva = request.POST.get("attiva") == "on"
        casella.save(update_fields=["attiva"])
        registra(Azione.MODIFICA, casella, descrizione=f"Casella di posta {casella}",
                 usata_dal_protocollo=casella.attiva)  # fmt: skip
        stato = "usata dal protocollo" if casella.attiva else "non più usata dal protocollo"
        messages.success(request, f"Casella «{casella}» {stato}.")
        return redirect("protocollo:caselle")


class ClassificazioniView(PermessoMixin, ListView):
    permission_required = "protocollo.view_classificazione"
    model = Classificazione
    template_name = "protocollo/classificazioni.html"
    context_object_name = "voci"


class ClassificazioneNuovaView(PermessoMixin, _ConfigMixin, CreateView):
    permission_required = "protocollo.add_classificazione"
    form_class = ClassificazioneForm
    template_name = "protocollo/modulo_config.html"
    success_url = reverse_lazy("protocollo:classificazioni")
    extra_context = {
        "titolo": "Nuova voce del titolario",
        "indietro": reverse_lazy("protocollo:classificazioni"),
    }


class ClassificazioneModificaView(PermessoMixin, _ConfigMixin, UpdateView):
    permission_required = "protocollo.change_classificazione"
    model = Classificazione
    form_class = ClassificazioneForm
    template_name = "protocollo/modulo_config.html"
    success_url = reverse_lazy("protocollo:classificazioni")
    extra_context = {
        "titolo": "Voce del titolario",
        "indietro": reverse_lazy("protocollo:classificazioni"),
    }


class ModelliView(PermessoMixin, ListView):
    permission_required = "protocollo.view_modelloprotocollo"
    template_name = "protocollo/modelli.html"
    context_object_name = "modelli"

    def get_queryset(self):
        return ModelloProtocollo.objects.select_related("classificazione").prefetch_related("liste")


class ModelloNuovoView(PermessoMixin, _ConfigMixin, CreateView):
    permission_required = "protocollo.add_modelloprotocollo"
    form_class = ModelloProtocolloForm
    template_name = "protocollo/modulo_config.html"
    success_url = reverse_lazy("protocollo:modelli")
    extra_context = {
        "titolo": "Nuovo modello di registrazione",
        "indietro": reverse_lazy("protocollo:modelli"),
    }


class ModelloModificaView(PermessoMixin, _ConfigMixin, UpdateView):
    permission_required = "protocollo.change_modelloprotocollo"
    model = ModelloProtocollo
    form_class = ModelloProtocolloForm
    template_name = "protocollo/modulo_config.html"
    success_url = reverse_lazy("protocollo:modelli")
    extra_context = {
        "titolo": "Modello di registrazione",
        "indietro": reverse_lazy("protocollo:modelli"),
    }

    # --- manuale di gestione documentale ---------------------------------------------------------

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        if self.request.user.has_perm("protocollo.delete_modelloprotocollo"):
            ctx["url_elimina"] = reverse("protocollo:modello_elimina", args=[self.object.pk])
        return ctx


class ModelloEliminaView(EliminaModelloView):
    permission_required = "protocollo.delete_modelloprotocollo"
    model = ModelloProtocollo
    elenco = "protocollo:modelli"
    modifica = "protocollo:modello"


class ManualeGestioneView(PermessoMixin, UpdateView):
    """Dati organizzativi del manuale; il resto si compone dalla configurazione reale."""

    permission_required = "protocollo.view_manualegestione"
    form_class = ManualeGestioneForm
    template_name = "protocollo/manuale.html"

    def get_object(self, queryset=None):
        return ManualeGestione.corrente()

    def get_context_data(self, **kwargs):
        from . import manuale

        return super().get_context_data(
            versioni=manuale.versioni(), pubblicato=manuale.pubblicato(), **kwargs
        )

    def post(self, request, *args, **kwargs):
        if not request.user.has_perm("protocollo.gestisci_manuale"):
            from django.core.exceptions import PermissionDenied

            raise PermissionDenied
        return super().post(request, *args, **kwargs)

    def form_valid(self, form):
        dettagli = campi_modificati(form)
        risposta = super().form_valid(form)
        if dettagli.get("campi"):
            registra(Azione.MODIFICA, self.object, **dettagli)
        messages.success(self.request, "Dati del manuale salvati.")
        return risposta

    def get_success_url(self):
        return reverse("protocollo:manuale")


class ManualeGestionePdfView(PermessoMixin, View):
    """Bozza aggiornata alla configurazione di oggi (la versione adottata è nel protocollo)."""

    permission_required = "protocollo.view_protocollo"

    def get(self, request):
        from . import manuale

        risposta = HttpResponse(manuale.pdf(bozza=True), content_type="application/pdf")
        risposta["Content-Disposition"] = 'inline; filename="manuale_gestione_bozza.pdf"'
        return risposta


class ManualeGestioneAdottaView(PermessoMixin, View):
    permission_required = "protocollo.gestisci_manuale"
    http_method_names = ["post"]

    def post(self, request):
        from . import manuale

        try:
            m = manuale.adotta(request.user, pubblica=request.POST.get("pubblica") == "on")
        except OperazioneNonValida as e:
            _errore(request, e)
            return redirect("protocollo:manuale")
        messages.success(
            request,
            f"Manuale adottato (versione {m.versione}), protocollo n. {m.protocollo.segnatura}.",
        )
        return redirect("protocollo:manuale")


class VersioneManualeView(PermessoMixin, View):
    """PDF di una versione adottata: consultabile da tutti gli utenti."""

    permission_required = "protocollo.view_manualegestione"

    def get(self, request, versione):
        from .models import VersioneManuale

        v = get_object_or_404(VersioneManuale.objects.select_related("allegato"), versione=versione)
        return _scarica(v.allegato.file, v.allegato.nome, "application/pdf", in_linea=True)


class PubblicazioneManualeView(PermessoMixin, View):
    """Pubblica la versione in vigore fra i documenti pubblici, oppure la ritira."""

    permission_required = "protocollo.gestisci_manuale"
    http_method_names = ["post"]

    def post(self, request):
        from . import manuale

        if request.POST.get("azione") == "ritira":
            manuale.ritira(request.user)
            messages.success(request, "Manuale tolto dalla pagina dei documenti pubblici.")
            return redirect("protocollo:manuale")
        try:
            v = manuale.pubblica_in_vigore(request.user)
        except OperazioneNonValida as e:
            _errore(request, e)
        else:
            messages.success(request, f"Versione {v.versione} pubblicata fra i documenti pubblici.")
        return redirect("protocollo:manuale")


# --- segnatura di protocollo (AgID, Allegato 6) --------------------------------------------


class SegnaturaXmlView(PermessoMixin, _ProtocolloVisibileMixin, View):
    """Segnatura.xml firmata del protocollo, con tutti i suoi documenti."""

    permission_required = "protocollo.view_protocollo"

    def get(self, request, pk):
        p = self.protocollo(pk)
        try:
            dati = segnatura.genera(p)
        except segnatura.OperazioneNonValida as e:
            messages.error(request, str(e))
            return redirect(p)
        registra(Azione.CONSULTAZIONE, p, descrizione=f"Segnatura XML del protocollo {p.segnatura}")
        return _scarica_dati(dati, segnatura.nome_file(p), segnatura.TIPO)


class SegnaturaSpedizioneView(PermessoMixin, View):
    """La segnatura spedita con un messaggio, così come è partita."""

    permission_required = "protocollo.view_protocollo"

    def get(self, request, pk):
        s = get_object_or_404(
            Spedizione.objects.select_related("protocollo").exclude(segnatura=""),
            pk=pk, protocollo__in=Protocollo.objects.visibili_a(request.user),
        )  # fmt: skip
        nome = segnatura.nome_file(s.protocollo)
        return _scarica_dati(s.segnatura.encode(), nome, segnatura.TIPO)


class CopiaConTimbroView(PermessoMixin, View):
    """Copia PDF del documento con il timbro della segnatura (l'originale resta com'è)."""

    permission_required = "protocollo.view_protocollo"

    def get(self, request, pk):
        a = get_object_or_404(
            Allegato.objects.select_related("protocollo", "protocollo__classificazione"),
            pk=pk, protocollo__in=Protocollo.objects.visibili_a(request.user),
        )  # fmt: skip
        try:
            dati = segnatura.copia_con_timbro(a)
        except segnatura.OperazioneNonValida as e:
            messages.error(request, f"{a.nome}: {e}")
            return redirect(a.protocollo)
        descrizione = f"Copia con segnatura di «{a.nome}»"
        registra(Azione.CONSULTAZIONE, a.protocollo, descrizione=descrizione)
        base = a.nome[:-4] if a.nome.lower().endswith(".pdf") else a.nome
        nome = f"{base}_segnatura_{a.protocollo.segnatura}.pdf"
        in_linea = request.GET.get("vedi") == "1"
        return _scarica_dati(dati, nome, "application/pdf", in_linea=in_linea)


class SigilloView(PermessoMixin, FormView):
    """Codici della segnatura e sigillo con cui la si firma (carica, genera)."""

    permission_required = "core.gestisci_organizzazione"
    template_name = "protocollo/sigillo.html"
    form_class = SigilloForm
    success_url = reverse_lazy("protocollo:sigillo")

    def get_context_data(self, **kwargs):
        from apps.core.cifratura import cifratura_disponibile

        ctx = super().get_context_data(**kwargs)
        ctx.update(
            organizzazione=Organizzazione.corrente(),
            sigillo=segnatura.sigillo_attivo(crea=False),
            precedenti=SigilloSegnatura.objects.all()[:10],
            codice_registro=segnatura.CODICE_REGISTRO,
            cifratura=cifratura_disponibile(),
        )
        return ctx

    def post(self, request, *args, **kwargs):
        if request.POST.get("azione") == "genera":
            segnatura.genera_sigillo(request.user)
            messages.success(request, "Generato un nuovo certificato dell'installazione.")
            return redirect(self.success_url)
        if request.POST.get("azione") == "sigilla_pdf":
            org = Organizzazione.corrente()
            attivo = request.POST.get("attivo") == "1"
            if org.sigilla_pdf != attivo:
                org.sigilla_pdf = attivo
                org.save(update_fields=["sigilla_pdf"])
                registra(Azione.MODIFICA, org, utente=request.user,
                         descrizione="Sigillo sui PDF " + ("attivato" if attivo else "disattivato"),
                         campi={"sigilla_pdf": [not attivo, attivo]})  # fmt: skip
            messages.success(
                request, "Sigillo sui PDF " + ("attivo." if attivo else "disattivato.")
            )
            return redirect(self.success_url)
        return super().post(request, *args, **kwargs)

    def form_valid(self, form):
        d = form.cleaned_data
        try:
            s = segnatura.carica_sigillo(
                d["file"].read(), d["password"], qualificato=d["qualificato"],
                utente=self.request.user,
            )  # fmt: skip
        except segnatura.OperazioneNonValida as e:
            form.add_error("file", str(e))
            return self.form_invalid(form)
        messages.success(self.request, f"Sigillo caricato: {s.titolare}.")
        return super().form_valid(form)


def _scarica_dati(dati, nome, tipo, *, in_linea=False):
    risposta = FileResponse(io.BytesIO(dati), as_attachment=not in_linea, filename=nome,
                            content_type=tipo)  # fmt: skip
    risposta["Content-Security-Policy"] = "default-src 'none'; sandbox"
    risposta["X-Content-Type-Options"] = "nosniff"
    return risposta


# --- fascicoli -------------------------------------------------------------------------------


class _FascicoloMixin:
    """Recupera il fascicolo solo se visibile all'utente (i riservati richiedono il permesso)."""

    def fascicolo(self, pk):
        return get_object_or_404(
            Fascicolo.objects.visibili_a(self.request.user).select_related(
                "classificazione", "versamento__protocollo"
            ),
            pk=pk,
        )


class FascicoliView(PermessoMixin, FilterView):
    permission_required = "protocollo.view_fascicolo"
    filterset_class = FascicoloFilter
    paginate_by = 30
    template_name = "protocollo/fascicoli.html"

    def get_queryset(self):
        from django.db.models import Count, Max

        return (
            Fascicolo.objects.visibili_a(self.request.user)
            .select_related("classificazione", "responsabile")
            .annotate(
                n_documenti=Count("documenti", distinct=True),
                ultimo=Max("protocolli__registrato_il"),
            )
            .order_by("-anno", "classificazione__codice", "-numero")  # fmt: skip
        )

    def get_template_names(self):
        if self.request.htmx and not self.request.htmx.boosted:
            return ["protocollo/fascicoli.html#tabella"]
        return [self.template_name]

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        if not (self.request.htmx and not self.request.htmx.boosted):
            ctx["da_versare"] = len(deposito.da_versare(self.request.user))
        return ctx


class FascicoloView(PermessoMixin, _FascicoloMixin, DetailView):
    permission_required = "protocollo.view_fascicolo"
    template_name = "protocollo/fascicolo.html"
    context_object_name = "fascicolo"

    def get_object(self, queryset=None):
        f = self.fascicolo(self.kwargs["pk"])
        if f.riservato:
            registra(Azione.CONSULTAZIONE, f, descrizione=f"Fascicolo riservato {f.segnatura}")
        return f

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        f, utente = self.object, self.request.user
        ctx["documenti"] = fascicoli.documenti(f, utente)
        ctx["nascosti"] = fascicoli.nascosti(f, utente)
        ctx["scadenza_tenuta"] = deposito.scadenza_tenuta(f)
        if utente.has_perm("core.view_eventoaudit"):
            ctx["storia"] = EventoAudit.objects.filter(
                oggetto_tipo=ContentType.objects.get_for_model(Fascicolo), oggetto_id=str(f.pk)
            )[:30]
        return ctx


class FascicoloNuovoView(PermessoMixin, FormView):
    """Apertura di un fascicolo; con ?protocollo= vi inserisce subito quel documento."""

    permission_required = "protocollo.add_fascicolo"
    form_class = FascicoloForm
    template_name = "protocollo/modulo_config.html"
    extra_context = {"titolo": "Nuovo fascicolo", "indietro": reverse_lazy("protocollo:fascicoli")}

    def _protocollo(self):
        pk = self.request.GET.get("protocollo", "")
        if not pk.isdigit():
            return None
        return Protocollo.objects.visibili_a(self.request.user).filter(pk=pk).first()

    def get_initial(self):
        iniziali = {"responsabile": self.request.user}
        if p := self._protocollo():
            iniziali.update(oggetto=p.oggetto, classificazione=p.classificazione,
                            riservato=p.riservato)  # fmt: skip
        return iniziali

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        if p := self._protocollo():
            ctx["indietro"] = p.get_absolute_url()
        return ctx

    def form_valid(self, form):
        try:
            f = fascicoli.apri_fascicolo(
                form.cleaned_data, self.request.user, protocollo=self._protocollo()
            )
        except OperazioneNonValida as e:
            form.add_error(None, e)
            return self.form_invalid(form)
        messages.success(self.request, f"Aperto il fascicolo {f.segnatura}.")
        return redirect(f)


class FascicoloModificaView(PermessoMixin, _FascicoloMixin, UpdateView):
    permission_required = "protocollo.change_fascicolo"
    form_class = FascicoloForm
    template_name = "protocollo/modulo_config.html"

    def get_object(self, queryset=None):
        f = self.fascicolo(self.kwargs["pk"])
        if not f.aperto:
            raise Http404("Fascicolo chiuso.")
        return f

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx.update(titolo="Fascicolo", indietro=self.object.get_absolute_url())
        return ctx

    def form_valid(self, form):
        try:
            self.object = fascicoli.modifica_fascicolo(form, self.request.user)
        except OperazioneNonValida as e:
            form.add_error(None, e)
            return self.form_invalid(form)
        messages.success(self.request, "Fascicolo aggiornato.")
        return redirect(self.object)


class InserisciInFascicoloView(PermessoMixin, _ProtocolloVisibileMixin, View):
    """Dal protocollo: lo inserisce nel fascicolo scelto."""

    permission_required = "protocollo.change_fascicolo"
    http_method_names = ["post"]

    def post(self, request, pk):
        p = self.protocollo(pk)
        f = get_object_or_404(
            Fascicolo.objects.visibili_a(request.user), pk=request.POST.get("fascicolo") or 0
        )
        try:
            fascicoli.inserisci(f, p, request.user)
            messages.success(request, f"Inserito nel fascicolo {f.segnatura}.")
        except OperazioneNonValida as e:
            _errore(request, e)
        return redirect(p)


class _AzioneFascicoloView(PermessoMixin, _FascicoloMixin, View):
    http_method_names = ["post"]

    def post(self, request, pk, **kwargs):
        f = self.fascicolo(pk)
        try:
            self.esegui(request, f, **kwargs)
        except OperazioneNonValida as e:
            _errore(request, e)
        return redirect(self.ritorno(request, f))

    def ritorno(self, request, f):
        return f


class TogliDaFascicoloView(_AzioneFascicoloView):
    permission_required = "protocollo.change_fascicolo"

    def esegui(self, request, f, protocollo):
        p = get_object_or_404(Protocollo.objects.visibili_a(request.user), pk=protocollo)
        fascicoli.togli(f, p, request.user)
        messages.success(request, f"Protocollo {p.segnatura} tolto dal fascicolo.")


class ChiudiFascicoloView(_AzioneFascicoloView):
    permission_required = "protocollo.chiudi_fascicolo"

    def esegui(self, request, f):
        fascicoli.chiudi(f, request.user)
        messages.success(request, f"Fascicolo {f.segnatura} chiuso.")


class RiapriFascicoloView(_AzioneFascicoloView):
    permission_required = "protocollo.chiudi_fascicolo"

    def esegui(self, request, f):
        fascicoli.riapri(f, request.user, request.POST.get("motivo", ""))
        messages.success(request, f"Fascicolo {f.segnatura} riaperto.")


class RichiamaFascicoloView(_AzioneFascicoloView):
    permission_required = "protocollo.versa_deposito"

    def esegui(self, request, f):
        deposito.richiama(f, request.user, request.POST.get("motivo", ""))
        messages.success(request, f"Fascicolo {f.segnatura} richiamato nell'archivio corrente.")


# --- archivio di deposito --------------------------------------------------------------------


class DepositoView(PermessoMixin, TemplateView):
    """Fascicoli pronti per il deposito, prossime scadenze e versamenti fatti."""

    permission_required = "protocollo.view_fascicolo"
    template_name = "protocollo/deposito.html"

    def get_context_data(self, **kwargs):
        from .models import VersamentoDeposito

        ctx = super().get_context_data(**kwargs)
        utente = self.request.user
        ctx.update(
            da_versare=deposito.da_versare(utente),
            prossimi=[(f, s) for f, s in deposito.prossimi()
                      if Fascicolo.objects.visibili_a(utente).filter(pk=f.pk).exists()],
            versamenti=VersamentoDeposito.objects.select_related("protocollo", "versato_da")[:20],
            in_deposito=Fascicolo.objects.visibili_a(utente).in_deposito().count(),
            organizzazione=Organizzazione.corrente(),
            voci=Classificazione.objects.filter(anni_tenuta__isnull=False),
        )  # fmt: skip
        return ctx


class VersaView(PermessoMixin, View):
    permission_required = "protocollo.versa_deposito"
    http_method_names = ["post"]

    def post(self, request):
        scelti = Fascicolo.objects.visibili_a(request.user).filter(
            pk__in=[x for x in request.POST.getlist("fascicoli") if x.isdigit()]
        )
        try:
            v = deposito.versa(list(scelti), request.user)
        except OperazioneNonValida as e:
            _errore(request, e)
            return redirect("protocollo:deposito")
        messages.success(
            request,
            f"{v}: {v.fascicoli_versati} fascicoli nell'archivio di deposito; elenco di "
            f"versamento protocollato con il n. {v.protocollo.segnatura}.",
        )
        return redirect("protocollo:deposito")


class TenutaView(PermessoMixin, View):
    """Anni di tenuta generali (le voci del titolario possono indicarne altri)."""

    permission_required = "protocollo.versa_deposito"
    http_method_names = ["post"]

    def post(self, request):
        valore = request.POST.get("anni", "")
        if not valore.isdigit() or not 0 <= int(valore) <= 100:
            messages.error(request, "Indicare un numero di anni fra 0 e 100.")
            return redirect("protocollo:deposito")
        org = Organizzazione.corrente()
        prima, org.anni_tenuta_fascicoli = org.anni_tenuta_fascicoli, int(valore)
        if prima != org.anni_tenuta_fascicoli:
            org.save(update_fields=["anni_tenuta_fascicoli"])
            campi = {"anni_tenuta_fascicoli": [prima, org.anni_tenuta_fascicoli]}
            registra(Azione.MODIFICA, org, utente=request.user,
                     descrizione="Anni di tenuta dei fascicoli", campi=campi)  # fmt: skip
        messages.success(request, f"Anni di tenuta: {org.anni_tenuta_fascicoli}.")
        return redirect("protocollo:deposito")


class FascicoloIndiceView(PermessoMixin, _FascicoloMixin, View):
    permission_required = "protocollo.view_fascicolo"

    def get(self, request, pk):
        f = self.fascicolo(pk)
        pdf = fascicoli.pdf_indice(f, request.user)
        risposta = HttpResponse(pdf, content_type="application/pdf")
        risposta["Content-Disposition"] = f'inline; filename="{fascicoli.nome_base(f)}.pdf"'
        return risposta


class FascicoloZipView(PermessoMixin, _FascicoloMixin, View):
    permission_required = "protocollo.view_fascicolo"

    def get(self, request, pk):
        f = self.fascicolo(pk)
        risposta = FileResponse(
            fascicoli.archivio_zip(f, request.user),
            as_attachment=True,
            filename=f"{fascicoli.nome_base(f)}.zip",
            content_type="application/zip",
        )
        risposta["Content-Security-Policy"] = "default-src 'none'; sandbox"
        risposta["X-Content-Type-Options"] = "nosniff"
        return risposta
