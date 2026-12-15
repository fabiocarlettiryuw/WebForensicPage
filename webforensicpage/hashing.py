"""Calcolo delle impronte crittografiche e dell'albero di Merkle del pacchetto.

Si usano piu' algoritmi indipendenti (SHA-256, SHA3-512, BLAKE2b) in modo che
l'eventuale compromissione futura di una singola famiglia di funzioni hash non
invalidi l'intero reperto.
"""
from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable
from pathlib import Path

# SHA-256 e' l'algoritmo di riferimento: e' quello previsto da RFC 3161 per il
# messageImprint della marca temporale e quello atteso dalla prassi peritale.
PRIMARY = "sha256"
ALGORITHMS = ("sha256", "sha3_512", "blake2b")
CHUNK = 1024 * 1024


def hash_bytes(data: bytes, algorithms: Iterable[str] = ALGORITHMS) -> dict[str, str]:
    """Restituisce le impronte di un buffer in memoria."""
    return {algo: hashlib.new(algo, data).hexdigest() for algo in algorithms}


def hash_file(path: Path, algorithms: Iterable[str] = ALGORITHMS) -> dict[str, str]:
    """Restituisce le impronte di un file leggendolo a blocchi."""
    digests = {algo: hashlib.new(algo) for algo in algorithms}
    with open(path, "rb") as fh:
        while True:
            chunk = fh.read(CHUNK)
            if not chunk:
                break
            for digest in digests.values():
                digest.update(chunk)
    return {algo: digest.hexdigest() for algo, digest in digests.items()}


def hash_tree(root: Path, exclude: Iterable[str] = ()) -> list[dict]:
    """Impronta ogni file del pacchetto, in ordine deterministico."""
    excluded = set(exclude)
    entries: list[dict] = []
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        relative = path.relative_to(root).as_posix()
        if relative in excluded:
            continue
        entries.append(
            {
                "path": relative,
                "size": path.stat().st_size,
                "digests": hash_file(path),
            }
        )
    return entries


def _leaf(entry: dict) -> bytes:
    """Foglia dell'albero: percorso + impronta, con prefisso anti-ambiguita'."""
    payload = f"{entry['path']}:{entry['digests'][PRIMARY]}".encode()
    return hashlib.sha256(b"\x00" + payload).digest()


def merkle_root(entries: list[dict]) -> str:
    """Radice di Merkle delle impronte dei file del pacchetto.

    Il prefisso 0x00 sulle foglie e 0x01 sui nodi interni evita l'attacco di
    second preimage tipico degli alberi di Merkle "nudi" (cfr. RFC 6962).
    """
    if not entries:
        return hashlib.sha256(b"").hexdigest()
    level = [_leaf(entry) for entry in entries]
    while len(level) > 1:
        if len(level) % 2:
            level.append(level[-1])
        level = [
            hashlib.sha256(b"\x01" + level[i] + level[i + 1]).digest()
            for i in range(0, len(level), 2)
        ]
    return level[0].hex()


def canonical_json(payload: dict) -> bytes:
    """Serializzazione deterministica: e' questa la sequenza di byte firmata."""
    return json.dumps(
        payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")
    ).encode("utf-8")
