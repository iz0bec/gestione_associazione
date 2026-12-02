# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Presenze: impostazioni, postazioni (lettori di badge o banco della
# *              segreteria), badge delle persone, timbrature ricevute e presenze
# *              (coppie entrata-uscita)
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

import uuid
from decimal import Decimal

from django.conf import settings
from django.core.validators import RegexValidator
from django.db import models
from django.urls import reverse

from apps.anagrafica.models import Soggetto
from apps.core.models import ModelloBase


class Impostazioni(models.Model):
    durata_massima = models.PositiveSmallIntegerField(
        "durata massima di una presenza (ore)", default=12,
        help_text="Un'entrata senza uscita oltre questo tempo diventa «incompleta» da correggere.",
    )  # fmt: skip
    ore_automatiche = models.BooleanField(
        "registra da sole le ore di volontariato",
        default=False,
        help_text="Ogni notte le presenze complete fuori dai servizi diventano ore di "
        "volontariato. Spento: le conferma la segreteria dall'elenco delle presenze.",
    )
    tessera_come_badge = models.BooleanField(
        "vale anche il numero della tessera dell'anno",
        default=True,
        help_text="Se il codice letto non è un badge registrato, si cerca fra le tessere "
        "dell'anno (es. codice a barre stampato sulla tessera).",
    )
    nome_al_lettore = models.BooleanField(
        "il lettore mostra il nome", default=True,
        help_text="Il lettore riceve il nome (non il cognome) per salutare: «Ciao Mario».",
    )  # fmt: skip
    presenza_da_area = models.BooleanField(
        "presenza dall'area personale",
        default=True,
        help_text="Durante un servizio a cui è iscritto, il socio segna arrivo e uscita dal "
        "telefono («Sono arrivato», «Vado via»), senza badge.",
    )
    anticipo_servizio = models.PositiveSmallIntegerField(
        "minuti di anticipo per agganciare un servizio", default=60,
        help_text="Un'entrata fino a questi minuti prima dell'inizio conta per il servizio.",
    )  # fmt: skip

    class Meta:
        verbose_name = "impostazioni delle presenze"
        verbose_name_plural = "impostazioni delle presenze"
        default_permissions = ("view", "change")

    def __str__(self):
        return "Impostazioni delle presenze"

    @classmethod
    def corrente(cls):
        return cls.objects.get_or_create(pk=1)[0]


class Verso(models.TextChoices):
    ENTRATA = "entrata", "Entrata"
    USCITA = "uscita", "Uscita"


class Postazione(ModelloBase):
    """Dove si timbra: un lettore (collegato via API) o il banco della segreteria."""

    class Modo(models.TextChoices):
        AUTOMATICO = "automatico", "Automatico: entrata se non presente, altrimenti uscita"
        ENTRATA = "entrata", "Solo entrate"
        USCITA = "uscita", "Solo uscite"

    codice = models.CharField(
        max_length=40, unique=True,
        validators=[RegexValidator(r"^[a-z0-9][a-z0-9-]*$",
                                   "Lettere minuscole, cifre e trattini.")],
        help_text="Nome tecnico che il lettore indica nell'API (es. sede-ingresso).",
    )  # fmt: skip
    nome = models.CharField(max_length=120)
    luogo = models.CharField(max_length=200, blank=True)
    sezione = models.ForeignKey(
        "soci.Sezione", null=True, blank=True, on_delete=models.PROTECT, related_name="+",
        help_text="Vuota: tutta la federazione (o tutta l'associazione). Le presenze vanno nella "
        "sezione del socio che timbra; il dispositivo gestisce le riunioni di tutti gli organi.",
    )  # fmt: skip
    modo = models.CharField(max_length=10, choices=Modo.choices, default=Modo.AUTOMATICO)
    cliente_api = models.ForeignKey(
        "api.ClienteApi", null=True, blank=True, on_delete=models.SET_NULL,
        related_name="postazioni_presenze", verbose_name="lettore (collegamento API)",
        help_text="Il dispositivo abbinato in Sistema → API con l'ambito «Presenze». "
        "Vuoto: postazione usata solo dalla segreteria.",
    )  # fmt: skip
    attiva = models.BooleanField(default=True)
    ultima_lettura = models.DateTimeField(null=True, blank=True, editable=False)

    class Meta:
        verbose_name = "postazione"
        verbose_name_plural = "postazioni"
        ordering = ["nome"]

    def __str__(self):
        return self.nome


class Badge(ModelloBase):
    codice = models.CharField(
        max_length=64, unique=True,
        help_text="Quello che il lettore legge (numero RFID/NFC, codice a barre o QR).",
    )  # fmt: skip
    soggetto = models.ForeignKey(
        Soggetto, on_delete=models.PROTECT, related_name="badge", verbose_name="persona",
        limit_choices_to={"tipo": "persona"},
    )  # fmt: skip
    descrizione = models.CharField(
        max_length=120, blank=True, help_text="Es. portachiavi NFC, tessera magnetica."
    )
    attivo = models.BooleanField(default=True)

    class Meta:
        verbose_name = "badge"
        verbose_name_plural = "badge"
        ordering = ["soggetto__cognome", "soggetto__nome"]
        permissions = [("gestisci_presenze", "Gestire presenze, badge e postazioni")]

    def __str__(self):
        return f"{self.codice} ({self.soggetto})"


