# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: «Stanze» della chat: le pagine su cui si può aprire una discussione legata alla
# *              scheda (protocollo, idea, progetto, bando, riunione e verbale, avviso). La vede
# *              solo chi può vedere la scheda, con le stesse regole della pagina.
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

from collections.abc import Callable
from dataclasses import dataclass
from urllib.parse import urlsplit

from django.apps import apps
from django.urls import Resolver404, resolve, reverse


@dataclass(frozen=True)
class Stanza:
    modello: str  # "app_label.Modello"
    permesso: str
    vista: str  # vista della scheda (dove riportare chi apre la discussione)
    etichetta: Callable
    visibile: Callable = lambda utente, oggetto: True  # regole in più della pagina

    @property
    def classe(self):
        return apps.get_model(self.modello)


def _protocollo_visibile(utente, oggetto):
    return type(oggetto).objects.visibili_a(utente).filter(pk=oggetto.pk).exists()


def _avviso_visibile(utente, oggetto):
    from apps.bacheca import servizi

    return servizi.visibili(utente).filter(pk=oggetto.pk).exists()


PROTOCOLLO = Stanza("protocollo.Protocollo", "protocollo.view_protocollo", "protocollo:dettaglio",
                    lambda o: f"Protocollo {o.segnatura}", _protocollo_visibile)  # fmt: skip
IDEA = Stanza("progetti.Idea", "progetti.view_idea", "progetti:idea",
              lambda o: f"Idea {o.codice}")  # fmt: skip
PROGETTO = Stanza("progetti.Progetto", "progetti.view_progetto", "progetti:progetto",
                  lambda o: f"Progetto: {str(o)[:90]}")  # fmt: skip
BANDO = Stanza("progetti.Bando", "progetti.view_bando", "progetti:bando",
               lambda o: f"Bando: {o.titolo[:90]}")  # fmt: skip
RIUNIONE = Stanza("organi.Riunione", "organi.view_riunione", "organi:riunione",
                  lambda o: f"Riunione: {str(o)[:90]}")  # fmt: skip
AVVISO = Stanza("bacheca.Avviso", "bacheca.view_avviso", "bacheca:avviso",
                lambda o: f"Avviso: {o.titolo[:90]}", _avviso_visibile)  # fmt: skip

# pagina (namespace:vista) → stanza; il verbale discute nella stanza della sua riunione
PAGINE = {
    "protocollo:dettaglio": PROTOCOLLO,
    "progetti:idea": IDEA,
    "progetti:progetto": PROGETTO,
    "progetti:bando": BANDO,
    "organi:riunione": RIUNIONE,
    "organi:verbale": RIUNIONE,
    "bacheca:avviso": AVVISO,
}
PER_MODELLO = {s.modello.lower(): s for s in PAGINE.values()}


def per_modello(oggetto):
    return PER_MODELLO.get(oggetto._meta.label_lower)


def puo_vedere(utente, oggetto):
    stanza = per_modello(oggetto)
    return bool(stanza and utente.has_perm(stanza.permesso) and stanza.visibile(utente, oggetto))


def da_pagina(utente, percorso):
    """L'oggetto della pagina «percorso», se ha una stanza e l'utente lo vede; altrimenti None."""
    try:
        trovato = resolve(urlsplit(percorso or "").path)
    except Resolver404:
        return None
    stanza = PAGINE.get(trovato.view_name)
    pk = trovato.kwargs.get("pk")
    if stanza is None or pk is None:
        return None
    oggetto = stanza.classe.objects.filter(pk=pk).first()
    if oggetto is None or not puo_vedere(utente, oggetto):
        return None
    return oggetto


def etichetta(oggetto):
    return per_modello(oggetto).etichetta(oggetto)


def indirizzo(oggetto):
    return reverse(per_modello(oggetto).vista, args=[oggetto.pk])
