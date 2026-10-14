"""Pinned-IP HTTPS transport for untrusted public company websites.

Resolve once, reject every non-global address, then establish TLS to a selected
validated address while verifying the ORIGINAL hostname by SNI/certificate.
No proxy, plaintext redirect, DNS rebinding, cross-origin redirect, or cookies.
"""
from __future__ import annotations
import http.client
import ipaddress
import socket
import ssl
import urllib.parse


class UnsafeDestination(ValueError):
    pass


class AliasCandidate(UnsafeDestination):
    """A www alias is discovery only; callers must check its own robots and identity."""
    def __init__(self, url: str):
        super().__init__("Cross-origin www alias requires separate verification")
        self.url = url


def validate_url(url: str, *, host: str | None = None) -> urllib.parse.SplitResult:
    p = urllib.parse.urlsplit(url)
    if (p.scheme != "https" or not p.hostname or p.username or p.password
            or p.port not in (None, 443) or len(url) > 5000):
        raise UnsafeDestination("Only bounded credential-free HTTPS URLs on port 443 are permitted")
    hostname = p.hostname.lower().rstrip(".")
    if not hostname or hostname == "localhost" or hostname.endswith((".local", ".internal", ".localhost")):
        raise UnsafeDestination("Non-public hostname")
    if host is not None and hostname != host.lower().rstrip("."):
        raise UnsafeDestination("Cross-origin URL")
    return p


def safe_addresses(host: str, resolver=socket.getaddrinfo) -> tuple[str, ...]:
    try:
        infos = resolver(host, 443, type=socket.SOCK_STREAM)
    except (OSError, ValueError) as exc:
        raise UnsafeDestination("Unable to resolve permitted host") from exc
    addresses = sorted({row[4][0] for row in infos})
    if not addresses:
        raise UnsafeDestination("No addresses")
    try:
        if any(not ipaddress.ip_address(a).is_global for a in addresses):
            raise UnsafeDestination("DNS includes a non-global IP address")
    except ValueError as exc:
        raise UnsafeDestination("Invalid resolved IP address") from exc
    return tuple(addresses)


class _PinnedConnection(http.client.HTTPSConnection):
    def __init__(self, host: str, ip: str, *, timeout: float):
        super().__init__(host, port=443, timeout=timeout, context=ssl.create_default_context())
        self.ip = ip

    def connect(self):
        plain = socket.create_connection((self.ip, 443), timeout=self.timeout)
        try:
            self.sock = self._context.wrap_socket(plain, server_hostname=self.host)
        except BaseException:
            plain.close()
            raise


def fetch(url: str, *, timeout: float = 5.0, max_bytes: int = 850_000,
          user_agent: str = "FjordTrace/1.0", redirects: int = 2,
          headers: dict[str, str] | None = None, reserve_redirect=None) -> tuple[str, int, bytes, str]:
    root = validate_url(url)
    if headers and (root.hostname != "pam-stilling-feed.nav.no" or
                    set(headers) - {"Authorization", "If-Modified-Since"} or
                    any("\r" in v or "\n" in v for v in headers.values())):
        raise UnsafeDestination("Custom headers only permitted for the official NAV feed")
    origin = root.hostname
    current = url
    for hop in range(redirects + 1):
        p = validate_url(current, host=origin)
        if hop and reserve_redirect:
            reserve_redirect(current)
        addresses = safe_addresses(p.hostname)
        connection = _PinnedConnection(p.hostname, addresses[0], timeout=timeout)
        try:
            path = urllib.parse.urlunsplit(("", "", p.path or "/", p.query, ""))
            connection.request("GET", path, headers={
                "User-Agent": user_agent, "Accept": "application/json,text/html,application/xml,text/xml;q=0.8",
                "Connection": "close", "Accept-Encoding": "identity", "Cookie": "", **(headers or {})})
            response = connection.getresponse()
            status = response.status
            if status in (301, 302, 303, 307, 308):
                location = response.getheader("Location")
                if not location:
                    raise UnsafeDestination("Redirect without location")
                current = urllib.parse.urljoin(current, location)
                destination = validate_url(current)
                if (destination.hostname != origin and
                    destination.hostname.removeprefix("www.") == origin.removeprefix("www.")):
                    raise AliasCandidate(current)
                validate_url(current, host=origin)
                continue
            content_length = response.getheader("Content-Length")
            if content_length and int(content_length) > max_bytes:
                raise UnsafeDestination("Response exceeds body cap")
            body = response.read(max_bytes + 1)
            if len(body) > max_bytes:
                raise UnsafeDestination("Response exceeds body cap")
            return current, status, body, response.getheader("Content-Type", "application/octet-stream").split(";")[0]
        finally:
            connection.close()
    raise UnsafeDestination("Too many redirects")
