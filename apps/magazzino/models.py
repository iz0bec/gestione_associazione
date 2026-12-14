# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Modelli delle scorte: luoghi (anche dei beni del patrimonio), articoli di
# *              consumo con lotti e scadenze, movimenti di carico e scarico (mai cancellati,
# *              solo annullati), acquisti con la proposta di prima nota, conte periodiche,
# *              delegato al magazzino. Tutto appartiene a una sezione (vuota = l'ente).
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

from decimal import Decimal

from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q
from django.urls import reverse

from apps.anagrafica.models import Soggetto
from apps.core.models import ModelloBase


class Luogo(ModelloBase):
    """Dove si tengono le cose: sede, deposito, mezzo, zaino (un solo livello)."""

    class Tipo(models.TextChoices):
        SEDE = "sede", "Sede"
        DEPOSITO = "deposito", "Deposito o magazzino"
        MEZZO = "mezzo", "Mezzo"
        ZAINO = "zaino", "Zaino o borsa"
        ALTRO = "altro", "Altro"

    sezione = models.ForeignKey("soci.Sezione", null=True, blank=True, on_delete=models.PROTECT,
                                related_name="luoghi")  # fmt: skip
    nome = models.CharField(max_length=100)
    tipo = models.CharField(max_length=10, choices=Tipo.choices, default=Tipo.DEPOSITO)
    note = models.CharField(max_length=255, blank=True)
    attivo = models.BooleanField(default=True)

    class Meta:
        verbose_name = "luogo"
        verbose_name_plural = "luoghi"
        ordering = ["nome"]
        constraints = [
            models.UniqueConstraint(
                fields=["sezione", "nome"], nulls_distinct=False, name="luogo_unico_per_sezione"
            ),  # fmt: skip
        ]

    def __str__(self):
        return self.nome


class Articolo(ModelloBase):
    """Materiale di consumo della sezione, gestito a quantità (senza numero di inventario)."""

    class Categoria(models.TextChoices):
        MONOUSO = "monouso", "Monouso e protezione"
        PRIMO_SOCCORSO = "primo_soccorso", "Primo soccorso e farmaci"
        PULIZIA = "pulizia", "Pulizia e igiene"
        CANCELLERIA = "cancelleria", "Cancelleria"
        GADGET = "gadget", "Gadget e materiale promozionale"
        CERIMONIE = "cerimonie", "Materiale per le cerimonie"
        ALIMENTARI = "alimentari", "Alimentari e bevande"
        ALTRO = "altro", "Altro"

    class Unita(models.TextChoices):
        PEZZI = "pezzi", "pezzi"
        PAIA = "paia", "paia"
        CONFEZIONI = "confezioni", "confezioni"
        SCATOLE = "scatole", "scatole"
        RISME = "risme", "risme"
        LITRI = "litri", "litri"
        CHILI = "kg", "kg"
        METRI = "metri", "metri"

    sezione = models.ForeignKey("soci.Sezione", null=True, blank=True, on_delete=models.PROTECT,
                                related_name="articoli_scorta")  # fmt: skip
    nome = models.CharField(max_length=150)
    codice = models.CharField(
        max_length=50, blank=True, help_text="Facoltativo (es. del fornitore)."
    )
    categoria = models.CharField(max_length=15, choices=Categoria.choices, default=Categoria.ALTRO)
    unita = models.CharField("unità di misura", max_length=12, choices=Unita.choices,
                             default=Unita.PEZZI)  # fmt: skip
    scorta_minima = models.PositiveIntegerField(
        null=True, blank=True,
        help_text="Sotto questa quantità (in tutti i luoghi) si segnala di riordinare.",
    )  # fmt: skip
    lotti = models.BooleanField(
        "segue lotti e scadenze", default=False,
        help_text="Per farmaci, disinfettanti, alimenti: ogni carico indica lotto e scadenza e si "
        "consuma prima ciò che scade prima.",
    )  # fmt: skip
    note = models.TextField(blank=True)
    attivo = models.BooleanField(default=True)
    costo_medio = models.DecimalField(
        "costo medio", max_digits=12, decimal_places=4, null=True, blank=True, editable=False,
        help_text="Costo medio ponderato dei carichi con un prezzo o un valore (IVA compresa).",
    )  # fmt: skip
    avvisato_scorta_il = models.DateField(null=True, blank=True, editable=False)
    bene_origine = models.OneToOneField(
        "patrimonio.Bene", null=True, blank=True, on_delete=models.PROTECT, editable=False,
        related_name="articolo_scorte", verbose_name="DPI monouso d'origine",
    )  # fmt: skip

    class Meta:
        verbose_name = "articolo"
        verbose_name_plural = "articoli"
        ordering = ["nome"]
        permissions = [
            ("movimenta_scorte", "Può registrare carichi, scarichi, trasferimenti e conte"),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["sezione", "nome"], nulls_distinct=False, name="articolo_unico_per_sezione"
            ),  # fmt: skip
        ]

    def __str__(self):
        return self.nome

    def get_absolute_url(self):
        return reverse("magazzino:articolo", args=[self.pk])


