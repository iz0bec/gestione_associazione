# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Viste delle comunicazioni: invii (preparazione, anteprima, conferma,
# *              registro), modelli, liste, anniversari e auguri automatici, invii collegati
# *              a riunioni, quote e domande di iscrizione.
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

import base64
from datetime import date

from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.db.models import Count, Prefetch, Q
from django.http import Http404, HttpResponse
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

from apps.anagrafica.models import Soggetto
from apps.core.audit import Azione, campi_modificati, registra
from apps.core.views import EliminaModelloView, PermessoMixin

from . import anniversari, carta, rubrica_condivisa, scambio_liste, servizi
from .forms import (
    AutomazioneForm,
    ImportaListaForm,
    InvioForm,
    ListaForm,
    ModelloForm,
    OnomasticoForm,
    PromemoriaRinnovoForm,
    RicorrenzaForm,
    RubricaCondivisaForm,
)
from .models import (
    Automazione,
    Destinatario,
    Invio,
    Lista,
    Modello,
    Onomastico,
    PromemoriaRinnovo,
    Ricorrenza,
)
from .servizi import OperazioneNonValida


def _errore(request, e):
    messages.error(request, " ".join(e.messages))


# --- invii -------------------------------------------------------------------------------------


# origini degli invii per il filtro dell'elenco: (etichetta, prefissi o valori di Invio.origine)
ORIGINI = {
    "mano": ("Scritte a mano", ("",)),
    "tessere": ("Campagna tessere", ("tessere_",)),
    "riunione": ("Convocazioni", ("riunione",)),
    "ricorrenza": ("Auguri e ricorrenze", ("ricorrenza",)),
    "rinnovo": ("Promemoria di rinnovo", ("rinnovo",)),
    "domanda": ("Domande di iscrizione", ("domanda",)),
    "tessera": ("Tessere ai soci", ("tessera",)),
    "credenziali": ("Credenziali di accesso", ("utenti-cariche", "consigli-")),
    "inoltro": ("Inoltri dal protocollo", ("protocollo_inoltro",)),
}
ORIGINE_INOLTRO = "protocollo_inoltro"  # = apps.protocollo.servizi.ORIGINE_INOLTRO


def _filtro_origine(chiave):
    _, valori = ORIGINI[chiave]
    if valori == ("",):
        return Q(origine="")
    filtro = Q()
    for v in valori:
        filtro |= Q(origine__startswith=v)
    return filtro


class InviiView(PermessoMixin, ListView):
    permission_required = "comunicazioni.view_invio"
    template_name = "comunicazioni/invii.html"
    context_object_name = "invii"
    paginate_by = 30

    def get_queryset(self):
        qs = (
            Invio.objects.annotate(
                n_inviati=Count("destinatari", filter=Q(destinatari__stato="inviato")),
                n_totale=Count("destinatari", filter=~Q(destinatari__stato="escluso")),
            )
            .select_related("creato_da")
            .prefetch_related(
                Prefetch(
                    "destinatari",
                    queryset=Destinatario.objects.select_related("soggetto", "soggetto__socio"),
                )
            )
            .order_by("-creato_il", "-pk")
        )
        if stato := self.request.GET.get("stato"):
            qs = qs.filter(stato=stato)
        else:  # le annullate hanno un elenco a parte
            qs = qs.exclude(stato=Invio.Stato.ANNULLATO)
        if (origine := self.request.GET.get("origine")) in ORIGINI:
            qs = qs.filter(_filtro_origine(origine))
        if q := self.request.GET.get("q", "").strip():
            qs = qs.filter(
                Q(oggetto__icontains=q) | Q(contesto__sezione__icontains=q)
                | Q(contesto__liste__icontains=q)
                | Q(destinatari__nome__icontains=q) | Q(destinatari__email__icontains=q)
            ).distinct()  # fmt: skip
        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["stati"] = [(v, e) for v, e in Invio.Stato.choices if v != Invio.Stato.ANNULLATO]
        ctx["n_annullate"] = Invio.objects.filter(stato=Invio.Stato.ANNULLATO).count()
        ctx["stato"] = self.request.GET.get("stato", "")
        ctx["origini"] = [(k, v[0]) for k, v in ORIGINI.items()]
        ctx["origine"] = self.request.GET.get("origine", "")
        ctx["q"] = self.request.GET.get("q", "")
        ctx["oggi"] = anniversari.eventi(giorni=0)
        return ctx


