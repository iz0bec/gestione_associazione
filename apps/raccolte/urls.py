# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Indirizzi delle raccolte fondi
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

from django.urls import path

from . import views

app_name = "raccolte"

urlpatterns = [
    path("", views.ElencoView.as_view(), name="elenco"),
    path("nuova/", views.NuovaView.as_view(), name="nuova"),
    path("<int:pk>/", views.RaccoltaView.as_view(), name="raccolta"),
    path("<int:pk>/modifica/", views.ModificaView.as_view(), name="modifica"),
    path("<int:pk>/azione/", views.AzioneView.as_view(), name="azione"),
    path("<int:pk>/rendiconto.pdf", views.PdfView.as_view(), name="pdf"),
]
