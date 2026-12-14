/* ******************************************************
 * Progetto:    Gestione Associazione
 * Autore:      Bartolomeo Santoro aka IZ0BEC
 * Email:       info@iz0bec.info
 * Descrizione: Comportamenti dell'interfaccia (nessuno script inline: CSP rigorosa)
 * Licenza:     CC0 1.0 Universal (pubblico dominio)
 * SPDX-License-Identifier: CC0-1.0
 * ****************************************************** */
(function () {
  "use strict";

  // Cambio tema chiaro/scuro
  document.addEventListener("click", function (ev) {
    var pulsante = ev.target.closest("[data-cambia-tema]");
    if (!pulsante) return;
    var attuale = document.documentElement.getAttribute("data-bs-theme") === "dark" ? "dark" : "light";
    var nuovo = attuale === "dark" ? "light" : "dark";
    document.documentElement.setAttribute("data-bs-theme", nuovo);
    try { localStorage.setItem("tema", nuovo); } catch (e) { /* ignorato */ }
  });

  // Menu laterale nascosto o visibile (schermi larghi), ricordato nel browser
  document.addEventListener("click", function (ev) {
    var pulsante = ev.target.closest("[data-cambia-menu]");
    if (!pulsante) return;
    var nascosto = document.documentElement.classList.toggle("menu-nascosto");
    pulsante.setAttribute("aria-pressed", nascosto ? "true" : "false");
    try { localStorage.setItem("menu", nascosto ? "nascosto" : "visibile"); } catch (e) { /* ignorato */ }
  });

  // Gruppi del menu laterale che si chiudono e si riaprono (data-menu-gruppo), ricordati nel
  // browser; aperti di norma, chiusi se c'è data-menu-chiuso (es. Sistema); il gruppo della
  // pagina aperta resta sempre aperto
  function statoGruppi() {
    var stato = {};
    try {
      stato = JSON.parse(localStorage.getItem("menu-gruppi")) || {};
      (JSON.parse(localStorage.getItem("menu-gruppi-chiusi")) || []).forEach(function (n) {
        if (!(n in stato)) stato[n] = false;
      });
    } catch (e) { /* ignorato */ }
    return stato;
  }
  function mostraGruppo(pulsante, aperto) {
    var nome = pulsante.getAttribute("data-menu-gruppo");
    pulsante.setAttribute("aria-expanded", aperto ? "true" : "false");
    document.querySelectorAll('[data-gruppo-voce="' + nome + '"]').forEach(function (voce) {
      voce.hidden = !aperto;
    });
  }
  (function () {
    var stato = statoGruppi();
    document.querySelectorAll("[data-menu-gruppo]").forEach(function (pulsante) {
      var nome = pulsante.getAttribute("data-menu-gruppo");
      var attivo = document.querySelector('[data-gruppo-voce="' + nome + '"].active');
      var predefinito = !pulsante.hasAttribute("data-menu-chiuso");
      mostraGruppo(pulsante, attivo || (nome in stato ? stato[nome] : predefinito));
    });
  })();
  document.addEventListener("click", function (ev) {
    var pulsante = ev.target.closest("[data-menu-gruppo]");
    if (!pulsante) return;
    var aperto = pulsante.getAttribute("aria-expanded") !== "true";
    mostraGruppo(pulsante, aperto);
    var stato = statoGruppi();
    stato[pulsante.getAttribute("data-menu-gruppo")] = aperto;
    try {
      localStorage.setItem("menu-gruppi", JSON.stringify(stato));
      localStorage.removeItem("menu-gruppi-chiusi");
    } catch (e) { /* ignorato */ }
  });

  // Contatore dei caratteri per i testi con un massimo (data-massimo, data-contatore="#id")
  function contaCaratteri(area) {
    var uscita = document.querySelector(area.getAttribute("data-contatore"));
    if (!uscita) return;
    var massimo = parseInt(area.getAttribute("data-massimo"), 10);
    var n = area.value.length;
    uscita.textContent = n + " / " + massimo + " caratteri";
    uscita.classList.toggle("text-danger", n > massimo);
  }
  document.addEventListener("input", function (ev) {
    if (ev.target.matches && ev.target.matches("textarea[data-massimo]")) contaCaratteri(ev.target);
  });
  document.querySelectorAll("textarea[data-massimo]").forEach(contaCaratteri);

  // Kanban delle idee: trascinare una scheda in un'altra colonna cambia lo stato (stesse
  // regole del menu «Sposta»: per accantonare serve il motivo; «approvata» solo dalla scheda)
  (function () {
    var tavola = document.querySelector("[data-kanban='1']");
    if (!tavola) return;
    var trascinata = null;
    function ammessi(scheda) { return (scheda.getAttribute("data-ammessi") || "").split(" ").filter(Boolean); }
    tavola.addEventListener("dragstart", function (ev) {
      var scheda = ev.target.closest(".kanban-scheda[draggable='true']");
      if (!scheda) return;
      trascinata = scheda;
      scheda.classList.add("trascinata");
      ev.dataTransfer.effectAllowed = "move";
      ev.dataTransfer.setData("text/plain", scheda.getAttribute("data-idea"));
      var permessi = ammessi(scheda);
      tavola.querySelectorAll("[data-colonna]").forEach(function (col) {
        var stato = col.getAttribute("data-colonna");
        if (stato !== scheda.getAttribute("data-stato") && permessi.indexOf(stato) === -1) col.classList.add("vietata");
      });
    });
    tavola.addEventListener("dragend", function () {
      if (trascinata) trascinata.classList.remove("trascinata");
      trascinata = null;
      tavola.querySelectorAll(".bersaglio, .vietata").forEach(function (c) { c.classList.remove("bersaglio", "vietata"); });
    });
    tavola.addEventListener("dragover", function (ev) {
      var col = ev.target.closest("[data-colonna]");
      if (!col || !trascinata || ammessi(trascinata).indexOf(col.getAttribute("data-colonna")) === -1) return;
      ev.preventDefault();
      tavola.querySelectorAll(".bersaglio").forEach(function (c) { if (c !== col) c.classList.remove("bersaglio"); });
      col.classList.add("bersaglio");
    });
    tavola.addEventListener("drop", function (ev) {
      var col = ev.target.closest("[data-colonna]");
      var scheda = trascinata;
      if (!col || !scheda) return;
      ev.preventDefault();
      var stato = col.getAttribute("data-colonna");
      if (ammessi(scheda).indexOf(stato) === -1) return;
      var motivo = "";
      if (stato === "accantonata") {
        motivo = window.prompt("Perché si accantona l'idea?") || "";
        if (!motivo.trim()) return;
      }
      var dati = new FormData();
      dati.append("stato", stato);
      dati.append("motivo", motivo);
      fetch(scheda.getAttribute("data-sposta"), {
        method: "POST", body: dati, credentials: "same-origin",
        headers: { "X-CSRFToken": tavola.getAttribute("data-csrf"), "X-Requested-With": "XMLHttpRequest" }
      }).then(function (r) { return r.json(); }).then(function (esito) {
        if (!esito.ok) { window.alert(esito.messaggio || "Spostamento non riuscito."); return; }
        window.location.reload();  // conteggi e spostamenti ammessi li ricalcola il server
      }).catch(function () { window.alert("Spostamento non riuscito: riprovare."); });
    });
  })();

  // Conferma per i moduli (o i singoli pulsanti di invio) con data-conferma="testo"
  document.addEventListener("submit", function (ev) {
    var pulsante = ev.submitter && ev.submitter.closest("[data-conferma]");
    var modulo = ev.target.closest("form[data-conferma]");
    var testo = pulsante ? pulsante.getAttribute("data-conferma")
      : (modulo ? modulo.getAttribute("data-conferma") : null);
    if (testo && !window.confirm(testo)) {
      ev.preventDefault();
      return;
    }
    // casella che, se tolta rispetto al valore salvato, chiede conferma (lucchetto dei modelli)
    var sblocchi = ev.target.querySelectorAll ? ev.target.querySelectorAll("input[data-conferma-sblocco]") : [];
    for (var i = 0; i < sblocchi.length; i++) {
      var c = sblocchi[i];
      if (c.defaultChecked && !c.checked && !window.confirm(c.getAttribute("data-conferma-sblocco"))) {
        ev.preventDefault();
        return;
      }
    }
  });

  // Riquadri nascosti che un pulsante mostra: data-mostra="#id"; con data-carica="url" il primo
  // riquadro (iframe) dentro carica l'indirizzo (anteprima dell'email)
  document.addEventListener("click", function (ev) {
    var pulsante = ev.target.closest("[data-mostra]");
    if (!pulsante) return;
    var riquadro = document.querySelector(pulsante.getAttribute("data-mostra"));
    if (!riquadro) return;
    riquadro.hidden = false;
    var url = pulsante.getAttribute("data-carica");
    var cornice = riquadro.querySelector("iframe");
    if (url && cornice && !cornice.getAttribute("src")) cornice.setAttribute("src", url);
    if (!url) riquadro.scrollIntoView({ behavior: "smooth", block: "start" });
  });

  // Campi file multipli: le scelte successive si aggiungono alle precedenti (il browser le
  // sostituirebbe) e sotto il campo compare l'elenco dei file, ognuno con il pulsante per toglierlo
  (function () {
    if (typeof DataTransfer === "undefined") return;
    function dimensione(n) {
      return n < 1024 * 1024 ? Math.max(1, Math.round(n / 1024)) + " kB"
        : (n / 1024 / 1024).toFixed(1).replace(".", ",") + " MB";
    }
    function prepara(campo) {
      var scelti = [];
      var elenco = document.createElement("ul");
      elenco.className = "list-unstyled small mt-2 mb-0";
      campo.insertAdjacentElement("afterend", elenco);
      function aggiorna() {
        var dt = new DataTransfer();
        scelti.forEach(function (f) { dt.items.add(f); });
        campo.files = dt.files;
        elenco.textContent = "";
        scelti.forEach(function (f, i) {
          var riga = document.createElement("li");
          riga.className = "d-flex align-items-center gap-2";
          var icona = document.createElement("i");
          icona.className = "ti ti-paperclip text-secondary";
          var nome = document.createElement("span");
          nome.className = "text-truncate";
          nome.textContent = f.name + " (" + dimensione(f.size) + ")";
          var togli = document.createElement("button");
          togli.type = "button";
          togli.className = "btn btn-sm btn-ghost-danger ms-auto";
          togli.title = "Togli " + f.name;
          togli.setAttribute("aria-label", "Togli " + f.name);
          togli.innerHTML = '<i class="ti ti-x"></i>';
          togli.addEventListener("click", function () { scelti.splice(i, 1); aggiorna(); });
          riga.append(icona, nome, togli);
          elenco.appendChild(riga);
        });
      }
      campo.addEventListener("change", function () {
        Array.prototype.forEach.call(campo.files, function (f) {
          var doppio = scelti.some(function (g) {
            return g.name === f.name && g.size === f.size && g.lastModified === f.lastModified;
          });
          if (!doppio) scelti.push(f);
        });
        aggiorna();
      });
      if (campo.form) campo.form.addEventListener("reset", function () { scelti = []; aggiorna(); });
    }
    document.addEventListener("DOMContentLoaded", function () {
      document.querySelectorAll('input[type="file"][multiple]').forEach(prepara);
    });
  })();

  // Finestre modali: aperte al caricamento (data-modale-aperto) o all'invio di un modulo
  // (data-modale-invio="#id"), es. avanzamento delle importazioni
  function apriModale(el) {
    var bs = window.tabler && window.tabler.bootstrap;
    if (bs && bs.Modal) bs.Modal.getOrCreateInstance(el).show();
  }
  document.addEventListener("DOMContentLoaded", function () {
    document.querySelectorAll("[data-modale-aperto]").forEach(apriModale);
  });

  // Coriandoli di Tabler all'apertura (data-coriandoli + data-bs-toggle="confetti"),
  // es. il calendario con i compleanni; Tabler li salta con «riduci movimento»
  document.addEventListener("DOMContentLoaded", function () {
    document.querySelectorAll("[data-coriandoli]").forEach(function (el) { el.click(); });
  });
  document.addEventListener("submit", function (ev) {
    var modulo = ev.target.closest("form[data-modale-invio]");
    if (!modulo || ev.defaultPrevented) return;
    var modale = document.querySelector(modulo.getAttribute("data-modale-invio"));
    if (modale) apriModale(modale);
  });

  // Stampe (collegamenti con data-stampa): invece di una scheda vuota durante la preparazione,
  // una finestra di attesa; a PDF pronto si apre (o si offrono «Apri» e «Scarica»).
  var stampaInCorso = null;
  function faseStampa(modale, fase) {
    modale.querySelectorAll("[data-stampa-fase]").forEach(function (el) {
      el.classList.toggle("nascosto", el.getAttribute("data-stampa-fase") !== fase);
    });
  }
  function nomeFile(intestazione) {
    var m = /filename="?([^";]+)"?/.exec(intestazione || "");
    return m ? m[1] : "documento.pdf";
  }
  function stampa(url) {
    var modale = document.getElementById("modale-stampa");
    var bs = window.tabler && window.tabler.bootstrap;
    if (!modale || !bs || !window.fetch) { window.open(url, "_blank", "noopener"); return; }
    var finestra = bs.Modal.getOrCreateInstance(modale);
    var controllo = new AbortController();
    var inizio = Date.now();
    var secondi = modale.querySelector("[data-stampa-secondi]");
    secondi.textContent = "0";
    faseStampa(modale, "attesa");
    finestra.show();
    var timer = window.setInterval(function () {
      secondi.textContent = String(Math.round((Date.now() - inizio) / 1000));
    }, 1000);
    stampaInCorso = { controllo: controllo, timer: timer };
    fetch(url, { credentials: "same-origin", signal: controllo.signal })
      .then(function (r) {
        if (!r.ok) throw new Error("Il server ha risposto con un errore (" + r.status + ").");
        if ((r.headers.get("Content-Type") || "").indexOf("application/pdf") === -1) {
          throw new Error("Risposta inattesa: forse la sessione è scaduta. Ricaricare la pagina e riprovare.");
        }
        var nome = nomeFile(r.headers.get("Content-Disposition"));
        return r.blob().then(function (b) { return { blob: b, nome: nome }; });
      })
      .then(function (doc) {
        window.clearInterval(timer);
        var indirizzo = URL.createObjectURL(doc.blob);
        window.setTimeout(function () { URL.revokeObjectURL(indirizzo); }, 30 * 60 * 1000);
        modale.querySelector("[data-stampa-apri]").href = indirizzo;
        var scarica = modale.querySelector("[data-stampa-scarica]");
        scarica.href = indirizzo;
        scarica.setAttribute("download", doc.nome);
        faseStampa(modale, "pronto");
        // apertura automatica; se il browser la blocca restano i pulsanti
        if (window.open(indirizzo, "_blank")) finestra.hide();
      })
      .catch(function (errore) {
        window.clearInterval(timer);
        if (errore.name === "AbortError") return;
        modale.querySelector("[data-stampa-errore]").textContent = errore.message;
        faseStampa(modale, "errore");
      });
  }
  document.addEventListener("click", function (ev) {
    var chiudi = ev.target.closest("[data-stampa-chiudi]");
    if (chiudi) {
      if (stampaInCorso) { stampaInCorso.controllo.abort(); window.clearInterval(stampaInCorso.timer); }
      var bs = window.tabler && window.tabler.bootstrap;
      bs.Modal.getOrCreateInstance(document.getElementById("modale-stampa")).hide();
      return;
    }
    var link = ev.target.closest("a[data-stampa]");
    if (!link || ev.button !== 0 || ev.ctrlKey || ev.metaKey || ev.shiftKey || ev.altKey) return;
    ev.preventDefault();
    stampa(link.href);
  });

  // Collegamenti che seguono i filtri della pagina (data-filtri="id del modulo"; con
  // data-filtri-campi="a,b" solo quei campi): l'indirizzo si ricompone al momento dell'uso,
  // perché i filtri cambiano senza ricaricare la pagina (htmx)
  function conFiltri(link) {
    var modulo = document.getElementById(link.getAttribute("data-filtri"));
    if (!modulo) return;
    var campi = (link.getAttribute("data-filtri-campi") || "").split(",").filter(Boolean);
    var url = new URL(link.href, window.location.href);
    var fissi = new URLSearchParams(link.getAttribute("data-filtri-fissi") || "");
    var parametri = new URLSearchParams(fissi);
    new FormData(modulo).forEach(function (valore, nome) {
      if (typeof valore !== "string" || valore === "") return;
      if (campi.length && campi.indexOf(nome) === -1) return;
      parametri.append(nome, valore);
    });
    url.search = parametri.toString();
    link.href = url.toString();
  }
  ["pointerdown", "keydown", "focusin", "click"].forEach(function (tipo) {
    document.addEventListener(tipo, function (ev) {
      var link = ev.target.closest && ev.target.closest("a[data-filtri]");
      if (link) conFiltri(link);
    }, true);
  });

  // Select e interruttori che inviano il modulo al cambio (es. anno, uso di una casella)
  document.addEventListener("change", function (ev) {
    if (ev.target.matches("select[data-invio-automatico], input[data-invio-automatico]") && ev.target.form) {
      ev.target.form.requestSubmit();
    }
  });

  // Ricerche dentro un modulo (es. scelta dei corrispondenti): Invio non invia il modulo
  document.addEventListener("keydown", function (ev) {
    if (ev.key === "Enter" && ev.target.matches("input[data-ricerca-scelta]")) ev.preventDefault();
  });

  // Modulo protocollo: sezioni visibili secondo la direzione (data-direzioni="entrata interno")
  function aggiornaDirezione(modulo) {
    var scelta = modulo.querySelector("input[name=direzione]:checked");
    var direzione = scelta ? scelta.value : "entrata";
    modulo.querySelectorAll("[data-direzioni]").forEach(function (el) {
      var ammesse = el.getAttribute("data-direzioni").split(" ");
      el.classList.toggle("nascosto", ammesse.indexOf(direzione) === -1);
    });
  }

  // Sezioni visibili secondo una scelta: <form o div data-mostra-secondo="tipo"> e <div data-valori="a b">
  function aggiornaSecondo(modulo) {
    var nome = modulo.getAttribute("data-mostra-secondo");
    var scelta = modulo.querySelector("input[name='" + nome + "']:checked");
    var valore = scelta ? scelta.value : "";
    modulo.querySelectorAll("[data-valori]").forEach(function (el) {
      el.classList.toggle("nascosto", el.getAttribute("data-valori").split(" ").indexOf(valore) === -1);
    });
  }

  // Modulo anagrafica: mostra i campi di persona o di ente secondo il tipo scelto
  function aggiornaTipoSoggetto(modulo) {
    var scelto = modulo.querySelector("input[name=tipo]:checked");
    var tipo = scelto ? scelto.value : "persona";
    modulo.querySelectorAll(".solo-persona").forEach(function (el) { el.classList.toggle("nascosto", tipo !== "persona"); });
    modulo.querySelectorAll(".solo-ente").forEach(function (el) { el.classList.toggle("nascosto", tipo !== "ente"); });
  }
  function inizializza(radice) {
    radice.querySelectorAll("[data-mostra-secondo]").forEach(function (modulo) {
      aggiornaSecondo(modulo);
      modulo.addEventListener("change", function (ev) {
        if (ev.target.name === modulo.getAttribute("data-mostra-secondo")) aggiornaSecondo(modulo);
      });
    });
    radice.querySelectorAll("form[data-modulo-protocollo]").forEach(function (modulo) {
      aggiornaDirezione(modulo);
      modulo.addEventListener("change", function (ev) {
        if (ev.target.name === "direzione") aggiornaDirezione(modulo);
      });
    });
    radice.querySelectorAll("form[data-modulo-soggetto]").forEach(function (modulo) {
      aggiornaTipoSoggetto(modulo);
      modulo.addEventListener("change", function (ev) {
        if (ev.target.name === "tipo") aggiornaTipoSoggetto(modulo);
      });
    });
  }
  // «Seleziona tutte»: <input type="checkbox" data-seleziona-tutte="nome-delle-caselle">
  document.addEventListener("change", function (ev) {
    var nome = ev.target.getAttribute && ev.target.getAttribute("data-seleziona-tutte");
    if (!nome) return;
    // anche le caselle fuori dal <form> ma collegate con l'attributo form="…"
    var modulo = ev.target.form;
    document.querySelectorAll('input[type="checkbox"][name="' + nome + '"]').forEach(function (c) {
      if (!modulo || c.form === modulo) c.checked = ev.target.checked;
    });
  });
  // Campi da copiare (es. collegamento al calendario): <input data-copia> si seleziona al clic
  document.addEventListener("click", function (ev) {
    var campo = ev.target.closest && ev.target.closest("input[data-copia]");
    if (!campo) return;
    campo.select();
    if (navigator.clipboard) navigator.clipboard.writeText(campo.value).catch(function () {});
  });
  // Codice fiscale assistito: <div data-cf-assistito="url"> sotto il campo; «Calcola» invia
  // cognome, nome, sesso, data e luogo di nascita del modulo e mostra codice, avvisi o comuni omonimi
  function campoCf(modulo, nome) { return modulo.querySelector('[name="' + nome + '"]'); }
  function valoreCf(modulo, nome) {
    var campi = modulo.querySelectorAll('[name="' + nome + '"]');
    for (var i = 0; i < campi.length; i++) {
      var c = campi[i];
      if ((c.type === "radio" || c.type === "checkbox") && !c.checked) continue;
      return c.value;
    }
    return "";
  }
  function esitoCf(box, testo, classe) {
    var esito = box.querySelector("[data-cf-esito]");
    esito.textContent = testo;
    esito.className = "small mt-1 " + (classe || "");
    return esito;
  }
  function calcolaCf(box) {
    var modulo = box.closest("form");
    var dati = new FormData();
    ["cognome", "nome", "data_nascita", "luogo_nascita", "codice_fiscale"].forEach(function (n) {
      dati.append(n, valoreCf(modulo, n));
    });
    var sesso = box.querySelector("[data-cf-sesso]");
    dati.append("sesso", sesso ? sesso.value : valoreCf(modulo, "sesso"));
    var token = campoCf(modulo, "csrfmiddlewaretoken");
    var candidati = box.querySelector("[data-cf-candidati]");
    candidati.replaceChildren();
    esitoCf(box, "Calcolo…", "text-secondary");
    fetch(box.dataset.cfAssistito, {
      method: "POST", body: dati, credentials: "same-origin",
      headers: { "X-CSRFToken": token ? token.value : "" },
    })
      .then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
      .then(function (r) {
        var campo = campoCf(modulo, "codice_fiscale");
        if (r.candidati && r.candidati.length) {
          esitoCf(box, r.errore, "text-warning");
          r.candidati.forEach(function (etichetta) {
            var b = document.createElement("button");
            b.type = "button"; b.className = "btn btn-sm btn-outline-secondary"; b.textContent = etichetta;
            b.addEventListener("click", function () {
              var luogo = campoCf(modulo, "luogo_nascita");
              if (luogo) luogo.value = etichetta;
              calcolaCf(box);
            });
            candidati.appendChild(b);
          });
        } else if (r.errore) {
          esitoCf(box, r.errore, "text-danger");
        } else if (!campo.value.trim()) {
          campo.value = r.codice;
          esitoCf(box, "Calcolato dai dati: verificarlo sulla tessera sanitaria.", "text-success");
        } else if (campo.value.trim().toUpperCase() === r.codice) {
          esitoCf(box, "Corrisponde ai dati anagrafici.", "text-success");
        } else {
          var testo = "Dai dati risulta " + r.codice + (r.avvisi.length ? " (" + r.avvisi.join(", ") + ")" : "") + ". ";
          var esito = esitoCf(box, testo, "text-warning");
          var usa = document.createElement("button");
          usa.type = "button"; usa.className = "btn btn-sm btn-link p-0 align-baseline"; usa.textContent = "Usa questo";
          usa.addEventListener("click", function () { campo.value = r.codice; esitoCf(box, "Codice sostituito: verificarlo sulla tessera sanitaria.", "text-success"); });
          esito.appendChild(usa);
        }
      })
      .catch(function () { esitoCf(box, "Calcolo non riuscito: riprovare.", "text-danger"); });
  }
  document.addEventListener("click", function (ev) {
    var pulsante = ev.target.closest("[data-cf-calcola]");
    if (pulsante) calcolaCf(pulsante.closest("[data-cf-assistito]"));
  });
  // Chat interna: l'area dei messaggi resta in fondo (se ci si era), Invio spedisce,
  // Maiusc+Invio va a capo, il modulo si svuota dopo l'invio e mostra gli errori
  function chatInFondo(area, forza) {
    if (forza || area.scrollHeight - area.scrollTop - area.clientHeight < 120) {
      area.scrollTop = area.scrollHeight;
    }
  }
  document.addEventListener("DOMContentLoaded", function () {
    document.querySelectorAll("[data-chat-messaggi]").forEach(function (a) { chatInFondo(a, true); });
  });
  document.addEventListener("htmx:beforeSwap", function (ev) {
    var area = ev.detail.target && ev.detail.target.closest && ev.detail.target.closest("[data-chat-messaggi]");
    if (area && area.dataset.inFondo !== "1") {
      area.dataset.inFondo = area.scrollHeight - area.scrollTop - area.clientHeight < 120 ? "1" : "";
    }
  });
  document.addEventListener("htmx:afterSettle", function (ev) {
    var area = document.querySelector("[data-chat-messaggi]");
    if (!area || !ev.detail.elt) return;
    if (ev.detail.target && ev.detail.target.hasAttribute("data-pannello-corpo")) area.dataset.inFondo = "1";
    if (area.dataset.inFondo === "1") chatInFondo(area, true);
    area.dataset.inFondo = "";
    if (area.querySelector("[id^='m']")) {
      var vuota = area.querySelector("[data-chat-vuota]");
      if (vuota) vuota.remove();
    }
  });
  document.addEventListener("keydown", function (ev) {
    var campo = ev.target.closest && ev.target.closest("[data-chat-testo]");
    if (!campo || ev.key !== "Enter" || ev.shiftKey || ev.isComposing) return;
    ev.preventDefault();
    if (campo.value.trim()) campo.form.requestSubmit();
  });
  document.addEventListener("htmx:afterRequest", function (ev) {
    var modulo = ev.detail.elt && ev.detail.elt.closest && ev.detail.elt.closest("[data-chat-modulo]");
    if (!modulo) return;
    var errore = modulo.querySelector("[data-chat-errore]");
    if (ev.detail.successful) {
      modulo.reset();
      if (errore) errore.textContent = "";
      var area = document.querySelector("[data-chat-messaggi]");
      if (area) area.dataset.inFondo = "1";
      modulo.querySelector("[data-chat-testo]").focus();
    } else if (errore) {
      errore.textContent = ev.detail.xhr && ev.detail.xhr.status === 422
        ? ev.detail.xhr.responseText : "Messaggio non inviato: riprova.";
    }
  });

  // Pannello della chat a destra (#pannello-chat in base.html): l'icona della barra lo apre e lo
  // chiude senza lasciare la pagina; resta aperto, sulla stessa conversazione, passando da una
  // pagina all'altra (ricordato nel browser). Sulle pagine della chat non c'è: l'icona porta lì.
  var CHIAVE_CHAT = "chat-pannello";
  function pannelloChat() { return document.getElementById("pannello-chat"); }
  function ricordaChat(url) {
    try {
      if (url) localStorage.setItem(CHIAVE_CHAT, url); else localStorage.removeItem(CHIAVE_CHAT);
    } catch (e) { /* ignorato */ }
  }
  function apriChat(url) {
    var p = pannelloChat();
    if (!p || !window.htmx) return false;
    var inizio = p.getAttribute("data-inizio");
    if (!url || url.indexOf(inizio) !== 0) url = inizio;
    document.documentElement.classList.add("chat-aperta");
    p.hidden = false;
    var corpo = p.querySelector("[data-pannello-corpo]");
    var sep = url.indexOf("?") === -1 ? "?" : "&";
    window.htmx.ajax("GET", url + sep + "pagina=" + encodeURIComponent(location.pathname),
      { target: corpo, swap: "innerHTML" });
    ricordaChat(url);
    return true;
  }
  function chiudiChat() {
    var p = pannelloChat();
    document.documentElement.classList.remove("chat-aperta");
    ricordaChat(null);
    if (!p) return;
    p.hidden = true;
    p.querySelector("[data-pannello-corpo]").innerHTML = "";  // si fermano gli aggiornamenti
  }
  document.addEventListener("click", function (ev) {
    var icona = ev.target.closest("[data-chat-pannello]");
    if (icona && pannelloChat() && !ev.ctrlKey && !ev.metaKey && !ev.shiftKey) {
      ev.preventDefault();
      if (pannelloChat().hidden) apriChat(); else chiudiChat();
      return;
    }
    if (ev.target.closest("[data-chat-pannello-chiudi]")) chiudiChat();
    var condividi = ev.target.closest("[data-chat-condividi]");
    if (condividi && condividi.form) {
      var campo = condividi.form.querySelector("[data-chat-testo]");
      var titolo = (document.title || "").split(" · ")[0];
      var testo = (titolo ? titolo + ": " : "") + location.href;
      campo.value = campo.value.trim() ? campo.value.replace(/\s*$/, "") + "\n" + testo : testo;
      campo.focus();
    }
  });
  document.addEventListener("keydown", function (ev) {
    var p = pannelloChat();
    if (ev.key === "Escape" && p && !p.hidden && p.contains(document.activeElement)) chiudiChat();
  });
  document.addEventListener("htmx:afterSettle", function (ev) {
    var t = ev.detail.target;
    if (!t || !t.hasAttribute || !t.hasAttribute("data-pannello-corpo")) return;
    var sezione = t.querySelector("[data-pannello-url]");
    if (sezione) ricordaChat(sezione.getAttribute("data-pannello-url"));
    var campo = t.querySelector("[data-chat-testo]");
    if (campo && window.matchMedia("(pointer: fine)").matches) campo.focus();
  });
  document.addEventListener("DOMContentLoaded", function () {
    var url = null;
    try { url = localStorage.getItem(CHIAVE_CHAT); } catch (e) { /* ignorato */ }
    if (!url) return;
    if (!pannelloChat()) { document.documentElement.classList.remove("chat-aperta"); return; }
    // su smartphone il pannello copre la pagina: si riapre solo su richiesta
    if (window.matchMedia("(max-width: 575.98px)").matches) { ricordaChat(null); return; }
    apriChat(url);
  });

  // Fornitore di posta: <select data-fornitore-posta='{"id": {server, porta, ssl, pec, nota}}'>
  // compila server, porta, cifratura e PEC del modulo; la nota va in [data-fornitore-nota]
  document.addEventListener("change", function (ev) {
    var scelta = ev.target.closest && ev.target.closest("select[data-fornitore-posta]");
    if (!scelta || !scelta.form) return;
    var dati = {};
    try { dati = JSON.parse(scelta.getAttribute("data-fornitore-posta")); } catch (e) { return; }
    var voce = dati[scelta.value];
    var modulo = scelta.form;
    var nota = modulo.querySelector("[data-fornitore-nota]");
    if (nota) {
      nota.textContent = voce && voce.nota ? voce.nota : "";
      nota.classList.toggle("nascosto", !(voce && voce.nota));
    }
    if (!voce) return;
    var imposta = function (nome, valore) {
      var campo = modulo.elements[nome];
      if (!campo) return;
      if (campo.type === "checkbox") campo.checked = !!valore; else campo.value = valore;
    };
    imposta("server", voce.server);
    imposta("porta", voce.porta);
    imposta("ssl", voce.ssl);
    imposta("pec", voce.pec);
    imposta("tipo", voce.pec ? "pec" : "email");
  });

  // Lettura di un QR con la webcam (data-leggi-qr="id del campo", data-riquadro="id del riquadro
  // con il <video>"): BarcodeDetector del browser se legge i QR, altrimenti jsQR
  // (static/vendor/jsqr, caricato solo qui). Il codice letto va nel campo e il modulo si invia.
  (function () {
    var attivo = null;
    function ferma() {
      if (!attivo) return;
      attivo.fermo = true;
      if (attivo.flusso) attivo.flusso.getTracks().forEach(function (t) { t.stop(); });
      attivo.riquadro.classList.add("d-none");
      attivo = null;
    }
    function caricaJsqr(indirizzo, fatto) {
      if (window.jsQR) return fatto();
      var s = document.createElement("script");
      s.src = indirizzo;
      s.onload = fatto;
      document.head.appendChild(s);
    }
    function preparaRivelatore(pulsante, fatto) {
      if ("BarcodeDetector" in window && BarcodeDetector.getSupportedFormats) {
        BarcodeDetector.getSupportedFormats().then(function (formati) {
          if (formati.indexOf("qr_code") >= 0) return fatto(new BarcodeDetector({ formats: ["qr_code"] }));
          caricaJsqr(pulsante.getAttribute("data-jsqr"), function () { fatto(null); });
        }, function () { caricaJsqr(pulsante.getAttribute("data-jsqr"), function () { fatto(null); }); });
      } else {
        caricaJsqr(pulsante.getAttribute("data-jsqr"), function () { fatto(null); });
      }
    }
    document.addEventListener("click", function (ev) {
      var pulsante = ev.target.closest("[data-leggi-qr]");
      if (!pulsante) return;
      ev.preventDefault();
      if (attivo) return ferma();
      var campo = document.getElementById(pulsante.getAttribute("data-leggi-qr"));
      var riquadro = document.getElementById(pulsante.getAttribute("data-riquadro"));
      var video = riquadro.querySelector("video");
      var esito = riquadro.querySelector("[data-esito-qr]");
      if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
        riquadro.classList.remove("d-none");
        if (esito) esito.textContent = "Questo browser non può usare la webcam (serve HTTPS).";
        return;
      }
      var stato = { riquadro: riquadro, flusso: null, fermo: false };
      attivo = stato;
      riquadro.classList.remove("d-none");
      var tela = document.createElement("canvas");
      var ctx = tela.getContext("2d", { willReadFrequently: true });
      function letto(testo) {
        ferma();
        campo.value = testo;
        if (campo.form) campo.form.submit();
      }
      preparaRivelatore(pulsante, function (rivelatore) {
        navigator.mediaDevices.getUserMedia({ video: { facingMode: "environment" }, audio: false })
          .then(function (flusso) {
            stato.flusso = flusso;
            if (stato.fermo) return ferma();
            video.srcObject = flusso;
            if (esito) esito.textContent = "Cerco il QR… tienilo dentro il riquadro, a 15-30 cm dalla webcam.";
            function giro() {
              if (stato.fermo) return;
              if (video.readyState >= 2 && video.videoWidth) {
                if (rivelatore) {
                  rivelatore.detect(video).then(function (codici) {
                    if (codici.length) letto(codici[0].rawValue); else requestAnimationFrame(giro);
                  }, function () { requestAnimationFrame(giro); });
                  return;
                }
                tela.width = video.videoWidth;
                tela.height = video.videoHeight;
                ctx.drawImage(video, 0, 0);
                var img = ctx.getImageData(0, 0, tela.width, tela.height);
                var trovato = window.jsQR(img.data, img.width, img.height, { inversionAttempts: "dontInvert" });
                if (trovato && trovato.data) return letto(trovato.data);
              }
              requestAnimationFrame(giro);
            }
            requestAnimationFrame(giro);
          }, function () {
            if (esito) esito.textContent = "Webcam non disponibile o permesso negato.";
          });
      });
    });
  })();

  document.addEventListener("DOMContentLoaded", function () { inizializza(document); });
  document.addEventListener("htmx:load", function (ev) { inizializza(ev.target); });
})();
