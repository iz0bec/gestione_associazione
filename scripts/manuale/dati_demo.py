# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Dati di fantasia per le schermate del manuale. Da eseguire SOLO su un database
# *              vuoto creato apposta (si rifiuta altrimenti):
# *              DATABASE_URL=.../gestione_demo uv run python manage.py shell < scripts/manuale/dati_demo.py
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************
# ruff: noqa: E501, T201, S106, S311, E402  (dati di prova, password nota del solo utente dimostrativo)

import random
import sys
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from email.message import EmailMessage

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.files.base import ContentFile
from django.utils import timezone
from weasyprint import HTML

from apps.anagrafica.models import Categoria, Soggetto
from apps.calendario.models import Appuntamento
from apps.comunicazioni import servizi as comunicazioni
from apps.core.models import DocumentoPubblico, Organizzazione
from apps.organi import servizi as organi
from apps.organi.forms import RiunioneForm
from apps.organi.models import Organo, Riunione
from apps.protocollo import posta
from apps.protocollo import servizi as protocollo
from apps.protocollo.models import CasellaPosta
from apps.soci import servizi as soci
from apps.soci.models import Sezione, TipologiaSocio
from apps.tesoreria import servizi as tesoreria

if Soggetto.objects.exists() or get_user_model().objects.exists():
    print("RIFIUTATO: il database contiene già dati. Usare un database vuoto creato apposta.")
    sys.exit(1)

random.seed(7)
OGGI = timezone.localdate()
ANNO = OGGI.year
U = get_user_model()

# --- ente e utenti ---------------------------------------------------------------------------
org = Organizzazione.corrente()
org.denominazione = "Associazione di Esempio - Federazione Provinciale"
org.denominazione_breve = "Associazione di Esempio"
org.indirizzo, org.cap, org.comune, org.provincia = (
    "Piazza della Libertà 1",
    "85100",
    "Montebello",
    "PZ",
)
org.email, org.telefono = "segreteria@esempio.invalid", "0971 000000"
org.configurata = True
org.pagina_pubblica = True
org.presentazione = (
    "L'Associazione di Esempio custodisce la memoria di chi ha servito il Paese e promuove i valori "
    "della Costituzione, la pace e la solidarietà tra le generazioni.\n\n"
    "Organizza cerimonie, incontri con le scuole e iniziative di ricerca storica, e sostiene i soci "
    "in difficoltà."
)
org.save()


def persona(cognome, nome, sesso="M", **extra):
    return Soggetto.objects.create(tipo="persona", cognome=cognome, nome=nome, sesso=sesso, **extra)


admin_scheda = persona(
    "Bianchi", "Laura", "F", email="laura.bianchi@esempio.invalid", titolo="Dott.ssa"
)
admin = U.objects.create_user(
    "demo",
    email="demo@esempio.invalid",
    password="Demo-Manuale-2026",
    first_name="Laura",
    last_name="Bianchi",
    soggetto=admin_scheda,
)
admin.groups.add(Group.objects.get(name="Amministratore di sistema"))

# --- sezioni, tipologie, soci ----------------------------------------------------------------
monte = Sezione.objects.filter(attiva=True).first() or Sezione.objects.create(
    codice="001", nome="Montebello"
)
monte.nome, monte.codice, monte.comune, monte.provincia = "Montebello", "001", "Montebello", "PZ"
monte.save()
valle = Sezione.objects.create(codice="002", nome="Valleverde", comune="Valleverde", provincia="PZ")
ordinario = TipologiaSocio.objects.get(nome="Ordinario")
ordinario.quota_annua = Decimal("25")
ordinario.save()

