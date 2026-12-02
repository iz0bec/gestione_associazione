# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Indirizzi delle presenze
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

from django.urls import path

from . import views

app_name = "presenze"

urlpatterns = [
    path("", views.OggiView.as_view(), name="oggi"),
    path("elenco/", views.ElencoView.as_view(), name="elenco"),
    path("registro/", views.RegistroView.as_view(), name="registro"),
    path("<int:pk>/", views.PresenzaView.as_view(), name="presenza"),
    path("badge/", views.BadgeView.as_view(), name="badge"),
    path("badge/stampa/", views.StampaBadgeView.as_view(), name="stampa_badge"),
    path("postazioni/", views.PostazioniView.as_view(), name="postazioni"),
    path("postazioni/<int:pk>/", views.PostazioniView.as_view(), name="postazione"),
    path("impostazioni/", views.ImpostazioniView.as_view(), name="impostazioni"),
]
