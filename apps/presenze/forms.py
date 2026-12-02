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

from apps.anagrafica.forms import CampoData
from apps.anagrafica.models import Soggetto
from apps.core.forms import StileMixin
from apps.eventi.forms import CampoDataOra

from .models import Impostazioni, Postazione


def _persone():
    return Soggetto.objects.attivi().filter(tipo=Soggetto.Tipo.PERSONA).order_by("cognome", "nome")


class TimbraturaForm(StileMixin, forms.Form):
    codice = forms.CharField(
        label="Badge, tessera o QR", max_length=255, required=False,
        help_text="Numero del badge o della tessera («2026-001234»), o il QR letto con la webcam.",
    )  # fmt: skip
    soggetto = forms.ModelChoiceField(label="Persona", queryset=None, required=False,
                                      help_text="In alternativa al codice.")  # fmt: skip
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

    def clean(self):
        dati = super().clean()
        codice = (dati.get("codice") or "").strip()
        if codice:
            from .servizi import soggetto_da_codice

            persona = soggetto_da_codice(codice)
            if persona is None:
                self.add_error("codice", "Codice non riconosciuto: nessun badge o tessera valida.")
            elif dati.get("soggetto") and dati["soggetto"] != persona:
                self.add_error("soggetto", f"Il codice è di {persona.nome_completo}.")
            else:
                dati["soggetto"] = persona
        elif not dati.get("soggetto"):
            self.add_error("soggetto", "Indica la persona o il codice del badge.")
        return dati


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


class RegistroForm(StileMixin, forms.Form):
    FORMATI = [("cronologico", "Cronologico (giorno per giorno)"), ("persona", "Per persona"),
               ("griglia", "Griglia del mese (persone × giorni)")]  # fmt: skip
    dal = forms.DateField(widget=CampoData)
    al = forms.DateField(widget=CampoData)
    formato = forms.ChoiceField(choices=FORMATI, initial="cronologico")
    sezione = forms.ModelChoiceField(queryset=None, required=False, empty_label="Tutte le sezioni")
    postazione = forms.ModelChoiceField(queryset=None, required=False,
                                        empty_label="Tutte le postazioni")  # fmt: skip
    soggetto = forms.ModelChoiceField(label="Persona", queryset=None, required=False,
                                      empty_label="Tutte le persone")  # fmt: skip
    servizio = forms.ModelChoiceField(queryset=None, required=False, empty_label="Tutti")

    def __init__(self, *args, sezioni, postazioni, **kwargs):
        super().__init__(*args, **kwargs)
        from apps.volontariato.models import Servizio

        self.fields["sezione"].queryset = sezioni
        self.fields["postazione"].queryset = postazioni
        self.fields["soggetto"].queryset = (
            Soggetto.objects.filter(presenze__isnull=False).distinct().order_by("cognome", "nome")
        )
        self.fields["servizio"].queryset = (
            Servizio.objects.filter(presenze__isnull=False).distinct().order_by("-inizio")
        )

    def clean(self):
        d = super().clean()
        if d.get("dal") and d.get("al"):
            if d["al"] < d["dal"]:
                raise forms.ValidationError("La data finale viene prima di quella iniziale.")
            if (d["al"] - d["dal"]).days > 366:
                raise forms.ValidationError("Al massimo un anno per volta.")
            if d.get("formato") == "griglia" and (d["dal"].year, d["dal"].month) != (
                d["al"].year,
                d["al"].month,
            ):
                raise forms.ValidationError(
                    "La griglia vale per un mese: scegli date dello stesso mese."
                )
        return d


class StampaBadgeForm(StileMixin, forms.Form):
    anno = forms.IntegerField(label="Anno della tessera", min_value=2000, max_value=2100)
    sezione = forms.ModelChoiceField(
        queryset=None, required=False, empty_label="Tutte le mie sezioni"
    )
    modo = forms.ChoiceField(label="Stampa", widget=forms.RadioSelect)
    sposta_x = forms.DecimalField(
        label="Correzione orizzontale (mm)", required=False, initial=0, max_digits=4,
        decimal_places=1, min_value=-10, max_value=10,
        help_text="Solo fogli pretagliati: positivo sposta a destra. Prima prova su carta normale.",
    )  # fmt: skip
    sposta_y = forms.DecimalField(
        label="Correzione verticale (mm)", required=False, initial=0, max_digits=4,
        decimal_places=1, min_value=-10, max_value=10, help_text="Positivo sposta in basso.",
    )  # fmt: skip

    def __init__(self, *args, sezioni, **kwargs):
        from .stampa_badge import MODI

        super().__init__(*args, **kwargs)
        self.fields["sezione"].queryset = sezioni
        self.fields["modo"].choices = list(MODI.items())
        self.fields["modo"].initial = "fogli_fronte"
        self.fields["anno"].initial = timezone.localdate().year
