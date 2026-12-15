# Changelog

Il formato segue [Keep a Changelog](https://keepachangelog.com/it/1.1.0/);
la numerazione segue [SemVer](https://semver.org/lang/it/).

## [0.1.0] - 2026-12-15

Prima versione pubblica.

### Aggiunto
- Acquisizione in due viste: risposta HTTP grezza e pagina renderizzata
  (DOM, testo, screenshot a pagina intera, PDF, HAR, risorse, video opzionale).
- Archivio WARC 1.1 del traffico registrato, rinavigabile con pywb o
  replayweb.page.
- Dati di provenienza: record DNS con flag DNSSEC, indirizzi IP e reverse,
  certificato TLS con impronta, WHOIS grezzo, traceroute opzionale, scarto
  dell'orologio locale rispetto a NTP.
- Sigillo crittografico: SHA-256, SHA3-512 e BLAKE2b su ogni file, albero di
  Merkle con prefissi di dominio (RFC 6962), manifesto in JSON canonico.
- Marca temporale RFC 3161 verso piu' autorita' indipendenti, con nonce contro
  il replay; supporto a TSA autenticate (QTSP) tramite utenza e password.
- Verifica completa del token in Python (struttura ASN.1, messageImprint,
  attributi firmati, firma della TSA) e della catena di fiducia tramite openssl.
- Ancoraggio opzionale su blockchain Bitcoin via OpenTimestamps.
- Catena di custodia con voci concatenate per impronta.
- Comando `verify` che ricalcola tutto e distingue reperti, documenti derivati
  e file estranei al manifesto.
- Relazione tecnica in Markdown e PDF, con limiti dichiarati.
- Comandi `login` e `profili`: profili di browser persistenti per acquisire
  chat e aree riservate dietro autenticazione; la sessione usata viene annotata
  nel manifesto e riportata nella relazione.
- Comando `monitor`: riacquisizione a intervalli, confronto per impronta di
  contenuto, diff testuale delle variazioni, marcatura a ogni controllo oppure
  solo sulle variazioni; nessun pacchetto sovrascrive il precedente.
- Interfaccia grafica Tkinter e build Windows (`webforensicpage.exe`,
  `webforensicpage-gui.exe`) tramite PyInstaller e GitHub Actions.
