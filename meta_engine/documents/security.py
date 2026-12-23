"""SSRF- and DNS-rebinding-hardened HTTP acquisition for scientific documents.

Security guarantees:
- Validates URL scheme (http/https only) and non-empty hostname.
- Rejects loopback, private, link-local, multicast, reserved, unspecified, cloud-metadata,
  IPv4-mapped IPv6, and non-global IP representations.
- Resolves DNS ONCE per hop and rejects mixed public/private answers.
- PINS the actual TCP socket connection to the verified public IP while preserving TLS SNI
  and full certificate verification (defends against DNS rebinding TOCTOU).
- Re-validates every redirect destination, enforces redirect limit, timeout, max byte size,
  and allowed Content-Type prefix.
- Never disables TLS verification. Never permits file:// or internal services.
"""

from __future__ import annotations

import http.client
import ipaddress
import re
import socket
import ssl
from typing import Callable, Iterable
from urllib.parse import urljoin, urlparse

DEFAULT_MAX_BYTES = 20 * 1024 * 1024
DEFAULT_TIMEOUT_S = 15.0
DEFAULT_MAX_REDIRECTS = 5
_REDIRECT_CODES = frozenset({301, 302, 303, 307, 308})
_BAD_HOST_RE = re.compile(r"^(?:localhost|.*\.local|.*\.localhost|metadata\.google\.internal)$", re.IGNORECASE)
_CLOUD_METADATA_IPS = frozenset({
    ipaddress.ip_address("169.254.169.254"),
    ipaddress.ip_address("100.100.100.200"),
})


class UnsafeURLError(ValueError):
    """Raised when a URL or resolved IP fails SSRF / DNS-rebinding validation."""


class AcquisitionError(RuntimeError):
    """Raised when safe retrieval fails due to size, timeout, redirect loop, or content type."""


def _unwrap_ip(addr: str) -> ipaddress.IPv4Address | ipaddress.IPv6Address:
    ip = ipaddress.ip_address(addr.split("%", 1)[0])
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        return ip.ipv4_mapped
    return ip


def is_public_ip(addr: str) -> bool:
    """Return True iff `addr` represents a strictly global, non-metadata IP address."""
    try:
        ip = _unwrap_ip(addr)
    except ValueError:
        return False
    if ip in _CLOUD_METADATA_IPS:
        return False
    if ip.is_loopback or ip.is_private or ip.is_link_local or ip.is_multicast or ip.is_reserved or ip.is_unspecified:
        return False
    return bool(ip.is_global)


def resolve_and_validate_host(
    url: str,
    *,
    resolver: Callable[..., list[tuple]] = socket.getaddrinfo,
) -> tuple[str, int, str, str]:
    """Validate URL and resolve DNS once; reject mixed public/private answers.

    Returns `(scheme, port, hostname, pinned_public_ip)`.
    """
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        raise UnsafeURLError(f"Unsupported URL scheme: {parsed.scheme!r}")
    if parsed.username or parsed.password:
        raise UnsafeURLError("URLs with embedded credentials are not allowed.")
    host = (parsed.hostname or "").strip().lower()
    if not host or _BAD_HOST_RE.fullmatch(host):
        raise UnsafeURLError(f"Blocked hostname: {host!r}")

    port = parsed.port if parsed.port is not None else (443 if parsed.scheme == "https" else 80)
    if port < 1 or port > 65535:
        raise UnsafeURLError(f"Invalid port: {port}")

    # Direct IP literal check (including IPv4-mapped IPv6 and unusual forms)
    stripped = host.strip("[]")
    literal_ip = None
    try:
        literal_ip = _unwrap_ip(stripped)
    except ValueError:
        literal_ip = None
    if literal_ip is not None:
        if not is_public_ip(str(literal_ip)):
            raise UnsafeURLError(f"Blocked non-public IP literal: {literal_ip}")
        return parsed.scheme, port, host, str(literal_ip)

    try:
        infos = resolver(host, port, type=socket.SOCK_STREAM)
    except OSError as exc:
        raise UnsafeURLError(f"DNS resolution failed for {host!r}: {exc}") from exc

    ips = sorted({str(info[4][0]).split("%", 1)[0] for info in infos if info and info[4]})
    if not ips:
        raise UnsafeURLError(f"No IP addresses resolved for {host!r}")
    bad = [ip for ip in ips if not is_public_ip(ip)]
    if bad:
        raise UnsafeURLError(f"Blocked DNS answer containing non-public IP(s) for {host!r}: {bad}")
    return parsed.scheme, port, host, ips[0]


