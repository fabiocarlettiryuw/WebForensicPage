"""Orchestrazione dell'acquisizione completa.

Ordine delle operazioni, che non e' arbitrario:

  1. si apre la catena di custodia;
  2. si raccolgono i dati di rete PRIMA di toccare la pagina, per fotografare la
     configurazione DNS/TLS al momento dell'accesso;
  3. si acquisisce la risposta HTTP grezza;
  4. si acquisisce la pagina renderizzata con tutte le risorse;
  5. si costruisce il manifesto e lo si marca temporalmente;
  6. si redige la relazione e si chiude la catena di custodia.

La marcatura avviene per ultima, quando nulla nel pacchetto cambia piu': cosi'
la marca copre l'intero reperto e non una sua versione parziale.
"""
from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path

from . import capture, netinfo
from . import manifest as manifest_module
from . import ots as ots_module
from . import report as report_module
from . import tsa as tsa_module
from .hashing import PRIMARY

Progress = Callable[[str], None]


def _noop(message: str) -> None:  # pragma: no cover
    pass


def acquire(url: str, output_root: Path, operator: str | None = None,
            case_reference: str | None = None, notes: str | None = None,
            tsa_names: list[str] | None = None, custom_tsa: dict[str, str] | None = None,
            tsa_auth: tuple | None = None, use_opentimestamps: bool = False,
            render: bool = True, browser_channel: str | None = None,
            record_video: bool = False, run_traceroute: bool = False,
            make_warc: bool = True, make_report: bool = True,
            viewport: tuple = (1440, 900), extra_wait_ms: int = 2500,
            profile: str | None = None, progress: Progress = _noop) -> dict:
    """Esegue l'acquisizione completa e restituisce il riepilogo."""
    # Il profilo si verifica prima di toccare la rete: un nome sbagliato deve
    # fallire subito, non dopo aver gia' contattato il bersaglio.
    profile_dir = None
    if profile:
        from .profiles import profile_path

        profile_dir = profile_path(profile)
        if not profile_dir.is_dir():
            raise ValueError(
                f"profilo '{profile}' inesistente: crealo con "
                f"'webforensicpage login <url> --profilo {profile}'")

    started = datetime.now(timezone.utc)
    case_dir = _unique_case_dir(Path(output_root), _case_name(url, started))
    case_dir.mkdir(parents=True)

    progress(f"Pacchetto: {case_dir}")
    manifest_module.append_custody(
        case_dir, "apertura acquisizione",
        {"url": url, "software": "WebForensicPage", "case_reference": case_reference},
        actor=operator)

    progress("Raccolta dati di rete (DNS, TLS, WHOIS, riferimento orario)...")
    context = netinfo.collect(url, run_traceroute=run_traceroute)
    (case_dir / "context.json").write_text(netinfo.as_json(context), encoding="utf-8")
    manifest_module.append_custody(case_dir, "raccolta dati di contesto",
                                   {"host": context.get("host")}, actor=operator)

    capture_info: dict = {}
    progress("Acquisizione della risposta HTTP grezza...")
    try:
        capture_info["raw"] = capture.capture_raw(url, case_dir / "raw")
        progress(f"  HTTP {capture_info['raw']['status_code']} "
                 f"({capture_info['raw']['body_bytes']} byte)")
    except capture.CaptureError as exc:
        capture_info["raw"] = {"error": str(exc)}
        progress(f"  ATTENZIONE: {exc}")
    manifest_module.append_custody(case_dir, "acquisizione risposta HTTP",
                                   {"status": capture_info["raw"].get("status_code")},
                                   actor=operator)

    if render:
        progress("Apertura della pagina nel browser e acquisizione degli artefatti...")
        if profile_dir is not None:
            progress(f"  sessione autenticata, profilo: {profile}")
        try:
            rendered = capture.capture_rendered(
                url, case_dir / "rendered", viewport=viewport,
                record_video=record_video, extra_wait_ms=extra_wait_ms,
                browser_channel=browser_channel, profile_dir=profile_dir)
            capture_info["rendered"] = rendered
            progress(f"  DOM {rendered['dom']['bytes']} byte, "
                     f"{len(rendered.get('resources', []))} risorse, screenshot e PDF")
            if make_warc:
                warc = capture.write_warc(rendered, case_dir / "rendered" / "resources",
                                          case_dir / "rendered" / "archive.warc.gz")
                if warc:
                    capture_info["warc"] = warc
                    progress(f"  WARC con {warc['records']} record")
        except capture.CaptureError as exc:
            capture_info["rendered"] = {"error": str(exc)}
            progress(f"  ATTENZIONE: {exc}")
        manifest_module.append_custody(
            case_dir, "acquisizione pagina renderizzata",
            {"browser": (capture_info.get("rendered", {}).get("browser") or {}).get("name")},
            actor=operator)

    progress("Calcolo delle impronte e costruzione del manifesto...")
    manifest = manifest_module.build_manifest(
        case_dir, url, operator=operator, case_reference=case_reference, notes=notes,
        context=context, extra=capture_info)
    _, _, manifest_digest = manifest_module.write_manifest(case_dir, manifest)
    progress(f"  Radice di Merkle : {manifest['merkle_root']}")
    progress(f"  Impronta manifesto: {manifest_digest}")
    manifest_module.append_custody(case_dir, "sigillo crittografico del pacchetto",
                                   {"merkle_root": manifest["merkle_root"],
                                    f"manifest_{PRIMARY}": manifest_digest}, actor=operator)

    timestamps: list[dict] = []
    names = tsa_names if tsa_names is not None else list(tsa_module.DEFAULT_TSA)
    if names:
        progress(f"Richiesta marca temporale a {len(names)} autorita'...")
        results = tsa_module.stamp_everywhere(
            bytes.fromhex(manifest_digest), names, case_dir / "timestamps",
            custom=custom_tsa, auth=tsa_auth)
        timestamps = [result.as_dict() for result in results]
        for result in results:
            progress(f"  {result.name}: "
                     f"{result.gen_time if result.ok else 'FALLITA - ' + str(result.error)}")
        manifest_module.append_custody(
            case_dir, "apposizione marche temporali RFC 3161",
            {"tsa": [{"name": t["name"], "ok": t["ok"], "gen_time": t.get("gen_time")}
                     for t in timestamps]}, actor=operator)

    ots_result = None
    if use_opentimestamps:
        progress("Ancoraggio su blockchain Bitcoin (OpenTimestamps)...")
        target = case_dir / manifest_module.MANIFEST_NAME
        ots_result = ots_module.stamp(target)
        if ots_result.get("ok"):
            proof = target.with_suffix(target.suffix + ".ots")
            destination = case_dir / "timestamps" / proof.name
            destination.parent.mkdir(exist_ok=True)
            proof.replace(destination)
            ots_result["proof_file"] = destination.name
            progress("  prova .ots creata (verificabile dopo la conferma del blocco)")
        else:
            progress(f"  non eseguito: {ots_result.get('error')}")

    manifest_module.seal_manifest(case_dir, manifest, manifest_digest, timestamps, ots_result)

    written = {}
    if make_report:
        progress("Redazione della relazione tecnica...")
        written = report_module.write_report(case_dir)
        progress("  " + ", ".join(written.values()))

    manifest_module.append_custody(case_dir, "chiusura acquisizione",
                                   {"report": written}, actor=operator)

    return {
        "case_dir": str(case_dir),
        "acquisition_id": manifest["acquisition_id"],
        "merkle_root": manifest["merkle_root"],
        "manifest_digest": manifest_digest,
        "timestamps": timestamps,
        "opentimestamps": ots_result,
        "report": written,
        "files": manifest["file_count"],
        "bytes": manifest["total_bytes"],
        "duration_seconds": round(
            (datetime.now(timezone.utc) - started).total_seconds(), 1),
    }


def _unique_case_dir(root: Path, name: str) -> Path:
    """Non sovrascrive mai un reperto esistente.

    Due acquisizioni avviate nello stesso secondo - caso normale quando si
    monitora una pagina - avrebbero altrimenti lo stesso nome: la seconda
    cancellerebbe la prima.
    """
    candidate = root / name
    suffix = 2
    while candidate.exists():
        candidate = root / f"{name}-{suffix:02d}"
        suffix += 1
    return candidate


def _case_name(url: str, moment: datetime) -> str:
    """Nome cartella leggibile e ordinabile: data-ora + host."""
    from urllib.parse import urlparse

    host = (urlparse(url).hostname or "sconosciuto").replace(":", "_")
    host = "".join(ch if ch.isalnum() or ch in ".-_" else "_" for ch in host)
    return f"{moment.strftime('%Y%m%dT%H%M%SZ')}_{host}"
