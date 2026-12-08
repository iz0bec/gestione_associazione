# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Modelli del registro di protocollo: registrazioni in entrata, uscita e
# *              interne, corrispondenti, allegati con impronta, registro giornaliero,
# *              caselle di posta e messaggi ricevuti da protocollare, spedizioni per
# *              email o PEC dei protocolli in uscita con l'esito per destinatario.
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

from pathlib import Path

from django.conf import settings
from django.core.validators import RegexValidator
from django.db import models
from django.db.models import Q
from django.urls import reverse
from django.utils import timezone

from apps.anagrafica.models import Soggetto
from apps.core.models import ModelloBase

SEQ_PROTOCOLLO = "protocollo"  # annuale


class Classificazione(models.Model):
    """Voce del titolario di classificazione (es. 01.02 - Soci / Ammissioni)."""

    codice = models.CharField(max_length=20, unique=True)
    descrizione = models.CharField(max_length=200)
    attiva = models.BooleanField(default=True)
    anni_tenuta = models.PositiveSmallIntegerField(
        "anni di tenuta", null=True, blank=True,
        help_text="Anni dalla chiusura di un fascicolo prima del versamento nell'archivio di "
        "deposito; vuoto: il valore generale.",
    )  # fmt: skip

    class Meta:
        verbose_name = "classificazione"
        verbose_name_plural = "titolario di classificazione"
        ordering = ["codice"]

    def __str__(self):
        return f"{self.codice} - {self.descrizione}"


class ProtocolloQuerySet(models.QuerySet):
    def visibili_a(self, utente):
        """I documenti riservati solo a chi ha il permesso specifico."""
        if utente.has_perm("protocollo.vedi_riservati"):
            return self
        return self.filter(riservato=False)

    def validi(self):
        return self.filter(annullato=False)


class Protocollo(ModelloBase):
    """Registrazione di protocollo. Numero, data, oggetto, testo e corrispondenti non si modificano:
    un errore si corregge annullando la registrazione e registrandone una nuova."""

    class Direzione(models.TextChoices):
        ENTRATA = "entrata", "In entrata"
        USCITA = "uscita", "In uscita"
        INTERNO = "interno", "Interno"

    class Mezzo(models.TextChoices):
        EMAIL = "email", "Email"
        PEC = "pec", "PEC"
        POSTA = "posta", "Posta ordinaria"
        RACCOMANDATA = "raccomandata", "Raccomandata"
        MANO = "mano", "Consegna a mano"
        MESSAGGISTICA = "messaggistica", "Messaggistica"
        API = "api", "Collegamento telematico (API)"
        ALTRO = "altro", "Altro"

    anno = models.PositiveIntegerField(editable=False)
    numero = models.PositiveIntegerField(editable=False)
    registrato_il = models.DateTimeField(
        "data di registrazione", default=timezone.now, editable=False
    )
    direzione = models.CharField(max_length=8, choices=Direzione.choices)
    mezzo = models.CharField(max_length=15, choices=Mezzo.choices, default=Mezzo.EMAIL)
    oggetto = models.CharField(max_length=500)
    testo = models.TextField(
        blank=True,
        help_text="Corpo del messaggio (email, PEC, messaggistica) o trascrizione del documento.",
    )
    data_documento = models.DateField("data del documento", null=True, blank=True)
    riferimento_mittente = models.CharField(
        "protocollo del mittente",
        max_length=100,
        blank=True,
        help_text="Numero e data assegnati dal mittente, se presenti.",
    )
    data_ricezione = models.DateField(
        "data di ricezione", null=True, blank=True, help_text="Se diversa dalla registrazione."
    )
    classificazione = models.ForeignKey(
        Classificazione, null=True, blank=True, on_delete=models.PROTECT, related_name="protocolli"
    )
    risposta_a = models.ForeignKey(
        "self",
        verbose_name="in risposta a",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="risposte",
    )
    riservato = models.BooleanField(
        default=False, help_text="Visibile solo a chi è autorizzato ai documenti riservati."
    )
    note = models.TextField(blank=True)
    annullato = models.BooleanField(default=False, editable=False)
    motivo_annullamento = models.CharField(max_length=500, blank=True, editable=False)
    annullato_il = models.DateTimeField(null=True, blank=True, editable=False)
    annullato_da = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
        editable=False,
    )

    objects = ProtocolloQuerySet.as_manager()

    class Meta:
        verbose_name = "protocollo"
        verbose_name_plural = "protocolli"
        ordering = ["-anno", "-numero"]
        permissions = [
            ("annulla_protocollo", "Può annullare una registrazione di protocollo"),
            ("vedi_riservati", "Può vedere i protocolli riservati"),
            ("esporta_protocollo", "Può esportare e stampare il registro di protocollo"),
        ]
        constraints = [
            models.UniqueConstraint(fields=["anno", "numero"], name="protocollo_numero_unico")
        ]
        indexes = [models.Index(fields=["registrato_il"])]

    def __str__(self):
        return f"Prot. {self.segnatura} - {self.oggetto[:60]}"

    def get_absolute_url(self):
        return reverse("protocollo:dettaglio", args=[self.pk])

    @property
    def segnatura(self):
        return f"{self.anno}-{self.numero:05d}"

    @property
    def mittenti(self):
        return [c for c in self.corrispondenti.all() if c.ruolo == Corrispondente.Ruolo.MITTENTE]

    @property
    def destinatari(self):
        return [
            c for c in self.corrispondenti.all() if c.ruolo == Corrispondente.Ruolo.DESTINATARIO
        ]


