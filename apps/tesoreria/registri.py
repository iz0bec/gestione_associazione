# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Registri della tesoreria: prima nota (libro giornale) con saldo progressivo, per
# *              esercizio e conto.
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

from datetime import datetime, time, timedelta
from decimal import Decimal

from django import forms
from django.utils import timezone

from apps.core.registri import Colonna, Registro, registra


def _inizio(d):
    return timezone.make_aware(datetime.combine(d, time.min))


def _fine(d):
    return timezone.make_aware(datetime.combine(d + timedelta(days=1), time.min))


def _utente(u):
    return (u.get_full_name() or u.get_username()) if u else ""


def _filtri(utente):
    from .models import Conto, Esercizio

    return {
        "esercizio": forms.ModelChoiceField(
            queryset=Esercizio.objects.order_by("-anno"),
            initial=lambda: Esercizio.objects.order_by("-anno").first(),
        ),
        "conto": forms.ModelChoiceField(
            queryset=Conto.objects.all(),
            required=False,
            empty_label="Tutti i conti (saldo complessivo)",
        ),
    }


def prima_nota(f, utente):
    from .models import Movimento, SaldoConto

    es, conto = f["esercizio"], f.get("conto")
    qs = es.movimenti.select_related("conto", "conto_destinazione", "voce", "controparte").order_by(
        "data", "numero"
    )
    if conto:
        from django.db.models import Q

        qs = qs.filter(Q(conto=conto) | Q(conto_destinazione=conto))
        saldo = SaldoConto.objects.filter(esercizio=es, conto=conto).values_list(
            "iniziale", flat=True
        ).first() or Decimal(0)
    else:
        saldo = sum((s.iniziale for s in SaldoConto.objects.filter(esercizio=es)), Decimal(0))
    iniziale = saldo
    righe, entrate, uscite = [], Decimal(0), Decimal(0)
    for m in qs:
        e = u = None
        if not m.annullato:
            if m.tipo == Movimento.Tipo.ENTRATA:
                e = m.importo
            elif m.tipo == Movimento.Tipo.USCITA:
                u = m.importo
            elif conto:  # giroconto visto dal conto scelto
                if m.conto_id == conto.pk:
                    u = m.importo
                else:
                    e = m.importo
            saldo += (e or 0) - (u or 0)
            entrate += e or 0
            uscite += u or 0
        conti = str(m.conto) + (f" → {m.conto_destinazione}" if m.conto_destinazione_id else "")
        righe.append(
            {
                "numero": m.numero,
                "data": m.data,
                "descrizione": m.descrizione,
                "controparte": str(m.controparte.nome_completo)
                if m.controparte_id
                else m.controparte_testo,
                "voce": str(m.voce) if m.voce_id else "",
                "conto": conti,
                "documento": m.documento,
                "entrata": e,
                "uscita": u,
                "saldo": None if m.annullato else saldo,
                "nota": f"ANNULLATO: {m.motivo_annullamento}" if m.annullato else "",
                "_evidenza": m.annullato,
            }
        )
    return Registro(
        titolo=f"Prima nota {es.anno}" + (f" - {conto}" if conto else ""),
        sottotitolo=f"Saldo iniziale {iniziale:.2f} €; esercizio {es.get_stato_display().lower()}"
        + (f", chiuso il {es.chiuso_il:%d/%m/%Y}" if es.chiuso_il else ""),
        colonne=[
            Colonna("N.", "numero", "n"),
            Colonna("Data", "data"),
            Colonna("Descrizione", "descrizione", sotto="nota"),
            Colonna("Controparte", "controparte"),
            Colonna("Voce", "voce"),
            Colonna("Conto", "conto", sotto="documento"),
            Colonna("Entrate", "entrata", "n"),
            Colonna("Uscite", "uscita", "n"),
            Colonna("Saldo", "saldo", "n"),
        ],
        righe=righe,
        totali={"entrata": entrate, "uscita": uscite, "saldo": saldo},
        evidenza="movimenti annullati (non contano nei totali).",
        firme=("tesoriere", "presidente_controllo?"),
    )


registra(
    codice="tesoreria.prima_nota",
    titolo="Prima nota (libro giornale)",
    modulo="Tesoreria",
    descrizione="Movimenti dell'esercizio in ordine di registrazione con saldo progressivo, "
    "per un conto o per tutti; annullati evidenziati.",
    permesso="tesoreria.view_movimento",
    costruisci=prima_nota,
    periodo=False,
    filtri=_filtri,
)
