# Metodologia di acquisizione

Documento di riferimento per chi deve difendere in sede tecnica o giudiziale un
pacchetto prodotto con WebForensicPage. Descrive cosa viene acquisito, con quali
garanzie e con quali limiti.

## 1. Modello di riferimento

L'acquisizione segue il ciclo descritto dalla famiglia ISO/IEC per la prova
digitale:

| Standard | Oggetto | Applicazione in WebForensicPage |
| --- | --- | --- |
| ISO/IEC 27037 | identificazione, raccolta, acquisizione e conservazione | ordine delle operazioni, documentazione dell'ambiente, catena di custodia |
| ISO/IEC 27041 | idoneita' e adeguatezza del metodo | metodo ripetibile e verificabile da terzi con strumenti standard |
| ISO/IEC 27042 | analisi e interpretazione | relazione tecnica con limiti dichiarati |
| ISO/IEC 27043 | processo investigativo | tracciamento degli eventi dall'apertura alla chiusura |
| ISO 28500 | formato di archiviazione WARC | `rendered/archive.warc.gz`, rinavigabile |

Il contenuto web e' per natura **volatile e non ripetibile**: la stessa URL
interrogata un minuto dopo puo' restituire contenuti diversi. L'acquisizione e'
quindi un atto **irripetibile** nel senso tecnico del termine, e questo ha
conseguenze procedurali di cui tenere conto (in ambito penale, art. 360 c.p.p.
quando l'atto e' disposto dal pubblico ministero).

## 2. Ordine delle operazioni

L'ordine non e' arbitrario:

1. **apertura della catena di custodia** — prima di qualunque contatto con il
   bersaglio;
2. **dati di contesto** — DNS, risoluzione IP, certificato TLS, WHOIS, scarto
   dell'orologio locale rispetto a NTP. Vengono raccolti *prima* di scaricare la
   pagina, per fotografare la configurazione al momento dell'accesso;
3. **risposta HTTP grezza** — i byte come inviati dal server, senza esecuzione
   di codice lato client;
4. **pagina renderizzata** — DOM dopo l'esecuzione del JavaScript, screenshot a
   pagina intera, PDF, HAR, WARC, ogni risorsa con la sua impronta;
5. **sigillo** — impronte, albero di Merkle, manifesto canonico;
6. **marca temporale** — per ultima, quando il pacchetto non cambia piu': cosi'
   la marca copre l'intero reperto e non una sua versione parziale;
7. **relazione e chiusura della catena**.

### Perche' due viste della stessa pagina

La risposta grezza (`raw/`) e il DOM renderizzato (`rendered/dom.html`) sono
diversi, e la differenza e' informativa: il primo e' cio' che il server ha
inviato, il secondo e' cio' che l'utente ha visto. Un contenuto iniettato via
JavaScript da terze parti compare solo nel secondo; un contenuto nascosto via
CSS compare in entrambi ma non nello screenshot. La presenza di tutte e tre le
viste permette al consulente di parte avversa di controllare, e all'operatore di
rispondere.

## 3. Integrita'

### Impronte multiple

Ogni file riceve SHA-256, SHA3-512 e BLAKE2b. Tre famiglie costruttive diverse
(Merkle-Damgard, Keccak, BLAKE): l'indebolimento futuro di una non trascina le
altre. SHA-256 resta l'algoritmo di riferimento perche' e' quello previsto da
RFC 3161 per il `messageImprint` e quello atteso dalla prassi peritale.

### Albero di Merkle

Le impronte dei singoli file sono combinate in un albero di Merkle le cui foglie
hanno prefisso `0x00` e i cui nodi interni hanno prefisso `0x01`, secondo lo
schema di RFC 6962. I prefissi di dominio impediscono che un nodo interno possa
essere presentato come foglia (attacco di *second preimage* sugli alberi di
Merkle privi di separazione).

La radice e' un valore unico di 32 byte che riassume l'intero pacchetto: nome dei
file compreso, perche' la foglia impronta `percorso:hash` e non il solo hash. Un
file rinominato cambia la radice.

### Manifesto canonico

Il manifesto e' serializzato in JSON con chiavi ordinate, senza spazi, in UTF-8:
la stessa struttura logica produce sempre la stessa sequenza di byte, su
qualunque macchina e con qualunque versione di Python. E' questa proprieta' che
rende l'impronta del manifesto riproducibile da un terzo.

## 4. Data certa

### RFC 3161

Alla TSA viene inviata **solo l'impronta** del manifesto: il contenuto acquisito
non lascia la macchina dell'operatore, il che evita problemi di riservatezza
quando si acquisiscono dati personali o materiale coperto da segreto.

La richiesta include un `nonce` casuale a 128 bit; la risposta viene scartata se
il nonce non torna identico, il che esclude il riuso di un token preesistente.

Il token restituito e' una struttura CMS SignedData contenente il `TSTInfo` con
l'impronta e il `genTime` firmati. La verifica, implementata in
`webforensicpage/tsa.py`, controlla nell'ordine:

1. integrita' strutturale ASN.1 del token;
2. corrispondenza tra `messageImprint` e impronta ricalcolata del manifesto;
3. presenza nel token del certificato del firmatario;
4. corrispondenza dell'attributo firmato `message-digest` con il `TSTInfo`
   incapsulato;
