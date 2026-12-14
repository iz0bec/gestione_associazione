# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Moduli della tesoreria: movimenti di prima nota, conti, sottovoci,
# *              esercizi, saldi iniziali e preventivo.
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

from datetime import date
from decimal import Decimal

from django import forms

from apps.anagrafica.forms import CampoData
from apps.core.forms import StileMixin

from .models import Conto, Movimento, Voce


class SceltaVoce(forms.ModelChoiceField):
    def label_from_instance(self, obj):
        return str(obj)


class MovimentoForm(StileMixin, forms.ModelForm):
    voce = SceltaVoce(queryset=Voce.objects.none(), required=False, label="Voce del rendiconto")
    file = forms.FileField(
        label="Giustificativo",
        required=False,
        help_text="Fattura, ricevuta, scontrino (PDF o immagine).",
    )

    class Meta:
        model = Movimento
        fields = [
            "tipo", "data", "importo", "conto", "conto_destinazione", "voce", "descrizione",
            "controparte_testo", "documento",
        ]  # fmt: skip
        widgets = {"tipo": forms.RadioSelect, "data": CampoData}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["tipo"].choices = Movimento.Tipo.choices
        self.fields["conto"].queryset = Conto.objects.filter(attivo=True)
        self.fields["conto_destinazione"].queryset = Conto.objects.filter(attivo=True)
        self.fields["conto_destinazione"].required = False
        self.fields["voce"].queryset = (
            Voce.objects.filter(attiva=True)
            .select_related("padre")
            .order_by("tipo", "sezione", "numero", "padre_id", "descrizione")
        )
        self.fields["data"].initial = date.today()
        self.fields["importo"].widget.attrs.update({"min": "0.01", "step": "0.01"})

    def clean(self):
        dati = super().clean()
        tipo, voce = dati.get("tipo"), dati.get("voce")
        if tipo in ("entrata", "uscita"):
            dati["conto_destinazione"] = None
            if voce is None:
                self.add_error("voce", "Scegliere la voce del rendiconto.")
            elif voce.tipo != tipo:
                self.add_error("voce", f"È una voce di {voce.get_tipo_display().lower()}.")
        elif tipo == "giroconto":
            dati["voce"] = None
            dest = dati.get("conto_destinazione")
            if dest is None or dest == dati.get("conto"):
                self.add_error(
                    "conto_destinazione", "Scegliere un conto diverso da quello di partenza."
                )
        return dati

    def dati(self):
        return {c: self.cleaned_data.get(c) for c in self.Meta.fields}


class MotivoForm(forms.Form):
    motivo = forms.CharField(max_length=255)


class ContoForm(StileMixin, forms.ModelForm):
    class Meta:
        model = Conto
        fields = [
            "nome",
            "tipo",
            "iban",
            "per_contanti",
            "per_pagamenti_elettronici",
            "attivo",
            "ordine",
        ]

    def clean_iban(self):
        return self.cleaned_data["iban"].replace(" ", "").upper()

    def clean(self):
        dati = super().clean()
        for campo in ("per_contanti", "per_pagamenti_elettronici"):
            if (
                dati.get(campo)
                and Conto.objects.filter(**{campo: True}).exclude(pk=self.instance.pk).exists()
            ):
                self.add_error(campo, "Già impostato su un altro conto.")
        return dati


