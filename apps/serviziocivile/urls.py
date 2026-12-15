# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Indirizzi del servizio civile
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

from django.urls import path

from . import views

app_name = "serviziocivile"

urlpatterns = [
    path("", views.ElencoView.as_view(), name="elenco"),
    path("progetti/nuovo/", views.ProgettoNuovoView.as_view(), name="progetto_nuovo"),
    path("progetti/<int:pk>/", views.ProgettoView.as_view(), name="progetto"),
    path(
        "progetti/<int:pk>/modifica/",
        views.ProgettoModificaView.as_view(),
        name="progetto_modifica",
    ),  # fmt: skip
    path(
        "progetti/<int:pk>/operatori/nuovo/",
        views.OperatoreNuovoView.as_view(),
        name="operatore_nuovo",
    ),  # fmt: skip
    path("operatori/<int:pk>/", views.FoglioView.as_view(), name="operatore"),
    path(
        "operatori/<int:pk>/modifica/",
        views.OperatoreModificaView.as_view(),
        name="operatore_modifica",
    ),  # fmt: skip
    path("operatori/<int:pk>/<int:anno>/<int:mese>/", views.FoglioView.as_view(), name="foglio"),
    path(
        "operatori/<int:pk>/<int:anno>/<int:mese>/importa/",
        views.ImportaView.as_view(),
        name="importa",
    ),  # fmt: skip
    path("richieste/<int:pk>/decidi/", views.DecidiView.as_view(), name="decidi"),
    path(
        "operatori/<int:pk>/<int:anno>/<int:mese>.pdf",
        views.FoglioPdfView.as_view(),
        name="foglio_pdf",
    ),  # fmt: skip
]
