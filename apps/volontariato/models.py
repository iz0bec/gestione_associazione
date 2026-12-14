# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Volontariato: impostazioni, ambiti, registro dei volontari (art. 17
# *              D.Lgs. 117/2017), servizi con i partecipanti, ore prestate, qualifiche
# *              (abilitazioni con scadenza e rinnovi)
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

import hashlib
from decimal import Decimal
from pathlib import Path

from django.conf import settings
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
        help_text="Soci e volontari vedono i servizi aperti, si iscrivono e vedono le proprie ore; "
        "i volontari vedono anche qualifiche e DPI e caricano i propri attestati.",
    )
    avvisa_volontari_qualifiche = models.BooleanField(
        "avvisa i volontari delle qualifiche in scadenza",
        default=False,
        help_text="Un'email al volontario quando una sua qualifica entra nel preavviso. "
        "Chi gestisce il volontariato riceve comunque il riepilogo.",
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


class TipoServizio(models.Model):
    """Modello di servizio (es. presidio al monumento del sabato, assistenza sanitaria): i dati
    che si ripetono, proposti a ogni nuovo servizio creato dal modello (si cambiano nel singolo
    servizio), con DPI e qualifiche richiesti e responsabile."""

    nome = models.CharField(max_length=100, unique=True)
    descrizione = models.CharField(
        "nota sul modello", max_length=255, blank=True, help_text="Solo per chi gestisce i modelli."
    )
    titolo = models.CharField(
        "titolo del servizio", max_length=200, blank=True, help_text="Vuoto: il nome del modello."
    )
    ambito = models.ForeignKey(Ambito, null=True, blank=True, on_delete=models.SET_NULL,
                               related_name="+")  # fmt: skip
    luogo = models.CharField(max_length=200, blank=True)
    testo = models.TextField(
        "descrizione del servizio", blank=True,
        help_text="Cosa fare, punto d'incontro, cosa portare.",
    )  # fmt: skip
    note_servizio = models.TextField(
        "note di servizio", blank=True,
        help_text="Disposizioni standard per l'ordine di servizio (es. dotazioni, comportamento, "
        "comunicazioni radio): si copiano nel servizio e si possono cambiare.",
    )  # fmt: skip
    ora_inizio = models.TimeField("ora di inizio", null=True, blank=True)
    durata_ore = models.DecimalField(
        "durata (ore)", max_digits=4, decimal_places=2, null=True, blank=True,
        validators=[MinValueValidator(Decimal("0.25")), MaxValueValidator(24)],
    )  # fmt: skip
    posti = models.PositiveSmallIntegerField("volontari richiesti", null=True, blank=True)
    ore_viaggio = models.DecimalField("ore di viaggio", max_digits=4, decimal_places=2,
                                      default=0)  # fmt: skip
    aperto_area = models.BooleanField("iscrizioni dall'area personale", default=True)
    responsabile = models.ForeignKey(
        Soggetto, null=True, blank=True, on_delete=models.SET_NULL, related_name="+",
        verbose_name="responsabile abituale",
    )  # fmt: skip
    dpi_richiesti = models.ManyToManyField(
        "patrimonio.Bene", blank=True, related_name="tipi_servizio", through="DpiModello",
        verbose_name="dispositivi richiesti", limit_choices_to={"categoria__dpi": True},
        help_text="Individuali: uno a ogni partecipante. Collettivi: la quantità indicata sotto.",
    )  # fmt: skip
    qualifiche_richieste = models.ManyToManyField("volontariato.TipoQualifica", blank=True,
                                                  related_name="+")  # fmt: skip
    responsabile_richiesto = models.BooleanField(
        "serve un responsabile", default=True,
        help_text="Distribuisce e ritira i DPI, dichiara efficienza o danni e compila il "
        "resoconto.",
    )  # fmt: skip
    attivo = models.BooleanField(default=True)
    ordine = models.PositiveSmallIntegerField(default=0)

    class Meta:
        verbose_name = "modello di servizio"
        verbose_name_plural = "modelli di servizio"
        ordering = ["ordine", "nome"]

    def __str__(self):
        return self.nome


class Servizio(ModelloBase):
    """Un'attività in calendario con i volontari che servono (presidio, cerimonia, segreteria…)."""

    class Stato(models.TextChoices):
        PROGRAMMATO = "programmato", "Programmato"
        SVOLTO = "svolto", "Svolto (presenze confermate)"
        ANNULLATO = "annullato", "Annullato"

    titolo = models.CharField(max_length=200)
    tipo = models.ForeignKey(TipoServizio, null=True, blank=True, on_delete=models.SET_NULL,
                             related_name="servizi", verbose_name="modello")  # fmt: skip
    responsabile = models.ForeignKey(
        Soggetto, null=True, blank=True, on_delete=models.PROTECT, related_name="+",
        verbose_name="responsabile del servizio",
        help_text="Distribuisce e ritira i DPI e compila il resoconto, anche dall'area personale.",
    )  # fmt: skip
    dpi_richiesti = models.ManyToManyField(
        "patrimonio.Bene", blank=True, related_name="servizi", through="DpiRichiesto",
        verbose_name="dispositivi richiesti", limit_choices_to={"categoria__dpi": True},
        help_text="Individuali: uno a ogni partecipante. Collettivi: la quantità indicata sotto. "
        "Vuoto con un modello: quelli del modello.",
    )  # fmt: skip
    ambito = models.ForeignKey(Ambito, null=True, blank=True, on_delete=models.SET_NULL,
                               related_name="servizi")  # fmt: skip
    sezione = models.ForeignKey("soci.Sezione", on_delete=models.PROTECT, related_name="+")
    inizio = models.DateTimeField()
    fine = models.DateTimeField()
    luogo = models.CharField(max_length=200, blank=True)
    descrizione = models.TextField(
        blank=True, help_text="Cosa fare, punto d'incontro, cosa portare."
    )
    note_servizio = models.TextField(
        "note di servizio", blank=True,
        help_text="Disposizioni di chi predispone il servizio: compaiono nell'ordine di servizio.",
    )  # fmt: skip
    ordine_numero = models.PositiveIntegerField("numero dell'ordine di servizio", null=True,
                                                blank=True, editable=False)  # fmt: skip
    ordine_anno = models.PositiveIntegerField(null=True, blank=True, editable=False)
    ordine_emesso_il = models.DateTimeField(null=True, blank=True, editable=False)
    ordine_emesso_da = models.ForeignKey("accounts.Utente", null=True, blank=True,
                                         on_delete=models.SET_NULL, related_name="+",
                                         editable=False)  # fmt: skip
    ordine_inviato_il = models.DateTimeField(null=True, blank=True, editable=False)
    posti = models.PositiveSmallIntegerField(
        "volontari richiesti", null=True, blank=True, help_text="Vuoto: senza limite."
    )
    aperto_area = models.BooleanField(
        "iscrizioni dall'area personale", default=True,
        help_text="Se attive nelle impostazioni, soci e volontari si iscrivono da soli.",
    )  # fmt: skip
    evento = models.ForeignKey("eventi.Evento", null=True, blank=True, on_delete=models.SET_NULL,
                               related_name="servizi_volontari")  # fmt: skip
    qualifiche_richieste = models.ManyToManyField(
        "volontariato.TipoQualifica", blank=True, related_name="servizi",
        help_text="Si segnala chi si iscrive senza averle valide alla data del servizio "
        "(l'iscrizione resta possibile).",
    )  # fmt: skip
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
    def codice_ordine(self):
        return f"{self.ordine_numero}/{self.ordine_anno}" if self.ordine_numero else ""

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


class DpiModello(models.Model):
    modello = models.ForeignKey(TipoServizio, on_delete=models.CASCADE, related_name="+")
    bene = models.ForeignKey("patrimonio.Bene", on_delete=models.CASCADE, related_name="+")
    quantita = models.PositiveIntegerField("quantità", default=1, validators=[MinValueValidator(1)])

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["modello", "bene"], name="dpi_modello_unico")
        ]

    def __str__(self):
        return f"{self.bene} ×{self.quantita}"


