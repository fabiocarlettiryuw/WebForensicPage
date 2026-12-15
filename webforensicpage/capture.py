"""Acquisizione della pagina: risposta HTTP grezza, DOM renderizzato, risorse.

Si acquisiscono due viste complementari della stessa risorsa:

  * la risposta HTTP cosi' come inviata dal server (`raw/`), indipendente dal
    linguaggio lato server: che la pagina sia HTML statico, PHP, ASP o generata
    da un framework, al client arriva comunque una risposta HTTP;
  * la pagina come effettivamente resa dal browser (`rendered/`), con il DOM
    dopo l'esecuzione del JavaScript, lo screenshot a pagina intera, il PDF e
    l'intero traffico di rete in formato HAR e WARC.

La seconda vista e' quella che un giudice "vede"; la prima e' quella che un
consulente tecnico puo' confrontare byte per byte.
"""
from __future__ import annotations

import json
import mimetypes
import re
from datetime import datetime, timezone
from pathlib import Path

import requests

from .hashing import hash_bytes, hash_file

DEFAULT_UA = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Safari/537.36"
)
MAX_RESOURCE_BYTES = 25 * 1024 * 1024


class CaptureError(RuntimeError):
    """Errore durante l'acquisizione."""


# --------------------------------------------------------------------------- #
# Vista 1: risposta HTTP grezza
# --------------------------------------------------------------------------- #

def capture_raw(url: str, out_dir: Path, timeout: int = 30, user_agent: str = DEFAULT_UA,
                verify_tls: bool = True, headers: dict[str, str] | None = None) -> dict:
    """Scarica la risposta HTTP senza eseguire JavaScript."""
    out_dir.mkdir(parents=True, exist_ok=True)
    session = requests.Session()
    request_headers = {"User-Agent": user_agent, "Accept": "*/*"}
    if headers:
        request_headers.update(headers)

    try:
        response = session.get(url, headers=request_headers, timeout=timeout,
                               allow_redirects=True, verify=verify_tls, stream=True)
        body = response.raw.read(decode_content=False)
        decoded = response.content if not body else None
    except requests.RequestException as exc:
        raise CaptureError(f"richiesta HTTP fallita: {exc}") from exc

    body_path = out_dir / "response.body"
    body_path.write_bytes(body or response.content)

    metadata = {
        "requested_url": url,
        "final_url": response.url,
        "status_code": response.status_code,
        "reason": response.reason,
        "http_version": f"HTTP/{response.raw.version / 10:.1f}" if getattr(
            response.raw, "version", None) else None,
        "request_headers": dict(request_headers),
        "response_headers": dict(response.headers),
        "redirect_chain": [
            {
                "url": step.url,
                "status_code": step.status_code,
                "location": step.headers.get("Location"),
            }
            for step in response.history
        ],
        "encoding": response.encoding,
        "apparent_server_date": response.headers.get("Date"),
        "body_file": body_path.name,
        "body_bytes": body_path.stat().st_size,
        "body_digests": hash_file(body_path),
        "retrieved_at_utc": datetime.now(timezone.utc).isoformat(),
    }
    if decoded is not None:
        metadata["note"] = "corpo letto tramite response.content (stream vuoto)"

    (out_dir / "http.json").write_text(
        json.dumps(metadata, indent=2, ensure_ascii=False), encoding="utf-8")
    return metadata


# --------------------------------------------------------------------------- #
# Vista 2: pagina renderizzata dal browser
# --------------------------------------------------------------------------- #

