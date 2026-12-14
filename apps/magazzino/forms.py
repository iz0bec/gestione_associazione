# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Moduli delle scorte: luogo, articolo, carico, scarico, trasferimento o cessione,
# *              acquisto con le righe, prima nota, conta, delegato al magazzino, annullamento.
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

from datetime import date, timedelta
from decimal import Decimal

from django import forms

from apps.anagrafica.forms import CampoData
from apps.anagrafica.models import Soggetto
from apps.core.forms import StileMixin
from apps.soci import sezioni

from .models import Articolo, Delegato, Lotto, Luogo, Movimento

C = Movimento.Causale


def _persone():
    return Soggetto.objects.attivi().filter(tipo=Soggetto.Tipo.PERSONA).order_by("cognome", "nome")


class _SezioneMixin:
    """Campo «sezione»: solo con più sezioni; un utente limitato sceglie fra le sue."""

    def _prepara_sezione(self, utente):
        if not sezioni.multisezione():
            del self.fields["sezione"]
            return
        campo = self.fields["sezione"]
        campo.queryset = sezioni.sezioni_di(utente)
        campo.empty_label = "Ente (nessuna sezione)"
        campo.required = sezioni.limitato(utente)


class LuogoForm(_SezioneMixin, StileMixin, forms.ModelForm):
    class Meta:
        model = Luogo
        fields = ["sezione", "nome", "tipo", "note", "attivo"]

    def __init__(self, *args, utente, **kwargs):
        super().__init__(*args, **kwargs)
        self._prepara_sezione(utente)
        if self.instance.pk and "sezione" in self.fields:
            self.fields["sezione"].disabled = True


class ArticoloForm(_SezioneMixin, StileMixin, forms.ModelForm):
    class Meta:
        model = Articolo
        fields = ["sezione", "nome", "codice", "categoria", "unita", "scorta_minima", "lotti",
                  "note", "attivo"]  # fmt: skip
        widgets = {"note": forms.Textarea(attrs={"rows": 2})}

    def __init__(self, *args, utente, **kwargs):
        super().__init__(*args, **kwargs)
        self._prepara_sezione(utente)
        if self.instance.pk and "sezione" in self.fields:
            self.fields["sezione"].disabled = True  # i movimenti restano nella sezione


def _luoghi(articolo):
    return Luogo.objects.filter(sezione=articolo.sezione, attivo=True)


class _MovimentoBase(StileMixin, forms.Form):
    luogo = forms.ModelChoiceField(queryset=None)
    quantita = forms.DecimalField(
        label="Quantità", min_value=Decimal("0.001"), max_digits=12, decimal_places=3
    )
    data = forms.DateField(widget=CampoData, initial=date.today)

    def __init__(self, *args, articolo, **kwargs):
        super().__init__(*args, **kwargs)
        self.articolo = articolo
        self.fields["luogo"].queryset = _luoghi(articolo)
        self.fields["quantita"].label = f"Quantità ({articolo.unita})"


