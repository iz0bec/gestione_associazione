# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Rubrica condivisa fra ente e subordinati: la federazione segna le liste
# *              «condivise» e le sezioni le ricevono in sola lettura con le schede dei
# *              componenti (mai schede di soci), via API (GET /rubrica) o con il file
# *              esportato e importato con anteprima. La fonte decide il contenuto: le
# *              correzioni fatte in sezione sono segnalate e sostituite al giro successivo.
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

import hashlib
import json
import uuid
from dataclasses import dataclass, field

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from apps.anagrafica.models import Categoria, Soggetto
from apps.core.audit import Azione, registra
from apps.core.models import Organizzazione

from .models import Lista, SchedaRicevuta

FORMATO = "gestione-associazione/rubrica-condivisa"
VERSIONE = 1
# dati di contatto che viaggiano: mai data e luogo di nascita, note, foto o consensi
CAMPI = [
    "tipo",
    "titolo",
    "nome",
    "cognome",
    "denominazione",
    "qualifica",
    "email",
    "pec",
    "telefono",
    "cellulare",
    "indirizzo",
    "cap",
    "comune",
    "provincia",
    "nazione",
]
CAMPI_ENTE = [
    "codice_fiscale",
    "partita_iva",
]  # solo per gli enti (per le persone è un dato personale)
MAX_SCHEDE = 5000


class FileNonValido(ValidationError):
    pass


# --- lato fonte (federazione) ---------------------------------------------------------------------


def condivisibili():
    """Le schede che possono uscire: mai soci (né ex soci), archiviate, anonimizzate o decedute."""
    return Soggetto.objects.filter(
        socio__isnull=True,
        attivo=True,
        archiviato_il__isnull=True,
        anonimizzato_il__isnull=True,
        data_decesso__isnull=True,
    )


def liste_condivise():
    return Lista.objects.filter(condivisa=True, fonte="").prefetch_related("categorie")


def _filtro_membri(lista):
    q = Q(pk__in=lista.soggetti.values("pk"))
    categorie = list(lista.categorie.all())
    if categorie:
        q |= Q(categorie__in=categorie)
    return q


def membri(lista):
    return condivisibili().filter(_filtro_membri(lista)).distinct()


def soci_esclusi(lista):
    """Quante schede di soci (scelte o nelle categorie) restano fuori dalla condivisione."""
    return Soggetto.objects.filter(_filtro_membri(lista), socio__isnull=False).distinct().count()


def _scheda(s, categorie_condivise):
    riga = {"chiave": str(s.pk), **{c: getattr(s, c) or "" for c in CAMPI}}
    if s.tipo == Soggetto.Tipo.ENTE:
        riga.update({c: getattr(s, c) or "" for c in CAMPI_ENTE})
    riga["categorie"] = sorted(c.nome for c in s.categorie.all() if c.pk in categorie_condivise)
    return riga


def pacchetto():
    """Le liste condivise con le schede dei componenti, nel formato del file e dell'API."""
    from apps.api.chiavi import istanza

    liste = list(liste_condivise())
    categorie = {c.pk for lista in liste for c in lista.categorie.all()}
    schede, righe = {}, []
    for lista in liste:
        chiavi = []
        for s in membri(lista).prefetch_related("categorie").order_by("pk"):
            chiavi.append(str(s.pk))
            schede.setdefault(s.pk, _scheda(s, categorie))
        righe.append(
            {
                "chiave": str(lista.pk),
                "nome": lista.nome,
                "descrizione": lista.descrizione,
                "categorie": sorted(c.nome for c in lista.categorie.all()),
                "membri": chiavi,
            }
        )
    return {
        "formato": FORMATO,
        "versione": VERSIONE,
        "fonte": {
            "istanza": str(istanza().uuid),
            "denominazione": Organizzazione.corrente().denominazione,
        },
        "generato_il": timezone.now().isoformat(),
        "liste": righe,
        "schede": list(schede.values()),
    }