NOMI = [
    ("Rossi", "Mario", "M"),
    ("Verdi", "Giuseppe", "M"),
    ("Russo", "Anna", "F"),
    ("Esposito", "Luigi", "M"),
    ("Romano", "Teresa", "F"),
    ("Colombo", "Martino", "M"),
    ("Ricci", "Maria", "F"),
    ("Marino", "Antonio", "M"),
    ("Gallo", "Pietro", "M"),
    ("Greco", "Lucia", "F"),
    ("Bruno", "Franco", "M"),
    ("Conti", "Elena", "F"),
    ("De Luca", "Paolo", "M"),
    ("Costa", "Giovanna", "F"),
    ("Fontana", "Carlo", "M"),
    ("Moretti", "Rita", "F"),
    ("Barbieri", "Enzo", "M"),
    ("Lombardi", "Silvia", "F"),
    ("Giordano", "Aldo", "M"),
    ("Rinaldi", "Paola", "F"),
]
tutti = []
for i, (cognome, nome, sesso) in enumerate(NOMI):
    s = persona(
        cognome,
        nome,
        sesso,
        email=f"{cognome.lower().replace(' ', '')}.{nome.lower()}@esempio.invalid",
        cellulare=f"333 {1000000 + i * 137:07d}",
        comune=random.choice(["Montebello", "Valleverde"]),
        provincia="PZ",
        data_nascita=date(1940 + i * 2, (i % 12) + 1, (i % 27) + 1),
        indirizzo=f"Via Roma {i + 1}",
        cap="85100",
    )
    tutti.append(s)

try:
    tesoreria.apri_esercizio(ANNO, admin)
except Exception as e:  # noqa: BLE001
    print("esercizio:", e)

soci.carica_lotto(admin, anno=ANNO, numero_da=1000, numero_a=1100)
soci_creati = []
for i, s in enumerate(tutti):
    socio = soci.ammetti_socio(
        s,
        ordinario,
        admin,
        data_ammissione=date(2005 + i % 18, 3, 1),
        sezione=monte if i % 3 else valle,
        delibera="Consiglio direttivo",
    )
    soci_creati.append(socio)
    try:
        if i % 4:  # tre su quattro pagati, gli altri da incassare
            t = soci.rilascia_tessera(
                socio, ANNO, admin, pagata_il=OGGI - timedelta(days=i * 3), metodo="contanti"
            )
            soci.attribuisci_carta(t, admin, str(1000 + i))
        elif i % 8 == 0:
            soci.rilascia_tessera(socio, ANNO, admin)
    except Exception as e:  # noqa: BLE001
        print("tessera", s, e)

# un ex socio oltre il termine di conservazione (per la pagina dei termini)
ex = persona("Antichi", "Ernesto", email="antichi@esempio.invalid")
ex_socio = soci.ammetti_socio(ex, ordinario, admin, data_ammissione=date(1995, 1, 1), sezione=monte)
soci.cessa_socio(ex_socio, admin, data_cessazione=date(ANNO - 12, 6, 30), causa="dimissioni")

enti = [
    Soggetto.objects.create(
        tipo="ente", denominazione=d, email=f"info@{k}.invalid", comune="Montebello", provincia="PZ"
    )
    for d, k in (
        ("Comune di Montebello", "comune-montebello"),
        ("Prefettura di Esempio", "prefettura"),
        ("Istituto Comprensivo Montebello", "scuola-montebello"),
    )
]
autorita = Categoria.objects.get_or_create(nome="Autorità")[0]
for e in enti[:2]:
    e.categorie.add(autorita)

# --- organi e cariche ------------------------------------------------------------------------
cd = Organo.objects.filter(sezione__isnull=True, tipo="consiglio").first()
for s, ruolo in zip(
    tutti[:7],
    [
        "presidente",
        "vicepresidente",
        "segretario",
        "tesoriere",
        "consigliere",
        "consigliere",
        "consigliere",
    ],
    strict=True,
):
    organi.nomina(
        cd, s, ruolo, date(ANNO - 1, 4, 20), admin, atto=f"Assemblea del 20/04/{ANNO - 1}"
    )
for organo_sez in organi.crea_organi_sezione(monte, admin):
    if organo_sez.tipo == "consiglio":
        for s, ruolo in zip(
            tutti[7:11], ["presidente", "segretario", "consigliere", "consigliere"], strict=True
        ):
            organi.nomina(organo_sez, s, ruolo, date(ANNO - 1, 5, 10), admin)
organi.nomina(
    Organo.objects.get(sezione=monte, tipo="consiglio"),
    tutti[0],
    "consigliere",
    date(ANNO - 1, 5, 10),
    admin,
)


