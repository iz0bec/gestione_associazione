# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Servizio civile: richieste degli operatori dall'area personale
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('serviziocivile', '0002_modulo_spento'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='Richiesta',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('tipo', models.CharField(choices=[('permesso', 'Permesso'), ('malattia', 'Comunicazione di malattia'), ('altro', 'Altra richiesta (recupero, orario, documenti…)')], max_length=10)),
                ('dal', models.DateField()),
                ('al', models.DateField()),
                ('note', models.TextField(blank=True)),
                ('stato', models.CharField(choices=[('attesa', 'In attesa'), ('accolta', 'Accolta'), ('respinta', 'Respinta')], default='attesa', max_length=10)),
                ('risposta', models.CharField(blank=True, max_length=255)),
                ('creata_il', models.DateTimeField(auto_now_add=True)),
                ('decisa_il', models.DateTimeField(blank=True, null=True)),
                ('decisa_da', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='+', to=settings.AUTH_USER_MODEL)),
                ('operatore', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='richieste', to='serviziocivile.operatore')),
            ],
            options={
                'verbose_name': "richiesta dell'operatore volontario",
                'verbose_name_plural': 'richieste degli operatori volontari',
                'ordering': ['-creata_il'],
            },
        ),
    ]
