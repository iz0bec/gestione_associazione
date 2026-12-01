# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Indirizzi della privacy
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

from django.urls import path

from . import views

app_name = "privacy"

urlpatterns = [
    path("", views.PrivacyView.as_view(), name="privacy"),
    path("richieste/nuova/", views.RichiestaView.as_view(), name="richiesta_nuova"),
    path("richieste/<int:pk>/", views.RichiestaView.as_view(), name="richiesta"),
    path("violazioni/nuova/", views.ViolazioneView.as_view(), name="violazione_nuova"),
    path("violazioni/<int:pk>/", views.ViolazioneView.as_view(), name="violazione"),
    path("trattamenti/", views.TrattamentiView.as_view(), name="trattamenti"),
]
