# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Bacheca avvisi del direttivo: configurazione dell'applicazione
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

from django.apps import AppConfig


class BachecaConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.bacheca"
    verbose_name = "Bacheca"