class InvioNuovoView(PermessoMixin, FormView):
    permission_required = "comunicazioni.add_invio"
    form_class = InvioForm
    template_name = "comunicazioni/invio_nuovo.html"

    def dispatch(self, request, *args, **kwargs):
        # ?inoltra=<id>: inoltro di un protocollo (solo se l'utente lo può vedere)
        self.inoltro = None
        if pk := request.GET.get("inoltra") or request.POST.get("inoltra"):
            from apps.protocollo.models import Protocollo

            if not request.user.has_perm("protocollo.view_protocollo"):
                raise PermissionDenied
            self.inoltro = get_object_or_404(
                Protocollo.objects.visibili_a(request.user), pk=pk if str(pk).isdigit() else 0
            )
            if self.inoltro.annullato:
                messages.error(request, "Il protocollo è annullato: non si inoltra.")
                return redirect(self.inoltro)
        return super().dispatch(request, *args, **kwargs)

    def get_form_kwargs(self):
        return {**super().get_form_kwargs(), "inoltro": self.inoltro}

    def get_initial(self):
        iniziali = {}
        if self.inoltro is not None:
            from apps.protocollo.servizi import testo_inoltro

            oggetto, corpo = testo_inoltro(self.inoltro)
            iniziali.update(oggetto=oggetto, corpo=corpo, finalita="istituzionale")
        if modello := Modello.objects.filter(pk=self.request.GET.get("modello") or 0).first():
            iniziali.update(modello=modello, oggetto=modello.oggetto, corpo=modello.corpo)
            if modello.uso in ("compleanno", "onomastico", "anzianita", "ricorrenza"):
                iniziali["finalita"] = "auguri"
        if soggetto := Soggetto.objects.filter(pk=self.request.GET.get("soggetto") or 0).first():
            iniziali["soggetti"] = [soggetto]
        if lista := Lista.objects.filter(pk=self.request.GET.get("lista") or 0).first():
            iniziali["liste"] = [lista]
        return iniziali

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        valore = ctx["form"]["soggetti"].value() or []
        ctx["scelti"] = Soggetto.objects.filter(pk__in=[getattr(v, "pk", v) for v in valore])
        ctx["modelli"] = Modello.objects.filter(attivo=True)
        ctx["segnaposto"] = servizi.SEGNAPOSTO
        ctx["inoltro"] = self.inoltro
        return ctx

    def form_valid(self, form):
        d = form.cleaned_data
        soggetti = list(d["soggetti"])
        for lista in d["liste"]:
            soggetti += list(servizi.soggetti_lista(lista))
        allegati = []
        if self.inoltro is not None:
            from apps.protocollo.servizi import contenuti_inoltro

            allegati += contenuti_inoltro(self.inoltro, d.get("documenti") or [])
        allegati += [(f.name, f.read()) for f in d["allegati"]]
        try:
            invio = servizi.crea_invio(
                self.request.user,
                oggetto=d["oggetto"],
                corpo=d["corpo"] or d.get("testo_breve") or d["oggetto"],
                email=form.per_email(),
                finalita=d["finalita"],
                soggetti=soggetti,
                indirizzi=form.indirizzi_validi,
                modello=d["modello"],
                allegati=allegati,
                protocolla=d["protocolla"],
                programmato_il=d["programmato_il"],
                servizio=form.servizio(),
                telegram=d.get("telegram", False),
                sms=d.get("sms", False),
                whatsapp=d.get("whatsapp", False),
                testo_breve=d.get("testo_breve", ""),
                # le liste scelte restano scritte sull'invio: negli elenchi si distinguono gli invii
                # con lo stesso oggetto
                contesto={"liste": ", ".join(lista.nome for lista in d["liste"])}
                if d["liste"]
                else None,
                origine=ORIGINE_INOLTRO if self.inoltro else "",
                origine_id=self.inoltro.pk if self.inoltro else None,
            )
        except OperazioneNonValida as e:
            form.add_error(None, e)
            return self.form_invalid(form)
        if self.inoltro is not None:
            from apps.protocollo.servizi import registra_inoltro

            if self.inoltro.riservato:  # resta riservato anche negli inoltri della casella
                Invio.objects.filter(pk=invio.pk).update(riservato=True)
            registra_inoltro(self.inoltro, invio, self.request.user)
        return redirect(invio)


# --- anteprima dell'email ----------------------------------------------------------------------

CSP_ANTEPRIMA = (
    "default-src 'none'; img-src 'self' data:; style-src 'unsafe-inline'; "
    "frame-ancestors 'self'; sandbox"
)


def _risposta_anteprima(html):
    """L'email in un riquadro della pagina: CSP propria (solo stili in linea), niente script."""
    risposta = HttpResponse(html)
    risposta["Content-Security-Policy"] = CSP_ANTEPRIMA
    risposta["X-Frame-Options"] = "SAMEORIGIN"
    return risposta


class AnteprimaInvioView(PermessoMixin, View):
    """Una comunicazione salvata come la vede un destinatario (?destinatario=<id>, altrimenti il
    primo raggiungibile)."""

    permission_required = "comunicazioni.view_invio"

    def get(self, request, pk):
        invio = get_object_or_404(Invio, pk=pk)
        destinatari = invio.destinatari.select_related("soggetto__socio")
        scelto = request.GET.get("destinatario", "")
        destinatario = (
            destinatari.filter(pk=scelto).first() if scelto.isdigit() else None
        ) or destinatari.filter(stato__in=["in_attesa", "inviato"]).first()
        return _risposta_anteprima(servizi.anteprima_html(invio, destinatario))


class AnteprimaModuloView(PermessoMixin, View):
    """Il testo che si sta scrivendo (nuova comunicazione o modifica della bozza, inviato con
    formtarget al riquadro dell'anteprima), per il primo destinatario scelto o una persona
    d'esempio. Non salva nulla."""

    permission_required = "comunicazioni.add_invio"
    http_method_names = ["post"]

    def post(self, request):
        p = request.POST
        invio = Invio(
            oggetto=p.get("oggetto", "").strip() or "(senza oggetto)",
            corpo=p.get("corpo", "") or p.get("testo_breve", "") or "",
            finalita=p.get("finalita") or "istituzionale",
        )
        destinatario = None
        if (pk := p.get("invio", "")).isdigit():  # modifica di una bozza: i suoi dati e destinatari
            salvato = get_object_or_404(Invio, pk=pk)
            invio.contesto, invio.finalita = salvato.contesto, salvato.finalita
            destinatario = (
                salvato.destinatari.select_related("soggetto__socio")
                .filter(stato__in=["in_attesa", "inviato"])
                .first()
            )
        else:
            destinatario = self._primo_destinatario(p)
        return _risposta_anteprima(servizi.anteprima_html(invio, destinatario))

    @staticmethod
    def _primo_destinatario(p):
        soggetto = None
        if ids := [v for v in p.getlist("soggetti") if v.isdigit()]:
            soggetto = Soggetto.objects.filter(pk=ids[0]).select_related("socio").first()
        liste = [v for v in p.getlist("liste") if v.isdigit()]
        if soggetto is None and liste and (lista := Lista.objects.filter(pk=liste[0]).first()):
            soggetto = next(iter(servizi.soggetti_lista(lista)), None)
        if soggetto is not None:
            return Destinatario(soggetto=soggetto, nome=soggetto.nome_completo,
                                email=soggetto.email or "")  # fmt: skip
        validi, _ = servizi.leggi_indirizzi(p.get("indirizzi", ""))
        if validi:
            nome, email = validi[0]
            return Destinatario(nome=nome, email=email)
        return None


