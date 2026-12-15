"""Prove del monitoraggio periodico: rilevamento delle variazioni e diff."""
from __future__ import annotations

import http.server
import json
import threading

import pytest

from webforensicpage.monitor import (
    LOG_NAME,
    STATE_NAME,
    compare,
    content_fingerprint,
    monitor,
    summarize,
)

STATO = {"corpo": b"<html><body><p>Versione iniziale del comunicato.</p></body></html>"}


class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        corpo = STATO["corpo"]
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)

    def log_message(self, *args):
        return


@pytest.fixture()
def server():
    STATO["corpo"] = b"<html><body><p>Versione iniziale del comunicato.</p></body></html>"
    httpd = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{httpd.server_port}/comunicato.php"
    httpd.shutdown()


def test_nessuna_variazione_su_contenuto_stabile(server, tmp_path):
    stato = monitor(server, tmp_path, interval_seconds=0, runs=2, tsa_names=[],
                    render=False, make_report=False)
    assert stato["checks"] == 2
    assert stato["changes"] == 0

    righe = [json.loads(r) for r in (tmp_path / LOG_NAME).read_text().splitlines()]
    assert len(righe) == 2
    assert righe[1]["changed"] is False


def test_variazione_rilevata_e_documentata(server, tmp_path):
    monitor(server, tmp_path, interval_seconds=0, runs=1, tsa_names=[],
            render=False, make_report=False)
    STATO["corpo"] = b"<html><body><p>Testo sostituito dopo la contestazione.</p></body></html>"
    stato = monitor(server, tmp_path, interval_seconds=0, runs=1, tsa_names=[],
                    render=False, make_report=False)

    assert stato["checks"] == 2
    assert stato["changes"] == 1
    variazione = stato["change_log"][0]
    assert "raw/response.body" in variazione["files"]

    diff_path = tmp_path / "variazioni" / variazione["diff"]
    assert diff_path.is_file()
    contenuto = diff_path.read_text(encoding="utf-8")
    assert "Versione iniziale" in contenuto
    assert "Testo sostituito" in contenuto


def test_lo_stato_sopravvive_alla_ripresa(server, tmp_path):
    monitor(server, tmp_path, interval_seconds=0, runs=1, tsa_names=[],
            render=False, make_report=False)
    primo = json.loads((tmp_path / STATE_NAME).read_text(encoding="utf-8"))
    monitor(server, tmp_path, interval_seconds=0, runs=1, tsa_names=[],
            render=False, make_report=False)
    secondo = json.loads((tmp_path / STATE_NAME).read_text(encoding="utf-8"))
    assert secondo["started_at_utc"] == primo["started_at_utc"]
    assert secondo["checks"] == 2


def test_confronto_ignora_lo_screenshot():
    prima = {"rendered/text.txt": "aa", "rendered/screenshot.png": "11"}
    dopo = {"rendered/text.txt": "aa", "rendered/screenshot.png": "22"}
    assert compare(prima, dopo) == []


def test_confronto_rileva_il_testo_visibile():
    assert compare({"rendered/text.txt": "aa"}, {"rendered/text.txt": "bb"}) == [
        "rendered/text.txt"]


def test_impronta_di_contenuto_su_pacchetto_parziale(tmp_path):
    (tmp_path / "raw").mkdir()
    (tmp_path / "raw" / "response.body").write_bytes(b"ciao")
    impronte = content_fingerprint(tmp_path)
    assert list(impronte) == ["raw/response.body"]
    assert len(impronte["raw/response.body"]) == 64


def test_riepilogo_senza_monitoraggio(tmp_path):
    assert "Nessun monitoraggio" in summarize(tmp_path)
