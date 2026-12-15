"""Verifica del ciclo completo di marcatura temporale contro una TSA locale."""
from __future__ import annotations

import hashlib

from asn1crypto import tsp

from webforensicpage.tsa import build_request, verify_token


def test_richiesta_contiene_impronta_e_nonce():
    digest = hashlib.sha256(b"dato").digest()
    der, nonce = build_request(digest)
    request = tsp.TimeStampReq.load(der)
    assert request["message_imprint"]["hashed_message"].native == digest
    assert request["nonce"].native == nonce
    assert request["cert_req"].native is True


def test_token_valido_supera_tutti_i_controlli(local_tsa):
    digest = hashlib.sha256(b"manifesto").digest()
    token = local_tsa["issue"](digest)
    esito = verify_token(token, expected_digest=digest, ca_file=local_tsa["ca_file"])
    assert esito["checks"]["parsing"] == "OK"
    assert esito["checks"]["message_imprint"] == "OK"
    assert esito["checks"]["firma_tsa"] == "OK"
    assert esito["checks"]["attributi_firmati"] == "OK"
    assert esito["checks"]["trust_anchor"].startswith("OK")
    assert esito["ok"] is True
    assert esito["info"]["gen_time"]


def test_impronta_diversa_viene_rifiutata(local_tsa):
    token = local_tsa["issue"](hashlib.sha256(b"originale").digest())
    esito = verify_token(token, expected_digest=hashlib.sha256(b"alterato").digest())
    assert esito["checks"]["message_imprint"].startswith("FALLITO")
    assert esito["ok"] is False


def test_token_manomesso_non_passa_la_verifica(local_tsa):
    digest = hashlib.sha256(b"manifesto").digest()
    token = bytearray(local_tsa["issue"](digest))
    token[-5] ^= 0xFF  # altera un byte della firma
    esito = verify_token(bytes(token), expected_digest=digest)
    assert esito["ok"] is False


def test_senza_ca_file_la_catena_resta_non_verificata(local_tsa):
    digest = hashlib.sha256(b"manifesto").digest()
    esito = verify_token(local_tsa["issue"](digest), expected_digest=digest)
    assert esito["checks"]["trust_anchor"].startswith("NON VERIFICATO")