class CaricoForm(_MovimentoBase):
    causale = forms.ChoiceField(choices=[(c.value, c.label) for c in (C.INIZIALE, C.DONAZIONE)],
                                widget=forms.RadioSelect, initial=C.INIZIALE)  # fmt: skip
    lotto = forms.CharField(max_length=60, required=False)
    scadenza = forms.DateField(widget=CampoData, required=False)
    costo_unitario = forms.DecimalField(
        label="Valore unitario (€)", required=False, min_value=0, decimal_places=4,
        help_text="Facoltativo: prezzo pagato o valore stimato della donazione, IVA compresa. Per "
        "gli acquisti usare «Nuovo acquisto», che propone anche la prima nota.",
    )  # fmt: skip
    soggetto = forms.ModelChoiceField(label="Donatore (dall'anagrafica)", queryset=None,
                                      required=False)  # fmt: skip
    controparte_testo = forms.CharField(label="Donatore o provenienza", max_length=200,
                                        required=False)  # fmt: skip
    motivo = forms.CharField(label="Note", max_length=255, required=False)
    field_order = ["causale", "luogo", "quantita", "data", "lotto", "scadenza", "costo_unitario"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        tutti = Soggetto.objects.attivi()
        self.fields["soggetto"].queryset = tutti.order_by("cognome", "nome", "denominazione")
        if not self.articolo.lotti:
            del self.fields["lotto"], self.fields["scadenza"]
        else:
            self.fields["lotto"].required = True


class ScaricoForm(_MovimentoBase):
    causale = forms.ChoiceField(choices=[(c.value, c.label) for c in [
        C.CONSUMO, C.SERVIZIO, C.EVENTO, C.PERSONA, C.SCADUTO, C.DANNEGGIATO, C.SMARRITO]],
        initial=C.CONSUMO)  # fmt: skip
    lotto = forms.ModelChoiceField(queryset=None, required=False,
                                   empty_label="Prima quello che scade prima")  # fmt: skip
    soggetto = forms.ModelChoiceField(label="Persona", queryset=None, required=False,
                                      help_text="Obbligatoria per il materiale dato a una "
                                      "persona.")  # fmt: skip
    servizio = forms.ModelChoiceField(queryset=None, required=False)
    evento = forms.ModelChoiceField(queryset=None, required=False)
    progetto = forms.ModelChoiceField(queryset=None, required=False)
    motivo = forms.CharField(
        max_length=255, required=False,
        help_text="Obbligatorio per il materiale dato a una persona.",
    )  # fmt: skip
    field_order = ["causale", "luogo", "quantita", "data", "lotto", "soggetto", "servizio",
                   "evento", "progetto", "motivo"]  # fmt: skip

    def __init__(self, *args, **kwargs):
        from apps.eventi.models import Evento
        from apps.progetti.models import Progetto
        from apps.volontariato.models import Servizio

        super().__init__(*args, **kwargs)
        if self.articolo.lotti:
            self.fields["lotto"].queryset = Lotto.objects.filter(articolo=self.articolo)
        else:
            del self.fields["lotto"]
        self.fields["soggetto"].queryset = _persone()
        recenti = date.today() - timedelta(days=120)
        self.fields["servizio"].queryset = Servizio.objects.filter(
            inizio__date__gte=recenti).order_by("-inizio")  # fmt: skip
        self.fields["evento"].queryset = Evento.objects.filter(
            inizio__date__gte=recenti).order_by("-inizio")  # fmt: skip
        self.fields["progetto"].queryset = Progetto.objects.order_by("-pk")

    def clean(self):
        dati = super().clean()
        causale = dati.get("causale")
        if causale == C.PERSONA:
            if not dati.get("soggetto"):
                self.add_error("soggetto", "Indicare la persona.")
            if not (dati.get("motivo") or "").strip():
                self.add_error("motivo", "Indicare il motivo.")
        if causale == C.SERVIZIO and not dati.get("servizio"):
            self.add_error("servizio", "Indicare il servizio.")
        if causale == C.EVENTO and not dati.get("evento"):
            self.add_error("evento", "Indicare l'evento.")
        return dati


class TrasferimentoForm(StileMixin, forms.Form):
    da = forms.ModelChoiceField(label="Da", queryset=None)
    a = forms.ModelChoiceField(label="A", queryset=None,
                               help_text="Un luogo di un'altra sezione è una cessione: lo scarico "
                               "qui e il carico là sono registrati insieme.")  # fmt: skip
    quantita = forms.DecimalField(
        label="Quantità", min_value=Decimal("0.001"), max_digits=12, decimal_places=3
    )
    data = forms.DateField(widget=CampoData, initial=date.today)
    lotto = forms.ModelChoiceField(queryset=None, required=False,
                                   empty_label="Prima quello che scade prima")  # fmt: skip
    motivo = forms.CharField(max_length=255, required=False)

    def __init__(self, *args, articolo, utente, **kwargs):
        super().__init__(*args, **kwargs)
        self.articolo = articolo
        self.fields["da"].queryset = _luoghi(articolo)
        a = Luogo.objects.filter(attivo=True).select_related("sezione")
        self.fields["a"].queryset = (sezioni.filtra(a, utente) if sezioni.limitato(utente)
                                     else a).order_by("sezione__nome", "nome")  # fmt: skip
        self.fields["a"].label_from_instance = lambda lu: (
            f"{lu.sezione} · {lu}" if lu.sezione_id != articolo.sezione_id else str(lu)
        )
        self.fields["quantita"].label = f"Quantità ({articolo.unita})"
        if articolo.lotti:
            self.fields["lotto"].queryset = Lotto.objects.filter(articolo=articolo)
        else:
            del self.fields["lotto"]


class AcquistoForm(_SezioneMixin, StileMixin, forms.Form):
    sezione = forms.ModelChoiceField(queryset=None, required=False)
    data = forms.DateField(widget=CampoData, initial=date.today)
    fornitore = forms.ModelChoiceField(label="Fornitore (dall'anagrafica)", queryset=None,
                                       required=False)  # fmt: skip
    fornitore_testo = forms.CharField(label="Fornitore", max_length=200, required=False,
                                      help_text="Se non è in anagrafica.")  # fmt: skip
    documento = forms.CharField(max_length=100, required=False,
                                help_text="Es. fattura n. 12/2026, scontrino.")  # fmt: skip
    note = forms.CharField(max_length=255, required=False)

    def __init__(self, *args, utente, **kwargs):
        super().__init__(*args, **kwargs)
        self._prepara_sezione(utente)
        self.fields["fornitore"].queryset = Soggetto.objects.attivi().order_by(
            "denominazione", "cognome", "nome")  # fmt: skip

    def clean(self):
        dati = super().clean()
        if not dati.get("fornitore") and not (dati.get("fornitore_testo") or "").strip():
            self.add_error("fornitore_testo", "Indicare il fornitore.")
        elif dati.get("fornitore") and not dati.get("fornitore_testo"):
            dati["fornitore_testo"] = dati["fornitore"].intestazione
        return dati


class RigaAcquistoForm(StileMixin, forms.Form):
    articolo = forms.ModelChoiceField(queryset=None, required=False)
    luogo = forms.ModelChoiceField(queryset=None, required=False)
    quantita = forms.DecimalField(
        label="Quantità",
        min_value=Decimal("0.001"),
        max_digits=12,
        decimal_places=3,
        required=False,
    )
    costo_unitario = forms.DecimalField(label="Prezzo unitario (€, IVA compresa)", min_value=0,
                                        decimal_places=4, required=False)  # fmt: skip
    lotto = forms.CharField(max_length=60, required=False, help_text="Solo per gli articoli con "
                            "i lotti.")  # fmt: skip
    scadenza = forms.DateField(widget=CampoData, required=False)

    def __init__(self, *args, articoli, luoghi, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["articolo"].queryset = articoli
        self.fields["luogo"].queryset = luoghi
        self.fields["luogo"].label_from_instance = lambda lu: (
            f"{lu.sezione} · {lu}" if lu.sezione_id else str(lu))  # fmt: skip
        self.fields["articolo"].label_from_instance = lambda a: (
            f"{a.sezione} · {a} ({a.unita})" if a.sezione_id else f"{a} ({a.unita})")  # fmt: skip

    def clean(self):
        dati = super().clean()
        if not dati.get("articolo"):
            return dati
        for campo in ("luogo", "quantita", "costo_unitario"):
            if dati.get(campo) is None:
                self.add_error(campo, "Obbligatorio.")
        if dati["articolo"].lotti and not (dati.get("lotto") or "").strip():
            self.add_error("lotto", f"«{dati['articolo']}» segue i lotti: indicare il lotto.")
        return dati


class PrimaNotaForm(StileMixin, forms.Form):
    data = forms.DateField(label="Data del pagamento", widget=CampoData, initial=date.today)
    conto = forms.ModelChoiceField(queryset=None)
    voce = forms.ModelChoiceField(label="Voce del rendiconto", queryset=None)
    descrizione = forms.CharField(max_length=255, required=False)

    def __init__(self, *args, **kwargs):
        from apps.tesoreria.models import Conto, Voce

        super().__init__(*args, **kwargs)
        self.fields["conto"].queryset = Conto.objects.filter(attivo=True)
        uscite = Voce.objects.filter(attiva=True, tipo="uscita").select_related("padre")
        self.fields["voce"].queryset = uscite.order_by(
            "sezione", "numero", "padre_id", "descrizione"
        )


class AgganciaForm(StileMixin, forms.Form):
    movimento = forms.ModelChoiceField(label="Movimento di prima nota", queryset=None)

    def __init__(self, *args, acquisto, **kwargs):
        from apps.tesoreria.models import Movimento as MovimentoTesoreria

        super().__init__(*args, **kwargs)
        self.fields["movimento"].queryset = MovimentoTesoreria.objects.filter(
            annullato=False, tipo="uscita",
            data__range=(acquisto.data - timedelta(days=90), acquisto.data + timedelta(days=90)),
        ).select_related("esercizio").order_by("-data")  # fmt: skip
        self.fields["movimento"].label_from_instance = lambda m: (
            f"{m.codice} del {m.data:%d/%m/%Y} · {m.importo} € · {m.descrizione}"
        )


class ContaForm(StileMixin, forms.Form):
    data = forms.DateField(widget=CampoData, initial=date.today)
    eseguita_da = forms.CharField(label="Contato da", max_length=200)
    note = forms.CharField(widget=forms.Textarea(attrs={"rows": 2}), required=False)

    def __init__(self, *args, righe, **kwargs):
        super().__init__(*args, **kwargs)
        self.righe = righe
        for r in righe:
            nome = self.chiave(r)
            self.fields[nome] = forms.DecimalField(
                max_digits=12, decimal_places=3,
                label=f"{r['articolo']}" + (f" · lotto {r['lotto'].codice}" if r["lotto"] else ""),
                min_value=0, required=False,
            )  # fmt: skip
            r["campo"] = nome

    @staticmethod
    def chiave(r):
        return f"q_{r['articolo'].pk}_{r['lotto'].pk if r['lotto'] else 0}"

    def campi_righe(self):
        return [(r, self[r["campo"]]) for r in self.righe]

    def conteggi(self):
        return {(r["articolo"].pk, r["lotto"].pk if r["lotto"] else None):
                self.cleaned_data[r["campo"]] for r in self.righe
                if self.cleaned_data.get(r["campo"]) is not None}  # fmt: skip


class DelegatoForm(_SezioneMixin, StileMixin, forms.ModelForm):
    class Meta:
        model = Delegato
        fields = ["sezione", "soggetto", "dal", "note"]
        widgets = {"dal": CampoData}

    def __init__(self, *args, utente, **kwargs):
        super().__init__(*args, **kwargs)
        self._prepara_sezione(utente)
        self.fields["soggetto"].queryset = _persone()
        self.fields["dal"].initial = date.today()


class AnnullaForm(StileMixin, forms.Form):
    motivo = forms.CharField(label="Motivo dell'annullamento", max_length=255)
