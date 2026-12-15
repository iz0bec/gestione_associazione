# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Moduli delle raccolte fondi: raccolta e relazione, beni in natura
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

from datetime import date

from django import forms

from apps.anagrafica.forms import CampoData
from apps.core.forms import StileMixin

from .models import Raccolta, Riga


class RaccoltaForm(StileMixin, forms.ModelForm):
    class Meta:
        model = Raccolta
        fields = [
            "nome", "tipo", "occasione", "dal", "al", "luogo", "responsabile", "evento",
            "progetto", "finalita", "modalita", "attivita", "dettaglio_entrate", "costi",
            "motivazione_disavanzo",
        ]  # fmt: skip
        widgets = {
            "dal": CampoData,
            "al": CampoData,
            "tipo": forms.RadioSelect,
            "finalita": forms.Textarea(attrs={"rows": 2}),
            "modalita": forms.Textarea(attrs={"rows": 2}),
            "attivita": forms.Textarea(attrs={"rows": 2}),
            "dettaglio_entrate": forms.Textarea(attrs={"rows": 2}),
            "costi": forms.Textarea(attrs={"rows": 3}),
            "motivazione_disavanzo": forms.Textarea(attrs={"rows": 2}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        from apps.core import moduli

        for campo, modulo in (("evento", "eventi"), ("progetto", "progetti")):
            if not moduli.attivo(modulo):
                del self.fields[campo]
        if "evento" in self.fields:
            self.fields["evento"].queryset = self.fields["evento"].queryset.order_by("-inizio")

    def clean(self):
        dati = super().clean()
        if dati.get("dal") and dati.get("al") and dati["al"] < dati["dal"]:
            self.add_error("al", "La raccolta non può finire prima di cominciare.")
        return dati


class NaturaForm(StileMixin, forms.ModelForm):
    class Meta:
        model = Riga
        fields = ["data", "descrizione", "importo", "criterio", "donatore"]
        widgets = {"data": CampoData}
        labels = {"importo": "Valore (€)", "descrizione": "Beni ricevuti"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["data"].initial = date.today()
        self.fields["descrizione"].required = True
        self.fields["importo"].required = True
        self.fields["criterio"].required = True
        self.fields["criterio"].initial = Riga.Criterio.VALORE_NORMALE
