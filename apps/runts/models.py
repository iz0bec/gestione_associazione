# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Pratica RUNTS: sezione scelta, dati non presenti altrove (lavoratori, patrimonio),
# *              controllo guidato dello statuto, fascicolo dei documenti, iscrizione e variazioni
# *              da comunicare. Non sostituisce il portale RUNTS, il notaio o il consulente.
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

import uuid
from pathlib import Path

from django.conf import settings
from django.db import models

from apps.core.models import ModelloBase

# clausole dello statuto e dell'atto costitutivo da controllare (artt. 8, 9, 12, 21–26, 32, 35 CTS)
CLAUSOLE = [
    ("denominazione", "Denominazione con «Ente del Terzo settore» o «ETS» (per ODV e APS la "
                      "dicitura o l'acronimo della sezione)", "art. 12, 32 c. 3, 35 c. 5"),
    ("assenza_lucro", "Assenza di scopo di lucro e finalità civiche, solidaristiche e di utilità "
                      "sociale", "art. 4, 21"),
    ("attivita", "Attività di interesse generale indicate fra quelle dell'art. 5", "art. 5, 21"),
    ("attivita_diverse", "Attività diverse: ammesse solo se lo statuto le prevede, secondarie e "
                         "strumentali (spuntare anche se non se ne svolgono)", "art. 6"),
    ("sede", "Sede legale", "art. 21"),
    ("patrimonio", "Patrimonio iniziale", "art. 21"),
    ("utili", "Divieto di distribuire, anche indirettamente, utili e avanzi", "art. 8"),
    ("devoluzione", "Devoluzione del patrimonio residuo ad altri ETS in caso di estinzione, previo "
                    "parere dell'ufficio RUNTS", "art. 9"),
    ("ammissione", "Requisiti e procedura di ammissione dei nuovi associati, con decisione "
                   "motivata e possibilità di ricorso all'assemblea", "art. 21, 23"),
    ("diritti", "Diritti e obblighi degli associati, compreso l'esame dei libri sociali",
     "art. 15, 21"),  # fmt: skip
    ("assemblea", "Assemblea: voto (un voto per associato), deleghe, competenze inderogabili",
     "art. 24, 25"),  # fmt: skip
    ("amministrazione", "Organo di amministrazione, rappresentanza legale e limiti dei poteri",
     "art. 26"),  # fmt: skip
    ("controllo", "Organo di controllo e revisione legale (obbligatori solo oltre le soglie)",
     "art. 30, 31"),  # fmt: skip
    ("libri", "Libri sociali obbligatori", "art. 15"),
    ("bilancio", "Bilancio o rendiconto annuale e sua approvazione", "art. 13"),
    ("volontari", "Volontari: attività gratuita, solo rimborsi delle spese documentate, "
                  "assicurazione", "art. 17, 18"),
]  # fmt: skip


class Pratica(ModelloBase):
    """Una sola pratica per installazione (l'ente che usa il gestionale)."""

    class Sezione(models.TextChoices):
        ODV = "odv", "Organizzazioni di volontariato (ODV)"
        APS = "aps", "Associazioni di promozione sociale (APS)"
        ETS = "ets", "Altri enti del Terzo settore"

    class Stato(models.TextChoices):
        PREPARAZIONE = "preparazione", "In preparazione"
        PRESENTATA = "presentata", "Domanda presentata"
        ISCRITTA = "iscritta", "Iscritta"

    sezione = models.CharField("sezione del RUNTS", max_length=3, choices=Sezione.choices,
                               default=Sezione.APS)  # fmt: skip
    personalita_giuridica = models.BooleanField(
        "chiede la personalità giuridica", default=False,
        help_text="Serve un patrimonio minimo di 15.000 € (art. 22 CTS), con il notaio.",
    )  # fmt: skip
    lavoratori = models.PositiveIntegerField(
        "lavoratori", default=0,
        help_text="Dipendenti e collaboratori retribuiti, anche occasionali, oggi.",
    )  # fmt: skip
    patrimonio = models.DecimalField("patrimonio disponibile", max_digits=12, decimal_places=2,
                                     null=True, blank=True)  # fmt: skip
    statuto = models.JSONField(default=dict, blank=True, editable=False)
    stato = models.CharField(max_length=12, choices=Stato.choices, default=Stato.PREPARAZIONE)
    presentata_il = models.DateField("domanda presentata il", null=True, blank=True)
    protocollo = models.ForeignKey(
        "protocollo.Protocollo", null=True, blank=True, on_delete=models.SET_NULL,
        related_name="+", verbose_name="protocollo della domanda",
    )  # fmt: skip
    iscritta_il = models.DateField("iscritta il", null=True, blank=True)
    note = models.TextField(blank=True)

    class Meta:
        verbose_name = "pratica RUNTS"
        verbose_name_plural = "pratica RUNTS"

    def __str__(self):
        return "Pratica RUNTS"


def percorso_documento(istanza, nome):
    return f"runts/{uuid.uuid4().hex}{Path(nome).suffix.lower()[:10]}"


class Documento(models.Model):
    class Tipo(models.TextChoices):
        STATUTO = "statuto", "Statuto"
        ATTO = "atto", "Atto costitutivo"
        VERBALE = "verbale", "Verbale (approvazione dello statuto, nomina delle cariche)"
        RENDICONTO = "rendiconto", "Rendiconto o bilancio approvato"
        RELAZIONE = "relazione", "Relazione sulle attività"
        ALTRO = "altro", "Altro"

    pratica = models.ForeignKey(Pratica, on_delete=models.CASCADE, related_name="documenti")
    tipo = models.CharField(max_length=10, choices=Tipo.choices)
    descrizione = models.CharField(max_length=200, blank=True)
    file = models.FileField(upload_to=percorso_documento, max_length=255)
    nome_originale = models.CharField(max_length=255, editable=False)
    caricato_il = models.DateTimeField(auto_now_add=True)
    caricato_da = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL,
                                    related_name="+", editable=False)  # fmt: skip

    class Meta:
        verbose_name = "documento della pratica RUNTS"
        verbose_name_plural = "documenti della pratica RUNTS"
        ordering = ["tipo", "-caricato_il"]

    def __str__(self):
        return self.descrizione or self.get_tipo_display()


class Variazione(models.Model):
    """Fatto da comunicare al RUNTS dopo l'iscrizione (cariche, statuto, sede…)."""

    pratica = models.ForeignKey(Pratica, on_delete=models.CASCADE, related_name="variazioni")
    avvenuta_il = models.DateField("avvenuta il")
    descrizione = models.CharField(max_length=255)
    comunicata_il = models.DateField("comunicata il", null=True, blank=True)
    registrata_da = models.ForeignKey(settings.AUTH_USER_MODEL, null=True,
                                      on_delete=models.SET_NULL, related_name="+",
                                      editable=False)  # fmt: skip

    class Meta:
        verbose_name = "variazione da comunicare al RUNTS"
        verbose_name_plural = "variazioni da comunicare al RUNTS"
        ordering = ["-avvenuta_il", "-pk"]

    def __str__(self):
        return self.descrizione
