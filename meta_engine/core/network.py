"""Works on managed networks: the computer's own certificates and proxy, and errors that say what is blocked.

Institutions often read encrypted traffic with their own certificate, which they install on each computer. Python
trusts only its own list, so every request would fail there while the browser works.
"""

from __future__ import annotations

import ctypes
import os
import re
import ssl
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any
from urllib.parse import urlparse
from urllib.request import getproxies

import httpx

_NAMES = ("HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY")
LOCAL = "localhost,127.0.0.1,::1"
_ours: dict[str, str] = {}  # what this module put in the environment, so that a proxy set by the person is left alone
_lock = threading.Lock()
_checked = 0.0
_trusts_system = False

# What the app needs, with an address that shows whether it gets through, and who has to be allowed
SERVICES = [
    ("program", "The AI program (Ollama)", None, "github.com and release-assets.githubusercontent.com"),
    ("models", "AI models for this computer", "https://registry.ollama.ai/v2/library/qwen3.5/manifests/4b", "registry.ollama.ai and *.r2.cloudflarestorage.com"),
    ("gemini", "Google Gemini", "https://generativelanguage.googleapis.com/$discovery/rest?version=v1beta", "generativelanguage.googleapis.com"),
    ("pubmed", "PubMed", "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/einfo.fcgi?retmode=json", "eutils.ncbi.nlm.nih.gov"),
    ("openalex", "OpenAlex", "https://api.openalex.org/works?per-page=1&select=id", "api.openalex.org"),
    ("europepmc", "Europe PMC", "https://www.ebi.ac.uk/europepmc/webservices/rest/search?query=ext_id:1&format=json&pageSize=1", "www.ebi.ac.uk"),
    ("clinicaltrials", "ClinicalTrials.gov", "https://clinicaltrials.gov/api/v2/version", "clinicaltrials.gov"),
    ("crossref", "Crossref", "https://api.crossref.org/works?rows=0", "api.crossref.org"),
    ("datacite", "DataCite", "https://api.datacite.org/heartbeat", "api.datacite.org"),
]


def is_local_address(url: str) -> bool:
    """This computer. A proxy must never see what is sent there, and could not deliver it."""
    return (urlparse(url).hostname or "").lower() in ("localhost", "127.0.0.1", "::1")


def use_system_certificates() -> None:
    """Trust what this computer trusts, as its browser does. Checks stay fully on."""
    global _trusts_system
    if _trusts_system or os.environ.get("SSL_CERT_FILE") or os.environ.get("SSL_CERT_DIR"):
        return
    import truststore

    truststore.inject_into_ssl()
    _trusts_system = True


def _mac_proxy_file() -> str | None:
    try:
        text = subprocess.run(["/usr/sbin/scutil", "--proxy"], capture_output=True, text=True, timeout=5).stdout  # noqa: S603
    except (OSError, subprocess.SubprocessError):
        return None
    if re.search(r"ProxyAutoConfigEnable\s*:\s*1", text) and (found := re.search(r"ProxyAutoConfigURLString\s*:\s*(\S+)", text)):
        return found[1]
    return "http://wpad/wpad.dat" if re.search(r"ProxyAutoDiscoveryEnable\s*:\s*1", text) else None


def read_proxy_file(script: str, url: str) -> str | None:
    """Let macOS itself run a proxy file (PAC) for one address."""
    cf = ctypes.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
    net = ctypes.CDLL("/System/Library/Frameworks/CFNetwork.framework/CFNetwork")
    ref, utf8 = ctypes.c_void_p, 0x08000100

    def function(library: Any, name: str, result: Any, *arguments: Any) -> Any:
        f = getattr(library, name)
        f.restype, f.argtypes = result, arguments
        return f

    text = function(cf, "CFStringCreateWithCString", ref, ref, ctypes.c_char_p, ctypes.c_uint32)
    address = function(cf, "CFURLCreateWithString", ref, ref, ref, ref)
    release = function(cf, "CFRelease", None, ref)
    count = function(cf, "CFArrayGetCount", ctypes.c_long, ref)
    item = function(cf, "CFArrayGetValueAtIndex", ref, ref, ctypes.c_long)
    get = function(cf, "CFDictionaryGetValue", ref, ref, ref)
    c_string = function(cf, "CFStringGetCString", ctypes.c_bool, ref, ctypes.c_char_p, ctypes.c_long, ctypes.c_uint32)
    describe = function(cf, "CFCopyDescription", ref, ref)
    run = function(net, "CFNetworkCopyProxiesForAutoConfigurationScript", ref, ref, ref, ctypes.POINTER(ref))

    def value(entry: Any, key: str) -> str:
        found = get(entry, ref.in_dll(net, key))
        if not found:
            return ""
        out = ctypes.create_string_buffer(1024)
        if c_string(found, out, 1024, utf8) if key != "kCFProxyPortNumberKey" else False:
            return out.value.decode()
        shown = describe(found)  # a number has no plain text of its own
        c_string(shown, out, 1024, utf8)
        release(shown)
        numbers = re.search(r"value = \+?(\d+)", out.value.decode())
        return numbers[1] if numbers else ""

    source, plain = text(None, script.encode(), utf8), text(None, url.encode(), utf8)
    target, problem = address(None, plain, None), ref()
    try:
        proxies = run(source, target, ctypes.byref(problem))
        if not proxies:
            return None
        try:
            for n in range(count(proxies)):
                entry = item(proxies, n)
                host = value(entry, "kCFProxyHostNameKey")
                if not host:
                    return None  # go straight there
                if "SOCKS" not in value(entry, "kCFProxyTypeKey"):
                    return f"http://{host}:{value(entry, 'kCFProxyPortNumberKey') or 80}"
        finally:
            release(proxies)
    finally:
        for made in (source, plain, target):
            release(made)
        if problem:
            release(problem)
    return None


