# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Stampa dei badge in blocco: fogli A4 pretagliati (10 biglietti 85x54, solo fronte o
# *              fronte/retro con il retro ribaltato per il duplex) o PDF per la tipografia (un
# *              biglietto per pagina, abbondanza 3 mm, fronte e retro alternati)
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

from dataclasses import dataclass, field

from django.utils import timezone

from apps.core.audit import Azione, registra

from .qr import codice

ABBONDANZA = 3.0  # mm per la tipografia


@dataclass
class Foglio:
    nome: str
    larghezza: float = 85.0
    altezza: float = 54.0
    colonne: int = 2
    righe: int = 5
    sinistra: float = 15.0
    alto: float = 13.5
    spazio_x: float = 10.0
    spazio_y: float = 0.0
    pagina: tuple = field(default=(210.0, 297.0))

    @property
    def per_foglio(self):
        return self.colonne * self.righe

    def posizione(self, i, *, retro=False, sposta=(0.0, 0.0)):
        """Angolo in alto a sinistra del biglietto i (mm). Sul retro le colonne si ribaltano:
        stampando in duplex sul lato lungo ogni retro finisce dietro il suo fronte."""
        riga, colonna = divmod(i, self.colonne)
        if retro:
            colonna = self.colonne - 1 - colonna
        x = self.sinistra + colonna * (self.larghezza + self.spazio_x)
        y = self.alto + riga * (self.altezza + self.spazio_y)
        if retro:  # lo spostamento orizzontale del retro va nel verso opposto
            return round(x - sposta[0], 2), round(y + sposta[1], 2)
        return round(x + sposta[0], 2), round(y + sposta[1], 2)


FOGLI = {
    "a4_10": Foglio("A4, 10 biglietti 85 × 54 mm (Avery C32011, Herma 4202 e simili)"),
}
MODI = {
    "fogli_fronte": "Fogli pretagliati, solo fronte (nome e QR sulla stessa faccia)",
    "fogli_fronte_retro": "Fogli pretagliati, fronte e retro (stampa in duplex, lato lungo)",
    "tipografia": "Tipografia: un biglietto per pagina, abbondanza 3 mm, fronte e retro alternati",
}


def tessere(utente, anno, sezione=None):
    """Tessere dell'anno con la carta attribuita, di soci attivi, nelle sezioni dell'utente."""
    from apps.soci import sezioni
    from apps.soci.models import Socio, Tessera

    qs = Tessera.objects.valide().filter(
        anno=anno, carta__isnull=False, socio__stato=Socio.Stato.ATTIVO
    ).select_related("socio__soggetto", "socio__sezione", "carta")  # fmt: skip
    qs = sezioni.filtra(qs, utente, "socio__sezione")
    if sezione:
        qs = qs.filter(socio__sezione=sezione)
    return list(qs.order_by("socio__soggetto__cognome", "socio__soggetto__nome"))


def _carta(t):
    from apps.patrimonio.servizi import qr_svg

    c = codice(t)
    s = t.socio.soggetto
    return {"tessera": t, "soggetto": s, "codice": c, "qr": qr_svg(c, scala=4),
            "foto": s.foto.name if s.foto else ""}  # fmt: skip


def pdf(utente, *, anno, sezione=None, modo="fogli_fronte", foglio="a4_10", sposta=(0.0, 0.0)):
    """I byte del PDF e quanti badge contiene."""
    from apps.core.models import Organizzazione
    from apps.core.pdf import genera_pdf
    from apps.soci.tessera_digitale import veste

    elenco = [_carta(t) for t in tessere(utente, anno, sezione)]
    org = Organizzazione.corrente()
    ctx = {"organizzazione": org, "veste": veste(org), "anno": anno, "oggi": timezone.localdate()}
    if modo == "tipografia":
        ctx.update(carte=elenco, abbondanza=ABBONDANZA,
                   pagina=(85.0 + 2 * ABBONDANZA, 54.0 + 2 * ABBONDANZA))  # fmt: skip
        contenuto = genera_pdf("presenze/pdf/badge_tipografia.html", ctx)
    else:
        f = FOGLI[foglio]
        pagine = []
        for inizio in range(0, len(elenco), f.per_foglio):
            gruppo = elenco[inizio : inizio + f.per_foglio]
            if modo == "fogli_fronte_retro":
                pagine.append(
                    {
                        "faccia": "fronte",
                        "carte": [
                            {**c, "pos": f.posizione(i, sposta=sposta)}
                            for i, c in enumerate(gruppo)
                        ],
                    }
                )
                pagine.append(
                    {
                        "faccia": "retro",
                        "carte": [
                            {**c, "pos": f.posizione(i, retro=True, sposta=sposta)}
                            for i, c in enumerate(gruppo)
                        ],
                    }
                )
            else:
                pagine.append(
                    {
                        "faccia": "unica",
                        "carte": [
                            {**c, "pos": f.posizione(i, sposta=sposta)}
                            for i, c in enumerate(gruppo)
                        ],
                    }
                )
        ctx.update(pagine=pagine, foglio=f)
        contenuto = genera_pdf("presenze/pdf/badge_fogli.html", ctx)
    registra(Azione.ESPORTAZIONE, None, utente=utente, documento="badge delle presenze",
             anno=anno, modo=modo, badge=len(elenco))  # fmt: skip
    return contenuto, len(elenco)
