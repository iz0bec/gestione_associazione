# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Comando: avvisi delle scorte sotto la scorta minima e dei lotti scaduti o in
# *              scadenza al delegato al magazzino o al tesoriere (lavoro giornaliero, rieseguibile)
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

from django.core.management.base import BaseCommand

from apps.magazzino import servizi


class Command(BaseCommand):
    help = "Avvisa delle scorte da riordinare e dei lotti scaduti o in scadenza (una volta)."

    def handle(self, *args, **opzioni):
        self.stdout.write(f"Avvisi delle scorte inviati: {servizi.avvisa()}")
