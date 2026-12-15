# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Indirizzi del cinque per mille (la pagina pubblica è in config/urls.py)
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

from django.urls import path

from . import views

app_name = "cinquepermille"

urlpatterns = [
    path("", views.ElencoView.as_view(), name="elenco"),
    path("nuovo/", views.NuovoView.as_view(), name="nuovo"),
    path("<int:pk>/", views.ContributoView.as_view(), name="contributo"),
    path("<int:pk>/modifica/", views.ModificaView.as_view(), name="modifica"),
    path("<int:pk>/relazione/", views.RelazioneView.as_view(), name="relazione"),
    path("<int:pk>/azione/", views.AzioneView.as_view(), name="azione"),
    path("<int:pk>/<str:documento>.pdf", views.PdfView.as_view(), name="pdf"),
]
