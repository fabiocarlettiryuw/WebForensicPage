<p align="center">
  <img src="assets/banner.png" alt="WebForensicPage" width="860">
</p>

<p align="center">
  <a href="https://github.com/fabiocarlettiryuw/webforensicpage/actions/workflows/tests.yml"><img src="https://github.com/fabiocarlettiryuw/webforensicpage/actions/workflows/tests.yml/badge.svg" alt="test"></a>
  <a href="https://github.com/fabiocarlettiryuw/webforensicpage/actions/workflows/build-windows.yml"><img src="https://github.com/fabiocarlettiryuw/webforensicpage/actions/workflows/build-windows.yml/badge.svg" alt="build windows"></a>
  <img src="https://img.shields.io/badge/python-3.10%2B-blue" alt="python">
  <img src="https://img.shields.io/badge/licenza-MIT-green" alt="licenza">
  <img src="https://img.shields.io/badge/RFC-3161-orange" alt="rfc3161">
</p>

# WebForensicPage

**Acquisizione forense di pagine web con impronta crittografica e marca temporale verificabile.**

Dato un URL — HTML statico, PHP, framework JavaScript, non fa differenza: al
client arriva comunque una risposta HTTP — WebForensicPage produce un pacchetto
sigillato che dimostra **cosa** c'era a quell'indirizzo e **da quando** esiste
quella copia, in modo che un terzo possa verificarlo in autonomia anche anni
dopo, senza fidarsi di chi ha eseguito l'acquisizione.

```
webforensicpage capture https://esempio.it/pagina.php -o ./acquisizioni
webforensicpage verify  ./acquisizioni/20261215T173000Z_esempio.it
```

```
========================================================================
ESITO: INTEGRO
Il contenuto acquisito esisteva gia' al 2026-12-15T17:30:12+00:00
========================================================================
```

## Perche' uno screenshot non basta

Un'immagine di una pagina dimostra solo che qualcuno ha prodotto quell'immagine.
Non dice da quale indirizzo IP provenisse il contenuto, non dice quando e' stata
creata, e chiunque puo' modificarla senza lasciare traccia. Il valore probatorio
di un'acquisizione web si regge su quattro elementi, e WebForensicPage li produce
tutti in un solo passaggio:

| Elemento | Cosa dimostra | Dove finisce nel pacchetto |
| --- | --- | --- |
| **Contenuto integrale** | cosa c'era davvero, non solo cio' che si vedeva | `raw/`, `rendered/`, `archive.warc.gz` |
| **Provenienza** | che quel contenuto veniva da quel server | `context.json` (DNS, IP, TLS, WHOIS) |
| **Integrita'** | che nulla e' stato toccato dopo l'acquisizione | `manifest.json` (hash + radice di Merkle) |
| **Data certa** | che il pacchetto esisteva gia' a quella data | `timestamps/*.tsr` (RFC 3161) |

## Cosa contiene un pacchetto

```
20261215T173000Z_esempio.it/
├── manifest.json              impronte di ogni file + radice di Merkle  <- e' questo che viene marcato
├── manifest.sealed.json       riferimenti alle marche temporali ottenute
├── chain-of-custody.json      catena di custodia, ogni evento concatenato per hash
├── context.json               DNS, IP, certificato TLS, WHOIS, scarto NTP dell'orologio
├── raw/
│   ├── response.body          risposta HTTP come servita dal server, byte per byte
│   └── http.json              header, catena di redirect, codice di stato
├── rendered/
│   ├── dom.html               DOM dopo l'esecuzione del JavaScript
│   ├── text.txt               solo testo visibile
│   ├── screenshot.png         schermata a pagina intera
│   ├── page.pdf               stampa PDF della pagina
│   ├── traffic.har            intero traffico di rete della sessione
│   ├── archive.warc.gz        archivio WARC 1.1, rinavigabile con replayweb.page
│   └── resources/             ogni risorsa scaricata, con la sua impronta
├── timestamps/
│   ├── digicert.tsr           token RFC 3161
│   ├── sectigo.tsr            seconda autorita', indipendente dalla prima
│   └── manifest.json.ots      ancoraggio su Bitcoin (opzionale)
├── relazione-tecnica.md
└── relazione-tecnica.pdf      relazione leggibile da un avvocato o da un giudice
```

### Come funziona il sigillo