def riunione(giorni, punti, convoca=True):
    quando = timezone.localtime() + timedelta(days=giorni)
    dati = {
        "organo": cd.pk,
        "prima_convocazione": quando.strftime("%Y-%m-%dT18:00"),
        "luogo": "Sede sociale, Piazza della Libertà 1",
        "seconda_convocazione": (quando + timedelta(days=1)).strftime("%Y-%m-%dT18:00"),
        "modalita": "presenza",
        "punti": "\n".join(punti),
    }
    form = RiunioneForm(dati, instance=Riunione())
    assert form.is_valid(), form.errors
    r = organi.salva_riunione(form, form.titoli_punti(), admin)
    if convoca:
        organi.convoca(r, admin)
    return r


riunione(
    9,
    [
        "Approvazione del verbale della seduta precedente",
        "Programma della cerimonia del 4 Novembre",
        "Quote sociali " + str(ANNO + 1),
        "Varie ed eventuali",
    ],
)
riunione(30, ["Bilancio preventivo", "Varie ed eventuali"], convoca=False)

# --- protocollo e posta ----------------------------------------------------------------------
for oggetto, direzione, chi in [
    ("Richiesta di patrocinio per la cerimonia del 4 Novembre", "uscita", enti[0]),
    ("Invito alla commemorazione dei caduti", "entrata", enti[1]),
    ("Convocazione del consiglio direttivo", "interno", None),
    ("Richiesta di incontro con le classi terze", "uscita", enti[2]),
]:
    ruolo = "destinatario" if direzione == "uscita" else "mittente"
    corr = (
        [protocollo.corrispondente_da_soggetto(chi, ruolo)]
        if chi
        else [{"ruolo": "mittente", "descrizione": org.denominazione}]
    )
    protocollo.registra_protocollo(
        {"direzione": direzione, "mezzo": "pec" if chi else "mano", "oggetto": oggetto}, corr, admin
    )

casella = CasellaPosta.objects.create(
    nome="Posta della segreteria",
    server="imap.esempio.invalid",
    utente="segreteria@esempio.invalid",
)
for i, (mitt, ogg) in enumerate(
    [
        (
            "Comune di Montebello <protocollo@comune-montebello.invalid>",
            "Calendario delle cerimonie",
        ),
        ("Newsletter <news@offerte.invalid>", "Offerte della settimana"),
        ("posta-certificata@pec.invalid", "ACCETTAZIONE: invio documentazione"),
        ("Paolo De Luca <deluca.paolo@esempio.invalid>", "Richiesta di iscrizione per mio padre"),
    ]
):
    m = EmailMessage()
    m["From"], m["To"], m["Subject"] = mitt, "segreteria@esempio.invalid", ogg
    m["Date"] = (timezone.now() - timedelta(hours=i * 5)).strftime("%a, %d %b %Y %H:%M:%S +0100")
    m["Message-ID"] = f"<demo-{i}@esempio.invalid>"
    m.set_content("Buongiorno,\nvi scrivo in merito all'oggetto.\nCordiali saluti.")
    posta.salva_messaggio(casella, m.as_bytes())

# --- calendario, comunicazioni, documenti pubblici -------------------------------------------
Appuntamento.objects.create(
    titolo="Deposizione della corona al monumento",
    tipo="cerimonia",
    giorno=OGGI + timedelta(days=5),
    ora=time(10, 30),
    luogo="Piazza dei Caduti",
)
Appuntamento.objects.create(
    titolo="Invio del rendiconto", tipo="scadenza", giorno=OGGI - timedelta(days=2)
)
Appuntamento.objects.create(
    titolo="Rinnovo dell'assicurazione della sede",
    tipo="scadenza",
    giorno=OGGI + timedelta(days=12),
)
Appuntamento.objects.create(
    titolo="Incontro con le scuole",
    tipo="evento",
    giorno=OGGI + timedelta(days=16),
    fine_giorno=OGGI + timedelta(days=17),
    luogo="Istituto Comprensivo",
)
comunicazioni.crea_invio(
    admin,
    oggetto="Cerimonia del 4 Novembre",
    corpo="{{ saluto }} {{ nome }},\n\nti aspettiamo alla cerimonia.",
    finalita="istituzionale",
    soggetti=tutti[:12],
)

