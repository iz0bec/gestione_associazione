# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Servizio civile universale come ente di accoglienza: progetto con orario e limiti,
# *              operatori volontari (non soci, non volontari ETS: art. 17 CTS), foglio presenze
# *              giornaliero con servizio, permessi e malattia. Non sostituisce le piattaforme del
# *              Dipartimento: prepara fogli e riepiloghi per l'ente titolare.
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

from decimal import Decimal

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.urls import reverse

from apps.core.models import ModelloBase


class Progetto(ModelloBase):
    class Orario(models.TextChoices):
        SETTIMANALE = "settimanale", "25 ore settimanali"
        MONTE_ORE = "monte_ore", "Monte ore (20–36 ore a settimana)"

    titolo = models.CharField(max_length=200)
    codice = models.CharField("codice del progetto", max_length=50, blank=True)
    ente_titolare = models.CharField(max_length=200)
    settore = models.CharField(
        max_length=200, blank=True, help_text="Es. D – Patrimonio storico, artistico e culturale."
    )
    sede = models.CharField("sede di attuazione", max_length=200)
    dal = models.DateField("avvio")
    al = models.DateField("fine")
    orario = models.CharField(max_length=12, choices=Orario.choices, default=Orario.SETTIMANALE)
    ore_settimanali = models.DecimalField(
        max_digits=4, decimal_places=1, default=Decimal("25"),
        validators=[MinValueValidator(Decimal("20")), MaxValueValidator(Decimal("36"))],
    )  # fmt: skip
    monte_ore = models.PositiveIntegerField(
        null=True, blank=True, help_text="Es. 1145 ore in 12 mesi, 765 in 8."
    )
    giorni_settimana = models.PositiveSmallIntegerField(
        "giorni di servizio a settimana", default=5,
        validators=[MinValueValidator(5), MaxValueValidator(6)],
    )  # fmt: skip
    giorni_permesso = models.PositiveSmallIntegerField(
        "giorni di permesso", default=20, help_text="20 in 12 mesi, in proporzione per i più brevi."
    )
    giorni_malattia = models.PositiveSmallIntegerField(
        "giorni di malattia", default=15,
        help_text="Come da disposizioni sui rapporti enti-operatori volontari in vigore: "
        "verificare sul testo e sul progetto.",
    )  # fmt: skip
    olp = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="progetti_scu", verbose_name="OLP (utente)",
        help_text="L'operatore locale di progetto: vede e compila solo i suoi volontari.",
    )  # fmt: skip
    olp_nome = models.CharField("OLP", max_length=200)

    class Meta:
        verbose_name = "progetto di servizio civile"
        verbose_name_plural = "progetti di servizio civile"
        ordering = ["-dal", "titolo"]
        permissions = [
            ("gestisci_scu", "Può gestire tutto il servizio civile (anche i dati riservati)"),
        ]

    def __str__(self):
        return self.titolo

    def get_absolute_url(self):
        return reverse("serviziocivile:progetto", args=[self.pk])


class Operatore(ModelloBase):
    class Stato(models.TextChoices):
        IN_SERVIZIO = "servizio", "In servizio"
        CONCLUSO = "concluso", "Concluso"
        INTERROTTO = "interrotto", "Interrotto"

    progetto = models.ForeignKey(Progetto, on_delete=models.PROTECT, related_name="operatori")
    soggetto = models.ForeignKey(
        "anagrafica.Soggetto", on_delete=models.PROTECT, related_name="servizio_civile",
        verbose_name="operatore volontario",
    )  # fmt: skip
    dal = models.DateField("in servizio dal")
    al = models.DateField("fino al")
    stato = models.CharField(max_length=10, choices=Stato.choices, default=Stato.IN_SERVIZIO)
    interrotto_il = models.DateField(null=True, blank=True)
    motivo_interruzione = models.CharField(max_length=255, blank=True)
    minori_opportunita = models.BooleanField(
        "giovane con minori opportunità", default=False,
        help_text="Dato riservato: lo vede solo chi gestisce il servizio civile.",
    )  # fmt: skip
    note_riservate = models.TextField(blank=True)

    class Meta:
        verbose_name = "operatore volontario"
        verbose_name_plural = "operatori volontari"
        ordering = ["soggetto__cognome", "soggetto__nome"]
        constraints = [
            models.UniqueConstraint(fields=["progetto", "soggetto"], name="operatore_unico")
        ]

    def __str__(self):
        return self.soggetto.nome_completo

    def get_absolute_url(self):
        return reverse("serviziocivile:operatore", args=[self.pk])


class Giornata(models.Model):
    class Tipo(models.TextChoices):
        SERVIZIO = "servizio", "Servizio"
        PERMESSO = "permesso", "Permesso"
        MALATTIA = "malattia", "Malattia"
        FESTIVO = "festivo", "Festivo o chiusura della sede"
        ASSENZA = "assenza", "Assenza non giustificata"

    operatore = models.ForeignKey(Operatore, on_delete=models.CASCADE, related_name="giornate")
    data = models.DateField()
    tipo = models.CharField(max_length=10, choices=Tipo.choices, default=Tipo.SERVIZIO)
    ore = models.DecimalField(
        max_digits=4, decimal_places=2, default=Decimal("0"),
        validators=[MinValueValidator(Decimal("0")), MaxValueValidator(Decimal("12"))],
    )  # fmt: skip
    attivita = models.CharField("attività svolte", max_length=255, blank=True)
    dal_terminale = models.BooleanField(default=False, editable=False)
    registrata_da = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="+", editable=False,
    )  # fmt: skip

    class Meta:
        verbose_name = "giornata del servizio civile"
        verbose_name_plural = "giornate del servizio civile"
        ordering = ["data"]
        constraints = [models.UniqueConstraint(fields=["operatore", "data"], name="giornata_unica")]

    def __str__(self):
        return f"{self.data:%d/%m/%Y} {self.get_tipo_display()}"


class Richiesta(models.Model):
    """Richiesta dell'operatore dall'area personale, decisa dall'OLP o dal responsabile."""

    class Tipo(models.TextChoices):
        PERMESSO = "permesso", "Permesso"
        MALATTIA = "malattia", "Comunicazione di malattia"
        ALTRO = "altro", "Altra richiesta (recupero, orario, documenti…)"

    class Stato(models.TextChoices):
        IN_ATTESA = "attesa", "In attesa"
        ACCOLTA = "accolta", "Accolta"
        RESPINTA = "respinta", "Respinta"

    operatore = models.ForeignKey(Operatore, on_delete=models.CASCADE, related_name="richieste")
    tipo = models.CharField(max_length=10, choices=Tipo.choices)
    dal = models.DateField()
    al = models.DateField()
    note = models.TextField(blank=True)
    stato = models.CharField(max_length=10, choices=Stato.choices, default=Stato.IN_ATTESA)
    risposta = models.CharField(max_length=255, blank=True)
    creata_il = models.DateTimeField(auto_now_add=True)
    decisa_il = models.DateTimeField(null=True, blank=True)
    decisa_da = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                  on_delete=models.SET_NULL, related_name="+")  # fmt: skip

    class Meta:
        verbose_name = "richiesta dell'operatore volontario"
        verbose_name_plural = "richieste degli operatori volontari"
        ordering = ["-creata_il"]

    def __str__(self):
        return f"{self.get_tipo_display()} {self.dal:%d/%m/%Y}–{self.al:%d/%m/%Y}"
