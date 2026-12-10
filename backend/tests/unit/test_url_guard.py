"""Unit tests for SSRF URL guard."""

from __future__ import annotations

import pytest

from app.security.url_guard import SSRFError, validate_https_url


def test_url_guard_allows_public_https() -> None:
    """Valid HTTPS URL resolving to a public IP succeeds."""
    url = validate_https_url(
        "https://firebase.google.com/pricing",
        resolver=lambda _h: ["142.250.190.46"],
    )
    assert url == "https://firebase.google.com/pricing"


@pytest.mark.parametrize(
    ("bad_url", "resolved_ips"),
    [
        ("http://example.com", ["93.184.216.34"]),
        ("file:///etc/passwd", ["93.184.216.34"]),
        ("https://localhost/admin", ["127.0.0.1"]),
        ("https://127.0.0.1/secret", ["127.0.0.1"]),
        ("https://10.0.0.1/internal", ["10.0.0.1"]),
        ("https://192.168.1.10/router", ["192.168.1.10"]),
        ("https://169.254.169.254/latest/meta-data", ["169.254.169.254"]),
        ("https://metadata.google.internal/computeMetadata", ["169.254.169.254"]),
        ("https://127.0.0.1.nip.io/rebind", ["93.184.216.34"]),
        ("https://rebind.example.com/hook", ["172.16.0.5"]),
        ("https://user:pass@example.com/auth", ["93.184.216.34"]),
        ("https://example.com:8443/custom", ["93.184.216.34"]),
        ("https://[::1]/loopback", ["::1"]),
        ("https://ipv6-ula.example/hook", ["fd00::1"]),
        ("https://cgnat.example/hook", ["100.64.0.1"]),
        ("https://empty.example/hook", ["not-an-ip"]),
    ],
)
def test_url_guard_blocks_ssrf_vectors(
    bad_url: str, resolved_ips: list[str]
) -> None:
    """Non-HTTPS schemes, private/metadata IPs, and rebinding hosts are blocked."""
    with pytest.raises(SSRFError):
        validate_https_url(bad_url, resolver=lambda _h: resolved_ips)


def test_url_guard_rejects_empty_hostname() -> None:
    """URL missing hostname fails SSRF validation."""
    with pytest.raises(SSRFError):
        validate_https_url("https:///only-path")
