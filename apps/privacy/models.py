# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Privacy: richieste degli interessati (artt. 15-22 GDPR, risposta entro un mese) e
# *              violazioni dei dati personali (artt. 33-34, notifica entro 72 ore), numerate per
# *              anno.
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

from datetime import timedelta

from django.db import models
from django.urls import reverse

from apps.core.models import ModelloBase


class RichiestaInteressato(ModelloBase):
    class Diritto(models.TextChoices):
        ACCESSO = "accesso", "Accesso ai dati (art. 15)"
        RETTIFICA = "rettifica", "Rettifica (art. 16)"
        CANCELLAZIONE = "cancellazione", "Cancellazione (art. 17)"
        LIMITAZIONE = "limitazione", "Limitazione (art. 18)"
        PORTABILITA = "portabilita", "Portabilità (art. 20)"
        OPPOSIZIONE = "opposizione", "Opposizione (art. 21)"
        CONSENSO = "consenso", "Revoca del consenso (art. 7)"
        ALTRO = "altro", "Altro"

    class Esito(models.TextChoices):
        ACCOLTA = "accolta", "Accolta"
        PARZIALE = "parziale", "Accolta in parte"
        RESPINTA = "respinta", "Respinta (motivata)"
        NON_DOVUTA = "non_dovuta", "Non dovuta (es. identità non verificata)"

    anno = models.PositiveIntegerField(editable=False)
    numero = models.PositiveIntegerField(editable=False)
    ricevuta_il = models.DateField("ricevuta il")
    soggetto = models.ForeignKey(
        "anagrafica.Soggetto",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
        verbose_name="persona in anagrafica",
    )
    richiedente = models.CharField(
        "chi chiede", max_length=200, help_text="Nome come scritto nella richiesta."
    )
    diritto = models.CharField(max_length=15, choices=Diritto.choices)
    canale = models.CharField(
        max_length=100, blank=True, help_text="Es. email, PEC, lettera, di persona."
    )
    protocollo = models.ForeignKey(
        "protocollo.Protocollo",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
        verbose_name="protocollo della richiesta",
    )
    descrizione = models.TextField()
    scadenza = models.DateField(
        help_text="Un mese dalla ricezione; prorogabile di due mesi motivando."
    )
    proroga = models.CharField("motivo della proroga", max_length=255, blank=True)
    evasa_il = models.DateField("risposta data il", null=True, blank=True)
    esito = models.CharField(max_length=10, choices=Esito.choices, blank=True)
    risposta = models.TextField("cosa si è risposto o fatto", blank=True)
    protocollo_risposta = models.ForeignKey(
        "protocollo.Protocollo", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        verbose_name = "richiesta di un interessato"
        verbose_name_plural = "richieste degli interessati"
        ordering = ["-anno", "-numero"]
        constraints = [
            models.UniqueConstraint(fields=["anno", "numero"], name="richiesta_privacy_unica")
        ]

    def __str__(self):
        return f"Richiesta {self.numero}/{self.anno} - {self.richiedente}"

    def get_absolute_url(self):
        return reverse("privacy:richiesta", args=[self.pk])

    @staticmethod
    def scadenza_per(giorno):
        return giorno + timedelta(days=30)


class Violazione(ModelloBase):
    class Rischio(models.TextChoices):
        IMPROBABILE = "improbabile", "Improbabile che presenti rischi (non si notifica)"
        RISCHIO = "rischio", "Rischio per i diritti delle persone (notifica al Garante)"
        ELEVATO = "elevato", "Rischio elevato (notifica e comunicazione agli interessati)"

    anno = models.PositiveIntegerField(editable=False)
    numero = models.PositiveIntegerField(editable=False)
    scoperta_il = models.DateTimeField("scoperta il")
    avvenuta = models.CharField("quando è avvenuta", max_length=100, blank=True)
    descrizione = models.TextField("cosa è successo")
    riservatezza = models.BooleanField(
        "perdita di riservatezza", default=False, help_text="Dati visti o presi da chi non doveva."
    )
    integrita = models.BooleanField(
        "perdita di integrità", default=False, help_text="Dati alterati."
    )
    disponibilita = models.BooleanField(
        "perdita di disponibilità", default=False, help_text="Dati persi o non accessibili."
    )
    dati = models.TextField("dati coinvolti", help_text="Tipi di dati e di persone.")
    interessati = models.PositiveIntegerField("persone coinvolte (stima)", null=True, blank=True)
    conseguenze = models.TextField("conseguenze probabili", blank=True)
    rischio = models.CharField(max_length=12, choices=Rischio.choices)
    misure = models.TextField("misure adottate o proposte", blank=True)
    notificata_il = models.DateTimeField("notificata al Garante il", null=True, blank=True)
    motivo_non_notifica = models.TextField("perché non si notifica", blank=True)
    comunicata_il = models.DateField("comunicata agli interessati il", null=True, blank=True)
    chiusa_il = models.DateField("chiusa il", null=True, blank=True)

    class Meta:
        verbose_name = "violazione dei dati"
        verbose_name_plural = "violazioni dei dati"
        ordering = ["-anno", "-numero"]
        constraints = [models.UniqueConstraint(fields=["anno", "numero"], name="violazione_unica")]

    def __str__(self):
        return f"Violazione {self.numero}/{self.anno}"

    def get_absolute_url(self):
        return reverse("privacy:violazione", args=[self.pk])

    @property
    def termine_notifica(self):
        return self.scoperta_il + timedelta(hours=72)
