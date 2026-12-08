# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Modelli delle comunicazioni: modelli di testo con segnaposto, liste di
# *              destinatari, invii con coda e registro, anniversari (compleanni, onomastici,
# *              ricorrenze, anzianità da socio) e auguri automatici.
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.urls import reverse

from apps.anagrafica.models import Categoria, Soggetto
from apps.core.models import ModelloBase


class Finalita(models.TextChoices):
    """Base del trattamento: decide quali consensi servono per ricevere la comunicazione."""

    ISTITUZIONALE = (
        "istituzionale",
        "Istituzionale (convocazioni, ricevute, esiti: nessun consenso)",
    )
    COMUNICAZIONI = "comunicazioni", "Comunicazioni associative (serve il consenso)"
    AUGURI = "auguri", "Auguri e ricorrenze (serve il consenso)"


class Modello(models.Model):
    """Testo riutilizzabile con segnaposto {{ nome }}, {{ anni }}, ... (vedi SEGNAPOSTO)."""

    class Uso(models.TextChoices):
        GENERICO = "generico", "Comunicazione generica"
        CONVOCAZIONE = "convocazione", "Convocazione"
        RICEVUTA = "ricevuta", "Ricevuta della quota"
        DOMANDA = "domanda", "Esito della domanda di iscrizione"
        RICEZIONE = "ricezione", "Conferma di ricezione della domanda"
        COMPLEANNO = "compleanno", "Auguri di compleanno"
        ONOMASTICO = "onomastico", "Auguri di onomastico"
        ANZIANITA = "anzianita", "Anniversario di iscrizione"
        RICORRENZA = "ricorrenza", "Ricorrenza"
        RINNOVO = "rinnovo", "Promemoria di rinnovo della quota"
        TESSERA = "tessera", "Tessera digitale"
        TESSERAMENTO = "tesseramento", "Avviso di nuovo tesseramento alle sezioni"
        SOLLECITO_TESSERE = "sollecito_tess", "Sollecito della richiesta di tessere"
        ATTRIBUZIONE_TESSERE = "attribuz_tess", "Avviso di attribuzione delle tessere"
        RISPOSTA_TESSERE = "risposta_tess", "Richiesta di tessere alla federazione"
        ORDINE_TESSERE = "ordine_tess", "Ordine di tessere alla sede nazionale"

    nome = models.CharField(max_length=100, unique=True)
    uso = models.CharField(max_length=15, choices=Uso.choices, default=Uso.GENERICO)
    oggetto = models.CharField(max_length=200)
    corpo = models.TextField()
    attivo = models.BooleanField(default=True)
    protetto = models.BooleanField(
        "protetto dall'eliminazione",
        default=False,
        help_text="Lucchetto contro l'eliminazione accidentale: per eliminare il modello va tolto.",
    )

    class Meta:
        verbose_name = "modello di comunicazione"
        verbose_name_plural = "modelli di comunicazione"
        ordering = ["uso", "nome"]

    def __str__(self):
        return self.nome


class Lista(models.Model):
    """Lista di destinatari: persone scelte più gruppi dinamici (categorie, soci, organo)."""

    nome = models.CharField(max_length=100, unique=True)
    descrizione = models.CharField(max_length=255, blank=True)
    soggetti = models.ManyToManyField(Soggetto, blank=True, related_name="liste")
    categorie = models.ManyToManyField(Categoria, blank=True, related_name="liste")
    soci_attivi = models.BooleanField("tutti i soci attivi", default=False)
    soci_in_regola = models.BooleanField(
        "solo i soci in regola con la quota dell'anno", default=False
    )
    sezioni = models.ManyToManyField(
        "soci.Sezione",
        blank=True,
        related_name="+",
        verbose_name="solo i soci delle sezioni",
        help_text="Vale per «tutti i soci» e «soci in regola»; nessuna = tutte le sezioni.",
    )
    organo = models.ForeignKey(
        "organi.Organo",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
        verbose_name="componenti in carica dell'organo",
    )
    # rubrica condivisa (apps/comunicazioni/rubrica_condivisa.py)
    condivisa = models.BooleanField(
        "condivisa con le sezioni", default=False,
        help_text="Le sezioni la ricevono in sola lettura, con le schede che non sono di soci "
        "(via API o con il file della rubrica condivisa).",
    )  # fmt: skip
    fonte = models.CharField(max_length=36, blank=True, db_index=True, editable=False)
    fonte_nome = models.CharField(max_length=255, blank=True, editable=False)
    chiave_fonte = models.CharField(max_length=40, blank=True, editable=False)
    ricevuta_il = models.DateTimeField(null=True, blank=True, editable=False)
    resa_locale = models.BooleanField(
        default=False, editable=False,
        help_text="Lista ricevuta che la sezione ha reso locale: la fonte non la aggiorna più.",
    )  # fmt: skip

    class Meta:
        verbose_name = "lista di destinatari"
        verbose_name_plural = "liste di destinatari"
        ordering = ["nome"]
        constraints = [
            models.UniqueConstraint(
                fields=["fonte", "chiave_fonte"], condition=~models.Q(fonte=""),
                name="lista_ricevuta_unica",
            ),
        ]  # fmt: skip

    def __str__(self):
        return self.nome

    def get_absolute_url(self):
        return reverse("comunicazioni:lista", args=[self.pk])

    @property
    def ricevuta(self):
        """Lista ricevuta da un'altra installazione (la federazione): non si modifica qui."""
        return bool(self.fonte) and not self.resa_locale


