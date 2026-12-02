# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Volontariato: impostazioni, ambiti, registro dei volontari (art. 17
# *              D.Lgs. 117/2017), servizi con i partecipanti, ore prestate
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

from decimal import Decimal

from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.urls import reverse

from apps.anagrafica.models import Soggetto
from apps.core.models import ModelloBase


class Impostazioni(models.Model):
    class Automatica(models.TextChoices):
        NO = "no", "Mai: i soci si iscrivono a mano (anche tutti insieme)"
        SERVIZIO = "servizio", "Al primo servizio o alle prime ore registrate"
        TESSERA = "tessera", "Al rilascio della tessera dell'anno (e al primo servizio)"

    soci_assicurati = models.BooleanField(
        "i soci con la tessera dell'anno sono assicurati",
        default=True,
        help_text="Es. ANCR: la polizza nazionale copre i soci tesserati. Gli altri volontari "
        "hanno bisogno di una copertura propria, indicata nella loro scheda.",
    )
    polizza_soci = models.CharField(
        "polizza dei soci", max_length=255, blank=True,
        help_text="Compagnia, numero, cosa copre (infortuni, malattia, responsabilità civile).",
    )  # fmt: skip
    iscrizione_automatica = models.CharField(
        "iscrizione automatica dei soci nel registro",
        max_length=10,
        choices=Automatica.choices,
        default=Automatica.NO,
        help_text="Solo i soci; i volontari esterni si iscrivono sempre a mano.",
    )
    turni_area_personale = models.BooleanField(
        "iscrizione ai servizi dall'area personale",
        default=False,
        help_text="Soci e volontari vedono i servizi aperti, si iscrivono e vedono le proprie ore.",
    )
    tariffa_oraria = models.DecimalField(
        "valore di un'ora di volontariato", max_digits=7, decimal_places=2, null=True,
        blank=True, validators=[MinValueValidator(Decimal("0"))],
        help_text="Per valorizzare le ore nei riepiloghi (bilancio sociale). "
        "Vuoto: non valorizzate.",
    )  # fmt: skip

    class Meta:
        verbose_name = "impostazioni del volontariato"
        verbose_name_plural = "impostazioni del volontariato"
        default_permissions = ("view", "change")

    def __str__(self):
        return "Impostazioni del volontariato"

    @classmethod
    def corrente(cls):
        return cls.objects.get_or_create(pk=1)[0]


class Ambito(models.Model):
    nome = models.CharField(max_length=80, unique=True)
    attivo = models.BooleanField(default=True)
    ordine = models.PositiveSmallIntegerField(default=0)

    class Meta:
        verbose_name = "ambito"
        verbose_name_plural = "ambiti"
        ordering = ["ordine", "nome"]

    def __str__(self):
        return self.nome


class VolontarioQuerySet(models.QuerySet):
    def attivi(self):
        return self.filter(cessato_il__isnull=True)


