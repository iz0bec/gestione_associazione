# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Moduli del volontariato: iscrizione nel registro, iscrizione di più soci, servizi,
# *              conferma delle presenze, ore, impostazioni
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

from datetime import date
from decimal import Decimal

from django import forms
from django.db.models import Q

from apps.anagrafica.forms import CampoData
from apps.anagrafica.models import Soggetto
from apps.core.forms import StileMixin
from apps.eventi.forms import CampoDataOra

from .models import (
    Ambito,
    Impostazioni,
    Resoconto,
    Servizio,
    TipoQualifica,
    TipoServizio,
    Volontario,
)


def _persone():
    return Soggetto.objects.attivi().filter(tipo=Soggetto.Tipo.PERSONA).order_by("cognome", "nome")


def _ambiti():
    return Ambito.objects.filter(attivo=True)


class IscrizioneForm(StileMixin, forms.ModelForm):
    class Meta:
        model = Volontario
        fields = ["soggetto", "iscritto_il", "sezione", "ambiti", "polizza", "polizza_scadenza",
                  "note"]  # fmt: skip
        widgets = {
            "iscritto_il": CampoData, "polizza_scadenza": CampoData,
            "ambiti": forms.CheckboxSelectMultiple, "note": forms.Textarea(attrs={"rows": 2}),
        }  # fmt: skip

    def __init__(self, *args, sezioni, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["ambiti"].queryset = _ambiti()
        self.fields["sezione"].queryset = sezioni
        self.fields["sezione"].required = False
        self.fields["sezione"].help_text = "Vuoto: quella del socio, o la sezione principale."
        if self.instance.pk:
            for campo in ("soggetto", "iscritto_il", "sezione"):
                del self.fields[campo]
        else:
            self.fields["soggetto"].queryset = _persone()
            self.fields["iscritto_il"].initial = date.today()


class IscriviSociForm(StileMixin, forms.Form):
    criterio = forms.ChoiceField(
        label="Quali soci",
        choices=[("in_regola", "I soci attivi con la tessera dell'anno"),
                 ("attivi", "Tutti i soci attivi")],  # fmt: skip
        widget=forms.RadioSelect, initial="in_regola",
    )  # fmt: skip
    anno = forms.IntegerField(label="Anno della tessera", min_value=2000, max_value=2100)
    sezione = forms.ModelChoiceField(label="Sezione", queryset=None, required=False,
                                     empty_label="Tutte le sezioni")  # fmt: skip
    data = forms.DateField(label="Data di iscrizione", widget=CampoData)

    def __init__(self, *args, sezioni, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["sezione"].queryset = sezioni
        self.fields["anno"].initial = date.today().year
        self.fields["data"].initial = date.today()


class CessazioneForm(StileMixin, forms.Form):
    data = forms.DateField(label="Data di cessazione", widget=CampoData, initial=date.today)
    motivo = forms.CharField(label="Motivo", max_length=255, required=False)


class _QuantitaDpi:
    """Dispositivi richiesti: casella per ogni dispositivo e, per collettivi e monouso, la
    quantità (per il servizio o a persona)."""

    attraverso = None  # modello intermedio (DpiRichiesto o DpiModello)
    chiave = ""
    ETICHETTE = {"collettivo": " — collettivo", "monouso": " — monouso"}

    def _prepara_dpi(self, beni):
        campo = self.fields["dpi_richiesti"]
        campo.queryset = beni.select_related("dpi")
        campo.label_from_instance = self._etichetta
        attuali = {}
        if self.instance.pk:
            filtro = {self.chiave: self.instance}
            attuali = {r.bene_id: r.quantita for r in self.attraverso.objects.filter(**filtro)}
        iniziali = (self.initial or {}).get("quantita_dpi", {})
        for b in campo.queryset.filter(dpi__uso__in=["collettivo", "monouso"]):
            monouso = b.dpi.uso == "monouso"
            self.fields[f"qta_{b.pk}"] = forms.IntegerField(
                label=f"{'Quantità a persona' if monouso else 'Quantità'}: {b.nome}",
                min_value=1, required=False,
                initial=attuali.get(b.pk) or iniziali.get(b.pk) or 1,
                help_text="Se il dispositivo è richiesto: "
                + ("pezzi a ogni partecipante (si consumano)." if monouso
                   else "pezzi per il servizio."),
            )  # fmt: skip

    def _etichetta(self, bene):
        uso = getattr(getattr(bene, "dpi", None), "uso", "")
        return f"{bene}{self.ETICHETTE.get(uso, '')}"

    def salva_quantita(self, istanza):
        for r in self.attraverso.objects.filter(**{self.chiave: istanza}):
            q = self.cleaned_data.get(f"qta_{r.bene_id}")
            if q and q != r.quantita:
                r.quantita = q
                r.save(update_fields=["quantita"])


class _ScorteRichieste:
    """Materiale di consumo delle Scorte (se il modulo è acceso): casella per articolo e
    quantità, a persona per i monouso e per il servizio per il resto."""

    def _prepara_scorte(self, articoli, iniziali=None):
        from . import consumi

        self.con_scorte = consumi.attivo()
        if not self.con_scorte:
            return
        attuali = {}
        if self.instance.pk:
            attuali = {r.articolo_id: r.quantita for r in self.instance.scorte_richieste.all()}
            articoli = articoli | articoli.model.objects.filter(pk__in=list(attuali))
        iniziali = iniziali or (self.initial or {}).get("quantita_scorte", {})
        self.fields["scorte_richieste"] = forms.ModelMultipleChoiceField(
            label="Materiale di consumo (Scorte)", queryset=articoli.distinct(), required=False,
            widget=forms.CheckboxSelectMultiple, initial=list(attuali) or list(iniziali),
            help_text="Si propone nell'ordine di servizio e si scarica con «Registra i consumi».",
        )  # fmt: skip
        for a in self.fields["scorte_richieste"].queryset:
            a_persona = consumi.a_persona_di(a)
            self.fields[f"sq_{a.pk}"] = forms.DecimalField(
                label=f"{'Quantità a persona' if a_persona else 'Quantità'}: {a.nome}",
                min_value=Decimal("0.001"), max_digits=10, decimal_places=3, required=False,
                initial=attuali.get(a.pk) or iniziali.get(a.pk) or 1,
                help_text=f"In {a.get_unita_display()}, se l'articolo è richiesto: "
                + ("a ogni partecipante." if a_persona else "per tutto il servizio."),
            )  # fmt: skip

    def salva_scorte(self, istanza):
        if not getattr(self, "con_scorte", False):
            return
        from . import consumi

        scelti = self.cleaned_data.get("scorte_richieste") or []
        consumi.salva_richiesti(
            istanza, {a: self.cleaned_data.get(f"sq_{a.pk}") or Decimal(1) for a in scelti}
        )


class ServizioForm(_ScorteRichieste, _QuantitaDpi, StileMixin, forms.ModelForm):
    class Meta:
        model = Servizio
        fields = ["titolo", "tipo", "ambito", "sezione", "inizio", "fine", "luogo", "posti",
                  "descrizione", "note_servizio", "responsabile", "qualifiche_richieste",
                  "dpi_richiesti", "aperto_area", "evento", "protocollo_invito",
                  "ore_viaggio"]  # fmt: skip
        widgets = {"inizio": CampoDataOra, "fine": CampoDataOra,
                   "descrizione": forms.Textarea(attrs={"rows": 3}),
                   "note_servizio": forms.Textarea(attrs={"rows": 3}),
                   "qualifiche_richieste": forms.CheckboxSelectMultiple,
                   "dpi_richiesti": forms.CheckboxSelectMultiple}  # fmt: skip

    def __init__(self, *args, sezioni, utente=None, **kwargs):
        super().__init__(*args, **kwargs)
        from apps.eventi.models import Evento
        from apps.protocollo.models import Protocollo

        protocolli = Protocollo.objects.validi().filter(
            direzione=Protocollo.Direzione.ENTRATA, anno__gte=date.today().year - 1
        )
        if utente is not None:
            protocolli = protocolli.visibili_a(utente)
        attuale = self.instance.protocollo_invito_id
        if attuale:
            protocolli = protocolli | Protocollo.objects.filter(pk=attuale)
        self.fields["protocollo_invito"].queryset = protocolli.order_by("-anno", "-numero")
        self.fields["ore_viaggio"].widget.attrs["step"] = "0.25"

        self.fields["ambito"].queryset = _ambiti()
        attuali = self.instance.qualifiche_richieste.all() if self.instance.pk else []
        self.fields["qualifiche_richieste"].queryset = TipoQualifica.objects.filter(
            Q(attivo=True) | Q(pk__in=[t.pk for t in attuali])
        )
        self.fields["tipo"].queryset = TipoServizio.objects.filter(
            Q(attivo=True) | Q(pk=self.instance.tipo_id or 0)
        )
        self.fields[
            "tipo"
        ].help_text = (
            "Facoltativo. Se qualifiche e DPI richiesti restano vuoti, si prendono dal modello."
        )
        from apps.patrimonio.models import Bene

        from .models import DpiRichiesto

        self.attraverso, self.chiave = DpiRichiesto, "servizio"
        dpi_attuali = self.instance.dpi_richiesti.all() if self.instance.pk else []
        self._prepara_dpi(Bene.objects.filter(
            Q(categoria__dpi=True, stato=Bene.Stato.IN_DOTAZIONE)
            | Q(pk__in=[b.pk for b in dpi_attuali])
        ).order_by("nome"))  # fmt: skip
        attivi = Volontario.objects.attivi().values("soggetto")
        self.fields["responsabile"].queryset = _persone().filter(
            _in_turno(attivi) | Q(pk=self.instance.responsabile_id or 0)
        )
        self.fields["sezione"].queryset = sezioni
        from . import consumi

        self._prepara_scorte(consumi.articoli(sezioni))
        self.fields["evento"].queryset = Evento.objects.filter(annullato=False).order_by("-inizio")
        self.fields["evento"].help_text = "Facoltativo: l'evento dell'associazione a cui serve."


class OreForm(StileMixin, forms.Form):
    soggetto = forms.ModelChoiceField(label="Volontario", queryset=None)
    data = forms.DateField(widget=CampoData, initial=date.today)
    ore = forms.DecimalField(min_value=0.25, max_value=24, decimal_places=2,
                             widget=forms.NumberInput(attrs={"step": "0.25"}))  # fmt: skip
    ambito = forms.ModelChoiceField(queryset=None, required=False)
    descrizione = forms.CharField(label="Attività svolta", max_length=255)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["soggetto"].queryset = _persone()
        self.fields["ambito"].queryset = _ambiti()

    def clean_data(self):
        d = self.cleaned_data["data"]
        if d > date.today():
            raise forms.ValidationError("Le ore si registrano a cose fatte.")
        return d


class AggiungiPersonaForm(StileMixin, forms.Form):
    soggetto = forms.ModelChoiceField(label="Persona", queryset=None)

    def __init__(self, *args, escludi=(), **kwargs):
        super().__init__(*args, **kwargs)
        attivi = Volontario.objects.attivi().values("soggetto")
        self.fields["soggetto"].queryset = (
            _persone().filter(_in_turno(attivi)).exclude(pk__in=escludi)
        )


def _in_turno(attivi):
    """Volontari del registro e soci attivi: chi si può mettere in un turno."""
    from django.db.models import Q

    return Q(pk__in=attivi) | Q(socio__stato="attivo")


class ImpostazioniForm(StileMixin, forms.ModelForm):
    ambiti = forms.CharField(
        label="Ambiti di attività", required=False, widget=forms.Textarea(attrs={"rows": 5}),
        help_text="Uno per riga (es. Presidi ai monumenti, Cerimonie, Segreteria, Biblioteca). "
        "Togliendo una riga l'ambito non si propone più, ma resta nei dati già registrati.",
    )  # fmt: skip

    class Meta:
        model = Impostazioni
        fields = ["soci_assicurati", "polizza_soci", "iscrizione_automatica",
                  "turni_area_personale", "avvisa_volontari_qualifiche",
                  "tariffa_oraria"]  # fmt: skip
        widgets = {"iscrizione_automatica": forms.RadioSelect}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["ambiti"].initial = "\n".join(a.nome for a in _ambiti())


# --- qualifiche ----------------------------------------------------------------------------------

ACCETTA_ATTESTATO = "application/pdf,image/*"


class TipoServizioForm(_ScorteRichieste, _QuantitaDpi, StileMixin, forms.ModelForm):
    class Meta:
        model = TipoServizio
        fields = ["nome", "titolo", "ambito", "luogo", "testo", "note_servizio", "ora_inizio",
                  "durata_ore", "posti", "ore_viaggio", "aperto_area", "responsabile",
                  "responsabile_richiesto", "dpi_richiesti", "qualifiche_richieste",
                  "descrizione", "ordine", "attivo"]  # fmt: skip
        widgets = {"dpi_richiesti": forms.CheckboxSelectMultiple,
                   "qualifiche_richieste": forms.CheckboxSelectMultiple,
                   "testo": forms.Textarea(attrs={"rows": 3}),
                   "ora_inizio": forms.TimeInput(attrs={"type": "time"},
                                                 format="%H:%M")}  # fmt: skip

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        from apps.patrimonio.models import Bene

        from .models import DpiModello

        self.attraverso, self.chiave = DpiModello, "modello"
        self._prepara_dpi(
            Bene.objects.filter(categoria__dpi=True)
            .exclude(stato=Bene.Stato.USCITO)
            .order_by("nome")
        )
        self.fields["qualifiche_richieste"].queryset = TipoQualifica.objects.filter(attivo=True)
        from . import consumi

        self._prepara_scorte(consumi.articoli())
        self.fields["ambito"].queryset = _ambiti()
        self.fields["durata_ore"].widget.attrs["step"] = "0.25"
        self.fields["ore_viaggio"].widget.attrs["step"] = "0.25"
        attivi = Volontario.objects.attivi().values("soggetto")
        self.fields["responsabile"].queryset = _persone().filter(
            _in_turno(attivi) | Q(pk=self.instance.responsabile_id or 0)
        )
        self.fields[
            "qualifiche_richieste"
        ].help_text = "Si segnala chi partecipa senza averle valide."


class ResocontoForm(StileMixin, forms.ModelForm):
    class Meta:
        model = Resoconto
        fields = ["andamento", "criticita"]
        widgets = {"andamento": forms.Textarea(attrs={"rows": 4}),
                   "criticita": forms.Textarea(attrs={"rows": 3})}  # fmt: skip


class DistribuzioneForm(StileMixin, forms.Form):
    """Un DPI a un partecipante (la segreteria può forzare un DPI bloccato)."""

    soggetto = forms.ModelChoiceField(
        label="A chi", queryset=Soggetto.objects.none(),
        help_text="Per i collettivi: chi ne risponde (di norma il responsabile).",
    )  # fmt: skip
    bene = forms.ModelChoiceField(label="Dispositivo", queryset=None)
    quantita = forms.IntegerField(
        label="Quantità", min_value=1, initial=1,
        help_text="Per collettivi e monouso; gli individuali sono sempre 1.",
    )  # fmt: skip
    forza = forms.CharField(
        label="Forza: motivazione", max_length=200, required=False,
        help_text="Solo per un DPI bloccato; resta annotata con il tuo nome.",
    )  # fmt: skip

    def __init__(self, *args, servizio, puo_forzare=False, **kwargs):
        super().__init__(*args, **kwargs)
        from apps.patrimonio.models import Bene

        from .models import Partecipazione

        fuori = [Partecipazione.Stato.RITIRATO, Partecipazione.Stato.ASSENTE]
        self.fields["soggetto"].queryset = Soggetto.objects.filter(
            Q(pk__in=servizio.partecipazioni.exclude(stato__in=fuori).values("soggetto"))
            | Q(pk=servizio.responsabile_id or 0)
        ).order_by("cognome", "nome")
        self.fields["soggetto"].initial = servizio.responsabile_id
        self.fields["bene"].queryset = Bene.objects.filter(
            categoria__dpi=True, stato=Bene.Stato.IN_DOTAZIONE
        ).order_by("nome")
        if not puo_forzare:
            del self.fields["forza"]


class TipoQualificaForm(StileMixin, forms.ModelForm):
    class Meta:
        model = TipoQualifica
        fields = ["nome", "descrizione", "validita_mesi", "preavviso_giorni", "ente_abituale",
                  "ordine", "attivo"]  # fmt: skip


class QualificaForm(StileMixin, forms.Form):
    """Nuova qualifica (o rinnovo) e correzione di una registrata."""

    tipo = forms.ModelChoiceField(queryset=TipoQualifica.objects.none(), label="Qualifica")
    conseguita_il = forms.DateField(label="Conseguita il", widget=CampoData)
    scadenza = forms.DateField(
        required=False, widget=CampoData,
        help_text="Vuota: calcolata dalla validità del tipo (o senza scadenza).",
    )  # fmt: skip
    ente = forms.CharField(label="Ente rilasciante", max_length=200, required=False)
    numero_attestato = forms.CharField(label="Numero dell'attestato", max_length=100,
                                       required=False)  # fmt: skip
    file = forms.FileField(
        label="Attestato", required=False, help_text="PDF o immagine dell'attestato.",
        widget=forms.FileInput(attrs={"accept": ACCETTA_ATTESTATO}),
    )  # fmt: skip
    note = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 2}))

    def __init__(self, *args, modifica=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["tipo"].queryset = TipoQualifica.objects.filter(attivo=True)
        if modifica:  # il tipo non cambia: per un'altra qualifica se ne registra una nuova
            del self.fields["tipo"]
            self.fields["file"].label = "Sostituisci l'attestato"


class RifiutoQualificaForm(forms.Form):
    motivo = forms.CharField(max_length=255)


class PropostaQualificaForm(StileMixin, forms.Form):
    """Dall'area personale: il volontario carica il proprio attestato, la segreteria approva."""

    tipo = forms.ModelChoiceField(queryset=TipoQualifica.objects.none(), label="Qualifica")
    conseguita_il = forms.DateField(label="Conseguita il", widget=CampoData)
    ente = forms.CharField(label="Ente rilasciante", max_length=200, required=False)
    numero_attestato = forms.CharField(label="Numero dell'attestato", max_length=100,
                                       required=False)  # fmt: skip
    file = forms.FileField(
        label="Attestato (PDF o foto)", widget=forms.FileInput(attrs={"accept": ACCETTA_ATTESTATO})
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["tipo"].queryset = TipoQualifica.objects.filter(attivo=True)