class SchedaRicevuta(models.Model):
    """Scheda dell'anagrafica ricevuta con la rubrica condivisa: lega la scheda della fonte
    (la federazione) a quella locale. `impronta` = dati dell'ultimo aggiornamento, per
    accorgersi delle correzioni fatte qui (che il giro successivo sostituisce)."""

    fonte = models.CharField(max_length=36, db_index=True)
    fonte_nome = models.CharField(max_length=255, blank=True)
    chiave = models.CharField(max_length=40)
    soggetto = models.ForeignKey(Soggetto, on_delete=models.CASCADE, related_name="ricevuta_da")
    impronta = models.CharField(max_length=64)
    ricevuta_il = models.DateTimeField()

    class Meta:
        verbose_name = "scheda ricevuta"
        verbose_name_plural = "schede ricevute"
        constraints = [
            models.UniqueConstraint(fields=["fonte", "chiave"], name="scheda_ricevuta_unica"),
        ]

    def __str__(self):
        return f"{self.soggetto} (da {self.fonte_nome})"


class Invio(ModelloBase):
    """Una comunicazione inviata a più destinatari (un messaggio separato per ciascuno)."""

    class Stato(models.TextChoices):
        BOZZA = "bozza", "Bozza"
        IN_CODA = "in_coda", "In coda"
        INVIATO = "inviato", "Inviato"
        CON_ERRORI = "con_errori", "Inviato con errori"
        ANNULLATO = "annullato", "Annullato"

    oggetto = models.CharField(max_length=200)
    corpo = models.TextField(help_text="Si possono usare i segnaposto, es. {{ nome }}.")
    finalita = models.CharField(
        max_length=15, choices=Finalita.choices, default=Finalita.COMUNICAZIONI
    )
    modello = models.ForeignKey(Modello, null=True, blank=True, on_delete=models.SET_NULL)
    stato = models.CharField(
        max_length=12, choices=Stato.choices, default=Stato.BOZZA, db_index=True
    )
    programmato_il = models.DateTimeField(
        "invio programmato", null=True, blank=True, help_text="Vuoto = appena confermato."
    )
    confermato_il = models.DateTimeField(null=True, blank=True, editable=False)
    completato_il = models.DateTimeField(null=True, blank=True, editable=False)
    protocolla = models.BooleanField(
        "protocolla in uscita", default=False, help_text="Al termine dell'invio."
    )
    protocollo = models.ForeignKey(
        "protocollo.Protocollo", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    servizio = models.ForeignKey(
        "core.ServizioInvio",
        verbose_name="spedisci da",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="invii",
        help_text="Vuoto: il server generale. Con un servizio PEC chi ha la PEC la riceve per PEC, "
        "gli altri per email dal server generale.",
    )
    telegram = models.BooleanField(
        "anche su Telegram", default=False, help_text="A chi ha collegato Telegram."
    )
    email = models.BooleanField(
        "per email", default=True, help_text="Tolto: solo SMS, WhatsApp o Telegram."
    )
    sms = models.BooleanField("anche per SMS", default=False)
    whatsapp = models.BooleanField("anche su WhatsApp", default=False)
    testo_breve = models.CharField(
        "testo breve (SMS e WhatsApp)",
        max_length=320,
        blank=True,
        help_text="Con i segnaposto. Vuoto: l'oggetto della comunicazione.",
    )
    origine = models.CharField(max_length=30, blank=True, editable=False)
    origine_id = models.PositiveBigIntegerField(null=True, blank=True, editable=False)
    riservato = models.BooleanField(
        default=False,
        editable=False,
        help_text="Es. credenziali «per conto»: chi inoltra la casella di arrivo lo passa solo "
        "all'incaricato della trattazione (intestazione X-Gestione-Riservato).",
    )
    contesto = models.JSONField(default=dict, blank=True, editable=False)

    class Meta:
        verbose_name = "invio"
        verbose_name_plural = "invii"
        ordering = ["-creato_il"]
        permissions = [("conferma_invio", "Può confermare l'invio delle comunicazioni")]
        indexes = [models.Index(fields=["origine", "origine_id"])]

    def __str__(self):
        return self.oggetto

    def get_absolute_url(self):
        return reverse("comunicazioni:invio", args=[self.pk])

    @property
    def modificabile(self):
        return self.stato == self.Stato.BOZZA

    @property
    def finalita_breve(self):
        return {
            "istituzionale": "istituzionale",
            "comunicazioni": "associativa",
            "auguri": "auguri",
        }[self.finalita]

    @property
    def per_chi(self):
        """A chi va, per gli elenchi: la sezione (invii della campagna tessere), le liste scelte,
        un nome, due nomi o «N destinatari» (esclusi i non raggiungibili)."""
        if sezione := (self.contesto or {}).get("sezione"):
            return sezione
        nomi = [d.nome or d.email for d in self.destinatari.all() if d.stato != "escluso"]
        if liste := (self.contesto or {}).get("liste"):
            return f"{liste} ({len(nomi)})"
        if len(nomi) <= 2:
            return ", ".join(n for n in nomi if n)
        return f"{len(nomi)} destinatari"

    @property
    def titolo(self):
        """Oggetto per elenchi e intestazioni: con un solo destinatario i segnaposto sono risolti
        con i suoi dati (come nell'email inviata); con più destinatari restano quelli personali."""
        from .servizi import componi, contesto_destinatario, contesto_generale

        destinatari = list(self.destinatari.all()) if self.pk else []
        if len(destinatari) == 1:
            contesto = contesto_destinatario(self, destinatari[0])
        else:
            contesto = {**contesto_generale(), **self.contesto}
        return " ".join(componi(self.oggetto, contesto).split())


class Destinatario(models.Model):
    class Stato(models.TextChoices):
        IN_ATTESA = "in_attesa", "In attesa"
        INVIATO = "inviato", "Inviato"
        ERRORE = "errore", "Errore"
        ESCLUSO = "escluso", "Escluso"

    invio = models.ForeignKey(Invio, on_delete=models.CASCADE, related_name="destinatari")
    soggetto = models.ForeignKey(
        Soggetto, null=True, blank=True, on_delete=models.SET_NULL, related_name="comunicazioni"
    )

    class Canale(models.TextChoices):
        EMAIL = "email", "Email"
        PEC = "pec", "PEC"

    nome = models.CharField(max_length=200)
    email = models.EmailField(blank=True, help_text="Indirizzo email o PEC, secondo il canale.")
    canale = models.CharField(max_length=5, choices=Canale.choices, default=Canale.EMAIL)
    stato = models.CharField(
        max_length=10, choices=Stato.choices, default=Stato.IN_ATTESA, db_index=True
    )
    message_id = models.CharField(max_length=255, blank=True, db_index=True)
    esito_pec = models.CharField(
        max_length=30, blank=True, help_text="Ultima ricevuta PEC (accettazione, consegna...)."
    )
    telegram_stato = models.CharField(
        max_length=10, blank=True, help_text="Vuoto: non su Telegram; in_attesa, inviato, errore."
    )
    telegram_errore = models.CharField(max_length=255, blank=True)
    motivo = models.CharField(max_length=255, blank=True)
    tentativi = models.PositiveSmallIntegerField(default=0)
    inviato_il = models.DateTimeField(null=True, blank=True)
    contesto = models.JSONField(default=dict, blank=True)

    class Meta:
        verbose_name = "destinatario"
        verbose_name_plural = "destinatari"
        ordering = ["nome"]
        constraints = [
            models.UniqueConstraint(
                fields=["invio", "soggetto"],
                condition=models.Q(soggetto__isnull=False),
                name="destinatario_unico_per_invio",
            )
        ]

    def __str__(self):
        return f"{self.nome} <{self.email}>"

    ESITI_PEC = {
        "accettazione": "accettata", "presa-in-carico": "presa in carico",
        "non-accettazione": "non accettata", "avvenuta-consegna": "consegnata",
        "errore-consegna": "non consegnata", "preavviso-errore-consegna": "non consegnata",
        "rilevazione-virus": "rifiutata (virus)",
    }  # fmt: skip

    @property
    def esito_pec_testo(self):
        return self.ESITI_PEC.get(self.esito_pec, self.esito_pec)


class ConsegnaMessaggio(models.Model):
    """SMS o messaggio WhatsApp di una comunicazione a un destinatario."""

    class Canale(models.TextChoices):
        SMS = "sms", "SMS"
        WHATSAPP = "whatsapp", "WhatsApp"

    class Stato(models.TextChoices):
        IN_ATTESA = "in_attesa", "In attesa"
        INVIATO = "inviato", "Inviato"
        ERRORE = "errore", "Errore"

    destinatario = models.ForeignKey(
        Destinatario, on_delete=models.CASCADE, related_name="consegne"
    )
    canale = models.CharField(max_length=10, choices=Canale.choices)
    numero = models.CharField(max_length=20)
    stato = models.CharField(
        max_length=10, choices=Stato.choices, default=Stato.IN_ATTESA, db_index=True
    )
    errore = models.CharField(max_length=255, blank=True)
    tentativi = models.PositiveSmallIntegerField(default=0)
    riferimento = models.CharField(max_length=100, blank=True, help_text="Id del fornitore.")
    inviato_il = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "consegna di messaggio"
        verbose_name_plural = "consegne di messaggi"
        constraints = [
            models.UniqueConstraint(
                fields=["destinatario", "canale"], name="una_consegna_per_canale"
            )
        ]

    def __str__(self):
        return f"{self.get_canale_display()} a {self.numero}"


def percorso_allegato_invio(istanza, nome):
    return f"comunicazioni/{istanza.invio_id}/{istanza.impronta[:20]}"


class AllegatoInvio(models.Model):
    invio = models.ForeignKey(Invio, on_delete=models.CASCADE, related_name="allegati")
    file = models.FileField(upload_to=percorso_allegato_invio, max_length=255)
    nome = models.CharField(max_length=255)
    tipo = models.CharField(max_length=100)
    dimensione = models.PositiveBigIntegerField()
    impronta = models.CharField(max_length=64)

    class Meta:
        verbose_name = "allegato"
        verbose_name_plural = "allegati"

    def __str__(self):
        return self.nome


# --- anniversari -----------------------------------------------------------------------------


class Onomastico(models.Model):
    """Calendario degli onomastici: nome proprio e giorno della festa."""

    nome = models.CharField(max_length=50, unique=True, help_text="In minuscolo, senza accenti.")
    giorno = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(31)]
    )
    mese = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(12)]
    )
    santo = models.CharField(max_length=150, blank=True)

    class Meta:
        verbose_name = "onomastico"
        verbose_name_plural = "calendario degli onomastici"
        ordering = ["mese", "giorno", "nome"]

    def __str__(self):
        return f"{self.nome.title()} ({self.giorno}/{self.mese})"


