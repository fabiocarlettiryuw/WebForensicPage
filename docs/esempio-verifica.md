# Esempio di verifica di un pacchetto

Sessione reale, dall'acquisizione alla verifica su un'altra macchina.

## 1. Acquisizione

```bash
webforensicpage capture https://esempio.it/comunicato.php \
  -o ~/acquisizioni \
  --operator "Fabio Carletti" \
  --case "CTP 114/2026" \
  --tsa digicert --tsa sectigo \
  --ots
```

```
Pacchetto: /home/fabio/acquisizioni/20261215T173012Z_esempio.it
Raccolta dati di rete (DNS, TLS, WHOIS, riferimento orario)...
Acquisizione della risposta HTTP grezza...
  HTTP 200 (48213 byte)
Apertura della pagina nel browser e acquisizione degli artefatti...
  DOM 61904 byte, 37 risorse, screenshot e PDF
  WARC con 37 record
Calcolo delle impronte e costruzione del manifesto...
  Radice di Merkle : 9f2c...  (32 byte)
  Impronta manifesto: 4a7b...
Richiesta marca temporale a 2 autorita'...
  digicert: 2026-12-15T17:30:41+00:00
  sectigo : 2026-12-15T17:30:43+00:00
Ancoraggio su blockchain Bitcoin (OpenTimestamps)...
  prova .ots creata (verificabile dopo la conferma del blocco)
Redazione della relazione tecnica...
```

## 2. Consegna

Il pacchetto si consegna **per intero**, come cartella o archivio non compresso
in modo distruttivo. Se si consegna uno zip, l'impronta dello zip va calcolata e
comunicata a parte: il destinatario estrae e verifica la cartella, non lo zip.

```bash
cd ~/acquisizioni
tar -czf CTP-114-2026.tar.gz 20261215T173012Z_esempio.it
sha256sum CTP-114-2026.tar.gz | tee CTP-114-2026.tar.gz.sha256
```

## 3. Verifica da parte del destinatario

```bash
tar -xzf CTP-114-2026.tar.gz
webforensicpage verify 20261215T173012Z_esempio.it
```

```
========================================================================
VERIFICA PACCHETTO: 20261215T173012Z_esempio.it
========================================================================
Acquisizione   : 7c1f9e0a-3b44-4b8e-9b2c-6f0a1d2e3f40
URL            : https://esempio.it/comunicato.php
Creato il      : 2026-12-15T17:30:38+00:00
Impronta mnfst : 4a7b...

CONTROLLI
  [OK] manifesto              OK
  [OK] impronte file          OK: 44 file verificati
  [OK] radice merkle          OK
  [OK] corrispondenza sigillo OK
  [OK] marche temporali       OK: 2/2 marche valide
  [OK] catena custodia        OK: 7 eventi concatenati

MARCHE TEMPORALI
  digicert.tsr: valida
    emessa il : 2026-12-15T17:30:41+00:00
    autorita' : CN=DigiCert Timestamp ...
    parsing                  OK
    message_imprint          OK
    certificato_firmatario   OK
    attributi_firmati        OK
    firma_tsa                OK
    trust_anchor             NON VERIFICATO: nessun CA file fornito

========================================================================
ESITO: INTEGRO
Il contenuto acquisito esisteva gia' al 2026-12-15T17:30:41+00:00
========================================================================
```

Per chiudere anche la catena di fiducia serve il certificato radice della TSA:

```bash
# estrazione dei certificati contenuti nel token
openssl pkcs7 -inform DER -in timestamps/digicert.tsr -print_certs -out certs.pem
# la radice si scarica dal sito della TSA e si confronta con l'emittente
webforensicpage verify 20261215T173012Z_esempio.it --ca-file digicert-root.pem
```

## 4. Aggiornamento della prova OpenTimestamps

Alcune ore dopo l'acquisizione, quando il blocco Bitcoin e' confermato:

```bash
ots upgrade 20261215T173012Z_esempio.it/timestamps/manifest.json.ots
webforensicpage verify 20261215T173012Z_esempio.it --ots
```

L'aggiornamento modifica **solo** il file `.ots`, che non rientra nel manifesto
proprio per questo motivo: la prova su blockchain puo' maturare senza invalidare
il sigillo del pacchetto.
