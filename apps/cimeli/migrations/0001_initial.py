# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Cimeli: scheda del cimelio e foto
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

import apps.cimeli.models
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        ('patrimonio', '0010_cimeli'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='FotoCimelio',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('file', models.ImageField(max_length=255, upload_to=apps.cimeli.models.percorso_foto)),
                ('didascalia', models.CharField(blank=True, help_text="Es. retro, particolare dell'iscrizione.", max_length=200)),
                ('ordine', models.PositiveSmallIntegerField(default=0)),
                ('pubblica', models.BooleanField(default=False, help_text='Si vede nella scheda pubblica e nel catalogo.', verbose_name='pubblica')),
                ('token', models.CharField(default=apps.cimeli.models.nuovo_token, editable=False, max_length=32, unique=True)),
                ('caricata_il', models.DateTimeField(auto_now_add=True)),
                ('bene', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='foto_cimelio', to='patrimonio.bene')),
            ],
            options={
                'verbose_name': 'foto del cimelio',
                'verbose_name_plural': 'foto dei cimeli',
                'ordering': ['ordine', 'pk'],
            },
        ),
        migrations.CreateModel(
            name='SchedaCimelio',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('datazione', models.CharField(blank=True, help_text='Come si conosce: «1915-1918», «circa 1940», «1943».', max_length=100)),
                ('anno', models.PositiveSmallIntegerField(blank=True, help_text="L'anno più recente possibile: serve a calcolare i 70 anni della tutela.", null=True, verbose_name='anno di esecuzione')),
                ('autore', models.CharField(blank=True, max_length=200, verbose_name='autore o manifattura')),
                ('autore_vivente', models.BooleanField(default=False, help_text='Le opere di autore vivente non sono soggette alla verifica dei 70 anni.', verbose_name='autore vivente')),
                ('appartenuto_a', models.CharField(blank=True, help_text='Persona, reparto o ente.', max_length=200, verbose_name='appartenuto a')),
                ('storia', models.TextField(blank=True, help_text="Come è arrivato all'associazione, chi lo ha donato, vicende e fonti.", verbose_name='provenienza e storia')),
                ('iscrizioni', models.TextField(blank=True, verbose_name='iscrizioni, segni e marchi')),
                ('materiali', models.CharField(blank=True, max_length=200, verbose_name='materiali e tecnica')),
                ('dimensioni', models.CharField(blank=True, help_text='Es. 120 × 90 cm.', max_length=100)),
                ('stato_conservazione', models.TextField(blank=True, help_text='Danni, lacune, restauri e interventi.', verbose_name='stato di conservazione')),
                ('tutela', models.CharField(choices=[('non_richiesta', 'Verifica non ancora richiesta'), ('in_corso', 'Verifica in corso presso la Soprintendenza'), ('dichiarato', 'Interesse culturale dichiarato'), ('escluso', 'Interesse culturale escluso (bene libero)')], default='non_richiesta', max_length=15, verbose_name="verifica dell'interesse culturale")),
                ('tutela_estremi', models.CharField(blank=True, help_text='Protocollo della richiesta o del provvedimento della Soprintendenza.', max_length=200, verbose_name='estremi della verifica')),
                ('tutela_data', models.DateField(blank=True, null=True, verbose_name='data del provvedimento')),
                ('arma', models.CharField(blank=True, choices=[('', "Non è un'arma"), ('antica', 'Arma antica o storica'), ('disattivata', 'Arma disattivata (certificato del Banco di prova)'), ('altro', "Altra arma o parte d'arma (da chiarire)")], default='', max_length=12, verbose_name='arma')),
                ('arma_estremi', models.CharField(blank=True, help_text='Denuncia di detenzione o certificato di disattivazione del Banco di prova.', max_length=200, verbose_name='estremi della denuncia o del certificato')),
                ('arma_custodia', models.CharField(blank=True, help_text='Dove e come è custodita: riservato, mai nella scheda pubblica né nel catalogo.', max_length=200, verbose_name='custodia')),
                ('catalogo', models.BooleanField(default=False, help_text='Compare nel catalogo dei cimeli (serve anche la scheda pubblica del bene).', verbose_name='nel catalogo pubblico')),
                ('modificata_il', models.DateTimeField(auto_now=True)),
                ('bene', models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, related_name='cimelio', to='patrimonio.bene')),
                ('modificata_da', models.ForeignKey(blank=True, editable=False, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='+', to=settings.AUTH_USER_MODEL)),
            ],
            options={
                'verbose_name': 'scheda del cimelio',
                'verbose_name_plural': 'schede dei cimeli',
            },
        ),
    ]