class CercaSoggettiView(PermessoMixin, TemplateView):
    permission_required = "comunicazioni.add_invio"
    template_name = "comunicazioni/_cerca_soggetti.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        q = self.request.GET.get("cerca", "").strip()
        ctx["risultati"] = Soggetto.objects.attivi().ricerca(q)[:10] if len(q) >= 2 else []
        return ctx


class SceltaSoggettoView(PermessoMixin, TemplateView):
    permission_required = "comunicazioni.add_invio"
    template_name = "comunicazioni/_soggetto_scelto.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["s"] = get_object_or_404(Soggetto, pk=self.request.GET.get("id"))
        return ctx


class InvioView(PermessoMixin, DetailView):
    permission_required = "comunicazioni.view_invio"
    model = Invio
    template_name = "comunicazioni/invio.html"
    context_object_name = "invio"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        inv = self.object
        destinatari = inv.destinatari.select_related("soggetto__socio").prefetch_related("consegne")
        filtro = self.request.GET.get("stato")
        ctx["destinatari"] = destinatari.filter(stato=filtro) if filtro else destinatari
        ctx["conteggi"] = {
            s: inv.destinatari.filter(stato=s).count() for s in Destinatario.Stato.values
        }
        primo = destinatari.filter(stato__in=["in_attesa", "inviato"]).first()
        if primo:
            email = servizi.messaggio(inv, primo)
            ctx["anteprima"] = {"a": email.to[0], "oggetto": email.subject, "testo": email.body}
        ctx["filtro"] = filtro or ""
        ctx["su_carta"] = carta.righe(inv)
        if inv.origine == ORIGINE_INOLTRO:
            from apps.protocollo.models import Protocollo

            ctx["inoltrato"] = (
                Protocollo.objects.visibili_a(self.request.user).filter(pk=inv.origine_id).first()
            )
        ctx["incompleti"] = [r for r in ctx["su_carta"] if r["Avviso"]]
        ctx["senza_consenso"] = carta.senza_consenso(inv)
        return ctx


class InvioCartaView(PermessoMixin, View):
    """Destinatari senza email: elenco CSV, buste DL in Word, lettere in PDF."""

    permission_required = "comunicazioni.view_invio"
    TIPI = {
        "csv": "text/csv; charset=utf-8",
        "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "pdf": "application/pdf",
    }

    def get(self, request, pk, formato):
        invio = get_object_or_404(Invio, pk=pk)
        if formato not in ("csv", "stampa-unione", "buste", "lettere", "etichette"):
            raise Http404
        if not carta.destinatari_su_carta(invio):
            raise Http404("Nessun destinatario su carta per questa comunicazione.")
        if formato == "csv":
            dati, nome = carta.csv(invio, request.user)
        elif formato == "lettere":
            dati, nome = carta.lettere(invio, request.user)
        elif formato == "etichette":
            from apps.protocollo import buste

            foglio = buste.formato_etichette(request.GET.get("foglio"))
            inizio = buste.posizione_iniziale(request.GET.get("inizio"), foglio)
            dati, nome = carta.etichette(invio, request.user, foglio, inizio)
        else:
            dati, nome = carta.docx(invio, request.user, compilate=formato == "buste")
        tipo = self.TIPI[nome.rsplit(".", 1)[1]]
        risposta = HttpResponse(dati, content_type=tipo)
        risposta["Content-Disposition"] = f'attachment; filename="{nome}"'
        risposta["Content-Security-Policy"] = "default-src 'none'; sandbox"
        risposta["X-Content-Type-Options"] = "nosniff"
        return risposta


class _AzioneInvioView(PermessoMixin, View):
    http_method_names = ["post"]

    def post(self, request, pk):
        invio = get_object_or_404(Invio, pk=pk)
        try:
            self.esegui(request, invio)
        except OperazioneNonValida as e:
            _errore(request, e)
        return redirect(invio)


class ConfermaView(_AzioneInvioView):
    permission_required = "comunicazioni.conferma_invio"

    def esegui(self, request, invio):
        invio = servizi.conferma(invio, request.user)
        if invio.programmato_il:
            messages.success(request, "Invio confermato: partirà alla data programmata.")
            return
        # i primi messaggi partono subito, il resto con il pianificatore
        inviati, errori = servizi.elabora_coda(invio=invio)
        invio.refresh_from_db()
        testo = f"Inviati {inviati} messaggi."
        if invio.stato == Invio.Stato.IN_CODA:
            testo += " Gli altri partiranno a breve."
        messages.success(request, testo)
        if errori:
            messages.warning(request, f"{errori} messaggi non partiti: verranno ritentati.")


