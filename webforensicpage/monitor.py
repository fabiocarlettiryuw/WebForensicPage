"""Monitoraggio periodico di una pagina: riacquisisce e segnala le variazioni.

Serve quando il contenuto contestato puo' essere modificato o rimosso: ogni
controllo produce un pacchetto sigillato completo, e il confronto con il
controllo precedente documenta *quando* il contenuto e' cambiato, non solo che
e' cambiato.

Il confronto non usa la radice di Merkle del pacchetto, che cambia a ogni
acquisizione per via di orari, cookie e identificativi di sessione: usa
un'impronta di contenuto calcolata sui soli artefatti sostanziali (corpo della
risposta, DOM, testo visibile). Lo screenshot viene impresso ma tenuto fuori dal
confronto, perche' animazioni e pubblicita' lo cambiano a ogni caricamento senza
che il contenuto sia variato.
"""
from __future__ import annotations

import difflib
import json
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from .hashing import PRIMARY, hash_file
from .pipeline import acquire

# Artefatti che definiscono il "contenuto" ai fini del confronto, in ordine di
# preferenza: si usa il primo presente in entrambe le acquisizioni.
CONTENT_FILES = ("rendered/text.txt", "rendered/dom.html", "raw/response.body")
OBSERVED_FILES = CONTENT_FILES + ("rendered/screenshot.png",)

LOG_NAME = "monitor-log.jsonl"
STATE_NAME = "monitor.json"
DIFF_DIR = "variazioni"

Progress = Callable[[str], None]


def _noop(message: str) -> None:  # pragma: no cover
    pass


@dataclass
class Check:
    """Esito di un singolo controllo."""

    sequence: int
    at_utc: str
    case_dir: str
    acquisition_id: str
    manifest_digest: str
    content_digests: dict = field(default_factory=dict)
    changed: bool | None = None
    changed_files: list = field(default_factory=list)
    diff_file: str | None = None
    stamped: bool = False
    timestamps: list = field(default_factory=list)
    error: str | None = None

    def as_dict(self) -> dict:
        return {k: v for k, v in self.__dict__.items() if v not in (None, [], {})}


def content_fingerprint(case_dir: Path) -> dict:
    """Impronte dei soli artefatti di contenuto presenti nel pacchetto."""
    digests = {}
    for relative in OBSERVED_FILES:
        path = case_dir / relative
        if path.is_file():
            digests[relative] = hash_file(path, algorithms=(PRIMARY,))[PRIMARY]
    return digests


def compare(previous: dict, current: dict) -> list:
    """Elenca gli artefatti di contenuto la cui impronta e' cambiata.

    Lo screenshot e' escluso: e' indicativo, non probante, ai fini della
    variazione.
    """
    changed = []
    for relative in CONTENT_FILES:
        before, after = previous.get(relative), current.get(relative)
        if before and after and before != after or bool(before) != bool(after):
            changed.append(relative)
    return changed


def write_diff(previous_dir: Path, current_dir: Path, destination: Path) -> str | None:
    """Scrive il diff unificato del testo visibile fra due acquisizioni."""
    for relative in ("rendered/text.txt", "raw/response.body"):
        before_path = previous_dir / relative
        after_path = current_dir / relative
        if not (before_path.is_file() and after_path.is_file()):
            continue
        try:
            before = before_path.read_text(encoding="utf-8", errors="replace").splitlines()
            after = after_path.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            continue
        diff = list(difflib.unified_diff(
            before, after,
            fromfile=f"{previous_dir.name}/{relative}",
            tofile=f"{current_dir.name}/{relative}",
            lineterm="", n=3))
        if not diff:
            continue
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text("\n".join(diff) + "\n", encoding="utf-8")
        return destination.name
    return None


