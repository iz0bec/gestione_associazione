# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Patrimonio: categorie di cimeli e autorizzazione delle uscite dei cimeli tutelati
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('patrimonio', '0009_attrezzature_e_scorte'),
    ]

    operations = [
        migrations.AddField(
            model_name='categoriabene',
            name='cimeli',
            field=models.BooleanField(default=False, help_text='I beni della categoria sono cimeli storici: scheda con datazione, storia, tutela come beni culturali, più foto e catalogo (modulo Cimeli).', verbose_name='cimeli'),
        ),
        migrations.AddField(
            model_name='uscita',
            name='autorizzazione',
            field=models.CharField(blank=True, help_text="Per un cimelio tutelato: estremi dell'autorizzazione della Soprintendenza o motivo per cui non serve.", max_length=255, verbose_name='autorizzazione'),
        ),
    ]
