# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Modelli degli organi sociali: organi, cariche con storico, riunioni con
# *              convocazioni e ordine del giorno, presenze e deleghe, verbali e delibere.
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

from datetime import date

from django.conf import settings
from django.core.validators import MaxValueValidator
from django.db import models
from django.db.models import Q
from django.urls import reverse

from apps.anagrafica.models import Soggetto
from apps.core.models import ModelloBase


class Organo(models.Model):
    """Organo dell'associazione con le regole di validità delle riunioni."""

    class Tipo(models.TextChoices):
        ASSEMBLEA = "assemblea", "Assemblea dei soci"
        CONSIGLIO = "consiglio", "Organo di amministrazione"
        CONTROLLO = "controllo", "Organo di controllo"
        ALTRO = "altro", "Altro"

    nome = models.CharField(max_length=100)
    sezione = models.ForeignKey(
        "soci.Sezione",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="organi",
        help_text="Vuota = organo dell'associazione (federazione); altrimenti della sezione.",
    )
    sigla = models.CharField(max_length=10, help_text="Usata nei numeri, es. CD, ASS.")
    tipo = models.CharField(max_length=10, choices=Tipo.choices)
    quorum_prima = models.PositiveSmallIntegerField(
        "quorum in prima convocazione (%)",
        default=50,
        validators=[MaxValueValidator(100)],
        help_text="Presenti (con deleghe) oltre questa percentuale degli aventi diritto. "
        "50 = più della metà.",
    )
    quorum_seconda = models.PositiveSmallIntegerField(
        "quorum in seconda convocazione (%)",
        default=0,
        validators=[MaxValueValidator(100)],
        help_text="0 = valida qualunque sia il numero dei presenti.",
    )
    max_deleghe = models.PositiveSmallIntegerField(
        "deleghe per persona",
        default=0,
        help_text="Deleghe che un presente può ricevere (0 = deleghe non ammesse).",
    )
    solo_soci_in_regola = models.BooleanField(
        "votano solo i soci in regola con la quota",
        default=True,
        help_text="Per l'assemblea dei soci.",
    )
    durata_mandato = models.PositiveSmallIntegerField(
        "durata del mandato (anni)",
        null=True,
        blank=True,
        help_text="Secondo lo statuto (es. 4). Vuoto: nessuna scadenza calcolata.",
    )
    preavviso_mandato = models.PositiveSmallIntegerField(
        "preavviso (giorni)",
        default=90,
        help_text="Da quanti giorni prima la scadenza compare nel cruscotto.",
    )
    ordine = models.PositiveSmallIntegerField(default=0)
    attivo = models.BooleanField(default=True)

    class Meta:
        verbose_name = "organo"
        verbose_name_plural = "organi"
        ordering = [models.F("sezione__nome").asc(nulls_first=True), "ordine", "nome"]
        permissions = [("gestisci_cariche", "Può registrare nomine e cessazioni dalle cariche")]
        constraints = [
            models.UniqueConstraint(
                fields=["nome", "sezione"], nulls_distinct=False, name="organo_nome_per_sezione"
            )
        ]

    def __str__(self):
        return f"{self.nome} · {self.sezione.nome}" if self.sezione_id else self.nome

    def get_absolute_url(self):
        return reverse("organi:organo", args=[self.pk])

    @property
    def e_assemblea(self):
        return self.tipo == self.Tipo.ASSEMBLEA

    def cariche_al(self, giorno=None):
        giorno = giorno or date.today()
        # «al» è la data di cessazione: da quel giorno la persona non è più in carica
        return self.cariche.filter(Q(al__isnull=True) | Q(al__gt=giorno), dal__lte=giorno)


def cariche_di(soggetto):
    """Cariche di una persona: prima quelle in corso, poi le concluse (più recenti prima)."""
    cariche = list(soggetto.cariche.select_related("organo__sezione").order_by("-dal"))
    return sorted(cariche, key=lambda c: not c.in_carica)


