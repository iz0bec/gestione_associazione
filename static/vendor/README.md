# Librerie di terze parti (incluse, non modificate)

| Libreria | Versione | Licenza | File |
|---|---|---|---|
| Tabler (core) | 1.7.3 | MIT | `tabler/` (licenza indicata in package.json, https://github.com/tabler/tabler) |
| Tabler Icons (webfont) | 3.50.0 | MIT | `tabler-icons/` |
| htmx | 2.0.11 | 0BSD | `htmx/` |
| jsQR | 1.4.0 | Apache-2.0 | `jsqr/jsQR.js`, `jsqr/LICENSE` (lettura dei QR con la webcam dove il browser non ha BarcodeDetector) |
| Cinzel (font, variabile) | 2.000 | SIL OFL 1.1 | `fonts/Cinzel-VF.ttf`, `fonts/OFL-Cinzel.txt` |
| EB Garamond (font, variabile) | 1.001 | SIL OFL 1.1 | `fonts/EBGaramond-*.ttf`, `fonts/OFL-EBGaramond.txt` |
| Great Vibes (font) | 1.103 | SIL OFL 1.1 | `fonts/GreatVibes-Regular.ttf`, `fonts/OFL-GreatVibes.txt` |

Per aggiornare: scaricare con `npm pack <pacchetto>@<versione>`, copiare gli stessi file e
aggiornare questa tabella e `docs/sistema/licenze-terze-parti.md`.

Nei file minificati di Tabler sono stati tolti i commenti `sourceMappingURL`: le mappe sorgente non
sono incluse e `collectstatic` (archiviazione con manifesto) si fermerebbe cercandole.

Cinzel ed EB Garamond servono ai PDF dell'attestato solenne (`templates/documenti/pdf/benemerenza.html`),
Great Vibes alla firma generica in calce alle stampe (`templates/pdf/_firme.html`); sono le versioni
ufficiali dei progetti NDISCOVER/Cinzel, octaviopardo/EBGaramond12 e googlefonts/great-vibes (dal
repository google/fonts), non modificate.
