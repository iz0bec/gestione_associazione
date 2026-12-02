# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: QR del badge predefinito del socio (anno e numero della tessera) per le
# *              presenze: PDF e JPG da tenere sullo smartphone e far leggere alla webcam o
# *              all'app delle postazioni
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

import io
from pathlib import Path

from django.conf import settings

from apps.core.audit import Azione, registra

from .servizi import normalizza

FONT = Path(settings.BASE_DIR) / "static/vendor/fonts/EBGaramond-VF.ttf"


def codice(tessera):
    """Il codice del badge predefinito: anno e numero della tessera fisica («2026-001234»)."""
    return f"{tessera.anno}-{normalizza(tessera.carta.codice)}"


def nome_file(tessera, estensione):
    return f"badge_presenze_{tessera.anno}_{tessera.socio.numero}.{estensione}"


def pdf(tessera, utente):
    from apps.core.models import Organizzazione
    from apps.core.pdf import genera_pdf
    from apps.patrimonio.servizi import qr_svg
    from apps.soci.tessera_digitale import veste

    c = codice(tessera)
    org = Organizzazione.corrente()
    contenuto = genera_pdf("presenze/pdf/badge_qr.html", {
        "tessera": tessera, "codice": c, "qr": qr_svg(c, scala=8),
        "organizzazione": org, "veste": veste(org),
        "foto": tessera.socio.soggetto.foto.name if tessera.socio.soggetto.foto else "",
    })  # fmt: skip
    registra(Azione.ESPORTAZIONE, tessera, utente=utente, documento="QR delle presenze (PDF)")
    return contenuto


def jpg(tessera, utente):
    """Immagine verticale per lo smartphone: ente, QR grande, nome e codice."""
    import segno
    from PIL import Image, ImageDraw, ImageFont

    from apps.core.models import Organizzazione

    c = codice(tessera)
    org = Organizzazione.corrente()
    s = tessera.socio.soggetto
    foto = None
    if s.foto:
        try:
            with s.foto.open("rb") as f:
                foto = Image.open(io.BytesIO(f.read())).convert("RGB")
        except (OSError, ValueError):
            foto = None
    sotto = 260 if foto else 0  # spazio per la foto fra il QR e il nome
    larghezza, altezza = 900, 1300 + sotto
    tela = Image.new("RGB", (larghezza, altezza), "white")
    buf = io.BytesIO()
    segno.make_qr(c, error="m").save(buf, kind="png", scale=20, border=4)
    qr = Image.open(io.BytesIO(buf.getvalue())).convert("RGB")
    qr = qr.resize((760, 760), Image.NEAREST)
    tela.paste(qr, ((larghezza - 760) // 2, 240))
    disegno = ImageDraw.Draw(tela)

    def scritta(testo, y, corpo, colore="black"):
        try:
            font = ImageFont.truetype(str(FONT), corpo)
        except OSError:
            font = ImageFont.load_default()
        while disegno.textlength(testo, font=font) > larghezza - 80 and corpo > 20:
            corpo -= 2
            font = ImageFont.truetype(str(FONT), corpo) if FONT.exists() else font
        x = (larghezza - disegno.textlength(testo, font=font)) / 2
        disegno.text((x, y), testo, fill=colore, font=font)

    from apps.soci.tessera_digitale import veste as veste_org

    v = veste_org(org)
    disegno.rectangle((0, 0, larghezza, 200), fill=v["testata"])
    for i, colore in enumerate(v["fascia"]):
        passo = larghezza / len(v["fascia"])
        disegno.rectangle((round(i * passo), 0, round((i + 1) * passo), 14), fill=colore)
    scritta(v["nome"] or "", 40, 46, v["testo_testata"])
    if v["sottotitolo"]:
        scritta(v["sottotitolo"], 100, 30, v["testo_testata"])
    scritta("Presenze", 150, 32, v["testo_testata"])
    if foto:
        from PIL import ImageOps

        ritratto = ImageOps.fit(foto, (180, 236))
        x = (larghezza - 180) // 2
        disegno.rectangle((x - 3, 1017, x + 183, 1256), fill=v["accento"])
        tela.paste(ritratto, (x, 1020))
    scritta(f"{s.nome} {s.cognome}".strip(), 1020 + sotto, 58)
    scritta(f"Badge {c}", 1100 + sotto, 48, "#333333")
    scritta("Da mostrare alla postazione delle presenze", 1175 + sotto, 30, "#666666")
    if not org.tessere_proprie:
        scritta("Fa fede la tessera ufficiale rilasciata dalla sede centrale", 1225 + sotto, 26,
                "#666666")  # fmt: skip
    uscita = io.BytesIO()
    tela.save(uscita, "JPEG", quality=92)
    registra(Azione.ESPORTAZIONE, tessera, utente=utente, documento="QR delle presenze (JPG)")
    return uscita.getvalue()
