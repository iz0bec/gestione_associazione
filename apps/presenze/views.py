# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Viste delle presenze: oggi (presenti e timbratura dal banco), elenco con
# *              correzioni e ore di volontariato, badge, postazioni, impostazioni
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

from datetime import date, timedelta

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views import View

from apps.core.views import PermessoMixin
from apps.soci import sezioni

from . import registro, servizi
from .forms import (
    BadgeForm,
    CorrezioneForm,
    ImpostazioniForm,
    PostazioneForm,
    RegistroForm,
    TimbraturaForm,
)
from .models import Badge, Postazione, Presenza, Timbratura

LETTURA = "presenze.view_presenza"
GESTIONE = "presenze.gestisci_presenze"


def _postazioni(utente):
    return sezioni.filtra(Postazione.objects.filter(attiva=True), utente)


def _presenze(utente):
    return sezioni.filtra(
        Presenza.objects.select_related("soggetto", "postazione", "servizio"), utente
    )


class OggiView(PermessoMixin, View):
    permission_required = LETTURA

    def _ctx(self, form):
        u = self.request.user
        inizio = timezone.localtime().replace(hour=0, minute=0, second=0, microsecond=0)
        timbrature = sezioni.filtra(
            Timbratura.objects.filter(momento__gte=inizio).select_related("soggetto", "postazione"),
            u, campo="postazione__sezione",
        )  # fmt: skip
        sconosciuti = (
            Timbratura.objects.filter(esito=Timbratura.Esito.SCONOSCIUTO,
                                      momento__gte=timezone.now() - timedelta(days=30))
            .exclude(codice_letto__in=Badge.objects.values("codice"))
            .values("codice_letto").distinct()[:20]
        )  # fmt: skip
        return {
            "form": form,
            "presenti": sezioni.filtra(servizi.presenti_ora(), u),
            "timbrature": timbrature[:50], "sconosciuti": [x["codice_letto"] for x in sconosciuti],
            "incomplete": _presenze(u).filter(stato=Presenza.Stato.INCOMPLETA).count(),
            "postazioni": _postazioni(u),
        }  # fmt: skip

    def get(self, request):
        form = TimbraturaForm(postazioni=_postazioni(request.user))
        return render(request, "presenze/oggi.html", self._ctx(form))

    def post(self, request):
        if not request.user.has_perm(GESTIONE):
            raise PermissionDenied
        form = TimbraturaForm(request.POST, postazioni=_postazioni(request.user))
        if form.is_valid():
            d = form.cleaned_data
            sezione = d["postazione"].sezione if d["postazione"] else sezioni.sezioni_di(
                request.user).first()  # fmt: skip
            _, _, testo = servizi.timbra(
                d["soggetto"], d["momento"], postazione=d["postazione"], sezione=sezione,
                verso=d["verso"] or None, utente=request.user,
            )  # fmt: skip
            messages.success(request, testo)
            return redirect("presenze:oggi")
        return render(request, "presenze/oggi.html", self._ctx(form))


class ElencoView(PermessoMixin, View):
    permission_required = LETTURA

    def get(self, request):
        g = request.GET
        oggi = date.today()
        try:
            dal = date.fromisoformat(g.get("dal") or str(oggi - timedelta(days=30)))
            al = date.fromisoformat(g.get("al") or str(oggi))
        except ValueError:
            dal, al = oggi - timedelta(days=30), oggi
        qs = _presenze(request.user).filter(entrata__date__range=(dal, al)) | _presenze(
            request.user
        ).filter(entrata__isnull=True, uscita__date__range=(dal, al))
        if g.get("stato"):
            qs = qs.filter(stato=g["stato"])
        if g.get("q"):
            for parola in g["q"].split():
                qs = qs.filter(soggetto__cognome__icontains=parola) | qs.filter(
                    soggetto__nome__icontains=parola
                )
        elenco = list(qs.order_by("-entrata", "-uscita")[:300])
        return render(request, "presenze/elenco.html", {
            "presenze": elenco, "dal": dal, "al": al, "stati": Presenza.Stato.choices,
            "da_registrare": sum(1 for p in elenco if p.stato == "chiusa" and not p.servizio_id),
            "totale": sum((p.durata or 0) for p in elenco if p.stato != "annullata"),
        })  # fmt: skip

    def post(self, request):
        if not request.user.has_perm(GESTIONE):
            raise PermissionDenied
        scelte = _presenze(request.user).filter(pk__in=request.POST.getlist("presenze"))
        n = servizi.registra_ore(scelte, request.user)
        messages.success(request, f"Ore di volontariato registrate per {n} presenze.")
        return redirect(request.get_full_path())