class Carica(ModelloBase):
    """Incarico di una persona in un organo, con data di inizio e (eventuale) fine."""

    class Ruolo(models.TextChoices):
        PRESIDENTE = "presidente", "Presidente"
        VICEPRESIDENTE = "vicepresidente", "Vicepresidente"
        SEGRETARIO = "segretario", "Segretario"
        TESORIERE = "tesoriere", "Tesoriere"
        CONSIGLIERE = "consigliere", "Consigliere"
        PRESIDENTE_CONTROLLO = "presidente_controllo", "Presidente dell'organo di controllo"
        COMPONENTE = "componente", "Componente"
        SUPPLENTE = "supplente", "Supplente"
        COMMISSARIO = "commissario", "Commissario"

    organo = models.ForeignKey(Organo, on_delete=models.PROTECT, related_name="cariche")
    soggetto = models.ForeignKey(
        Soggetto,
        on_delete=models.PROTECT,
        related_name="cariche",
        limit_choices_to={"tipo": "persona"},
        verbose_name="persona",
    )
    ruolo = models.CharField(max_length=20, choices=Ruolo.choices)
    dal = models.DateField()
    al = models.DateField(null=True, blank=True, help_text="Vuoto = in carica.")
    nomina = models.CharField(
        "atto di nomina", max_length=200, blank=True, help_text="Es. assemblea del 20/04/2026."
    )
    note = models.CharField(max_length=255, blank=True)

    class Meta:
        verbose_name = "carica"
        verbose_name_plural = "cariche"
        ordering = ["organo__ordine", "-al", "ruolo", "soggetto__cognome"]
        constraints = [
            models.CheckConstraint(
                condition=Q(al__isnull=True) | Q(al__gte=models.F("dal")),
                name="carica_date_coerenti",
            )
        ]

    def __str__(self):
        return f"{self.get_ruolo_display()} - {self.soggetto.nome_completo}"

    @property
    def in_carica(self):
        return self.al is None or self.al > date.today()

    @property
    def scadenza_mandato(self):
        """Fine naturale del mandato (inizio + durata dell'organo), se la carica è in corso."""
        anni = self.organo.durata_mandato
        if not anni or not self.in_carica:
            return None
        try:
            return self.dal.replace(year=self.dal.year + anni)
        except ValueError:  # 29 febbraio
            return self.dal.replace(year=self.dal.year + anni, day=28)

    @property
    def vota(self):
        return self.ruolo != self.Ruolo.SUPPLENTE


class RappresentanteLegale(ModelloBase):
    """Chi rappresenta legalmente l'associazione o una sezione, per periodi.

    Di solito è il presidente (e allora non serve indicarlo: le firme ricadono sul presidente
    in carica), ma può essere una persona diversa, anche esterna agli organi gestiti: per
    esempio il presidente nazionale che rappresenta tutte le sezioni di un'associazione
    nazionale. Con «tutta la struttura» la nomina dell'associazione vale anche per le sezioni
    che non ne hanno una propria.
    """

    QUALIFICA_PREDEFINITA = "Il Legale rappresentante"

    sezione = models.ForeignKey(
        "soci.Sezione",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="rappresentanti_legali",
        help_text="Vuota = l'associazione (federazione).",
    )
    tutta_la_struttura = models.BooleanField(
        "vale per tutta la struttura",
        default=False,
        help_text="Solo per l'associazione: rappresenta anche le sezioni che non hanno un "
        "proprio rappresentante legale.",
    )
    soggetto = models.ForeignKey(
        Soggetto,
        on_delete=models.PROTECT,
        related_name="rappresentanze_legali",
        limit_choices_to={"tipo": "persona"},
        verbose_name="persona",
    )
    qualifica = models.CharField(
        max_length=100,
        default=QUALIFICA_PREDEFINITA,
        help_text="Come compare sopra la firma, es. «Il Presidente nazionale», "
        "«Il Commissario straordinario».",
    )
    dal = models.DateField()
    al = models.DateField(
        "data di cessazione",
        null=True,
        blank=True,
        help_text="Vuoto = in carica. Da questo giorno non rappresenta più l'ente.",
    )
    nomina = models.CharField(
        "atto di nomina", max_length=200, blank=True, help_text="Es. delibera, procura, statuto."
    )
    note = models.CharField(max_length=255, blank=True)

    class Meta:
        verbose_name = "rappresentante legale"
        verbose_name_plural = "rappresentanti legali"
        ordering = [models.F("sezione__nome").asc(nulls_first=True), "-dal"]
        constraints = [
            models.CheckConstraint(
                condition=Q(al__isnull=True) | Q(al__gte=models.F("dal")),
                name="rappresentante_date_coerenti",
            ),
            models.CheckConstraint(
                condition=Q(sezione__isnull=True) | Q(tutta_la_struttura=False),
                name="rappresentante_struttura_solo_associazione",
            ),
        ]

    def __str__(self):
        return f"{self.qualifica} - {self.soggetto.nome_completo} ({self.ambito})"

    @property
    def ambito(self):
        if self.sezione_id:
            return f"sezione di {self.sezione.nome}"
        return "tutta la struttura" if self.tutta_la_struttura else "associazione"

    @property
    def in_carica(self):
        return self.al is None or self.al > date.today()

    @property
    def scadenza_mandato(self):
        """Fine naturale del mandato (inizio + durata dell'organo), se la carica è in corso."""
        anni = self.organo.durata_mandato
        if not anni or not self.in_carica:
            return None
        try:
            return self.dal.replace(year=self.dal.year + anni)
        except ValueError:  # 29 febbraio
            return self.dal.replace(year=self.dal.year + anni, day=28)


