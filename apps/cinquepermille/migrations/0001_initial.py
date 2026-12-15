# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Cinque per mille: contributi e spese imputate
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
        ('organi', '0011_deleghe'),
        ('progetti', '0009_relazioni'),
        ('protocollo', '0024_modello_protetto'),
        ('tesoreria', '0008_modello_e_rendiconto'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='Contributo',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('creato_il', models.DateTimeField(auto_now_add=True, verbose_name='creato il')),
                ('modificato_il', models.DateTimeField(auto_now=True, verbose_name='modificato il')),
                ('anno', models.PositiveIntegerField(help_text="L'anno delle dichiarazioni (es. 2024).", unique=True, verbose_name='anno finanziario')),
                ('importo', models.DecimalField(decimal_places=2, max_digits=12, validators=[django.core.validators.MinValueValidator(Decimal('0.01'))])),
                ('scelte', models.PositiveIntegerField(blank=True, null=True, verbose_name='numero di scelte')),
                ('data_percezione', models.DateField(help_text="Data dell'accredito: da qui decorrono i 12 mesi.", verbose_name='data di percezione')),
                ('spese_dal', models.DateField(blank=True, help_text="Data di pubblicazione dell'elenco definitivo dei beneficiari, se si vogliono includere spese precedenti alla percezione.", null=True, verbose_name='spese ammissibili dal')),
                ('accantonamento', models.DecimalField(decimal_places=2, default=Decimal('0'), help_text='Quota non spesa entro 12 mesi e accantonata per un progetto (massimo 36 mesi).', max_digits=12)),
                ('finalita_accantonamento', models.TextField(blank=True, verbose_name="progetto dell'accantonamento")),
                ('delibera_testo', models.CharField(blank=True, help_text='Se la delibera non è nel gestionale.', max_length=200, verbose_name='estremi della delibera')),
                ('relazione', models.JSONField(blank=True, default=dict)),
                ('relazione_generale', models.TextField(blank=True, help_text="Attività dell'ente e come il contributo le ha sostenute.", verbose_name='relazione: introduzione')),
                ('relazione_accantonamento', models.TextField(blank=True, verbose_name="relazione sull'accantonamento")),
                ('redatto_il', models.DateField(blank=True, null=True, verbose_name='rendiconto redatto il')),
                ('trasmesso_il', models.DateField(blank=True, null=True)),
                ('pubblicato_il', models.DateField(blank=True, null=True)),
                ('indirizzo_pubblicazione', models.URLField(blank=True, verbose_name='pagina di pubblicazione')),
                ('comunicato_il', models.DateField(blank=True, null=True, verbose_name='pubblicazione comunicata il')),
                ('pubblico', models.BooleanField(default=False, help_text='Importo, spese per macrovoce e relazione nella pagina /cinque-per-mille/.', verbose_name='nella pagina pubblica')),
                ('creato_da', models.ForeignKey(blank=True, editable=False, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='+', to=settings.AUTH_USER_MODEL, verbose_name='creato da')),
                ('delibera', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='+', to='organi.delibera', verbose_name='delibera di accantonamento')),
                ('modificato_da', models.ForeignKey(blank=True, editable=False, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='+', to=settings.AUTH_USER_MODEL, verbose_name='modificato da')),
                ('movimento', models.OneToOneField(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='cinque_per_mille', to='tesoreria.movimento', verbose_name='incasso in prima nota')),
                ('progetto', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='+', to='progetti.progetto')),
                ('protocollo', models.ForeignKey(blank=True, editable=False, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='+', to='protocollo.protocollo')),
            ],
            options={
                'verbose_name': 'contributo del cinque per mille',
                'verbose_name_plural': 'contributi del cinque per mille',
                'ordering': ['-anno'],
            },
        ),
        migrations.CreateModel(
            name='Imputazione',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('macrovoce', models.CharField(choices=[('1', '1. Risorse umane'), ('2', '2. Spese di funzionamento'), ('3', '3. Acquisto di beni e servizi'), ('4.1', '4.1 Acquisto di beni o servizi strumentali oggetto di donazione'), ('4.2', '4.2 Erogazioni a proprie articolazioni territoriali e a soggetti affiliati'), ('4.3', '4.3 Erogazioni ad enti terzi'), ('4.4', '4.4 Erogazioni a persone fisiche'), ('4.5', '4.5 Altre spese per attività di interesse generale')], max_length=3)),
                ('importo', models.DecimalField(decimal_places=2, max_digits=12, validators=[django.core.validators.MinValueValidator(Decimal('0.01'))], verbose_name='importo imputato')),
                ('descrizione', models.CharField(blank=True, max_length=255)),
                ('da_accantonamento', models.BooleanField(default=False, help_text='Spesa del progetto finanziato con la quota accantonata (Mod. B).', verbose_name="dall'accantonamento")),
                ('contributo', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='spese', to='cinquepermille.contributo')),
                ('movimento', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='imputazioni_5x1000', to='tesoreria.movimento')),
            ],
            options={
                'verbose_name': 'spesa imputata al cinque per mille',
                'verbose_name_plural': 'spese imputate al cinque per mille',
                'ordering': ['macrovoce', 'movimento__data', 'pk'],
            },
        ),
    ]
