"""SSRF protection for outbound HTTPS URL fetches and redirects."""

from __future__ import annotations

import ipaddress
import socket
from collections.abc import Callable
from urllib.parse import urlparse

BLOCKED_HOSTNAMES = frozenset(
    {
        "localhost",
        "localhost.localdomain",
        "metadata.google.internal",
        "metadata.goog",
        "169.254.169.254",
    }
)

BLOCKED_HOST_SUFFIXES = (
    ".localhost",
    ".local",
    ".internal",
    ".arpa",
    ".nip.io",
    ".sslip.io",
    ".xip.io",
    ".localtest.me",
)

ResolverFn = Callable[[str], list[str]]


class SSRFError(ValueError):
    """Raised when a URL fails HTTPS or SSRF safety checks."""


def _default_resolver(host: str) -> list[str]:
    """Resolve a hostname to a list of unique IP strings."""
    try:
        infos = socket.getaddrinfo(host, None, proto=socket.IPPROTO_TCP)
    except OSError as exc:
        raise SSRFError(f"Could not resolve hostname: {host}") from exc
    ips = list({info[4][0] for info in infos if info[4]})
    if not ips:
        raise SSRFError(f"Hostname resolved to no addresses: {host}")
    return ips


def _is_forbidden_ip(ip_str: str) -> bool:
    """Return True if an IP address is private, loopback, link-local, or reserved."""
    try:
        addr = ipaddress.ip_address(ip_str.split("%", 1)[0])
    except ValueError:
        return True
    if (
        addr.is_private
        or addr.is_loopback
        or addr.is_link_local
        or addr.is_multicast
        or addr.is_reserved
        or addr.is_unspecified
    ):
        return True
    cgnat = ipaddress.ip_network("100.64.0.0/10")
    return isinstance(addr, ipaddress.IPv4Address) and addr in cgnat


def _check_hostname(host: str) -> None:
    """Validate hostname string against blocked names and suffixes."""
    lower = host.lower().rstrip(".")
    if not lower:
        raise SSRFError("URL hostname is empty.")
    if lower in BLOCKED_HOSTNAMES:
        raise SSRFError(f"Blocked internal hostname: {host}")
    if any(lower.endswith(suffix) for suffix in BLOCKED_HOST_SUFFIXES):
        raise SSRFError(f"Blocked local or rebinding hostname: {host}")


def validate_https_url(url: str, resolver: ResolverFn | None = None) -> str:
    """Validate that a URL is HTTPS and resolves only to public IP addresses."""
    parsed = urlparse(url.strip())
    if parsed.scheme.lower() != "https":
        raise SSRFError(f"Only https:// URLs are allowed (got {parsed.scheme!r}).")
    if parsed.username or parsed.password:
        raise SSRFError("URLs with embedded credentials are not allowed.")
    host = parsed.hostname
    if not host:
        raise SSRFError("URL is missing a valid hostname.")
    if parsed.port is not None and parsed.port != 443:
        raise SSRFError(f"Only default HTTPS port 443 is allowed (got {parsed.port}).")

    _check_hostname(host)

    try:
        ipaddress.ip_address(host)
        ips = [host]
    except ValueError:
        resolve_fn = resolver or _default_resolver
        ips = resolve_fn(host)

    for ip_str in ips:
        if _is_forbidden_ip(ip_str):
            raise SSRFError(f"Resolved IP address is not public: {ip_str}")
    return url.strip()
