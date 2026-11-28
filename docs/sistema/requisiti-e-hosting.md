<!--
******************************************************
* Progetto:    Gestione Associazione
* Autore:      Bartolomeo Santoro aka IZ0BEC
* Email:       info@iz0bec.info
* Descrizione: Requisiti hardware per un'installazione in proprio (singola associazione o
*              federazione) e valutazione degli hosting esterni, con dominio e DNS
* Licenza:     CC0 1.0 Universal (pubblico dominio)
* SPDX-License-Identifier: CC0-1.0
******************************************************
-->

# Requisiti hardware e scelta dell'hosting

Quanto serve per far funzionare il gestionale: su un server proprio (in sede, in un armadio o su
Proxmox) o presso un fornitore esterno. I numeri vengono da **installazioni reali in produzione**
(misure di novembre 2026), non da stime; dove una cifra è stimata lo si dice.

## Che cosa gira

Ogni installazione è fatta di:

- **servizio web** (Django con Gunicorn, di norma 3 processi; 2 per le istanze delle sezioni);
- **pianificatore** (posta, coda delle comunicazioni, registro giornaliero, backup notturno,
  bandi): un processo sempre attivo;
- **PostgreSQL** (uno per server, condivisibile fra più istanze);
- **HTTPS**: un proxy (Nginx Proxy Manager, Caddy, Nginx) con certificato Let's Encrypt, oppure
  il certificato direttamente in Gunicorn (vedi [Installazione](installazione.md)).

Sistema: **Debian 12/13** o **Ubuntu 22.04/24.04**, oppure un container LXC su Proxmox
([Installazione](installazione.md)). Servono processi sempre accesi, Python e PostgreSQL: per
questo **l'hosting condiviso** (quello «PHP + MySQL» dei siti WordPress) **non va bene**.

## Misure reali

| | Singola associazione | Federazione: 9 sezioni sullo stesso server |
|---|---|---|
| Installazione | una sezione in produzione (container LXC) | un container LXC con 9 istanze e un PostgreSQL condiviso |
| Risorse assegnate | 4 vCPU, 4 GB RAM, 20 GB disco | 4 vCPU, 8 GB RAM, 50 GB disco |
| RAM usata in tutto | **0,45 GB** | **3,2 GB** |
| Servizio web + pianificatore | 0,44 GB (web 0,32, pianificatore 0,12) | circa **0,4 GB per istanza** |
| PostgreSQL | 0,15 GB | 0,87 GB (condiviso fra le 9) |
| Database | 63 MB | circa 24 MB per sezione |
| Allegati (protocollo, foto, giustificativi) | 0,21 GB | circa 35 MB per sezione |
| Backup conservati sul server | 0,53 GB | — |
| Applicazione e ambiente Python | 0,13 GB | 0,13 GB per istanza |
| Disco usato in tutto | **2,4 GB** | **2,9 GB** |

Il processore lavora pochissimo nell'uso normale. Fanno eccezione per pochi secondi la generazione
dei PDF (tessere, verbali, manuale, rendiconti dei progetti), le importazioni e il backup: in quei
momenti la memoria di un processo può salire di qualche centinaio di MB (stima, non misurato). Per
questo si lascia sempre un margine.

## Dimensionamento consigliato

### Singola associazione

| | Minimo | Consigliato |
|---|---|---|
| CPU | 1 vCPU | 2 vCPU |
| RAM | 2 GB | 4 GB |
| Disco | 20 GB | 40 GB (SSD) |

Il disco cresce soprattutto con gli **allegati** (scansioni del protocollo, foto del patrimonio,
giustificativi) e con i **backup** conservati sul server: un'associazione di qualche centinaio di
soci resta per anni sotto i 10 GB.

### Federazione di N associazioni

Due modelli, entrambi usati in produzione:

1. **Una sola installazione con le sezioni** (vedi [Soci](../operativo/soci.md)): soci, tessere e
   utenti divisi per sezione, un unico archivio. È il modello **più leggero**: si dimensiona come
   un'associazione singola grande (4 GB di RAM, 40-80 GB di disco) fino a decine di sezioni.
2. **Un'istanza per associazione sullo stesso server** (con
   [`sezioni.sh`](installazione.md)): ogni associazione ha il proprio gestionale, i propri utenti e
   i propri dati, collegabili alla federazione con le [API](api.md). Risorse:

   - **RAM** ≈ 1 GB (sistema e PostgreSQL) + **0,4 GB per associazione**;
   - **disco** ≈ 10 GB + **2 GB per associazione** (dati, allegati e backup, con margine);
   - **CPU**: 2 vCPU fino a 5 associazioni, 4 vCPU fino a 15-20.

   Le misure della tabella sopra vengono da un server di questo tipo con 9 istanze.

| Associazioni (istanze) | vCPU | RAM | Disco |
|---|---|---|---|
| 5 | 2 | 4 GB | 20-40 GB |
| 10 | 4 | 8 GB | 40-60 GB |
| 20 | 4-6 | 12-16 GB | 60-100 GB |

### Server in proprio («bare metal» o Proxmox)

- Va bene un **mini PC** o un piccolo server x86 o ARM con 8-16 GB di RAM e SSD; su Proxmox un
  container LXC per installazione (lo script `crea-lxc.sh` lo crea).
