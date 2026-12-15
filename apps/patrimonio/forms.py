# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Moduli del patrimonio: bene, valutazione, prestito o uscita, restituzione,
# *              passaggio di consegne.
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

from datetime import date

from django import forms

from apps.anagrafica.forms import CampoData
from apps.core.forms import StileMixin

from .models import (
    Bene,
    CategoriaBene,
    PassaggioConsegne,
    SchedaDPI,
    Uscita,
    Valutazione,
    VerificaDPI,
)


class BeneForm(StileMixin, forms.ModelForm):
    file_foto = forms.ImageField(
        label="Foto",
        required=False,
        help_text="JPEG o PNG: viene ridimensionata e privata dei dati di posizione.",
    )
    togli_foto = forms.BooleanField(label="Togli la foto attuale", required=False)

    class Meta:
        model = Bene
        fields = [
            "nome", "categoria", "descrizione", "quantita", "luogo", "ubicazione",
            "conservazione",
            "acquisizione", "data_acquisizione", "provenienza_testo", "documento",
            "valore_acquisizione", "codice_precedente", "note", "pubblico", "descrizione_pubblica",
            "foto_pubblica",
        ]  # fmt: skip
        widgets = {
            "data_acquisizione": CampoData,
            "descrizione": forms.Textarea(attrs={"rows": 3}),
            "note": forms.Textarea(attrs={"rows": 2}),
            "descrizione_pubblica": forms.Textarea(attrs={"rows": 4}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["categoria"].queryset = CategoriaBene.objects.all()
        from apps.magazzino.models import Luogo

        luoghi = Luogo.objects.filter(attivo=True)
        if self.instance.luogo_id:
            luoghi = luoghi | Luogo.objects.filter(pk=self.instance.luogo_id)
        self.fields["luogo"].queryset = luoghi.select_related("sezione").order_by("nome")
        if self.instance.pk:
            del self.fields["valore_acquisizione"]  # il valore cambia con le valutazioni


class ValutazioneForm(StileMixin, forms.ModelForm):
    class Meta:
        model = Valutazione
        fields = ["data", "valore", "metodo", "note"]
        widgets = {"data": CampoData}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["data"].initial = date.today()


class UscitaForm(StileMixin, forms.ModelForm):
    class Meta:
        model = Uscita
        fields = [
            "tipo",
            "data",
            "controparte_testo",
            "motivo",
            "condizioni",
            "restituzione_prevista",
            "importo",
            "autorizzazione",
        ]
        widgets = {
            "data": CampoData,
            "restituzione_prevista": CampoData,
            "condizioni": forms.Textarea(attrs={"rows": 2}),
            "tipo": forms.RadioSelect,
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["data"].initial = date.today()
        self.fields["tipo"].choices = Uscita.Tipo.choices
        self.fields["tipo"].initial = Uscita.Tipo.PRESTITO


class RestituzioneForm(StileMixin, forms.Form):
    data = forms.DateField(label="Restituito il", widget=CampoData, initial=date.today)
    rientro = forms.ChoiceField(label="Condizioni", choices=Uscita.Rientro.choices)
    note = forms.CharField(required=False, max_length=255)


class PassaggioForm(StileMixin, forms.ModelForm):
    protocolla = forms.BooleanField(
        label="Protocolla il verbale di consegna", required=False, initial=True
    )

    class Meta:
        model = PassaggioConsegne
        fields = [
            "data",
            "consegnante",
            "consegnante_ruolo",
            "ricevente",
            "ricevente_ruolo",
            "note",
        ]
        widgets = {"data": CampoData, "note": forms.Textarea(attrs={"rows": 3})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["data"].initial = date.today()


class CategoriaForm(StileMixin, forms.ModelForm):
    class Meta:
        model = CategoriaBene
        fields = ["nome", "ordine", "dpi", "cimeli"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        from apps.core import moduli

        if not moduli.attivo("cimeli"):
            del self.fields["cimeli"]


# --- dispositivi di protezione individuale ------------------------------------------------------

ACCETTA_DOCUMENTO = "application/pdf,image/*"


class SchedaDPIForm(StileMixin, forms.ModelForm):
    def clean_uso(self):
        return self.cleaned_data.get("uso") or SchedaDPI.Uso.INDIVIDUALE

    file_istruzioni = forms.FileField(
        label="Istruzioni del fabbricante", required=False,
        widget=forms.FileInput(attrs={"accept": ACCETTA_DOCUMENTO}),
        help_text="PDF della nota informativa (sostituisce quello caricato).",
    )  # fmt: skip

    class Meta:
        model = SchedaDPI
        fields = ["protezione", "uso", "scorta_minima", "categoria_dpi", "norma", "taglia",
                  "numero_serie",
                  "fabbricato_il", "scadenza", "verifica_mesi", "qualifica_richiesta"]  # fmt: skip
        widgets = {"fabbricato_il": CampoData, "scadenza": CampoData}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["uso"].required = False
        from apps.volontariato.models import TipoQualifica

        self.fields["qualifica_richiesta"].queryset = TipoQualifica.objects.filter(attivo=True)
        self.fields["qualifica_richiesta"].help_text = (
            "Es. DPI di III categoria o DAE (BLSD): chi lo riceve senza questa qualifica è "
            "segnalato."
        )

        self.fields["protezione"] = forms.TypedChoiceField(
            label="Tipo", widget=forms.RadioSelect, required=False, empty_value=None,
            choices=[("True", "Dispositivo di protezione (DPI)"),
                     ("False", "Attrezzatura (radio, tenda, generatore, DAE…)")],
            coerce=lambda v: v in (True, "True"), initial=str(self.instance.protezione),
            help_text="Per le attrezzature la categoria DPI non serve; scadenza e verifiche "
            "restano facoltative.",
        )  # fmt: skip

    def clean(self):
        dati = super().clean()
        if dati.get("protezione") is None:  # non indicato: resta com'è
            dati["protezione"] = self.instance.protezione
        if dati.get("protezione") is False:
            dati["categoria_dpi"] = ""  # la categoria I/II/III vale solo per i DPI
        return dati


class ConsegnaDPIForm(StileMixin, forms.Form):
    soggetto = forms.ModelChoiceField(label="Volontario", queryset=None)
    data = forms.DateField(label="Consegnato il", widget=CampoData, initial=date.today)
    note = forms.CharField(
        max_length=255, required=False, help_text="Es. taglia o numero del pezzo."
    )
    forza = forms.CharField(
        label="Forza la consegna: motivazione", max_length=200, required=False,
        help_text="Solo per un DPI bloccato (scaduto, da verificare, da riparare): resta "
        "annotata con il tuo nome nella consegna e nel registro attività.",
    )  # fmt: skip

    def __init__(self, *args, puo_forzare=False, **kwargs):
        super().__init__(*args, **kwargs)
        if not puo_forzare:
            del self.fields["forza"]
        from apps.volontariato.forms import _in_turno, _persone
        from apps.volontariato.models import Volontario

        attivi = Volontario.objects.attivi().values("soggetto")
        self.fields["soggetto"].queryset = _persone().filter(_in_turno(attivi))


class RestituzioneDPIForm(StileMixin, forms.Form):
    data = forms.DateField(label="Restituito il", widget=CampoData, initial=date.today)
    note = forms.CharField(max_length=255, required=False, help_text="Es. usurato, da lavare.")


class VerificaDPIForm(StileMixin, forms.ModelForm):
    file_documento = forms.FileField(
        label="Verbale o rapporto", required=False,
        widget=forms.FileInput(attrs={"accept": ACCETTA_DOCUMENTO}),
    )  # fmt: skip

    class Meta:
        model = VerificaDPI
        fields = ["data", "esito", "eseguita_da", "note"]
        widgets = {"data": CampoData}
