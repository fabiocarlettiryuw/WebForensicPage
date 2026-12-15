#!/usr/bin/env bash
# Installazione di WebForensicPage su Ubuntu LTS (22.04 / 24.04).
# Uso:  bash scripts/setup-ubuntu.sh
set -euo pipefail

VERDE="\033[0;32m"; GIALLO="\033[0;33m"; NIENTE="\033[0m"
info() { printf "${VERDE}==>${NIENTE} %s\n" "$1"; }
nota() { printf "${GIALLO}    %s${NIENTE}\n" "$1"; }

RADICE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$RADICE"

info "Pacchetti di sistema"
sudo apt-get update -qq
sudo apt-get install -y --no-install-recommends \
    python3 python3-venv python3-pip openssl whois dnsutils traceroute git ca-certificates

info "Ambiente virtuale in $RADICE/.venv"
python3 -m venv .venv
# shellcheck disable=SC1091
source .venv/bin/activate
python -m pip install --upgrade pip wheel >/dev/null

info "Dipendenze Python"
pip install -e ".[dev]"

info "Browser Chromium per l'acquisizione renderizzata"
if ! playwright install --with-deps chromium; then
    nota "Installazione del browser non riuscita."
    nota "Si puo' comunque acquisire con --no-render (sola risposta HTTP)."
fi

info "Ancoraggio su blockchain (opzionale)"
pip install opentimestamps-client >/dev/null 2>&1 \
    && info "client ots installato" \
    || nota "client ots non installato: l'opzione --ots restera' disattivata"

info "Prove di funzionamento"
ruff check webforensicpage tests
pytest -q

info "Installazione completata"
echo
echo "  source $RADICE/.venv/bin/activate"
echo "  webforensicpage --version"
echo "  webforensicpage tsa-list"
echo "  webforensicpage capture https://esempio.it -o ~/progetti/acquisizioni"
echo
