# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Indirizzi del modulo Patrimonio
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

from django.urls import path

from . import views, viste_dpi

app_name = "patrimonio"

urlpatterns = [
    path("", views.InventarioView.as_view(), name="inventario"),
    path("nuovo/", views.BeneNuovoView.as_view(), name="nuovo"),
    path("stampa/", views.StampaInventarioView.as_view(), name="stampa"),
    path("etichette.pdf", views.EtichetteView.as_view(), name="etichette"),
    path("<int:pk>/", views.BeneView.as_view(), name="bene"),
    path("<int:pk>/modifica/", views.BeneModificaView.as_view(), name="modifica"),
    path("<int:pk>/foto/", views.FotoView.as_view(), name="foto"),
    path("<int:pk>/valutazione/", views.ValutazioneView.as_view(), name="valutazione"),
    path("<int:pk>/uscita/", views.UscitaView.as_view(), name="uscita"),
    path("<int:pk>/restituzione/", views.RestituzioneView.as_view(), name="restituzione"),
    path("prestiti/<int:pk>.pdf", views.VerbalePrestitoView.as_view(), name="prestito_pdf"),
    path("passaggi/", views.PassaggiView.as_view(), name="passaggi"),
    path("passaggi/nuovo/", views.PassaggioNuovoView.as_view(), name="passaggio_nuovo"),
    path("passaggi/<int:pk>.pdf", views.PassaggioPdfView.as_view(), name="passaggio_pdf"),
    path("categorie/", views.CategorieView.as_view(), name="categorie"),
    path("dpi/", viste_dpi.DpiView.as_view(), name="dpi"),
    path("<int:pk>/dpi/", viste_dpi.SchedaDPIView.as_view(), name="dpi_scheda"),
    path("<int:pk>/dpi/consegna/", viste_dpi.ConsegnaDPIView.as_view(), name="dpi_consegna"),
    path("<int:pk>/dpi/verifica/", viste_dpi.VerificaDPIView.as_view(), name="dpi_verifica"),
    path("<int:pk>/dpi/registro.pdf", viste_dpi.RegistroDPIView.as_view(), name="dpi_registro"),
    path("<int:pk>/dpi/istruzioni/", viste_dpi.IstruzioniDPIView.as_view(), name="dpi_istruzioni"),
    path(
        "dpi/consegne/<int:pk>/restituzione/",
        viste_dpi.RestituzioneDPIView.as_view(),
        name="dpi_restituzione",
    ),
    path(
        "dpi/consegne/<int:pk>/ricevuta.pdf",
        viste_dpi.RicevutaDPIView.as_view(),
        name="dpi_ricevuta",
    ),
    path(
        "dpi/verifiche/<int:pk>/documento/",
        viste_dpi.DocumentoVerificaView.as_view(),
        name="dpi_documento",
    ),
    path("categorie/nuova/", views.CategoriaNuovaView.as_view(), name="categoria_nuova"),
    path("categorie/<int:pk>/", views.CategoriaModificaView.as_view(), name="categoria"),
]
