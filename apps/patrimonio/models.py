# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Modelli del patrimonio: inventario dei beni, valutazioni, prestiti e
# *              uscite definitive, passaggi di consegne con fotografia immutabile, dispositivi di
# *              protezione individuale (scheda, consegne ai volontari, verifiche).
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

import secrets
from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.urls import reverse

from apps.anagrafica.models import Soggetto
from apps.core.models import ModelloBase

SEQ_INVENTARIO = "inventario"  # unica, mai riavviata


def nuovo_token():
    return secrets.token_urlsafe(12)


class CategoriaBene(models.Model):
    nome = models.CharField(max_length=100, unique=True)
    ordine = models.PositiveSmallIntegerField(default=0)
    dpi = models.BooleanField(
        "attrezzature e DPI", default=False,
        help_text="I beni della categoria sono attrezzature o dispositivi di protezione: scheda "
        "con scadenza e verifiche facoltative, consegne ai volontari, uso nei servizi.",
    )  # fmt: skip
    cimeli = models.BooleanField(
        "cimeli", default=False,
        help_text="I beni della categoria sono cimeli storici: scheda con datazione, storia, "
        "tutela come beni culturali, più foto e catalogo (modulo Cimeli).",
    )  # fmt: skip

    class Meta:
        verbose_name = "categoria di beni"
        verbose_name_plural = "categorie di beni"
        ordering = ["ordine", "nome"]

    def __str__(self):
        return self.nome


def percorso_foto(istanza, nome):
    return f"patrimonio/foto/{istanza.token}.jpg"


class Bene(ModelloBase):
    class Acquisizione(models.TextChoices):
        ACQUISTO = "acquisto", "Acquisto"
        DONAZIONE = "donazione", "Donazione"
        LASCITO = "lascito", "Lascito"
        COMODATO = "comodato", "Ricevuto in comodato"
        RINVENIMENTO = "rinvenimento", "Rinvenimento"
        ALTRO = "altro", "Altro"

    class Conservazione(models.TextChoices):
        OTTIMO = "ottimo", "Ottimo"
        BUONO = "buono", "Buono"
        DISCRETO = "discreto", "Discreto"
        CATTIVO = "cattivo", "Cattivo"
        DA_RESTAURARE = "restauro", "Da restaurare"

    class Stato(models.TextChoices):
        IN_DOTAZIONE = "dotazione", "In dotazione"
        IN_PRESTITO = "prestito", "In prestito"
        USCITO = "uscito", "Uscito dal patrimonio"

    numero = models.PositiveIntegerField("numero di inventario", unique=True, editable=False)
    codice_precedente = models.CharField(
        "numero di inventario precedente",
        max_length=50,
        blank=True,
        help_text="Da registri cartacei.",
    )
    nome = models.CharField(max_length=200)
    categoria = models.ForeignKey(CategoriaBene, on_delete=models.PROTECT, related_name="beni")
    descrizione = models.TextField(blank=True)
    quantita = models.PositiveIntegerField("quantità", default=1, validators=[MinValueValidator(1)])
    luogo = models.ForeignKey(
        "magazzino.Luogo", null=True, blank=True, on_delete=models.PROTECT, related_name="beni",
        help_text="Dove si trova di solito (elenco dei luoghi, in Scorte → Luoghi).",
    )  # fmt: skip
    ubicazione = models.CharField(
        max_length=200, blank=True, help_text="Dettaglio: es. sala riunioni, armadio 2."
    )
    conservazione = models.CharField(
        "stato di conservazione",
        max_length=10,
        choices=Conservazione.choices,
        default=Conservazione.BUONO,
    )
    acquisizione = models.CharField(
        "modalità di acquisizione",
        max_length=12,
        choices=Acquisizione.choices,
        default=Acquisizione.ACQUISTO,
    )
    data_acquisizione = models.DateField("data di acquisizione", null=True, blank=True)
    provenienza = models.ForeignKey(
        Soggetto,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="beni_donati",
        verbose_name="donatore / fornitore",
    )
    provenienza_testo = models.CharField("donatore / fornitore", max_length=200, blank=True)
    documento = models.CharField(
        "documento di acquisizione",
        max_length=200,
        blank=True,
        help_text="Fattura, atto di donazione, verbale.",
    )
    movimento = models.ForeignKey(
        "tesoreria.Movimento",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="beni",
        verbose_name="movimento di tesoreria",
    )
    valore_acquisizione = models.DecimalField(
        "valore di acquisizione", max_digits=12, decimal_places=2, default=Decimal("0")
    )
    valore = models.DecimalField(
        "valore attuale", max_digits=12, decimal_places=2, default=Decimal("0")
    )
    foto = models.ImageField(upload_to=percorso_foto, blank=True, max_length=255)
    note = models.TextField(blank=True)
    stato = models.CharField(
        max_length=10, choices=Stato.choices, default=Stato.IN_DOTAZIONE, db_index=True
    )
    # scheda pubblica (QR): dati minimi, nessun valore né ubicazione
    token = models.CharField(max_length=32, unique=True, default=nuovo_token, editable=False)
    pubblico = models.BooleanField(
        "scheda pubblica", default=False, help_text="Visibile a chi inquadra il QR, senza accesso."
    )
    descrizione_pubblica = models.TextField(
        "testo della scheda pubblica",
        blank=True,
        help_text="Storia del cimelio, provenienza, significato.",
    )
    foto_pubblica = models.BooleanField("mostra la foto nella scheda pubblica", default=False)

    class Meta:
        verbose_name = "bene"
        verbose_name_plural = "inventario"
        ordering = ["numero"]
        permissions = [
            ("movimenta_bene", "Può registrare prestiti, restituzioni e uscite dei beni"),
            ("valuta_bene", "Può registrare le valutazioni dei beni"),
            ("gestisci_dpi", "Può consegnare, ritirare e verificare i DPI"),
            ("forza_dpi", "Può consegnare un DPI bloccato, con motivazione"),
        ]

    def __str__(self):
        return f"{self.codice} {self.nome}"

    def get_absolute_url(self):
        return reverse("patrimonio:bene", args=[self.pk])

    @property
    def codice(self):
        return f"INV {self.numero:05d}"

    @property
    def dove(self):
        return " · ".join(
            x for x in (self.luogo.nome if self.luogo_id else "", self.ubicazione) if x
        )

    @property
    def in_patrimonio(self):
        return self.stato != self.Stato.USCITO

    @property
    def valore_totale(self):
        return self.valore * self.quantita


