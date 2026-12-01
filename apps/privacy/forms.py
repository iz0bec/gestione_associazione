# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Moduli della privacy: richiesta di un interessato, violazione dei dati
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

from django import forms

from apps.anagrafica.forms import CampoData
from apps.core.forms import StileMixin
from apps.eventi.forms import CampoDataOra

from .models import RichiestaInteressato, Violazione


class RichiestaForm(StileMixin, forms.ModelForm):
    class Meta:
        model = RichiestaInteressato
        fields = [
            "ricevuta_il",
            "richiedente",
            "soggetto",
            "diritto",
            "canale",
            "protocollo",
            "descrizione",
            "scadenza",
            "proroga",
            "evasa_il",
            "esito",
            "risposta",
            "protocollo_risposta",
        ]
        widgets = {
            "ricevuta_il": CampoData,
            "scadenza": CampoData,
            "evasa_il": CampoData,
            "descrizione": forms.Textarea(attrs={"rows": 3}),
            "risposta": forms.Textarea(attrs={"rows": 3}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["scadenza"].required = False
        self.fields["scadenza"].help_text = (
            "Vuota: un mese dalla ricezione. " + self.fields["scadenza"].help_text
        )

    def clean(self):
        d = super().clean()
        if d.get("evasa_il") and not d.get("esito"):
            self.add_error("esito", "Con la data della risposta serve l'esito.")
        return d


class ViolazioneForm(StileMixin, forms.ModelForm):
    class Meta:
        model = Violazione
        fields = [
            "scoperta_il",
            "avvenuta",
            "descrizione",
            "riservatezza",
            "integrita",
            "disponibilita",
            "dati",
            "interessati",
            "conseguenze",
            "rischio",
            "misure",
            "notificata_il",
            "motivo_non_notifica",
            "comunicata_il",
            "chiusa_il",
        ]
        widgets = {
            "scoperta_il": CampoDataOra,
            "notificata_il": CampoDataOra,
            "comunicata_il": CampoData,
            "chiusa_il": CampoData,
            **{
                k: forms.Textarea(attrs={"rows": 3})
                for k in ("descrizione", "dati", "conseguenze", "misure", "motivo_non_notifica")
            },
        }

    def clean(self):
        d = super().clean()
        if d.get("rischio") == Violazione.Rischio.IMPROBABILE and not d.get("motivo_non_notifica"):
            self.add_error(
                "motivo_non_notifica", "Va scritto perché la violazione non si notifica."
            )
        return d
