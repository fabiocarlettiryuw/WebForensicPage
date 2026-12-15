<p align="center">
  <img src="assets/banner.png" alt="WebForensicPage" width="860">
</p>

<p align="center">
  <a href="https://github.com/fabiocarlettiryuw/WebForensicPage/actions/workflows/tests.yml"><img src="https://github.com/fabiocarlettiryuw/WebForensicPage/actions/workflows/tests.yml/badge.svg" alt="test"></a>
  <a href="https://github.com/fabiocarlettiryuw/WebForensicPage/actions/workflows/build-windows.yml"><img src="https://github.com/fabiocarlettiryuw/WebForensicPage/actions/workflows/build-windows.yml/badge.svg" alt="build windows"></a>
  <img src="https://img.shields.io/badge/python-3.10%2B-blue" alt="python">
  <img src="https://img.shields.io/badge/licenza-MIT-green" alt="licenza">
  <img src="https://img.shields.io/badge/RFC-3161-orange" alt="rfc3161">
</p>

# WebForensicPage

**Tool gratuito e multipiattaforma per l'acquisizione forense di pagine web e
chat, a supporto del consulente tecnico di parte.**

*Ideato e realizzato da **Fabio Carletti** aka **Ryuw**.*

*Read this page in [English](README.en.md).*

## L'informatica forense e la prova volatile

L'informatica forense si occupa di individuare, acquisire, conservare,
analizzare e presentare dati digitali in modo che reggano in un procedimento.
Il principio che la governa e' uno solo: chi esamina la prova dopo di te deve
poter ripetere i tuoi passaggi e ottenere lo stesso risultato. Se non e'
ripetibile, non e' prova: e' un'affermazione.

Oggi gran parte delle condotte che finiscono davanti a un giudice non lascia
tracce su un disco sequestrato, ma su una pagina. Diffamazioni in un post o in
un commento, recensioni false, molestie in un gruppo, minacce in una chat,
contenuti che violano la riservatezza, pubblicazioni che un interessato ha
diritto di veder rimosse: tutto accade su blog, social network, forum,
marketplace e servizi di messaggistica. E tutto, su quelle piattaforme, puo'
sparire in pochi secondi. Un post si cancella, un profilo si rende privato, un
messaggio si ritira per tutti, una pagina si aggiorna e la versione contestata
non esiste piu'.

Qui sta il problema pratico di chi assiste la parte lesa: **la prova e'
volatile e appartiene a un terzo**. Lo screenshot che il cliente porta allo
studio dimostra soltanto che qualcuno ha prodotto quell'immagine; non dice da
quale server arrivasse il contenuto, non dice quando e' stato raccolto, e
chiunque puo' modificarlo senza lasciare traccia. Una fotografia dello schermo
e' contestabile ex art. 2712 c.c. con un semplice disconoscimento.

## Che cosa fa WebForensicPage

Fissa il contenuto *prima* che sparisca, in un pacchetto che un terzo puo'
verificare da solo, anche anni dopo e senza fidarsi di chi lo ha prodotto: il
contenuto integrale, i dati che ne dimostrano la provenienza, un'impronta
crittografica che rende rilevabile qualunque alterazione e una marca temporale
che fissa la data.

Nasce per il lavoro del consulente tecnico di parte e per gli ambiti in cui la
tempestivita' dell'acquisizione decide l'esito:

| Ambito | Cosa serve fissare |
| --- | --- |
| **Diffamazione online** | il post, il commento, la recensione e il profilo che li ha pubblicati, prima della cancellazione |
| **Diritto all'oblio** | lo stato della pagina e dei risultati di ricerca al momento della richiesta di deindicizzazione, e la prova della permanenza dopo la diffida |
| **Web reputation** | recensioni false o seriali, campagne denigratorie, contenuti ripubblicati su piu' domini |
| **Stalking e molestie** | messaggi, chat di gruppo, profili creati per molestare, nella loro successione temporale |
| **Violazione di marchi e diritto d'autore** | contenuti copiati, siti clone, uso illecito di segni distintivi |
| **Concorrenza sleale** | listini, claim pubblicitari, condizioni contrattuali pubblicate e poi modificate |
| **Inadempimenti documentati online** | condizioni di vendita, disponibilita', prezzi al momento dell'ordine |
| **Trattamenti illeciti di dati** | pubblicazione di dati personali, cookie e tracciatori attivi, informative effettivamente esposte |

