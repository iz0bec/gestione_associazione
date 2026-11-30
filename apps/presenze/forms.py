# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Moduli delle presenze: timbratura dal banco, correzione, badge, postazioni,
# *              impostazioni
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

from django import forms
from django.utils import timezone

from apps.anagrafica.models import Soggetto
from apps.core.forms import StileMixin
from apps.eventi.forms import CampoDataOra

from .models import Impostazioni, Postazione


def _persone():
    return Soggetto.objects.attivi().filter(tipo=Soggetto.Tipo.PERSONA).order_by("cognome", "nome")


class TimbraturaForm(StileMixin, forms.Form):
    soggetto = forms.ModelChoiceField(label="Persona", queryset=None)
    verso = forms.ChoiceField(
        choices=[("", "Automatico"), ("entrata", "Entrata"), ("uscita", "Uscita")], required=False
    )
    momento = forms.DateTimeField(label="Quando", widget=CampoDataOra)
    postazione = forms.ModelChoiceField(queryset=None, required=False,
                                        empty_label="— banco della segreteria —")  # fmt: skip

    def __init__(self, *args, postazioni, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["soggetto"].queryset = _persone()
        self.fields["postazione"].queryset = postazioni
        self.fields["momento"].initial = timezone.localtime().replace(second=0, microsecond=0)

    def clean_momento(self):
        m = self.cleaned_data["momento"]
        if m > timezone.now() + timezone.timedelta(minutes=5):
            raise forms.ValidationError("Le timbrature si registrano a cose fatte.")
        return m


class CorrezioneForm(StileMixin, forms.Form):
    entrata = forms.DateTimeField(widget=CampoDataOra)
    uscita = forms.DateTimeField(widget=CampoDataOra)
    nota = forms.CharField(max_length=255, required=False,
                           help_text="Es. «dimenticato di timbrare l'uscita».")  # fmt: skip


class BadgeForm(StileMixin, forms.Form):
    codice = forms.CharField(max_length=64, help_text="Si può leggere col lettore collegato al "
                             "computer: si comporta come una tastiera.")  # fmt: skip
    soggetto = forms.ModelChoiceField(label="Persona", queryset=None)
    descrizione = forms.CharField(max_length=120, required=False)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["soggetto"].queryset = _persone()


class PostazioneForm(StileMixin, forms.ModelForm):
    class Meta:
        model = Postazione
        fields = ["nome", "codice", "luogo", "sezione", "modo", "cliente_api", "attiva"]

    def __init__(self, *args, sezioni, tutte=False, **kwargs):
        super().__init__(*args, **kwargs)
        from apps.api.models import ClienteApi

        self.fields["sezione"].queryset = sezioni
        # «tutta la federazione» solo per chi non è limitato ad alcune sezioni
        self.fields["sezione"].required = not tutte
        self.fields["sezione"].empty_label = "Tutta la federazione" if tutte else None
        self.fields["cliente_api"].queryset = ClienteApi.objects.filter(
            ambiti__contains=["presenze:lettori"]
        ).exclude(stato=ClienteApi.Stato.REVOCATA)


class ImpostazioniForm(StileMixin, forms.ModelForm):
    class Meta:
        model = Impostazioni
        fields = ["ore_automatiche", "durata_massima", "anticipo_servizio", "tessera_come_badge",
                  "nome_al_lettore"]  # fmt: skip