- **Dischi in mirror** (ZFS o RAID 1) e **gruppo di continuità**: il gestionale tiene registri che
  non si devono perdere (protocollo, libro soci, prima nota).
- **Backup fuori dal server**: quello notturno resta sul server; serve una copia altrove (NAS,
  disco esterno a rotazione, spazio di un fornitore). Vedi [Backup](backup.md).
- **Rete**: IP pubblico (o DDNS) e porte 80/443 verso il proxy HTTPS; anche in rete interna si usa
  HTTPS ([HTTPS anche in rete interna](https-rete-interna.md)).
- **Costi**: l'hardware (un mini PC adatto costa qualche centinaio di euro) e la corrente (un mini
  PC consuma 10-20 W, cioè 90-180 kWh all'anno); il lavoro di chi lo cura è il costo vero.

## Hosting esterno

| Tipo | Adatto? | Note |
|---|---|---|
| Hosting condiviso (PHP/MySQL) | **No** | niente processi sempre accesi, niente Python né PostgreSQL |
| **VPS** (server virtuale) | **Sì** | la scelta tipica: si installa con `installa.sh` come in sede |
| Server dedicato | Sì, per federazioni grandi | più risorse, costa di più, la manutenzione è la stessa |
| PaaS / container gestiti | Possibile | serve adattare l'installazione (Docker): più complesso, di solito più caro |

### Fasce di prezzo indicative

Verificate a **novembre 2026**, IVA esclusa, per VPS con data center in Europa. Nel 2026 alcuni
fornitori hanno alzato i listini (Hetzner da aprile e giugno, OVHcloud da aprile) e le offerte
cambiano spesso: **controllare sempre il prezzo di rinnovo nel carrello**.

| Taglia | Uso | Fascia mensile | Esempi di fornitori |
|---|---|---|---|
| 2 vCPU, 4 GB | una associazione | circa 4-12 € | Hetzner, OVHcloud (anche Milano), Aruba Cloud (Italia) |
| 4 vCPU, 8 GB | federazione fino a ~10 istanze, o una installazione con molte sezioni | circa 8-25 € | gli stessi |
| Server dedicato | federazioni grandi | da 40 € in su | gli stessi |

Ordine di grandezza annuo: **una associazione 60-150 €**, una federazione con una decina di
istanze **100-300 €**, più dominio e posta.

### Cosa chiedere al fornitore

- **Data center nell'Unione europea** (in Italia se si preferisce, ma non è obbligatorio).
- **Accordo sul trattamento dei dati** (art. 28 GDPR, il fornitore è responsabile del trattamento):
  i grandi fornitori lo mettono a disposizione nel pannello o nelle condizioni.
- **Snapshot o backup** del server (comodi per gli aggiornamenti), ma tenere comunque una **copia
  fuori dal fornitore**.
- IPv4 pubblico incluso (alcuni lo fanno pagare a parte), traffico sufficiente (qualche TB al mese
  basta e avanza).
- Assistenza in italiano se chi gestisce il server la preferisce.

## Dominio e DNS

- **Dominio**: un `.it` si registra presso un registrar (il Registro .it non vende direttamente):
  circa **10-20 € l'anno**, ma il **rinnovo** può costare di più del primo anno. Va **intestato
  all'associazione** (con il suo codice fiscale), non a una persona: se la persona se ne va, il
  dominio resta all'associazione.
- **Nomi**: un sottodominio per il gestionale (es. `gestionale.esempio.it`) e, per le federazioni
  a istanze, uno per sezione (es. `potenza.esempio.it`). Si creano con record **A** (e AAAA per
  IPv6) verso l'IP del server o del proxy.
- **DNS**: va bene quello del registrar; un servizio DNS esterno serve solo per esigenze
  particolari. Un TTL di un'ora è un buon compromesso.
- **HTTPS**: certificati **Let's Encrypt** gratuiti e rinnovati da soli dal proxy (Nginx Proxy
  Manager, Caddy, Certbot).
- **Posta**: il gestionale non spedisce da solo dal server (gli indirizzi IP dei server finiscono
  facilmente nelle liste antispam): usa la casella **SMTP** dell'associazione presso il suo
  fornitore di posta e, se c'è, la **PEC** (vedi [Configurazione](configurazione.md)). Sul dominio
  vanno impostati i record **SPF**, **DKIM** e **DMARC** indicati dal fornitore di posta.

## In proprio o in hosting?

| | In proprio | Hosting esterno (VPS) |
|---|---|---|
| Costo | hardware e corrente; nessun canone | canone mensile; niente hardware |
| Controllo dei dati | totale, in sede | presso il fornitore (UE, accordo art. 28) |
| Connessione | dipende dalla linea della sede | buona e stabile |
| Guasti hardware | a carico dell'associazione | a carico del fornitore |
| Manutenzione del sistema | la stessa | la stessa |
| Adatto a | chi ha già un server o un Proxmox e qualcuno che lo cura | chi non ha una sede attrezzata |

In entrambi i casi restano a carico di chi gestisce: aggiornamenti (`installa.sh`), backup fuori
dal server e controllo che il pianificatore giri (il cruscotto e i servizi di posta lo segnalano).
