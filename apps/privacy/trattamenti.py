# ******************************************************
# * Progetto:    Gestione Associazione
# * Autore:      Bartolomeo Santoro aka IZ0BEC
# * Email:       info@iz0bec.info
# * Descrizione: Registro delle attività di trattamento (art. 30 GDPR) composto dalla
# *              configurazione reale: titolare e rappresentante, trattamenti dei moduli in uso,
# *              destinatari (servizi di posta, Telegram, SMS, assicurazione), conservazione,
# *              misure di sicurezza. Ciò che il programma non sa resta «[da indicare]».
# * Licenza:     CC0 1.0 Universal (pubblico dominio)
# * SPDX-License-Identifier: CC0-1.0
# ******************************************************

from datetime import date

from django.conf import settings

DA_INDICARE = "[da indicare]"


def _destinatari_posta():
    from apps.core.models import CanaleTelegram, ServizioInvio, ServizioMessaggi

    servizi = [f"server di posta «{s.nome}» ({s.server})" for s in ServizioInvio.objects.all()]
    extra = []
    if CanaleTelegram.corrente().pronto:
        extra.append(
            "Telegram (fornitore con sede fuori dall'Unione europea: messaggi di avviso, "
            "solo a chi ha collegato il proprio account)"
        )
    for m in ServizioMessaggi.objects.filter(attivo=True):
        extra.append(f"fornitore di {m.get_tipo_display()} «{m.nome}»")
    return servizi, extra


