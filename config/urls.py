# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: URL principali
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

from django.conf import settings
from django.contrib import admin
from django.urls import include, path

from apps.api import endpoint as api
from apps.cimeli.views import CatalogoView
from apps.cimeli.views import FotoPubblicaView as FotoCimelioPubblicaView
from apps.cinquepermille.views import PubblicaView as CinquePerMilleView
from apps.core.aspetto import aspetto_css, logo
from apps.core.configurazione import ConfigurazioneView
from apps.core.views import (
    DocumentiPubbliciView,
    DocumentoPubblicoView,
    PresentazioneView,
    salute,
)
from apps.core.viste_backup import StatoRipristinoView
from apps.eventi.views import EventoPubblicoInviatoView, EventoPubblicoView, MaterialePubblicoView
from apps.patrimonio.views import BenePubblicoView, FotoPubblicaView
from apps.soci.pubblico import (
    DomandaInviataView,
    DomandaPubblicaView,
    VerificaCodiceView,
    VerificaTesseraView,
)

admin.site.site_header = settings.APP_NOME
admin.site.site_title = settings.APP_NOME
admin.site.index_title = "Amministrazione tecnica"

urlpatterns = [
    path("salute/", salute, name="salute"),
    path(".well-known/gestione-associazione", api.well_known, name="api_istanza"),
    path(".well-known/gestione-associazione/jwks.json", api.jwks, name="api_jwks"),
    path("api/v1/", include("apps.api.urls_v1")),
    path("sistema/api/", include("apps.api.urls")),
    path("aspetto.css", aspetto_css, name="aspetto_css"),
    path("logo.png", logo, name="logo"),
    path("ripristino/", StatoRipristinoView.as_view(), name="stato_ripristino"),
    path("account/", include("allauth.urls")),
    path("amministrazione-tecnica/", admin.site.urls),
    path("sistema/utenti/", include("apps.accounts.urls")),
    path("anagrafica/", include("apps.anagrafica.urls")),
    path("soci/", include("apps.soci.urls")),
    path("protocollo/", include("apps.protocollo.urls")),
    path("organi/rinnovi/", include("apps.elezioni.urls")),
    path("organi/", include("apps.organi.urls")),
    path("comunicazioni/", include("apps.comunicazioni.urls")),
    path("tesoreria/", include("apps.tesoreria.urls")),
    path("patrimonio/", include("apps.patrimonio.urls")),
    path("documenti/", include("apps.documenti.urls")),
    path("calendario/", include("apps.calendario.urls")),
    path("eventi/", include("apps.eventi.urls")),
    path("area/", include("apps.area.urls")),
    path("chat/", include("apps.chat.urls")),
    path("progetti/", include("apps.progetti.urls")),
    path("bacheca/", include("apps.bacheca.urls")),
    path("volontariato/", include("apps.volontariato.urls")),
    path("presenze/", include("apps.presenze.urls")),
    path("scorte/", include("apps.magazzino.urls")),
    path("patrimonio/cimeli/", include("apps.cimeli.urls")),
    path("raccolte-fondi/", include("apps.raccolte.urls")),
    path("tesoreria/cinque-per-mille/", include("apps.cinquepermille.urls")),
    path("servizio-civile/", include("apps.serviziocivile.urls")),
    path("runts/", include("apps.runts.urls")),
    path("privacy/", include("apps.privacy.urls")),
    path("beni/<str:token>/", BenePubblicoView.as_view(), name="bene_pubblico"),
    path("beni/<str:token>/foto/", FotoPubblicaView.as_view(), name="bene_pubblico_foto"),
    path("cimeli/", CatalogoView.as_view(), name="catalogo_cimeli"),
    path("cinque-per-mille/", CinquePerMilleView.as_view(), name="cinque_per_mille_pubblico"),
    path("cimeli/foto/<str:token>/", FotoCimelioPubblicaView.as_view(), name="cimelio_foto"),
    path("iscrizione/", DomandaPubblicaView.as_view(), name="iscrizione"),
    path("documenti-pubblici/", DocumentiPubbliciView.as_view(), name="documenti_pubblici"),
    path("presentazione/", PresentazioneView.as_view(), name="presentazione"),
    path(
        "documenti-pubblici/<int:pk>/<slug:slug>.pdf",
        DocumentoPubblicoView.as_view(),
        name="documento_pubblico",
    ),
    path("iscrizione/inviata/", DomandaInviataView.as_view(), name="iscrizione_inviata"),
    path("adesione/<str:token>/", EventoPubblicoView.as_view(), name="evento_pubblico"),
    path(
        "adesione/<str:token>/materiali/<str:materiale>",
        MaterialePubblicoView.as_view(),
        name="evento_pubblico_materiale",
    ),
    path(
        "adesione/<str:token>/inviata/",
        EventoPubblicoInviatoView.as_view(),
        name="evento_pubblico_inviato",
    ),
    path("verifica-tessera/", VerificaTesseraView.as_view(), name="verifica_tessera"),
    path(
        "verifica-tessera/<str:codice>/",
        VerificaCodiceView.as_view(),
        name="verifica_tessera_codice",
    ),
    path("configurazione-iniziale/", ConfigurazioneView.as_view(), name="configurazione_inizio"),
    path(
        "configurazione-iniziale/<str:passo>/", ConfigurazioneView.as_view(), name="configurazione"
    ),
    path("", include("apps.core.urls")),
]

handler403 = "django.views.defaults.permission_denied"
handler404 = "django.views.defaults.page_not_found"
handler500 = "django.views.defaults.server_error"