class PresenzaView(PermessoMixin, View):
    permission_required = LETTURA

    def _ctx(self, p, form=None):
        iniziale = {
            "entrata": p.entrata and timezone.localtime(p.entrata),
            "uscita": p.uscita and timezone.localtime(p.uscita),
            "nota": p.nota,
        }
        return {
            "p": p, "form": form or CorrezioneForm(initial=iniziale),
            "da_entrata": registro.provenienza(p, p.timbratura_entrata, p.entrata),
            "da_uscita": registro.provenienza(p, p.timbratura_uscita, p.uscita),
        }  # fmt: skip

    def get(self, request, pk):
        p = get_object_or_404(_presenze(request.user), pk=pk)
        return render(request, "presenze/presenza.html", self._ctx(p))

    def post(self, request, pk):
        if not request.user.has_perm(GESTIONE):
            raise PermissionDenied
        p = get_object_or_404(_presenze(request.user), pk=pk)
        if request.POST.get("azione") == "annulla":
            try:
                servizi.annulla(p, request.user, request.POST.get("motivo", ""))
                messages.success(request, "Presenza annullata.")
            except servizi.OperazioneNonValida as e:
                messages.error(request, str(e))
            return redirect(p)
        form = CorrezioneForm(request.POST)
        if form.is_valid():
            try:
                servizi.correggi(p, request.user, **form.cleaned_data)
                messages.success(request, "Presenza corretta.")
                return redirect(p)
            except servizi.OperazioneNonValida as e:
                form.add_error(None, str(e))
        return render(request, "presenze/presenza.html", self._ctx(p, form))


class StampaBadgeView(PermessoMixin, View):
    """Badge di tutti i soci attivi con la tessera dell'anno: fogli pretagliati o tipografia."""

    permission_required = GESTIONE

    def get(self, request):
        from decimal import Decimal

        from . import stampa_badge
        from .forms import StampaBadgeForm

        mie = sezioni.sezioni_di(request.user)
        if "anno" not in request.GET:
            return render(request, "presenze/stampa_badge.html",
                          {"form": StampaBadgeForm(sezioni=mie)})  # fmt: skip
        form = StampaBadgeForm(request.GET, sezioni=mie)
        if not form.is_valid():
            return render(request, "presenze/stampa_badge.html", {"form": form})
        d = form.cleaned_data
        contenuto, quanti = stampa_badge.pdf(
            request.user, anno=d["anno"], sezione=d["sezione"], modo=d["modo"],
            sposta=(float(d["sposta_x"] or Decimal(0)), float(d["sposta_y"] or Decimal(0))),
        )  # fmt: skip
        if not quanti:
            messages.warning(request, f"Nessun socio attivo con la tessera {d['anno']} attribuita.")
            return render(request, "presenze/stampa_badge.html", {"form": form})
        r = HttpResponse(contenuto, content_type="application/pdf")
        r["Content-Disposition"] = f'inline; filename="badge_presenze_{d["anno"]}_{d["modo"]}.pdf"'
        return r


class BadgeView(PermessoMixin, View):
    permission_required = LETTURA

    def _ctx(self, form):
        return {"form": form, "badge": Badge.objects.select_related("soggetto")}

    def get(self, request):
        form = BadgeForm(initial={"codice": request.GET.get("codice", "")})
        return render(request, "presenze/badge.html", self._ctx(form))

    def post(self, request):
        if not request.user.has_perm(GESTIONE):
            raise PermissionDenied
        if request.POST.get("disattiva"):
            b = get_object_or_404(Badge, pk=request.POST["disattiva"])
            b.attivo = not b.attivo
            b.modificato_da = request.user
            b.save(update_fields=["attivo", "modificato_da", "modificato_il"])
            messages.success(
                request, f"Badge {b.codice} {'riattivato' if b.attivo else 'disattivato'}."
            )
            return redirect("presenze:badge")
        form = BadgeForm(request.POST)
        if form.is_valid():
            try:
                d = form.cleaned_data
                b = servizi.assegna_badge(
                    d["codice"], d["soggetto"], request.user, d["descrizione"]
                )
                messages.success(
                    request, f"Badge {b.codice} assegnato a {b.soggetto.nome_completo}."
                )
                return redirect("presenze:badge")
            except servizi.OperazioneNonValida as e:
                form.add_error("codice", str(e))
        return render(request, "presenze/badge.html", self._ctx(form))