for titolo, ordine in (("Statuto sociale", 1), ("Regolamento", 2)):
    pdf = HTML(string=f"<h1>{titolo}</h1><p>Testo di esempio.</p>").write_pdf()
    d = DocumentoPubblico(
        titolo=titolo,
        descrizione="Testo di esempio",
        ordine=ordine,
        nome_file=f"{titolo.lower()}.pdf",
        dimensione=len(pdf),
        creato_da=admin,
        modificato_da=admin,
    )
    d.file.save("documento.pdf", ContentFile(pdf), save=False)
    d.save()

# volontariato: registro, un servizio che richiede il BLSD e qualifiche in scadenza
from apps.volontariato import qualifiche  # noqa: E402
from apps.volontariato import servizi as volontariato  # noqa: E402
from apps.volontariato.models import Servizio, TipoQualifica  # noqa: E402

volontari = tutti[:6]
for persona in volontari:
    volontariato.iscrivi(persona, admin)
blsd = TipoQualifica.objects.get(nome="BLSD/DAE")
primo_soccorso = TipoQualifica.objects.get(nome="Primo soccorso")
for persona, tipo, giorni_fa in (
    (volontari[0], blsd, 200),
    (volontari[1], blsd, 700),  # in scadenza
    (volontari[2], blsd, 760),  # scaduta
    (volontari[3], primo_soccorso, 300),
    (volontari[0], primo_soccorso, 1060),  # in scadenza
):
    qualifiche.registra_qualifica(persona, tipo, OGGI - timedelta(days=giorni_fa), admin,
                                  ente="Azienda sanitaria")  # fmt: skip
qualifiche.proponi_da_area(
    volontari[4], blsd, OGGI - timedelta(days=5),
    ContentFile(HTML(string="<h1>Attestato BLSD/DAE</h1>").write_pdf(), name="attestato.pdf"),
    ente="Croce Rossa",
)  # fmt: skip
inizio = timezone.make_aware(datetime.combine(OGGI + timedelta(days=9), time(9)))
presidio = Servizio.objects.create(
    titolo="Assistenza alla corsa podistica", inizio=inizio, fine=inizio + timedelta(hours=4),
    luogo="Piazza principale", sezione=Sezione.predefinita(), creato_da=admin,
)  # fmt: skip
presidio.qualifiche_richieste.add(blsd)
for persona in volontari[:3]:
    volontariato.iscrivi_a_servizio(presidio, persona, utente=admin)

# DPI: giacche alta visibilità (consegnate), un'imbracatura con la verifica annuale, un casco scaduto
from apps.patrimonio import dpi  # noqa: E402
from apps.patrimonio import servizi as patrimonio  # noqa: E402
from apps.patrimonio.forms import BeneForm, SchedaDPIForm  # noqa: E402
from apps.patrimonio.models import CategoriaBene  # noqa: E402

categoria_dpi = CategoriaBene.objects.get(dpi=True)
antincendio = TipoQualifica.objects.get(nome="Antincendio (rischio basso)")
beni_dpi = {}
for nome, quantita, giorni_fa, scheda in (
    ("Giacca ad alta visibilità", 6, 400, {"categoria_dpi": "II", "norma": "EN ISO 20471",
                                            "taglia": "M-XL"}),
    ("Imbracatura anticaduta", 1, 330, {"categoria_dpi": "III", "norma": "EN 361",
                                        "numero_serie": "IMB-2025-014", "verifica_mesi": 12,
                                        "qualifica_richiesta": antincendio.pk}),
    ("Casco di protezione", 2, 2000, {"categoria_dpi": "II", "norma": "EN 397",
                                      "scadenza": OGGI - timedelta(days=20)}),
    ("Coni stradali", 12, 500, {"uso": "collettivo", "categoria_dpi": ""}),
    ("Guanti in nitrile monouso (paia)", 40, 60, {"uso": "monouso", "categoria_dpi": "III",
                                                   "norma": "EN 374", "scorta_minima": 30}),
):  # fmt: skip
    form = BeneForm({"nome": nome, "categoria": categoria_dpi.pk, "quantita": quantita,
                     "conservazione": "buono", "acquisizione": "acquisto",
                     "data_acquisizione": OGGI - timedelta(days=giorni_fa),
                     "valore_acquisizione": "40", "ubicazione": "Magazzino"})  # fmt: skip
    assert form.is_valid(), form.errors
    bene_dpi = patrimonio.salva_bene(form, admin)
    f = SchedaDPIForm(scheda, instance=dpi.scheda(bene_dpi))
    assert f.is_valid(), f.errors
    dpi.salva_scheda(f, admin)
    beni_dpi[nome] = bene_dpi
