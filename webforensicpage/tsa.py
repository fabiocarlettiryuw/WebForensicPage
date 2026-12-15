"""Marca temporale RFC 3161: richiesta, salvataggio e verifica del token.

Il token (.tsr) e' un oggetto CMS SignedData che incapsula una struttura TSTInfo
contenente l'impronta sottoposta (messageImprint) e l'ora di emissione (genTime)
firmata dalla Time Stamp Authority. Verificare il token significa:

  1. ricalcolare l'impronta del dato e confrontarla con il messageImprint;
  2. verificare la firma della TSA sugli attributi firmati;
  3. verificare che il certificato della TSA risalga a una radice fidata.

I punti 1 e 2 sono eseguiti in Python; il punto 3 richiede un trust anchor
esterno e viene delegato a `openssl ts -verify` quando viene fornito un CA file.
"""
from __future__ import annotations

import hashlib
import os
import secrets
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

import requests
from asn1crypto import algos, cms, core, tsp
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec, padding, rsa
from cryptography.x509 import load_der_x509_certificate

# TSA RFC 3161 pubbliche e gratuite, utili per test e per il doppio ancoraggio.
# ATTENZIONE: nessuna di queste emette marche temporali QUALIFICATE ai sensi di
# eIDAS. Per un'acquisizione destinata a un giudizio si usa --tsa con l'endpoint
# del proprio QTSP (Aruba, Actalis, InfoCert, Namirial...), che richiede
# credenziali. Vedi docs/metodologia.md.
PUBLIC_TSA = {
    "digicert": "http://timestamp.digicert.com",
    "sectigo": "http://timestamp.sectigo.com",
    "certum": "http://time.certum.pl",
    "apple": "http://timestamp.apple.com/ts01",
    "entrust": "http://timestamp.entrust.net/TSS/RFC3161sha2TS",
    "globalsign": "http://timestamp.globalsign.com/tsa/r6advanced1",
}

DEFAULT_TSA = ["digicert", "sectigo", "certum"]

CONTENT_TYPE_QUERY = "application/timestamp-query"
CONTENT_TYPE_REPLY = "application/timestamp-reply"


class TimestampError(RuntimeError):
    """Errore nella richiesta o nella verifica della marca temporale."""


@dataclass
class TimestampResult:
    """Esito di una richiesta di marca temporale a una singola TSA."""

    name: str
    url: str
    ok: bool
    token_path: str | None = None
    gen_time: str | None = None
    serial: str | None = None
    policy: str | None = None
    tsa_name: str | None = None
    hash_algorithm: str | None = None
    accuracy_seconds: float | None = None
    error: str | None = None
    nonce: str | None = None

    def as_dict(self) -> dict:
        return {k: v for k, v in self.__dict__.items() if v is not None}


def build_request(digest: bytes, hash_algorithm: str = "sha256", nonce: int | None = None,
                  cert_req: bool = True, policy: str | None = None) -> tuple[bytes, int]:
    """Costruisce una TimeStampReq DER per l'impronta indicata."""
    if nonce is None:
        nonce = int.from_bytes(secrets.token_bytes(16), "big")
    request = {
        "version": "v1",
        "message_imprint": tsp.MessageImprint(
            {
                "hash_algorithm": algos.DigestAlgorithm({"algorithm": hash_algorithm}),
                "hashed_message": digest,
            }
        ),
        "nonce": core.Integer(nonce),
        "cert_req": cert_req,
    }
    if policy:
        request["req_policy"] = core.ObjectIdentifier(policy)
    return tsp.TimeStampReq(request).dump(), nonce