class Lotto(models.Model):
    articolo = models.ForeignKey(Articolo, on_delete=models.CASCADE, related_name="lotti_articolo")
    codice = models.CharField("lotto", max_length=60)
    scadenza = models.DateField(null=True, blank=True)
    avvisato_il = models.DateField(null=True, blank=True, editable=False)

    class Meta:
        verbose_name = "lotto"
        verbose_name_plural = "lotti"
        ordering = [models.F("scadenza").asc(nulls_last=True), "codice"]
        constraints = [
            models.UniqueConstraint(fields=["articolo", "codice"], name="lotto_unico_per_articolo")
        ]

    def __str__(self):
        return f"{self.codice} (scad. {self.scadenza:%d/%m/%Y})" if self.scadenza else self.codice


class Acquisto(ModelloBase):
    """Acquisto di materiale: carichi a prezzo e proposta del movimento di prima nota, che la
    tesoreria registra (o aggancia a uno già registrato). Mai il contrario."""

    class Stato(models.TextChoices):
        DA_REGISTRARE = "da_registrare", "Prima nota da registrare"
        REGISTRATO = "registrato", "Registrato in prima nota"

    sezione = models.ForeignKey("soci.Sezione", null=True, blank=True, on_delete=models.PROTECT,
                                related_name="+")  # fmt: skip
    data = models.DateField()
    fornitore = models.ForeignKey(Soggetto, null=True, blank=True, on_delete=models.SET_NULL,
                                  related_name="+")  # fmt: skip
    fornitore_testo = models.CharField("fornitore", max_length=200)
    documento = models.CharField(max_length=100, blank=True, help_text="Es. fattura n. 12/2026.")
    importo = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0"),
                                  editable=False)  # fmt: skip
    note = models.CharField(max_length=255, blank=True)
    stato = models.CharField(max_length=15, choices=Stato.choices, default=Stato.DA_REGISTRARE,
                             editable=False)  # fmt: skip
    movimento = models.ForeignKey(
        "tesoreria.Movimento", null=True, blank=True, editable=False,
        on_delete=models.SET_NULL, related_name="acquisti_scorte",
    )  # fmt: skip

    class Meta:
        verbose_name = "acquisto"
        verbose_name_plural = "acquisti"
        ordering = ["-data", "-pk"]

    def __str__(self):
        return f"Acquisto del {self.data:%d/%m/%Y} da {self.fornitore_testo}"

    def get_absolute_url(self):
        return reverse("magazzino:acquisto", args=[self.pk])


class Conta(ModelloBase):
    """Conta fisica di un luogo: righe fotografate (attesa, contata) e rettifiche registrate."""

    sezione = models.ForeignKey("soci.Sezione", null=True, blank=True, on_delete=models.PROTECT,
                                related_name="+")  # fmt: skip
    luogo = models.ForeignKey(Luogo, on_delete=models.PROTECT, related_name="conte")
    data = models.DateField()
    eseguita_da = models.CharField(max_length=200, help_text="Chi ha contato.")
    note = models.TextField(blank=True)
    righe = models.JSONField(default=list, editable=False)

    class Meta:
        verbose_name = "conta"
        verbose_name_plural = "conte"
        ordering = ["-data", "-pk"]

    def __str__(self):
        return f"Conta di {self.luogo} del {self.data:%d/%m/%Y}"

    @property
    def differenze(self):
        return [r for r in self.righe if r["contata"] != r["attesa"]]


