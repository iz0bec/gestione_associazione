# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Configurazione iniziale guidata (wizard): dati dell'ente, aspetto, sezioni,
# *              moduli facoltativi e servizi al pubblico, cariche principali e rappresentante
# *              legale, tesseramento (listino), tesoreria (esercizio e saldi), riepilogo. Ogni
# *              passo salva subito; si può ripetere in seguito per rivedere le impostazioni.
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

import re
from datetime import date
from decimal import Decimal

from django import forms
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db import transaction
from django.http import Http404
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views import View

from apps.anagrafica.forms import CampoData

from . import invio
from .audit import Azione, registra
from .forms import AspettoForm, EnteForm, StileMixin
from .models import Organizzazione
from .views import PermessoMixin

PASSI = [
    ("ente", "Dati dell'ente", "building"),
    ("aspetto", "Logo e colori", "palette"),
    ("sezioni", "Sezioni", "map-pin"),
    ("moduli", "Moduli", "puzzle"),
    ("organi", "Cariche e firme", "users-group"),
    ("tesseramento", "Tesseramento", "id-badge-2"),
    ("tesoreria", "Tesoreria", "cash"),
    ("riepilogo", "Riepilogo", "checklist"),
]
CHIAVI = [p[0] for p in PASSI]


def da_configurare(utente):
    """Vero se l'ente non è ancora configurato e l'utente può farlo."""
    return (
        utente.has_perm("core.gestisci_organizzazione")
        and not Organizzazione.corrente().configurata
    )


# --- moduli dei passi --------------------------------------------------------------------


class SezioniForm(StileMixin, forms.Form):
    struttura = forms.ChoiceField(
        label="Come è organizzata l'associazione?",
        choices=[
            ("singola", "Un'unica associazione (o una sola sezione)"),
            ("federazione", "Una federazione con più sezioni territoriali"),
        ],
        widget=forms.RadioSelect,
    )
    codice = forms.CharField(
        label="Codice della sezione", max_length=20, required=False,
        help_text="Come nel registro nazionale, se esiste (es. 085).",
    )  # fmt: skip
    nome = forms.CharField(label="Nome della sezione", max_length=150, required=False)
    elenco = forms.CharField(
        label="Sezioni della federazione",
        required=False,
        widget=forms.Textarea(
            attrs={"rows": 6, "placeholder": "085; Sezione di Avigliano; Avigliano; PZ"}
        ),
        help_text="Una per riga: codice; nome; comune; provincia (comune e provincia facoltativi). "
        "Le sezioni si possono aggiungere anche in seguito o con l'importazione dei soci.",
    )

    def clean(self):
        d = super().clean()
        if d.get("struttura") == "singola" and not (d.get("codice") and d.get("nome")):
            raise ValidationError("Indicare codice e nome della sezione.")
        if d.get("struttura") == "federazione":
            d["righe"] = []
            for n, riga in enumerate((d.get("elenco") or "").splitlines(), start=1):
                if not riga.strip():
                    continue
                parti = [p.strip() for p in riga.split(";")]
                if len(parti) < 2 or not parti[0] or not parti[1]:
                    raise ValidationError(
                        f"Riga {n}: servono almeno codice e nome separati da «;»."
                    )
                parti += ["", ""]
                # «Avigliano, PZ» scritto con la virgola: comune e provincia insieme
                if not parti[3] and (m := re.fullmatch(r"(.+?),\s*([A-Za-z]{2})", parti[2])):
                    parti[2], parti[3] = m.group(1).strip(), m.group(2)
                provincia = parti[3].upper()[:2]
                d["righe"].append((parti[0][:20], parti[1][:150], parti[2][:100], provincia))
            if not d["righe"]:
                raise ValidationError("Indicare almeno una sezione.")
            from apps.soci.importazione import comune_normale

            comuni = [comune_normale(r[2]) for r in d["righe"] if r[2]]
            doppi = sorted({c for c in comuni if comuni.count(c) > 1})
            if doppi:
                raise ValidationError(
                    f"Ogni comune può avere una sola sezione: ripetuto {', '.join(doppi)}."
                )
        return d


SERVIZI_PUBBLICI = ["iscrizioni_online", "area_soci", "pagina_pubblica"]