def request_timestamp(digest: bytes, url: str, name: str = "tsa", timeout: int = 30,
                      hash_algorithm: str = "sha256", out_dir: Path | None = None,
                      auth: tuple[str, str] | None = None) -> TimestampResult:
    """Invia la richiesta alla TSA e salva il token restituito."""
    der_request, nonce = build_request(digest, hash_algorithm=hash_algorithm)
    try:
        response = requests.post(
            url,
            data=der_request,
            headers={
                "Content-Type": CONTENT_TYPE_QUERY,
                "Accept": CONTENT_TYPE_REPLY,
                "User-Agent": "WebForensicPage/0.1 (RFC3161 client)",
            },
            timeout=timeout,
            auth=auth,
        )
        response.raise_for_status()
    except requests.RequestException as exc:
        return TimestampResult(name=name, url=url, ok=False, error=_errore_breve(exc, url))

    try:
        parsed = tsp.TimeStampResp.load(response.content)
        status = parsed["status"]["status"].native
        if status not in ("granted", "granted_with_mods"):
            info = parsed["status"]["status_string"].native
            return TimestampResult(name=name, url=url, ok=False,
                                   error=f"TSA ha rifiutato: {status} {info}")
        token = parsed["time_stamp_token"]
        tst_info = _extract_tst_info(token)
    except Exception as exc:  # noqa: BLE001 - la risposta e' dato non fidato
        return TimestampResult(name=name, url=url, ok=False, error=f"parsing: {exc}")

    # Il nonce lega questa risposta a questa richiesta: se non torna identico,
    # la risposta potrebbe essere un replay di un token precedente.
    returned_nonce = tst_info["nonce"].native
    if returned_nonce is not None and returned_nonce != nonce:
        return TimestampResult(name=name, url=url, ok=False,
                               error="nonce non corrispondente (possibile replay)")

    token_path = None
    if out_dir is not None:
        out_dir.mkdir(parents=True, exist_ok=True)
        token_path = out_dir / f"{name}.tsr"
        token_path.write_bytes(token.dump())
        token_path = str(token_path.name)

    accuracy = _accuracy_seconds(tst_info)
    return TimestampResult(
        name=name,
        url=url,
        ok=True,
        token_path=token_path,
        gen_time=tst_info["gen_time"].native.isoformat(),
        serial=str(tst_info["serial_number"].native),
        policy=tst_info["policy"].native,
        tsa_name=_tsa_name(tst_info, token),
        hash_algorithm=tst_info["message_imprint"]["hash_algorithm"]["algorithm"].native,
        accuracy_seconds=accuracy,
        nonce=hex(nonce),
    )


def stamp_everywhere(digest: bytes, tsa_names: list[str], out_dir: Path,
                     custom: dict[str, str] | None = None,
                     auth: tuple[str, str] | None = None) -> list[TimestampResult]:
    """Richiede la marca a piu' TSA indipendenti.

    Piu' marche da autorita' diverse rendono il reperto robusto rispetto alla
    cessazione o alla contestazione di una singola autorita'.
    """
    endpoints: dict[str, str] = {}
    for name in tsa_names:
        if custom and name in custom:
            endpoints[name] = custom[name]
        elif name in PUBLIC_TSA:
            endpoints[name] = PUBLIC_TSA[name]
        elif "://" in name:
            endpoints[_slug(name)] = name
        else:
            raise TimestampError(f"TSA sconosciuta: {name}")
    return [
        request_timestamp(digest, url, name=name, out_dir=out_dir, auth=auth)
        for name, url in endpoints.items()
    ]


def verify_token(token_bytes: bytes, expected_digest: bytes | None = None,
                 ca_file: Path | None = None,
                 data_file: Path | None = None) -> dict:
    """Verifica un token RFC 3161. Restituisce un esito strutturato."""
    report: dict = {"checks": {}, "info": {}, "ok": False}
    try:
        token = cms.ContentInfo.load(token_bytes)
        tst_info = _extract_tst_info(token)
    except Exception as exc:  # noqa: BLE001
        report["checks"]["parsing"] = f"FALLITO: {exc}"
        return report
    report["checks"]["parsing"] = "OK"

    imprint = tst_info["message_imprint"]
    algorithm = imprint["hash_algorithm"]["algorithm"].native
    hashed = imprint["hashed_message"].native
    report["info"] = {
        "gen_time": tst_info["gen_time"].native.isoformat(),
        "serial": str(tst_info["serial_number"].native),
        "policy": tst_info["policy"].native,
        "hash_algorithm": algorithm,
        "message_imprint": hashed.hex(),
        "accuracy_seconds": _accuracy_seconds(tst_info),
        "ordering": bool(tst_info["ordering"].native),
        "tsa_name": _tsa_name(tst_info, token),
    }

    if expected_digest is not None:
        match = hashed == expected_digest
        report["checks"]["message_imprint"] = "OK" if match else (
            "FALLITO: l'impronta marcata non coincide con quella del dato")
    elif data_file is not None:
        computed = hashlib.new(algorithm.replace("-", "_"), data_file.read_bytes()).digest()
        match = hashed == computed
        report["checks"]["message_imprint"] = "OK" if match else "FALLITO"

    signature_check = _verify_cms_signature(token)
    report["checks"].update(signature_check["checks"])
    report["info"]["signer"] = signature_check.get("signer")
    report["info"]["certificate_chain"] = signature_check.get("chain", [])

    if ca_file is not None:
        report["checks"]["trust_anchor"] = _openssl_verify(token_bytes, ca_file, data_file,
                                                           expected_digest)
    else:
        report["checks"]["trust_anchor"] = (
            "NON VERIFICATO: nessun CA file fornito; la firma e' coerente con il "
            "certificato incluso nel token ma la catena di fiducia non e' stata risolta")

    report["ok"] = all(
        str(value).startswith("OK")
        for key, value in report["checks"].items()
        if key != "trust_anchor"
    ) and not str(report["checks"]["trust_anchor"]).startswith("FALLITO")
    return report


