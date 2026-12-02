# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Comando: promemoria dei servizi dei volontari da chiudere (lavoro giornaliero del
# *              pianificatore)
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

from django.core.management.base import BaseCommand

from apps.volontariato import promemoria


class Command(BaseCommand):
    help = "Invia a chi gestisce il volontariato i servizi finiti con le presenze da confermare."

    def handle(self, *args, **opzioni):
        self.stdout.write(f"Promemoria inviati: {promemoria.invia()}")