class SottovoceForm(StileMixin, forms.ModelForm):
    class Meta:
        model = Voce
        fields = ["padre", "descrizione", "attiva"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["padre"].queryset = Voce.objects.filter(padre__isnull=True)
        self.fields["padre"].required = True
        self.fields["padre"].label_from_instance = lambda v: (
            f"{v.get_tipo_display()} · {v.etichetta}"
        )

    def save(self, commit=True):
        v = self.instance
        v.tipo, v.sezione, v.numero = v.padre.tipo, v.padre.sezione, v.padre.numero
        if not v.codice:
            base = f"{v.padre.codice}."
            n = Voce.objects.filter(codice__startswith=base).count() + 1
            while Voce.objects.filter(codice=f"{base}{n}").exists():
                n += 1
            v.codice = f"{base}{n}"
        return super().save(commit)


class ImportoField(forms.DecimalField):
    def __init__(self, **kwargs):
        super().__init__(max_digits=12, decimal_places=2, required=False, **kwargs)
        self.widget.attrs.update({"step": "0.01", "class": "form-control form-control-sm text-end"})

    def clean(self, value):
        return super().clean(value) or Decimal("0.00")


class IncassoForm(StileMixin, forms.Form):
    """Incasso diverso dalle quote: chi ha versato, quanto, come e perché."""

    from .models import METODI, Incasso

    tipo = forms.ChoiceField(choices=Incasso.Tipo.choices, initial="donazione")
    data = forms.DateField(widget=CampoData, initial=date.today)
    nominativo = forms.CharField(
        max_length=200, label="Ricevuto da", help_text="Persona o ente, come sulla ricevuta."
    )
    codice_fiscale = forms.CharField(max_length=16, required=False, label="Codice fiscale")
    importo = forms.DecimalField(max_digits=10, decimal_places=2, min_value=Decimal("0.01"))
    metodo = forms.ChoiceField(label="Metodo di pagamento", choices=METODI, initial="contanti")
    riferimento = forms.CharField(max_length=100, required=False, help_text="Es. CRO del bonifico.")
    causale = forms.CharField(
        max_length=255, help_text="Es. «Offerta per la cerimonia del 4 novembre»."
    )
    voce = forms.ModelChoiceField(
        label="Voce del rendiconto",
        queryset=Voce.objects.none(),
        required=False,
        empty_label="— secondo il tipo —",
        help_text="Vuoto: donazioni E.A.4, contributi E.A.6, partecipazioni E.A.3, tessere E.A.1, "
        "altro E.A.10.",
    )
    sezione = forms.ModelChoiceField(
        queryset=None, required=False,
        help_text="Solo per «Tessere fornite a una sezione»: la sezione che versa.",
    )  # fmt: skip
    anno_tessere = forms.IntegerField(
        label="Anno di tesseramento", required=False, min_value=2000, max_value=2100,
        help_text="Solo per le tessere: l'anno delle tessere pagate.",
    )  # fmt: skip

    def __init__(self, *args, **kwargs):
        from apps.soci.models import Sezione

        super().__init__(*args, **kwargs)
        self.fields["voce"].queryset = Voce.objects.filter(tipo="entrata", attiva=True).order_by(
            "codice"
        )
        self.fields["sezione"].queryset = Sezione.objects.filter(attiva=True)

    def clean(self):
        dati = super().clean()
        if dati.get("tipo") == "tessere":
            if not dati.get("sezione"):
                self.add_error("sezione", "Indicare la sezione che versa per le tessere.")
            dati["anno_tessere"] = dati.get("anno_tessere") or (
                dati["data"].year if dati.get("data") else date.today().year
            )
        else:
            dati["sezione"] = None
            dati["anno_tessere"] = None
        return dati


class StornoForm(StileMixin, forms.Form):
    from .models import METODI

    data = forms.DateField(widget=CampoData, initial=date.today)
    motivo = forms.CharField(max_length=255)
    rimborso = forms.TypedChoiceField(
        label="Cosa è successo",
        choices=[
            ("", "Incasso registrato per errore: si annulla il movimento"),
            ("1", "Somma restituita: si registra il rimborso (uscita)"),
        ],  # fmt: skip
        coerce=bool,
        empty_value=False,
        widget=forms.RadioSelect,
        initial="",
        required=False,
    )
    metodo = forms.ChoiceField(
        label="Metodo del rimborso",
        choices=[("", "— lo stesso dell'incasso —"), *METODI],
        required=False,
    )
    annulla_tessera = forms.BooleanField(
        label="Annulla anche il tesseramento", required=False,
        help_text="Solo per le quote: la tessera dell'anno risulta annullata.",
    )  # fmt: skip


class MandatoForm(StileMixin, forms.Form):
    """Mandato di pagamento: a chi, quanto, come, perché, da quale conto e su quale voce."""

    from .models import MODALITA_MANDATO

    data = forms.DateField(widget=CampoData, initial=date.today, label="Data del mandato")
    nominativo = forms.CharField(
        max_length=200, label="Beneficiario", help_text="Persona, ditta o ente da pagare."
    )
    codice_fiscale = forms.CharField(
        max_length=16, required=False, label="Codice fiscale o partita IVA"
    )
    importo = forms.DecimalField(max_digits=12, decimal_places=2, min_value=Decimal("0.01"))
    modalita = forms.ChoiceField(
        label="Modalità di pagamento", choices=MODALITA_MANDATO, initial="bonifico"
    )
    riferimento = forms.CharField(
        max_length=100, required=False, label="IBAN o riferimento",
        help_text="IBAN del beneficiario, numero dell'assegno…",
    )  # fmt: skip
    causale = forms.CharField(max_length=255, help_text="Es. «Corone per il 4 novembre».")
    documento = forms.CharField(
        max_length=100, required=False, label="Documento di spesa",
        help_text="Es. fattura n. 12/2026 del 10/03/2026.",
    )  # fmt: skip
    voce = SceltaVoce(queryset=Voce.objects.none(), label="Voce del rendiconto")
    conto = forms.ModelChoiceField(queryset=Conto.objects.none(), label="Paga dal conto")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["voce"].queryset = (
            Voce.objects.filter(attiva=True, tipo="uscita")
            .select_related("padre")
            .order_by("sezione", "numero", "padre_id", "descrizione")
        )
        self.fields["conto"].queryset = Conto.objects.filter(attivo=True)
        self.fields["importo"].widget.attrs.update({"min": "0.01", "step": "0.01"})


class PagamentoMandatoForm(StileMixin, forms.Form):
    data = forms.DateField(widget=CampoData, initial=date.today, label="Data del pagamento")
    file = forms.FileField(
        label="Giustificativo", required=False,
        help_text="Ricevuta del bonifico, quietanza, fattura quietanzata (PDF o immagine).",
    )  # fmt: skip


class MandatoFirmatoForm(StileMixin, forms.Form):
    file = forms.FileField(
        label="Mandato firmato",
        help_text="PDF con le due firme digitali (o .p7m), oppure la scansione del mandato "
        "firmato a mano.",
    )
    autografa = forms.BooleanField(
        label="È la scansione del mandato firmato a mano da entrambi", required=False
    )