# --------------------------------------------------------------------------- #
# Funzioni interne
# --------------------------------------------------------------------------- #

def _errore_breve(exc: Exception, url: str) -> str:
    """Riduce l'errore di rete a una riga leggibile nel log dell'operatore."""
    host = url.split("//")[-1].split("/")[0]
    testo = str(exc).lower()
    if "name or service not known" in testo or "nodename nor servname" in testo \
            or "failed to resolve" in testo:
        return f"rete: nome {host} non risolvibile"
    if "timed out" in testo or "timeout" in testo:
        return f"rete: nessuna risposta da {host} entro il tempo previsto"
    if "connection refused" in testo:
        return f"rete: connessione rifiutata da {host}"
    if "certificate" in testo or "ssl" in testo:
        return f"rete: errore TLS verso {host}"
    if "proxy" in testo:
        return f"rete: il proxy ha rifiutato la connessione a {host}"
    return f"rete: {type(exc).__name__} verso {host}"


def _slug(url: str) -> str:
    return "".join(ch if ch.isalnum() else "-" for ch in url.split("//")[-1])[:40].strip("-")


def _extract_tst_info(token: cms.ContentInfo) -> tsp.TSTInfo:
    """Estrae il TSTInfo incapsulato nel SignedData del token."""
    signed_data = token["content"]
    encapsulated = signed_data["encap_content_info"]["content"]
    # asn1crypto riconosce il content type eContentType=id-ct-TSTInfo e lo
    # espone gia' parsato; in caso contrario si caricano i byte grezzi.
    parsed = getattr(encapsulated, "parsed", None)
    if isinstance(parsed, tsp.TSTInfo):
        return parsed
    return tsp.TSTInfo.load(_encapsulated_bytes(signed_data))


def _encapsulated_bytes(signed_data) -> bytes:
    """Byte del eContent, ossia cio' su cui e' calcolato il message-digest."""
    encapsulated = signed_data["encap_content_info"]["content"]
    if hasattr(encapsulated, "contents"):
        return encapsulated.contents
    return bytes(encapsulated)


def _accuracy_seconds(tst_info: tsp.TSTInfo) -> float | None:
    accuracy = tst_info["accuracy"]
    if accuracy.native is None:
        return None
    seconds = accuracy["seconds"].native or 0
    millis = accuracy["millis"].native or 0
    micros = accuracy["micros"].native or 0
    return seconds + millis / 1_000 + micros / 1_000_000


def _tsa_name(tst_info: tsp.TSTInfo, token: cms.ContentInfo) -> str | None:
    try:  # il campo tsa e' opzionale e di forma variabile
        if tst_info["tsa"].native is not None:
            return tst_info["tsa"].native["directory_name"] if isinstance(
                tst_info["tsa"].native, dict) else str(tst_info["tsa"].native)
    except Exception:  # noqa: BLE001 - si ripiega sul certificato incluso
        return _subject_from_token(token)
    return _subject_from_token(token)


def _subject_from_token(token: cms.ContentInfo) -> str | None:
    try:
        certificates = token["content"]["certificates"]
        if certificates:
            return certificates[0].chosen["tbs_certificate"]["subject"].human_friendly
    except Exception:  # noqa: BLE001
        return None
    return None