class ModuliForm(StileMixin, forms.Form):
    """Moduli facoltativi da usare e servizi al pubblico (si cambiano anche in seguito)."""

    def __init__(self, *args, **kwargs):
        from . import moduli

        super().__init__(*args, **kwargs)
        org = Organizzazione.corrente()
        for etichetta, nome, descrizione, acceso in moduli.elenco():
            self.fields[f"mod_{etichetta}"] = forms.BooleanField(
                label=nome, help_text=descrizione, required=False, initial=acceso
            )
        for campo in SERVIZI_PUBBLICI:
            modello = Organizzazione._meta.get_field(campo)
            self.fields[campo] = forms.BooleanField(
                label=str(modello.verbose_name).capitalize(), help_text=modello.help_text,
                required=False, initial=getattr(org, campo),
            )  # fmt: skip

    def campi_moduli(self):
        return [self[n] for n in self.fields if n.startswith("mod_")]

    def campi_pubblici(self):
        return [self[n] for n in SERVIZI_PUBBLICI]


def _salva_moduli(form, utente):
    from . import moduli

    org = Organizzazione.corrente()
    prima = {"spenti": sorted(org.moduli_spenti or []),
             **{c: getattr(org, c) for c in SERVIZI_PUBBLICI}}  # fmt: skip
    org.moduli_spenti = [e for e in moduli.ETICHETTE if not form.cleaned_data[f"mod_{e}"]]
    for campo in SERVIZI_PUBBLICI:
        setattr(org, campo, form.cleaned_data[campo])
    dopo = {"spenti": sorted(org.moduli_spenti),
            **{c: getattr(org, c) for c in SERVIZI_PUBBLICI}}  # fmt: skip
    if prima != dopo:
        org.save(update_fields=["moduli_spenti", *SERVIZI_PUBBLICI, "modificato_il"])
        registra(Azione.MODIFICA, org, utente=utente, descrizione="Moduli e servizi al pubblico",
                 prima=prima, dopo=dopo)  # fmt: skip


RUOLI_PRINCIPALI = [
    ("presidente", "Presidente"),
    ("vicepresidente", "Vicepresidente"),
    ("segretario", "Segretario"),
    ("tesoriere", "Tesoriere"),
]


def _consiglio():
    """L'organo di amministrazione dell'associazione (lo crea se manca)."""
    from apps.organi.models import Organo

    organo = (
        Organo.objects.filter(sezione__isnull=True, tipo=Organo.Tipo.CONSIGLIO)
        .order_by("pk")
        .first()
    )
    return organo or Organo.objects.create(
        nome="Consiglio direttivo", sigla="CD", tipo=Organo.Tipo.CONSIGLIO
    )