class Movimento(ModelloBase):
    """Carico o scarico di un articolo in un luogo (un trasferimento sono due movimenti)."""

    class Causale(models.TextChoices):
        INIZIALE = "iniziale", "Giacenza iniziale"
        ACQUISTO = "acquisto", "Acquisto"
        DONAZIONE = "donazione", "Donazione ricevuta"
        RICEVUTO = "ricevuto", "Ricevuto da un'altra sezione"
        ARRIVO = "arrivo", "Trasferimento (arrivo)"
        RETTIFICA_PIU = "rettifica_piu", "Rettifica di conta (in più)"
        CONSUMO = "consumo", "Consumo"
        SERVIZIO = "servizio", "Consumo in un servizio"
        EVENTO = "evento", "Uso in un evento"
        PERSONA = "persona", "Dato a una persona"
        CEDUTO = "ceduto", "Ceduto a un'altra sezione"
        PARTENZA = "partenza", "Trasferimento (partenza)"
        SCADUTO = "scaduto", "Scaduto"
        DANNEGGIATO = "danneggiato", "Danneggiato o inutilizzabile"
        SMARRITO = "smarrito", "Smarrito o rubato"
        RETTIFICA_MENO = "rettifica_meno", "Rettifica di conta (in meno)"

    CARICHI = ("iniziale", "acquisto", "donazione", "ricevuto", "arrivo", "rettifica_piu")
    SCARTI = ("scaduto", "danneggiato", "smarrito", "rettifica_meno")

    articolo = models.ForeignKey(Articolo, on_delete=models.PROTECT, related_name="movimenti")
    luogo = models.ForeignKey(Luogo, on_delete=models.PROTECT, related_name="movimenti")
    lotto = models.ForeignKey(Lotto, null=True, blank=True, on_delete=models.PROTECT,
                              related_name="movimenti")  # fmt: skip
    data = models.DateField()
    causale = models.CharField(max_length=15, choices=Causale.choices)
    quantita = models.DecimalField("quantità", max_digits=12, decimal_places=3,
                                   validators=[MinValueValidator(Decimal("0.001"))])  # fmt: skip
    costo_unitario = models.DecimalField(
        "costo unitario", max_digits=12, decimal_places=4, null=True, blank=True,
        help_text="Carichi: prezzo d'acquisto o valore della donazione (IVA compresa). "
        "Scarichi: costo medio al momento dello scarico.",
    )  # fmt: skip
    soggetto = models.ForeignKey(Soggetto, null=True, blank=True, on_delete=models.PROTECT,
                                 related_name="movimenti_scorte",
                                 verbose_name="persona")  # fmt: skip
    controparte_testo = models.CharField("da / a chi", max_length=200, blank=True)
    motivo = models.CharField(max_length=255, blank=True)
    servizio = models.ForeignKey(
        "volontariato.Servizio", null=True, blank=True, on_delete=models.PROTECT,
        related_name="consumi_scorte",
    )  # fmt: skip
    evento = models.ForeignKey("eventi.Evento", null=True, blank=True, on_delete=models.PROTECT,
                               related_name="consumi_scorte")  # fmt: skip
    progetto = models.ForeignKey(
        "progetti.Progetto", null=True, blank=True, on_delete=models.PROTECT,
        related_name="consumi_scorte",
    )  # fmt: skip
    sezione_controparte = models.ForeignKey(
        "soci.Sezione", null=True, blank=True, on_delete=models.PROTECT, related_name="+",
        verbose_name="altra sezione",
    )  # fmt: skip
    acquisto = models.ForeignKey(Acquisto, null=True, blank=True, on_delete=models.PROTECT,
                                 related_name="righe")  # fmt: skip
    conta = models.ForeignKey(Conta, null=True, blank=True, on_delete=models.PROTECT,
                              related_name="rettifiche")  # fmt: skip
    collegato = models.OneToOneField("self", null=True, blank=True, on_delete=models.PROTECT,
                                     related_name="+")  # fmt: skip
    annullato = models.BooleanField(default=False, editable=False)
    motivo_annullamento = models.CharField(max_length=255, blank=True, editable=False)

    class Meta:
        verbose_name = "movimento di magazzino"
        verbose_name_plural = "movimenti di magazzino"
        ordering = ["-data", "-pk"]
        constraints = [
            models.CheckConstraint(
                condition=~Q(causale="persona") | Q(soggetto__isnull=False),
                name="scarico_persona_con_soggetto",
            ),
        ]

    def __str__(self):
        return (
            f"{self.get_causale_display()} {self.articolo} ×{self.quantita} ({self.data:%d/%m/%Y})"
        )

    @property
    def carico(self):
        return self.causale in self.CARICHI

    @property
    def segno(self):
        return 1 if self.carico else -1

    @property
    def valore(self):
        if self.costo_unitario is None:
            return None
        return (self.costo_unitario * self.quantita).quantize(Decimal("0.01"))


class Delegato(ModelloBase):
    """Delegato al magazzino della sezione (in mancanza, il tesoriere): riceve gli avvisi e
    firma le stampe del magazzino."""

    sezione = models.ForeignKey("soci.Sezione", null=True, blank=True, on_delete=models.PROTECT,
                                related_name="+")  # fmt: skip
    soggetto = models.ForeignKey(Soggetto, on_delete=models.PROTECT, related_name="+",
                                 limit_choices_to={"tipo": "persona"},
                                 verbose_name="persona")  # fmt: skip
    dal = models.DateField()
    al = models.DateField(null=True, blank=True)
    note = models.CharField(max_length=255, blank=True, help_text="Es. delibera del consiglio.")

    class Meta:
        verbose_name = "delegato al magazzino"
        verbose_name_plural = "delegati al magazzino"
        ordering = ["-dal", "-pk"]

    def __str__(self):
        return f"{self.soggetto} dal {self.dal:%d/%m/%Y}"
