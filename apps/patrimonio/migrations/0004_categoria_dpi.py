# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Patrimonio: categoria iniziale dei dispositivi di protezione individuale
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

from django.db import migrations

NOME = "Dispositivi di protezione individuale (DPI)"


def crea(apps, schema_editor):
    CategoriaBene = apps.get_model("patrimonio", "CategoriaBene")
    if not CategoriaBene.objects.filter(dpi=True).exists():
        CategoriaBene.objects.update_or_create(nome=NOME, defaults={"dpi": True, "ordine": 9})


class Migration(migrations.Migration):
    dependencies = [("patrimonio", "0003_dpi")]
    operations = [migrations.RunPython(crea, migrations.RunPython.noop)]