class OrganiForm(StileMixin, forms.Form):
    """Chi firma i documenti: cariche principali del consiglio e rappresentante legale."""

    rappresentante = forms.ChoiceField(
        label="Chi rappresenta legalmente l'ente?",
        choices=[
            ("presidente", "Il presidente in carica, come prevede lo statuto (il caso più comune)"),
            ("altra", "Una persona diversa (es. un commissario)"),
            (
                "nazionale",
                "L'ente è un'articolazione territoriale (federazione, sezione…) di "
                "un'associazione nazionale: il rappresentante legale è solo quello nazionale",
            ),
        ],
        widget=forms.RadioSelect,
        initial="presidente",
    )
    naz_denominazione = forms.CharField(
        label="Associazione nazionale", max_length=200, required=False,
        help_text="Titolare del trattamento dei dati.",
    )  # fmt: skip
    naz_cf = forms.CharField(label="Codice fiscale", max_length=16, required=False)
    naz_sede = forms.CharField(label="Sede legale", max_length=200, required=False)
    qualifica_presidente = forms.CharField(
        label="Qualifica del presidente dell'ente nei documenti", max_length=100, required=False,
        help_text="Es. «Il Presidente della Federazione». Vuoto: «Il Presidente».",
    )  # fmt: skip
    rl_cognome = forms.CharField(label="Cognome", max_length=100, required=False)
    rl_nome = forms.CharField(label="Nome", max_length=100, required=False)
    rl_qualifica = forms.CharField(
        label="Qualifica sopra la firma", max_length=100, required=False,
        initial="Il Legale rappresentante", help_text="Es. «Il Presidente nazionale».",
    )  # fmt: skip
    rl_dal = forms.DateField(label="Dal", required=False, widget=CampoData)
    rl_tutta = forms.BooleanField(
        label="Vale anche per tutte le sezioni",
        required=False,
        help_text="Le sezioni senza un proprio rappresentante legale firmano gli atti privacy con "
        "questo nome; gli altri documenti restano firmati dai presidenti di sezione.",
    )

    def __init__(self, *args, **kwargs):
        from apps.organi import firme

        super().__init__(*args, **kwargs)
        self.in_carica = {}
        for ruolo, nome in RUOLI_PRINCIPALI:
            persona = firme.in_carica_al(ruolo)
            self.in_carica[ruolo] = persona
            aiuto = f"In carica: {persona.nome_completo}." if persona else "Carica non indicata."
            self.fields[f"{ruolo}_cognome"] = forms.CharField(
                label=f"{nome}: cognome", max_length=100, required=False,
                initial=persona.cognome if persona else "", help_text=aiuto,
            )  # fmt: skip
            self.fields[f"{ruolo}_nome"] = forms.CharField(
                label="Nome", max_length=100, required=False,
                initial=persona.nome if persona else "",
            )  # fmt: skip
            self.fields[f"{ruolo}_dal"] = forms.DateField(
                label="In carica dal", required=False,
                widget=CampoData,
            )  # fmt: skip
        org = Organizzazione.corrente()
        nomina = firme.rappresentante_legale_al()
        if not self.is_bound:
            self.initial.update(
                qualifica_presidente=org.qualifica_presidente, naz_denominazione=org.ente_nazionale,
                naz_cf=org.ente_nazionale_cf, naz_sede=org.ente_nazionale_sede,
            )  # fmt: skip
            if org.articolazione:
                self.initial["rappresentante"] = "nazionale"
        if nomina and not self.is_bound:
            self.initial.update(
                rl_cognome=nomina.soggetto.cognome, rl_nome=nomina.soggetto.nome,
                rl_qualifica=nomina.qualifica, rl_tutta=nomina.tutta_la_struttura,
            )  # fmt: skip
            self.initial.setdefault("rappresentante", "altra")
            if self.initial["rappresentante"] == "presidente":
                self.initial["rappresentante"] = "altra"
        from apps.soci.sezioni import multisezione

        if not multisezione():
            del self.fields["rl_tutta"]

    def righe_cariche(self):
        return [
            (nome, self[f"{r}_cognome"], self[f"{r}_nome"], self[f"{r}_dal"])
            for r, nome in RUOLI_PRINCIPALI
        ]

    def clean(self):
        d = super().clean()
        for ruolo, nome in RUOLI_PRINCIPALI:
            if bool(d.get(f"{ruolo}_cognome")) != bool(d.get(f"{ruolo}_nome")):
                self.add_error(f"{ruolo}_cognome", f"{nome}: indicare cognome e nome.")
        if d.get("rappresentante") in ("altra", "nazionale") and not (
            d.get("rl_cognome") and d.get("rl_nome")
        ):
            self.add_error("rl_cognome", "Indicare cognome e nome del rappresentante legale.")
        if d.get("rappresentante") == "nazionale" and not d.get("naz_denominazione"):
            self.add_error("naz_denominazione", "Indicare l'associazione nazionale.")
        return d


def _persona(cognome, nome):
    from apps.anagrafica.models import Soggetto

    trovata = Soggetto.objects.filter(
        tipo=Soggetto.Tipo.PERSONA, cognome__iexact=cognome.strip(), nome__iexact=nome.strip()
    ).first()
    return trovata or Soggetto.objects.create(cognome=cognome.strip(), nome=nome.strip())


