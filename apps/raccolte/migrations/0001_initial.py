# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Raccolte fondi: raccolta e righe del rendiconto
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
        ('eventi', '0005_eventi_condivisi'),
        ('progetti', '0009_relazioni'),
        ('protocollo', '0024_modello_protetto'),
        ('tesoreria', '0008_modello_e_rendiconto'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='Raccolta',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('creato_il', models.DateTimeField(auto_now_add=True, verbose_name='creato il')),
                ('modificato_il', models.DateTimeField(auto_now=True, verbose_name='modificato il')),
                ('nome', models.CharField(help_text='Es. «Offerta dei fiori del 4 Novembre 2026».', max_length=200, verbose_name='denominazione')),
                ('tipo', models.CharField(choices=[('occasionale', 'Occasionale (celebrazione, ricorrenza, campagna)'), ('abituale', 'Abituale (continuativa)')], default='occasionale', max_length=12)),
                ('occasione', models.CharField(help_text="Es. Giornata dell'Unità nazionale e delle Forze armate.", max_length=255, verbose_name='celebrazione, ricorrenza o campagna')),
                ('dal', models.DateField()),
                ('al', models.DateField()),
                ('luogo', models.CharField(blank=True, max_length=200)),
                ('modalita', models.TextField(blank=True, help_text='Es. banchetto in piazza con offerta di coccarde di modico valore.', verbose_name='modalità di svolgimento')),
                ('finalita', models.TextField(help_text='A cosa servono i fondi: comunicata a chi dona prima della raccolta.', verbose_name='finalità')),
                ('attivita', models.TextField(blank=True, help_text="Dove si impiega il netto, con la nomenclatura dell'art. 5 CTS.", verbose_name='attività di interesse generale')),
                ('responsabile', models.CharField(blank=True, max_length=200)),
                ('costi', models.TextField(blank=True, help_text='Per la relazione: numero e tipo dei beni acquistati, noleggi di stand, suolo pubblico, stampa, rimborsi ai volontari…', verbose_name='dettaglio dei costi')),
                ('dettaglio_entrate', models.TextField(blank=True, help_text='Es. numero e prezzo dei beni di modico valore offerti, offerte da persone fisiche o da enti e società.', verbose_name='dettaglio delle entrate')),
                ('motivazione_disavanzo', models.TextField(blank=True, help_text='Solo se le uscite superano le entrate: perché.', verbose_name='motivazione del disavanzo')),
                ('chiusa', models.BooleanField(default=False, editable=False)),
                ('creato_da', models.ForeignKey(blank=True, editable=False, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='+', to=settings.AUTH_USER_MODEL, verbose_name='creato da')),
                ('evento', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='raccolte', to='eventi.evento')),
                ('modificato_da', models.ForeignKey(blank=True, editable=False, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='+', to=settings.AUTH_USER_MODEL, verbose_name='modificato da')),
                ('progetto', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='raccolte', to='progetti.progetto')),
                ('protocollo', models.ForeignKey(blank=True, editable=False, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='+', to='protocollo.protocollo')),
            ],
            options={
                'verbose_name': 'raccolta fondi',
                'verbose_name_plural': 'raccolte fondi',
                'ordering': ['-dal', 'nome'],
                'permissions': [('chiudi_raccolta', 'Può chiudere e riaprire il rendiconto delle raccolte')],
            },
        ),
        migrations.CreateModel(
            name='Riga',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('voce', models.CharField(choices=[('liberalita', 'Liberalità monetarie'), ('non_monetarie', 'Valore di mercato liberalità non monetarie'), ('altri_proventi', 'Altri proventi'), ('beni', 'Oneri per acquisto beni'), ('servizi', 'Oneri per acquisto servizi'), ('noleggi', 'Oneri per noleggi, affitti o utilizzo attrezzature'), ('promozione', 'Oneri promozionali per la raccolta'), ('lavoro', 'Oneri per lavoro dipendente o autonomo'), ('rimborsi', 'Oneri per rimborsi a volontari'), ('altri_oneri', 'Altri oneri')], max_length=15)),
                ('data', models.DateField(blank=True, null=True)),
                ('descrizione', models.CharField(blank=True, help_text='Per i beni in natura: tipologia e quantità.', max_length=255)),
                ('importo', models.DecimalField(blank=True, decimal_places=2, help_text="Solo per i beni in natura (per i movimenti vale l'importo di prima nota).", max_digits=12, null=True, validators=[django.core.validators.MinValueValidator(Decimal('0.01'))])),
                ('criterio', models.CharField(blank=True, choices=[('normale', 'Valore normale (art. 9 TUIR)'), ('perizia', 'Perizia giurata di stima'), ('residuo', 'Residuo valore fiscale (bene strumentale)'), ('altro', 'Altro criterio (D.M. 28/11/2019)')], max_length=10, verbose_name='criterio di valutazione')),
                ('donatore', models.CharField(blank=True, max_length=200)),
                ('movimento', models.OneToOneField(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='riga_raccolta', to='tesoreria.movimento')),
                ('raccolta', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='righe', to='raccolte.raccolta')),
            ],
            options={
                'verbose_name': 'riga del rendiconto della raccolta',
                'verbose_name_plural': 'righe del rendiconto della raccolta',
                'ordering': ['voce', 'data', 'pk'],
                'constraints': [models.CheckConstraint(condition=models.Q(models.Q(('importo__isnull', True), ('movimento__isnull', False)), models.Q(('importo__isnull', False), ('movimento__isnull', True), ('voce', 'non_monetarie')), _connector='OR'), name='riga_raccolta_coerente')],
            },
        ),
    ]
