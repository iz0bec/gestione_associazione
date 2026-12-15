# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Cimeli: nelle installazioni esistenti il modulo parte spento (si accende in
# *              Sistema → Organizzazione → Moduli facoltativi); le categorie storiche
# *              predefinite diventano categorie di cimeli
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

from django.db import migrations

CATEGORIE = ["Bandiere, labari e gagliardetti", "Cimeli e reperti storici", "Medaglie e decorazioni"]


def avvia(apps, schema_editor):
    Organizzazione = apps.get_model("core", "Organizzazione")
    for org in Organizzazione.objects.all():
        spenti = list(org.moduli_spenti or [])
        if "cimeli" not in spenti:
            org.moduli_spenti = [*spenti, "cimeli"]
            org.save(update_fields=["moduli_spenti"])
    CategoriaBene = apps.get_model("patrimonio", "CategoriaBene")
    CategoriaBene.objects.filter(nome__in=CATEGORIE, dpi=False).update(cimeli=True)


class Migration(migrations.Migration):
    dependencies = [
        ("cimeli", "0001_initial"),
        ("core", "0032_moduli_spenti_iniziali"),
        ("patrimonio", "0010_cimeli"),
    ]

    operations = [migrations.RunPython(avvia, migrations.RunPython.noop)]
