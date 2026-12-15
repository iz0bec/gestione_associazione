# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Indirizzi dell'area personale dei soci
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

from django.urls import path

from . import views

app_name = "area"

urlpatterns = [
    path("", views.AreaView.as_view(), name="area"),
    path("accesso/", views.AccessoView.as_view(), name="accesso"),
    path("accesso/inviato/", views.InviatoView.as_view(), name="inviato"),
    path("entra/<str:firmato>/", views.EntraView.as_view(), name="entra"),
    path("ricevute/<int:pk>.pdf", views.RicevutaView.as_view(), name="ricevuta"),
    path("eventi/<int:pk>/aderisci/", views.AderisciView.as_view(), name="aderisci"),
    path("eventi/<int:pk>/rinuncia/", views.RinunciaView.as_view(), name="rinuncia"),
    path("richiesta/", views.RichiestaView.as_view(), name="richiesta"),
    path(
        "volontariato/<int:pk>/iscrivi/",
        views.ServizioIscriviView.as_view(),
        name="servizio_iscrivi",
    ),
    path(
        "volontariato/<int:pk>/ritira/", views.ServizioRitiraView.as_view(), name="servizio_ritira"
    ),
    path(
        "volontariato/attestato/<int:anno>.pdf",
        views.AttestatoVolontariatoView.as_view(),
        name="attestato",
    ),
    path("volontariato/<int:pk>/dpi/<str:azione>/", views.ImpiegoView.as_view(), name="impiego"),
    path("volontariato/<int:pk>/ordine.pdf", views.OrdineView.as_view(), name="ordine"),
    path("volontariato/<int:pk>/presenza/", views.PresenzaView.as_view(), name="presenza"),
    path(
        "volontariato/qualifiche/",
        views.QualificaProponiView.as_view(),
        name="qualifica_proponi",
    ),
    path("badge/<int:pk>.<str:formato>", views.BadgeView.as_view(), name="badge"),
    path("telegram/", views.TelegramView.as_view(), name="telegram"),
    path("servizio-civile/richiesta/", views.ScuRichiestaView.as_view(), name="scu_richiesta"),
    path(
        "servizio-civile/<int:anno>/<int:mese>.pdf",
        views.ScuFoglioView.as_view(),
        name="scu_foglio",
    ),
    path("esci/", views.EsciView.as_view(), name="esci"),
    path("richieste/<int:pk>/gestita/", views.RichiestaGestitaView.as_view(), name="gestita"),
]