def _salva_organi(form, utente):
    from apps.organi import servizi as organi
    from apps.organi.firme import rappresentante_legale_al
    from apps.organi.models import Carica

    d = form.cleaned_data
    oggi = date.today()
    with transaction.atomic():
        organo = _consiglio()
        for ruolo, _nome in RUOLI_PRINCIPALI:
            cognome, nome = d.get(f"{ruolo}_cognome", ""), d.get(f"{ruolo}_nome", "")
            if not cognome:
                continue
            attuale = form.in_carica[ruolo]
            if (
                attuale
                and attuale.cognome.lower() == cognome.strip().lower()
                and (attuale.nome.lower() == nome.strip().lower())
            ):
                continue
            dal = d.get(f"{ruolo}_dal") or oggi
            precedenti = Carica.objects.filter(organo=organo, ruolo=ruolo, al__isnull=True)
            for carica in precedenti:
                if carica.dal < dal:
                    organi.termina_carica(carica, dal, utente, motivo="nuova nomina")
            try:
                organi.nomina(organo, _persona(cognome, nome), ruolo, dal, utente,
                              atto="configurazione guidata")  # fmt: skip
            except organi.OperazioneNonValida as e:
                raise ValidationError(e.messages) from e
        org = Organizzazione.corrente()
        org.qualifica_presidente = d.get("qualifica_presidente") or ""
        org.articolazione = d["rappresentante"] == "nazionale"
        if org.articolazione:
            org.ente_nazionale = d.get("naz_denominazione") or ""
            org.ente_nazionale_cf = (d.get("naz_cf") or "").strip().upper()
            org.ente_nazionale_sede = d.get("naz_sede") or ""
        org.save(
            update_fields=["qualifica_presidente", "articolazione", "ente_nazionale",
                           "ente_nazionale_cf", "ente_nazionale_sede", "modificato_il"]
        )  # fmt: skip
        if d["rappresentante"] in ("altra", "nazionale"):
            nazionale = d["rappresentante"] == "nazionale"
            persona = _persona(d["rl_cognome"], d["rl_nome"])
            attuale = rappresentante_legale_al()
            if attuale is None or attuale.soggetto_id != persona.pk:
                try:
                    organi.nomina_rappresentante(
                        persona, d.get("rl_dal") or oggi, utente,
                        tutta_la_struttura=nazionale or d.get("rl_tutta", False),
                        qualifica=d.get("rl_qualifica") or "", atto="configurazione guidata",
                    )  # fmt: skip
                except organi.OperazioneNonValida as e:
                    raise ValidationError(e.messages) from e
        else:
            attuale = rappresentante_legale_al()
            if attuale is not None:  # torna il presidente: la nomina cessa da oggi
                organi.modifica_rappresentante(
                    attuale, utente, qualifica=attuale.qualifica, dal=attuale.dal,
                    al=max(oggi, attuale.dal), tutta_la_struttura=attuale.tutta_la_struttura,
                    atto=attuale.nomina, note=attuale.note,
                )  # fmt: skip


class TesseramentoForm(StileMixin, forms.Form):
    anno = forms.TypedChoiceField(label="Anno del tesseramento", coerce=int, choices=())
    tessere_proprie = forms.BooleanField(
        label="L'associazione rilascia tessere proprie",
        required=False,
        help_text=Organizzazione._meta.get_field("tessere_proprie").help_text,
    )

    def __init__(self, *args, **kwargs):
        from apps.soci.forms import ListinoForm

        super().__init__(*args, **kwargs)
        oggi = date.today().year
        self.fields["anno"].choices = [(a, str(a)) for a in (oggi, oggi + 1)]
        anno = int(self.data.get("anno") or self.initial.get("anno") or oggi)
        from apps.soci.servizi import listino

        self.listino_form = ListinoForm(*args, listino=listino(anno), **kwargs)
        self.fields.update(self.listino_form.fields)
        self.tipologie = self.listino_form.tipologie

    def campi_quota(self):
        return [self[f"quota_{t.pk}"] for t in self.tipologie]

    def quote(self):
        return {t: self.cleaned_data[f"quota_{t.pk}"] for t in self.tipologie}


class TesoreriaForm(StileMixin, forms.Form):
    anno = forms.TypedChoiceField(label="Primo esercizio da gestire", coerce=int, choices=())
    mandati_pagamento = forms.BooleanField(
        label="Pagamenti autorizzati con mandato a doppia firma", required=False,
        help_text="Se lo statuto o il regolamento lo chiede: ogni pagamento si autorizza con un "
        "mandato firmato da due persone (di norma presidente e tesoriere) prima di pagarlo.",
    )  # fmt: skip

    def __init__(self, *args, **kwargs):
        from apps.tesoreria.models import Conto

        super().__init__(*args, **kwargs)
        oggi = date.today().year
        self.fields["anno"].choices = [(a, str(a)) for a in (oggi - 1, oggi, oggi + 1)]
        self.fields["anno"].initial = oggi
        self.fields["mandati_pagamento"].initial = Organizzazione.corrente().mandati_pagamento
        self.conti = list(Conto.objects.filter(attivo=True))
        for c in self.conti:
            self.fields[f"iban_{c.pk}"] = forms.CharField(
                label=f"IBAN di «{c.nome}»", max_length=34, required=False, initial=c.iban
            )
            self.fields[f"saldo_{c.pk}"] = forms.DecimalField(
                label=f"Saldo di «{c.nome}» all'inizio dell'esercizio (€)",
                max_digits=12, decimal_places=2, initial=Decimal("0"),
            )  # fmt: skip
            if c.e_cassa:
                del self.fields[f"iban_{c.pk}"]

    def righe_conti(self):
        return [(c, self[f"saldo_{c.pk}"], self[f"iban_{c.pk}"] if not c.e_cassa else None)
                for c in self.conti]  # fmt: skip


