# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Raccolte fondi (art. 7 e 87 c. 6 CTS, Linee guida DM 9/6/2022): la raccolta,
# *              occasionale o abituale, con occasione, finalità e date; le righe del rendiconto
# *              (movimenti di prima nota attribuiti o liberalità in natura) con la voce dello
# *              schema dell'Allegato 1; la relazione illustrativa.
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

from decimal import Decimal

from django.core.validators import MinValueValidator
from django.db import models
from django.urls import reverse

from apps.core.models import ModelloBase

# voci dello schema di rendiconto della singola raccolta fondi occasionale (Allegato 1)
PROVENTI = [
    ("liberalita", "Liberalità monetarie"),
    ("non_monetarie", "Valore di mercato liberalità non monetarie"),
    ("altri_proventi", "Altri proventi"),
]
ONERI = [
    ("beni", "Oneri per acquisto beni"),
    ("servizi", "Oneri per acquisto servizi"),
    ("noleggi", "Oneri per noleggi, affitti o utilizzo attrezzature"),
    ("promozione", "Oneri promozionali per la raccolta"),
    ("lavoro", "Oneri per lavoro dipendente o autonomo"),
    ("rimborsi", "Oneri per rimborsi a volontari"),
    ("altri_oneri", "Altri oneri"),
]
VOCI = PROVENTI + ONERI
CHIAVI_PROVENTI = {v for v, _ in PROVENTI}


class Raccolta(ModelloBase):
    class Tipo(models.TextChoices):
        OCCASIONALE = "occasionale", "Occasionale (celebrazione, ricorrenza, campagna)"
        ABITUALE = "abituale", "Abituale (continuativa)"

    nome = models.CharField(
        "denominazione", max_length=200, help_text="Es. «Offerta dei fiori del 4 Novembre 2026»."
    )
    tipo = models.CharField(max_length=12, choices=Tipo.choices, default=Tipo.OCCASIONALE)
    occasione = models.CharField(
        "celebrazione, ricorrenza o campagna", max_length=255,
        help_text="Es. Giornata dell'Unità nazionale e delle Forze armate.",
    )  # fmt: skip
    dal = models.DateField()
    al = models.DateField()
    luogo = models.CharField(max_length=200, blank=True)
    modalita = models.TextField(
        "modalità di svolgimento", blank=True,
        help_text="Es. banchetto in piazza con offerta di coccarde di modico valore.",
    )  # fmt: skip
    finalita = models.TextField(
        "finalità", help_text="A cosa servono i fondi: comunicata a chi dona prima della raccolta."
    )
    attivita = models.TextField(
        "attività di interesse generale", blank=True,
        help_text="Dove si impiega il netto, con la nomenclatura dell'art. 5 CTS.",
    )  # fmt: skip
    responsabile = models.CharField(max_length=200, blank=True)
    evento = models.ForeignKey(
        "eventi.Evento", null=True, blank=True, on_delete=models.SET_NULL, related_name="raccolte"
    )
    progetto = models.ForeignKey(
        "progetti.Progetto", null=True, blank=True, on_delete=models.SET_NULL,
        related_name="raccolte",
    )  # fmt: skip
    costi = models.TextField(
        "dettaglio dei costi", blank=True,
        help_text="Per la relazione: numero e tipo dei beni acquistati, noleggi di stand, suolo "
        "pubblico, stampa, rimborsi ai volontari…",
    )  # fmt: skip
    dettaglio_entrate = models.TextField(
        "dettaglio delle entrate", blank=True,
        help_text="Es. numero e prezzo dei beni di modico valore offerti, offerte da persone "
        "fisiche o da enti e società.",
    )  # fmt: skip
    motivazione_disavanzo = models.TextField(
        "motivazione del disavanzo", blank=True,
        help_text="Solo se le uscite superano le entrate: perché.",
    )  # fmt: skip
    chiusa = models.BooleanField(default=False, editable=False)
    protocollo = models.ForeignKey(
        "protocollo.Protocollo", null=True, blank=True, on_delete=models.SET_NULL,
        related_name="+", editable=False,
    )  # fmt: skip

    class Meta:
        verbose_name = "raccolta fondi"
        verbose_name_plural = "raccolte fondi"
        ordering = ["-dal", "nome"]
        permissions = [("chiudi_raccolta", "Può chiudere e riaprire il rendiconto delle raccolte")]

    def __str__(self):
        return self.nome

    def get_absolute_url(self):
        return reverse("raccolte:raccolta", args=[self.pk])

    @property
    def anno(self):
        return self.dal.year


class Riga(models.Model):
    """Riga del rendiconto: un movimento di prima nota attribuito alla raccolta, oppure una
    liberalità in natura (beni ricevuti, valore di mercato) che non passa dalla cassa."""

    class Criterio(models.TextChoices):
        VALORE_NORMALE = "normale", "Valore normale (art. 9 TUIR)"
        PERIZIA = "perizia", "Perizia giurata di stima"
        RESIDUO = "residuo", "Residuo valore fiscale (bene strumentale)"
        ALTRO = "altro", "Altro criterio (D.M. 28/11/2019)"

    raccolta = models.ForeignKey(Raccolta, on_delete=models.CASCADE, related_name="righe")
    voce = models.CharField(max_length=15, choices=VOCI)
    movimento = models.OneToOneField(
        "tesoreria.Movimento", null=True, blank=True, on_delete=models.PROTECT,
        related_name="riga_raccolta",
    )  # fmt: skip
    data = models.DateField(null=True, blank=True)
    descrizione = models.CharField(
        max_length=255, blank=True, help_text="Per i beni in natura: tipologia e quantità."
    )
    importo = models.DecimalField(
        max_digits=12, decimal_places=2, null=True, blank=True,
        validators=[MinValueValidator(Decimal("0.01"))],
        help_text="Solo per i beni in natura (per i movimenti vale l'importo di prima nota).",
    )  # fmt: skip
    criterio = models.CharField(
        "criterio di valutazione", max_length=10, choices=Criterio.choices, blank=True
    )
    donatore = models.CharField(max_length=200, blank=True)

    class Meta:
        verbose_name = "riga del rendiconto della raccolta"
        verbose_name_plural = "righe del rendiconto della raccolta"
        ordering = ["voce", "data", "pk"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(movimento__isnull=False, importo__isnull=True)
                | models.Q(movimento__isnull=True, voce="non_monetarie", importo__isnull=False),
                name="riga_raccolta_coerente",
            )
        ]

    def __str__(self):
        return f"{self.get_voce_display()}: {self.valore}"

    @property
    def valore(self):
        return self.movimento.importo if self.movimento_id else self.importo

    @property
    def provento(self):
        return self.voce in CHIAVI_PROVENTI