def esporta(utente):
    """Il file per le sezioni non collegate (JSON)."""
    dati = pacchetto()
    registra(
        Azione.ESPORTAZIONE,
        utente=utente,
        descrizione="Rubrica condivisa (file per le sezioni)",
        liste=len(dati["liste"]),
        schede=len(dati["schede"]),
    )
    return json.dumps(dati, ensure_ascii=False, indent=1).encode()


# --- lato ricevente (sezione) ---------------------------------------------------------------------


@dataclass
class Esito:
    fonte_nome: str = ""
    liste_nuove: list = field(default_factory=list)
    liste_aggiornate: list = field(default_factory=list)
    liste_staccate: list = field(default_factory=list)
    liste_prese_in_carico: list = field(default_factory=list)
    liste_affiancate: list = field(default_factory=list)
    schede_nuove: int = 0
    schede_adottate: int = 0
    schede_aggiornate: int = 0
    schede_staccate: int = 0
    correzioni_sostituite: list = field(default_factory=list)
    saltate: list = field(default_factory=list)
    avvisi: list = field(default_factory=list)

    @property
    def cambiamenti(self):
        return bool(
            self.liste_nuove
            or self.liste_aggiornate
            or self.liste_staccate
            or self.liste_prese_in_carico
            or self.schede_nuove
            or self.schede_adottate
            or self.schede_aggiornate
            or self.schede_staccate
        )

    def riepilogo(self):
        parti = []
        if self.liste_nuove:
            parti.append(f"{len(self.liste_nuove)} liste nuove")
        if self.liste_affiancate:
            parti.append(
                f"{len(self.liste_affiancate)} accanto a liste locali con lo stesso nome "
                "(lasciate intatte)"
            )
        if self.liste_prese_in_carico:
            parti.append(f"{len(self.liste_prese_in_carico)} liste locali prese in carico")
        if self.liste_aggiornate:
            parti.append(f"{len(self.liste_aggiornate)} liste aggiornate")
        if self.liste_staccate:
            parti.append(f"{len(self.liste_staccate)} liste non più condivise (restano locali)")
        for n, testo in (
            (self.schede_nuove, "schede nuove"),
            (self.schede_adottate, "schede già presenti collegate"),
            (self.schede_aggiornate, "schede aggiornate"),
            (self.schede_staccate, "schede non più condivise"),
        ):
            if n:
                parti.append(f"{n} {testo}")
        if self.correzioni_sostituite:
            parti.append(f"{len(self.correzioni_sostituite)} correzioni locali sostituite")
        return ", ".join(parti) or "nessuna modifica"


def _testo(valore, campo):
    massimo = Soggetto._meta.get_field(campo).max_length or 255
    return str(valore or "").strip()[:massimo]


def valida(dati):
    if not isinstance(dati, dict) or dati.get("formato") != FORMATO:
        raise FileNonValido("Non è un file della rubrica condivisa.")
    if dati.get("versione") != VERSIONE:
        raise FileNonValido("Versione del file non gestita: aggiornare il gestionale.")
    fonte = dati.get("fonte") or {}
    try:
        uuid.UUID(str(fonte.get("istanza")))
    except ValueError as e:
        raise FileNonValido("Il file non indica l'installazione di provenienza.") from e
    liste, schede = dati.get("liste"), dati.get("schede")
    if not isinstance(liste, list) or not isinstance(schede, list) or len(schede) > MAX_SCHEDE:
        raise FileNonValido("Contenuto del file non valido.")
    tipi = set(Soggetto.Tipo.values)
    for r in schede:
        if not isinstance(r, dict) or not str(r.get("chiave", "")).strip():
            raise FileNonValido("Scheda senza chiave.")
        if r.get("tipo") not in tipi:
            raise FileNonValido(f"Tipo di scheda non valido: {r.get('tipo')!r}.")
    for r in liste:
        if not isinstance(r, dict) or not str(r.get("nome", "")).strip() or not r.get("chiave"):
            raise FileNonValido("Lista senza nome o senza chiave.")


