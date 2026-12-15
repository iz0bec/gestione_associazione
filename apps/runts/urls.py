# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Indirizzi della pratica RUNTS
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

from django.urls import path

from . import views

app_name = "runts"

urlpatterns = [
    path("", views.PraticaView.as_view(), name="pratica"),
    path("modifica/", views.ModificaView.as_view(), name="modifica"),
    path("azione/", views.AzioneView.as_view(), name="azione"),
    path("documenti/<int:pk>/", views.DocumentoView.as_view(), name="documento"),
    path("<str:documento>.pdf", views.PdfView.as_view(), name="pdf"),
]