class FascicoloQuerySet(models.QuerySet):
    def visibili_a(self, utente):
        """I fascicoli riservati solo a chi può vedere i documenti riservati."""
        if utente.has_perm("protocollo.vedi_riservati"):
            return self
        return self.filter(riservato=False)

    def aperti(self):
        return self.filter(chiuso_il__isnull=True)

    def correnti(self):
        """Archivio corrente: aperti e chiusi non ancora versati nel deposito."""
        return self.filter(versamento__isnull=True)

    def in_deposito(self):
        return self.filter(versamento__isnull=False)


SEQ_VERSAMENTO = "versamento_deposito"


class VersamentoDeposito(models.Model):
    """Versamento di fascicoli chiusi dall'archivio corrente all'archivio di deposito, con
    l'elenco di versamento protocollato (numerazione annuale `versamento_deposito`)."""

    anno = models.PositiveIntegerField(editable=False)
    numero = models.PositiveIntegerField(editable=False)
    versato_il = models.DateTimeField(auto_now_add=True)
    versato_da = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+"
    )
    protocollo = models.ForeignKey(
        Protocollo, null=True, blank=True, on_delete=models.PROTECT, related_name="+",
        help_text="Protocollo interno con l'elenco di versamento.",
    )  # fmt: skip
    fascicoli_versati = models.PositiveIntegerField(default=0)

    class Meta:
        verbose_name = "versamento nell'archivio di deposito"
        verbose_name_plural = "versamenti nell'archivio di deposito"
        ordering = ["-anno", "-numero"]
        constraints = [
            models.UniqueConstraint(fields=["anno", "numero"], name="versamento_numero_unico")
        ]

    def __str__(self):
        return f"Versamento {self.numero}/{self.anno}"


class Fascicolo(ModelloBase):
    """Fascicolo: raccoglie i protocolli di una stessa pratica o affare. Numerato per voce del
    titolario e anno (es. 01.02/2026/3, sequenza `fascicolo_<id classificazione>`). Chiuso non
    accetta più documenti; non si cancella."""

    classificazione = models.ForeignKey(
        Classificazione, on_delete=models.PROTECT, related_name="fascicoli"
    )
    anno = models.PositiveIntegerField(editable=False)
    numero = models.PositiveIntegerField(editable=False)
    oggetto = models.CharField(max_length=500)
    descrizione = models.TextField(blank=True)
    responsabile = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
        help_text="Chi segue la pratica.",
    )
    riservato = models.BooleanField(
        default=False, help_text="Visibile solo a chi è autorizzato ai documenti riservati."
    )
    chiuso_il = models.DateTimeField(null=True, blank=True, editable=False)
    chiuso_da = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
        editable=False,
    )
    protocolli = models.ManyToManyField(
        Protocollo, through="DocumentoFascicolo", related_name="fascicoli", blank=True
    )
    versamento = models.ForeignKey(
        VersamentoDeposito, null=True, blank=True, on_delete=models.PROTECT,
        related_name="fascicoli", editable=False,
        help_text="Versamento con cui il fascicolo è passato nell'archivio di deposito.",
    )  # fmt: skip

    objects = FascicoloQuerySet.as_manager()

    class Meta:
        verbose_name = "fascicolo"
        verbose_name_plural = "fascicoli"
        ordering = ["-anno", "classificazione__codice", "-numero"]
        permissions = [
            ("chiudi_fascicolo", "Può chiudere e riaprire i fascicoli"),
            ("versa_deposito", "Può versare i fascicoli nell'archivio di deposito e richiamarli"),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["classificazione", "anno", "numero"], name="fascicolo_numero_unico"
            )
        ]

    def __str__(self):
        return f"Fascicolo {self.segnatura} - {self.oggetto[:60]}"

    def get_absolute_url(self):
        return reverse("protocollo:fascicolo", args=[self.pk])

    @property
    def segnatura(self):
        return f"{self.classificazione.codice}/{self.anno}/{self.numero}"

    @property
    def aperto(self):
        return self.chiuso_il is None

    @property
    def in_deposito(self):
        return self.versamento_id is not None


