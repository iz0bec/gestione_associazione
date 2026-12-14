# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Comando: avvisi delle qualifiche dei volontari in scadenza (lavoro giornaliero del
# *              pianificatore, rieseguibile)
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

from django.core.management.base import BaseCommand

from apps.volontariato import qualifiche


class Command(BaseCommand):
    help = "Avvisa delle qualifiche dei volontari in scadenza o scadute (una volta per qualifica)."

    def handle(self, *args, **opzioni):
        riepiloghi, volontari = qualifiche.avvisa_scadenze()
        self.stdout.write(
            f"Riepiloghi ai responsabili: {riepiloghi}, avvisi ai volontari: {volontari}"
        )