5. validita' della firma della TSA sugli attributi firmati;
6. risalita della catena di certificati fino a una radice fidata — **solo se**
   viene fornito un CA file: in sua assenza la verifica riporta esplicitamente
   `trust_anchor: NON VERIFICATO`, senza spacciare per verificato cio' che non
   lo e'.

### Qualificata o no

Il Regolamento (UE) 910/2014 distingue la marca temporale elettronica
**semplice** da quella **qualificata**. Solo la seconda, emessa da un prestatore
qualificato (QTSP) iscritto nella Trusted List nazionale, gode della presunzione
di accuratezza della data e dell'ora prevista dall'art. 41 del Regolamento.

Le TSA pubbliche gratuite preconfigurate in WebForensicPage — DigiCert, Sectigo,
Certum, Apple, Entrust, GlobalSign — emettono marche RFC 3161 tecnicamente
ineccepibili ma **non qualificate**: diverse di queste societa' sono QTSP, ma
l'endpoint gratuito firma con un'unita' diversa da quella qualificata. Per
un'acquisizione destinata a un giudizio civile o penale conviene quindi usare
l'endpoint del proprio QTSP tramite `--tsa <url> --tsa-user <utente>`.

La verifica dello stato qualificato di un endpoint si fa confrontando il
certificato firmatario del token con la Trusted List europea
(`https://eidas.ec.europa.eu/efda/tl-browser/`): il campo `certificate_chain`
restituito da `webforensicpage inspect` riporta soggetto, emittente e numero di serie
necessari al confronto.

### Ancoraggio su blockchain

OpenTimestamps (opzione `--ots`) aggrega l'impronta in un albero di Merkle e ne
scrive la radice in una transazione Bitcoin. L'ancoraggio non dipende da alcuna
autorita' e resta verificabile anche a distanza di decenni, ma:

- diventa verificabile solo dopo la conferma del blocco (ore, non secondi): il
  file `.ots` va aggiornato con `ots upgrade` prima del deposito;
- dimostra che il dato **esisteva prima** di quel blocco, con la granularita'
  del blocco stesso, non un istante preciso;
- non gode di alcun riconoscimento normativo in sede eIDAS.

Va usato come ridondanza, non come sostituto.

## 5. Catena di custodia

Il file `chain-of-custody.json` registra ogni evento dell'acquisizione con
attore, momento e dettagli. Ogni voce contiene l'impronta della voce precedente:
la rimozione o l'alterazione di un passaggio intermedio rende la catena
incoerente e viene segnalata dalla verifica. Non impedisce la manomissione
dell'intero file — nulla puo' farlo, su un file in chiaro — ma impedisce la
manomissione *selettiva*, che e' lo scenario realistico.

## 6. Quadro normativo italiano

- **L. 48/2008**, di ratifica della Convenzione di Budapest sul cybercrime, ha
  introdotto nel codice di procedura penale l'obbligo di adottare misure tecniche
  dirette ad assicurare la conservazione dei dati originali e a impedirne
  l'alterazione (artt. 244, 247, 352, 354 c.p.p.);
- **art. 2712 c.c.**: le riproduzioni informatiche formano piena prova dei fatti
  rappresentati se colui contro il quale sono prodotte non ne disconosce la
  conformita'. Un disconoscimento generico e' piu' difficile da sostenere di
  fronte a un pacchetto con impronte, data certa e catena di custodia
  documentate;
- **art. 20 CAD** (d.lgs. 82/2005) e **art. 41 Reg. UE 910/2014** per il valore
  della marca temporale qualificata;
- **GDPR**: l'acquisizione di pagine contenenti dati personali costituisce
  trattamento. La base giuridica tipica e' l'art. 6(1)(f) oppure l'esercizio del
  diritto di difesa ex art. 9(2)(f) per le categorie particolari. Il pacchetto va
  conservato con misure adeguate e per il tempo necessario alla finalita'
  difensiva.

## 7. Limiti dichiarati

| Limite | Conseguenza pratica |
| --- | --- |
| Contenuto personalizzato | la copia vale per quel client, quella rete, quel momento; va dichiarato se la pagina e' notoriamente personalizzata |
| Nessuna prova di veridicita' | la marca data la copia, non certifica che quanto scritto nella pagina sia vero |
| Orologio locale | documentato con lo scarto NTP, ma non fa fede: fa fede l'ora della TSA |
| Marca non qualificata | validita' tecnica piena, nessuna presunzione legale |
| Contenuto dietro autenticazione | acquisibile solo con titolo legittimo; le credenziali usate vanno documentate nella relazione |
| Risorse oltre 25 MB | non salvate nel pacchetto, ma elencate nel manifesto con l'indicazione dello scarto |

## 8. Ripetibilita' della verifica

La verifica non richiede WebForensicPage. Con `openssl` e `sha256sum`:

```bash
sha256sum manifest.json
openssl ts -verify -in timestamps/<tsa>.tsr -token_in \
  -digest <impronta-del-manifesto> -CAfile <radice-della-tsa>.pem
```

e, per ricostruire la radice di Merkle, le funzioni in `webforensicpage/hashing.py`
sono circa settanta righe di Python riscrivibili in qualunque linguaggio. Questa
e' la differenza fra uno strumento forense e un servizio: il reperto sopravvive
allo strumento che lo ha prodotto.