class Riunione(ModelloBase):
    class Stato(models.TextChoices):
        BOZZA = "bozza", "In preparazione"
        CONVOCATA = "convocata", "Convocata"
        VERBALIZZATA = "verbalizzata", "Verbale chiuso"
        ANNULLATA = "annullata", "Annullata"

    class Modalita(models.TextChoices):
        PRESENZA = "presenza", "In presenza"
        MISTA = "mista", "In presenza e in collegamento"
        REMOTO = "remoto", "In videoconferenza"

    organo = models.ForeignKey(Organo, on_delete=models.PROTECT, related_name="riunioni")
    straordinaria = models.BooleanField(default=False)
    anno = models.PositiveIntegerField(editable=False)
    numero = models.PositiveIntegerField(null=True, blank=True, editable=False)
    prima_convocazione = models.DateTimeField("prima convocazione")
    luogo = models.CharField(max_length=200)
    seconda_convocazione = models.DateTimeField("seconda convocazione", null=True, blank=True)
    luogo_seconda = models.CharField(
        "luogo della seconda convocazione",
        max_length=200,
        blank=True,
        help_text="Vuoto = stesso luogo.",
    )
    modalita = models.CharField(max_length=10, choices=Modalita.choices, default=Modalita.PRESENZA)
    collegamento = models.CharField(
        "istruzioni di collegamento", max_length=500, blank=True, help_text="Link o istruzioni."
    )
    data_convocazione = models.DateField("data della convocazione", null=True, blank=True)
    premessa = models.TextField(
        "testo della convocazione",
        blank=True,
        help_text="Riportato nella lettera prima dell'ordine del giorno.",
    )
    stato = models.CharField(
        max_length=12, choices=Stato.choices, default=Stato.BOZZA, db_index=True
    )
    motivo_annullamento = models.CharField(max_length=255, blank=True)
    presenze_convalidate_il = models.DateTimeField(
        "presenze convalidate il", null=True, blank=True, editable=False,
        help_text="Dopo la convalida il foglio presenze non si modifica (si può riaprire).",
    )  # fmt: skip
    presenze_convalidate_da = models.CharField(
        "presenze convalidate da", max_length=200, blank=True, editable=False
    )
    protocollo_convocazione = models.ForeignKey(
        "protocollo.Protocollo", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        verbose_name = "riunione"
        verbose_name_plural = "riunioni"
        ordering = ["-prima_convocazione"]
        permissions = [
            ("convoca_riunione", "Può convocare e annullare le riunioni"),
            ("verbalizza", "Può redigere e chiudere i verbali"),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["organo", "anno", "numero"], name="riunione_numero_unico"
            )
        ]

    def __str__(self):
        return f"{self.titolo} del {self.prima_convocazione:%d/%m/%Y}"

    def get_absolute_url(self):
        return reverse("organi:riunione", args=[self.pk])

    @property
    def titolo(self):
        tipo = "straordinaria" if self.straordinaria else ""
        n = f" n. {self.numero}/{self.anno}" if self.numero else ""
        return f"{self.organo}{' ' + tipo if tipo else ''}{n}".strip()

    @property
    def modificabile(self):
        return self.stato in (self.Stato.BOZZA, self.Stato.CONVOCATA)