for persona in volontari[:3]:
    dpi.consegna(beni_dpi["Giacca ad alta visibilità"], persona, admin, note="taglia L")
dpi.registra_verifica(beni_dpi["Imbracatura anticaduta"], admin, data=OGGI - timedelta(days=330),
                      esito="idoneo", eseguita_da="Ditta di verifiche DPI")  # fmt: skip

# modello di servizio, il presidio futuro dal modello, un servizio di ieri con DPI e resoconto
from apps.volontariato.models import TipoServizio  # noqa: E402

modello = TipoServizio.objects.create(
    nome="Assistenza a manifestazioni", titolo="Assistenza alla manifestazione",
    luogo="Piazza principale", testo="Ritrovo in sede 30 minuti prima con la giacca.",
    ora_inizio=time(9), durata_ore=4, posti=4, responsabile=volontari[0],
)  # fmt: skip
modello.dpi_richiesti.add(beni_dpi["Giacca ad alta visibilità"])
modello.dpi_richiesti.add(beni_dpi["Coni stradali"], through_defaults={"quantita": 6})
modello.dpi_richiesti.add(beni_dpi["Guanti in nitrile monouso (paia)"],
                          through_defaults={"quantita": 2})  # fmt: skip
modello.qualifiche_richieste.add(blsd)
presidio.tipo, presidio.responsabile = modello, volontari[0]
presidio.save(update_fields=["tipo", "responsabile"])
presidio.dpi_richiesti.add(beni_dpi["Giacca ad alta visibilità"])
ieri = timezone.make_aware(datetime.combine(OGGI - timedelta(days=1), time(15)))
fatto = Servizio.objects.create(
    titolo="Assistenza al concerto in piazza", tipo=modello, inizio=ieri,
    fine=ieri + timedelta(hours=4), luogo="Piazza principale", sezione=Sezione.predefinita(),
    responsabile=volontari[3], creato_da=admin,
)  # fmt: skip
fatto.dpi_richiesti.add(beni_dpi["Giacca ad alta visibilità"])
fatto.dpi_richiesti.add(beni_dpi["Coni stradali"], through_defaults={"quantita": 6})
fatto.dpi_richiesti.add(beni_dpi["Guanti in nitrile monouso (paia)"],
                        through_defaults={"quantita": 2})  # fmt: skip
for persona in volontari[3:6]:
    volontariato.iscrivi_a_servizio(fatto, persona, utente=admin)
dpi.distribuisci_a_tutti(fatto, utente=admin)
for d, (esito, nota) in zip(
    fatto.distribuzioni_dpi.filter(bene=beni_dpi["Giacca ad alta visibilità"]).order_by("pk"),
    [("efficiente", ""), ("efficiente", ""), ("danneggiato", "Cerniera rotta")],
    strict=True,
):
    dpi.ritira(d, esito, note=nota, da_soggetto=volontari[3])
coni_fatto = fatto.distribuzioni_dpi.get(bene=beni_dpi["Coni stradali"])
dpi.ritira(coni_fatto, "efficiente", quantita=5, da_soggetto=volontari[3])
dpi.ritira(fatto.distribuzioni_dpi.get(bene=beni_dpi["Coni stradali"], restituito_il__isnull=True),
           "smarrito", note="Non ritrovato a fine serata", da_soggetto=volontari[3])  # fmt: skip
volontariato.salva_resoconto(
    fatto, "Servizio regolare: deflusso del pubblico senza problemi, punto informazioni attivo.",
    "Una giacca con la cerniera rotta, da riparare.", soggetto=volontari[3],
)  # fmt: skip

print(
    "Dati dimostrativi pronti:",
    Soggetto.objects.count(),
    "schede,",
    len(soci_creati),
    "soci. Accesso: demo / Demo-Manuale-2026",
)
