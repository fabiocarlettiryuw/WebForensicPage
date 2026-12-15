# Compilazione dell'eseguibile Windows

Due eseguibili indipendenti, entrambi senza installazione:

| File | Uso |
| --- | --- |
| `webforensicpage.exe` | riga di comando, per script e uso batch |
| `webforensicpage-gui.exe` | finestra con URL, cartella e pulsante, per uso interattivo |

## Compilare in locale (Windows 11)

```powershell
git clone https://github.com/fabiocarlettiryuw/webforensicpage.git
cd webforensicpage
powershell -ExecutionPolicy Bypass -File packaging\build_windows.ps1
```

Gli eseguibili finiscono in `dist\`. Lo script stampa l'impronta SHA-256 di
ciascuno: va pubblicata insieme al binario, cosi' chi lo scarica puo'
verificarlo prima di usarlo in un'acquisizione.

## Motore del browser

Su Windows 11 Edge e' sempre presente e condivide il motore Chromium: l'exe lo
usa di default (`--browser-channel msedge`) e non scarica nulla al primo avvio.

Per un ambiente piu' controllato dal punto di vista forense - versione del
browser nota, nessun profilo utente, nessuna estensione - si usa il Chromium
isolato di Playwright:

```powershell
# una tantum, sulla macchina che acquisisce
webforensicpage.exe capture https://esempio.it --browser-channel ""
# se mancano i browser:
python -m playwright install chromium
```

Per includere Chromium direttamente nel bundle (circa 350 MB in piu', nessuna
dipendenza esterna):

```powershell
powershell -ExecutionPolicy Bypass -File packaging\build_windows.ps1 -IncludeChromium
```

## Firma del codice

Windows SmartScreen segnala gli eseguibili non firmati. Con un certificato di
code signing:

```powershell
signtool sign /fd SHA256 /tr http://timestamp.digicert.com /td SHA256 `
  /n "Nome Intestatario Certificato" dist\webforensicpage.exe dist\webforensicpage-gui.exe
signtool verify /pa /v dist\webforensicpage.exe
```

Il parametro `/tr` applica all'eseguibile una marca temporale RFC 3161: la
firma resta valida anche dopo la scadenza del certificato.

## Icona

`packaging\icon.ico` non e' incluso nel repository. Per generarlo da uno dei
banner in `assets\`:

```powershell
magick assets\logo.png -resize 256x256 -define icon:auto-resize=256,128,64,48,32,16 packaging\icon.ico
```

Senza il file, PyInstaller compila ugualmente con l'icona predefinita.