class Valutazione(models.Model):
    class Metodo(models.TextChoices):
        STIMA = "stima", "Stima interna"
        PERIZIA = "perizia", "Perizia di un esperto"
        ASSICURAZIONE = "assicurazione", "Valore assicurato"
        MERCATO = "mercato", "Valore di mercato"

    bene = models.ForeignKey(Bene, on_delete=models.CASCADE, related_name="valutazioni")
    data = models.DateField()
    valore = models.DecimalField(
        max_digits=12, decimal_places=2, validators=[MinValueValidator(Decimal("0"))]
    )
    metodo = models.CharField(max_length=15, choices=Metodo.choices, default=Metodo.STIMA)
    note = models.CharField(max_length=255, blank=True)
    registrata_il = models.DateTimeField(auto_now_add=True)
    registrata_da = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        verbose_name = "valutazione"
        verbose_name_plural = "valutazioni"
        ordering = ["-data", "-registrata_il"]

    def __str__(self):
        return f"{self.bene.codice} {self.data:%d/%m/%Y}: {self.valore}"


class Uscita(ModelloBase):
    """Prestito (temporaneo) o uscita definitiva di un bene dal patrimonio."""

    class Tipo(models.TextChoices):
        PRESTITO = "prestito", "Prestito"
        DONAZIONE = "donazione", "Donazione ad altri"
        VENDITA = "vendita", "Vendita"
        RESTITUZIONE = "restituzione", "Restituzione al proprietario (comodato)"
        DISMISSIONE = "dismissione", "Dismissione / distruzione"
        SMARRIMENTO = "smarrimento", "Smarrimento o furto"
        SCORTE = "scorte", "Passato alle Scorte (materiale di consumo)"

    class Rientro(models.TextChoices):
        INTEGRO = "integro", "Integro"
        DANNEGGIATO = "danneggiato", "Danneggiato"

    bene = models.ForeignKey(Bene, on_delete=models.PROTECT, related_name="uscite")
    tipo = models.CharField(max_length=12, choices=Tipo.choices)
    data = models.DateField()
    controparte = models.ForeignKey(
        Soggetto, null=True, blank=True, on_delete=models.SET_NULL, related_name="beni_ricevuti"
    )
    controparte_testo = models.CharField("a chi", max_length=200, blank=True)
    motivo = models.CharField(max_length=255, help_text="Es. mostra al Comune per il 4 Novembre.")
    condizioni = models.TextField(
        blank=True, help_text="Per i prestiti: cura, assicurazione, riconsegna."
    )
    autorizzazione = models.CharField(
        "autorizzazione", max_length=255, blank=True,
        help_text="Per un cimelio tutelato: estremi dell'autorizzazione della Soprintendenza "
        "o motivo per cui non serve.",
    )  # fmt: skip
    restituzione_prevista = models.DateField("restituzione prevista", null=True, blank=True)
    restituito_il = models.DateField("restituito il", null=True, blank=True)
    rientro = models.CharField(
        "condizioni al rientro", max_length=12, choices=Rientro.choices, blank=True
    )
    note_rientro = models.CharField(max_length=255, blank=True)
    importo = models.DecimalField(
        max_digits=12, decimal_places=2, default=Decimal("0"), help_text="Per le vendite."
    )

    class Meta:
        verbose_name = "uscita del bene"
        verbose_name_plural = "prestiti e uscite"
        ordering = ["-data", "-pk"]

    def __str__(self):
        return f"{self.get_tipo_display()} {self.bene.codice} del {self.data:%d/%m/%Y}"

    @property
    def definitiva(self):
        return self.tipo != self.Tipo.PRESTITO

    @property
    def in_corso(self):
        return self.tipo == self.Tipo.PRESTITO and self.restituito_il is None