def _from_proxy_file() -> str | None:
    if sys.platform != "darwin" or not (where := _mac_proxy_file()):
        return None
    try:
        with httpx.Client(trust_env=False, timeout=4.0, follow_redirects=True) as client:
            answer = client.get(where)
            answer.raise_for_status()
        return read_proxy_file(answer.text, "https://registry.ollama.ai/")
    except Exception:  # noqa: BLE001 - away from the institution the file cannot be read, and then there is no proxy either
        return None


def use_system_proxy(*, now: bool = False) -> None:
    """Put this computer's proxy where every part of the app finds it, Ollama included. Looks again after a change of network."""
    global _checked
    with _lock:
        if not now and time.monotonic() - _checked < 60 and _checked:
            return
        for name, value in _ours.items():
            if os.environ.get(name) == value:
                del os.environ[name]
        _ours.clear()
        _checked = time.monotonic()
        if any(os.environ.get(n) or os.environ.get(n.lower()) for n in (*_NAMES[:2], "ALL_PROXY")):
            return
        from meta_engine.core.config import get_settings

        typed = (get_settings().proxy_url or "").strip()
        found = {"http": typed, "https": typed} if typed else {k: v for k, v in getproxies().items() if k in ("http", "https")}
        if not found.get("https") and (proxy := _from_proxy_file()):
            found = {"http": proxy, "https": proxy}
        for scheme, proxy in found.items():
            _ours[f"{scheme.upper()}_PROXY"] = proxy if "://" in proxy else f"http://{proxy}"
        if _ours and not (os.environ.get("NO_PROXY") or os.environ.get("no_proxy")):
            _ours["NO_PROXY"] = LOCAL
        os.environ.update(_ours)


def prepare() -> None:
    """Once at the start of the app."""
    use_system_certificates()
    use_system_proxy()


def proxy_in_use() -> str | None:
    address = getproxies().get("https")
    if not address:
        return None
    parts = urlparse(address if "://" in address else f"http://{address}")
    return f"{parts.hostname}:{parts.port}" if parts.port else parts.hostname  # never a password


def _causes(exc: BaseException) -> list[BaseException]:
    found: list[BaseException] = []
    step: BaseException | None = exc
    while step is not None and step not in found:
        found.append(step)
        step = step.__cause__ or step.__context__
    return found


def explain(exc: BaseException, host: str = "") -> str:
    """Why a service could not be reached, in words that help the person or their IT team."""
    import socket

    try:
        host = getattr(exc, "request", None).url.host or host  # type: ignore[union-attr]
    except (RuntimeError, AttributeError):
        pass
    host = host or "the service"
    causes = _causes(exc)
    text = " ".join(str(c) for c in causes).lower()
    if isinstance(exc, httpx.HTTPStatusError):
        code = exc.response.status_code
        if code == 407:
            return "Your network's proxy asks for a sign-in, which Murph cannot give. Ask your IT team."
        if code in (403, 451, 511) or "text/html" in exc.response.headers.get("content-type", ""):
            return f"{host} is blocked by this network (answer {code})."
        return f"{host} answered with error {code}. Try again later."
    if "407" in text or "proxy authentication" in text:
        return "Your network's proxy asks for a sign-in, which Murph cannot give. Ask your IT team."
    if any(isinstance(c, ssl.SSLError) for c in causes) and "certificate" in text or "certificate_verify_failed" in text or "x509" in text:
        return f"This computer does not trust the certificate shown for {host}. Your network probably replaces it. Ask your IT team."
    if isinstance(exc, httpx.ProxyError):
        return f"The network's proxy refused the connection to {host}."
    if any(isinstance(c, socket.gaierror) for c in causes) or "no such host" in text:
        return f"{host} was not found. You are offline, or this network blocks the name."
    if isinstance(exc, httpx.TimeoutException) or "timed out" in text or "timeout" in text:
        return f"{host} did not answer in time. The network may be blocking it."
    return f"There was no connection to {host}. Check your internet connection. If other websites open, this network probably blocks it."


def _try(url: str) -> str:
    """Empty when the service gets through."""
    host = urlparse(url).hostname or ""
    try:
        with httpx.Client(timeout=12.0, follow_redirects=True) as client, client.stream("GET", url) as answer:
            answer.raise_for_status()
            if "text/html" in answer.headers.get("content-type", ""):  # a filter's own page instead of the service
                return f"{host} is blocked: the network shows its own page instead."
            if "/manifests/" not in url:
                next(answer.iter_bytes(1024), b"")
                return ""
            # The model itself comes from another server than its description
            answer.read()
            largest = max(answer.json()["layers"], key=lambda part: part["size"])["digest"]
        return _try(f"{url.split('/manifests/')[0]}/blobs/{largest}")
    except (httpx.HTTPError, OSError) as exc:
        return explain(exc, host)
    except (ValueError, KeyError, TypeError):
        return f"{host} gave an answer that is not its own. The network may be changing it."


def check(program_url: str) -> list[dict[str, Any]]:
    """Try everything the app needs, all at once."""
    use_system_proxy(now=True)
    urls = [url or program_url for _, _, url, _ in SERVICES]
    with ThreadPoolExecutor(len(urls)) as pool:
        problems = list(pool.map(_try, urls))
    return [{"id": i, "name": name, "problem": problem, "allow": allow} for (i, name, _, allow), problem in zip(SERVICES, problems)]