class Volontario(ModelloBase):
    """Iscrizione nel registro dei volontari non occasionali. Chi cessa e rientra ha una nuova
    iscrizione con un nuovo numero: il registro conserva la storia."""

    class Origine(models.TextChoices):
        MANUALE = "manuale", "A mano"
        MASSIVA = "massiva", "Iscrizione di più soci"
        AUTOMATICA = "automatica", "Automatica"

    soggetto = models.ForeignKey(
        Soggetto, on_delete=models.PROTECT, related_name="iscrizioni_volontariato",
        limit_choices_to={"tipo": "persona"}, verbose_name="persona",
    )  # fmt: skip
    numero = models.PositiveIntegerField("numero d'ordine", unique=True, editable=False)
    sezione = models.ForeignKey("soci.Sezione", on_delete=models.PROTECT, related_name="+")
    iscritto_il = models.DateField("iscritto il")
    cessato_il = models.DateField("cessato il", null=True, blank=True, editable=False)
    motivo_cessazione = models.CharField(max_length=255, blank=True, editable=False)
    ambiti = models.ManyToManyField(Ambito, blank=True, related_name="volontari")
    polizza = models.CharField(
        "copertura assicurativa propria", max_length=255, blank=True,
        help_text="Per chi non è coperto come socio: compagnia e numero della polizza.",
    )  # fmt: skip
    polizza_scadenza = models.DateField("scadenza della copertura", null=True, blank=True)
    note = models.TextField(blank=True)
    origine = models.CharField(max_length=10, choices=Origine.choices, editable=False,
                               default=Origine.MANUALE)  # fmt: skip

    objects = VolontarioQuerySet.as_manager()

    class Meta:
        verbose_name = "volontario"
        verbose_name_plural = "volontari"
        ordering = ["numero"]
        permissions = [("gestisci_volontariato", "Gestire registro, servizi e ore dei volontari")]
        constraints = [
            models.UniqueConstraint(
                fields=["soggetto"], condition=models.Q(cessato_il__isnull=True),
                name="una_iscrizione_attiva",
            )
        ]  # fmt: skip

    def __str__(self):
        return f"{self.numero}. {self.soggetto.nome_completo}"

    def get_absolute_url(self):
        return reverse("volontariato:volontario", args=[self.pk])

    @property
    def attivo(self):
        return self.cessato_il is None

    @property
    def socio(self):
        return getattr(self.soggetto, "socio", None)


class Servizio(ModelloBase):
    """Un'attività in calendario con i volontari che servono (presidio, cerimonia, segreteria…)."""

    class Stato(models.TextChoices):
        PROGRAMMATO = "programmato", "Programmato"
        SVOLTO = "svolto", "Svolto (presenze confermate)"
        ANNULLATO = "annullato", "Annullato"

    titolo = models.CharField(max_length=200)
    ambito = models.ForeignKey(Ambito, null=True, blank=True, on_delete=models.SET_NULL,
                               related_name="servizi")  # fmt: skip
    sezione = models.ForeignKey("soci.Sezione", on_delete=models.PROTECT, related_name="+")
    inizio = models.DateTimeField()
    fine = models.DateTimeField()
    luogo = models.CharField(max_length=200, blank=True)
    descrizione = models.TextField(
        blank=True, help_text="Cosa fare, punto d'incontro, cosa portare."
    )
    posti = models.PositiveSmallIntegerField(
        "volontari richiesti", null=True, blank=True, help_text="Vuoto: senza limite."
    )
    aperto_area = models.BooleanField(
        "iscrizioni dall'area personale", default=True,
        help_text="Se attive nelle impostazioni, soci e volontari si iscrivono da soli.",
    )  # fmt: skip
    evento = models.ForeignKey("eventi.Evento", null=True, blank=True, on_delete=models.SET_NULL,
                               related_name="servizi_volontari")  # fmt: skip
    protocollo_invito = models.ForeignKey(
        "protocollo.Protocollo", null=True, blank=True, on_delete=models.SET_NULL,
        related_name="servizi_volontari", verbose_name="invito protocollato",
        help_text="Per la partecipazione a un evento esterno: la lettera d'invito ricevuta.",
    )  # fmt: skip
    ore_viaggio = models.DecimalField(
        "ore di viaggio", max_digits=4, decimal_places=2, default=0,
        help_text="Andata e ritorno: si aggiungono alle ore proposte a ciascun presente.",
    )  # fmt: skip
    promemoria_il = models.DateTimeField(null=True, blank=True, editable=False)
    stato = models.CharField(max_length=12, choices=Stato.choices, default=Stato.PROGRAMMATO,
                             editable=False)  # fmt: skip
    presenze_confermate_il = models.DateTimeField(null=True, blank=True, editable=False)
    presenze_confermate_da = models.ForeignKey("accounts.Utente", null=True, blank=True,
                                               on_delete=models.SET_NULL, related_name="+",
                                               editable=False)  # fmt: skip

    class Meta:
        verbose_name = "servizio"
        verbose_name_plural = "servizi"
        ordering = ["-inizio"]

    def __str__(self):
        return f"{self.titolo} del {self.inizio:%d/%m/%Y}"

    def get_absolute_url(self):
        return reverse("volontariato:servizio", args=[self.pk])

    @property
    def ore_previste(self):
        secondi = max((self.fine - self.inizio).total_seconds(), 0)
        quarti = round(Decimal(secondi) / 900)
        return Decimal(quarti) / 4

    def iscritti(self):
        return self.partecipazioni.exclude(stato=Partecipazione.Stato.RITIRATO)

    @property
    def posti_liberi(self):
        if self.posti is None:
            return None
        return max(self.posti - self.iscritti().count(), 0)


