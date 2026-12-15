"""Manifesto del reperto e catena di custodia.

Il manifesto e' il documento che la marca temporale sigilla. Contiene:

  * l'identificativo univoco dell'acquisizione;
  * l'elenco di ogni file del pacchetto con le sue impronte;
  * la radice di Merkle di quell'elenco, cioe' il valore unico che riassume
    l'intero pacchetto: e' questa la sequenza marcata temporalmente;
  * i dati di contesto (rete, ambiente, operatore) e la catena di custodia.

Modificare un solo byte di un solo file del pacchetto cambia la radice di
Merkle e invalida di conseguenza la marca temporale.
"""
from __future__ import annotations

import getpass
import json
import platform
import socket
import subprocess
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

from . import __version__
from .hashing import PRIMARY, canonical_json, hash_tree, merkle_root

MANIFEST_NAME = "manifest.json"
MANIFEST_SEALED_NAME = "manifest.sealed.json"
CHAIN_NAME = "chain-of-custody.json"


def environment_fingerprint(tool_versions: bool = True) -> dict:
    """Descrive la macchina e il software usati per l'acquisizione."""
    info = {
        "hostname": socket.gethostname(),
        "operator_account": _safe_user(),
        "platform": platform.platform(),
        "machine": platform.machine(),
        "python": sys.version.split()[0],
        "webforensicpage_version": __version__,
        "executable": sys.executable,
        "frozen_build": bool(getattr(sys, "frozen", False)),
    }
    if tool_versions:
        info["tools"] = {
            name: _command_version(command)
            for name, command in (
                ("openssl", ["openssl", "version"]),
                ("whois", ["whois", "--version"]),
                ("ots", ["ots", "--version"]),
            )
        }
        try:
            import playwright  # noqa: F401

            info["playwright"] = _module_version("playwright")
        except ImportError:
            info["playwright"] = None
    return info


def build_manifest(case_dir: Path, url: str, operator: str | None = None,
                   case_reference: str | None = None, notes: str | None = None,
                   context: dict | None = None, extra: dict | None = None,
                   exclude: list[str] | None = None) -> dict:
    """Costruisce il manifesto del pacchetto presente in `case_dir`."""
    excluded = set(exclude or []) | {MANIFEST_NAME, MANIFEST_SEALED_NAME, CHAIN_NAME}
    excluded |= {f"timestamps/{name}" for name in ()}
    files = hash_tree(case_dir, exclude=excluded)
    root = merkle_root(files)

    manifest = {
        "schema": "webforensicpage/manifest/1",
        "acquisition_id": str(uuid.uuid4()),
        "target_url": url,
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "operator": operator or _safe_user(),
        "case_reference": case_reference,
        "notes": notes,
        "environment": environment_fingerprint(),
        "hash_algorithms": {
            "primary": PRIMARY,
            "merkle": "sha256 con prefissi di dominio 0x00/0x01 (RFC 6962)",
        },
        "files": files,
        "file_count": len(files),
        "total_bytes": sum(item["size"] for item in files),
        "merkle_root": root,
    }
    if context:
        manifest["context"] = context
    if extra:
        manifest["capture"] = extra
    return manifest


def write_manifest(case_dir: Path, manifest: dict) -> tuple[Path, bytes, str]:
    """Scrive il manifesto nella sua forma canonica e ne calcola l'impronta.

    Restituisce (percorso, byte canonici, impronta esadecimale): l'impronta e'
    quella che viene sottoposta alla TSA.
    """
    import hashlib

    path = case_dir / MANIFEST_NAME
    payload = canonical_json(manifest)
    path.write_bytes(payload)
    digest = hashlib.new(PRIMARY, payload).hexdigest()
    return path, payload, digest


def seal_manifest(case_dir: Path, manifest: dict, manifest_digest: str,
                  timestamps: list[dict], opentimestamps: dict | None = None) -> Path:
    """Aggiunge al pacchetto il manifesto sigillato con i riferimenti alle marche.

    Il manifesto originale resta immutato: e' quello su cui le marche sono state
    calcolate. Il file sigillato lo cita per impronta senza alterarlo.
    """
    sealed = {
        "schema": "webforensicpage/sealed/1",
        "acquisition_id": manifest["acquisition_id"],
        "manifest_file": MANIFEST_NAME,
        "manifest_digest": {PRIMARY: manifest_digest},
        "merkle_root": manifest["merkle_root"],
        "sealed_at_utc": datetime.now(timezone.utc).isoformat(),
        "timestamps": timestamps,
        "opentimestamps": opentimestamps,
        "verification_hint": (
            "webforensicpage verify <cartella>  oppure  openssl ts -verify "
            f"-in timestamps/<tsa>.tsr -token_in -digest {manifest_digest} -CAfile <root.pem>"
        ),
    }
    path = case_dir / MANIFEST_SEALED_NAME
    path.write_bytes(canonical_json(sealed))
    return path


def append_custody(case_dir: Path, event: str, detail: dict | None = None,
                   actor: str | None = None) -> Path:
    """Registra un evento nella catena di custodia, concatenato per impronta.

    Ogni voce include l'impronta della voce precedente: rimuovere o alterare un
    passaggio intermedio rende la catena incoerente e quindi rilevabile.
    """
    import hashlib

    path = case_dir / CHAIN_NAME
    chain: list[dict] = []
    if path.is_file():
        chain = json.loads(path.read_text(encoding="utf-8"))
    previous = chain[-1]["entry_digest"] if chain else "0" * 64
    entry = {
        "sequence": len(chain) + 1,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "actor": actor or _safe_user(),
        "event": event,
        "detail": detail or {},
        "previous_entry_digest": previous,
    }
    entry["entry_digest"] = hashlib.sha256(
        canonical_json({k: v for k, v in entry.items() if k != "entry_digest"})
    ).hexdigest()
    chain.append(entry)
    path.write_text(json.dumps(chain, indent=2, ensure_ascii=False), encoding="utf-8")
    return path


def verify_custody(case_dir: Path) -> dict:
    """Verifica la coerenza interna della catena di custodia."""
    import hashlib

    path = case_dir / CHAIN_NAME
    if not path.is_file():
        return {"present": False}
    chain = json.loads(path.read_text(encoding="utf-8"))
    previous = "0" * 64
    for entry in chain:
        expected = hashlib.sha256(
            canonical_json({k: v for k, v in entry.items() if k != "entry_digest"})
        ).hexdigest()
        if entry["previous_entry_digest"] != previous or entry["entry_digest"] != expected:
            return {"present": True, "ok": False, "broken_at": entry.get("sequence"),
                    "entries": len(chain)}
        previous = entry["entry_digest"]
    return {"present": True, "ok": True, "entries": len(chain)}


# --------------------------------------------------------------------------- #

def _safe_user() -> str:
    try:
        return getpass.getuser()
    except Exception:  # noqa: BLE001
        return "sconosciuto"


def _command_version(command: list[str]) -> str | None:
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=10, check=False)
        return (result.stdout or result.stderr).strip().splitlines()[0][:120]
    except Exception:  # noqa: BLE001
        return None


def _module_version(name: str) -> str | None:
    try:
        from importlib.metadata import version

        return version(name)
    except Exception:  # noqa: BLE001
        return None