def _open_pinned_connection(
    scheme: str,
    port: int,
    hostname: str,
    pinned_ip: str,
    timeout: float,
) -> http.client.HTTPConnection:
    """Connect directly to `pinned_ip` with full TLS SNI/certificate verification against `hostname`."""
    family = socket.AF_INET6 if ":" in pinned_ip else socket.AF_INET
    raw_sock = socket.socket(family, socket.SOCK_STREAM)
    raw_sock.settimeout(timeout)
    raw_sock.connect((pinned_ip, port))
    if scheme == "https":
        ctx = ssl.create_default_context()
        ctx.check_hostname = True
        ctx.verify_mode = ssl.CERT_REQUIRED
        sock = ctx.wrap_socket(raw_sock, server_hostname=hostname)
        conn = http.client.HTTPSConnection(hostname, port=port, timeout=timeout, context=ctx)
        conn.sock = sock
        return conn
    conn = http.client.HTTPConnection(hostname, port=port, timeout=timeout)
    conn.sock = raw_sock
    return conn


def safe_fetch_bytes(
    url: str,
    *,
    allowed_content_types: Iterable[str] = ("application/xml", "text/xml", "application/pdf", "text/html"),
    max_bytes: int = DEFAULT_MAX_BYTES,
    timeout: float = DEFAULT_TIMEOUT_S,
    max_redirects: int = DEFAULT_MAX_REDIRECTS,
    headers: dict[str, str] | None = None,
    resolver: Callable[..., list[tuple]] = socket.getaddrinfo,
    connector: Callable[[str, int, str, str, float], http.client.HTTPConnection] = _open_pinned_connection,
) -> tuple[bytes, str, str]:
    """Fetch bytes safely with DNS-rebinding pinning and per-hop redirect validation.

    Returns `(body_bytes, final_url, content_type)`.
    """
    current_url = url
    req_headers = {"User-Agent": "DALIL/2.0 (systematic review document intelligence)", **(headers or {})}
    allowed_prefixes = tuple(ct.lower() for ct in allowed_content_types)

    for _hop in range(max_redirects + 1):
        scheme, port, hostname, pinned_ip = resolve_and_validate_host(current_url, resolver=resolver)
        parsed = urlparse(current_url)
        target = parsed.path or "/"
        if parsed.query:
            target = f"{target}?{parsed.query}"

        conn = connector(scheme, port, hostname, pinned_ip, timeout)
        try:
            conn.request("GET", target, headers={**req_headers, "Host": hostname})
            resp = conn.getresponse()
            if resp.status in _REDIRECT_CODES:
                loc = resp.getheader("Location")
                if not loc:
                    raise AcquisitionError(f"Redirect ({resp.status}) missing Location header")
                current_url = urljoin(current_url, loc)
                continue
            if resp.status != 200:
                raise AcquisitionError(f"HTTP {resp.status} for {current_url}")
            ctype = (resp.getheader("Content-Type") or "").split(";", 1)[0].strip().lower()
            if allowed_prefixes and ctype not in allowed_prefixes:
                raise AcquisitionError(f"Disallowed Content-Type {ctype!r} for {current_url}")
            cl_hdr = resp.getheader("Content-Length")
            if cl_hdr and cl_hdr.isdigit() and int(cl_hdr) > max_bytes:
                raise AcquisitionError(f"Response Content-Length {cl_hdr} exceeds limit {max_bytes}")
            chunks: list[bytes] = []
            total = 0
            while True:
                chunk = resp.read(65536)
                if not chunk:
                    break
                total += len(chunk)
                if total > max_bytes:
                    raise AcquisitionError(f"Response exceeded max size ({max_bytes} bytes)")
                chunks.append(chunk)
            return b"".join(chunks), current_url, ctype
        finally:
            conn.close()

    raise AcquisitionError(f"Exceeded max redirects ({max_redirects}) for {url}")
