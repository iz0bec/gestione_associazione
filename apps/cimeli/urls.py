# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Indirizzi del modulo Cimeli (le pagine pubbliche sono in config/urls.py)
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

from django.urls import path

from . import views

app_name = "cimeli"

urlpatterns = [
    path("", views.CimeliView.as_view(), name="elenco"),
    path("<int:pk>/scheda/", views.SchedaView.as_view(), name="scheda"),
    path("<int:pk>/foto/", views.FotoAggiungiView.as_view(), name="foto_aggiungi"),
    path("<int:pk>/scheda.pdf", views.SchedaPdfView.as_view(), name="scheda_pdf"),
    path("foto/<int:pk>/", views.FotoView.as_view(), name="foto"),
    path("foto/<int:pk>/modifica/", views.FotoModificaView.as_view(), name="foto_modifica"),
    path("foto/<int:pk>/togli/", views.FotoTogliView.as_view(), name="foto_togli"),
    path("foto/<int:pk>/sposta/", views.FotoSpostaView.as_view(), name="foto_sposta"),
]