class AnnullaInvioView(_AzioneInvioView):
    permission_required = "comunicazioni.conferma_invio"

    def esegui(self, request, invio):
        servizi.annulla(invio, request.user)
        messages.success(request, "Invio annullato.")


class ModificaBozzaView(PermessoMixin, FormView):
    permission_required = "comunicazioni.add_invio"
    template_name = "comunicazioni/invio_modifica.html"

    def dispatch(self, request, *args, **kwargs):
        self.invio = get_object_or_404(Invio, pk=kwargs["pk"])
        if self.invio.stato != Invio.Stato.BOZZA:
            messages.warning(request, "Si modificano solo le bozze.")
            return redirect(self.invio)
        return super().dispatch(request, *args, **kwargs)

    def get_form_class(self):
        from .forms import ModificaBozzaForm

        return ModificaBozzaForm

    def get_form_kwargs(self):
        return {**super().get_form_kwargs(), "invio": self.invio}

    def get_initial(self):
        i = self.invio
        return {"oggetto": i.oggetto, "corpo": i.corpo, "testo_breve": i.testo_breve,
                "programmato_il": i.programmato_il, "protocolla": i.protocolla}  # fmt: skip

    def get_context_data(self, **kwargs):
        return super().get_context_data(invio=self.invio, **kwargs)

    def form_valid(self, form):
        d = form.cleaned_data
        try:
            servizi.modifica_bozza(
                self.invio, self.request.user, oggetto=d["oggetto"], corpo=d["corpo"],
                testo_breve=d.get("testo_breve", self.invio.testo_breve),
                programmato_il=d["programmato_il"], protocolla=d["protocolla"],
                togli=d["togli"], aggiungi=d["indirizzi"],
                allegati_togli=d.get("togli_allegati") or (),
                allegati_aggiungi=[(f.name, f.read()) for f in d["nuovi_allegati"]],
            )  # fmt: skip
        except OperazioneNonValida as e:
            form.add_error(None, " ".join(e.messages))
            return self.form_invalid(form)
        messages.success(
            self.request, "Bozza aggiornata: controlla l'anteprima prima di confermare."
        )
        return redirect(self.invio)


class AzioneMassivaView(PermessoMixin, View):
    """Conferma, annullamento o eliminazione di più invii selezionati nell'elenco."""

    permission_required = "comunicazioni.conferma_invio"
    http_method_names = ["post"]

    def post(self, request):
        azione = request.POST.get("azione", "")
        ritorno = request.POST.get("ritorno") or reverse("comunicazioni:invii")
        if not ritorno.startswith("/comunicazioni/"):
            ritorno = reverse("comunicazioni:invii")
        scelti = [int(x) for x in request.POST.getlist("invii") if x.isdigit()]
        if azione not in servizi.AZIONI_MASSIVE or not scelti:
            messages.warning(request, "Selezionare almeno una comunicazione e un'azione.")
            return redirect(ritorno)
        invii = list(Invio.objects.filter(pk__in=scelti).order_by("pk"))
        riusciti, rifiutati = servizi.azione_massiva(azione, invii, request.user)
        if azione == "conferma" and riusciti:
            inviati, errori = servizi.elabora_coda()  # i primi partono subito, gli altri dopo
            messages.success(request, f"Confermate {riusciti} comunicazioni: inviati {inviati} "
                             "messaggi, gli altri partiranno a breve.")  # fmt: skip
            if errori:
                messages.warning(request, f"{errori} messaggi non partiti: verranno ritentati.")
        elif riusciti:
            fatto = {"annulla": "annullate", "elimina": "eliminate"}[azione]
            messages.success(request, f"Comunicazioni {fatto}: {riusciti}.")
        for invio, motivo in rifiutati[:10]:
            messages.warning(request, f"«{invio.oggetto}»: {motivo}")
        if len(rifiutati) > 10:
            messages.warning(request, f"Altre {len(rifiutati) - 10} non elaborate.")
        return redirect(ritorno)


class RitentaView(_AzioneInvioView):
    permission_required = "comunicazioni.conferma_invio"

    def esegui(self, request, invio):
        n = invio.destinatari.filter(stato=Destinatario.Stato.ERRORE).update(
            stato=Destinatario.Stato.IN_ATTESA, tentativi=0
        )
        if not n:
            raise OperazioneNonValida("Nessun messaggio in errore.")
        Invio.objects.filter(pk=invio.pk).update(stato=Invio.Stato.IN_CODA, completato_il=None)
        inviati, errori = servizi.elabora_coda(invio=invio)
        messages.info(request, f"Ritentati {n}: inviati {inviati}, errori {errori}.")


# --- invii collegati ---------------------------------------------------------------------------


class _DaOrigineView(PermessoMixin, View):
    permission_required = "comunicazioni.add_invio"
    http_method_names = ["post"]

    def post(self, request, pk):
        oggetto = self.oggetto(pk)
        try:
            invio = self.crea(oggetto, request.user)
        except OperazioneNonValida as e:
            _errore(request, e)
            return redirect(self.ritorno(oggetto))
        messages.info(request, "Controllare l'anteprima e confermare l'invio.")
        return redirect(invio)

    def ritorno(self, oggetto):
        return oggetto


class DaRiunioneView(_DaOrigineView):
    permission_required = ("comunicazioni.add_invio", "organi.view_riunione")

    def oggetto(self, pk):
        from apps.organi.models import Riunione

        r = get_object_or_404(Riunione, pk=pk)
        if r.stato != Riunione.Stato.CONVOCATA:
            raise Http404
        return r

    def crea(self, r, utente):
        return servizi.da_riunione(r, utente)


