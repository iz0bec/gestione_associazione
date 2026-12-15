# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Pratica RUNTS: pratica, documenti del fascicolo, variazioni
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

import apps.runts.models
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        ('protocollo', '0024_modello_protetto'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='Pratica',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('creato_il', models.DateTimeField(auto_now_add=True, verbose_name='creato il')),
                ('modificato_il', models.DateTimeField(auto_now=True, verbose_name='modificato il')),
                ('sezione', models.CharField(choices=[('odv', 'Organizzazioni di volontariato (ODV)'), ('aps', 'Associazioni di promozione sociale (APS)'), ('ets', 'Altri enti del Terzo settore')], default='aps', max_length=3, verbose_name='sezione del RUNTS')),
                ('personalita_giuridica', models.BooleanField(default=False, help_text='Serve un patrimonio minimo di 15.000 € (art. 22 CTS), con il notaio.', verbose_name='chiede la personalità giuridica')),
                ('lavoratori', models.PositiveIntegerField(default=0, help_text='Dipendenti e collaboratori retribuiti, anche occasionali, oggi.', verbose_name='lavoratori')),
                ('patrimonio', models.DecimalField(blank=True, decimal_places=2, max_digits=12, null=True, verbose_name='patrimonio disponibile')),
                ('statuto', models.JSONField(blank=True, default=dict, editable=False)),
                ('stato', models.CharField(choices=[('preparazione', 'In preparazione'), ('presentata', 'Domanda presentata'), ('iscritta', 'Iscritta')], default='preparazione', max_length=12)),
                ('presentata_il', models.DateField(blank=True, null=True, verbose_name='domanda presentata il')),
                ('iscritta_il', models.DateField(blank=True, null=True, verbose_name='iscritta il')),
                ('note', models.TextField(blank=True)),
                ('creato_da', models.ForeignKey(blank=True, editable=False, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='+', to=settings.AUTH_USER_MODEL, verbose_name='creato da')),
                ('modificato_da', models.ForeignKey(blank=True, editable=False, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='+', to=settings.AUTH_USER_MODEL, verbose_name='modificato da')),
                ('protocollo', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='+', to='protocollo.protocollo', verbose_name='protocollo della domanda')),
            ],
            options={
                'verbose_name': 'pratica RUNTS',
                'verbose_name_plural': 'pratica RUNTS',
            },
        ),
        migrations.CreateModel(
            name='Documento',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('tipo', models.CharField(choices=[('statuto', 'Statuto'), ('atto', 'Atto costitutivo'), ('verbale', 'Verbale (approvazione dello statuto, nomina delle cariche)'), ('rendiconto', 'Rendiconto o bilancio approvato'), ('relazione', 'Relazione sulle attività'), ('altro', 'Altro')], max_length=10)),
                ('descrizione', models.CharField(blank=True, max_length=200)),
                ('file', models.FileField(max_length=255, upload_to=apps.runts.models.percorso_documento)),
                ('nome_originale', models.CharField(editable=False, max_length=255)),
                ('caricato_il', models.DateTimeField(auto_now_add=True)),
                ('caricato_da', models.ForeignKey(editable=False, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='+', to=settings.AUTH_USER_MODEL)),
                ('pratica', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='documenti', to='runts.pratica')),
            ],
            options={
                'verbose_name': 'documento della pratica RUNTS',
                'verbose_name_plural': 'documenti della pratica RUNTS',
                'ordering': ['tipo', '-caricato_il'],
            },
        ),
        migrations.CreateModel(
            name='Variazione',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('avvenuta_il', models.DateField(verbose_name='avvenuta il')),
                ('descrizione', models.CharField(max_length=255)),
                ('comunicata_il', models.DateField(blank=True, null=True, verbose_name='comunicata il')),
                ('pratica', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='variazioni', to='runts.pratica')),
                ('registrata_da', models.ForeignKey(editable=False, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='+', to=settings.AUTH_USER_MODEL)),
            ],
            options={
                'verbose_name': 'variazione da comunicare al RUNTS',
                'verbose_name_plural': 'variazioni da comunicare al RUNTS',
                'ordering': ['-avvenuta_il', '-pk'],
            },
        ),
    ]