class DocumentoFascicolo(models.Model):
    """Inserimento di un protocollo in un fascicolo (un protocollo può stare in più fascicoli)."""

    fascicolo = models.ForeignKey(Fascicolo, on_delete=models.CASCADE, related_name="documenti")
    protocollo = models.ForeignKey(
        Protocollo, on_delete=models.PROTECT, related_name="inserimenti_fascicolo"
    )
    aggiunto_il = models.DateTimeField(auto_now_add=True)
    aggiunto_da = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        verbose_name = "documento del fascicolo"
        verbose_name_plural = "documenti del fascicolo"
        constraints = [
            models.UniqueConstraint(
                fields=["fascicolo", "protocollo"], name="fascicolo_protocollo_unico"
            )
        ]

    def __str__(self):
        return f"{self.protocollo.segnatura} nel fascicolo {self.fascicolo.segnatura}"


class Corrispondente(models.Model):
    """Mittente o destinatario: legato all'anagrafica, con il testo fissato alla registrazione."""

    class Ruolo(models.TextChoices):
        MITTENTE = "mittente", "Mittente"
        DESTINATARIO = "destinatario", "Destinatario"

    protocollo = models.ForeignKey(
        Protocollo, on_delete=models.CASCADE, related_name="corrispondenti"
    )
    ruolo = models.CharField(max_length=12, choices=Ruolo.choices)
    soggetto = models.ForeignKey(
        Soggetto, null=True, blank=True, on_delete=models.SET_NULL, related_name="protocolli"
    )
    descrizione = models.CharField(max_length=300)
    indirizzo = models.CharField(
        max_length=300, blank=True, help_text="Email, PEC o indirizzo postale usato."
    )

    class Meta:
        verbose_name = "corrispondente"
        verbose_name_plural = "corrispondenti"
        ordering = ["ruolo", "id"]

    def __str__(self):
        return self.descrizione


def percorso_allegato(istanza, nome):
    """Nome su disco ricavato dall'impronta: mai dal nome scelto da chi carica il file."""
    estensione = "".join(c for c in Path(nome).suffix.lower() if c.isalnum())[:10]
    p = istanza.protocollo
    return f"protocollo/{p.anno}/{p.numero:05d}/{istanza.impronta[:20]}.{estensione or 'bin'}"


class Allegato(models.Model):
    """File del documento protocollato. Non si sostituisce né si cancella dall'interfaccia."""

    protocollo = models.ForeignKey(Protocollo, on_delete=models.PROTECT, related_name="allegati")
    file = models.FileField(upload_to=percorso_allegato, max_length=255)
    nome = models.CharField("nome del file", max_length=255)
    tipo = models.CharField(max_length=100, blank=True)
    dimensione = models.PositiveBigIntegerField()
    impronta = models.CharField("impronta SHA-256", max_length=64)
    principale = models.BooleanField(default=False, help_text="Documento principale.")
    caricato_il = models.DateTimeField(auto_now_add=True)
    caricato_da = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+"
    )
    firma = models.JSONField(
        "verifica della firma digitale", null=True, blank=True, editable=False,
        help_text="Esito della verifica (firme_digitali.verifica); vuoto se il file non è firmato.",
    )  # fmt: skip

    class Meta:
        verbose_name = "allegato"
        verbose_name_plural = "allegati"
        ordering = ["-principale", "id"]

    def __str__(self):
        return self.nome

    @property
    def firmato(self):
        return bool(self.firma) and self.firma.get("esito") != "illeggibile"

    @property
    def firma_valida(self):
        return bool(self.firma) and self.firma.get("esito") == "valida"

    @property
    def e_p7m(self):
        return self.nome.lower().endswith(".p7m")

    @property
    def firme(self):
        """Le firme verificate, con le date pronte per i template."""
        from datetime import datetime

        def data(valore):
            return datetime.fromisoformat(valore) if valore else None

        return [
            f | {"data": data(f.get("data")), "valido_al": data(f.get("valido_al"))}
            for f in (self.firma or {}).get("firme", [])
        ]


def percorso_da_firmare(istanza, nome):
    p = istanza.protocollo
    return f"protocollo/{p.anno}/{p.numero:05d}/da_firmare_{istanza.impronta[:20]}.pdf"


