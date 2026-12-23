# DALIL P2 — Acquisition Security Report

Implementation: `meta_engine/documents/security.py` (`is_public_ip`, `resolve_and_validate_host`, `_open_pinned_connection`, `safe_fetch_bytes`).

- **DNS-rebinding defense (P1 review requirement):** Resolves DNS **once** per hop, validates **every** returned IP (rejecting mixed public/private answers), and **pins the raw TCP socket directly to the verified public IP** with TLS SNI (`server_hostname=hostname`) and full certificate verification (`ssl.CERT_REQUIRED`, `check_hostname=True`).
- **Blocked destinations:** `http`/`https` only (blocks `file://`, `ftp://`), embedded credentials rejected, `localhost`/`*.local`/`metadata.google.internal`, loopback (`127.0.0.1`, `::1`), private (`10.0.0.0/8`, `192.168.0.0/16`), link-local, multicast, reserved, unspecified, cloud metadata (`169.254.169.254`, `100.100.100.200`), and IPv4-mapped IPv6 (`::ffff:127.0.0.1`).
- **Per-hop redirect & resource guards:** Re-validates every redirect destination, caps redirects (`max_redirects=5`), enforces timeout (`15s`), response size (`20 MB` default), and Content-Type allowlist.
- **Real defect caught & fixed during corrective pass:** `UnsafeURLError` (subclass of `ValueError`) was initially caught inside the literal-IP `try/except ValueError` block and fell through to DNS lookup; fixed immediately and covered by `test_dns_rebinding_pinning_and_redirect_guards`.