# --- salvataggio dei passi ---------------------------------------------------------------


@transaction.atomic
def _salva_sezioni(d, utente):
    from apps.soci.models import Sezione

    if d["struttura"] == "singola":
        s = Sezione.predefinita()
        s.codice, s.nome = d["codice"], d["nome"]
        org = Organizzazione.corrente()
        s.comune, s.provincia = s.comune or org.comune, s.provincia or org.provincia
        s.save()
        registra(Azione.MODIFICA, s, utente=utente, configurazione="sezione unica")
        return
    predefinita = Sezione.predefinita()
    for i, (codice, nome, comune, provincia) in enumerate(d["righe"]):
        s = Sezione.objects.filter(codice=codice).first()
        if s is None and i == 0 and not predefinita.soci.exists():
            s = predefinita  # la sezione creata in automatico diventa la prima dell'elenco
        if s is None:
            s = Sezione(codice=codice)
        s.codice, s.nome, s.ordine = codice, nome, i
        s.comune, s.provincia = comune or s.comune, provincia or s.provincia
        s.save()
    registra(Azione.MODIFICA, utente=utente, descrizione="Sezioni della federazione",
             sezioni=len(d["righe"]))  # fmt: skip


def _salva_tesoreria(form, utente):
    from apps.tesoreria import servizi as tesoreria
    from apps.tesoreria.models import Esercizio

    anno = form.cleaned_data["anno"]
    with transaction.atomic():
        esercizio = Esercizio.objects.filter(anno=anno).first() or tesoreria.apri_esercizio(
            anno, utente
        )
        for c in form.conti:
            iban = form.cleaned_data.get(f"iban_{c.pk}", c.iban).replace(" ", "").upper()
            if iban != c.iban:
                c.iban = iban
                c.save(update_fields=["iban"])
        if tesoreria.saldi_iniziali_modificabili(esercizio):
            tesoreria.imposta_saldi_iniziali(
                esercizio, {c: form.cleaned_data[f"saldo_{c.pk}"] for c in form.conti}, utente
            )
        org = Organizzazione.corrente()
        if org.mandati_pagamento != form.cleaned_data["mandati_pagamento"]:
            org.mandati_pagamento = form.cleaned_data["mandati_pagamento"]
            org.save(update_fields=["mandati_pagamento"])
            registra(Azione.MODIFICA, org, utente=utente,
                     mandati_pagamento=org.mandati_pagamento)  # fmt: skip
    return esercizio


# --- vista -------------------------------------------------------------------------------


