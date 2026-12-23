"""Build check: a network like an institution's, with its own certificate installed on the computer and a proxy file."""

import http.server
import ssl
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

import httpx

from meta_engine.core import network


def run(*command: str) -> None:
    subprocess.run(command, check=True, capture_output=True)  # noqa: S603


def main() -> None:
    folder = Path(tempfile.mkdtemp())
    at = {n: str(folder / n) for n in ("ca.key", "ca.pem", "site.key", "site.csr", "site.pem", "ca.cnf", "site.cnf")}
    Path(at["ca.cnf"]).write_text("[req]\ndistinguished_name=d\nx509_extensions=v\nprompt=no\n[d]\nCN=Build check network\n[v]\nbasicConstraints=critical,CA:TRUE\nkeyUsage=critical,keyCertSign,cRLSign\nsubjectKeyIdentifier=hash\n")
    Path(at["site.cnf"]).write_text("subjectAltName=DNS:localhost\nextendedKeyUsage=serverAuth\nbasicConstraints=CA:FALSE\n")
    run("openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "30", "-keyout", at["ca.key"], "-out", at["ca.pem"], "-config", at["ca.cnf"])
    run("openssl", "req", "-newkey", "rsa:2048", "-nodes", "-keyout", at["site.key"], "-out", at["site.csr"], "-subj", "/CN=localhost", "-config", at["ca.cnf"])
    run("openssl", "x509", "-req", "-in", at["site.csr"], "-CA", at["ca.pem"], "-CAkey", at["ca.key"], "-CAcreateserial", "-days", "30", "-out", at["site.pem"], "-extfile", at["site.cnf"])
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(at["site.pem"], at["site.key"])
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), http.server.SimpleHTTPRequestHandler)
    server.socket = context.wrap_socket(server.socket, server_side=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"https://localhost:{server.server_port}/"

    if sys.platform == "darwin":
        run("sudo", "security", "add-trusted-cert", "-d", "-r", "trustRoot", "-k", "/Library/Keychains/System.keychain", at["ca.pem"])
    else:
        run("certutil", "-addstore", "Root", at["ca.pem"])
    try:
        httpx.get(url, trust_env=False)
        raise SystemExit("Python already trusted the certificate, so this check proves nothing.")
    except httpx.ConnectError as exc:
        print("before:", network.explain(exc))
        assert "does not trust the certificate" in network.explain(exc)
    network.use_system_certificates()
    assert httpx.get(url, trust_env=False).status_code == 200
    print("after: the computer's own certificate is accepted")
    try:
        httpx.get("https://self-signed.badssl.com/", timeout=20)
        raise SystemExit("A certificate that nobody vouches for was accepted.")
    except httpx.TransportError as exc:
        print("still refused:", network.explain(exc))

    if sys.platform == "darwin":
        script = 'function FindProxyForURL(url, host) { return host == "registry.ollama.ai" ? "PROXY proxy.example.org:8080; DIRECT" : "DIRECT"; }'
        assert network.read_proxy_file(script, "https://registry.ollama.ai/") == "http://proxy.example.org:8080", network.read_proxy_file(script, "https://registry.ollama.ai/")
        assert network.read_proxy_file(script, "https://example.org/") is None
        assert network.read_proxy_file("this is not a script {", "https://example.org/") is None
        print("proxy file understood")


if __name__ == "__main__":
    main()