class ModelloConvocazione(models.Model):
    """Testo e ordine del giorno tipici da cui partire per preparare una riunione."""

    nome = models.CharField(max_length=120, unique=True)
    tipo_organo = models.CharField(
        "per l'organo",
        max_length=10,
        choices=Organo.Tipo.choices,
        blank=True,
        help_text="Vuoto = per qualsiasi organo.",
    )
    straordinaria = models.BooleanField("seduta straordinaria", default=False)
    premessa = models.TextField(
        "testo della convocazione",
        blank=True,
        help_text="Riportato nella lettera prima dell'ordine del giorno.",
    )
    punti = models.TextField(
        "ordine del giorno",
        help_text="Un punto per riga. {{ anno }} e {{ anno_precedente }} diventano gli anni "
        "correnti quando si prepara la riunione.",
    )
    ordine = models.PositiveSmallIntegerField(default=0)
    attivo = models.BooleanField(default=True)

    class Meta:
        verbose_name = "modello di convocazione"
        verbose_name_plural = "modelli di convocazione"
        ordering = ["ordine", "nome"]

    def __str__(self):
        return self.nome

    def get_absolute_url(self):
        return reverse("organi:modelli_convocazione")

    def valori(self, oggi=None):
        """Valori iniziali per una nuova riunione, con gli anni sostituiti."""
        anno = (oggi or date.today()).year

        def anni(testo):
            for chiave, valore in (("anno_precedente", anno - 1), ("anno", anno)):
                testo = testo.replace("{{ " + chiave + " }}", str(valore))
                testo = testo.replace("{{" + chiave + "}}", str(valore))
            return testo

        return {
            "straordinaria": self.straordinaria,
            "premessa": anni(self.premessa),
            "punti": anni(self.punti),
        }


class PuntoOdg(models.Model):
    riunione = models.ForeignKey(Riunione, on_delete=models.CASCADE, related_name="punti")
    ordine = models.PositiveSmallIntegerField()
    titolo = models.CharField(max_length=500)
    discussione = models.TextField(blank=True, help_text="Sintesi della discussione (verbale).")

    class Meta:
        verbose_name = "punto all'ordine del giorno"
        verbose_name_plural = "ordine del giorno"
        ordering = ["riunione", "ordine"]
        constraints = [
            models.UniqueConstraint(fields=["riunione", "ordine"], name="punto_ordine_unico")
        ]

    def __str__(self):
        return f"{self.ordine}. {self.titolo}"


class Presenza(models.Model):
    """Avente diritto alla riunione (elenco fissato all'apertura delle presenze)."""

    class Stato(models.TextChoices):
        PRESENTE = "presente", "Presente"
        COLLEGATO = "collegato", "In collegamento"
        DELEGA = "delega", "Rappresentato per delega"
        GIUSTIFICATO = "giustificato", "Assente giustificato"
        ASSENTE = "assente", "Assente"

    riunione = models.ForeignKey(Riunione, on_delete=models.CASCADE, related_name="presenze")
    soggetto = models.ForeignKey(Soggetto, on_delete=models.PROTECT, related_name="+")
    descrizione = models.CharField(max_length=200)
    qualifica = models.CharField(max_length=100, blank=True)
    vota = models.BooleanField(default=True)
    stato = models.CharField(max_length=12, choices=Stato.choices, default=Stato.ASSENTE)
    delegato = models.ForeignKey(
        "self",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="deleghe_ricevute",
        verbose_name="delegato",
    )

    class Meta:
        verbose_name = "presenza"
        verbose_name_plural = "presenze"
        ordering = ["riunione", "descrizione"]
        constraints = [
            models.UniqueConstraint(fields=["riunione", "soggetto"], name="presenza_unica")
        ]

    def __str__(self):
        return self.descrizione

    @property
    def intervenuto(self):
        return self.stato in (self.Stato.PRESENTE, self.Stato.COLLEGATO)


