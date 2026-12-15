# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Moduli della pratica RUNTS: dati della pratica, documenti, variazioni
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

from django import forms

from apps.anagrafica.forms import CampoData
from apps.core.forms import StileMixin

from .models import Documento, Pratica


class PraticaForm(StileMixin, forms.ModelForm):
    class Meta:
        model = Pratica
        fields = ["sezione", "personalita_giuridica", "patrimonio", "lavoratori", "stato",
                  "presentata_il", "protocollo", "iscritta_il", "note"]  # fmt: skip
        widgets = {"presentata_il": CampoData, "iscritta_il": CampoData,
                   "note": forms.Textarea(attrs={"rows": 3})}  # fmt: skip

    def __init__(self, *args, utente, **kwargs):
        super().__init__(*args, **kwargs)
        from apps.protocollo.models import Protocollo

        q = Protocollo.objects.visibili_a(utente).order_by("-registrato_il")[:300]
        ids = list(q.values_list("pk", flat=True))
        if self.instance.protocollo_id:
            ids.append(self.instance.protocollo_id)
        self.fields["protocollo"].queryset = Protocollo.objects.filter(pk__in=ids).order_by(
            "-registrato_il"
        )


class DocumentoForm(StileMixin, forms.Form):
    tipo = forms.ChoiceField(choices=Documento.Tipo.choices)
    descrizione = forms.CharField(max_length=200, required=False)
    file = forms.FileField()


class VariazioneForm(StileMixin, forms.Form):
    avvenuta_il = forms.DateField(label="Avvenuta il", widget=CampoData)
    descrizione = forms.CharField(
        max_length=255, help_text="Es. «Nuovo presidente», «Modifica dello statuto», «Nuova sede»."
    )