class PostazioniView(PermessoMixin, View):
    permission_required = LETTURA

    def _form(self, dati=None, pk=None):
        istanza = get_object_or_404(sezioni.filtra(Postazione.objects.all(), self.request.user),
                                    pk=pk) if pk else None  # fmt: skip
        utente = self.request.user
        return PostazioneForm(dati, instance=istanza, sezioni=sezioni.sezioni_di(utente),
                              tutte=sezioni.id_sezioni(utente) is None)  # fmt: skip

    def _ctx(self, form):
        elenco = Postazione.objects.select_related("cliente_api", "sezione")
        return {"form": form, "postazioni": sezioni.filtra(elenco, self.request.user)}

    def get(self, request, pk=None):
        return render(request, "presenze/postazioni.html", self._ctx(self._form(pk=pk)))

    def post(self, request, pk=None):
        if not request.user.has_perm(GESTIONE):
            raise PermissionDenied
        form = self._form(request.POST, pk)
        if form.is_valid():
            p = form.save(commit=False)
            p.modificato_da = request.user
            if not pk:
                p.creato_da = request.user
            p.save()
            messages.success(request, f"Postazione «{p}» salvata.")
            return redirect("presenze:postazioni")
        return render(request, "presenze/postazioni.html", self._ctx(form))


class ImpostazioniView(PermessoMixin, View):
    permission_required = "presenze.change_impostazioni"

    def get(self, request):
        form = ImpostazioniForm(instance=servizi.impostazioni())
        return render(request, "presenze/impostazioni.html", {"form": form})

    def post(self, request):
        form = ImpostazioniForm(request.POST, instance=servizi.impostazioni())
        if form.is_valid():
            form.save()
            messages.success(request, "Impostazioni delle presenze salvate.")
            return redirect("presenze:oggi")
        return render(request, "presenze/impostazioni.html", {"form": form})


class RegistroView(PermessoMixin, View):
    """Registro delle presenze del periodo: anteprima, PDF (cronologico, per persona, griglia del
    mese) e CSV, con da dove è arrivata ogni entrata e uscita."""

    permission_required = LETTURA

    def get(self, request):
        oggi = date.today()
        predefiniti = {"dal": oggi.replace(day=1).isoformat(), "al": oggi.isoformat(),
                       "formato": "cronologico"}  # fmt: skip
        dati = request.GET if "dal" in request.GET else predefiniti
        postazioni = sezioni.filtra(Postazione.objects.all(), request.user)
        form = RegistroForm(dati, sezioni=sezioni.sezioni_di(request.user), postazioni=postazioni)
        ctx = {"form": form, "query": request.GET.urlencode(), "righe": None}
        if form.is_valid():
            ctx.update(self._dati(form.cleaned_data))
            uscita = request.GET.get("uscita")
            if uscita == "pdf":
                return self._pdf(ctx, form.cleaned_data)
            if uscita == "csv":
                return self._csv(ctx, form.cleaned_data)
        return render(request, "presenze/registro.html", ctx)

    def _dati(self, d):
        filtri = {k: d.get(k) for k in ("sezione", "postazione", "soggetto", "servizio")}
        qs = registro.filtra(_presenze(self.request.user), dal=d["dal"], al=d["al"], **filtri)
        elenco = registro.righe(qs)
        ctx = {"righe": elenco, "totale": registro.totale(elenco), "d": d,
               "incomplete": sum(1 for r in elenco if r["incompleta"]),
               "persone": len({r["persona"] for r in elenco})}  # fmt: skip
        if d["formato"] == "persona":
            ctx["gruppi"] = registro.per_persona(elenco)
        if d["formato"] == "griglia":
            ctx["griglia"] = registro.griglia(elenco, d["dal"].year, d["dal"].month)
        return ctx

    def _pdf(self, ctx, d):
        from apps.core.audit import Azione, registra
        from apps.core.models import Organizzazione
        from apps.core.pdf import risposta_pdf

        registra(Azione.ESPORTAZIONE, utente=self.request.user,
                 descrizione=f"Registro delle presenze {d['dal']} - {d['al']} (PDF)",
                 righe=len(ctx["righe"]))  # fmt: skip
        ctx.update(organizzazione=Organizzazione.corrente(), oggi=date.today())
        nome = f"registro_presenze_{d['dal']:%Y%m%d}_{d['al']:%Y%m%d}.pdf"
        return risposta_pdf("presenze/pdf/registro.html", ctx, nome)

    def _csv(self, ctx, d):
        import io

        from django.http import HttpResponse

        from apps.core.audit import Azione, registra

        registra(Azione.ESPORTAZIONE, utente=self.request.user,
                 descrizione=f"Registro delle presenze {d['dal']} - {d['al']} (CSV)",
                 righe=len(ctx["righe"]))  # fmt: skip
        testo = io.StringIO()
        registro.scrivi_csv(ctx["righe"], testo)
        r = HttpResponse("\ufeff" + testo.getvalue(), content_type="text/csv; charset=utf-8")
        r["Content-Disposition"] = (
            f'attachment; filename="registro_presenze_{d["dal"]:%Y%m%d}_{d["al"]:%Y%m%d}.csv"'
        )
        r["Content-Security-Policy"] = "default-src 'none'; sandbox"
        return r