class DocumentoDaFirmare(models.Model):
    """Bozza del documento principale preparata dal gestionale e in attesa della firma digitale
    (o autografa): il protocollo non si spedisce finché non arriva il documento firmato."""

    protocollo = models.OneToOneField(
        Protocollo, on_delete=models.PROTECT, related_name="da_firmare"
    )
    file = models.FileField(upload_to=percorso_da_firmare, max_length=255)
    nome = models.CharField("nome del file", max_length=255)
    impronta = models.CharField("impronta SHA-256", max_length=64)
    firmatario = models.CharField(max_length=200, blank=True)
    creato_il = models.DateTimeField(auto_now_add=True)
    creato_da = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+"
    )
    firmato_il = models.DateTimeField(null=True, blank=True)
    firmato = models.ForeignKey(
        Allegato, null=True, blank=True, on_delete=models.PROTECT, related_name="+",
        help_text="Il documento firmato, diventato documento principale del protocollo.",
    )  # fmt: skip

    class Meta:
        verbose_name = "documento da firmare"
        verbose_name_plural = "documenti da firmare"

    def __str__(self):
        return f"{self.nome} ({self.protocollo.segnatura})"

    @property
    def in_attesa(self):
        return self.firmato_il is None


class RegistroGiornaliero(models.Model):
    """PDF del registro di protocollo di un giorno, generato una volta e conservato con impronta."""

    data = models.DateField(unique=True)
    file = models.FileField(upload_to="protocollo/registri/", max_length=255)
    impronta = models.CharField("impronta SHA-256", max_length=64)
    registrazioni = models.PositiveIntegerField()
    primo_numero = models.CharField(max_length=20, blank=True)
    ultimo_numero = models.CharField(max_length=20, blank=True)
    generato_il = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "registro giornaliero"
        verbose_name_plural = "registri giornalieri"
        ordering = ["-data"]

    def __str__(self):
        return f"Registro del {self.data:%d/%m/%Y}"


class CaselleReali(models.Manager):
    """Le caselle IMAP vere: la casella interna dei contatti via API resta fuori da elenchi,
    configurazione e scaricamento (i suoi messaggi la raggiungono come relazione)."""

    def get_queryset(self):
        return super().get_queryset().filter(interna=False)


class CasellaPosta(models.Model):
    """Casella IMAP (email o PEC) da cui scaricare i messaggi da protocollare."""

    nome = models.CharField(max_length=100)
    interna = models.BooleanField(default=False, editable=False)
    pec = models.BooleanField("è una PEC", default=False)
    server = models.CharField("server IMAP", max_length=200)
    porta = models.PositiveIntegerField(default=993)
    ssl = models.BooleanField("connessione cifrata (SSL/TLS)", default=True)
    utente = models.CharField(max_length=200)
    password_cifrata = models.TextField(editable=False, blank=True)
    cartella = models.CharField(max_length=100, default="INBOX")
    cartella_processata = models.CharField(
        "cartella dei messaggi scaricati",
        max_length=100,
        default="PROCESSATA",
        blank=True,
        validators=[
            RegexValidator(
                r"^[A-Za-z0-9][A-Za-z0-9 _.\-]*$",
                "Solo lettere senza accenti, cifre, spazi, punti, trattini e trattini bassi.",
            )
        ],
        help_text="Dopo lo scaricamento i messaggi vengono spostati in questa cartella del server "
        "(creata se manca). Vuota: restano dove sono.",
    )
    cartella_scartata = models.CharField(
        "cartella dei messaggi scartati",
        max_length=100,
        default="SCARTATA",
        blank=True,
        validators=[
            RegexValidator(
                r"^[A-Za-z0-9][A-Za-z0-9 _.\-]*$",
                "Solo lettere senza accenti, cifre, spazi, punti, trattini e trattini bassi.",
            )
        ],
        help_text="I messaggi scartati nel programma vengono spostati in questa cartella del "
        "server (creata se manca), al giro di scaricamento successivo. Vuota: restano dove sono.",
    )
    giorni = models.PositiveIntegerField(
        "giorni da scaricare",
        default=30,
        help_text="Al primo scaricamento e come finestra di controllo.",
    )
    attiva = models.BooleanField(
        "usata dal protocollo",
        default=True,
        help_text="Si abilita in Protocollo → Caselle: solo le caselle usate vengono lette.",
    )
    ultimo_controllo = models.DateTimeField(null=True, blank=True, editable=False)
    ultimo_errore = models.CharField(max_length=500, blank=True, editable=False)
    servizio_risposta = models.ForeignKey(
        "core.ServizioInvio",
        verbose_name="rispondi con",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="caselle",
        help_text="Servizio di invio proposto per rispondere ai messaggi arrivati qui. "
        "Vuoto: quello con lo stesso indirizzo della casella.",
    )

    # inoltro dei messaggi scaricati (apps/protocollo/inoltri.py), al posto di quello del fornitore
    inoltro_attivo = models.BooleanField("inoltra i messaggi", default=False)
    inoltro_dal = models.DateTimeField(null=True, blank=True, editable=False)
    inoltro_destinatari = models.ManyToManyField(
        "anagrafica.Soggetto", blank=True, related_name="+", verbose_name="inoltra a"
    )
    inoltro_indirizzi = models.TextField(
        "altri indirizzi",
        blank=True,
        help_text="Uno per riga, per chi non è in anagrafica.",
    )
    inoltro_incaricato = models.ForeignKey(
        "anagrafica.Soggetto",
        verbose_name="incaricato della trattazione",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
        help_text="Riceve, da solo, i messaggi riservati (es. credenziali «per conto»).",
    )
    inoltro_servizio = models.ForeignKey(
        "core.ServizioInvio",
        verbose_name="inoltra con",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
        help_text="Vuoto: il server generale.",
    )

    tutte = models.Manager()
    objects = CaselleReali()

    class Meta:
        verbose_name = "casella di posta"
        verbose_name_plural = "caselle di posta"
        ordering = ["nome"]
        default_manager_name = "objects"

    def __str__(self):
        return self.nome

    @property
    def indirizzo(self):
        return self.utente if "@" in self.utente else ""

    def servizio_stesso_indirizzo(self):
        """Servizio di invio attivo con indirizzo e tipo (PEC o email) della casella."""
        from apps.core.models import ServizioInvio

        if not self.indirizzo:
            return None
        tipo = ServizioInvio.Tipo.PEC if self.pec else ServizioInvio.Tipo.EMAIL
        return ServizioInvio.objects.filter(
            attivo=True, tipo=tipo, indirizzo__iexact=self.indirizzo
        ).first()

    @property
    def descrizione_inoltro(self):
        from .inoltri import descrizione

        return descrizione(self)

    def servizio_per_risposte(self):
        """«Rispondi con» se attivo, altrimenti il servizio con lo stesso indirizzo."""
        scelto = self.servizio_risposta
        if scelto is not None and scelto.attivo:
            return scelto
        return self.servizio_stesso_indirizzo()

    def imposta_password(self, password):
        from apps.core.cifratura import cifra

        self.password_cifrata = cifra(password)

    def password(self):
        from apps.core.cifratura import decifra

        return decifra(self.password_cifrata)