class Partecipazione(models.Model):
    class Stato(models.TextChoices):
        ISCRITTO = "iscritto", "Iscritto"
        PRESENTE = "presente", "Presente"
        ASSENTE = "assente", "Assente"
        RITIRATO = "ritirato", "Ritirato"

    class Origine(models.TextChoices):
        SEGRETERIA = "segreteria", "Segreteria"
        AREA = "area", "Area personale"
        PRESENZE = "presenze", "Presenze (badge)"

    servizio = models.ForeignKey(Servizio, on_delete=models.CASCADE, related_name="partecipazioni")
    soggetto = models.ForeignKey(Soggetto, on_delete=models.PROTECT, related_name="+")
    stato = models.CharField(max_length=10, choices=Stato.choices, default=Stato.ISCRITTO)
    origine = models.CharField(max_length=10, choices=Origine.choices, default=Origine.SEGRETERIA)
    creata_il = models.DateTimeField(auto_now_add=True)
    iscritta_da = models.ForeignKey("accounts.Utente", null=True, blank=True,
                                    on_delete=models.SET_NULL, related_name="+")  # fmt: skip
    # copertura assicurativa fotografata alla conferma delle presenze (per il registro)
    coperto = models.BooleanField(null=True, blank=True)
    copertura = models.CharField(max_length=255, blank=True)

    class Meta:
        verbose_name = "partecipazione"
        verbose_name_plural = "partecipazioni"
        ordering = ["soggetto__cognome", "soggetto__nome"]
        constraints = [
            models.UniqueConstraint(
                fields=["servizio", "soggetto"], name="partecipazione_servizio_unica"
            )
        ]

    def __str__(self):
        return f"{self.soggetto} a {self.servizio}"


class Prestazione(ModelloBase):
    """Ore prestate: da un servizio (alla conferma delle presenze) o registrate a parte.
    «Occasionale»: la persona non era nel registro dei volontari quel giorno."""

    soggetto = models.ForeignKey(Soggetto, on_delete=models.PROTECT,
                                 related_name="prestazioni_volontariato",
                                 verbose_name="volontario")  # fmt: skip
    data = models.DateField()
    ore = models.DecimalField(
        max_digits=5, decimal_places=2,
        validators=[MinValueValidator(Decimal("0.25")), MaxValueValidator(24)],
    )  # fmt: skip
    ambito = models.ForeignKey(Ambito, null=True, blank=True, on_delete=models.SET_NULL,
                               related_name="prestazioni")  # fmt: skip
    servizio = models.ForeignKey(Servizio, null=True, blank=True, on_delete=models.CASCADE,
                                 related_name="prestazioni")  # fmt: skip
    descrizione = models.CharField(max_length=255, blank=True)
    sezione = models.ForeignKey("soci.Sezione", on_delete=models.PROTECT, related_name="+")
    occasionale = models.BooleanField(default=False, editable=False)

    class Meta:
        verbose_name = "ore di volontariato"
        verbose_name_plural = "ore di volontariato"
        ordering = ["-data", "pk"]

    def __str__(self):
        return f"{self.soggetto}: {self.ore} ore il {self.data:%d/%m/%Y}"