class Timbratura(models.Model):
    """Ogni lettura ricevuta, anche scartata: è la traccia di ciò che è arrivato dai lettori."""

    class Origine(models.TextChoices):
        LETTORE = "lettore", "Lettore (API)"
        SEGRETERIA = "segreteria", "Segreteria"
        AREA = "area", "Area personale (telefono del socio)"

    class Esito(models.TextChoices):
        REGISTRATA = "registrata", "Registrata"
        DOPPIA = "doppia", "Doppia (ignorata)"
        SCONOSCIUTO = "sconosciuto", "Badge sconosciuto"
        RIFIUTATA = "rifiutata", "Rifiutata"

    uuid = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    postazione = models.ForeignKey(Postazione, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name="timbrature")  # fmt: skip
    soggetto = models.ForeignKey(Soggetto, null=True, blank=True, on_delete=models.PROTECT,
                                 related_name="+")  # fmt: skip
    codice_letto = models.CharField(max_length=64, blank=True)
    momento = models.DateTimeField(db_index=True)
    verso = models.CharField(max_length=8, choices=Verso.choices, blank=True)
    origine = models.CharField(max_length=10, choices=Origine.choices)
    esito = models.CharField(max_length=12, choices=Esito.choices)
    motivo = models.CharField(max_length=255, blank=True)
    cliente_api = models.ForeignKey("api.ClienteApi", null=True, blank=True,
                                    on_delete=models.SET_NULL, related_name="+")  # fmt: skip
    id_locale = models.CharField(max_length=64, blank=True)
    ricevuta_il = models.DateTimeField(auto_now_add=True)
    registrata_da = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                      on_delete=models.SET_NULL, related_name="+")  # fmt: skip

    class Meta:
        verbose_name = "timbratura"
        verbose_name_plural = "timbrature"
        ordering = ["-momento", "-pk"]
        constraints = [
            models.UniqueConstraint(
                fields=["cliente_api", "id_locale"], condition=~models.Q(id_locale=""),
                name="timbratura_unica_per_lettore",
            )
        ]  # fmt: skip

    def __str__(self):
        return f"{self.get_verso_display() or 'Lettura'} {self.momento:%d/%m/%Y %H:%M}"


class Presenza(models.Model):
    """Una permanenza: entrata e uscita della stessa persona."""

    class Stato(models.TextChoices):
        APERTA = "aperta", "In corso"
        CHIUSA = "chiusa", "Completa"
        INCOMPLETA = "incompleta", "Incompleta (da correggere)"
        REGISTRATA = "registrata", "Ore registrate"
        ANNULLATA = "annullata", "Annullata"

    soggetto = models.ForeignKey(Soggetto, on_delete=models.PROTECT,
                                 related_name="presenze", verbose_name="persona")  # fmt: skip
    sezione = models.ForeignKey("soci.Sezione", on_delete=models.PROTECT, related_name="+")
    postazione = models.ForeignKey(Postazione, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name="presenze")  # fmt: skip
    entrata = models.DateTimeField(null=True, blank=True, db_index=True)
    uscita = models.DateTimeField(null=True, blank=True)
    # da dove sono arrivate entrata e uscita (lettore, banco della segreteria): per il registro
    timbratura_entrata = models.ForeignKey("Timbratura", null=True, blank=True,
                                           on_delete=models.SET_NULL, related_name="+")  # fmt: skip
    timbratura_uscita = models.ForeignKey("Timbratura", null=True, blank=True,
                                          on_delete=models.SET_NULL, related_name="+")  # fmt: skip
    servizio = models.ForeignKey("volontariato.Servizio", null=True, blank=True,
                                 on_delete=models.SET_NULL, related_name="presenze")  # fmt: skip
    stato = models.CharField(max_length=10, choices=Stato.choices, default=Stato.APERTA)
    prestazione = models.ForeignKey("volontariato.Prestazione", null=True, blank=True,
                                    on_delete=models.SET_NULL, related_name="+")  # fmt: skip
    nota = models.CharField(max_length=255, blank=True)
    modificata_il = models.DateTimeField(auto_now=True)
    corretta_da = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                    on_delete=models.SET_NULL, related_name="+")  # fmt: skip

    class Meta:
        verbose_name = "presenza"
        verbose_name_plural = "presenze"
        ordering = ["-entrata", "-pk"]

    def __str__(self):
        return f"{self.soggetto} il {(self.entrata or self.uscita):%d/%m/%Y}"

    def get_absolute_url(self):
        return reverse("presenze:presenza", args=[self.pk])

    @property
    def giorno(self):
        from django.utils import timezone

        return timezone.localtime(self.entrata or self.uscita).date()

    @property
    def durata(self):
        """Ore, al quarto d'ora; None se manca l'entrata o l'uscita."""
        if not (self.entrata and self.uscita):
            return None
        quarti = round(Decimal((self.uscita - self.entrata).total_seconds()) / 900)
        return Decimal(max(quarti, 0)) / 4