def _verify_cms_signature(token: cms.ContentInfo) -> dict:
    """Verifica la firma della TSA sugli attributi firmati del token."""
    out: dict = {"checks": {}}
    try:
        signed_data = token["content"]
        signer_info = signed_data["signer_infos"][0]
        certificates = [c.chosen for c in signed_data["certificates"]]
    except Exception as exc:  # noqa: BLE001
        out["checks"]["struttura_cms"] = f"FALLITO: {exc}"
        return out

    out["chain"] = [
        {
            "subject": cert["tbs_certificate"]["subject"].human_friendly,
            "issuer": cert["tbs_certificate"]["issuer"].human_friendly,
            "serial": str(cert["tbs_certificate"]["serial_number"].native),
            "not_before": cert["tbs_certificate"]["validity"]["not_before"].native.isoformat(),
            "not_after": cert["tbs_certificate"]["validity"]["not_after"].native.isoformat(),
        }
        for cert in certificates
    ]

    signer_cert = _match_signer_certificate(signer_info, certificates)
    if signer_cert is None:
        out["checks"]["certificato_firmatario"] = (
            "FALLITO: il certificato del firmatario non e' incluso nel token")
        return out
    out["checks"]["certificato_firmatario"] = "OK"
    out["signer"] = signer_cert["tbs_certificate"]["subject"].human_friendly

    signed_attrs = signer_info["signed_attrs"]
    if signed_attrs.native is None:
        out["checks"]["attributi_firmati"] = "FALLITO: signedAttrs assenti"
        return out

    digest_algorithm = signer_info["digest_algorithm"]["algorithm"].native
    content_bytes = _encapsulated_bytes(signed_data)
    expected_md = hashlib.new(digest_algorithm.replace("-", "_"), content_bytes).digest()
    attr_md = None
    for attribute in signed_attrs:
        if attribute["type"].native == "message_digest":
            attr_md = attribute["values"][0].native
    if attr_md is None:
        out["checks"]["attributi_firmati"] = "FALLITO: message-digest assente"
        return out
    out["checks"]["attributi_firmati"] = (
        "OK" if attr_md == expected_md
        else "FALLITO: il message-digest non corrisponde al TSTInfo incapsulato")

    # La firma copre il DER dei signedAttrs ricodificato con tag SET OF (RFC 5652).
    to_verify = signed_attrs.untag().dump()
    signature = signer_info["signature"].native
    algorithm = signer_info["signature_algorithm"]
    try:
        public_key = load_der_x509_certificate(signer_cert.dump()).public_key()
        _verify_signature(public_key, signature, to_verify, algorithm, digest_algorithm)
        out["checks"]["firma_tsa"] = "OK"
    except InvalidSignature:
        out["checks"]["firma_tsa"] = "FALLITO: firma non valida"
    except Exception as exc:  # noqa: BLE001
        out["checks"]["firma_tsa"] = f"NON VERIFICATO: {exc}"
    return out


def _match_signer_certificate(signer_info, certificates):
    sid = signer_info["sid"]
    if sid.name == "issuer_and_serial_number":
        serial = sid.chosen["serial_number"].native
        issuer = sid.chosen["issuer"]
        for cert in certificates:
            tbs = cert["tbs_certificate"]
            if tbs["serial_number"].native == serial and tbs["issuer"] == issuer:
                return cert
    else:
        key_id = sid.chosen.native
        for cert in certificates:
            if cert.key_identifier == key_id:
                return cert
    return certificates[0] if certificates else None


def _verify_signature(public_key, signature: bytes, data: bytes,
                      algorithm: algos.SignedDigestAlgorithm, digest_algorithm: str) -> None:
    hash_name = digest_algorithm.replace("-", "").lower()
    hash_map = {
        "sha1": hashes.SHA1(),
        "sha256": hashes.SHA256(),
        "sha384": hashes.SHA384(),
        "sha512": hashes.SHA512(),
    }
    chosen_hash = hash_map.get(hash_name, hashes.SHA256())
    algo_name = algorithm["algorithm"].native

    if isinstance(public_key, rsa.RSAPublicKey):
        if "pss" in str(algo_name).lower():
            public_key.verify(
                signature, data,
                padding.PSS(mgf=padding.MGF1(chosen_hash), salt_length=chosen_hash.digest_size),
                chosen_hash,
            )
        else:
            public_key.verify(signature, data, padding.PKCS1v15(), chosen_hash)
    elif isinstance(public_key, ec.EllipticCurvePublicKey):
        public_key.verify(signature, data, ec.ECDSA(chosen_hash))
    else:
        raise TypeError(f"algoritmo di chiave non gestito: {type(public_key).__name__}")


def _openssl_verify(token_bytes: bytes, ca_file: Path, data_file: Path | None,
                    expected_digest: bytes | None) -> str:
    """Delega a openssl la verifica della catena di fiducia fino alla radice."""
    if not Path(ca_file).is_file():
        return f"FALLITO: CA file non trovato: {ca_file}"
    with tempfile.TemporaryDirectory() as tmp:
        tsr = Path(tmp) / "token.tsr"
        tsr.write_bytes(token_bytes)
        base = ["openssl", "ts", "-verify", "-in", str(tsr), "-CAfile", str(ca_file)]
        if data_file is not None:
            base += ["-data", str(data_file)]
        elif expected_digest is not None:
            base += ["-digest", expected_digest.hex()]
        # Un .tsr puo' contenere il TimeStampToken (ContentInfo) oppure l'intera
        # TimeStampResp: si prova prima la forma token, poi quella completa.
        attempts = [base + ["-token_in"], base]
        last = ""
        for command in attempts:
            try:
                result = subprocess.run(command, capture_output=True, text=True, timeout=60,
                                        env={**os.environ, "LC_ALL": "C"}, check=False)
            except FileNotFoundError:
                return "NON VERIFICATO: openssl non disponibile"
            except subprocess.TimeoutExpired:
                return "NON VERIFICATO: timeout di openssl"
            output = (result.stdout + result.stderr).strip()
            if result.returncode == 0 and "OK" in output:
                return "OK: catena verificata fino alla radice fornita"
            last = output
    return f"FALLITO: {last[:300]}"
