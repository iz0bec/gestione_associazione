# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Filtri del registro di protocollo
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

import re

import django_filters
from django import forms
from django.db.models import Q
from django.http import QueryDict

from apps.anagrafica.forms import CampoData

from .models import Classificazione, DocumentoFascicolo, Fascicolo, Protocollo


class ProtocolloFilter(django_filters.FilterSet):
    q = django_filters.CharFilter(method="filtra_testo", label="Cerca")
    direzione = django_filters.ChoiceFilter(
        choices=Protocollo.Direzione.choices, empty_label="Tutte le direzioni"
    )
    anno = django_filters.NumberFilter(label="Anno")
    classificazione = django_filters.ModelChoiceFilter(
        queryset=Classificazione.objects.all(), empty_label="Ogni classificazione"
    )
    dal = django_filters.DateFilter(
        field_name="registrato_il", lookup_expr="date__gte", label="Dal", widget=CampoData
    )
    al = django_filters.DateFilter(
        field_name="registrato_il", lookup_expr="date__lte", label="Al", widget=CampoData
    )
    stato = django_filters.ChoiceFilter(
        choices=[("validi", "Validi"), ("annullati", "Annullati")],
        method="filtra_stato",
        empty_label="Tutti gli stati",
    )
    fascicolo = django_filters.ModelChoiceFilter(
        field_name="fascicoli", queryset=Fascicolo.objects.none(), empty_label="Ogni fascicolo"
    )
    archivio = django_filters.ChoiceFilter(
        choices=[("deposito", "Solo l'archivio di deposito"), ("tutto", "Anche il deposito")],
        method="filtra_archivio",
        empty_label="Archivio corrente",
    )

    class Meta:
        model = Protocollo
        fields = ["q", "direzione", "anno", "classificazione", "dal", "al", "stato", "fascicolo",
                  "archivio"]  # fmt: skip

    def filter_queryset(self, queryset):
        queryset = super().filter_queryset(queryset)
        dati = self.form.cleaned_data
        # per numero o per fascicolo si cerca ovunque; altrimenti solo l'archivio corrente
        if not dati.get("archivio") and not dati.get("fascicolo") and not _e_numero(dati.get("q")):
            queryset = queryset.exclude(_solo_deposito())
        return queryset

    def filtra_archivio(self, queryset, name, value):
        return queryset.filter(_solo_deposito()) if value == "deposito" else queryset

    def __init__(self, data=None, *args, **kwargs):
        # sempre «legato»: senza parametri vale comunque il filtro dell'archivio corrente
        super().__init__(data if data is not None else QueryDict(), *args, **kwargs)
        for campo in self.form.fields.values():
            classe = "form-select" if isinstance(campo.widget, forms.Select) else "form-control"
            campo.widget.attrs["class"] = classe
        self.form.fields["q"].widget.attrs.update(
            {"placeholder": "Numero, oggetto, mittente, destinatario...", "type": "search"}
        )
        self.form.fields["anno"].widget.attrs.update({"placeholder": "Anno", "min": 1900})
        fascicoli = Fascicolo.objects.select_related("classificazione")
        if self.request is not None:
            fascicoli = fascicoli.visibili_a(self.request.user)
        self.filters["fascicolo"].queryset = fascicoli
        self.form.fields["fascicolo"].queryset = fascicoli
        self.form.fields["fascicolo"].label_from_instance = lambda f: (
            f"{f.segnatura} - {f.oggetto[:50]}"
        )

    def filtra_testo(self, queryset, name, value):
        m = re.fullmatch(r"\s*(?:(\d{4})\s*-\s*)?0*(\d{1,7})\s*", value)
        if m:
            numero = Q(numero=int(m[2]))
            if m[1]:
                numero &= Q(anno=int(m[1]))
            # un numero cerca il protocollo, ma anche i testi che lo contengono
            return queryset.filter(numero | Q(oggetto__icontains=value.strip())).distinct()
        for parola in value.split():
            queryset = queryset.filter(
                Q(oggetto__icontains=parola)
                | Q(corrispondenti__descrizione__icontains=parola)
                | Q(corrispondenti__indirizzo__icontains=parola)
                | Q(riferimento_mittente__icontains=parola)
                | Q(note__icontains=parola)
                | Q(testo__icontains=parola)
            )
        return queryset.distinct()

    def filtra_stato(self, queryset, name, value):
        return queryset.filter(annullato=(value == "annullati"))


