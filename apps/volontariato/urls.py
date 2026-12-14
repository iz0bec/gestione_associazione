# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Indirizzi del volontariato
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

from django.urls import path

from . import views, viste_impiego, viste_qualifiche

app_name = "volontariato"

urlpatterns = [
    path("", views.RegistroView.as_view(), name="registro"),
    path("registro.pdf", views.RegistroPdfView.as_view(), name="registro_pdf"),
    path("iscrivi/", views.IscrizioneView.as_view(), name="iscrivi"),
    path("iscrivi-soci/", views.IscriviSociView.as_view(), name="iscrivi_soci"),
    path("<int:pk>/", views.VolontarioView.as_view(), name="volontario"),
    path("<int:pk>/modifica/", views.IscrizioneView.as_view(), name="modifica"),
    path("<int:pk>/cessa/", views.CessaView.as_view(), name="cessa"),
    path("servizi/", views.ServiziView.as_view(), name="servizi"),
    path("servizi/nuovo/", views.ServizioModuloView.as_view(), name="servizio_nuovo"),
    path("servizi/<int:pk>/", views.ServizioView.as_view(), name="servizio"),
    path(
        "servizi/<int:pk>/modifica/", views.ServizioModuloView.as_view(), name="servizio_modifica"
    ),
    path("servizi/<int:pk>/foglio-firme.pdf", views.FoglioFirmeView.as_view(), name="foglio_firme"),
    path(
        "servizi/<int:pk>/<str:azione>/", views.ServizioAzioneView.as_view(), name="servizio_azione"
    ),
    path("ore/", views.OreView.as_view(), name="ore"),
    path("riepilogo/", views.RiepilogoView.as_view(), name="riepilogo"),
    path(
        "attestato/<int:soggetto>/<int:anno>.pdf", views.AttestatoView.as_view(), name="attestato"
    ),
    path("impostazioni/", views.ImpostazioniView.as_view(), name="impostazioni"),
    path("qualifiche/", viste_qualifiche.QualificheView.as_view(), name="qualifiche"),
    path(
        "qualifiche/nuova/", viste_qualifiche.QualificaNuovaView.as_view(), name="qualifica_nuova"
    ),
    path("qualifiche/tipi/", viste_qualifiche.TipiQualificaView.as_view(), name="tipi_qualifica"),
    path("servizi/tipi/", viste_impiego.TipiServizioView.as_view(), name="tipi_servizio"),
    path(
        "servizi/<int:pk>/dpi/<str:azione>/",
        viste_impiego.ImpiegoAzioneView.as_view(),
        name="impiego",
    ),  # fmt: skip
    path(
        "servizi/<int:pk>/resoconto.pdf",
        viste_impiego.ResocontoPdfView.as_view(),
        name="resoconto_pdf",
    ),
    path(
        "servizi/<int:pk>/ordine.pdf", viste_impiego.OrdinePdfView.as_view(), name="ordine_pdf"
    ),  # fmt: skip
    path(
        "qualifiche/<int:pk>/modifica/",
        viste_qualifiche.QualificaModificaView.as_view(),
        name="qualifica_modifica",
    ),
    path(
        "qualifiche/<int:pk>/attestato/",
        viste_qualifiche.AttestatoQualificaView.as_view(),
        name="qualifica_attestato",
    ),
    path(
        "qualifiche/<int:pk>/<str:azione>/",
        viste_qualifiche.QualificaAzioneView.as_view(),
        name="qualifica_azione",
    ),
]
