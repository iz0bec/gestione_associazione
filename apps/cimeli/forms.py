# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Moduli dei cimeli: scheda storica e foto
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

from django import forms

from apps.anagrafica.forms import CampoData
from apps.core.forms import StileMixin

from .models import FotoCimelio, SchedaCimelio


class SchedaCimelioForm(StileMixin, forms.ModelForm):
    class Meta:
        model = SchedaCimelio
        fields = [
            "datazione", "anno", "autore", "autore_vivente", "appartenuto_a", "storia",
            "iscrizioni", "materiali", "dimensioni", "stato_conservazione",
            "tutela", "tutela_estremi", "tutela_data",
            "arma", "arma_estremi", "arma_custodia", "catalogo",
        ]  # fmt: skip
        widgets = {
            "storia": forms.Textarea(attrs={"rows": 5}),
            "iscrizioni": forms.Textarea(attrs={"rows": 2}),
            "stato_conservazione": forms.Textarea(attrs={"rows": 2}),
            "tutela_data": CampoData,
        }

    def clean(self):
        dati = super().clean()
        if dati.get("arma") and not (dati.get("arma_estremi") or "").strip():
            self.add_error(
                "arma_estremi",
                "Per un'arma indicare gli estremi della denuncia o del certificato di "
                "disattivazione (se mancano, scrivere «da regolarizzare»).",
            )
        T = SchedaCimelio.Tutela
        if (
            dati.get("tutela") in (T.DICHIARATO, T.ESCLUSO, T.IN_CORSO)
            and not (dati.get("tutela_estremi") or "").strip()
        ):
            self.add_error("tutela_estremi", "Indicare protocollo o provvedimento.")
        return dati


class FotoCimelioForm(StileMixin, forms.ModelForm):
    file = forms.ImageField(
        label="Foto", help_text="JPEG o PNG: ridimensionata e privata dei dati di posizione."
    )

    class Meta:
        model = FotoCimelio
        fields = ["didascalia", "pubblica"]