class DaTesseraView(_DaOrigineView):
    permission_required = ("comunicazioni.add_invio", "soci.view_tessera")

    def oggetto(self, pk):
        from apps.soci import sezioni
        from apps.soci.models import Tessera

        t = get_object_or_404(Tessera.objects.select_related("socio__soggetto"), pk=pk)
        sezioni.controlla(self.request.user, t.socio.sezione_id)
        return t

    def crea(self, t, utente):
        return servizi.da_tessera(t, utente)

    def ritorno(self, t):
        return t.socio


class DaTesseraDigitaleView(DaTesseraView):
    def crea(self, t, utente):
        return servizi.da_tessera_digitale(t, utente, self.request.build_absolute_uri("/"))


class DaDomandaView(_DaOrigineView):
    permission_required = ("comunicazioni.add_invio", "soci.view_domandaiscrizione")

    def oggetto(self, pk):
        from apps.soci import sezioni
        from apps.soci.models import DomandaIscrizione

        d = get_object_or_404(DomandaIscrizione, pk=pk)
        sezioni.controlla(self.request.user, d.sezione_id)
        return d

    def crea(self, d, utente):
        return servizi.da_domanda(d, utente)


# --- modelli e liste -----------------------------------------------------------------------------


class _ConfigMixin:
    def form_valid(self, form):
        nuovo = form.instance.pk is None
        dettagli = {} if nuovo else campi_modificati(form)
        risposta = super().form_valid(form)
        registra(Azione.CREAZIONE if nuovo else Azione.MODIFICA, self.object, **dettagli)
        messages.success(self.request, f"«{self.object}» salvato.")
        return risposta


class ModelliView(PermessoMixin, ListView):
    permission_required = "comunicazioni.view_modello"
    model = Modello
    template_name = "comunicazioni/modelli.html"
    context_object_name = "modelli"


class ModelloNuovoView(PermessoMixin, _ConfigMixin, CreateView):
    permission_required = "comunicazioni.add_modello"
    form_class = ModelloForm
    template_name = "comunicazioni/modulo.html"
    success_url = reverse_lazy("comunicazioni:modelli")
    extra_context = {"titolo": "Nuovo modello", "indietro": reverse_lazy("comunicazioni:modelli")}

    def get_initial(self):
        return {"uso": self.request.GET.get("uso", "generico")}


class ModelloModificaView(PermessoMixin, _ConfigMixin, UpdateView):
    permission_required = "comunicazioni.change_modello"
    model = Modello
    form_class = ModelloForm
    template_name = "comunicazioni/modulo.html"
    success_url = reverse_lazy("comunicazioni:modelli")
    extra_context = {"titolo": "Modello", "indietro": reverse_lazy("comunicazioni:modelli")}

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        if self.request.user.has_perm("comunicazioni.delete_modello"):
            ctx["url_elimina"] = reverse("comunicazioni:modello_elimina", args=[self.object.pk])
        return ctx


class ModelloEliminaView(EliminaModelloView):
    permission_required = "comunicazioni.delete_modello"
    model = Modello
    elenco = "comunicazioni:modelli"
    modifica = "comunicazioni:modello"

    def impedimento(self, obj):
        return servizi.modello_in_uso(obj)


class ListeView(PermessoMixin, ListView):
    permission_required = "comunicazioni.view_lista"
    model = Lista
    template_name = "comunicazioni/liste.html"
    context_object_name = "liste"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        for lista in ctx["liste"]:
            lista.n_membri = servizi.soggetti_lista(lista).count()
        return ctx


class ListaView(PermessoMixin, DetailView):
    permission_required = "comunicazioni.view_lista"
    model = Lista
    template_name = "comunicazioni/lista.html"
    context_object_name = "lista"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["membri"] = servizi.soggetti_lista(self.object).order_by(
            "cognome", "denominazione", "nome"
        )
        if self.object.condivisa and not self.object.ricevuta:
            ctx["condivisione"] = {
                "schede": rubrica_condivisa.membri(self.object).count(),
                "soci_esclusi": rubrica_condivisa.soci_esclusi(self.object),
            }
        return ctx


class _ListaMixin(_ConfigMixin):
    form_class = ListaForm
    template_name = "comunicazioni/lista_modulo.html"

    def get_form_kwargs(self):
        return {**super().get_form_kwargs(), "utente": self.request.user}

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        valore = ctx["form"]["soggetti"].value() or []
        ctx["scelti"] = Soggetto.objects.filter(pk__in=[getattr(v, "pk", v) for v in valore])
        return ctx


class ListaNuovaView(PermessoMixin, _ListaMixin, CreateView):
    permission_required = "comunicazioni.add_lista"


class ListaModificaView(PermessoMixin, _ListaMixin, UpdateView):
    permission_required = "comunicazioni.change_lista"
    model = Lista

    def dispatch(self, request, *args, **kwargs):
        lista = get_object_or_404(Lista, pk=kwargs["pk"])
        if lista.ricevuta and request.user.is_authenticated and self.has_permission():
            messages.error(request, f"La lista è ricevuta da {lista.fonte_nome}: il contenuto lo "
                                    "decide chi la condivide.")  # fmt: skip
            return redirect(lista)
        return super().dispatch(request, *args, **kwargs)