class PassaggioConsegne(models.Model):
    """Fotografia immutabile dell'inventario consegnata da un responsabile al successivo."""

    data = models.DateField()
    consegnante = models.CharField("consegna", max_length=200)
    consegnante_ruolo = models.CharField("ruolo di chi consegna", max_length=100)
    ricevente = models.CharField("riceve", max_length=200)
    ricevente_ruolo = models.CharField("ruolo di chi riceve", max_length=100)
    note = models.TextField(
        blank=True, help_text="Osservazioni, beni mancanti o danneggiati riscontrati."
    )
    beni = models.JSONField(default=list, editable=False)
    scorte = models.JSONField(
        default=list, editable=False, help_text="Giacenze delle Scorte, se il modulo è acceso."
    )
    numero_beni = models.PositiveIntegerField(editable=False)
    valore_totale = models.DecimalField(max_digits=14, decimal_places=2, editable=False)
    file = models.FileField(upload_to="patrimonio/passaggi/", max_length=255, editable=False)
    impronta = models.CharField(max_length=64, editable=False)
    protocollo = models.ForeignKey(
        "protocollo.Protocollo", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    creato_il = models.DateTimeField(auto_now_add=True)
    creato_da = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        verbose_name = "passaggio di consegne"
        verbose_name_plural = "passaggi di consegne"
        ordering = ["-data", "-pk"]

    def __str__(self):
        return f"Passaggio di consegne del {self.data:%d/%m/%Y}"

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValueError("Un passaggio di consegne non si modifica.")
        super().save(*args, **kwargs)


# --- dispositivi di protezione individuale ------------------------------------------------------


def percorso_documento_dpi(istanza, nome):
    estensione = nome.rsplit(".", 1)[-1].lower() if "." in nome else "bin"
    return f"patrimonio/dpi/{istanza.impronta[:2]}/{istanza.impronta}.{estensione}"


class SchedaDPI(models.Model):
    """Dati del dispositivo di protezione di un bene dell'inventario: individuale (DPI, Reg. UE
    2016/425, D.Lgs. 81/2008 art. 77: si consegna alla persona) o collettivo (transenne, coni,
    estintori, zaino di primo soccorso…: si affida al servizio, in quantità) o monouso (guanti,
    mascherine: si consuma e scala la scorta)."""

    class Uso(models.TextChoices):
        INDIVIDUALE = "individuale", "Individuale (a ogni persona)"
        COLLETTIVO = "collettivo", "Collettivo (al servizio, in quantità)"
        MONOUSO = "monouso", "Monouso (si consuma, non si restituisce)"

    class Categoria(models.TextChoices):
        PRIMA = "I", "I – rischi minimi"
        SECONDA = "II", "II – rischi intermedi"
        TERZA = "III", "III – rischi gravi o mortali"

    bene = models.OneToOneField(Bene, on_delete=models.CASCADE, related_name="dpi")
    protezione = models.BooleanField(
        "dispositivo di protezione (DPI)", default=True,
        help_text="Sì per caschi, giacche, imbracature, guanti (Reg. UE 2016/425); no per "
        "radio, tende, generatori, DAE e altre attrezzature: niente categoria DPI.",
    )  # fmt: skip
    uso = models.CharField(max_length=12, choices=Uso.choices, default=Uso.INDIVIDUALE)
    scorta_minima = models.PositiveIntegerField(
        null=True, blank=True,
        help_text="Sotto questa quantità libera si segnala di riordinare (utile per i monouso).",
    )  # fmt: skip
    categoria_dpi = models.CharField(
        "categoria del DPI", max_length=3, choices=Categoria.choices, default=Categoria.SECONDA,
        blank=True, help_text="Per i DPI individuali; vuota per i dispositivi collettivi.",
    )  # fmt: skip
    norma = models.CharField(max_length=100, blank=True, help_text="Es. EN 397, EN ISO 20471.")
    taglia = models.CharField(max_length=30, blank=True)
    numero_serie = models.CharField("numero di serie o lotto", max_length=100, blank=True)
    fabbricato_il = models.DateField("data di fabbricazione", null=True, blank=True)
    scadenza = models.DateField(
        null=True, blank=True, help_text="Dalle istruzioni del fabbricante. Vuota: non scade."
    )
    verifica_mesi = models.PositiveSmallIntegerField(
        "verifica ogni (mesi)", null=True, blank=True,
        help_text="Periodicità delle verifiche (es. 12 per le imbracature). Vuota: nessuna.",
    )  # fmt: skip
    qualifica_richiesta = models.ForeignKey(
        "volontariato.TipoQualifica", null=True, blank=True, on_delete=models.SET_NULL,
        related_name="+", verbose_name="addestramento richiesto",
        help_text="Per i DPI di III categoria: chi lo riceve senza questa qualifica è segnalato.",
    )  # fmt: skip
    istruzioni = models.FileField(
        "istruzioni del fabbricante", upload_to=percorso_documento_dpi, blank=True, max_length=255
    )
    nome_istruzioni = models.CharField(max_length=255, blank=True, editable=False)
    impronta = models.CharField(max_length=64, blank=True, editable=False)

    class Meta:
        verbose_name = "scheda DPI"
        verbose_name_plural = "schede DPI"

    def __str__(self):
        return f"{'DPI' if self.protezione else 'Attrezzatura'} {self.bene}"

    @property
    def tipo(self):
        return "DPI" if self.protezione else "attrezzatura"


class ConsegnaDPI(ModelloBase):
    """Un pezzo del DPI affidato a una persona, fino alla restituzione."""

    bene = models.ForeignKey(Bene, on_delete=models.PROTECT, related_name="consegne_dpi")
    soggetto = models.ForeignKey(Soggetto, on_delete=models.PROTECT, related_name="dpi_ricevuti")
    consegnato_il = models.DateField("consegnato il")
    note = models.CharField(max_length=255, blank=True, help_text="Es. taglia o numero del pezzo.")
    restituito_il = models.DateField("restituito il", null=True, blank=True)
    note_restituzione = models.CharField(max_length=255, blank=True)
    motivo_forzatura = models.CharField(max_length=255, blank=True, editable=False)
    forzata_da = models.ForeignKey("accounts.Utente", null=True, blank=True, editable=False,
                                   on_delete=models.SET_NULL, related_name="+")  # fmt: skip

    class Meta:
        verbose_name = "consegna di DPI"
        verbose_name_plural = "consegne di DPI"
        ordering = ["-consegnato_il", "-pk"]

    def __str__(self):
        return f"{self.bene.codice} a {self.soggetto} dal {self.consegnato_il:%d/%m/%Y}"

    @property
    def in_corso(self):
        return self.restituito_il is None


class VerificaDPI(ModelloBase):
    """Verifica periodica o manutenzione (registro dei controlli del DPI)."""

    class Esito(models.TextChoices):
        IDONEO = "idoneo", "Idoneo"
        DA_RIPARARE = "riparare", "Da riparare"
        FUORI_USO = "fuori_uso", "Fuori uso"

    bene = models.ForeignKey(Bene, on_delete=models.PROTECT, related_name="verifiche_dpi")
    data = models.DateField()
    esito = models.CharField(max_length=10, choices=Esito.choices)
    eseguita_da = models.CharField(
        "eseguita da",
        max_length=200,
        help_text="Persona formata dell'associazione o ditta esterna.",
    )
    note = models.CharField(max_length=255, blank=True)
    documento = models.FileField(upload_to=percorso_documento_dpi, blank=True, max_length=255)
    nome_documento = models.CharField(max_length=255, blank=True, editable=False)
    impronta = models.CharField(max_length=64, blank=True, editable=False)

    class Meta:
        verbose_name = "verifica di DPI"
        verbose_name_plural = "verifiche di DPI"
        ordering = ["-data", "-pk"]

    def __str__(self):
        return f"Verifica {self.bene.codice} del {self.data:%d/%m/%Y}: {self.get_esito_display()}"


class DistribuzioneDPI(ModelloBase):
    """Un pezzo del DPI dato a un partecipante per un servizio e ritirato alla fine, con la
    dichiarazione di efficienza, danno o smarrimento."""

    class Esito(models.TextChoices):
        EFFICIENTE = "efficiente", "Efficiente"
        DANNEGGIATO = "danneggiato", "Danneggiato"
        SMARRITO = "smarrito", "Smarrito"
        CONSUMATO = "consumato", "Consumato (monouso)"

    bene = models.ForeignKey(Bene, on_delete=models.PROTECT, related_name="distribuzioni_dpi")
    servizio = models.ForeignKey("volontariato.Servizio", on_delete=models.PROTECT,
                                 related_name="distribuzioni_dpi")  # fmt: skip
    soggetto = models.ForeignKey(Soggetto, on_delete=models.PROTECT, related_name="+")
    quantita = models.PositiveIntegerField(
        "quantità", default=1, validators=[MinValueValidator(1)],
        help_text="Per i dispositivi collettivi; per gli individuali è sempre 1.",
    )  # fmt: skip
    distribuito_il = models.DateTimeField()
    distribuito_da_soggetto = models.ForeignKey(
        Soggetto, null=True, blank=True, editable=False, on_delete=models.SET_NULL,
        related_name="+",
    )  # fmt: skip
    restituito_il = models.DateTimeField(null=True, blank=True)
    esito = models.CharField(max_length=12, choices=Esito.choices, blank=True)
    note_esito = models.CharField("note", max_length=255, blank=True)
    ritirato_da_soggetto = models.ForeignKey(
        Soggetto, null=True, blank=True, editable=False, on_delete=models.SET_NULL,
        related_name="+",
    )  # fmt: skip
    riparato_il = models.DateTimeField(
        null=True, blank=True, help_text="Pezzo danneggiato rimesso in uso da una verifica."
    )
    motivo_forzatura = models.CharField(max_length=255, blank=True, editable=False)
    forzata_da = models.ForeignKey("accounts.Utente", null=True, blank=True, editable=False,
                                   on_delete=models.SET_NULL, related_name="+")  # fmt: skip

    class Meta:
        verbose_name = "distribuzione di DPI"
        verbose_name_plural = "distribuzioni di DPI"
        ordering = ["soggetto__cognome", "soggetto__nome", "bene__nome", "pk"]

    def __str__(self):
        return f"{self.bene.nome} a {self.soggetto} ({self.servizio})"

    @property
    def in_corso(self):
        return self.restituito_il is None
