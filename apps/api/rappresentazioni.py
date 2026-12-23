# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Risorse dell'API come JSON del contratto (schemi Evento e Sezione) e
# *              visibilità per controparte: alle integrazioni solo gli eventi con modulo pubblico.
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

from datetime import UTC

from apps.eventi.models import Evento
from apps.soci.models import Sezione

from .models import ClienteApi


def data_ora(valore):
    return valore.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ") if valore else None


def evento(e: Evento) -> dict:
    return {
        "uuid": str(e.uuid),
        "versione": e.versione,
        "modificato_il": data_ora(e.modificato_il),
        "titolo": e.titolo,
        "tipo": e.tipo,
        "inizio": data_ora(e.inizio),
        "fine": data_ora(e.fine),
        "luogo": e.luogo,
        "descrizione": e.descrizione,
        "quota": e.quota,
        "posti": e.posti,
        "posti_liberi": e.posti_liberi,
        "accompagnatori_max": e.accompagnatori,
        "adesioni_aperte": e.adesioni_aperte,
        "chiusura_adesioni": data_ora(e.chiusura_adesioni),
        "pubblico": e.pubblico,
        "sito": e.pubblico and e.sito,
        "condiviso": e.condiviso,
        "annullato": e.annullato,
        # locandina e documenti pubblici: il file si legge da /eventi/materiali/{id}
        "materiali": [
            {
                "id": m.token,
                "tipo": m.tipo,
                "titolo": m.titolo,
                "nome_file": m.nome_file,
                "dimensione": m.dimensione,
            }
            for m in e.materiali.all()
        ],  # fmt: skip
    }


def sezione(s: Sezione) -> dict:
    return {
        "uuid": str(s.uuid),
        "versione": s.versione,
        "modificato_il": data_ora(s.modificato_il),
        "codice": s.codice,
        "nome": s.nome,
        "comune": s.comune,
        "provincia": s.provincia,
        "email": s.email,
        "attiva": s.attiva,
    }


def eventi_visibili(cliente: ClienteApi):
    eventi = Evento.objects.prefetch_related("materiali")
    if cliente.tipo == ClienteApi.Tipo.INTEGRAZIONE:
        return eventi.filter(pubblico=True)
    return eventi  # le installazioni collegate mostrano solo quelli con «condiviso»


def sezioni_visibili(cliente: ClienteApi):
    return Sezione.objects.all()


# flusso → (ambito, risorse visibili alla controparte)
FLUSSI = {
    "eventi": ("eventi:lettura", eventi_visibili),
    "sezioni": ("sezioni:lettura", sezioni_visibili),
}


def adesione(a) -> dict:
    return {
        "uuid": str(a.uuid),
        "versione": a.versione,
        "modificato_il": data_ora(a.modificata_il),
        "evento": str(a.evento.uuid),
        "cognome": a.cognome,
        "nome": a.nome,
        "email": a.email,
        "telefono": a.telefono,
        "accompagnatori": a.accompagnatori,
        "note": a.note,
        "riferimento_esterno": a.riferimento_esterno,
        "annullata": a.annullata,
        "origine": a.origine,
    }


def documento(request, d) -> dict:
    from django.urls import reverse

    return {
        "id": d.pk,
        "titolo": d.titolo,
        "descrizione": d.descrizione,
        "nome_file": d.nome_file,
        "dimensione": d.dimensione,
        "modificato_il": data_ora(d.modificato_il),
        "file": reverse("api_v1:documento_file", args=[d.pk]),
        "pagina_pubblica": request.build_absolute_uri(d.get_absolute_url()),
    }


def catalogo_cimeli() -> list:
    """Cimeli del catalogo pubblico con i soli dati della scheda pubblica. Le foto hanno un
    identificativo: «c-<token>» per quelle del cimelio (nell'ordine scelto, la prima è la
    copertina), «b-<token>» per la foto del bene, in fondo."""
    from apps.cimeli import servizi as cimeli

    elenco = []
    for b in cimeli.catalogo():
        c = b.cimelio
        # nell'ordine scelto nel gestionale (la prima è la copertina), poi la foto del bene
        foto = [{"id": f"c-{f.token}", "didascalia": f.didascalia}
                for f in cimeli.foto_pubbliche(b).order_by("ordine", "pk")]  # fmt: skip
        if b.foto and b.foto_pubblica:
            foto.append({"id": f"b-{b.token}", "didascalia": ""})
        elenco.append({
            "id": b.token, "numero": b.numero, "nome": b.nome, "categoria": b.categoria.nome,
            "datazione": c.datazione or (str(c.anno) if c.anno else ""), "autore": c.autore,
            "appartenuto_a": c.appartenuto_a, "materiali": c.materiali,
            "dimensioni": c.dimensioni, "descrizione": b.descrizione_pubblica, "foto": foto,
        })  # fmt: skip
    return elenco


def file_foto_cimelio(identificativo: str):
    """File della foto pubblicata, o None (stesse regole delle pagine pubbliche)."""
    from apps.cimeli import servizi as cimeli
    from apps.cimeli.models import FotoCimelio

    tipo, _, token = identificativo.partition("-")
    if not token or len(token) > 64:
        return None
    pubblici = cimeli.catalogo()
    if tipo == "b":
        b = pubblici.filter(token=token, foto_pubblica=True).exclude(foto="").first()
        return b.foto if b else None
    if tipo == "c":
        f = FotoCimelio.objects.filter(token=token, pubblica=True,
                                       bene__in=pubblici.values("pk")).first()  # fmt: skip
        return f.file if f else None
    return None


def organigramma() -> list:
    """Cariche in corso degli organi attivi (assemblee escluse): ruolo e nome, nient'altro."""
    from apps.organi.models import Organo
    from apps.organi.servizi import organigramma as livelli

    risultato = []
    organi = (
        Organo.objects.filter(attivo=True)
        .exclude(tipo=Organo.Tipo.ASSEMBLEA)
        .select_related("sezione")
        .order_by("sezione__ordine", "ordine", "nome")
    )
    for organo in organi:
        componenti = [
            {"ruolo": c.ruolo, "ruolo_descrizione": c.get_ruolo_display(),
             "nome": c.soggetto.nome_completo, "dal": c.dal.isoformat() if c.dal else None}
            for riga in livelli(organo) for c in riga
        ]  # fmt: skip
        if componenti:
            risultato.append({
                "organo": organo.nome, "tipo": organo.tipo,
                "sezione": organo.sezione.codice if organo.sezione_id else None,
                "componenti": componenti,
            })  # fmt: skip
    return risultato


def ente() -> dict:
    """Dati di contatto istituzionali dell'organizzazione (mai dati di persone)."""
    from apps.core.models import Organizzazione

    org = Organizzazione.corrente()
    campi = ("denominazione", "codice_fiscale", "partita_iva", "indirizzo", "cap", "comune",
             "provincia", "telefono", "email", "pec", "sito_web")  # fmt: skip
    return {c: getattr(org, c) or "" for c in campi}
