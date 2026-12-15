# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Moduli del servizio civile: progetto e operatore volontario
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

from django import forms
from django.contrib.auth import get_user_model

from apps.anagrafica.forms import CampoData
from apps.anagrafica.models import Soggetto
from apps.core.forms import StileMixin

from .models import Operatore, Progetto


class ProgettoForm(StileMixin, forms.ModelForm):
    class Meta:
        model = Progetto
        fields = [
            "titolo", "codice", "ente_titolare", "settore", "sede", "dal", "al", "orario",
            "ore_settimanali", "monte_ore", "giorni_settimana", "giorni_permesso",
            "giorni_malattia", "olp_nome", "olp",
        ]  # fmt: skip
        widgets = {"dal": CampoData, "al": CampoData}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["olp"].queryset = (
            get_user_model()
            .objects.filter(is_active=True)
            .order_by("last_name", "first_name", "username")
        )

    def clean(self):
        dati = super().clean()
        if dati.get("dal") and dati.get("al") and dati["al"] <= dati["dal"]:
            self.add_error("al", "La fine deve seguire l'avvio.")
        if dati.get("orario") == Progetto.Orario.MONTE_ORE and not dati.get("monte_ore"):
            self.add_error("monte_ore", "Indicare il monte ore del progetto.")
        return dati


class OperatoreForm(StileMixin, forms.ModelForm):
    class Meta:
        model = Operatore
        fields = [
            "soggetto", "dal", "al", "stato", "interrotto_il", "motivo_interruzione",
            "minori_opportunita", "note_riservate",
        ]  # fmt: skip
        widgets = {
            "dal": CampoData, "al": CampoData, "interrotto_il": CampoData,
            "note_riservate": forms.Textarea(attrs={"rows": 3}),
        }  # fmt: skip

    def __init__(self, *args, progetto, **kwargs):
        super().__init__(*args, **kwargs)
        self.instance.progetto = progetto
        self.fields["soggetto"].queryset = (
            Soggetto.objects.attivi().filter(tipo=Soggetto.Tipo.PERSONA).order_by("cognome", "nome")
        )
        self.fields[
            "soggetto"
        ].help_text = (
            "La persona va prima inserita in anagrafica: l'operatore volontario non è un socio."
        )
        if not self.instance.pk:
            self.fields["dal"].initial = progetto.dal
            self.fields["al"].initial = progetto.al
