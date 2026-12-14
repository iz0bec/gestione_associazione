# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Moduli del volontariato: iscrizione nel registro, iscrizione di più soci, servizi,
# *              conferma delle presenze, ore, impostazioni
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

from datetime import date

from django import forms
from django.db.models import Q

from apps.anagrafica.forms import CampoData
from apps.anagrafica.models import Soggetto
from apps.core.forms import StileMixin
from apps.eventi.forms import CampoDataOra

from .models import Ambito, Impostazioni, Servizio, TipoQualifica, Volontario


def _persone():
    return Soggetto.objects.attivi().filter(tipo=Soggetto.Tipo.PERSONA).order_by("cognome", "nome")


def _ambiti():
    return Ambito.objects.filter(attivo=True)


class IscrizioneForm(StileMixin, forms.ModelForm):
    class Meta:
        model = Volontario
        fields = ["soggetto", "iscritto_il", "sezione", "ambiti", "polizza", "polizza_scadenza",
                  "note"]  # fmt: skip
        widgets = {
            "iscritto_il": CampoData, "polizza_scadenza": CampoData,
            "ambiti": forms.CheckboxSelectMultiple, "note": forms.Textarea(attrs={"rows": 2}),
        }  # fmt: skip

    def __init__(self, *args, sezioni, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["ambiti"].queryset = _ambiti()
        self.fields["sezione"].queryset = sezioni
        self.fields["sezione"].required = False
        self.fields["sezione"].help_text = "Vuoto: quella del socio, o la sezione principale."
        if self.instance.pk:
            for campo in ("soggetto", "iscritto_il", "sezione"):
                del self.fields[campo]
        else:
            self.fields["soggetto"].queryset = _persone()
            self.fields["iscritto_il"].initial = date.today()


class IscriviSociForm(StileMixin, forms.Form):
    criterio = forms.ChoiceField(
        label="Quali soci",
        choices=[("in_regola", "I soci attivi con la tessera dell'anno"),
                 ("attivi", "Tutti i soci attivi")],  # fmt: skip
        widget=forms.RadioSelect, initial="in_regola",
    )  # fmt: skip
    anno = forms.IntegerField(label="Anno della tessera", min_value=2000, max_value=2100)
    sezione = forms.ModelChoiceField(label="Sezione", queryset=None, required=False,
                                     empty_label="Tutte le sezioni")  # fmt: skip
    data = forms.DateField(label="Data di iscrizione", widget=CampoData)

    def __init__(self, *args, sezioni, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["sezione"].queryset = sezioni
        self.fields["anno"].initial = date.today().year
        self.fields["data"].initial = date.today()


class CessazioneForm(StileMixin, forms.Form):
    data = forms.DateField(label="Data di cessazione", widget=CampoData, initial=date.today)
    motivo = forms.CharField(label="Motivo", max_length=255, required=False)


class ServizioForm(StileMixin, forms.ModelForm):
    class Meta:
        model = Servizio
        fields = ["titolo", "ambito", "sezione", "inizio", "fine", "luogo", "posti", "descrizione",
                  "qualifiche_richieste", "aperto_area", "evento", "protocollo_invito",
                  "ore_viaggio"]  # fmt: skip
        widgets = {"inizio": CampoDataOra, "fine": CampoDataOra,
                   "descrizione": forms.Textarea(attrs={"rows": 3}),
                   "qualifiche_richieste": forms.CheckboxSelectMultiple}  # fmt: skip

    def __init__(self, *args, sezioni, utente=None, **kwargs):
        super().__init__(*args, **kwargs)
        from apps.eventi.models import Evento
        from apps.protocollo.models import Protocollo

        protocolli = Protocollo.objects.validi().filter(
            direzione=Protocollo.Direzione.ENTRATA, anno__gte=date.today().year - 1
        )
        if utente is not None:
            protocolli = protocolli.visibili_a(utente)
        attuale = self.instance.protocollo_invito_id
        if attuale:
            protocolli = protocolli | Protocollo.objects.filter(pk=attuale)
        self.fields["protocollo_invito"].queryset = protocolli.order_by("-anno", "-numero")
        self.fields["ore_viaggio"].widget.attrs["step"] = "0.25"

        self.fields["ambito"].queryset = _ambiti()
        attuali = self.instance.qualifiche_richieste.all() if self.instance.pk else []
        self.fields["qualifiche_richieste"].queryset = TipoQualifica.objects.filter(
            Q(attivo=True) | Q(pk__in=[t.pk for t in attuali])
        )
        self.fields["sezione"].queryset = sezioni
        self.fields["evento"].queryset = Evento.objects.filter(annullato=False).order_by("-inizio")
        self.fields["evento"].help_text = "Facoltativo: l'evento dell'associazione a cui serve."


class OreForm(StileMixin, forms.Form):
    soggetto = forms.ModelChoiceField(label="Volontario", queryset=None)
    data = forms.DateField(widget=CampoData, initial=date.today)
    ore = forms.DecimalField(min_value=0.25, max_value=24, decimal_places=2,
                             widget=forms.NumberInput(attrs={"step": "0.25"}))  # fmt: skip
    ambito = forms.ModelChoiceField(queryset=None, required=False)
    descrizione = forms.CharField(label="Attività svolta", max_length=255)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["soggetto"].queryset = _persone()
        self.fields["ambito"].queryset = _ambiti()

    def clean_data(self):
        d = self.cleaned_data["data"]
        if d > date.today():
            raise forms.ValidationError("Le ore si registrano a cose fatte.")
        return d


class AggiungiPersonaForm(StileMixin, forms.Form):
    soggetto = forms.ModelChoiceField(label="Persona", queryset=None)

    def __init__(self, *args, escludi=(), **kwargs):
        super().__init__(*args, **kwargs)
        attivi = Volontario.objects.attivi().values("soggetto")
        self.fields["soggetto"].queryset = (
            _persone().filter(_in_turno(attivi)).exclude(pk__in=escludi)
        )


def _in_turno(attivi):
    """Volontari del registro e soci attivi: chi si può mettere in un turno."""
    from django.db.models import Q

    return Q(pk__in=attivi) | Q(socio__stato="attivo")


class ImpostazioniForm(StileMixin, forms.ModelForm):
    ambiti = forms.CharField(
        label="Ambiti di attività", required=False, widget=forms.Textarea(attrs={"rows": 5}),
        help_text="Uno per riga (es. Presidi ai monumenti, Cerimonie, Segreteria, Biblioteca). "
        "Togliendo una riga l'ambito non si propone più, ma resta nei dati già registrati.",
    )  # fmt: skip

    class Meta:
        model = Impostazioni
        fields = ["soci_assicurati", "polizza_soci", "iscrizione_automatica",
                  "turni_area_personale", "avvisa_volontari_qualifiche",
                  "tariffa_oraria"]  # fmt: skip
        widgets = {"iscrizione_automatica": forms.RadioSelect}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["ambiti"].initial = "\n".join(a.nome for a in _ambiti())


# --- qualifiche ----------------------------------------------------------------------------------

ACCETTA_ATTESTATO = "application/pdf,image/*"


class TipoQualificaForm(StileMixin, forms.ModelForm):
    class Meta:
        model = TipoQualifica
        fields = ["nome", "descrizione", "validita_mesi", "preavviso_giorni", "ente_abituale",
                  "ordine", "attivo"]  # fmt: skip


class QualificaForm(StileMixin, forms.Form):
    """Nuova qualifica (o rinnovo) e correzione di una registrata."""

    tipo = forms.ModelChoiceField(queryset=TipoQualifica.objects.none(), label="Qualifica")
    conseguita_il = forms.DateField(label="Conseguita il", widget=CampoData)
    scadenza = forms.DateField(
        required=False, widget=CampoData,
        help_text="Vuota: calcolata dalla validità del tipo (o senza scadenza).",
    )  # fmt: skip
    ente = forms.CharField(label="Ente rilasciante", max_length=200, required=False)
    numero_attestato = forms.CharField(label="Numero dell'attestato", max_length=100,
                                       required=False)  # fmt: skip
    file = forms.FileField(
        label="Attestato", required=False, help_text="PDF o immagine dell'attestato.",
        widget=forms.FileInput(attrs={"accept": ACCETTA_ATTESTATO}),
    )  # fmt: skip
    note = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 2}))

    def __init__(self, *args, modifica=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["tipo"].queryset = TipoQualifica.objects.filter(attivo=True)
        if modifica:  # il tipo non cambia: per un'altra qualifica se ne registra una nuova
            del self.fields["tipo"]
            self.fields["file"].label = "Sostituisci l'attestato"


class RifiutoQualificaForm(forms.Form):
    motivo = forms.CharField(max_length=255)


class PropostaQualificaForm(StileMixin, forms.Form):
    """Dall'area personale: il volontario carica il proprio attestato, la segreteria approva."""

    tipo = forms.ModelChoiceField(queryset=TipoQualifica.objects.none(), label="Qualifica")
    conseguita_il = forms.DateField(label="Conseguita il", widget=CampoData)
    ente = forms.CharField(label="Ente rilasciante", max_length=200, required=False)
    numero_attestato = forms.CharField(label="Numero dell'attestato", max_length=100,
                                       required=False)  # fmt: skip
    file = forms.FileField(
        label="Attestato (PDF o foto)", widget=forms.FileInput(attrs={"accept": ACCETTA_ATTESTATO})
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["tipo"].queryset = TipoQualifica.objects.filter(attivo=True)
