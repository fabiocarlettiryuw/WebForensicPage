# Materiali grafici

Quattro proposte per l'intestazione del README. Il file `banner.png` e' quello
attualmente in uso: per cambiarlo basta copiarvi sopra la variante preferita.

| File | Stile | Quando funziona meglio |
| --- | --- | --- |
| `banner-a-sigillo.png` | scuro tecnico, albero di Merkle nell'esagono | progetto di sicurezza, taglio ingegneristico |
| `banner-b-blueprint.png` | chiaro su carta, schema del flusso | pubblico misto: avvocati, consulenti, clienti |
| `banner-c-terminale.png` | finestra di terminale con l'esito della verifica | pubblico tecnico, mostra subito cosa fa |
| `banner-d-sigillo-ceralacca.png` | scuro elegante con sigillo di ceralacca, firma dell'autore | **in uso**: taglio peritale e giuridico |

```bash
cp assets/banner-c-terminale.png assets/banner.png   # per cambiare intestazione
```

`logo.svg` e `logo.png` sono il marchio quadrato: servono per l'icona
dell'eseguibile Windows e per l'avatar dell'organizzazione GitHub.

```bash
# icona Windows a partire dal logo
magick assets/logo.png -resize 256x256 \
  -define icon:auto-resize=256,128,64,48,32,16 packaging/icon.ico
```

Tutti i file sono SVG originali: si modificano con un editor di testo, senza
dipendenze, e si rigenerano con `rsvg-convert -w 1600 <file>.svg -o <file>.png`.