class ConfigurazioneView(PermessoMixin, View):
    permission_required = "core.gestisci_organizzazione"

    def dispatch(self, request, *args, passo="ente", **kwargs):
        if passo not in CHIAVI:
            raise Http404
        self.passo = passo
        return super().dispatch(request, *args, **kwargs)

    def _successivo(self):
        return reverse("configurazione", args=[CHIAVI[CHIAVI.index(self.passo) + 1]])

    def _form(self, data=None, files=None):
        org = Organizzazione.corrente()
        if self.passo == "ente":
            return EnteForm(data, instance=org)
        if self.passo == "aspetto":
            return AspettoForm(data, files, instance=org)
        if self.passo == "sezioni":
            from apps.soci.models import Sezione

            sezioni = list(Sezione.objects.all())
            iniziale = {
                "struttura": "federazione" if len(sezioni) > 1 else "singola",
                "codice": sezioni[0].codice if sezioni else "",
                "nome": sezioni[0].nome if sezioni else org.nome_breve,
                "elenco": "\n".join(
                    "; ".join(x for x in (s.codice, s.nome, s.comune, s.provincia) if x)
                    for s in sezioni
                ),
            }
            if len(sezioni) == 1 and sezioni[0].nome == "Sezione principale":
                iniziale["nome"] = org.nome_breve
            return SezioniForm(data, initial=iniziale)
        if self.passo == "tesseramento":
            return TesseramentoForm(data, initial={
                "anno": date.today().year,
                "tessere_proprie": Organizzazione.corrente().tessere_proprie,
            })  # fmt: skip
        if self.passo == "tesoreria":
            return TesoreriaForm(data)
        if self.passo == "moduli":
            return ModuliForm(data)
        if self.passo == "organi":
            return OrganiForm(data)
        return None

    def _contesto(self, form):
        indice = CHIAVI.index(self.passo)
        ctx = {
            "passi": PASSI, "passo": self.passo, "indice": indice, "form": form,
            "titolo_passo": PASSI[indice][1],
            "precedente": reverse("configurazione", args=[CHIAVI[indice - 1]]) if indice else None,
        }  # fmt: skip
        if self.passo == "riepilogo":
            ctx.update(_riepilogo())
        return ctx

    def get(self, request):
        return render(request, "core/configurazione.html", self._contesto(self._form()))

    def post(self, request):
        if self.passo == "riepilogo":
            org = Organizzazione.corrente()
            org.configurata = True
            org.save(update_fields=["configurata", "modificato_il"])
            registra(Azione.MODIFICA, org, descrizione="Configurazione iniziale completata")
            messages.success(request, "Configurazione completata. Buon lavoro!")
            return redirect("core:cruscotto")
        if request.POST.get("salta"):
            return redirect(self._successivo())
        form = self._form(request.POST, request.FILES)
        if not form.is_valid():
            return render(request, "core/configurazione.html", self._contesto(form))
        try:
            self._salva(form, request.user)
        except ValidationError as e:
            form.add_error(None, e)
            return render(request, "core/configurazione.html", self._contesto(form))
        return redirect(self._successivo())

    def _salva(self, form, utente):
        if self.passo == "ente":
            from .audit import campi_modificati

            dettagli = campi_modificati(form)
            form.save()
            if dettagli.get("campi"):
                registra(Azione.MODIFICA, form.instance, utente=utente, **dettagli)
        elif self.passo == "aspetto":
            from .aspetto import salva_aspetto

            salva_aspetto(form, utente, logo=form.cleaned_data.get("nuovo_logo"),
                          togli_logo=form.cleaned_data.get("togli_logo"))  # fmt: skip
        elif self.passo == "sezioni":
            _salva_sezioni(form.cleaned_data, utente)
        elif self.passo == "tesseramento":
            from apps.soci.servizi import salva_listino

            d = form.cleaned_data
            org = Organizzazione.corrente()
            if org.tessere_proprie != d["tessere_proprie"]:
                org.tessere_proprie = d["tessere_proprie"]
                org.save(update_fields=["tessere_proprie", "modificato_il"])
            salva_listino(
                d["anno"], utente, costo_acquisto=d["costo_acquisto"], quote=form.quote(),
                note=d["note"],
            )  # fmt: skip
        elif self.passo == "tesoreria":
            _salva_tesoreria(form, utente)
        elif self.passo == "moduli":
            _salva_moduli(form, utente)
        elif self.passo == "organi":
            _salva_organi(form, utente)


def _riepilogo():
    from django.conf import settings

    from apps.organi import firme
    from apps.soci.models import ListinoTessere, Sezione
    from apps.tesoreria.models import Esercizio

    from . import moduli

    org = Organizzazione.corrente()
    listino = ListinoTessere.objects.prefetch_related("quote__tipologia").first()
    esercizio = Esercizio.objects.order_by("-anno").prefetch_related("saldi__conto").first()
    return {
        "org": org,
        "sezioni": Sezione.objects.filter(attiva=True),
        "listino": listino,
        "esercizio": esercizio,
        "email_configurata": invio.configurato(),
        "moduli": moduli.elenco(),
        "cariche": [(n, firme.in_carica_al(r)) for r, n in RUOLI_PRINCIPALI],
        "rappresentante": firme.legale_rappresentante(ambito="privacy"),
        "titolare": firme.titolare_trattamento(),
        "url_pubblico": settings.URL_PUBBLICO,
    }
