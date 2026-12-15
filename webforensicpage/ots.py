"""Ancoraggio su blockchain Bitcoin tramite OpenTimestamps (opzionale).

La marca RFC 3161 dipende dalla sopravvivenza e dall'affidabilita' della TSA:
se l'autorita' cessa l'attivita' o la sua chiave viene compromessa, la prova
della data si indebolisce. OpenTimestamps aggiunge un secondo ancoraggio che
non dipende da alcuna autorita': l'impronta viene aggregata in un albero di
Merkle e la radice viene scritta in una transazione Bitcoin, verificabile da
chiunque anche a distanza di anni.

Non sostituisce la marca qualificata: la integra. Il file .ots diventa
verificabile solo dopo la conferma del blocco (tipicamente alcune ore).
"""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

CALENDARS = (
    "https://a.pool.opentimestamps.org",
    "https://b.pool.opentimestamps.org",
    "https://a.pool.eternitywall.com",
)


def available() -> bool:
    """Indica se il client `ots` e' installato."""
    return shutil.which("ots") is not None


def stamp(target: Path, timeout: int = 120) -> dict:
    """Richiede l'ancoraggio del file indicato, producendo <file>.ots."""
    if not available():
        return {"ok": False, "error": "client ots non installato "
                                      "(pip install opentimestamps-client)"}
    try:
        result = subprocess.run(["ots", "stamp", str(target)], capture_output=True,
                                text=True, timeout=timeout, check=False)
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": "timeout nella richiesta ai calendar server"}
    proof = Path(f"{target}.ots")
    if result.returncode != 0 or not proof.is_file():
        return {"ok": False, "error": (result.stderr or result.stdout).strip()[:300]}
    return {
        "ok": True,
        "proof_file": proof.name,
        "target_file": target.name,
        "calendars": list(CALENDARS),
        "pending": True,
        "note": "la prova diventa verificabile dopo la conferma del blocco Bitcoin; "
                "conservare il file .ots accanto al dato e aggiornarlo con 'ots upgrade'",
        "output": (result.stdout + result.stderr).strip()[:500],
    }


def upgrade(proof: Path, timeout: int = 120) -> dict:
    """Completa la prova una volta che il blocco Bitcoin e' stato confermato."""
    if not available():
        return {"ok": False, "error": "client ots non installato"}
    try:
        result = subprocess.run(["ots", "upgrade", str(proof)], capture_output=True,
                                text=True, timeout=timeout, check=False)
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": "timeout"}
    return {
        "ok": result.returncode == 0,
        "output": (result.stdout + result.stderr).strip()[:500],
    }


def verify(proof: Path, target: Path | None = None, timeout: int = 120) -> dict:
    """Verifica la prova OpenTimestamps contro la blockchain."""
    if not available():
        return {"ok": False, "error": "client ots non installato"}
    command = ["ots", "verify", str(proof)]
    if target is not None:
        command += ["-f", str(target)]
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=timeout, check=False)
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": "timeout"}
    output = (result.stdout + result.stderr).strip()
    return {
        "ok": result.returncode == 0 and "Success" in output,
        "output": output[:800],
    }