class Ricorrenza(models.Model):
    """Data da ricordare ogni anno (festa nazionale, fondazione della sezione, commemorazione)."""

    nome = models.CharField(max_length=150)
    giorno = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(31)]
    )
    mese = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(12)]
    )
    anno_inizio = models.PositiveIntegerField(
        "anno dell'evento",
        null=True,
        blank=True,
        help_text="Per calcolare l'anniversario (es. 1918).",
    )
    descrizione = models.TextField(blank=True)
    lista = models.ForeignKey(
        Lista,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        verbose_name="destinatari degli auguri",
    )
    modello = models.ForeignKey(
        Modello,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        verbose_name="modello del messaggio",
    )
    invio_automatico = models.BooleanField(
        default=False,
        help_text="Prepara e invia il messaggio alla lista il giorno della ricorrenza.",
    )
    attiva = models.BooleanField(default=True)

    class Meta:
        verbose_name = "ricorrenza"
        verbose_name_plural = "ricorrenze"
        ordering = ["mese", "giorno"]

    def __str__(self):
        return f"{self.nome} ({self.giorno}/{self.mese})"


class Automazione(models.Model):
    """Auguri automatici per un tipo di anniversario."""

    class Tipo(models.TextChoices):
        COMPLEANNO = "compleanno", "Compleanni"
        ONOMASTICO = "onomastico", "Onomastici"
        ANZIANITA = "anzianita", "Anniversari di iscrizione"

    class Destinatari(models.TextChoices):
        SOCI = "soci", "Soci attivi"
        ANAGRAFICA = "anagrafica", "Tutte le persone dell'anagrafica"

    tipo = models.CharField(max_length=12, choices=Tipo.choices, unique=True)
    attiva = models.BooleanField(default=False)
    modello = models.ForeignKey(Modello, null=True, blank=True, on_delete=models.SET_NULL)
    destinatari = models.CharField(
        max_length=12, choices=Destinatari.choices, default=Destinatari.SOCI
    )
    anni = models.CharField(
        "anni da festeggiare",
        max_length=100,
        blank=True,
        default="1,5,10,15,20,25,30,40,50,60",
        help_text="Solo per l'iscrizione: anni di anzianità che ricevono gli auguri.",
    )
    ultimo_giorno = models.DateField(null=True, blank=True, editable=False)
    ora = models.PositiveSmallIntegerField(
        "ora dell'invio", default=9, validators=[MaxValueValidator(23)]
    )

    class Meta:
        verbose_name = "auguri automatici"
        verbose_name_plural = "auguri automatici"
        ordering = ["tipo"]

    def __str__(self):
        return self.get_tipo_display()

    def anni_scelti(self):
        return {int(a) for a in self.anni.replace(" ", "").split(",") if a.isdigit()}


