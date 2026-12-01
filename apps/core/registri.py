# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Motore comune dei registri: ogni modulo dichiara colonne e righe (eventualmente a
# *              gruppi), il motore dà filtri di periodo e sezione, anteprima, PDF con pagine
# *              numerate, totali e firme, CSV, e traccia l'esportazione nel registro attività.
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

import csv
import io
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from django import forms

ELENCO = {}  # codice -> Definizione


@dataclass
class Colonna:
    titolo: str
    chiave: str
    allinea: str = ""  # "n" numeri a destra, "c" al centro
    sotto: str = ""  # chiave di un testo piccolo da mostrare sotto il valore (es. provenienza)


@dataclass
class Gruppo:
    titolo: str
    righe: list
    intestazione: str = ""  # testo sotto il titolo del gruppo
    totali: dict = field(default_factory=dict)


@dataclass
class Registro:
    titolo: str
    colonne: list
    righe: list = field(default_factory=list)
    gruppi: list = field(default_factory=list)  # in alternativa alle righe
    totali: dict = field(default_factory=dict)
    sottotitolo: str = ""
    note: str = ""
    firme: tuple = ("presidente",)
    orizzontale: bool = True
    evidenza: str = ""  # spiegazione delle righe evidenziate (chiave "_evidenza" nelle righe)

    def tutte(self):
        if self.gruppi:
            for g in self.gruppi:
                for r in g.righe:
                    yield g, r
        else:
            for r in self.righe:
                yield None, r

    @property
    def conteggio(self):
        return sum(1 for _ in self.tutte())


@dataclass
class Definizione:
    codice: str
    titolo: str
    modulo: str
    descrizione: str
    permesso: str
    costruisci: Callable  # (dati del modulo dei filtri, utente) -> Registro
    periodo: bool = True
    sezione: bool = False
    filtri: Callable | None = None  # utente -> {nome: campo del modulo} in più
    periodo_predefinito: str = "anno"  # "anno" | "mese"
    url: str = ""  # documento con una pagina propria (libri sociali, registro dei trattamenti)


def registra(**kw):
    d = Definizione(**kw)
    ELENCO[d.codice] = d
    return d


def disponibili(utente):
    _carica()
    return [d for d in ELENCO.values() if utente.has_perm(d.permesso)]


def _carica():
    """I registri stanno nei moduli registri.py delle app: si caricano alla prima richiesta."""
    if ELENCO:
        return
    from importlib import import_module

    from django.apps import apps

    import_module("apps.core.registri_core")
    for app in apps.get_app_configs():
        if app.name == "apps.core":
            continue
        if app.name.startswith("apps."):
            try:
                import_module(f"{app.name}.registri")
            except ModuleNotFoundError as e:
                if e.name != f"{app.name}.registri":
                    raise


def definizione(codice):
    _carica()
    return ELENCO.get(codice)


def modulo_filtri(d, utente, dati=None):
    from apps.anagrafica.forms import CampoData
    from apps.core.forms import StileMixin
    from apps.soci import sezioni

    campi = {}
    if d.periodo:
        campi["dal"] = forms.DateField(label="Dal", widget=CampoData)
        campi["al"] = forms.DateField(label="Al", widget=CampoData)
    if d.sezione:
        campi["sezione"] = forms.ModelChoiceField(
            queryset=sezioni.sezioni_di(utente), required=False, empty_label="Tutte le sezioni"
        )
    if d.filtri:
        campi.update(d.filtri(utente))

    def clean(self):
        c = forms.Form.clean(self)
        if c.get("dal") and c.get("al") and c["al"] < c["dal"]:
            raise forms.ValidationError("La data finale viene prima di quella iniziale.")
        return c

    Modulo = type("FiltriRegistro", (StileMixin, forms.Form), {**campi, "clean": clean})
    if dati is None:
        oggi = date.today()
        iniziale = (
            oggi.replace(day=1) if d.periodo_predefinito == "mese" else oggi.replace(month=1, day=1)
        )
        dati = {"dal": iniziale.isoformat(), "al": oggi.isoformat()}
        for nome, campo in campi.items():
            if nome not in dati and campo.initial is not None:
                dati[nome] = campo.initial() if callable(campo.initial) else campo.initial
    return Modulo(dati)


def descrizione_filtri(modulo):
    parti = []
    c = modulo.cleaned_data
    if c.get("dal") and c.get("al"):
        parti.append(f"dal {c['dal']:%d/%m/%Y} al {c['al']:%d/%m/%Y}")
    for nome, campo in modulo.fields.items():
        if nome in ("dal", "al"):
            continue
        v = c.get(nome)
        if v in (None, "", False):
            continue
        if isinstance(campo, forms.ChoiceField) and not isinstance(campo, forms.ModelChoiceField):
            v = dict(campo.choices).get(v, v)
        parti.append(f"{campo.label.lower() if campo.label else nome}: {'sì' if v is True else v}")
    return " · ".join(parti)


def testo(v):
    if v is None:
        return ""
    if isinstance(v, bool):
        return "sì" if v else "no"
    if isinstance(v, Decimal):
        return f"{v:.2f}".replace(".", ",")
    if hasattr(v, "strftime"):
        return v.strftime("%d/%m/%Y %H:%M") if hasattr(v, "hour") else v.strftime("%d/%m/%Y")
    return str(v)


def csv_di(registro):
    out = io.StringIO()
    w = csv.writer(out, delimiter=";")
    intestazione = [c.titolo for c in registro.colonne]
    sotto = [c for c in registro.colonne if c.sotto]
    intestazione += [f"{c.titolo} (dettaglio)" for c in sotto]
    if registro.gruppi:
        intestazione = ["gruppo", *intestazione]
    w.writerow(intestazione)
    for g, r in registro.tutte():
        riga = [testo(r.get(c.chiave)) for c in registro.colonne]
        riga += [testo(r.get(c.sotto)) for c in sotto]
        if registro.gruppi:
            riga = [g.titolo, *riga]
        w.writerow(riga)
    return "\ufeff" + out.getvalue()
