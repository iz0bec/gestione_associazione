# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Cinque per mille (D.Lgs. 111/2017, DPCM 23/7/2020, D.D. 257/2026): contributo per
# *              anno finanziario con data di percezione, spese di prima nota imputate alle
# *              macrovoci del rendiconto (Mod. A), accantonamento con delibera (Mod. B), relazione
# *              illustrativa, adempimenti di trasmissione e pubblicazione.
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

from decimal import Decimal

from django.core.validators import MinValueValidator
from django.db import models
from django.urls import reverse

from apps.core.models import ModelloBase

SOGLIA_OBBLIGHI = Decimal("20000")  # da 20.000 € trasmissione e pubblicazione obbligatorie

# macrovoci del rendiconto (identiche nel Mod. A e nella piattaforma ministeriale)
MACROVOCI = [
    ("1", "1. Risorse umane"),
    ("2", "2. Spese di funzionamento"),
    ("3", "3. Acquisto di beni e servizi"),
    ("4.1", "4.1 Acquisto di beni o servizi strumentali oggetto di donazione"),
    ("4.2", "4.2 Erogazioni a proprie articolazioni territoriali e a soggetti affiliati"),
    ("4.3", "4.3 Erogazioni ad enti terzi"),
    ("4.4", "4.4 Erogazioni a persone fisiche"),
    ("4.5", "4.5 Altre spese per attività di interesse generale"),
]
SOLO_TRACCIABILI = {"4.2", "4.3"}  # solo bonifico o assegno
# cosa la relazione deve spiegare per ogni macrovoce (guida alla compilazione)
DOMANDE = {
    "1": "Numero delle persone, mansioni e tipo di contratto o rapporto.",
    "2": "Quali spese di funzionamento (affitto, utenze, assicurazioni…) e per quali sedi.",
    "3": "Quali beni e servizi; per i veicoli targa e uso.",
    "4.1": "Quali beni o servizi sono stati donati, a chi e perché.",
    "4.2": "A quali articolazioni territoriali o affiliati, importi e motivi.",
    "4.3": "A quali enti terzi, importi e motivi.",
    "4.4": "Quante persone, con quali criteri e per quali bisogni (senza dati identificativi).",
    "4.5": "Quali altre attività di interesse generale.",
}


class Contributo(ModelloBase):
    anno = models.PositiveIntegerField(
        "anno finanziario", unique=True, help_text="L'anno delle dichiarazioni (es. 2024)."
    )
    importo = models.DecimalField(
        max_digits=12, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))]
    )
    scelte = models.PositiveIntegerField("numero di scelte", null=True, blank=True)
    data_percezione = models.DateField(
        "data di percezione", help_text="Data dell'accredito: da qui decorrono i 12 mesi."
    )
    movimento = models.OneToOneField(
        "tesoreria.Movimento", null=True, blank=True, on_delete=models.PROTECT,
        related_name="cinque_per_mille", verbose_name="incasso in prima nota",
    )  # fmt: skip
    spese_dal = models.DateField(
        "spese ammissibili dal", null=True, blank=True,
        help_text="Data di pubblicazione dell'elenco definitivo dei beneficiari, se si vogliono "
        "includere spese precedenti alla percezione.",
    )  # fmt: skip
    accantonamento = models.DecimalField(
        max_digits=12, decimal_places=2, default=Decimal("0"),
        help_text="Quota non spesa entro 12 mesi e accantonata per un progetto (massimo 36 mesi).",
    )  # fmt: skip
    finalita_accantonamento = models.TextField("progetto dell'accantonamento", blank=True)
    delibera = models.ForeignKey(
        "organi.Delibera", null=True, blank=True, on_delete=models.SET_NULL, related_name="+",
        verbose_name="delibera di accantonamento",
    )  # fmt: skip
    delibera_testo = models.CharField(
        "estremi della delibera", max_length=200, blank=True,
        help_text="Se la delibera non è nel gestionale.",
    )  # fmt: skip
    progetto = models.ForeignKey(
        "progetti.Progetto", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    relazione = models.JSONField(default=dict, blank=True)  # macrovoce → testo
    relazione_generale = models.TextField(
        "relazione: introduzione", blank=True,
        help_text="Attività dell'ente e come il contributo le ha sostenute.",
    )  # fmt: skip
    relazione_accantonamento = models.TextField("relazione sull'accantonamento", blank=True)
    redatto_il = models.DateField("rendiconto redatto il", null=True, blank=True)
    trasmesso_il = models.DateField(null=True, blank=True)
    pubblicato_il = models.DateField(null=True, blank=True)
    indirizzo_pubblicazione = models.URLField("pagina di pubblicazione", blank=True)
    comunicato_il = models.DateField("pubblicazione comunicata il", null=True, blank=True)
    pubblico = models.BooleanField(
        "nella pagina pubblica", default=False,
        help_text="Importo, spese per macrovoce e relazione nella pagina /cinque-per-mille/.",
    )  # fmt: skip
    protocollo = models.ForeignKey(
        "protocollo.Protocollo", null=True, blank=True, on_delete=models.SET_NULL,
        related_name="+", editable=False,
    )  # fmt: skip

    class Meta:
        verbose_name = "contributo del cinque per mille"
        verbose_name_plural = "contributi del cinque per mille"
        ordering = ["-anno"]

    def __str__(self):
        return f"Cinque per mille {self.anno}"

    def get_absolute_url(self):
        return reverse("cinquepermille:contributo", args=[self.pk])

    @property
    def sopra_soglia(self):
        return self.importo >= SOGLIA_OBBLIGHI


class Imputazione(models.Model):
    """Spesa di prima nota (anche in parte) pagata con il contributo."""

    contributo = models.ForeignKey(Contributo, on_delete=models.CASCADE, related_name="spese")
    movimento = models.ForeignKey(
        "tesoreria.Movimento", on_delete=models.PROTECT, related_name="imputazioni_5x1000"
    )
    macrovoce = models.CharField(max_length=3, choices=MACROVOCI)
    importo = models.DecimalField(
        "importo imputato", max_digits=12, decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
    )  # fmt: skip
    descrizione = models.CharField(max_length=255, blank=True)
    da_accantonamento = models.BooleanField(
        "dall'accantonamento", default=False,
        help_text="Spesa del progetto finanziato con la quota accantonata (Mod. B).",
    )  # fmt: skip

    class Meta:
        verbose_name = "spesa imputata al cinque per mille"
        verbose_name_plural = "spese imputate al cinque per mille"
        ordering = ["macrovoce", "movimento__data", "pk"]

    def __str__(self):
        return f"{self.macrovoce}: {self.importo}"