def capture_rendered(url: str, out_dir: Path, timeout: int = 60000,
                     user_agent: str = DEFAULT_UA, viewport: tuple = (1440, 900),
                     full_page: bool = True, record_video: bool = False,
                     wait_until: str = "networkidle", extra_wait_ms: int = 2500,
                     save_resources: bool = True, scroll: bool = True,
                     locale: str = "it-IT", timezone_id: str = "Europe/Rome",
                     browser_channel: str | None = None,
                     profile_dir: Path | None = None) -> dict:
    """Apre la pagina in Chromium headless e ne salva ogni artefatto.

    Richiede Playwright: `pip install playwright && playwright install chromium`.

    Con `profile_dir` il browser riusa un profilo persistente creato in
    precedenza con il comando `login`: e' cosi' che si acquisiscono le pagine
    dietro autenticazione (chat, aree riservate, bacheche private). La sessione
    usata viene annotata nel manifesto, perche' in perizia e' un fatto da
    dichiarare: quel contenuto era visibile a quell'utenza, non al pubblico.
    """
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:  # pragma: no cover - dipende dall'ambiente
        raise CaptureError(
            "Playwright non installato. Esegui: pip install playwright && "
            "playwright install --with-deps chromium"
        ) from exc

    out_dir.mkdir(parents=True, exist_ok=True)
    resources_dir = out_dir / "resources"
    if save_resources:
        resources_dir.mkdir(exist_ok=True)

    har_path = out_dir / "traffic.har"
    video_dir = out_dir / "video" if record_video else None
    collected: list[dict] = []
    console_log: list[dict] = []
    result: dict = {
        "requested_url": url,
        "started_at_utc": datetime.now(timezone.utc).isoformat(),
        "viewport": {"width": viewport[0], "height": viewport[1]},
        "user_agent": user_agent,
        "locale": locale,
        "timezone_id": timezone_id,
    }

    with sync_playwright() as playwright:
        launch_options = {"args": ["--disable-dev-shm-usage"]}
        if browser_channel:
            # Su Windows 11 "msedge" usa il browser gia' installato nel sistema
            # ed evita di scaricare il Chromium di Playwright.
            launch_options["channel"] = browser_channel
        context_options = {
            "user_agent": user_agent,
            "viewport": {"width": viewport[0], "height": viewport[1]},
            "locale": locale,
            "timezone_id": timezone_id,
            "record_har_path": str(har_path),
            "record_har_content": "embed",
            "ignore_https_errors": False,
        }
        if video_dir is not None:
            context_options["record_video_dir"] = str(video_dir)

        if profile_dir is not None:
            # Profilo persistente: la sessione autenticata e' gia' dentro.
            browser = None
            context = playwright.chromium.launch_persistent_context(
                str(profile_dir), headless=True, **launch_options, **context_options)
            result["session"] = {
                "authenticated_profile": Path(profile_dir).name,
                "note": "acquisizione effettuata con sessione autenticata: il "
                        "contenuto era visibile all'utenza di quel profilo, non "
                        "necessariamente al pubblico",
            }
            result["browser"] = {
                "name": browser_channel or "chromium",
                "channel": browser_channel,
                "version": context.browser.version if context.browser else "n/d",
                "playwright": getattr(playwright, "_version", "n/d"),
                "persistent_profile": True,
            }
        else:
            browser = playwright.chromium.launch(**launch_options)
            context = browser.new_context(**context_options)
            result["browser"] = {
                "name": browser_channel or "chromium",
                "channel": browser_channel,
                "version": browser.version,
                "playwright": getattr(playwright, "_version", "n/d"),
                "persistent_profile": False,
            }
        page = context.pages[0] if context.pages else context.new_page()

        page.on("console", lambda msg: console_log.append(
            {"type": msg.type, "text": msg.text[:2000]}))

        def on_response(response) -> None:
            entry = {
                "url": response.url,
                "status": response.status,
                "resource_type": response.request.resource_type,
                "headers": dict(response.headers),
                "from_cache": response.from_service_worker,
            }
            if save_resources:
                try:
                    payload = response.body()
                    if len(payload) <= MAX_RESOURCE_BYTES:
                        name = _resource_filename(response.url, response.headers,
                                                  len(collected))
                        (resources_dir / name).write_bytes(payload)
                        entry["saved_as"] = f"resources/{name}"
                        entry["bytes"] = len(payload)
                        entry["digests"] = hash_bytes(payload)
                    else:
                        entry["skipped"] = f"oltre {MAX_RESOURCE_BYTES} byte"
                except Exception as exc:  # noqa: BLE001
                    entry["body_error"] = str(exc)
            collected.append(entry)

        page.on("response", on_response)

        navigation = page.goto(url, timeout=timeout, wait_until=wait_until)
        if navigation is not None:
            result["main_response"] = {
                "final_url": navigation.url,
                "status": navigation.status,
                "headers": dict(navigation.headers),
                "security_details": navigation.security_details(),
                "server_address": navigation.server_addr(),
            }
        if scroll:
            _scroll_to_bottom(page)
        page.wait_for_timeout(extra_wait_ms)

        dom = page.content()
        dom_path = out_dir / "dom.html"
        dom_path.write_text(dom, encoding="utf-8")
        result["dom"] = {
            "file": dom_path.name,
            "bytes": dom_path.stat().st_size,
            "digests": hash_file(dom_path),
            "title": page.title(),
        }

        text_path = out_dir / "text.txt"
        text_path.write_text(page.inner_text("body"), encoding="utf-8")
        result["text"] = {"file": text_path.name, "digests": hash_file(text_path)}

        screenshot_path = out_dir / "screenshot.png"
        page.screenshot(path=str(screenshot_path), full_page=full_page)
        result["screenshot"] = {
            "file": screenshot_path.name,
            "full_page": full_page,
            "digests": hash_file(screenshot_path),
        }

        try:
            pdf_path = out_dir / "page.pdf"
            page.pdf(path=str(pdf_path), print_background=True, format="A4")
            result["pdf"] = {"file": pdf_path.name, "digests": hash_file(pdf_path)}
        except Exception as exc:  # noqa: BLE001 - il PDF richiede headless
            result["pdf"] = {"error": str(exc)}

        result["page_metrics"] = page.evaluate(
            """() => ({
                documentTitle: document.title,
                documentCharset: document.characterSet,
                lastModified: document.lastModified,
                referrer: document.referrer,
                scrollHeight: document.documentElement.scrollHeight,
                clientWidth: document.documentElement.clientWidth,
                navigatorLanguage: navigator.language,
                performance: performance.getEntriesByType('navigation')
                    .map(e => ({name: e.name, type: e.type,
                                duration: e.duration, transferSize: e.transferSize}))
            })"""
        )
        result["cookies"] = context.cookies()
        if video_dir is not None:
            video = page.video
            result["video"] = {"file": Path(video.path()).name} if video else None
        context.close()
        if browser is not None:
            browser.close()

    result["console"] = console_log
    result["resources"] = collected
    result["finished_at_utc"] = datetime.now(timezone.utc).isoformat()
    if har_path.exists():
        result["har"] = {"file": har_path.name, "digests": hash_file(har_path)}
    (out_dir / "capture.json").write_text(
        json.dumps(result, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    return result


def write_warc(capture: dict, resources_root: Path, warc_path: Path) -> dict | None:
    """Scrive un archivio WARC 1.1 dal traffico registrato.

    Il WARC e' il formato di archiviazione web standard (ISO 28500) ed e'
    riproducibile con pywb o replayweb.page: consente a un terzo di rinavigare
    la pagina acquisita senza accedere al sito originale.
    """
    try:
        from warcio.statusandheaders import StatusAndHeaders
        from warcio.warcwriter import WARCWriter
    except ImportError:
        return None

    written = 0
    with open(warc_path, "wb") as handle:
        writer = WARCWriter(handle, gzip=True)
        writer.write_record(writer.create_warcinfo_record(
            warc_path.name,
            {
                "software": "WebForensicPage",
                "format": "WARC File Format 1.1",
                "description": "Acquisizione forense pagina web",
                "capture-url": capture.get("requested_url", ""),
                "capture-start": capture.get("started_at_utc", ""),
            },
        ))
        for entry in capture.get("resources", []):
            saved = entry.get("saved_as")
            if not saved:
                continue
            payload_path = resources_root / Path(saved).name
            if not payload_path.is_file():
                continue
            headers = [(k, v) for k, v in entry.get("headers", {}).items()
                       if k.lower() not in ("content-encoding", "transfer-encoding")]
            status_line = StatusAndHeaders(
                f"{entry.get('status', 200)} OK", headers, protocol="HTTP/1.1")
            with open(payload_path, "rb") as payload:
                record = writer.create_warc_record(
                    entry["url"], "response",
                    payload=payload, http_headers=status_line)
                writer.write_record(record)
            written += 1
    if written == 0:
        warc_path.unlink(missing_ok=True)
        return None
    return {"file": warc_path.name, "records": written, "digests": hash_file(warc_path)}


# --------------------------------------------------------------------------- #

def _scroll_to_bottom(page, step: int = 800, pause_ms: int = 250, limit: int = 60) -> None:
    """Scorre la pagina per innescare il caricamento differito dei contenuti."""
    previous = -1
    for _ in range(limit):
        height = page.evaluate("document.documentElement.scrollHeight")
        if height == previous:
            break
        previous = height
        page.mouse.wheel(0, step)
        page.wait_for_timeout(pause_ms)
    page.evaluate("window.scrollTo(0, 0)")
    page.wait_for_timeout(pause_ms)


def _resource_filename(url: str, headers: dict[str, str], index: int) -> str:
    """Nome file deterministico e sicuro per una risorsa scaricata."""
    import hashlib

    digest = hashlib.sha256(url.encode("utf-8")).hexdigest()[:16]
    suffix = Path(url.split("?")[0]).suffix[:10]
    if not suffix:
        content_type = (headers.get("content-type") or "").split(";")[0].strip()
        suffix = mimetypes.guess_extension(content_type) or ".bin"
    suffix = re.sub(r"[^A-Za-z0-9.]", "", suffix)
    return f"{index:04d}-{digest}{suffix}"