def monitor(url: str, output_root: Path, interval_seconds: int = 3600,
            runs: int | None = None, stamp: str = "sempre",
            progress: Progress = _noop, **acquire_options) -> dict:
    """Riacquisisce la pagina a intervalli regolari finche' non termina.

    `stamp` vale "sempre" (marca temporale a ogni controllo) oppure
    "variazioni" (marca solo il primo controllo e quelli in cui il contenuto e'
    cambiato): utile quando le marche sono a consumo presso un QTSP.
    """
    root = Path(output_root)
    root.mkdir(parents=True, exist_ok=True)
    log_path = root / LOG_NAME
    state_path = root / STATE_NAME

    state = json.loads(state_path.read_text(encoding="utf-8")) if state_path.is_file() else {
        "schema": "webforensicpage/monitor/1",
        "target_url": url,
        "started_at_utc": datetime.now(timezone.utc).isoformat(),
        "interval_seconds": interval_seconds,
        "stamp_policy": stamp,
        "checks": 0,
        "changes": 0,
    }
    previous_dir = Path(state["last_case_dir"]) if state.get("last_case_dir") else None
    previous_digests = state.get("last_content_digests", {})

    tsa_names = acquire_options.pop("tsa_names", None)
    executed = 0
    try:
        while runs is None or executed < runs:
            sequence = state["checks"] + 1
            progress(f"[{sequence}] controllo di {url} "
                     f"({datetime.now(timezone.utc).isoformat(timespec='seconds')})")

            # Alla prima esecuzione si marca sempre: e' il riferimento.
            marcare = stamp == "sempre" or sequence == 1
            check = _single_check(url, root, sequence, previous_dir, previous_digests,
                                  tsa_names if marcare else [], acquire_options, progress)

            if check.changed and stamp == "variazioni" and not check.stamped:
                # Il contenuto e' cambiato: questo pacchetto merita la marca.
                progress("    contenuto variato: apposizione della marca temporale")
                check = _stamp_existing(check, url, root, sequence, previous_dir,
                                        previous_digests, tsa_names, acquire_options, progress)

            with open(log_path, "a", encoding="utf-8") as handle:
                handle.write(json.dumps(check.as_dict(), ensure_ascii=False) + "\n")

            state["checks"] = sequence
            if check.changed:
                state["changes"] = state.get("changes", 0) + 1
                state.setdefault("change_log", []).append(
                    {"at_utc": check.at_utc, "files": check.changed_files,
                     "diff": check.diff_file, "case_dir": check.case_dir})
                progress(f"    VARIAZIONE RILEVATA in: {', '.join(check.changed_files)}")
            elif check.changed is False:
                progress("    nessuna variazione")

            previous_dir = Path(check.case_dir)
            previous_digests = check.content_digests
            state["last_case_dir"] = check.case_dir
            state["last_content_digests"] = check.content_digests
            state["last_check_utc"] = check.at_utc
            state_path.write_text(json.dumps(state, indent=2, ensure_ascii=False),
                                  encoding="utf-8")

            executed += 1
            if runs is not None and executed >= runs:
                break
            progress(f"    prossimo controllo fra {interval_seconds} s "
                     "(Ctrl+C per terminare)")
            time.sleep(interval_seconds)
    except KeyboardInterrupt:
        progress("\nMonitoraggio interrotto dall'operatore.")

    state["ended_at_utc"] = datetime.now(timezone.utc).isoformat()
    state_path.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")
    return state


def _single_check(url: str, root: Path, sequence: int, previous_dir: Path | None,
                  previous_digests: dict, tsa_names, acquire_options: dict,
                  progress: Progress) -> Check:
    """Esegue un'acquisizione e la confronta con la precedente."""
    summary = acquire(url, root, tsa_names=tsa_names,
                      progress=lambda message: progress("    " + message),
                      **acquire_options)
    case_dir = Path(summary["case_dir"])
    digests = content_fingerprint(case_dir)
    check = Check(
        sequence=sequence,
        at_utc=datetime.now(timezone.utc).isoformat(),
        case_dir=str(case_dir),
        acquisition_id=summary["acquisition_id"],
        manifest_digest=summary["manifest_digest"],
        content_digests=digests,
        timestamps=[{"name": t.get("name"), "ok": t.get("ok"),
                     "gen_time": t.get("gen_time")} for t in summary.get("timestamps", [])],
        stamped=any(t.get("ok") for t in summary.get("timestamps", [])),
    )
    if previous_dir is not None and previous_digests:
        changed_files = compare(previous_digests, digests)
        check.changed = bool(changed_files)
        check.changed_files = changed_files
        if changed_files:
            check.diff_file = write_diff(
                previous_dir, case_dir,
                root / DIFF_DIR / f"{case_dir.name}.diff")
    return check


def _stamp_existing(check: Check, url: str, root: Path, sequence: int,
                    previous_dir: Path | None, previous_digests: dict,
                    tsa_names, acquire_options: dict, progress: Progress) -> Check:
    """Riacquisisce marcando, quando la politica e' 'solo sulle variazioni'.

    Si riacquisisce invece di marcare il pacchetto gia' prodotto perche' la
    marca deve coprire un pacchetto non modificato dopo il sigillo: aggiungere
    un token a posteriori a un manifesto gia' chiuso sarebbe comunque corretto,
    ma la riacquisizione documenta anche la persistenza della variazione.
    """
    nuovo = _single_check(url, root, sequence, previous_dir, previous_digests,
                          tsa_names, acquire_options, progress)
    nuovo.changed = check.changed
    nuovo.changed_files = check.changed_files
    nuovo.diff_file = check.diff_file
    return nuovo


def summarize(root: Path) -> str:
    """Riepilogo leggibile dello stato del monitoraggio."""
    state_path = Path(root) / STATE_NAME
    if not state_path.is_file():
        return f"Nessun monitoraggio in {root}"
    state = json.loads(state_path.read_text(encoding="utf-8"))
    lines = [
        "=" * 72,
        f"MONITORAGGIO: {state.get('target_url')}",
        "=" * 72,
        f"Avviato il      : {state.get('started_at_utc')}",
        f"Ultimo controllo: {state.get('last_check_utc', 'n/d')}",
        f"Intervallo      : {state.get('interval_seconds')} s",
        f"Controlli       : {state.get('checks', 0)}",
        f"Variazioni      : {state.get('changes', 0)}",
    ]
    for change in state.get("change_log", []):
        lines += [
            "",
            f"  variazione del {change['at_utc']}",
            f"    artefatti : {', '.join(change['files'])}",
            f"    differenze: {change.get('diff') or 'non disponibili'}",
            f"    pacchetto : {change['case_dir']}",
        ]
    lines.append("=" * 72)
    return "\n".join(lines)
