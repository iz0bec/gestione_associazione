# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Servizio civile: progetti, operatori volontari, giornate
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

import django.core.validators
import django.db.models.deletion
from decimal import Decimal
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        ('anagrafica', '0011_foto_impronta'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='Progetto',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('creato_il', models.DateTimeField(auto_now_add=True, verbose_name='creato il')),
                ('modificato_il', models.DateTimeField(auto_now=True, verbose_name='modificato il')),
                ('titolo', models.CharField(max_length=200)),
                ('codice', models.CharField(blank=True, max_length=50, verbose_name='codice del progetto')),
                ('ente_titolare', models.CharField(max_length=200)),
                ('settore', models.CharField(blank=True, help_text='Es. D – Patrimonio storico, artistico e culturale.', max_length=200)),
                ('sede', models.CharField(max_length=200, verbose_name='sede di attuazione')),
                ('dal', models.DateField(verbose_name='avvio')),
                ('al', models.DateField(verbose_name='fine')),
                ('orario', models.CharField(choices=[('settimanale', '25 ore settimanali'), ('monte_ore', 'Monte ore (20–36 ore a settimana)')], default='settimanale', max_length=12)),
                ('ore_settimanali', models.DecimalField(decimal_places=1, default=Decimal('25'), max_digits=4, validators=[django.core.validators.MinValueValidator(Decimal('20')), django.core.validators.MaxValueValidator(Decimal('36'))])),
                ('monte_ore', models.PositiveIntegerField(blank=True, help_text='Es. 1145 ore in 12 mesi, 765 in 8.', null=True)),
                ('giorni_settimana', models.PositiveSmallIntegerField(default=5, validators=[django.core.validators.MinValueValidator(5), django.core.validators.MaxValueValidator(6)], verbose_name='giorni di servizio a settimana')),
                ('giorni_permesso', models.PositiveSmallIntegerField(default=20, help_text='20 in 12 mesi, in proporzione per i più brevi.', verbose_name='giorni di permesso')),
                ('giorni_malattia', models.PositiveSmallIntegerField(default=15, help_text='Come da disposizioni sui rapporti enti-operatori volontari in vigore: verificare sul testo e sul progetto.', verbose_name='giorni di malattia')),
                ('olp_nome', models.CharField(max_length=200, verbose_name='OLP')),
                ('creato_da', models.ForeignKey(blank=True, editable=False, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='+', to=settings.AUTH_USER_MODEL, verbose_name='creato da')),
                ('modificato_da', models.ForeignKey(blank=True, editable=False, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='+', to=settings.AUTH_USER_MODEL, verbose_name='modificato da')),
                ('olp', models.ForeignKey(blank=True, help_text="L'operatore locale di progetto: vede e compila solo i suoi volontari.", null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='progetti_scu', to=settings.AUTH_USER_MODEL, verbose_name='OLP (utente)')),
            ],
            options={
                'verbose_name': 'progetto di servizio civile',
                'verbose_name_plural': 'progetti di servizio civile',
                'ordering': ['-dal', 'titolo'],
                'permissions': [('gestisci_scu', 'Può gestire tutto il servizio civile (anche i dati riservati)')],
            },
        ),
        migrations.CreateModel(
            name='Operatore',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('creato_il', models.DateTimeField(auto_now_add=True, verbose_name='creato il')),
                ('modificato_il', models.DateTimeField(auto_now=True, verbose_name='modificato il')),
                ('dal', models.DateField(verbose_name='in servizio dal')),
                ('al', models.DateField(verbose_name='fino al')),
                ('stato', models.CharField(choices=[('servizio', 'In servizio'), ('concluso', 'Concluso'), ('interrotto', 'Interrotto')], default='servizio', max_length=10)),
                ('interrotto_il', models.DateField(blank=True, null=True)),
                ('motivo_interruzione', models.CharField(blank=True, max_length=255)),
                ('minori_opportunita', models.BooleanField(default=False, help_text='Dato riservato: lo vede solo chi gestisce il servizio civile.', verbose_name='giovane con minori opportunità')),
                ('note_riservate', models.TextField(blank=True)),
                ('creato_da', models.ForeignKey(blank=True, editable=False, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='+', to=settings.AUTH_USER_MODEL, verbose_name='creato da')),
                ('modificato_da', models.ForeignKey(blank=True, editable=False, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='+', to=settings.AUTH_USER_MODEL, verbose_name='modificato da')),
                ('soggetto', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='servizio_civile', to='anagrafica.soggetto', verbose_name='operatore volontario')),
                ('progetto', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='operatori', to='serviziocivile.progetto')),
            ],
            options={
                'verbose_name': 'operatore volontario',
                'verbose_name_plural': 'operatori volontari',
                'ordering': ['soggetto__cognome', 'soggetto__nome'],
            },
        ),
        migrations.CreateModel(
            name='Giornata',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('data', models.DateField()),
                ('tipo', models.CharField(choices=[('servizio', 'Servizio'), ('permesso', 'Permesso'), ('malattia', 'Malattia'), ('festivo', 'Festivo o chiusura della sede'), ('assenza', 'Assenza non giustificata')], default='servizio', max_length=10)),
                ('ore', models.DecimalField(decimal_places=2, default=Decimal('0'), max_digits=4, validators=[django.core.validators.MinValueValidator(Decimal('0')), django.core.validators.MaxValueValidator(Decimal('12'))])),
                ('attivita', models.CharField(blank=True, max_length=255, verbose_name='attività svolte')),
                ('dal_terminale', models.BooleanField(default=False, editable=False)),
                ('registrata_da', models.ForeignKey(blank=True, editable=False, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='+', to=settings.AUTH_USER_MODEL)),
                ('operatore', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='giornate', to='serviziocivile.operatore')),
            ],
            options={
                'verbose_name': 'giornata del servizio civile',
                'verbose_name_plural': 'giornate del servizio civile',
                'ordering': ['data'],
                'constraints': [models.UniqueConstraint(fields=('operatore', 'data'), name='giornata_unica')],
            },
        ),
        migrations.AddConstraint(
            model_name='operatore',
            constraint=models.UniqueConstraint(fields=('progetto', 'soggetto'), name='operatore_unico'),
        ),
    ]