Lo strumento e' **gratuito, open source (MIT) e multipiattaforma**: gira su
GNU/Linux, macOS e Windows 11, da riga di comando, da interfaccia grafica o
come eseguibile autonomo che non richiede installazione.

Non sostituisce il consulente e non emette giudizi: gli mette in mano un
reperto difendibile e una relazione tecnica che documenta come e' stato
formato, lasciando a lui la valutazione.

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

Si scarica dalla pagina [Releases](https://github.com/fabiocarlettiryuw/WebForensicPage/releases):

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

# chat o area riservata, con il profilo autenticato creato in precedenza
webforensicpage capture https://web.whatsapp.com --profilo cliente-rossi \
  -o ~/acquisizioni --case "CTP 114/2026"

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

## Acquisizione di chat e aree riservate

Chat e bacheche private sono pagine web come le altre, ma stanno dietro
autenticazione: un browser headless appena avviato vedrebbe solo la schermata
di accesso. Per questo l'accesso si fa una volta sola, a mano, e la sessione
resta in un profilo riusabile:

```bash
# una tantum: si apre il browser, ci si autentica, si preme INVIO nel terminale
webforensicpage login https://web.whatsapp.com --profilo cliente-rossi

# da qui in poi le acquisizioni girano headless, con quella sessione
webforensicpage capture https://web.whatsapp.com --profilo cliente-rossi \
  -o ~/acquisizioni --operator "Nome Cognome" --case "CTP 114/2026"

webforensicpage profili                       # elenco dei profili salvati
webforensicpage profili --elimina cliente-rossi
```

Il comando `login` richiede un ambiente grafico: da SSH si usa l'inoltro X11
(`ssh -X utente@host`), oppure lo si lancia dalla sessione grafica della
macchina. Le acquisizioni successive non ne hanno bisogno.

Funziona con qualunque servizio basato su web: WhatsApp Web, Telegram Web,
Messenger, l'area messaggi dei social e dei marketplace, webmail, portali
riservati. Non accede invece ai database locali delle app installate su
telefono: l'estrazione da dispositivo mobile e' un'altra attivita', con altri
strumenti e altre cautele.

### Cautele, che qui contano quanto il codice

- **Il profilo contiene i cookie di sessione** dell'utenza usata. Va trattato
  come materiale riservato, conservato cifrato ed eliminato a incarico
  concluso con `profili --elimina`.
- **L'accesso deve essere legittimo.** La prassi difendibile e' che sia il
  cliente stesso ad autenticarsi al proprio account, alla presenza del
  consulente, dandone atto nel verbale. Usare credenziali altrui, anche se
  fornite dal cliente, puo' integrare accesso abusivo a sistema informatico
  (art. 615-ter c.p.).
- **Il manifesto registra che l'acquisizione e' avvenuta con sessione
  autenticata**, e la relazione lo riporta: e' un fatto da dichiarare, perche'
  quel contenuto era visibile a quell'utenza e non necessariamente al pubblico.
- **La chat documenta la conversazione come appare a quel capo del dialogo.**
  Non prova chi fisicamente abbia digitato dall'altra parte: quello e' un
  accertamento ulteriore, che di norma passa dai dati del gestore.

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
  rispetto a NTP, ma **non fa fede**: fa fede solo l'ora della TSA;
- l'acquisizione di una chat documenta **la conversazione come appare a quel capo
  del dialogo**, non l'identita' di chi scriveva dall'altra parte.

## Uso lecito

Lo strumento acquisisce contenuti **pubblicamente accessibili** o ai quali
l'operatore ha diritto di accedere. L'acquisizione di aree riservate richiede un
titolo: incarico del titolare, mandato difensivo, provvedimento dell'autorita'.
L'uso dello strumento non attribuisce alcun diritto di accesso.

## Contributi

Segnalazioni e proposte sono benvenute tramite
[issue](https://github.com/fabiocarlettiryuw/WebForensicPage/issues). Prima di una
pull request: `ruff check webforensicpage tests && pytest -v`.

## Autore

Realizzato da **Fabio Carletti** aka *Ryuw* — [github.com/fabiocarlettiryuw](https://github.com/fabiocarlettiryuw)

## Licenza

[MIT](LICENSE).
