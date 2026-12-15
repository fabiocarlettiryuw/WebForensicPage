"""Profili di browser persistenti per l'acquisizione di aree autenticate.

Molto del contenuto che interessa una perizia non e' pubblico: una chat, un
gruppo chiuso, una bacheca visibile ai soli contatti, un'area riservata. Un
browser headless appena avviato vedrebbe soltanto la schermata di accesso.

Il profilo risolve il problema in due tempi: l'operatore esegue una volta
`login`, che apre il browser in modo visibile e gli lascia completare
l'autenticazione a mano, e da quel momento `capture --profilo <nome>` riusa
quella sessione.

ATTENZIONE, e vale quanto il codice: il profilo contiene i cookie di sessione
dell'utenza usata. Va trattato come materiale riservato, conservato cifrato e
distrutto a incarico concluso. L'accesso deve essere legittimo: tipicamente e'
il cliente stesso che si autentica al proprio account alla presenza del
consulente, e di questo si da' atto nel verbale di acquisizione.
"""
from __future__ import annotations

import os
import shutil
from datetime import datetime, timezone
from pathlib import Path

PROFILE_ENV = "WEBFORENSICPAGE_PROFILI"


def profile_root() -> Path:
    """Cartella che contiene tutti i profili dell'operatore."""
    personalizzata = os.environ.get(PROFILE_ENV)
    if personalizzata:
        return Path(personalizzata).expanduser()
    base = os.environ.get("XDG_CONFIG_HOME")
    if base:
        return Path(base).expanduser() / "webforensicpage" / "profili"
    if os.name == "nt":
        return Path(os.environ.get("LOCALAPPDATA", Path.home())) / "WebForensicPage" / "profili"
    return Path.home() / ".config" / "webforensicpage" / "profili"


def profile_path(name: str) -> Path:
    """Percorso di un singolo profilo, con il nome ripulito."""
    pulito = "".join(ch for ch in name if ch.isalnum() or ch in "-_.")
    if not pulito:
        raise ValueError("nome del profilo non valido")
    return profile_root() / pulito


def list_profiles() -> list[dict]:
    """Elenca i profili esistenti con data dell'ultimo utilizzo e dimensione."""
    radice = profile_root()
    if not radice.is_dir():
        return []
    profili = []
    for directory in sorted(radice.iterdir()):
        if not directory.is_dir():
            continue
        byte = sum(f.stat().st_size for f in directory.rglob("*") if f.is_file())
        profili.append({
            "nome": directory.name,
            "percorso": str(directory),
            "ultimo_uso": datetime.fromtimestamp(
                directory.stat().st_mtime, timezone.utc).isoformat(timespec="seconds"),
            "byte": byte,
        })
    return profili


def delete_profile(name: str) -> bool:
    """Elimina un profilo e con esso i cookie di sessione che contiene."""
    directory = profile_path(name)
    if not directory.is_dir():
        return False
    shutil.rmtree(directory)
    return True


def interactive_login(name: str, url: str, browser_channel: str | None = None,
                      timezone_id: str = "Europe/Rome", locale: str = "it-IT",
                      viewport: tuple = (1440, 900)) -> dict:
    """Apre il browser in modo visibile per l'autenticazione manuale.

    Al termine dell'accesso l'operatore preme INVIO nel terminale: il profilo
    viene chiuso e salvato su disco.
    """
    try:
        from playwright.sync_api import Error as PlaywrightError
        from playwright.sync_api import sync_playwright
    except ImportError as exc:  # pragma: no cover
        raise RuntimeError(
            "Playwright non installato: pip install playwright && "
            "playwright install chromium") from exc

    directory = profile_path(name)
    nuovo = not directory.is_dir()
    directory.mkdir(parents=True, exist_ok=True)

    launch_options = {"args": ["--disable-dev-shm-usage"]}
    if browser_channel:
        launch_options["channel"] = browser_channel

    with sync_playwright() as playwright:
        try:
            context = playwright.chromium.launch_persistent_context(
                str(directory), headless=False, viewport={"width": viewport[0],
                                                          "height": viewport[1]},
                locale=locale, timezone_id=timezone_id, **launch_options)
        except PlaywrightError as exc:
            raise RuntimeError(_messaggio_display(exc)) from exc

        page = context.pages[0] if context.pages else context.new_page()
        page.goto(url, wait_until="domcontentloaded", timeout=120000)
        print()
        print("  Il browser e' aperto. Completa l'accesso nella finestra,")
        print("  porta a schermo il contenuto da acquisire e torna qui.")
        print()
        try:
            input("  Premi INVIO per salvare il profilo e chiudere il browser... ")
        except (EOFError, KeyboardInterrupt):
            print("\n  Chiusura richiesta.")
        url_finale = page.url
        context.close()

    return {
        "profilo": name,
        "percorso": str(directory),
        "creato": nuovo,
        "url_iniziale": url,
        "url_finale": url_finale,
        "salvato_il": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }


def _messaggio_display(exc: Exception) -> str:
    """Spiega il caso piu' frequente: nessun display disponibile via SSH."""
    testo = str(exc).lower()
    if "display" in testo or "x server" in testo or "xvfb" in testo:
        return (
            "Impossibile aprire il browser: non c'e' un display grafico.\n"
            "  Da SSH usa l'inoltro X11:   ssh -X utente@host\n"
            "  oppure esegui il comando direttamente sulla sessione grafica "
            "della macchina.\n"
            "  L'accesso va fatto a mano una sola volta: le acquisizioni "
            "successive girano headless."
        )
    return f"Avvio del browser non riuscito: {exc}"
