# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Moduli del cinque per mille: contributo e accantonamento, relazione per macrovoce
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

from django import forms
from django.db.models import Q

from apps.anagrafica.forms import CampoData
from apps.core.forms import StileMixin

from .models import DOMANDE, MACROVOCI, Contributo


class ContributoForm(StileMixin, forms.ModelForm):
    class Meta:
        model = Contributo
        fields = [
            "anno", "importo", "scelte", "data_percezione", "movimento", "spese_dal",
            "accantonamento", "finalita_accantonamento", "delibera", "delibera_testo",
            "progetto", "pubblico",
        ]  # fmt: skip
        widgets = {
            "data_percezione": CampoData,
            "spese_dal": CampoData,
            "finalita_accantonamento": forms.Textarea(attrs={"rows": 2}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        from apps.core import moduli
        from apps.organi.models import Delibera
        from apps.tesoreria.models import Movimento

        incassi = Movimento.objects.validi().filter(tipo="entrata").filter(
            Q(voce__descrizione__icontains="5 per mille")
            | Q(voce__padre__descrizione__icontains="5 per mille")
        )  # fmt: skip
        if self.instance.movimento_id:
            incassi = incassi | Movimento.objects.filter(pk=self.instance.movimento_id)
        self.fields["movimento"].queryset = incassi.select_related("esercizio").order_by("-data")
        self.fields[
            "movimento"
        ].help_text = "Le entrate di prima nota nella voce «Entrate del 5 per mille»."
        self.fields["delibera"].queryset = Delibera.objects.filter(esito="approvata")
        if not moduli.attivo("progetti"):
            del self.fields["progetto"]


class RelazioneForm(StileMixin, forms.Form):
    generale = forms.CharField(
        label="Introduzione", required=False, widget=forms.Textarea(attrs={"rows": 3}),
        help_text="Attività dell'ente e come il contributo le ha sostenute.",
    )  # fmt: skip
    accantonamento = forms.CharField(
        label="Accantonamento", required=False, widget=forms.Textarea(attrs={"rows": 2}),
        help_text="Progetto, tempi e stato di avanzamento della quota accantonata.",
    )  # fmt: skip

    def __init__(self, *args, contributo, **kwargs):
        super().__init__(*args, **kwargs)
        self.contributo = contributo
        for k, etichetta in MACROVOCI:
            self.fields[f"m_{k}"] = forms.CharField(
                label=etichetta, required=False, help_text=DOMANDE[k],
                initial=contributo.relazione.get(k, ""),
                widget=forms.Textarea(attrs={"rows": 2}),
            )  # fmt: skip
        self.fields["generale"].initial = contributo.relazione_generale
        self.fields["accantonamento"].initial = contributo.relazione_accantonamento
