# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Presenze: riunisce entrata e uscita arrivate in ritardo e rimaste separate
# *              (entrata incompleta + uscita senza entrata della stessa persona entro la
# *              durata massima, senza altre presenze in mezzo). Rieseguibile.
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************
from datetime import timedelta

from django.db import migrations


def ripara(apps, schema_editor):
    Presenza = apps.get_model("presenze", "Presenza")
    Impostazioni = apps.get_model("presenze", "Impostazioni")
    imp = Impostazioni.objects.filter(pk=1).first()
    massimo = timedelta(hours=imp.durata_massima if imp else 12)
    for e in Presenza.objects.filter(stato="incompleta", uscita__isnull=True,
                                     entrata__isnull=False).order_by("entrata"):  # fmt: skip
        u = (
            Presenza.objects.filter(soggetto_id=e.soggetto_id, stato="incompleta",
                                    entrata__isnull=True, uscita__gt=e.entrata,
                                    uscita__lte=e.entrata + massimo)
            .order_by("uscita").first()
        )  # fmt: skip
        if u is None:
            continue
        in_mezzo = Presenza.objects.filter(soggetto_id=e.soggetto_id).exclude(pk__in=[e.pk, u.pk]).filter(
            entrata__gt=e.entrata, entrata__lt=u.uscita
        ).exists()
        if in_mezzo:
            continue
        e.uscita, e.timbratura_uscita_id, e.stato = u.uscita, u.timbratura_uscita_id, "chiusa"
        e.save(update_fields=["uscita", "timbratura_uscita", "stato"])
        u.delete()


class Migration(migrations.Migration):
    dependencies = [("presenze", "0003_provenienza_timbrature")]

    operations = [migrations.RunPython(ripara, migrations.RunPython.noop)]
