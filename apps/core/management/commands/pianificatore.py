# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Processo dei lavori periodici (posta del protocollo, registro giornaliero).
# *              Da avviare come servizio (systemd o container dedicato); un lavoro in errore
# *              non ferma gli altri. In alternativa usare i singoli comandi con cron/timer.
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

import logging
import signal
import time

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.db import close_old_connections
from django.utils import timezone

log = logging.getLogger("pianificatore")


def prova_dovuta(adesso, giorni=7):
    """Nessuna prova di ripristino negli ultimi `giorni`: se ne fa una sull'ultimo backup."""
    from datetime import datetime, timedelta

    from apps.core import backup

    ultime = []
    for v in backup.verifiche().values():
        try:
            ultime.append(datetime.fromisoformat(v.get("il", "")))
        except ValueError:
            continue
    return bool(backup.elenco()) and (not ultime or adesso - max(ultime) >= timedelta(days=giorni))


def backup_di_oggi(oggi):
    from apps.core import backup

    try:
        return any(
            b.automatico and b.creato_il and b.creato_il.date() == oggi for b in backup.elenco()
        )
    except OSError:
        return False


class Command(BaseCommand):
    help = (
        "Lavori periodici: invia_coda, scarica_posta, registro_giornaliero, conservazione_dati, "
        "raccolta e promemoria dei bandi, servizi dei volontari da chiudere, qualifiche in "
        "scadenza, backup notturno."
    )

    def add_arguments(self, parser):
        parser.add_argument("--minuti-posta", type=int, default=15)
        parser.add_argument("--ora-registro", type=int, default=1, help="Ora del registro")
        parser.add_argument("--una-volta", action="store_true", help="Esegue tutto ed esce")

    def handle(self, *args, **opzioni):
        self.attivo = True
        signal.signal(signal.SIGTERM, self._ferma)
        signal.signal(signal.SIGINT, self._ferma)
        ultima_posta = ultima_coda = 0.0
        ultimo_registro = ultimo_backup = None
        log.info("Pianificatore avviato")
        while self.attivo:
            adesso = timezone.localtime()
            if opzioni["una_volta"] or time.monotonic() - ultima_coda >= 60:
                self._esegui("invia_coda")
                self._esegui("pulizia_api")
                self._esegui("invia_notifiche_api")
                ultima_coda = time.monotonic()
            intervallo = opzioni["minuti_posta"] * 60
            if opzioni["una_volta"] or time.monotonic() - ultima_posta >= intervallo:
                self._esegui("scarica_posta")
                self._esegui("sincronizza_collegamenti")  # stessa cadenza della posta
                self._esegui("allinea_soci")
                self._esegui("aggiorna_condivisi")
                ultima_posta = time.monotonic()
            if opzioni["una_volta"] or (
                adesso.hour >= opzioni["ora_registro"] and ultimo_registro != adesso.date()
            ):
                self._esegui("registro_giornaliero")
                self._esegui("conservazione_dati")  # una volta al giorno, insieme al registro
                self._esegui("aggiorna_collegamenti")
                self._esegui("promemoria_archivio")
                self._esegui("raccogli_bandi")
                self._esegui("promemoria_bandi")
                self._esegui("chiudi_presenze")
                self._esegui("promemoria_servizi")
                self._esegui("avvisi_qualifiche")
                self._esegui("avvisi_scorte")
                if settings.DEMO and not opzioni["una_volta"]:
                    self._esegui("demo", se_dovuto=True)  # ambiente dimostrativo: il 1° del mese
                ultimo_registro = adesso.date()
            if (
                settings.BACKUP_AUTOMATICO
                and not opzioni["una_volta"]
                and (adesso.hour >= settings.BACKUP_ORA and ultimo_backup != adesso.date())
            ):
                # uno al giorno, anche se il pianificatore viene riavviato
                if not backup_di_oggi(adesso.date()):
                    self._esegui("backup", automatico=True)
                if prova_dovuta(adesso):
                    self._esegui("backup", prova="ultimo")  # una alla settimana
                ultimo_backup = adesso.date()
            if opzioni["una_volta"]:
                return
            for _ in range(30):  # risveglio ogni secondo per fermarsi subito
                if not self.attivo:
                    break
                time.sleep(1)
        log.info("Pianificatore fermato")

    def _esegui(self, comando, **opzioni):
        close_old_connections()
        from apps.core import moduli

        modulo = moduli.LAVORI.get(comando)
        if modulo and not moduli.attivo(modulo):
            return  # modulo facoltativo spento: il lavoro non serve
        try:
            call_command(comando, stdout=self.stdout, stderr=self.stderr, **opzioni)
        except Exception as e:  # noqa: BLE001 - un lavoro in errore non ferma il pianificatore
            log.exception("Lavoro %s non riuscito", comando)
            try:
                from apps.core import sicurezza

                sicurezza.lavoro_non_riuscito(comando, e)
            except Exception:  # noqa: BLE001
                log.warning("Avviso del lavoro non riuscito non inviato", exc_info=True)
        finally:
            close_old_connections()

    def _ferma(self, *_):
        self.attivo = False