class PromemoriaRinnovo(models.Model):
    """Promemoria automatici ai soci non in regola con la quota dell'anno (una sola riga)."""

    attivo = models.BooleanField(default=False)
    modello = models.ForeignKey(
        Modello, null=True, blank=True, on_delete=models.SET_NULL,
        limit_choices_to={"uso": "rinnovo"}, verbose_name="modello del messaggio",
    )  # fmt: skip
    date_invio = models.CharField(
        "date dell'invio",
        max_length=200,
        default="15/01, 01/03, 15/04, 01/06",
        help_text="Giorno/mese, separati da virgola: in quei giorni parte il promemoria ai soci "
        "non ancora in regola con la quota dell'anno.",
    )
    ora = models.PositiveSmallIntegerField(
        "ora dell'invio", default=9, validators=[MaxValueValidator(23)]
    )
    ultimo_giorno = models.DateField(null=True, blank=True, editable=False)

    class Meta:
        verbose_name = "promemoria di rinnovo"
        verbose_name_plural = "promemoria di rinnovo"

    def __str__(self):
        return "Promemoria di rinnovo della quota"

    @classmethod
    def corrente(cls):
        return cls.objects.get_or_create(pk=1)[0]

    def date_scelte(self):
        """Insiemi di (giorno, mese) validi tra quelli scritti."""
        scelte = set()
        for parte in self.date_invio.replace(";", ",").split(","):
            pezzi = parte.strip().replace("-", "/").replace(".", "/").split("/")
            if len(pezzi) == 2 and all(p.strip().isdigit() for p in pezzi):
                giorno, mese = int(pezzi[0]), int(pezzi[1])
                if 1 <= mese <= 12 and 1 <= giorno <= 31:
                    scelte.add((giorno, mese))
        return scelte


class DestinatarioRegistrato(models.Model):
    """Impedisce di mandare due volte gli stessi auguri automatici alla stessa persona."""

    automazione = models.CharField(max_length=40)
    soggetto = models.ForeignKey(Soggetto, on_delete=models.CASCADE, related_name="+")
    giorno = models.DateField()
    invio = models.ForeignKey(Invio, null=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["automazione", "soggetto", "giorno"], name="auguri_una_volta"
            )
        ]

    def __str__(self):
        return f"{self.automazione} {self.giorno}: {self.soggetto_id}"