class MessaggioQuerySet(models.QuerySet):
    def da_esaminare(self):
        return self.filter(stato=MessaggioRicevuto.Stato.NUOVO)

    def visibili(self):
        """Senza quelli scartati e ripuliti (ne resta solo la riga, per non riscaricarli)."""
        return self.filter(ripulito_il__isnull=True)


class MessaggioRicevuto(models.Model):
    """Messaggio scaricato da una casella: si protocolla o si scarta (con motivo)."""

    class Stato(models.TextChoices):
        NUOVO = "nuovo", "Da esaminare"
        PROTOCOLLATO = "protocollato", "Protocollato"
        SCARTATO = "scartato", "Scartato"

    casella = models.ForeignKey(CasellaPosta, on_delete=models.PROTECT, related_name="messaggi")
    message_id = models.CharField(max_length=500)
    mittente = models.CharField(max_length=500)
    mittente_email = models.EmailField(max_length=254, blank=True)
    destinatari = models.TextField(blank=True)
    oggetto = models.CharField(max_length=500, blank=True)
    data = models.DateTimeField(null=True, blank=True)
    testo = models.TextField(blank=True, help_text="Solo testo: l'HTML non viene mai mostrato.")
    file_eml = models.FileField(upload_to="protocollo/posta/", max_length=255)
    impronta = models.CharField(max_length=64)
    allegati = models.JSONField(default=list, blank=True)
    scaricato_il = models.DateTimeField(auto_now_add=True)
    stato = models.CharField(
        max_length=12, choices=Stato.choices, default=Stato.NUOVO, db_index=True
    )
    protocollo = models.ForeignKey(
        Protocollo, null=True, blank=True, on_delete=models.SET_NULL, related_name="messaggi"
    )
    motivo_scarto = models.CharField(max_length=255, blank=True)
    gestito_da = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    gestito_il = models.DateTimeField(null=True, blank=True)
    ripulito_il = models.DateTimeField(
        null=True,
        blank=True,
        editable=False,
        help_text="Scartato e ripulito: testo, allegati e file originale eliminati.",
    )
    # posizione sulla casella IMAP: "" = dove l'ha lasciato lo scaricamento (PROCESSATA)
    cartella_server = models.CharField(max_length=10, blank=True, editable=False)
    spostare_in = models.CharField(
        max_length=10,
        blank=True,
        editable=False,
        db_index=True,
        help_text="Spostamento sul server in attesa del prossimo scaricamento "
        "(processata, scartata, cestino).",
    )
    errore_server = models.CharField(max_length=300, blank=True, editable=False)
    inoltro_esaminato = models.BooleanField(default=False, editable=False)

    objects = MessaggioQuerySet.as_manager()

    class Meta:
        verbose_name = "messaggio ricevuto"
        verbose_name_plural = "messaggi ricevuti"
        ordering = ["-data", "-id"]
        permissions = [
            ("gestisci_posta", "Può esaminare, protocollare e scartare la posta ricevuta"),
            ("ripulisci_posta", "Può eliminare definitivamente il contenuto della posta scartata"),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["casella", "message_id"], name="messaggio_unico_per_casella"
            ),
            models.CheckConstraint(
                condition=~Q(stato="scartato") | ~Q(motivo_scarto=""),
                name="scarto_con_motivo",
            ),
        ]

    def __str__(self):
        return self.oggetto or "(senza oggetto)"

    def get_absolute_url(self):
        return reverse("protocollo:messaggio", args=[self.pk])


