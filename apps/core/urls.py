# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: URL dell'app core
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

from django.urls import path

from . import views, viste_backup

app_name = "core"

urlpatterns = [
    path("", views.CruscottoView.as_view(), name="cruscotto"),
    path("organizzazione/", views.OrganizzazioneView.as_view(), name="organizzazione"),
    path("avvisi/", views.AvvisiView.as_view(), name="avvisi"),
    path("organizzazione/aspetto/", views.AspettoView.as_view(), name="aspetto"),
    path("organizzazione/aspetto/email/", views.AspettoEmailView.as_view(), name="aspetto_email"),
    path(
        "organizzazione/aspetto/email/anteprima/",
        views.AnteprimaEmailView.as_view(),
        name="anteprima_email",
    ),
    path("organizzazione/aspetto/email/prova/", views.ProvaEmailView.as_view(), name="prova_email"),
    path("organizzazione/logo-modulo/", views.LogoModuloView.as_view(), name="logo_modulo"),
    path("sistema/backup/", viste_backup.BackupView.as_view(), name="backup"),
    path("sistema/posta/", views.ServiziPostaView.as_view(), name="servizi_posta"),
    path(
        "sistema/documenti-pubblici/",
        views.GestioneDocumentiPubbliciView.as_view(),
        name="documenti_pubblici_gestione",
    ),
    path(
        "sistema/documenti-pubblici/nuovo/",
        views.DocumentoPubblicoNuovoView.as_view(),
        name="documento_pubblico_nuovo",
    ),
    path(
        "sistema/documenti-pubblici/<int:pk>/",
        views.DocumentoPubblicoModificaView.as_view(),
        name="documento_pubblico_modifica",
    ),
    path(
        "sistema/posta/verifica/<int:pk>/",
        views.VerificaCasellaView.as_view(),
        name="verifica_casella",
    ),
    path("sistema/posta/verifica-invio/", views.VerificaSmtpView.as_view(), name="verifica_smtp"),
    path("sistema/posta/telegram/", views.TelegramView.as_view(), name="telegram"),
    path(
        "sistema/posta/messaggi/nuovo/",
        views.ServizioMessaggiNuovoView.as_view(),
        name="messaggi_nuovo",
    ),
    path(
        "sistema/posta/messaggi/<int:pk>/",
        views.ServizioMessaggiModificaView.as_view(),
        name="messaggi_modifica",
    ),
    path(
        "sistema/posta/messaggi/<int:pk>/<str:azione>/",
        views.ServizioMessaggiAzioneView.as_view(),
        name="messaggi_azione",
    ),
    path(
        "sistema/posta/fornitori/nuovo/",
        views.FornitorePostaNuovoView.as_view(),
        name="fornitore_nuovo",
    ),
    path(
        "sistema/posta/fornitori/<int:pk>/",
        views.FornitorePostaModificaView.as_view(),
        name="fornitore_modifica",
    ),
    path(
        "sistema/posta/fornitori/<int:pk>/elimina/",
        views.FornitorePostaEliminaView.as_view(),
        name="fornitore_elimina",
    ),
    path(
        "sistema/posta/caselle/<int:pk>/inoltro/",
        views.CasellaInoltroView.as_view(),
        name="casella_inoltro",
    ),
    path("sistema/posta/inoltro/cerca/", views.InoltroCercaView.as_view(), name="inoltro_cerca"),
    path("sistema/posta/inoltro/scelta/", views.InoltroSceltaView.as_view(), name="inoltro_scelta"),
    path("sistema/posta/caselle/nuova/", views.CasellaNuovaView.as_view(), name="casella_nuova"),
    path(
        "sistema/posta/caselle/<int:pk>/",
        views.CasellaModificaView.as_view(),
        name="casella_modifica",
    ),
    path(
        "sistema/posta/caselle/<int:pk>/elimina/",
        views.CasellaEliminaView.as_view(),
        name="casella_elimina",
    ),
    path(
        "sistema/posta/invio/nuovo/",
        views.ServizioInvioNuovoView.as_view(),
        name="servizio_nuovo",
    ),
    path(
        "sistema/posta/invio/<int:pk>/",
        views.ServizioInvioModificaView.as_view(),
        name="servizio_modifica",
    ),
    path(
        "sistema/posta/invio/<int:pk>/attivo/",
        views.ServizioInvioAttivoView.as_view(),
        name="servizio_attivo",
    ),
    path(
        "sistema/posta/invio/<int:pk>/generale/",
        views.ServizioInvioGeneraleView.as_view(),
        name="servizio_generale",
    ),
    path(
        "sistema/posta/invio/<int:pk>/elimina/",
        views.ServizioInvioEliminaView.as_view(),
        name="servizio_elimina",
    ),
    path(
        "sistema/posta/invio/<int:pk>/verifica/",
        views.VerificaServizioView.as_view(),
        name="verifica_servizio",
    ),
    path(
        "sistema/backup/<str:nome>/scarica/",
        viste_backup.ScaricaBackupView.as_view(),
        name="scarica_backup",
    ),
    path(
        "sistema/backup/<str:nome>/conserva/",
        viste_backup.ConservaBackupView.as_view(),
        name="conserva_backup",
    ),
    path(
        "sistema/backup/<str:nome>/prova/",
        viste_backup.ProvaBackupView.as_view(),
        name="prova_backup",
    ),
    path(
        "sistema/backup/<str:nome>/elimina/",
        viste_backup.EliminaBackupView.as_view(),
        name="elimina_backup",
    ),
    path(
        "sistema/backup/<str:nome>/ripristina/",
        viste_backup.RipristinoView.as_view(),
        name="ripristino",
    ),
    path("cerca/", views.CercaView.as_view(), name="cerca"),
    path("aiuto/", views.AiutoView.as_view(), name="aiuto"),
    path("aiuto/manuale.pdf", views.ManualePdfView.as_view(), name="manuale_pdf"),
    path("aiuto/<slug:pagina>/", views.AiutoView.as_view(), name="aiuto_pagina"),
    path("informazioni/", views.InformazioniView.as_view(), name="informazioni"),
    path("registro-attivita/", views.RegistroAttivitaView.as_view(), name="registro_attivita"),
    path("registri/", views.RegistriView.as_view(), name="registri"),
    path("registri/<str:codice>/", views.RegistroView.as_view(), name="registro"),
]