class DpiRichiesto(models.Model):
    servizio = models.ForeignKey(Servizio, on_delete=models.CASCADE, related_name="+")
    bene = models.ForeignKey("patrimonio.Bene", on_delete=models.CASCADE, related_name="+")
    quantita = models.PositiveIntegerField("quantità", default=1, validators=[MinValueValidator(1)])

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["servizio", "bene"], name="dpi_richiesto_unico")
        ]

    def __str__(self):
        return f"{self.bene} ×{self.quantita}"


class _ScortaRichiesta(models.Model):
    """Materiale di consumo delle Scorte richiesto: a ogni partecipante (monouso) o per il
    servizio (es. un flacone di disinfettante)."""

    articolo = models.ForeignKey("magazzino.Articolo", on_delete=models.PROTECT, related_name="+")
    quantita = models.DecimalField("quantità", max_digits=10, decimal_places=3, default=1,
                                   validators=[MinValueValidator(Decimal("0.001"))])  # fmt: skip
    a_persona = models.BooleanField(
        "a persona", default=True, help_text="Sì: a ogni partecipante; no: per tutto il servizio."
    )

    class Meta:
        abstract = True

    def __str__(self):
        return f"{self.articolo} ×{self.quantita:g}{' a persona' if self.a_persona else ''}"


