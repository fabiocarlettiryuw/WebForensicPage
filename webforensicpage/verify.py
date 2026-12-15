"""Verifica indipendente di un pacchetto acquisito.

La verifica e' il cuore del valore probatorio: chiunque, anche anni dopo e su
un'altra macchina, deve poter ripetere questi controlli e ottenere lo stesso
esito. I passaggi sono quattro:

  1. ogni file del pacchetto ha ancora l'impronta dichiarata nel manifesto;
  2. la radice di Merkle ricalcolata coincide con quella dichiarata;
  3. l'impronta del manifesto coincide con quella marcata dalla TSA;
  4. le marche temporali sono valide e la catena di custodia e' coerente.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from . import ots as ots_module
from . import tsa as tsa_module
from .hashing import PRIMARY, hash_file, merkle_root

# File prodotti DOPO il sigillo, e quindi legittimamente non coperti dal
# manifesto: le marche temporali (che del manifesto sono la conseguenza) e la
# relazione tecnica (che ne riassume l'esito). Non sono reperti ma documenti
# derivati: la verifica li elenca a parte invece di segnalarli come estranei.
DERIVED_PREFIXES = ("timestamps/", "relazione-tecnica", "report")
from .manifest import CHAIN_NAME, MANIFEST_NAME, MANIFEST_SEALED_NAME, verify_custody


def verify_package(case_dir: Path, ca_file: Path | None = None,
                   check_opentimestamps: bool = False) -> dict:
    """Esegue l'intera verifica del pacchetto e restituisce un esito strutturato."""
    case_dir = Path(case_dir)
    report: dict = {
        "package": str(case_dir),
        "steps": {},
        "files": {"verified": 0, "mismatched": [], "missing": [], "unexpected": [],
                  "derived": []},
        "timestamps": [],
        "verdict": "NON VERIFICATO",
    }

    manifest_path = case_dir / MANIFEST_NAME
    if not manifest_path.is_file():
        report["steps"]["manifesto"] = f"FALLITO: {MANIFEST_NAME} assente"
        return report

    manifest_bytes = manifest_path.read_bytes()
    manifest = json.loads(manifest_bytes.decode("utf-8"))
    manifest_digest = hashlib.new(PRIMARY, manifest_bytes).hexdigest()
    report["steps"]["manifesto"] = "OK"
    report["acquisition_id"] = manifest.get("acquisition_id")
    report["target_url"] = manifest.get("target_url")
    report["created_at_utc"] = manifest.get("created_at_utc")
    report["manifest_digest"] = manifest_digest

    # Passo 1: impronte dei singoli file.
    declared: dict[str, dict] = {entry["path"]: entry for entry in manifest.get("files", [])}
    for relative, entry in declared.items():
        path = case_dir / relative
        if not path.is_file():
            report["files"]["missing"].append(relative)
            continue
        actual = hash_file(path, algorithms=tuple(entry["digests"].keys()))
        if actual != entry["digests"]:
            report["files"]["mismatched"].append({
                "path": relative,
                "declared": entry["digests"].get(PRIMARY),
                "actual": actual.get(PRIMARY),
            })
        else:
            report["files"]["verified"] += 1

    ignored = {MANIFEST_NAME, MANIFEST_SEALED_NAME, CHAIN_NAME}
    for path in sorted(case_dir.rglob("*")):
        if not path.is_file():
            continue
        relative = path.relative_to(case_dir).as_posix()
        if relative in declared or relative in ignored:
            continue
        if relative.startswith(DERIVED_PREFIXES):
            report["files"]["derived"].append(relative)
            continue
        report["files"]["unexpected"].append(relative)

    integrity_ok = not report["files"]["mismatched"] and not report["files"]["missing"]
    report["steps"]["impronte_file"] = (
        f"OK: {report['files']['verified']} file verificati" if integrity_ok
        else f"FALLITO: {len(report['files']['mismatched'])} alterati, "
             f"{len(report['files']['missing'])} mancanti")

    # Passo 2: radice di Merkle.
    recomputed = merkle_root(manifest.get("files", []))
    merkle_ok = recomputed == manifest.get("merkle_root")
    report["steps"]["radice_merkle"] = "OK" if merkle_ok else (
        f"FALLITO: dichiarata {manifest.get('merkle_root')}, ricalcolata {recomputed}")

    # Passo 3 e 4: marche temporali.
    sealed_path = case_dir / MANIFEST_SEALED_NAME
    sealed = json.loads(sealed_path.read_text(encoding="utf-8")) if sealed_path.is_file() else {}
    if sealed:
        declared_digest = (sealed.get("manifest_digest") or {}).get(PRIMARY)
        digest_ok = declared_digest == manifest_digest
        report["steps"]["corrispondenza_sigillo"] = "OK" if digest_ok else (
            "FALLITO: il sigillo si riferisce a un manifesto diverso")
    timestamps_dir = case_dir / "timestamps"
    token_files = sorted(timestamps_dir.glob("*.tsr")) if timestamps_dir.is_dir() else []
    expected = bytes.fromhex(manifest_digest)
    for token_file in token_files:
        outcome = tsa_module.verify_token(token_file.read_bytes(), expected_digest=expected,
                                          ca_file=ca_file)
        outcome["token_file"] = token_file.name
        report["timestamps"].append(outcome)
    if token_files:
        valid = [t for t in report["timestamps"] if t["ok"]]
        report["steps"]["marche_temporali"] = (
            f"OK: {len(valid)}/{len(token_files)} marche valide" if valid
            else f"FALLITO: nessuna delle {len(token_files)} marche risulta valida")
    else:
        report["steps"]["marche_temporali"] = "ASSENTE: nessun token .tsr nel pacchetto"

    report["custody"] = verify_custody(case_dir)
    if report["custody"].get("present"):
        report["steps"]["catena_custodia"] = (
            f"OK: {report['custody']['entries']} eventi concatenati"
            if report["custody"].get("ok")
            else f"FALLITO: catena interrotta alla voce {report['custody'].get('broken_at')}")

    if check_opentimestamps:
        proofs = list(case_dir.glob("timestamps/*.ots"))
        for proof in proofs:
            outcome = ots_module.verify(proof, target=manifest_path)
            outcome["proof_file"] = proof.name
            report.setdefault("opentimestamps", []).append(outcome)

    core_ok = integrity_ok and merkle_ok and bool(token_files) and any(
        t["ok"] for t in report["timestamps"])
    if core_ok:
        earliest = min((t["info"]["gen_time"] for t in report["timestamps"] if t["ok"]),
                       default=None)
        report["verdict"] = "INTEGRO"
        report["proven_existence_before"] = earliest
    elif integrity_ok and merkle_ok:
        report["verdict"] = "INTEGRO MA SENZA DATA CERTA"
    else:
        report["verdict"] = "ALTERATO"
    return report