class ListaEsportaView(PermessoMixin, View):
    """La lista in Excel, da modificare fuori linea e reimportare."""

    permission_required = "comunicazioni.view_lista"

    def get(self, request, pk):
        from django.utils.text import slugify

        lista = get_object_or_404(Lista, pk=pk)
        contenuto = scambio_liste.esporta(lista, request.user)
        nome = f"lista_{slugify(lista.nome) or lista.pk}_{date.today():%Y%m%d}.xlsx"
        risposta = HttpResponse(contenuto, content_type=(
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"))  # fmt: skip
        risposta["Content-Disposition"] = f'attachment; filename="{nome}"'
        risposta["Content-Security-Policy"] = "default-src 'none'; sandbox"
        return risposta


class ListaEtichetteView(PermessoMixin, View):
    """Etichette adesive (PDF) per i membri della lista con un indirizzo postale completo."""

    permission_required = "comunicazioni.view_lista"

    def get(self, request, pk):
        from django.utils.text import slugify

        from apps.protocollo import buste

        lista = get_object_or_404(Lista, pk=pk)
        foglio = buste.formato_etichette(request.GET.get("foglio"))
        inizio = buste.posizione_iniziale(request.GET.get("inizio"), foglio)
        righe = [
            buste.riga_busta(
                s.intestazione, s.qualifica, s.indirizzo, s.cap, s.comune, s.provincia
            )  # fmt: skip
            for s in servizi.soggetti_lista(lista).order_by("cognome", "denominazione", "nome")
        ]
        dati, n, scartate = buste.pdf_etichette(righe, foglio, inizio)
        registra(Azione.ESPORTAZIONE, lista, descrizione=f"Etichette della lista «{lista}»",
                 etichette=n, senza_indirizzo=scartate, formato=foglio)  # fmt: skip
        nome = f"etichette_{slugify(lista.nome) or lista.pk}.pdf"
        risposta = HttpResponse(dati, content_type="application/pdf")
        risposta["Content-Disposition"] = f'attachment; filename="{nome}"'
        risposta["Content-Security-Policy"] = "default-src 'none'; sandbox"
        return risposta


class TelegramInvitoView(PermessoMixin, TemplateView):
    """Link personale (e QR) per collegarsi al bot: da mandare o stampare per la persona."""

    permission_required = "anagrafica.change_soggetto"
    template_name = "comunicazioni/telegram_invito.html"

    def get_context_data(self, **kwargs):
        from apps.core.models import CanaleTelegram
        from apps.patrimonio.servizi import qr_svg

        from . import telegram

        ctx = super().get_context_data(**kwargs)
        soggetto = get_object_or_404(Soggetto, pk=self.kwargs["pk"])
        if not CanaleTelegram.corrente().pronto:
            raise Http404("Telegram non è attivo.")
        link = telegram.link_invito(soggetto)
        ctx.update(soggetto=soggetto, link=link, qr=qr_svg(link),
                   bot=CanaleTelegram.corrente().nome_bot)  # fmt: skip
        return ctx


class WhatsAppConsensoView(PermessoMixin, View):
    """Registra o ritira il consenso della persona a ricevere messaggi su WhatsApp."""

    permission_required = "anagrafica.change_soggetto"
    http_method_names = ["post"]

    def post(self, request, pk):
        from django.utils import timezone

        soggetto = get_object_or_404(Soggetto, pk=pk)
        consenso = request.POST.get("consenso") == "on"
        soggetto.whatsapp_consenso_il = timezone.now() if consenso else None
        soggetto.save(update_fields=["whatsapp_consenso_il"])
        registra(Azione.MODIFICA, soggetto, whatsapp_consenso=consenso)
        stato = "registrato" if consenso else "ritirato"
        messages.success(request, f"Consenso WhatsApp {stato} per {soggetto}.")
        return redirect(soggetto)


class TelegramScollegaView(PermessoMixin, View):
    permission_required = "anagrafica.change_soggetto"
    http_method_names = ["post"]

    def post(self, request, pk):
        from . import telegram

        soggetto = get_object_or_404(Soggetto, pk=pk)
        telegram.scollega(soggetto, request.user)
        messages.success(request, f"Telegram scollegato per {soggetto}.")
        return redirect(soggetto)


class ListaImportaView(PermessoMixin, FormView):
    """Caricamento del file Excel, anteprima (nulla viene salvato) e conferma."""

    permission_required = "comunicazioni.change_lista"
    form_class = ImportaListaForm
    template_name = "comunicazioni/lista_importa.html"
    CHIAVE = "importa_lista"

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["puo_creare_schede"] = self.request.user.has_perm("anagrafica.add_soggetto")
        return kwargs

    def _prepara(self, contenuto, crea_schede):
        piano = scambio_liste.prepara(
            scambio_liste.leggi(contenuto), crea_schede=crea_schede, utente=self.request.user
        )
        if piano.nuova and not self.request.user.has_perm("comunicazioni.add_lista"):
            raise scambio_liste.FileNonValido("Non si possono creare liste nuove.")
        return piano

    def form_valid(self, form):
        contenuto = form.cleaned_data["file"].read()
        crea = bool(form.cleaned_data.get("crea_schede"))
        try:
            piano = self._prepara(contenuto, crea)
        except scambio_liste.FileNonValido as e:
            form.add_error("file", e)
            return self.form_invalid(form)
        self.request.session[self.CHIAVE] = {
            "contenuto": base64.b64encode(contenuto).decode("ascii"),
            "nome": form.cleaned_data["file"].name,
            "crea_schede": crea,
        }
        return self.render_to_response(self.get_context_data(
            piano=piano, conteggi=piano.riepilogo(), nome_file=form.cleaned_data["file"].name
        ))  # fmt: skip

    def post(self, request, *args, **kwargs):
        if request.POST.get("azione") != "esegui":
            return super().post(request, *args, **kwargs)
        dati = request.session.pop(self.CHIAVE, None)
        if not dati:
            messages.error(request, "Anteprima scaduta: caricare di nuovo il file.")
            return redirect("comunicazioni:lista_importa")
        try:
            piano = self._prepara(base64.b64decode(dati["contenuto"]), dati["crea_schede"])
            lista, creati = scambio_liste.applica(piano, request.user)
        except ValidationError as e:
            _errore(request, e)
            return redirect("comunicazioni:lista_importa")
        testo = f"Lista «{lista}» importata."
        if creati:
            testo += f" {creati} schede nuove in anagrafica."
        messages.success(request, testo)
        return redirect(lista)


class RubricaCondivisaView(PermessoMixin, FormView):
    """Rubrica condivisa: le liste che condividiamo (file per le sezioni non collegate) e
    quelle ricevute, con l'importazione del file della federazione (anteprima e conferma)."""

    permission_required = "comunicazioni.view_lista"
    form_class = RubricaCondivisaForm
    template_name = "comunicazioni/rubrica_condivisa.html"
    CHIAVE = "rubrica_condivisa"

    def get_context_data(self, **kwargs):
        from apps.api.models import ClienteApi

        condivise = list(rubrica_condivisa.liste_condivise())
        for lista in condivise:
            lista.n_schede = rubrica_condivisa.membri(lista).count()
            lista.n_soci_esclusi = rubrica_condivisa.soci_esclusi(lista)
        sezioni = ClienteApi.objects.filter(ruolo=ClienteApi.Ruolo.SEZIONE).order_by("nome")
        return super().get_context_data(
            condivise=condivise,
            sezioni_collegate=[(c, "rubrica:lettura" in c.ambiti) for c in sezioni],
            ricevute=rubrica_condivisa.fonti_ricevute(),
            **kwargs,
        )

    def _puo_importare(self):
        u = self.request.user
        return u.has_perm("comunicazioni.change_lista") and u.has_perm("comunicazioni.add_lista") \
            and u.has_perm("anagrafica.add_soggetto")  # fmt: skip

    def form_valid(self, form):
        if not self._puo_importare():
            raise PermissionDenied
        contenuto = form.cleaned_data["file"].read()
        try:
            dati = rubrica_condivisa.leggi_file(contenuto)
            esito = rubrica_condivisa.anteprima(dati, self.request.user)
        except ValidationError as e:
            form.add_error("file", " ".join(e.messages))
            return self.form_invalid(form)
        self.request.session[self.CHIAVE] = base64.b64encode(contenuto).decode("ascii")
        return self.render_to_response(self.get_context_data(form=form, esito=esito,
                                                             fonte=dati["fonte"]))  # fmt: skip

    def post(self, request, *args, **kwargs):
        if request.POST.get("azione") != "esegui":
            return super().post(request, *args, **kwargs)
        if not self._puo_importare():
            raise PermissionDenied
        contenuto = request.session.pop(self.CHIAVE, None)
        if not contenuto:
            messages.error(request, "Anteprima scaduta: caricare di nuovo il file.")
            return redirect("comunicazioni:rubrica_condivisa")
        try:
            dati = rubrica_condivisa.leggi_file(base64.b64decode(contenuto))
            esito = rubrica_condivisa.ricevi(dati, utente=request.user)
        except ValidationError as e:
            _errore(request, e)
            return redirect("comunicazioni:rubrica_condivisa")
        messages.success(request, f"Rubrica condivisa da {esito.fonte_nome}: {esito.riepilogo()}.")
        return redirect("comunicazioni:rubrica_condivisa")


class ListaRicezioneView(PermessoMixin, View):
    """«Rendi locale» una lista ricevuta, o «Ricevi di nuovo» quella resa locale."""

    permission_required = "comunicazioni.change_lista"
    http_method_names = ["post"]

    def post(self, request, pk):
        lista = get_object_or_404(Lista, pk=pk)
        try:
            if request.POST.get("azione") == "ricevi":
                rubrica_condivisa.ricevi_di_nuovo(lista, request.user)
                messages.success(request, f"Al prossimo aggiornamento il contenuto tornerà quello "
                                          f"di {lista.fonte_nome}.")  # fmt: skip
            else:
                rubrica_condivisa.rendi_locale(lista, request.user)
                messages.success(request, f"Lista resa locale: ora si modifica qui e "
                                          f"{lista.fonte_nome} non la aggiorna più.")  # fmt: skip
        except ValidationError as e:
            _errore(request, e)
        return redirect(lista)


class RubricaCondivisaFileView(PermessoMixin, View):
    """Il file delle liste condivise, per le sezioni senza collegamento."""

    permission_required = "comunicazioni.change_lista"

    def get(self, request):
        contenuto = rubrica_condivisa.esporta(request.user)
        risposta = HttpResponse(contenuto, content_type="application/json")
        nome = f"rubrica_condivisa_{date.today():%Y%m%d}.json"
        risposta["Content-Disposition"] = f'attachment; filename="{nome}"'
        risposta["Content-Security-Policy"] = "default-src 'none'; sandbox"
        return risposta


# --- anniversari -------------------------------------------------------------------------------


class AnniversariView(PermessoMixin, TemplateView):
    permission_required = "comunicazioni.view_ricorrenza"
    template_name = "comunicazioni/anniversari.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        try:
            giorni = min(max(int(self.request.GET.get("giorni", 30)), 1), 366)
        except ValueError:
            giorni = 30
        tipi = [t for t in self.request.GET.getlist("tipo") if t in anniversari.TIPI] or None
        eventi = anniversari.eventi(giorni=giorni, tipi=tipi)
        per_giorno = {}
        for e in eventi:
            per_giorno.setdefault(e.data, []).append(e)
        ctx.update(
            giorni=giorni,
            per_giorno=sorted(per_giorno.items()),
            tipi=anniversari.TIPI,
            tipi_scelti=tipi or list(anniversari.TIPI),
            oggi=date.today(),
            modelli={m.uso: m for m in Modello.objects.filter(attivo=True).order_by("-pk")},
        )
        return ctx


class AuguriView(PermessoMixin, TemplateView):
    """Auguri automatici, ricorrenze e calendario degli onomastici."""

    permission_required = "comunicazioni.view_ricorrenza"
    template_name = "comunicazioni/auguri.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["automazioni"] = Automazione.objects.select_related("modello")
        ctx["ricorrenze"] = Ricorrenza.objects.select_related("lista", "modello")
        ctx["n_onomastici"] = Onomastico.objects.count()
        return ctx


class AutomazioneView(PermessoMixin, _ConfigMixin, UpdateView):
    permission_required = "comunicazioni.change_automazione"
    model = Automazione
    form_class = AutomazioneForm
    template_name = "comunicazioni/modulo.html"
    success_url = reverse_lazy("comunicazioni:auguri")
    extra_context = {
        "titolo": "Auguri automatici",
        "indietro": reverse_lazy("comunicazioni:auguri"),
    }


class RicorrenzaNuovaView(PermessoMixin, _ConfigMixin, CreateView):
    permission_required = "comunicazioni.add_ricorrenza"
    form_class = RicorrenzaForm
    template_name = "comunicazioni/modulo.html"
    success_url = reverse_lazy("comunicazioni:auguri")
    extra_context = {"titolo": "Nuova ricorrenza", "indietro": reverse_lazy("comunicazioni:auguri")}


class RicorrenzaModificaView(PermessoMixin, _ConfigMixin, UpdateView):
    permission_required = "comunicazioni.change_ricorrenza"
    model = Ricorrenza
    form_class = RicorrenzaForm
    template_name = "comunicazioni/modulo.html"
    success_url = reverse_lazy("comunicazioni:auguri")
    extra_context = {"titolo": "Ricorrenza", "indietro": reverse_lazy("comunicazioni:auguri")}


class OnomasticiView(PermessoMixin, ListView):
    permission_required = "comunicazioni.view_onomastico"
    model = Onomastico
    template_name = "comunicazioni/onomastici.html"
    context_object_name = "onomastici"

    def get_queryset(self):
        qs = super().get_queryset()
        if q := self.request.GET.get("q", "").strip():
            qs = qs.filter(nome__icontains=anniversari.normalizza_nome(q))
        return qs


class OnomasticoNuovoView(PermessoMixin, _ConfigMixin, CreateView):
    permission_required = "comunicazioni.add_onomastico"
    form_class = OnomasticoForm
    template_name = "comunicazioni/modulo.html"
    success_url = reverse_lazy("comunicazioni:onomastici")
    extra_context = {
        "titolo": "Nuovo onomastico",
        "indietro": reverse_lazy("comunicazioni:onomastici"),
    }


class OnomasticoModificaView(PermessoMixin, _ConfigMixin, UpdateView):
    permission_required = "comunicazioni.change_onomastico"
    model = Onomastico
    form_class = OnomasticoForm
    template_name = "comunicazioni/modulo.html"
    success_url = reverse_lazy("comunicazioni:onomastici")
    extra_context = {"titolo": "Onomastico", "indietro": reverse_lazy("comunicazioni:onomastici")}


class PromemoriaRinnovoView(PermessoMixin, UpdateView):
    """Impostazioni dei promemoria di rinnovo, soci da sollecitare e ultimi invii."""

    permission_required = "comunicazioni.view_promemoriarinnovo"
    form_class = PromemoriaRinnovoForm
    template_name = "comunicazioni/promemoria_rinnovo.html"
    success_url = reverse_lazy("comunicazioni:promemoria_rinnovo")

    def get_object(self, queryset=None):
        return PromemoriaRinnovo.corrente()

    def post(self, request, *args, **kwargs):
        if not request.user.has_perm("comunicazioni.change_promemoriarinnovo"):
            raise PermissionDenied
        return super().post(request, *args, **kwargs)

    def form_valid(self, form):
        dettagli = campi_modificati(form)
        risposta = super().form_valid(form)
        registra(Azione.MODIFICA, self.object, **dettagli)
        messages.success(self.request, "Promemoria di rinnovo salvati.")
        return risposta

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        anno = date.today().year
        soci = servizi.soci_da_sollecitare(anno)
        ctx.update(
            anno=anno,
            da_sollecitare=len(soci),
            senza_email=sum(1 for s, _c in soci if not s.soggetto.email),
            invii=Invio.objects.filter(origine="rinnovo").order_by("-creato_il")[:10],
        )
        return ctx


class PromemoriaPreparaView(PermessoMixin, View):
    """Prepara subito il promemoria in bozza, da controllare e confermare."""

    permission_required = ("comunicazioni.view_promemoriarinnovo", "comunicazioni.add_invio")

    def post(self, request):
        try:
            invio = servizi.promemoria_rinnovo(utente=request.user, subito=True)
        except OperazioneNonValida as e:
            messages.error(request, " ".join(e.messages))
            return redirect("comunicazioni:promemoria_rinnovo")
        messages.success(
            request, "Promemoria preparato in bozza: controllare e confermare l'invio."
        )
        return redirect("comunicazioni:invio", invio.pk)