1. ogni file riceve tre impronte indipendenti: **SHA-256**, **SHA3-512**, **BLAKE2b**;
2. le impronte confluiscono in un **albero di Merkle** con prefissi di dominio
   (RFC 6962), la cui radice riassume l'intero pacchetto;
3. la radice entra nel `manifest.json`, serializzato in forma canonica
   (chiavi ordinate, nessuno spazio): la sua impronta e' riproducibile bit per bit;
4. quell'impronta — e nient'altro — viene inviata alle **TSA**: il contenuto
   acquisito non lascia mai la macchina dell'operatore.

Cambiare un byte di un file cambia la radice di Merkle, quindi l'impronta del
manifesto, quindi la marca non corrisponde piu'. L'alterazione diventa
dimostrabile, non solo sospettabile.

## Installazione

### Ubuntu LTS — blocco pronto da incollare via SSH

```bash
git clone https://github.com/fabiocarlettiryuw/WebForensicPage.git
cd WebForensicPage
bash scripts/setup-ubuntu.sh
source .venv/bin/activate
webforensicpage --version && webforensicpage tsa-list
```

Lo script installa i pacchetti di sistema, crea l'ambiente virtuale, scarica
Chromium, installa il client OpenTimestamps se disponibile ed esegue lint e test.
Il comando ha anche la forma breve `wfp`.

### Windows 11 — eseguibile, nessuna installazione