class InoltroMessaggio(models.Model):
    """Inoltro di un messaggio scaricato a un destinatario (coda rieseguibile)."""

    class Stato(models.TextChoices):
        IN_ATTESA = "in_attesa", "In attesa"
        INOLTRATO = "inoltrato", "Inoltrato"
        ERRORE = "errore", "Non riuscito"

    class Modo(models.TextChoices):
        TRASPARENTE = "trasparente", "Reindirizzato"
        ALLEGATO = "allegato", "Con l'originale allegato"

    messaggio = models.ForeignKey(
        MessaggioRicevuto, on_delete=models.CASCADE, related_name="inoltri"
    )
    email = models.EmailField()
    riservato = models.BooleanField(default=False)
    stato = models.CharField(
        max_length=10, choices=Stato.choices, default=Stato.IN_ATTESA, db_index=True
    )
    modo = models.CharField(max_length=12, choices=Modo.choices, blank=True)
    tentativi = models.PositiveSmallIntegerField(default=0)
    errore = models.CharField(max_length=300, blank=True)
    creato_il = models.DateTimeField(auto_now_add=True)
    inoltrato_il = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "inoltro di un messaggio"
        verbose_name_plural = "inoltri dei messaggi"
        ordering = ["-creato_il"]
        constraints = [models.UniqueConstraint(fields=["messaggio", "email"], name="inoltro_unico")]

    def __str__(self):
        return f"{self.messaggio} → {self.email}"


class Spedizione(ModelloBase):
    """Invio per email o PEC di un protocollo in uscita: un messaggio per destinatario, con
    l'esito di ciascuno (per la PEC aggiornato dalle ricevute di accettazione e consegna)."""

    class Canale(models.TextChoices):
        EMAIL = "email", "Email"
        PEC = "pec", "PEC"

    protocollo = models.ForeignKey(Protocollo, on_delete=models.PROTECT, related_name="spedizioni")
    canale = models.CharField(max_length=5, choices=Canale.choices)
    servizio = models.ForeignKey(
        "core.ServizioInvio",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="spedizioni",
        help_text="Server di invio (Sistema → Servizi di posta). Vuoto: server generale.",
    )
    mittente = models.CharField(max_length=254)
    oggetto = models.CharField(max_length=600)
    testo = models.TextField()
    allegati = models.ManyToManyField(Allegato, blank=True, related_name="spedizioni")
    segnatura = models.TextField(
        "segnatura XML", blank=True, editable=False,
        help_text="Segnatura di protocollo AgID (Segnatura.xml) firmata, spedita con il messaggio.",
    )  # fmt: skip

    class Meta:
        verbose_name = "spedizione"
        verbose_name_plural = "spedizioni"
        ordering = ["-creato_il", "-id"]
        permissions = [
            ("spedisci_protocollo", "Può spedire per email o PEC i protocolli in uscita")
        ]

    def __str__(self):
        return f"{self.get_canale_display()} del prot. {self.protocollo.segnatura}"

    @property
    def con_errori(self):
        """Destinatari in errore di invio (si possono rimettere in coda)."""
        return any(d.stato == "errore" for d in self.destinatari.all())


