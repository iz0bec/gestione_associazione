# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Libri sociali (art. 15 D.Lgs. 117/2017): libro delle adunanze e deliberazioni di un
# *              organo per un anno, composto dai PDF dei verbali chiusi così come sono conservati,
# *              con copertina, indice e numerazione continua delle pagine del libro.
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

import io

from pypdf import PdfReader, PdfWriter

from apps.core.pdf import genera_pdf

from .models import Verbale


def _verbali(organo, anno):
    return (
        Verbale.objects.filter(riunione__organo=organo, riunione__prima_convocazione__year=anno)
        .select_related("riunione")
        .order_by("numero", "riunione__prima_convocazione")
    )


def titolo(organo):
    if organo.tipo == organo.Tipo.ASSEMBLEA:
        return "Libro delle adunanze e delle deliberazioni dell'assemblea"
    if organo.tipo == organo.Tipo.CONTROLLO:
        return "Libro delle adunanze e delle deliberazioni dell'organo di controllo"
    return f"Libro delle adunanze e delle deliberazioni - {organo}"


def componi(organo, anno):
    """(PDF del libro, voci dell'indice). Si includono solo i verbali chiusi (immutabili)."""
    from apps.core.models import Organizzazione

    voci, pdf = [], []
    for v in _verbali(organo, anno):
        voce = {
            "v": v,
            "data": v.inizio or v.riunione.prima_convocazione,
            "incluso": False,
            "nota": "",
        }
        if not v.chiuso:
            voce["nota"] = "verbale non ancora chiuso: non incluso"
        else:
            try:
                with v.file.open("rb") as f:
                    lettore = PdfReader(io.BytesIO(f.read()))
                voce.update(incluso=True, pagine=len(lettore.pages))
                pdf.append(lettore)
            except (FileNotFoundError, ValueError, OSError):
                voce["nota"] = "file del verbale non trovato: non incluso"
        voci.append(voce)
    contesto = {
        "organo": organo,
        "anno": anno,
        "titolo": titolo(organo),
        "voci": voci,
        "organizzazione": Organizzazione.corrente(),
    }
    # copertina e indice: due passate per conoscere quante pagine occupano
    pagine_indice = 1
    for _ in range(3):
        inizio = pagine_indice + 1
        for voce in voci:
            if voce["incluso"]:
                voce["da"] = inizio
                inizio += voce["pagine"]
        indice = PdfReader(
            io.BytesIO(
                genera_pdf("organi/pdf/libro_indice.html", {**contesto, "totale": inizio - 1})
            )
        )
        if len(indice.pages) == pagine_indice:
            break
        pagine_indice = len(indice.pages)
    totale = inizio - 1
    numeri = PdfReader(
        io.BytesIO(
            genera_pdf(
                "organi/pdf/libro_numeri.html",
                {"pagine": range(totale), "totale": totale, "titolo": f"{titolo(organo)} {anno}"},
            )
        )
    )
    scrittore = PdfWriter()
    n = 0
    for lettore in [indice, *pdf]:
        for pagina in lettore.pages:
            scrittore.add_page(pagina).merge_page(numeri.pages[n])
            n += 1
    uscita = io.BytesIO()
    scrittore.write(uscita)
    return uscita.getvalue(), voci