def format_report(report: dict) -> str:
    """Rende leggibile l'esito della verifica su terminale."""
    lines = [
        "=" * 72,
        f"VERIFICA PACCHETTO: {report['package']}",
        "=" * 72,
        f"Acquisizione   : {report.get('acquisition_id', 'n/d')}",
        f"URL            : {report.get('target_url', 'n/d')}",
        f"Creato il      : {report.get('created_at_utc', 'n/d')}",
        f"Impronta mnfst : {report.get('manifest_digest', 'n/d')}",
        "",
        "CONTROLLI",
    ]
    for name, outcome in report["steps"].items():
        marker = "[OK]" if str(outcome).startswith("OK") else (
            "[--]" if str(outcome).startswith(("ASSENTE", "NON")) else "[!!]")
        lines.append(f"  {marker} {name.replace('_', ' '):22} {outcome}")

    if report["files"]["mismatched"]:
        lines.append("")
        lines.append("FILE ALTERATI")
        for item in report["files"]["mismatched"][:20]:
            lines.append(f"  - {item['path']}")
    if report["files"]["missing"]:
        lines.append("")
        lines.append("FILE MANCANTI")
        for item in report["files"]["missing"][:20]:
            lines.append(f"  - {item}")
    if report["files"].get("derived"):
        lines.append("")
        lines.append("DOCUMENTI DERIVATI (prodotti dopo il sigillo, non coperti dal manifesto)")
        for item in report["files"]["derived"][:20]:
            lines.append(f"  - {item}")
    if report["files"]["unexpected"]:
        lines.append("")
        lines.append("FILE ESTRANEI AL MANIFESTO")
        for item in report["files"]["unexpected"][:20]:
            lines.append(f"  - {item}")

    if report["timestamps"]:
        lines.append("")
        lines.append("MARCHE TEMPORALI")
        for token in report["timestamps"]:
            info = token.get("info", {})
            lines.append(f"  {token['token_file']}: {'valida' if token['ok'] else 'NON valida'}")
            lines.append(f"    emessa il : {info.get('gen_time', 'n/d')}")
            lines.append(f"    autorita' : {info.get('tsa_name', 'n/d')}")
            for check, outcome in token.get("checks", {}).items():
                lines.append(f"    {check:24} {outcome}")

    lines += ["", "=" * 72, f"ESITO: {report['verdict']}"]
    if report.get("proven_existence_before"):
        lines.append(
            f"Il contenuto acquisito esisteva gia' al {report['proven_existence_before']}")
    lines.append("=" * 72)
    return "\n".join(lines)