_RE_NUMERO = re.compile(r"\s*(?:(\d{4})\s*-\s*)?0*(\d{1,7})\s*")


def _e_numero(valore):
    return bool(valore) and _RE_NUMERO.fullmatch(valore) is not None


def _solo_deposito():
    """Protocolli che stanno solo in fascicoli versati nell'archivio di deposito."""
    in_deposito = DocumentoFascicolo.objects.filter(fascicolo__versamento__isnull=False)
    correnti = DocumentoFascicolo.objects.filter(fascicolo__versamento__isnull=True)
    return Q(pk__in=in_deposito.values("protocollo")) & ~Q(pk__in=correnti.values("protocollo"))


class FascicoloFilter(django_filters.FilterSet):
    q = django_filters.CharFilter(method="filtra_testo", label="Cerca")
    classificazione = django_filters.ModelChoiceFilter(
        queryset=Classificazione.objects.all(), empty_label="Ogni voce del titolario"
    )
    anno = django_filters.NumberFilter(label="Anno")
    stato = django_filters.ChoiceFilter(
        choices=[
            ("aperti", "Aperti"),
            ("chiusi", "Chiusi"),
            ("deposito", "Archivio di deposito"),
            ("tutti", "Tutti, anche il deposito"),
        ],  # fmt: skip
        method="filtra_stato",
        empty_label="Archivio corrente",
    )

    class Meta:
        model = Fascicolo
        fields = ["q", "classificazione", "anno", "stato"]

    def __init__(self, data=None, *args, **kwargs):
        # sempre «legato»: senza parametri vale comunque il filtro dell'archivio corrente
        super().__init__(data if data is not None else QueryDict(), *args, **kwargs)
        for campo in self.form.fields.values():
            classe = "form-select" if isinstance(campo.widget, forms.Select) else "form-control"
            campo.widget.attrs["class"] = classe
        self.form.fields["q"].widget.attrs.update(
            {"placeholder": "Numero (01.02/2026/3), oggetto, protocollo...", "type": "search"}
        )
        self.form.fields["anno"].widget.attrs.update({"placeholder": "Anno", "min": 1900})

    def filtra_testo(self, queryset, name, value):
        m = re.fullmatch(r"\s*(\S+?)/(\d{4})/(\d+)\s*", value)
        if m:  # numero del fascicolo
            return queryset.filter(classificazione__codice=m[1], anno=int(m[2]), numero=int(m[3]))
        for parola in value.split():
            queryset = queryset.filter(
                Q(oggetto__icontains=parola)
                | Q(descrizione__icontains=parola)
                | Q(protocolli__oggetto__icontains=parola)
                | Q(protocolli__corrispondenti__descrizione__icontains=parola)
            )
        return queryset.distinct()

    def filter_queryset(self, queryset):
        queryset = super().filter_queryset(queryset)
        stato = self.form.cleaned_data.get("stato")
        cerca = self.form.cleaned_data.get("q") or ""
        if stato not in ("deposito", "tutti") and not re.fullmatch(r"\s*\S+?/\d{4}/\d+\s*", cerca):
            queryset = queryset.correnti()
        return queryset

    def filtra_stato(self, queryset, name, value):
        if value == "deposito":
            return queryset.in_deposito()
        if value == "tutti":
            return queryset
        return queryset.filter(chiuso_il__isnull=(value == "aperti"))
