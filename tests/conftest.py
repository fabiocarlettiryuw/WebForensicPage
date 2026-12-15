"""Fixture condivise: una TSA locale creata con openssl per i test offline.

I test non devono dipendere da autorita' esterne: una TSA di laboratorio rende
la suite ripetibile, veloce e utilizzabile anche in CI senza rete.
"""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

TSA_CONFIG = """[ tsa ]
default_tsa = tsa_config1
[ tsa_config1 ]
dir = {dir}
serial = {dir}/tsaserial
crypto_device = builtin
signer_cert = {dir}/tsa.crt
certs = {dir}/ca.crt
signer_key = {dir}/tsa.key
signer_digest = sha256
default_policy = 1.3.6.1.4.1.99999.1.1
digests = sha256, sha384, sha512
accuracy = secs:1
clock_precision_digits = 0
ordering = yes
tsa_name = yes
ess_cert_id_chain = no
"""

CERT_EXTENSIONS = """basicConstraints=CA:FALSE
keyUsage=critical,digitalSignature,nonRepudiation
extendedKeyUsage=critical,timeStamping
subjectKeyIdentifier=hash
"""


def _run(command: list[str], cwd: Path) -> None:
    result = subprocess.run(command, cwd=cwd, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise RuntimeError(f"{' '.join(command)} -> {result.stderr[:400]}")


@pytest.fixture(scope="session")
def local_tsa(tmp_path_factory) -> dict:
    """Crea una CA e una TSA locali e restituisce un emettitore di token."""
    if shutil.which("openssl") is None:
        pytest.skip("openssl non disponibile")

    lab = tmp_path_factory.mktemp("tsa-lab")
    (lab / "tsaserial").write_text("01\n")
    (lab / "ext.cnf").write_text(CERT_EXTENSIONS)
    (lab / "tsa.cnf").write_text(TSA_CONFIG.format(dir=lab.as_posix()))

    _run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes",
          "-keyout", "ca.key", "-out", "ca.crt", "-days", "3650",
          "-subj", "/C=IT/O=WebForensicPage Lab/CN=WebForensicPage Test Root CA"], lab)
    _run(["openssl", "req", "-newkey", "rsa:2048", "-nodes",
          "-keyout", "tsa.key", "-out", "tsa.csr",
          "-subj", "/C=IT/O=WebForensicPage Lab/CN=WebForensicPage Test TSA"], lab)
    _run(["openssl", "x509", "-req", "-in", "tsa.csr", "-CA", "ca.crt", "-CAkey", "ca.key",
          "-CAcreateserial", "-out", "tsa.crt", "-days", "1825",
          "-extfile", "ext.cnf", "-sha256"], lab)

    def issue(digest: bytes) -> bytes:
        """Emette un TimeStampToken per l'impronta indicata."""
        from asn1crypto import tsp

        from webforensicpage.tsa import build_request

        request, _ = build_request(digest)
        (lab / "request.tsq").write_bytes(request)
        _run(["openssl", "ts", "-reply", "-queryfile", "request.tsq",
              "-config", "tsa.cnf", "-section", "tsa_config1", "-out", "response.tsr"], lab)
        response = tsp.TimeStampResp.load((lab / "response.tsr").read_bytes())
        return response["time_stamp_token"].dump()

    return {"dir": lab, "ca_file": lab / "ca.crt", "issue": issue}
