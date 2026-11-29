# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Bacheca avvisi: modulo dell'avviso con allegati multipli
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

from django import forms
from django.contrib.auth.models import Group

from apps.anagrafica.forms import CampoData
from apps.core.forms import StileMixin

from .models import Avviso


class PiuFile(forms.ClearableFileInput):
    allow_multiple_selected = True


class CampoPiuFile(forms.FileField):
    def __init__(self, *args, **kwargs):
        kwargs.setdefault("widget", PiuFile())
        super().__init__(*args, **kwargs)

    def clean(self, data, initial=None):
        pulisci = super().clean
        if isinstance(data, (list, tuple)):
            return [pulisci(d, initial) for d in data if d]
        return [pulisci(data, initial)] if data else []


class AvvisoForm(StileMixin, forms.ModelForm):
    allegati = CampoPiuFile(required=False, help_text="Documenti da allegare (fino a 20 MB l'uno).")

    class Meta:
        model = Avviso
        fields = ["titolo", "testo", "firma", "destinatari", "in_evidenza", "scade_il"]
        widgets = {
            "testo": forms.Textarea(attrs={"rows": 8}),
            "scade_il": CampoData,
            "destinatari": forms.CheckboxSelectMultiple,
        }

    togli_allegati = forms.ModelMultipleChoiceField(
        label="Allegati da eliminare",
        queryset=None,
        required=False,
        widget=forms.CheckboxSelectMultiple,
        help_text="Per sostituire un allegato: spuntarlo qui e caricare il nuovo sopra.",
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["destinatari"].queryset = Group.objects.order_by("name")
        if self.instance.pk and self.instance.allegati.exists():
            self.fields["togli_allegati"].queryset = self.instance.allegati.all()
        else:
            del self.fields["togli_allegati"]
