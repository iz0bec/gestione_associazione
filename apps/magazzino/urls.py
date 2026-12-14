# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Indirizzi delle scorte (magazzino del materiale di consumo)
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

from django.urls import path

from . import views

app_name = "magazzino"

urlpatterns = [
    path("", views.ScorteView.as_view(), name="scorte"),
    path("articoli/nuovo/", views.ArticoloNuovoView.as_view(), name="articolo_nuovo"),
    path("articoli/<int:pk>/", views.ArticoloView.as_view(), name="articolo"),
    path(
        "articoli/<int:pk>/modifica/",
        views.ArticoloModificaView.as_view(),
        name="articolo_modifica",
    ),  # fmt: skip
    path("articoli/<int:pk>/carico/", views.CaricoView.as_view(), name="carico"),
    path("articoli/<int:pk>/scarico/", views.ScaricoView.as_view(), name="scarico"),
    path(
        "articoli/<int:pk>/trasferimento/", views.TrasferimentoView.as_view(), name="trasferimento"
    ),  # fmt: skip
    path("movimenti/", views.MovimentiView.as_view(), name="movimenti"),
    path("movimenti/<int:pk>/annulla/", views.AnnullaView.as_view(), name="annulla"),
    path("luoghi/", views.LuoghiView.as_view(), name="luoghi"),
    path("monouso/", views.MonousoView.as_view(), name="monouso"),
    path("luoghi/nuovo/", views.LuogoNuovoView.as_view(), name="luogo_nuovo"),
    path("luoghi/<int:pk>/", views.LuogoModificaView.as_view(), name="luogo"),
    path("acquisti/", views.AcquistiView.as_view(), name="acquisti"),
    path("acquisti/nuovo/", views.AcquistoNuovoView.as_view(), name="acquisto_nuovo"),
    path("acquisti/<int:pk>/", views.AcquistoView.as_view(), name="acquisto"),
    path(
        "acquisti/<int:pk>/prima-nota/<str:modo>/", views.PrimaNotaView.as_view(), name="prima_nota"
    ),  # fmt: skip
    path("conte/", views.ConteView.as_view(), name="conte"),
    path("conte/nuova/", views.ContaNuovaView.as_view(), name="conta_nuova"),
    path("conte/<int:pk>.pdf", views.ContaPdfView.as_view(), name="conta_pdf"),
    path("delegato/", views.DelegatoView.as_view(), name="delegato"),
    path(
        "delegato/<int:pk>/termina/", views.TerminaDelegatoView.as_view(), name="delegato_termina"
    ),  # fmt: skip
]
