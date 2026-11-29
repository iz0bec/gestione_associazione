# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Lavoro notturno delle presenze: entrate dimenticate incomplete e, se impostato, ore
# *              di volontariato (rieseguibile)
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

from django.core.management.base import BaseCommand

from apps.presenze import servizi


class Command(BaseCommand):
    help = "Chiude le giornate delle presenze (entrate dimenticate, ore di volontariato)."

    def handle(self, *args, **opzioni):
        incomplete, ore = servizi.chiudi_giornate()
        self.stdout.write(f"Presenze incomplete: {incomplete}; ore registrate: {ore}")