class Verbale(ModelloBase):
    """Verbale di una riunione. Chiuso, riceve il numero del libro e non si modifica più."""

    class Convocazione(models.TextChoices):
        PRIMA = "prima", "Prima convocazione"
        SECONDA = "seconda", "Seconda convocazione"

    riunione = models.OneToOneField(Riunione, on_delete=models.PROTECT, related_name="verbale")
    convocazione = models.CharField(
        max_length=8, choices=Convocazione.choices, default=Convocazione.PRIMA
    )
    inizio = models.DateTimeField("apertura della seduta", null=True, blank=True)
    fine = models.DateTimeField("chiusura della seduta", null=True, blank=True)
    luogo = models.CharField(max_length=200, blank=True)
    presidente = models.CharField("presidente della seduta", max_length=150, blank=True)
    segretario = models.CharField("segretario verbalizzante", max_length=150, blank=True)
    altri_presenti = models.TextField(
        "altri intervenuti", blank=True, help_text="Ospiti o invitati senza diritto di voto."
    )
    apertura = models.TextField(
        "constatazioni iniziali",
        blank=True,
        help_text="Es. verifica della validità della seduta, nomina del segretario.",
    )
    varie = models.TextField("varie ed eventuali", blank=True)
    chiuso = models.BooleanField(default=False, editable=False)
    numero = models.PositiveIntegerField("numero nel libro dei verbali", null=True, editable=False)
    chiuso_il = models.DateTimeField(null=True, blank=True, editable=False)
    chiuso_da = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    file = models.FileField(upload_to="organi/verbali/", max_length=255, blank=True, editable=False)
    impronta = models.CharField(max_length=64, blank=True, editable=False)
    presenti = models.PositiveIntegerField(default=0, editable=False)
    rappresentati = models.PositiveIntegerField(default=0, editable=False)
    aventi_diritto = models.PositiveIntegerField(default=0, editable=False)
    protocollo = models.ForeignKey(
        "protocollo.Protocollo", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        verbose_name = "verbale"
        verbose_name_plural = "verbali"
        ordering = ["-riunione__prima_convocazione"]

    def __str__(self):
        n = f"n. {self.numero} " if self.numero else ""
        return f"Verbale {n}- {self.riunione}"

    def get_absolute_url(self):
        return reverse("organi:verbale", args=[self.riunione_id])


class Delibera(models.Model):
    class Esito(models.TextChoices):
        APPROVATA = "approvata", "Approvata"
        RESPINTA = "respinta", "Respinta"
        RINVIATA = "rinviata", "Rinviata"

    class Votazione(models.TextChoices):
        PALESE = "palese", "Palese"
        SEGRETA = "segreta", "Segreta"
        ACCLAMAZIONE = "acclamazione", "Per acclamazione"

    verbale = models.ForeignKey(Verbale, on_delete=models.PROTECT, related_name="delibere")
    punto = models.ForeignKey(
        PuntoOdg, null=True, blank=True, on_delete=models.SET_NULL, related_name="delibere"
    )
    oggetto = models.CharField(max_length=300)
    testo = models.TextField("dispositivo", help_text="Il testo di ciò che si delibera.")
    votazione = models.CharField(max_length=12, choices=Votazione.choices, default=Votazione.PALESE)
    favorevoli = models.PositiveIntegerField(default=0)
    contrari = models.PositiveIntegerField(default=0)
    astenuti = models.PositiveIntegerField(default=0)
    unanimita = models.BooleanField("all'unanimità", default=False)
    esito = models.CharField(max_length=10, choices=Esito.choices, default=Esito.APPROVATA)
    anno = models.PositiveIntegerField(null=True, editable=False)
    numero = models.PositiveIntegerField(null=True, editable=False)

    class Meta:
        verbose_name = "delibera"
        verbose_name_plural = "delibere"
        ordering = ["-anno", "-numero", "id"]

    def __str__(self):
        n = f"n. {self.numero}/{self.anno} " if self.numero else ""
        return f"Delibera {n}{self.oggetto}"

    @property
    def codice(self):
        if not self.numero:
            return ""
        return f"{self.verbale.riunione.organo.sigla} {self.numero}/{self.anno}"


# --- firme e timbri per le stampe ------------------------------------------------------------


def percorso_contrassegno(istanza, nome):
    """Nome casuale: le immagini non sono raggiungibili per indirizzo e non si servono in rete."""
    from apps.core.immagini import nome_casuale

    return nome_casuale("organi/firme", "png")


class _Contrassegno(models.Model):
    immagine = models.FileField(upload_to=percorso_contrassegno, max_length=255)
    impronta = models.CharField("impronta SHA-256", max_length=64)
    attiva = models.BooleanField(
        "usa nelle stampe", default=True, help_text="Spenta: l'immagine resta ma non si stampa."
    )
    caricata_il = models.DateTimeField(auto_now=True)
    caricata_da = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        abstract = True


class FirmaGrafica(_Contrassegno):
    """Immagine della firma di una persona, stampata sopra il suo nome quando firma un documento
    (in qualunque carica o come rappresentante legale). È una riproduzione grafica, non una
    firma digitale: si carica solo con l'autorizzazione dell'interessato."""

    soggetto = models.OneToOneField(
        Soggetto,
        on_delete=models.CASCADE,
        related_name="firma_grafica",
        limit_choices_to={"tipo": "persona"},
        verbose_name="persona",
    )
    autorizzazione = models.CharField(
        max_length=200,
        blank=True,
        help_text="Come l'interessato ha autorizzato l'uso, es. «autorizzazione scritta del "
        "12/11/2026, prot. 2026-00045».",
    )

    class Meta:
        verbose_name = "firma grafica"
        verbose_name_plural = "firme grafiche"
        permissions = [("gestisci_firme", "Può caricare le firme e i timbri per le stampe")]

    def __str__(self):
        return f"Firma di {self.soggetto.nome_completo}"


class Timbro(_Contrassegno):
    """Timbro dell'associazione (sezione vuota) o di una sezione, accanto alle firme."""

    sezione = models.ForeignKey(
        "soci.Sezione",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="timbri",
        help_text="Vuota = l'associazione (federazione).",
    )

    class Meta:
        verbose_name = "timbro"
        verbose_name_plural = "timbri"
        permissions = [("gestisci_timbri", "Può caricare e gestire i timbri degli enti")]
        constraints = [
            models.UniqueConstraint(
                fields=["sezione"], nulls_distinct=False, name="timbro_unico_per_ente"
            )
        ]

    def __str__(self):
        if self.sezione_id:
            return f"Timbro della sezione di {self.sezione.nome}"
        return "Timbro dell'associazione"


class Delega(ModelloBase):
    """Delega o sostituzione di una carica apicale (presidente, segretario, tesoriere) o
    delega del rappresentante legale.

    - **sostituzione** (facente funzione): il delegato esercita tutte le funzioni del titolare
      impedito o assente, o della carica vacante;
    - **delega di funzioni**: solo gli ambiti indicati (es. la firma delle ricevute).

    Vale dal giorno `dal` al giorno `al` compresi (vuoto = fino a revoca); la revoca vale dal
    giorno `revocata_dal`. Le firme dei documenti di quel periodo e ambito passano al delegato
    (apps/organi/firme.py), con la dicitura «per delega del…» o «facente funzione di…».

    Il delegato può essere chiunque: un componente degli organi, un socio di una sezione (es. il
    presidente della federazione delega un socio della sezione a rappresentarla in una cerimonia
    locale) o una persona esterna. La delega del **rappresentante legale** ha le formalità di una
    procura: solo delega di funzioni, poteri descritti, termine, atto protocollato e firmato dal
    rappresentante legale (con l'accettazione del delegato) prima di avere effetto.
    """

    class Ruolo(models.TextChoices):
        PRESIDENTE = "presidente", "Presidente"
        SEGRETARIO = "segretario", "Segretario"
        TESORIERE = "tesoriere", "Tesoriere"
        RAPPRESENTANTE_LEGALE = "rappresentante_legale", "Rappresentante legale"

    class Tipo(models.TextChoices):
        SOSTITUZIONE = "sostituzione", "Sostituzione (facente funzione)"
        DELEGA = "delega", "Delega di funzioni"

    class Ambito(models.TextChoices):
        ATTI = "atti", "Firma di atti, lettere e attestati"
        CONTABILI = "contabili", "Firma di ricevute e documenti contabili"
        ORGANI = "organi", "Convocazioni degli organi"
        RAPPRESENTANZA = "rappresentanza", "Rappresentanza esterna (enti, cerimonie)"
        PRIVACY = "privacy", "Atti del titolare del trattamento (privacy)"

    sezione = models.ForeignKey(
        "soci.Sezione",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="deleghe",
        help_text="Vuota = l'associazione (federazione).",
    )
    ruolo = models.CharField("carica delegata", max_length=24, choices=Ruolo.choices)
    tipo = models.CharField(max_length=12, choices=Tipo.choices, default=Tipo.DELEGA)
    ambiti = models.JSONField(default=list, blank=True)
    delegante = models.ForeignKey(
        Soggetto,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="deleghe_conferite",
        help_text="Il titolare della carica al primo giorno (vuoto se la carica era vacante).",
    )
    delegato = models.ForeignKey(
        Soggetto,
        on_delete=models.PROTECT,
        related_name="deleghe_ricevute",
        limit_choices_to={"tipo": "persona"},
    )
    qualifica = models.CharField(
        "qualifica del delegato",
        max_length=100,
        blank=True,
        help_text="Come compare sopra la firma, es. «Il Vicepresidente». Vuota = la sua carica.",
    )
    dal = models.DateField()
    al = models.DateField(
        "fino al", null=True, blank=True, help_text="Compreso. Vuoto = fino a revoca."
    )
    poteri = models.TextField(
        "poteri e limiti",
        blank=True,
        help_text="Gli atti che il delegato può compiere e i limiti (obbligatori per il "
        "rappresentante legale).",
    )
    atto = models.CharField(
        max_length=200, blank=True, help_text="Es. delibera n. 3/2026, lettera prot. 2026-00045."
    )
    protocollo = models.ForeignKey(
        "protocollo.Protocollo",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="deleghe",
        editable=False,
        help_text="Atto di delega protocollato.",
    )
    note = models.CharField(max_length=255, blank=True)
    revocata_dal = models.DateField(null=True, blank=True, editable=False)
    motivo_revoca = models.CharField(max_length=255, blank=True, editable=False)

    class Meta:
        verbose_name = "delega"
        verbose_name_plural = "deleghe e sostituzioni"
        ordering = ["-dal", "-pk"]
        constraints = [
            models.CheckConstraint(
                condition=Q(al__isnull=True) | Q(al__gte=models.F("dal")),
                name="delega_date_coerenti",
            )
        ]

    def __str__(self):
        return f"{self.descrizione} - {self.delegato.nome_completo}"

    @property
    def firmata(self):
        """L'atto protocollato non è più in attesa della firma (o non serviva firmarlo)."""
        if self.protocollo_id is None:
            return True
        da_firmare = getattr(self.protocollo, "da_firmare", None)
        return da_firmare is None or not da_firmare.in_attesa

    @property
    def efficace(self):
        """La delega del rappresentante legale ha effetto solo con l'atto firmato."""
        return self.ruolo != self.Ruolo.RAPPRESENTANTE_LEGALE or (
            self.protocollo_id is not None and self.firmata
        )

    @property
    def ente(self):
        return f"sezione di {self.sezione.nome}" if self.sezione_id else "associazione"

    @property
    def descrizione(self):
        carica = self.get_ruolo_display().lower()
        if self.ruolo == self.Ruolo.RAPPRESENTANTE_LEGALE:
            from apps.core.models import Organizzazione

            if Organizzazione.corrente().articolazione:
                return "Procura del rappresentante legale"
            return "Delega del rappresentante legale"
        if self.tipo == self.Tipo.SOSTITUZIONE:
            return f"Facente funzione di {carica}"
        return f"Delega del {carica}"

    @property
    def nomi_ambiti(self):
        if self.tipo == self.Tipo.SOSTITUZIONE:
            return ["tutte le funzioni"]
        nomi = dict(self.Ambito.choices)
        return [nomi.get(a, a) for a in self.ambiti]

    @property
    def fine(self):
        """Ultimo giorno di validità (None = fino a revoca)."""
        from datetime import timedelta

        fine_revoca = self.revocata_dal - timedelta(days=1) if self.revocata_dal else None
        if self.al and fine_revoca:
            return min(self.al, fine_revoca)
        return self.al or fine_revoca

    def valida_il(self, giorno):
        return self.efficace and self.dal <= giorno and (self.fine is None or giorno <= self.fine)

    @property
    def in_vigore(self):
        return self.valida_il(date.today())

    @property
    def stato(self):
        oggi = date.today()
        if self.revocata_dal and self.revocata_dal <= oggi:
            return "revocata"
        if not self.efficace:
            return "da_firmare"
        if self.dal > oggi:
            return "futura"
        return "in_vigore" if self.valida_il(oggi) else "scaduta"
