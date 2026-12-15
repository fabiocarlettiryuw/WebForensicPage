"""Raccolta dei dati di contesto: DNS, TLS, WHOIS, header HTTP, ora di sistema.

Questi elementi documentano la PROVENIENZA del contenuto acquisito: senza di
essi il pacchetto dimostra solo che certi byte esistevano a una certa data, non
che quei byte provenissero da quel dominio e da quel server.
"""
from __future__ import annotations

import json
import socket
import ssl
import struct
import subprocess
import time
from datetime import datetime, timezone
from urllib.parse import urlparse

RECORD_TYPES = ("A", "AAAA", "NS", "MX", "TXT", "CNAME", "SOA", "CAA")
NTP_SERVERS = ("time.cloudflare.com", "pool.ntp.org", "time.nist.gov")


def collect(url: str, timeout: int = 10, run_traceroute: bool = False) -> dict:
    """Raccoglie tutti i dati di contesto per l'URL indicato."""
    parsed = urlparse(url)
    host = parsed.hostname or ""
    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    data: dict = {
        "url": url,
        "scheme": parsed.scheme,
        "host": host,
        "port": port,
        "collected_at_utc": datetime.now(timezone.utc).isoformat(),
    }
    if not host:
        data["error"] = "host non determinabile dall'URL"
        return data
    data["dns"] = dns_records(host, timeout=timeout)
    data["resolved_addresses"] = resolve_addresses(host, port)
    if parsed.scheme == "https":
        data["tls"] = tls_certificate(host, port, timeout=timeout)
    data["whois"] = whois_raw(host, timeout=timeout)
    data["clock"] = clock_reference()
    if run_traceroute:
        data["traceroute"] = traceroute(host)
    return data


def dns_records(host: str, timeout: int = 10) -> dict[str, object]:
    """Interroga i principali record DNS, annotando lo stato DNSSEC."""
    try:
        import dns.flags
        import dns.resolver
    except ImportError:
        return {"error": "dnspython non installato"}

    resolver = dns.resolver.Resolver()
    resolver.timeout = timeout
    resolver.lifetime = timeout
    out: dict[str, object] = {"nameservers_used": list(resolver.nameservers)}
    for record_type in RECORD_TYPES:
        try:
            answer = resolver.resolve(host, record_type, raise_on_no_answer=False)
            if answer.rrset is None:
                continue
            out[record_type] = [item.to_text() for item in answer]
            if record_type == "A":
                out["A_ttl"] = answer.rrset.ttl
                out["dnssec_ad_flag"] = bool(answer.response.flags & dns.flags.AD)
        except Exception as exc:  # noqa: BLE001 - l'assenza di record non e' un errore
            out.setdefault("errors", {})[record_type] = str(exc)  # type: ignore[union-attr]
    return out


def resolve_addresses(host: str, port: int) -> list[dict]:
    """Risolve il nome in indirizzi IP, con reverse lookup quando disponibile."""
    results: list[dict] = []
    try:
        for family, _type, _proto, _canon, sockaddr in socket.getaddrinfo(host, port):
            address = sockaddr[0]
            if any(r["address"] == address for r in results):
                continue
            entry = {
                "address": address,
                "family": "IPv6" if family == socket.AF_INET6 else "IPv4",
            }
            try:
                entry["reverse"] = socket.gethostbyaddr(address)[0]
            except Exception:  # noqa: BLE001
                entry["reverse"] = None
            results.append(entry)
    except Exception as exc:  # noqa: BLE001
        results.append({"error": str(exc)})
    return results