def _valori(r):
    campi = CAMPI + (CAMPI_ENTE if r["tipo"] == Soggetto.Tipo.ENTE else [])
    valori = {c: _testo(r.get(c), c) for c in campi}
    valori["nazione"] = valori["nazione"] or "IT"
    valori["provincia"] = valori["provincia"].upper()
    if "codice_fiscale" in valori:
        valori["codice_fiscale"] = valori["codice_fiscale"].replace(" ", "").upper()
    return valori


def _cf_libero(valori, s, esito):
    """Il codice fiscale è unico in anagrafica: se è già su un'altra scheda non si riporta."""
    cf = valori.get("codice_fiscale")
    if (
        cf
        and Soggetto.objects.filter(codice_fiscale=cf).exclude(pk=getattr(s, "pk", None)).exists()
    ):
        esito.avvisi.append(
            f"{valori['denominazione']}: codice fiscale {cf} già su un'altra scheda, non riportato"
        )
        return {c: v for c, v in valori.items() if c != "codice_fiscale"}
    return valori


def _attuali(s, campi):
    return {c: getattr(s, c) or "" for c in campi}


def _impronta(valori, categorie):
    testo = json.dumps([valori, sorted(categorie)], sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(testo.encode()).hexdigest()


def _e_questa_installazione(valori):
    org = Organizzazione.corrente()
    nostri = {x.lower() for x in (org.email, org.pec) if x}
    if {valori.get("email", "").lower(), valori.get("pec", "").lower()} & nostri - {""}:
        return True
    cf = valori.get("codice_fiscale")
    return bool(
        cf
        and org.codice_fiscale
        and cf.upper() == org.codice_fiscale.upper()
        and valori.get("denominazione", "").lower() == org.denominazione.lower()
    )


def _candidati(valori, fonte):
    """Schede locali uguali da collegare invece di crearne un doppione: mai soci, archiviate o
    già collegate a un'altra scheda della stessa fonte."""
    q = condivisibili().filter(tipo=valori["tipo"]).exclude(ricevuta_da__fonte=fonte)
    if valori["tipo"] == Soggetto.Tipo.ENTE:
        if (
            valori.get("codice_fiscale")
            and q.filter(codice_fiscale=valori["codice_fiscale"]).exists()
        ):
            return q.filter(codice_fiscale=valori["codice_fiscale"])
        return q.filter(denominazione__iexact=valori["denominazione"])
    return q.filter(
        nome__iexact=valori["nome"],
        cognome__iexact=valori["cognome"],
        qualifica__iexact=valori["qualifica"],
    )


def _applica(s, valori):
    cambiati = [c for c, v in valori.items() if (getattr(s, c) or "") != v]
    for c in cambiati:
        setattr(s, c, valori[c] or (None if c == "codice_fiscale" else ""))
    if cambiati:
        s.save(update_fields=cambiati)
    return cambiati


def _categorie(s, nomi, gestite, cache):
    """Le categorie della fonte sulla scheda: aggiunge quelle indicate, toglie le altre della
    fonte (le categorie solo locali restano)."""
    attuali = {c.nome: c for c in s.categorie.all()}
    via = [c for nome, c in attuali.items() if nome in gestite and nome not in nomi]
    nuove = [cache[n] for n in nomi if n not in attuali]
    if via:
        s.categorie.remove(*via)
    if nuove:
        s.categorie.add(*nuove)
    return bool(via or nuove)


def _categoria(nome, cache):
    if nome not in cache:
        cache[nome], _ = Categoria.objects.get_or_create(nome=nome[:100])
    return cache[nome]


@transaction.atomic
def ricevi(dati, *, utente=None, fonte=None, fonte_nome=None):
    """Applica il pacchetto della fonte. `fonte` (UUID dell'istanza) vale più di quello del
    file quando arriva dal collegamento API. Restituisce l'Esito."""
    from apps.api.chiavi import istanza

    valida(dati)
    fonte = str(fonte or dati["fonte"]["istanza"])
    fonte_nome = (fonte_nome or dati["fonte"].get("denominazione") or "federazione")[:255]
    if fonte == str(istanza().uuid):
        raise FileNonValido("Il file è stato esportato da questa stessa installazione.")
    esito, adesso, cache = Esito(fonte_nome=fonte_nome), timezone.now(), {}
    gestite = {n for r in dati["schede"] for n in r.get("categorie") or []}
    gestite |= {n for r in dati["liste"] for n in r.get("categorie") or []}
    per_chiave = {}
    ricevute = {
        x.chiave: x
        for x in SchedaRicevuta.objects.filter(fonte=fonte).select_related("soggetto__socio")
    }
    for r in dati["schede"]:
        chiave, valori = str(r["chiave"]), _valori(r)
        nomi = [str(n)[:100] for n in r.get("categorie") or []]
        for n in nomi:
            _categoria(n, cache)
        legame = ricevute.pop(chiave, None)
        if legame and hasattr(legame.soggetto, "socio"):
            esito.saltate.append(
                f"{legame.soggetto}: ora è la scheda di un socio, non più aggiornata"
            )
            legame.delete()
            continue
        if legame:
            s = legame.soggetto
            valori = _cf_libero(valori, s, esito)
            nuova_impronta = _impronta(valori, nomi)
            locali = sorted(c.nome for c in s.categorie.all() if c.nome in gestite)
            if _impronta(_attuali(s, valori), locali) != legame.impronta:
                esito.correzioni_sostituite.append(str(s))
            cambiati = _applica(s, valori)
            if _categorie(s, nomi, gestite, cache):
                cambiati.append("categorie")
            if cambiati:
                esito.schede_aggiornate += 1
                registra(
                    Azione.MODIFICA,
                    s,
                    utente=utente,
                    campi=cambiati,
                    descrizione=f"Rubrica condivisa da {fonte_nome}",
                )
            legame.impronta, legame.ricevuta_il, legame.fonte_nome = (
                nuova_impronta,
                adesso,
                fonte_nome,
            )
            legame.save(update_fields=["impronta", "ricevuta_il", "fonte_nome"])
            per_chiave[chiave] = s
            continue
        if _e_questa_installazione(valori):
            esito.saltate.append(
                f"{valori['denominazione'] or valori['cognome']}: è questa installazione"
            )
            continue
        candidati = list(_candidati(valori, fonte)[:2])
        valori = _cf_libero(valori, candidati[0] if len(candidati) == 1 else None, esito)
        nuova_impronta = _impronta(valori, nomi)
        if len(candidati) == 1:
            s = candidati[0]
            cambiati = _applica(s, valori)
            _categorie(s, nomi, gestite, cache)
            esito.schede_adottate += 1
            registra(
                Azione.MODIFICA,
                s,
                utente=utente,
                campi=cambiati,
                descrizione=f"Collegata alla rubrica condivisa da {fonte_nome}",
            )
        else:
            s = Soggetto.objects.create(
                **{c: v or (None if c == "codice_fiscale" else "") for c, v in valori.items()}
            )
            if nomi:
                s.categorie.add(*(cache[n] for n in nomi))
            esito.schede_nuove += 1
            registra(
                Azione.CREAZIONE, s, utente=utente, descrizione=f"Rubrica condivisa da {fonte_nome}"
            )
        SchedaRicevuta.objects.create(
            fonte=fonte,
            fonte_nome=fonte_nome,
            chiave=chiave,
            soggetto=s,
            impronta=nuova_impronta,
            ricevuta_il=adesso,
        )
        per_chiave[chiave] = s
    # schede non più condivise: restano in anagrafica come schede locali
    for legame in ricevute.values():
        esito.schede_staccate += 1
        registra(
            Azione.MODIFICA,
            legame.soggetto,
            utente=utente,
            descrizione=f"Non più condivisa da {fonte_nome}: resta come scheda locale",
        )
        legame.delete()
    _ricevi_liste(dati["liste"], per_chiave, fonte, fonte_nome, esito, utente, adesso, cache)
    if esito.cambiamenti:
        registra(
            Azione.MODIFICA,
            utente=utente,
            descrizione=f"Rubrica condivisa da {fonte_nome}",
            riepilogo=esito.riepilogo(),
        )
    return esito


def _nome_libero(nome, fonte_nome, lista=None):
    altre = Lista.objects.exclude(pk=lista.pk) if lista else Lista.objects.all()
    proposte = [nome, f"{nome} ({fonte_nome})"[:100]]
    proposte += [f"{nome[:80]} ({fonte_nome[:10]}) {n}" for n in range(2, 100)]
    return next(p for p in proposte if not altre.filter(nome=p).exists())


def _senza_perdite(locale, soggetti_dopo, categorie_dopo):
    """Una lista locale con lo stesso nome si prende in carico solo se non perde nessuno: niente
    regole sui soci o sull'organo, nessuna categoria in più e ogni componente di oggi ancora
    presente in quella ricevuta."""
    from .servizi import soggetti_lista

    if locale.soci_attivi or locale.soci_in_regola or locale.organo_id:
        return False
    if set(locale.categorie.values_list("pk", flat=True)) - categorie_dopo:
        return False
    oggi = set(soggetti_lista(locale).values_list("pk", flat=True))
    dopo = soggetti_dopo | set(
        Soggetto.objects.filter(categorie__in=categorie_dopo).values_list("pk", flat=True)
    )
    return oggi <= dopo


def _ricevi_liste(righe, per_chiave, fonte, fonte_nome, esito, utente, adesso, cache):
    gia = {x.chiave_fonte: x for x in Lista.objects.filter(fonte=fonte)}
    for r in righe:
        chiave, nome = str(r["chiave"])[:40], str(r["nome"]).strip()[:100]
        categorie = [_categoria(str(n)[:100], cache) for n in r.get("categorie") or []]
        soggetti = [per_chiave[str(k)] for k in r.get("membri") or [] if str(k) in per_chiave]
        lista = gia.pop(chiave, None)
        if lista is not None and lista.resa_locale:
            continue  # la sezione l'ha resa locale: non si tocca finché non la chiede di nuovo
        stato = "aggiornata"
        if lista is None:
            locale = Lista.objects.filter(nome=nome, fonte="").first()
            if locale and _senza_perdite(
                locale, {x.pk for x in soggetti}, {c.pk for c in categorie}
            ):
                lista, stato = locale, "presa"
            else:
                lista, stato = Lista(nome=_nome_libero(nome, fonte_nome)), "nuova"
        elif lista.nome != nome:
            lista.nome = _nome_libero(nome, fonte_nome, lista)
        lista.descrizione = str(r.get("descrizione") or "")[:255]
        lista.fonte, lista.fonte_nome, lista.chiave_fonte = fonte, fonte_nome, chiave
        lista.ricevuta_il, lista.condivisa = adesso, False
        lista.soci_attivi = lista.soci_in_regola = False
        lista.organo = None
        lista.save()
        lista.sezioni.clear()
        prima = (
            set(lista.categorie.values_list("pk", flat=True)),
            set(lista.soggetti.values_list("pk", flat=True)),
        )
        lista.categorie.set(categorie)
        lista.soggetti.set(soggetti)
        if stato == "presa":
            esito.liste_prese_in_carico.append(lista.nome)
            registra(
                Azione.MODIFICA,
                lista,
                utente=utente,
                descrizione=f"Lista locale presa in carico dalla rubrica condivisa di "
                f"{fonte_nome}: da ora il contenuto lo decide {fonte_nome}",
            )
        elif stato == "nuova":
            esito.liste_nuove.append(lista.nome)
            if lista.nome != nome:
                esito.liste_affiancate.append(lista.nome)
            registra(
                Azione.CREAZIONE,
                lista,
                utente=utente,
                descrizione=f"Lista ricevuta da {fonte_nome}"
                + (
                    f" (accanto alla lista locale «{nome}», lasciata intatta)"
                    if lista.nome != nome
                    else ""
                ),
            )
        elif prima != ({c.pk for c in categorie}, {x.pk for x in soggetti}):
            esito.liste_aggiornate.append(lista.nome)
    for lista in gia.values():
        era_locale = lista.resa_locale
        lista.fonte = lista.fonte_nome = lista.chiave_fonte = ""
        lista.ricevuta_il, lista.resa_locale = None, False
        lista.save(
            update_fields=["fonte", "fonte_nome", "chiave_fonte", "ricevuta_il", "resa_locale"]
        )
        if era_locale:
            continue
        esito.liste_staccate.append(lista.nome)
        registra(
            Azione.MODIFICA,
            lista,
            utente=utente,
            descrizione=f"Non più condivisa da {fonte_nome}: resta come lista locale",
        )


@transaction.atomic
def rendi_locale(lista, utente):
    """La sezione stacca una lista ricevuta: diventa modificabile e la fonte non la aggiorna più
    (le schede restano collegate: i loro dati li decide sempre la fonte)."""
    lista = Lista.objects.select_for_update().get(pk=lista.pk)
    if not lista.ricevuta:
        raise ValidationError("La lista non è ricevuta da un'altra installazione.")
    lista.resa_locale = True
    lista.save(update_fields=["resa_locale"])
    registra(
        Azione.MODIFICA,
        lista,
        utente=utente,
        descrizione=f"Resa locale: {lista.fonte_nome} non la aggiorna più",
    )
    return lista


@transaction.atomic
def ricevi_di_nuovo(lista, utente):
    """Annulla «Rendi locale»: al prossimo aggiornamento il contenuto torna quello della fonte."""
    lista = Lista.objects.select_for_update().get(pk=lista.pk)
    if not lista.resa_locale:
        raise ValidationError("La lista non è stata resa locale.")
    lista.resa_locale = False
    lista.save(update_fields=["resa_locale"])
    registra(
        Azione.MODIFICA,
        lista,
        utente=utente,
        descrizione=f"Di nuovo ricevuta da {lista.fonte_nome}: il contenuto sarà sostituito al "
        "prossimo aggiornamento",
    )
    return lista


def anteprima(dati, utente=None):
    """Cosa cambierebbe, senza salvare nulla."""
    with transaction.atomic():
        esito = ricevi(dati, utente=utente)
        transaction.set_rollback(True)
    return esito


def leggi_file(contenuto):
    try:
        dati = json.loads(contenuto.decode("utf-8-sig"))
    except (UnicodeDecodeError, ValueError) as e:
        raise FileNonValido("Il file non è un JSON della rubrica condivisa.") from e
    valida(dati)
    return dati


def fonti_ricevute():
    """Da chi abbiamo ricevuto liste: [(fonte_nome, ultima ricezione, liste)], comprese quelle
    rese locali (che la fonte non aggiorna più)."""
    elenco = {}
    for lista in Lista.objects.exclude(fonte="").order_by("nome"):
        voce = elenco.setdefault(lista.fonte, [lista.fonte_nome, lista.ricevuta_il, []])
        voce[2].append(lista)
        if lista.ricevuta_il and (voce[1] is None or lista.ricevuta_il > voce[1]):
            voce[1] = lista.ricevuta_il
    return list(elenco.values())
