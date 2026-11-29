# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Configurazione dell'app del volontariato (iscrizione automatica al rilascio della
# *              tessera)
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

from django.apps import AppConfig


class VolontariatoConfig(AppConfig):
    name = "apps.volontariato"
    verbose_name = "Volontariato"

    def ready(self):
        from django.db.models.signals import post_save

        from apps.soci.models import Tessera

        from . import servizi

        post_save.connect(servizi.dopo_tessera, sender=Tessera, dispatch_uid="volontari_tessera")
