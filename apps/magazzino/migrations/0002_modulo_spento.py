# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Scorte: nelle installazioni esistenti il modulo parte spento (si accende in
# *              Sistema → Organizzazione → Moduli facoltativi)
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

from django.db import migrations


def spegni(apps, schema_editor):
    Organizzazione = apps.get_model("core", "Organizzazione")
    for org in Organizzazione.objects.all():
        spenti = list(org.moduli_spenti or [])
        if "magazzino" not in spenti:
            org.moduli_spenti = [*spenti, "magazzino"]
            org.save(update_fields=["moduli_spenti"])


class Migration(migrations.Migration):
    dependencies = [
        ("magazzino", "0001_initial"),
        ("core", "0032_moduli_spenti_iniziali"),
    ]

    operations = [migrations.RunPython(spegni, migrations.RunPython.noop)]