class DestinatarioSpedizione(models.Model):
    class Stato(models.TextChoices):
        IN_ATTESA = "in_attesa", "In coda"
        INVIATO = "inviato", "Inviato"
        ACCETTATO = "accettato", "Accettato dal gestore"
        CONSEGNATO = "consegnato", "Consegnato"
        NON_ACCETTATO = "non_accettato", "Non accettato"
        NON_CONSEGNATO = "non_consegnato", "Non consegnato"
        ERRORE = "errore", "Errore di invio"

    FINALI = (Stato.CONSEGNATO, Stato.NON_ACCETTATO, Stato.NON_CONSEGNATO, Stato.ERRORE)

    spedizione = models.ForeignKey(Spedizione, on_delete=models.CASCADE, related_name="destinatari")
    corrispondente = models.ForeignKey(
        Corrispondente, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    nome = models.CharField(max_length=300)
    indirizzo = models.EmailField(max_length=254)
    stato = models.CharField(
        max_length=15, choices=Stato.choices, default=Stato.IN_ATTESA, db_index=True
    )
    message_id = models.CharField(max_length=300, blank=True, db_index=True)
    tentativi = models.PositiveSmallIntegerField(default=0)
    dettaglio = models.CharField(max_length=500, blank=True)
    inviato_il = models.DateTimeField(null=True, blank=True)
    aggiornato_il = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "destinatario della spedizione"
        verbose_name_plural = "destinatari della spedizione"
        ordering = ["id"]

    def __str__(self):
        return f"{self.nome} <{self.indirizzo}>"


class ModelloProtocollo(models.Model):
    """Registrazione tipica da cui partire: direzione, mezzo, classificazione, oggetto, testo e
    liste di distribuzione precompilati (tutto modificabile prima di registrare)."""

    nome = models.CharField(max_length=120, unique=True)
    direzione = models.CharField(
        max_length=8, choices=Protocollo.Direzione.choices, default=Protocollo.Direzione.USCITA
    )
    mezzo = models.CharField(
        max_length=15, choices=Protocollo.Mezzo.choices, default=Protocollo.Mezzo.EMAIL
    )
    classificazione = models.ForeignKey(
        Classificazione, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    oggetto = models.CharField(
        max_length=500,
        help_text="{{ anno }}, {{ anno_precedente }}, {{ data }} e {{ organizzazione }} diventano "
        "i valori del giorno; i puntini (...) ricordano cosa completare.",
    )
    testo = models.TextField(
        blank=True, help_text="Corpo del messaggio, con gli stessi segnaposto."
    )
    liste = models.ManyToManyField(
        "comunicazioni.Lista",
        blank=True,
        related_name="+",
        verbose_name="liste di distribuzione",
        help_text="Destinatari proposti (solo per uscita e interno).",
    )
    riservato = models.BooleanField(default=False)
    ordine = models.PositiveSmallIntegerField(default=0)
    attivo = models.BooleanField(default=True)
    protetto = models.BooleanField(
        "protetto dall'eliminazione",
        default=False,
        help_text="Lucchetto contro l'eliminazione accidentale: per eliminare il modello va tolto.",
    )

    class Meta:
        verbose_name = "modello di registrazione"
        verbose_name_plural = "modelli di registrazione"
        ordering = ["ordine", "nome"]

    def __str__(self):
        return self.nome

    def get_absolute_url(self):
        return reverse("protocollo:modelli")

    def valori(self, oggi=None):
        """Valori iniziali per una nuova registrazione, con i segnaposto sostituiti."""
        from django.utils import timezone

        from apps.comunicazioni.servizi import componi
        from apps.core.models import Organizzazione

        oggi = oggi or timezone.localdate()
        contesto = {
            "anno": oggi.year,
            "anno_precedente": oggi.year - 1,
            "data": oggi.strftime("%d/%m/%Y"),
            "organizzazione": Organizzazione.corrente().denominazione,
        }
        valori = {
            "direzione": self.direzione,
            "mezzo": self.mezzo,
            "classificazione": self.classificazione_id,
            "oggetto": componi(self.oggetto, contesto)[:500],
            "testo": componi(self.testo, contesto),
            "riservato": self.riservato,
        }
        if self.direzione != Protocollo.Direzione.ENTRATA:
            valori["liste"] = list(self.liste.values_list("pk", flat=True))
        return valori


class ManualeGestione(models.Model):
    """Dati organizzativi del manuale di gestione documentale (uno per installazione).

    Il resto del manuale (sistema, ruoli, titolario, caselle, regole del registro) si compone
    dalla configurazione reale al momento della stampa; ogni adozione si protocolla come
    registrazione interna con il PDF allegato.
    """

    responsabile = models.ForeignKey(
        Soggetto, null=True, blank=True, on_delete=models.SET_NULL, related_name="+",
        limit_choices_to={"tipo": "persona"},
        verbose_name="responsabile della gestione documentale",
    )  # fmt: skip
    vicario = models.ForeignKey(
        Soggetto, null=True, blank=True, on_delete=models.SET_NULL, related_name="+",
        limit_choices_to={"tipo": "persona"}, verbose_name="vicario del responsabile",
    )  # fmt: skip
    responsabile_conservazione = models.ForeignKey(
        Soggetto, null=True, blank=True, on_delete=models.SET_NULL, related_name="+",
        limit_choices_to={"tipo": "persona"}, verbose_name="responsabile della conservazione",
    )  # fmt: skip
    conservatore = models.CharField(
        "conservazione dei documenti",
        max_length=255,
        blank=True,
        help_text="Chi conserva registri e documenti nel lungo periodo, es. «conservatore "
        "qualificato X, contratto del ...» oppure «copie periodiche su supporto esterno».",
    )
    atto_adozione = models.CharField(
        "atto di adozione",
        max_length=200,
        blank=True,
        help_text="Es. «delibera del Consiglio direttivo n. 5 del 20/11/2026».",
    )
    integrazioni = models.TextField(
        "disposizioni aggiuntive",
        blank=True,
        help_text="Regole organizzative proprie dell'ente (orari, uffici, casi particolari), "
        "riportate in un capitolo del manuale. Ammessi grassetto, elenchi e titoli Markdown.",
    )
    versione = models.PositiveIntegerField(default=0, editable=False)
    adottato_il = models.DateField(null=True, blank=True, editable=False)
    protocollo = models.ForeignKey(
        Protocollo, null=True, blank=True, on_delete=models.SET_NULL, related_name="+",
        editable=False, verbose_name="protocollo dell'ultima adozione",
    )  # fmt: skip
    documento_pubblico = models.ForeignKey(
        "core.DocumentoPubblico", null=True, blank=True, on_delete=models.SET_NULL,
        related_name="+", editable=False,
    )  # fmt: skip

    class Meta:
        verbose_name = "manuale di gestione"
        verbose_name_plural = "manuale di gestione"
        permissions = [
            ("gestisci_manuale", "Può preparare e adottare il manuale di gestione documentale")
        ]

    def __str__(self):
        return f"Manuale di gestione documentale (versione {self.versione or 'bozza'})"

    @classmethod
    def corrente(cls):
        manuale, _ = cls.objects.get_or_create(pk=1)
        return manuale


class VersioneManuale(models.Model):
    """Versione adottata del manuale di gestione: il PDF è l'allegato del protocollo di adozione,
    consultabile da tutti gli utenti (e, se scelto, pubblicato fra i documenti pubblici)."""

    versione = models.PositiveIntegerField(unique=True)
    adottata_il = models.DateField()
    atto_adozione = models.CharField("atto di adozione", max_length=200, blank=True)
    protocollo = models.ForeignKey(Protocollo, on_delete=models.PROTECT, related_name="+")
    allegato = models.ForeignKey(Allegato, on_delete=models.PROTECT, related_name="+")
    allegato_pubblico = models.ForeignKey(
        Allegato, null=True, blank=True, on_delete=models.PROTECT, related_name="+",
        help_text="Variante per la pubblicazione (senza utenti né account), prodotta all'adozione.",
    )  # fmt: skip
    adottata_da = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    pubblicata = models.BooleanField("pubblicata fra i documenti pubblici", default=False)

    class Meta:
        verbose_name = "versione del manuale di gestione"
        verbose_name_plural = "versioni del manuale di gestione"
        ordering = ["-versione"]

    def __str__(self):
        return f"Manuale di gestione documentale, versione {self.versione}"


class SigilloSegnatura(models.Model):
    """Certificato e chiave con cui si firma (XAdES-B) la segnatura di protocollo. Si usa
    l'ultimo caricato; quelli precedenti restano per memoria (la segnatura contiene il suo)."""

    certificato = models.TextField("certificato (PEM)")
    catena = models.TextField("catena dei certificati (PEM)", blank=True)
    chiave_cifrata = models.TextField(editable=False)
    titolare = models.CharField(max_length=300)
    emittente = models.CharField(max_length=300)
    valido_dal = models.DateTimeField()
    valido_al = models.DateTimeField()
    qualificato = models.BooleanField(
        "sigillo elettronico qualificato", default=False,
        help_text="Dichiarato da chi lo carica: rilasciato da un prestatore qualificato (eIDAS).",
    )  # fmt: skip
    generato = models.BooleanField(
        default=False, help_text="Certificato generato dall'installazione (non qualificato)."
    )
    caricato_il = models.DateTimeField(auto_now_add=True)
    caricato_da = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        verbose_name = "sigillo della segnatura"
        verbose_name_plural = "sigilli della segnatura"
        ordering = ["-caricato_il", "-id"]

    def __str__(self):
        return f"{self.titolare} (fino al {timezone.localtime(self.valido_al):%d/%m/%Y})"
