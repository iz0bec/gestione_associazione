# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Indirizzi della bacheca avvisi
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

from django.urls import path

from . import views

app_name = "bacheca"

urlpatterns = [
    path("", views.BachecaView.as_view(), name="bacheca"),
    path("nuovo/", views.AvvisoModuloView.as_view(), name="nuovo"),
    path("<int:pk>/", views.AvvisoView.as_view(), name="avviso"),
    path("<int:pk>/modifica/", views.AvvisoModuloView.as_view(), name="modifica"),
    path("<int:pk>/<str:azione>/", views.AvvisoAzioneView.as_view(), name="azione"),
    path("allegati/<int:pk>/", views.AllegatoView.as_view(), name="allegato"),
]
