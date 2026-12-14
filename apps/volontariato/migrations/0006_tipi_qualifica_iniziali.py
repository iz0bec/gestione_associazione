# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Volontariato: tipi di qualifica di partenza (validità indicative, da verificare
# *              sulle regole della propria Regione; si modificano dalle impostazioni)
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

from django.db import migrations

TIPI = [
    ("BLSD/DAE", "Rianimazione di base e uso del defibrillatore (autorizzazione nominativa); "
     "retraining periodico secondo la Regione", 24),
    ("Primo soccorso", "Corso di primo soccorso con aggiornamento periodico", 36),
    ("Antincendio (rischio basso)", "Addetto antincendio, livello 1; aggiornamento quinquennale",
     60),
    ("Sicurezza D.Lgs. 81/2008 (volontari)", "Formazione su salute e sicurezza per l'attività di "
     "volontariato", 60),
    ("HACCP", "Igiene degli alimenti, per chi prepara o somministra cibi; durata secondo la "
     "Regione", 36),
    ("Patente di servizio", "Abilitazione alla guida dei mezzi dell'associazione", None),
]


def crea(apps, schema_editor):
    TipoQualifica = apps.get_model("volontariato", "TipoQualifica")
    for ordine, (nome, descrizione, mesi) in enumerate(TIPI, start=1):
        TipoQualifica.objects.get_or_create(
            nome=nome,
            defaults={"descrizione": descrizione, "validita_mesi": mesi, "ordine": ordine * 10},
        )


class Migration(migrations.Migration):
    dependencies = [("volontariato", "0005_qualifiche")]

    operations = [migrations.RunPython(crea, migrations.RunPython.noop)]