Si scarica dalla pagina [Releases](https://github.com/fabiocarlettiryuw/webforensicpage/releases):

| File | Uso |
| --- | --- |
| `webforensicpage.exe` | riga di comando, per script e acquisizioni in serie |
| `webforensicpage-gui.exe` | finestra: si incolla l'URL, si sceglie la cartella, si preme Acquisisci |
| `SHA256SUMS.txt` | impronte dei due eseguibili, da verificare prima dell'uso |

```powershell
# verifica dell'eseguibile scaricato
Get-FileHash .\webforensicpage.exe -Algorithm SHA256

# acquisizione
.\webforensicpage.exe capture https://esempio.it/pagina.php -o C:\Acquisizioni
```

Su Windows 11 l'eseguibile usa di default il motore Chromium di **Edge**, gia'
presente nel sistema: nessun download al primo avvio. Per un ambiente piu'
controllato (versione nota, nessun profilo utente, nessuna estensione) si passa
al Chromium isolato di Playwright con `--browser-channel ""`.

Per compilare l'exe in proprio: [`packaging/README.md`](packaging/README.md).

## Uso

```bash
# acquisizione completa con due autorita' indipendenti e ancoraggio su Bitcoin
webforensicpage capture https://esempio.it -o ./acquisizioni \
  --operator "Fabio Carletti" --case "CTP 114/2026" \
  --tsa digicert --tsa sectigo --ots

# marca temporale qualificata presso il proprio QTSP
webforensicpage capture https://esempio.it \
  --tsa https://tsa.qtsp.example/rfc3161 --tsa-user UTENTE --tsa-password SEGRETO

# solo risposta HTTP, senza browser: utile su server headless o endpoint API
webforensicpage capture https://esempio.it/api/stato --no-render

# acquisizione con video della sessione e traceroute verso l'host
webforensicpage capture https://esempio.it --video --traceroute

# sorveglianza di una pagina che potrebbe essere modificata o rimossa
webforensicpage monitor https://esempio.it/post-contestato \
  -o ./sorveglianza --interval 1h --stamp variazioni --case "CTP 114/2026"

# stato della sorveglianza, senza interromperla
webforensicpage monitor https://esempio.it -o ./sorveglianza --status

# verifica, anche su un'altra macchina e a distanza di anni
webforensicpage verify ./acquisizioni/20261215T173000Z_esempio.it --ca-file radice-tsa.pem

# esame di un singolo token
webforensicpage inspect ./acquisizioni/.../timestamps/digicert.tsr --digest <impronta>
```

### Verifica con i soli strumenti di sistema

Il pacchetto non dipende da WebForensicPage per essere verificato: chiunque, con
`openssl` e `sha256sum`, ottiene lo stesso risultato.

```bash
cd 20261215T173000Z_esempio.it
sha256sum manifest.json                      # impronta del manifesto
openssl ts -verify -in timestamps/digicert.tsr -token_in \
  -digest $(sha256sum manifest.json | cut -d' ' -f1) \
  -CAfile radice-tsa.pem
```

Questa e' la proprieta' che conta in perizia: la verifica non richiede di
fidarsi dello strumento che ha acquisito.

## Sorveglianza di una pagina nel tempo

Quando il contenuto contestato puo' essere modificato o rimosso, `monitor`
riacquisisce la pagina a intervalli regolari e documenta **quando** e' cambiata:

```
sorveglianza/
├── monitor.json              stato: intervallo, controlli eseguiti, variazioni
├── monitor-log.jsonl         una riga per controllo, con le impronte di contenuto
├── variazioni/
│   └── 20261216T0930Z_....diff   differenze testuali fra due acquisizioni consecutive
└── 2026...Z_esempio.it/      un pacchetto sigillato completo per ogni controllo
```

Il confronto non usa la radice di Merkle, che cambia a ogni acquisizione per via
di orari, cookie e identificativi di sessione: usa un'impronta calcolata sui soli
artefatti sostanziali (testo visibile, DOM, corpo della risposta). Lo screenshot
viene impresso ma tenuto fuori dal confronto, perche' animazioni e pubblicita' lo
cambiano a ogni caricamento senza che il contenuto sia variato.

Con `--stamp variazioni` la marca temporale viene richiesta solo al primo
controllo e a quelli in cui il contenuto e' cambiato: utile quando le marche sono
a consumo presso un QTSP. Nessuna acquisizione sovrascrive mai la precedente,
nemmeno quando due controlli cadono nello stesso secondo.

## Marche temporali: cosa sceglie l'operatore

| Opzione | Costo | Valore |
| --- | --- | --- |
| TSA pubbliche (`digicert`, `sectigo`, `certum`, `apple`...) | gratuite | marca RFC 3161 tecnicamente valida, **non** qualificata eIDAS |
| QTSP (Aruba, Actalis, InfoCert, Namirial, Certum...) | a consumo | marca **qualificata**: presunzione legale di data e ora ai sensi dell'art. 41 del Reg. UE 910/2014 |
| OpenTimestamps | gratuito | ancoraggio su Bitcoin, non dipende da alcuna autorita', verificabile a tempo indefinito |

La combinazione consigliata per un'acquisizione destinata a un giudizio: **una
marca qualificata** da QTSP, **una pubblica** come ridondanza e **OpenTimestamps**
come ancoraggio che sopravvive alla cessazione di qualunque autorita'.

`webforensicpage tsa-list` elenca gli endpoint preconfigurati.

## Riferimenti metodologici

La metodologia, gli standard applicati e i limiti dichiarati sono documentati in
[`docs/metodologia.md`](docs/metodologia.md): ISO/IEC 27037, 27041, 27042 e
27043, ISO 28500 (WARC), RFC 3161, RFC 6962, Regolamento UE 910/2014 (eIDAS) e
L. 48/2008 di ratifica della Convenzione di Budapest.

## Limiti dichiarati

Uno strumento forense serio dichiara cosa **non** dimostra:

- l'acquisizione fotografa la risorsa **come servita a quel client, da quella
  rete, in quel momento**: contenuti personalizzati per area geografica,
  sessione o profilazione possono differire per altri utenti;
- la marca temporale attesta la data di esistenza del pacchetto, **non la
  veridicita' del contenuto** della pagina;
- senza marca qualificata eIDAS la data e' tecnicamente solida ma non gode della
  presunzione legale riservata ai prestatori qualificati;
- l'orologio della macchina che acquisisce e' documentato con lo scarto rilevato
  rispetto a NTP, ma **non fa fede**: fa fede solo l'ora della TSA.

## Uso lecito

Lo strumento acquisisce contenuti **pubblicamente accessibili** o ai quali
l'operatore ha diritto di accedere. L'acquisizione di aree riservate richiede un
titolo: incarico del titolare, mandato difensivo, provvedimento dell'autorita'.
L'uso dello strumento non attribuisce alcun diritto di accesso.

## Contributi

Segnalazioni e proposte sono benvenute tramite
[issue](https://github.com/fabiocarlettiryuw/webforensicpage/issues). Prima di una
pull request: `ruff check webforensicpage tests && pytest -v`.

## Autore

Realizzato da **Fabio Carletti** aka *Ryuw* — [github.com/fabiocarlettiryuw](https://github.com/fabiocarlettiryuw)

## Licenza

[MIT](LICENSE).
