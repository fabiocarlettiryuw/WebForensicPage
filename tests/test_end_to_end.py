"""Prova dell'intero flusso: acquisizione, sigillo, marca, verifica, manomissione.

Il server HTTP locale evita qualsiasi dipendenza dalla rete: il test descrive
il comportamento del programma, non lo stato di un sito esterno.
"""
from __future__ import annotations

import hashlib
import http.server
import json
import threading
from pathlib import Path

import pytest

from webforensicpage.manifest import (
    MANIFEST_NAME,
    append_custody,
    build_manifest,
    seal_manifest,
    verify_custody,
    write_manifest,
)
from webforensicpage.pipeline import acquire
from webforensicpage.verify import verify_package

PAGINA = b"""<!doctype html>
<html lang="it"><head><meta charset="utf-8"><title>Pagina di prova</title></head>
<body><h1>Contenuto da acquisire</h1><p>Riga di testo contestata.</p></body></html>
"""


class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(PAGINA)))
        self.end_headers()
        self.wfile.write(PAGINA)

    def log_message(self, *args):  # silenzia il log su stderr
        return


@pytest.fixture()
def server():
    httpd = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{httpd.server_port}/pagina.php"
    httpd.shutdown()


def _marca(case_dir: Path, local_tsa) -> None:
    """Appone al pacchetto un token emesso dalla TSA di laboratorio."""
    manifest_bytes = (case_dir / MANIFEST_NAME).read_bytes()
    digest = hashlib.sha256(manifest_bytes).digest()
    tokens = case_dir / "timestamps"
    tokens.mkdir(exist_ok=True)
    (tokens / "laboratorio.tsr").write_bytes(local_tsa["issue"](digest))


def test_acquisizione_e_verifica(server, tmp_path, local_tsa):
    riepilogo = acquire(server, tmp_path, operator="tester", case_reference="TEST/2026",
                        tsa_names=[], render=False, make_report=True)
    case_dir = Path(riepilogo["case_dir"])

    assert (case_dir / "raw" / "response.body").read_bytes() == PAGINA
    assert (case_dir / MANIFEST_NAME).is_file()
    assert (case_dir / "relazione-tecnica.md").is_file()
    assert riepilogo["files"] > 0

    _marca(case_dir, local_tsa)
    esito = verify_package(case_dir, ca_file=local_tsa["ca_file"])
    assert esito["verdict"] == "INTEGRO"
    assert esito["files"]["mismatched"] == []
    assert esito["files"]["missing"] == []
    assert esito["custody"]["ok"] is True
    assert esito["proven_existence_before"]


def test_manomissione_di_un_file_viene_rilevata(server, tmp_path, local_tsa):
    riepilogo = acquire(server, tmp_path, tsa_names=[], render=False, make_report=False)
    case_dir = Path(riepilogo["case_dir"])
    _marca(case_dir, local_tsa)

    bersaglio = case_dir / "raw" / "response.body"
    bersaglio.write_bytes(PAGINA.replace(b"contestata", b"modificata"))

    esito = verify_package(case_dir, ca_file=local_tsa["ca_file"])
    assert esito["verdict"] == "ALTERATO"
    assert any(item["path"] == "raw/response.body" for item in esito["files"]["mismatched"])


def test_manomissione_del_manifesto_invalida_la_marca(server, tmp_path, local_tsa):
    riepilogo = acquire(server, tmp_path, tsa_names=[], render=False, make_report=False)
    case_dir = Path(riepilogo["case_dir"])
    _marca(case_dir, local_tsa)

    manifest = json.loads((case_dir / MANIFEST_NAME).read_text(encoding="utf-8"))
    manifest["target_url"] = "https://sito-diverso.example/"
    (case_dir / MANIFEST_NAME).write_text(json.dumps(manifest), encoding="utf-8")

    esito = verify_package(case_dir, ca_file=local_tsa["ca_file"])
    assert esito["verdict"] != "INTEGRO"
    assert any(not token["ok"] for token in esito["timestamps"])


def test_file_aggiunto_al_pacchetto_viene_segnalato(server, tmp_path, local_tsa):
    riepilogo = acquire(server, tmp_path, tsa_names=[], render=False, make_report=False)
    case_dir = Path(riepilogo["case_dir"])
    _marca(case_dir, local_tsa)
    (case_dir / "raw" / "aggiunto.txt").write_text("file introdotto dopo il sigillo")

    esito = verify_package(case_dir, ca_file=local_tsa["ca_file"])
    assert "raw/aggiunto.txt" in esito["files"]["unexpected"]


def test_la_relazione_tecnica_e_classificata_come_derivata(server, tmp_path, local_tsa):
    riepilogo = acquire(server, tmp_path, tsa_names=[], render=False, make_report=True)
    case_dir = Path(riepilogo["case_dir"])
    _marca(case_dir, local_tsa)

    esito = verify_package(case_dir, ca_file=local_tsa["ca_file"])
    assert "relazione-tecnica.md" in esito["files"]["derived"]
    assert esito["files"]["unexpected"] == []
    assert esito["verdict"] == "INTEGRO"


def test_catena_di_custodia_rileva_la_rimozione_di_un_evento(tmp_path):
    case_dir = tmp_path / "caso"
    case_dir.mkdir()
    for evento in ("apertura", "acquisizione", "chiusura"):
        append_custody(case_dir, evento, actor="tester")
    assert verify_custody(case_dir)["ok"] is True

    chain_path = case_dir / "chain-of-custody.json"
    chain = json.loads(chain_path.read_text(encoding="utf-8"))
    del chain[1]
    chain_path.write_text(json.dumps(chain), encoding="utf-8")
    assert verify_custody(case_dir)["ok"] is False


def test_due_acquisizioni_ravvicinate_non_si_sovrascrivono(server, tmp_path):
    primo = acquire(server, tmp_path, tsa_names=[], render=False, make_report=False)
    secondo = acquire(server, tmp_path, tsa_names=[], render=False, make_report=False)
    assert primo["case_dir"] != secondo["case_dir"]
    assert Path(primo["case_dir"]).is_dir()
    assert primo["acquisition_id"] != secondo["acquisition_id"]


def test_manifesto_canonico_ha_impronta_stabile(tmp_path):
    (tmp_path / "dato.txt").write_text("contenuto")
    manifest = build_manifest(tmp_path, "https://esempio.it")
    _, payload, digest = write_manifest(tmp_path, manifest)
    assert hashlib.sha256(payload).hexdigest() == digest
    sealed = seal_manifest(tmp_path, manifest, digest, [])
    assert json.loads(sealed.read_text(encoding="utf-8"))["merkle_root"] == manifest["merkle_root"]