def contesto():
    from apps.core.models import Organizzazione
    from apps.organi import firme

    org = Organizzazione.corrente()
    rl = firme.rappresentante_legale_al()
    rappresentante = (
        f"{rl.soggetto.nome_completo} ({rl.qualifica})"
        if rl and getattr(rl, "qualifica", "")
        else rl.soggetto.nome_completo
        if rl
        else "il presidente in carica"
    )
    posta, extra = _destinatari_posta()
    anni = org.conservazione_anni
    conservazione_soci = (
        f"fino a {anni} anni dalla cessazione del rapporto, poi anonimizzazione"
        + (" automatica" if org.anonimizzazione_automatica else " su decisione")
        if anni
        else DA_INDICARE
    )
    from apps.volontariato.models import Impostazioni as ImpVol

    polizza = ImpVol.corrente().polizza_soci or DA_INDICARE
    misure = _misure()
    trattamenti = [
        {
            "nome": "Libro soci e tesseramento",
            "finalita": "Ammissione, tenuta del libro soci, tesseramento annuale, quote e "
            "ricevute.",
            "base": "Rapporto associativo (art. 6.1.b GDPR); obblighi di legge sul libro soci (art."
            " 15 D.Lgs. 117/2017).",
            "interessati": "Soci, aspiranti soci.",
            "dati": "Anagrafici, codice fiscale, recapiti, residenza, dati della tessera e delle "
            "quote; foto (facoltativa, per la tessera digitale); dati particolari solo se forniti "
            "con consenso.",
            "destinatari": "Sede nazionale e strutture dell'associazione (registro nazionale, "
            "collegamenti"
            " fra installazioni); banche per i pagamenti.",
            "conservazione": conservazione_soci,
        },
        {
            "nome": "Organi sociali e assemblee",
            "finalita": "Convocazioni, presenze e deleghe, verbali, delibere, elezioni e cariche.",
            "base": "Obblighi di legge e statutari (libri sociali, art. 15 D.Lgs. 117/2017).",
            "interessati": "Soci, componenti degli organi.",
            "dati": "Anagrafici, presenze, voti palesi, cariche.",
            "destinatari": "Soci aventi diritto (verbali), autorità che li richiedono.",
            "conservazione": "Senza limite: i libri sociali si conservano.",
        },
        {
            "nome": "Comunicazioni",
            "finalita": "Comunicazioni istituzionali ai soci; comunicazioni per altre "
            "finalità solo con"
            " consenso (auguri, immagini, terzi).",
            "base": "Rapporto associativo per le istituzionali; consenso (art. 6.1.a) per le "
            "altre.",
            "interessati": "Soci e contatti.",
            "dati": "Nome, recapiti, consensi prestati.",
            "destinatari": "; ".join(posta + extra) or DA_INDICARE,
            "conservazione": "Registro degli invii come prova della comunicazione: "
            + (f"{anni} anni" if anni else DA_INDICARE)
            + ".",
        },
        {
            "nome": "Protocollo e corrispondenza",
            "finalita": "Registrazione e conservazione della corrispondenza in arrivo e in "
            "partenza.",
            "base": "Legittimo interesse e obblighi di conservazione documentale.",
            "interessati": "Mittenti e destinatari.",
            "dati": "Nome, indirizzi, contenuto dei documenti.",
            "destinatari": "Nessuno, salvo i destinatari della corrispondenza.",
            "conservazione": "Secondo il manuale di gestione documentale.",
        },
        {
            "nome": "Contabilità (tesoreria)",
            "finalita": "Prima nota, incassi, pagamenti, rendiconto.",
            "base": "Obblighi di legge (artt. 13 e 87 D.Lgs. 117/2017, art. 2220 c.c.).",
            "interessati": "Soci, fornitori, donatori.",
            "dati": "Nome, importi, causali, estremi di pagamento.",
            "destinatari": "Revisori, organo di controllo, consulente, amministrazione "
            "finanziaria.",
            "conservazione": "10 anni dalla chiusura dell'esercizio.",
        },
        {
            "nome": "Volontariato e presenze",
            "finalita": "Registro dei volontari, assicurazione, servizi e turni, entrate e "
            "uscite, ore,"
            " attestati.",
            "base": "Obblighi di legge (artt. 17 e 18 D.Lgs. 117/2017) e legittimo interesse "
            "(organizzazione dei servizi).",
            "interessati": "Volontari, soci e non soci.",
            "dati": "Anagrafici, ore e presenze (anche segnate dal telefono del socio), codice del "
            "badge, copertura assicurativa.",
            "destinatari": f"Compagnia assicurativa ({polizza}).",
            "conservazione": "Registro dei volontari senza limite; presenze e ore "
            + (f"{anni} anni" if anni else DA_INDICARE)
            + ".",
        },
        {
            "nome": "Area personale e modulo di iscrizione",
            "finalita": "Domanda di iscrizione dal sito; consultazione dei propri dati, "
            "quote, consensi"
            " e iscrizioni ai servizi.",
            "base": "Misure precontrattuali e rapporto associativo; consenso per le finalità "
            "facoltative.",
            "interessati": "Aspiranti soci, soci.",
            "dati": "Anagrafici, recapiti, consensi.",
            "destinatari": "Nessuno.",
            "conservazione": "Domande respinte: " + DA_INDICARE + ".",
        },
        {
            "nome": "Utenti del gestionale",
            "finalita": "Accesso al programma, sicurezza, registro delle attività, chat interna.",
            "base": "Legittimo interesse (sicurezza dei dati e del sistema).",
            "interessati": "Utenti del gestionale (componenti degli organi, segreteria).",
            "dati": "Nome, credenziali (cifrate), secondo fattore, registro delle operazioni, "
            "messaggi della chat.",
            "destinatari": "Nessuno.",
            "conservazione": "Registro attività: " + DA_INDICARE + ".",
        },
    ]
    return {
        "org": org,
        "rappresentante": rappresentante,
        "trattamenti": trattamenti,
        "misure": misure,
        "oggi": date.today(),
        "da_indicare": DA_INDICARE,
        "organizzazione": org,
    }


def _misure():
    from apps.accounts.models import PoliticaRuolo

    mfa = list(
        PoliticaRuolo.objects.filter(mfa_obbligatoria=True).values_list("ruolo__name", flat=True)
    )
    m = [
        "Accesso solo con credenziali personali; ruoli e permessi per funzione; blocco "
        "dei tentativi ripetuti.",
        ("Secondo fattore di autenticazione obbligatorio per: " + ", ".join(mfa) + ".")
        if mfa
        else "Secondo fattore di autenticazione disponibile (non obbligatorio per nessun ruolo).",
        "Registro delle attività non modificabile (accessi, modifiche, esportazioni).",
        "Segreti (password delle caselle, chiavi dei servizi) cifrati nel database.",
        "Allegati mai pubblici: si scaricano solo dopo il controllo dei permessi.",
        "Connessioni cifrate (HTTPS)"
        + (" con HSTS." if getattr(settings, "SECURE_HSTS_SECONDS", 0) else "."),
        (
            "Backup automatico ogni notte"
            + (" cifrato" if getattr(settings, "CHIAVE_BACKUP", "") else "")
            + ", con prova di ripristino settimanale."
        )
        if getattr(settings, "BACKUP_AUTOMATICO", False)
        else "Backup: " + DA_INDICARE + ".",
    ]
    return m
