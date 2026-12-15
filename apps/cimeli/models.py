# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Cimeli: scheda storica di un bene del Patrimonio (datazione, provenienza e storia,
# *              iscrizioni, materiali), tutela come bene culturale (art. 10 e 12 D.Lgs. 42/2004),
# *              armi storiche o disattivate (estremi e custodia riservata), più foto.
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

import secrets

from django.conf import settings
from django.db import models

ANNI_TUTELA = 70  # art. 12 c. 1 D.Lgs. 42/2004: cose di autore non più vivente, oltre 70 anni


class SchedaCimelio(models.Model):
    class Tutela(models.TextChoices):
        NON_RICHIESTA = "non_richiesta", "Verifica non ancora richiesta"
        IN_CORSO = "in_corso", "Verifica in corso presso la Soprintendenza"
        DICHIARATO = "dichiarato", "Interesse culturale dichiarato"
        ESCLUSO = "escluso", "Interesse culturale escluso (bene libero)"

    class Arma(models.TextChoices):
        NO = "", "Non è un'arma"
        ANTICA = "antica", "Arma antica o storica"
        DISATTIVATA = "disattivata", "Arma disattivata (certificato del Banco di prova)"
        ALTRO = "altro", "Altra arma o parte d'arma (da chiarire)"

    bene = models.OneToOneField("patrimonio.Bene", on_delete=models.CASCADE, related_name="cimelio")
    datazione = models.CharField(
        max_length=100, blank=True, help_text="Come si conosce: «1915-1918», «circa 1940», «1943»."
    )
    anno = models.PositiveSmallIntegerField(
        "anno di esecuzione", null=True, blank=True,
        help_text="L'anno più recente possibile: serve a calcolare i 70 anni della tutela.",
    )  # fmt: skip
    autore = models.CharField("autore o manifattura", max_length=200, blank=True)
    autore_vivente = models.BooleanField(
        "autore vivente", default=False,
        help_text="Le opere di autore vivente non sono soggette alla verifica dei 70 anni.",
    )  # fmt: skip
    appartenuto_a = models.CharField(
        "appartenuto a", max_length=200, blank=True, help_text="Persona, reparto o ente."
    )
    storia = models.TextField(
        "provenienza e storia", blank=True,
        help_text="Come è arrivato all'associazione, chi lo ha donato, vicende e fonti.",
    )  # fmt: skip
    iscrizioni = models.TextField("iscrizioni, segni e marchi", blank=True)
    materiali = models.CharField("materiali e tecnica", max_length=200, blank=True)
    dimensioni = models.CharField(max_length=100, blank=True, help_text="Es. 120 × 90 cm.")
    stato_conservazione = models.TextField(
        "stato di conservazione", blank=True, help_text="Danni, lacune, restauri e interventi."
    )
    tutela = models.CharField(
        "verifica dell'interesse culturale", max_length=15, choices=Tutela.choices,
        default=Tutela.NON_RICHIESTA,
    )  # fmt: skip
    tutela_estremi = models.CharField(
        "estremi della verifica", max_length=200, blank=True,
        help_text="Protocollo della richiesta o del provvedimento della Soprintendenza.",
    )  # fmt: skip
    tutela_data = models.DateField("data del provvedimento", null=True, blank=True)
    arma = models.CharField("arma", max_length=12, choices=Arma.choices, blank=True, default="")
    arma_estremi = models.CharField(
        "estremi della denuncia o del certificato", max_length=200, blank=True,
        help_text="Denuncia di detenzione o certificato di disattivazione del Banco di prova.",
    )  # fmt: skip
    arma_custodia = models.CharField(
        "custodia", max_length=200, blank=True,
        help_text="Dove e come è custodita: riservato, mai nella scheda pubblica né nel catalogo.",
    )  # fmt: skip
    catalogo = models.BooleanField(
        "nel catalogo pubblico", default=False,
        help_text="Compare nel catalogo dei cimeli (serve anche la scheda pubblica del bene).",
    )  # fmt: skip
    modificata_il = models.DateTimeField(auto_now=True)
    modificata_da = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="+", editable=False,
    )  # fmt: skip

    class Meta:
        verbose_name = "scheda del cimelio"
        verbose_name_plural = "schede dei cimeli"

    def __str__(self):
        return f"Cimelio {self.bene}"


def percorso_foto(istanza, nome):
    return f"cimeli/foto/{istanza.token}.jpg"


def nuovo_token():
    return secrets.token_urlsafe(12)


class FotoCimelio(models.Model):
    bene = models.ForeignKey(
        "patrimonio.Bene", on_delete=models.CASCADE, related_name="foto_cimelio"
    )
    file = models.ImageField(upload_to=percorso_foto, max_length=255)
    didascalia = models.CharField(
        max_length=200, blank=True, help_text="Es. retro, particolare dell'iscrizione."
    )
    ordine = models.PositiveSmallIntegerField(default=0)
    pubblica = models.BooleanField(
        "pubblica", default=False, help_text="Si vede nella scheda pubblica e nel catalogo."
    )
    token = models.CharField(max_length=32, unique=True, default=nuovo_token, editable=False)
    caricata_il = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "foto del cimelio"
        verbose_name_plural = "foto dei cimeli"
        ordering = ["ordine", "pk"]

    def __str__(self):
        return self.didascalia or f"Foto {self.pk}"