def tls_certificate(host: str, port: int = 443, timeout: int = 10) -> dict:
    """Scarica e descrive il certificato TLS presentato dal server."""
    out: dict = {}
    context = ssl.create_default_context()
    try:
        with socket.create_connection((host, port), timeout=timeout) as raw, \
                context.wrap_socket(raw, server_hostname=host) as tls:
            out["protocol"] = tls.version()
            out["cipher"] = tls.cipher()
            der = tls.getpeercert(binary_form=True)
            peer = tls.getpeercert()
    except Exception as exc:  # noqa: BLE001
        return {"error": str(exc)}

    out["peer_certificate"] = peer
    try:
        from cryptography.hazmat.primitives import hashes as crypto_hashes
        from cryptography.x509 import load_der_x509_certificate

        certificate = load_der_x509_certificate(der)
        out["subject"] = certificate.subject.rfc4514_string()
        out["issuer"] = certificate.issuer.rfc4514_string()
        out["serial_number"] = format(certificate.serial_number, "x")
        out["not_valid_before"] = certificate.not_valid_before_utc.isoformat()
        out["not_valid_after"] = certificate.not_valid_after_utc.isoformat()
        out["fingerprint_sha256"] = certificate.fingerprint(crypto_hashes.SHA256()).hex()
        out["signature_algorithm"] = certificate.signature_algorithm_oid._name
    except Exception as exc:  # noqa: BLE001
        out["parse_error"] = str(exc)
    return out


def whois_raw(host: str, timeout: int = 10) -> dict:
    """Esegue una query WHOIS sul dominio registrabile.

    Si usa il binario di sistema quando presente: l'output grezzo e' piu' facile
    da difendere in perizia rispetto al parsing di una libreria.
    """
    labels = host.split(".")
    domain = ".".join(labels[-2:]) if len(labels) >= 2 else host
    try:
        result = subprocess.run(["whois", domain], capture_output=True, text=True,
                                timeout=timeout, check=False)
        if result.returncode == 0 and result.stdout.strip():
            return {"domain": domain, "source": "whois(1)", "raw": result.stdout.strip()}
        return {"domain": domain, "error": (result.stderr or "output vuoto").strip()[:300]}
    except FileNotFoundError:
        return {"domain": domain, "error": "comando whois non disponibile"}
    except subprocess.TimeoutExpired:
        return {"domain": domain, "error": "timeout"}


def clock_reference(servers: tuple = NTP_SERVERS, timeout: int = 5) -> dict:
    """Confronta l'orologio locale con un riferimento NTP.

    Lo scarto va documentato: l'ora riportata nei log di acquisizione e' quella
    della macchina dell'operatore, non quella della TSA.
    """
    out = {
        "local_utc": datetime.now(timezone.utc).isoformat(),
        "timezone": time.tzname,
    }
    for server in servers:
        try:
            packet = b"\x1b" + 47 * b"\0"
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
                sock.settimeout(timeout)
                sent = time.time()
                sock.sendto(packet, (server, 123))
                data, _ = sock.recvfrom(1024)
                received = time.time()
            seconds = struct.unpack("!12I", data)[10] - 2208988800
            ntp_time = seconds + (received - sent) / 2
            out["ntp_server"] = server
            out["ntp_utc"] = datetime.fromtimestamp(ntp_time, timezone.utc).isoformat()
            out["offset_seconds"] = round(ntp_time - received, 3)
            return out
        except Exception as exc:  # noqa: BLE001
            out.setdefault("errors", {})[server] = str(exc)  # type: ignore[union-attr]
    return out


def traceroute(host: str, max_hops: int = 20, timeout: int = 60) -> dict:
    """Traccia il percorso di rete verso l'host (richiede traceroute/tracert)."""
    for command in (["traceroute", "-n", "-m", str(max_hops), host],
                    ["tracert", "-d", "-h", str(max_hops), host]):
        try:
            result = subprocess.run(command, capture_output=True, text=True, timeout=timeout, check=False)
            return {"command": " ".join(command), "raw": result.stdout.strip()}
        except FileNotFoundError:
            continue
        except subprocess.TimeoutExpired:
            return {"command": " ".join(command), "error": "timeout"}
    return {"error": "traceroute non disponibile"}


def as_json(data: dict) -> str:
    return json.dumps(data, indent=2, ensure_ascii=False, default=str)
