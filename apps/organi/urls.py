# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Indirizzi del modulo Organi sociali
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

from django.urls import path

from . import views

app_name = "organi"

urlpatterns = [
    path("", views.OrganiView.as_view(), name="organi"),
    path("nuovo/", views.OrganoNuovoView.as_view(), name="organo_nuovo"),
    path("<int:pk>/", views.OrganoView.as_view(), name="organo"),
    path("<int:pk>/organigramma/", views.OrganigrammaView.as_view(), name="organigramma"),
    path("composizione/", views.ComposizioneView.as_view(), name="composizione"),
    path("<int:pk>/regole/", views.OrganoModificaView.as_view(), name="organo_modifica"),
    path("<int:pk>/nomina/", views.NominaView.as_view(), name="nomina"),
    path("cariche/<int:pk>/fine/", views.FineCaricaView.as_view(), name="fine_carica"),
    path("cariche/<int:pk>/modifica/", views.ModificaCaricaView.as_view(), name="modifica_carica"),
    path("rappresentante-legale/", views.RappresentantiView.as_view(), name="rappresentanti"),
    path(
        "rappresentante-legale/nuovo/",
        views.RappresentanteNuovoView.as_view(),
        name="rappresentante_nuovo",
    ),
    path(
        "rappresentante-legale/<int:pk>/",
        views.RappresentanteModificaView.as_view(),
        name="rappresentante_modifica",
    ),
    path("deleghe/", views.DelegheView.as_view(), name="deleghe"),
    path("deleghe/nuova/", views.DelegaNuovaView.as_view(), name="delega_nuova"),
    path("deleghe/<int:pk>/revoca/", views.DelegaRevocaView.as_view(), name="delega_revoca"),
    path("deleghe/<int:pk>/atto.pdf", views.DelegaAttoView.as_view(), name="delega_atto"),
    path(
        "modelli-convocazione/",
        views.ModelliConvocazioneView.as_view(),
        name="modelli_convocazione",
    ),
    path(
        "modelli-convocazione/nuovo/",
        views.ModelloConvocazioneNuovoView.as_view(),
        name="modello_convocazione_nuovo",
    ),
    path(
        "modelli-convocazione/<int:pk>/",
        views.ModelloConvocazioneModificaView.as_view(),
        name="modello_convocazione",
    ),
    path("riunioni/", views.RiunioniView.as_view(), name="riunioni"),
    path("riunioni/nuova/", views.RiunioneNuovaView.as_view(), name="riunione_nuova"),
    path("riunioni/<int:pk>/", views.RiunioneView.as_view(), name="riunione"),
    path(
        "riunioni/<int:pk>/modifica/",
        views.RiunioneModificaView.as_view(),
        name="riunione_modifica",
    ),
    path("riunioni/<int:pk>/convoca/", views.ConvocaView.as_view(), name="convoca"),
    path("riunioni/<int:pk>/annulla/", views.AnnullaRiunioneView.as_view(), name="annulla"),
    path(
        "riunioni/<int:pk>/convocazione.pdf",
        views.ConvocazionePdfView.as_view(),
        name="convocazione",
    ),
    path("riunioni/<int:pk>/presenze/", views.PresenzeView.as_view(), name="presenze"),
    path("presenze/<int:pk>/", views.PresenzaView.as_view(), name="presenza"),
    path(
        "riunioni/<int:pk>/presenze/convalida/",
        views.ConvalidaPresenzeView.as_view(),
        name="convalida_presenze",
    ),
    path("riunioni/<int:pk>/verbale/", views.VerbaleView.as_view(), name="verbale"),
    path("libri/", views.LibroView.as_view(), name="libro"),
    path(
        "riunioni/<int:pk>/verbale/delibere/", views.DeliberaView.as_view(), name="delibera_nuova"
    ),
    path(
        "riunioni/<int:pk>/verbale/delibere/<int:delibera>/",
        views.DeliberaView.as_view(),
        name="delibera",
    ),
    path("riunioni/<int:pk>/verbale/chiudi/", views.ChiudiVerbaleView.as_view(), name="chiudi"),
    path("riunioni/<int:pk>/verbale.pdf", views.VerbalePdfView.as_view(), name="verbale_pdf"),
    path("delibere/", views.DelibereView.as_view(), name="delibere"),
    path("firme/", views.FirmeView.as_view(), name="firme"),
    path("firme/prova.pdf", views.ProvaFirmeView.as_view(), name="prova_firme"),
    path(
        "firme/foglio-<str:tipo>.pdf", views.FoglioAcquisizioneView.as_view(), name="foglio_firme"
    ),
    path("firme/generiche/", views.GenericiView.as_view(), name="firme_generiche"),
    path("firme/persona/<int:soggetto>/", views.CaricaFirmaView.as_view(), name="carica_firma"),
    path(
        "firme/carica-timbro/<int:sezione>/", views.CaricaTimbroView.as_view(), name="carica_timbro"
    ),
    path("firme/timbro-generico/", views.TimbroGenericoView.as_view(), name="timbro_generico"),
    path("firme/<str:tipo>/<int:pk>/", views.UsoContrassegnoView.as_view(), name="uso_firma"),
    path(
        "firme/<str:tipo>/<int:pk>/immagine.png",
        views.ImmagineContrassegnoView.as_view(),
        name="immagine_firma",
    ),
]
