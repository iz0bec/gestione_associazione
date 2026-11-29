# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Bacheca avvisi del direttivo verso gli utenti del gestionale: avvisi con
# *              destinatari per ruolo, in evidenza, scadenza, allegati e letture per utente.
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

import secrets
from pathlib import Path

from django.conf import settings
from django.contrib.auth.models import Group
from django.db import models
from django.urls import reverse
from django.utils import timezone

from apps.core.models import ModelloBase


def _percorso_allegato(istanza, nome):
    return f"bacheca/{secrets.token_hex(16)}{Path(nome).suffix.lower()[:10]}"


class AvvisoQuerySet(models.QuerySet):
    def pubblicati(self):
        return self.filter(stato=Avviso.Stato.PUBBLICATO, pubblicato_il__lte=timezone.now())

    def in_corso(self):
        oggi = timezone.localdate()
        return self.pubblicati().filter(
            models.Q(scade_il__isnull=True) | models.Q(scade_il__gte=oggi)
        )

    def per_utente(self, utente):
        """Gli avvisi destinati all'utente: a tutti o a uno dei suoi ruoli."""
        if utente.has_perm("bacheca.pubblica_avviso"):
            return self  # chi pubblica vede anche quelli destinati ad altri ruoli
        return self.filter(
            models.Q(destinatari__isnull=True) | models.Q(destinatari__in=utente.groups.all())
        ).distinct()


class Avviso(ModelloBase):
    class Stato(models.TextChoices):
        BOZZA = "bozza", "Bozza"
        PUBBLICATO = "pubblicato", "Pubblicato"
        RITIRATO = "ritirato", "Ritirato"

    titolo = models.CharField(max_length=200)
    testo = models.TextField(
        help_text="Si può usare il grassetto (**testo**), elenchi e collegamenti."
    )
    firma = models.CharField(
        max_length=150,
        default="Il Consiglio direttivo",
        help_text="Chi firma l'avviso (es. Il Presidente).",
    )
    destinatari = models.ManyToManyField(
        Group,
        blank=True,
        related_name="avvisi_bacheca",
        verbose_name="ruoli destinatari",
        help_text="Nessuno = tutti gli utenti del gestionale.",
    )
    in_evidenza = models.BooleanField(
        "in evidenza", default=False, help_text="Resta in cima alla bacheca."
    )
    scade_il = models.DateField(
        "visibile fino al", null=True, blank=True, help_text="Dopo questa data passa nell'archivio."
    )
    stato = models.CharField(
        max_length=10, choices=Stato.choices, default=Stato.BOZZA, editable=False
    )
    pubblicato_il = models.DateTimeField(null=True, blank=True, editable=False)

    objects = AvvisoQuerySet.as_manager()

    class Meta:
        verbose_name = "avviso"
        verbose_name_plural = "avvisi"
        ordering = ["-in_evidenza", "-pubblicato_il", "-creato_il"]
        permissions = [("pubblica_avviso", "Scrivere e pubblicare gli avvisi della bacheca")]

    def __str__(self):
        return self.titolo

    def get_absolute_url(self):
        return reverse("bacheca:avviso", args=[self.pk])

    @property
    def scaduto(self):
        return self.scade_il is not None and self.scade_il < timezone.localdate()


class AllegatoAvviso(models.Model):
    avviso = models.ForeignKey(Avviso, on_delete=models.CASCADE, related_name="allegati")
    file = models.FileField(upload_to=_percorso_allegato, max_length=255)
    nome = models.CharField(max_length=255)
    dimensione = models.PositiveIntegerField(default=0)
    caricato_il = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "allegato dell'avviso"
        verbose_name_plural = "allegati degli avvisi"
        ordering = ["pk"]

    def __str__(self):
        return self.nome


class Lettura(models.Model):
    avviso = models.ForeignKey(Avviso, on_delete=models.CASCADE, related_name="letture")
    utente = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="letture_bacheca"
    )
    letto_il = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "lettura"
        verbose_name_plural = "letture"
        constraints = [models.UniqueConstraint(fields=["avviso", "utente"], name="una_lettura")]

    def __str__(self):
        return f"{self.utente} ha letto «{self.avviso}»"