class ScortaModello(_ScortaRichiesta):
    modello = models.ForeignKey(TipoServizio, on_delete=models.CASCADE,
                                related_name="scorte_richieste")  # fmt: skip

    class Meta:
        verbose_name = "materiale del modello"
        constraints = [
            models.UniqueConstraint(fields=["modello", "articolo"], name="scorta_modello_unica")
        ]


class ScortaRichiesta(_ScortaRichiesta):
    servizio = models.ForeignKey(Servizio, on_delete=models.CASCADE,
                                 related_name="scorte_richieste")  # fmt: skip

    class Meta:
        verbose_name = "materiale richiesto"
        constraints = [
            models.UniqueConstraint(fields=["servizio", "articolo"], name="scorta_richiesta_unica")
        ]


class Resoconto(models.Model):
    """Resoconto di fine servizio del responsabile (o della segreteria)."""

    servizio = models.OneToOneField(Servizio, on_delete=models.CASCADE, related_name="resoconto")
    andamento = models.TextField(help_text="Com'è andato il servizio, attività svolte.")
    criticita = models.TextField(
        "problemi e incidenti", blank=True,
        help_text="Infortuni, danni, reclami, mancanze di materiale: vuoto se nessuno.",
    )  # fmt: skip
    compilato_il = models.DateTimeField(auto_now=True)
    compilato_da = models.ForeignKey("accounts.Utente", null=True, blank=True,
                                     on_delete=models.SET_NULL, related_name="+")  # fmt: skip
    compilato_da_soggetto = models.ForeignKey(
        Soggetto, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        verbose_name = "resoconto di servizio"
        verbose_name_plural = "resoconti di servizio"

    def __str__(self):
        return f"Resoconto di {self.servizio}"

    @property
    def autore(self):
        if self.compilato_da_soggetto_id:
            return self.compilato_da_soggetto.nome_completo
        return (self.compilato_da.get_full_name() or self.compilato_da.username
                if self.compilato_da else "")  # fmt: skip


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


# --- qualifiche ----------------------------------------------------------------------------------


class TipoQualifica(models.Model):
    """Un'abilitazione o una formazione (BLSD, primo soccorso…) con la sua validità: le regole
    cambiano per Regione, quindi si impostano qui e mai nel codice."""

    nome = models.CharField(max_length=120, unique=True)
    descrizione = models.CharField(max_length=255, blank=True)
    validita_mesi = models.PositiveSmallIntegerField(
        "validità (mesi)", null=True, blank=True,
        help_text="Dal conseguimento alla scadenza. Vuoto: non scade.",
    )  # fmt: skip
    preavviso_giorni = models.PositiveSmallIntegerField(
        "preavviso (giorni)", default=60,
        help_text="Da quanti giorni prima della scadenza la qualifica è «in scadenza» e si avvisa.",
    )  # fmt: skip
    ente_abituale = models.CharField(
        "ente rilasciante abituale", max_length=200, blank=True,
        help_text="Proposto quando si registra una qualifica di questo tipo.",
    )  # fmt: skip
    attivo = models.BooleanField(default=True)
    ordine = models.PositiveSmallIntegerField(default=0)

    class Meta:
        verbose_name = "tipo di qualifica"
        verbose_name_plural = "tipi di qualifica"
        ordering = ["ordine", "nome"]

    def __str__(self):
        return self.nome


def percorso_attestato(istanza, nome):
    """Nome su disco dall'impronta del contenuto, mai da quello scelto da chi carica."""
    estensione = "".join(c for c in Path(nome).suffix.lower() if c.isalnum())[:10]
    return f"volontariato/attestati/{istanza.impronta[:2]}/{istanza.impronta}.{estensione or 'bin'}"


class Qualifica(ModelloBase):
    """Una qualifica conseguita da una persona. Il rinnovo è una nuova riga che punta alla
    precedente: lo storico resta, nulla si cancella."""

    class Stato(models.TextChoices):
        VALIDA = "valida", "Registrata"
        DA_APPROVARE = "da_approvare", "Da approvare (dall'area personale)"
        RIFIUTATA = "rifiutata", "Non approvata"

    soggetto = models.ForeignKey(Soggetto, on_delete=models.PROTECT, related_name="qualifiche",
                                 limit_choices_to={"tipo": "persona"},
                                 verbose_name="persona")  # fmt: skip
    tipo = models.ForeignKey(TipoQualifica, on_delete=models.PROTECT, related_name="qualifiche")
    conseguita_il = models.DateField("conseguita il")
    scadenza = models.DateField(
        null=True, blank=True,
        help_text="Vuota: calcolata dalla validità del tipo (o senza scadenza).",
    )  # fmt: skip
    ente = models.CharField("ente rilasciante", max_length=200, blank=True)
    numero_attestato = models.CharField("numero dell'attestato", max_length=100, blank=True)
    file = models.FileField("attestato", upload_to=percorso_attestato, max_length=255, blank=True)
    nome_file = models.CharField(max_length=255, blank=True, editable=False)
    impronta = models.CharField(max_length=64, blank=True, editable=False)
    note = models.TextField(blank=True)
    stato = models.CharField(max_length=12, choices=Stato.choices, default=Stato.VALIDA,
                             editable=False)  # fmt: skip
    precedente = models.OneToOneField(
        "self", null=True, blank=True, on_delete=models.SET_NULL, related_name="rinnovo",
        editable=False,
    )  # fmt: skip
    esaminata_il = models.DateTimeField(null=True, blank=True, editable=False)
    esaminata_da = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                     on_delete=models.SET_NULL, related_name="+",
                                     editable=False)  # fmt: skip
    motivo_rifiuto = models.CharField(max_length=255, blank=True, editable=False)
    avvisata_il = models.DateField(
        null=True, blank=True, editable=False,
        help_text="Quando è partito l'avviso di scadenza (uno solo per qualifica).",
    )  # fmt: skip

    class Meta:
        verbose_name = "qualifica"
        verbose_name_plural = "qualifiche"
        ordering = ["tipo__ordine", "tipo__nome", "-conseguita_il"]

    def __str__(self):
        return f"{self.tipo} di {self.soggetto}"

    @staticmethod
    def calcola_impronta(dati):
        return hashlib.sha256(dati).hexdigest()
