"""Validation for AI server addresses a user types in (Ollama, OpenAI-compatible).

Two layers:
  normalize_base_url()  static checks when settings are saved: http(s) only, no
                        user:password@, no query/fragment, sane length; trailing
                        slash removed.
  check_destination()   run before every request: resolves the host and refuses
                        addresses that must never be called (cloud metadata,
                        link-local, unspecified, multicast). Loopback and private
                        networks are allowed only when ALLOW_PRIVATE_AI_ADDRESSES
                        is true (the self-hosted default), because "local AI"
                        legitimately lives there.

Requests made with these URLs never follow redirects and only ever hit the
provider's own API paths, and raw responses are never passed back to the browser.
That keeps a configurable address from becoming a general URL fetcher.
"""

from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urlsplit, urlunsplit

from app.services.llm.errors import AIError

MAX_URL_LENGTH = 300

# Never reachable, whatever the policy: cloud metadata services and similar.
_ALWAYS_BLOCKED = [
    ipaddress.ip_network("169.254.0.0/16"),     # link-local, incl. AWS/GCP/Azure metadata 169.254.169.254
    ipaddress.ip_network("100.100.100.200/32"),  # Alibaba Cloud metadata
    ipaddress.ip_network("0.0.0.0/8"),
    ipaddress.ip_network("fe80::/10"),
    ipaddress.ip_network("fd00:ec2::254/128"),    # AWS IPv6 metadata
]


def normalize_base_url(raw: str) -> str:
    url = (raw or "").strip()
    if not url:
        raise AIError("Enter the address of your AI server, for example http://localhost:11434.", "unsafe_url")
    if len(url) > MAX_URL_LENGTH or any(ch.isspace() or ord(ch) < 32 for ch in url):
        raise AIError("That address doesn't look right. Use something like http://localhost:11434.", "unsafe_url")
    if "://" not in url:
        url = "http://" + url
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https"):
        raise AIError("The address must start with http:// or https://.", "unsafe_url")
    if parts.username or parts.password or "@" in parts.netloc:
        raise AIError("Remove the username or password from the address. Keys go in the API key box.", "unsafe_url")
    if not parts.hostname:
        raise AIError("The address is missing a server name, for example localhost.", "unsafe_url")
    if parts.query or parts.fragment:
        raise AIError("The address can't contain ? or # parts.", "unsafe_url")
    try:
        parts.port  # noqa: B018 - raises ValueError on a bad port
    except ValueError as exc:
        raise AIError("The port in the address isn't a valid number.", "unsafe_url") from exc
    path = parts.path.rstrip("/")
    normalized = urlunsplit((parts.scheme, parts.netloc.lower(), path, "", ""))
    _check_literal(parts.hostname)
    return normalized


def _check_literal(host: str) -> None:
    try:
        ip = ipaddress.ip_address(host.strip("[]"))
    except ValueError:
        return
    if _never_allowed(ip):
        raise AIError("That address points at a protected system address and can't be used.", "unsafe_url")


def _never_allowed(ip: ipaddress._BaseAddress) -> bool:
    if ip.is_multicast or ip.is_unspecified:
        return True
    return any(ip in net for net in _ALWAYS_BLOCKED if net.version == ip.version)


def _is_private(ip: ipaddress._BaseAddress) -> bool:
    return ip.is_loopback or ip.is_private or ip.is_reserved or ip.is_link_local


def check_destination(base_url: str, allow_private: bool) -> None:
    """Resolve the host now and refuse unsafe destinations. Call right before each request."""
    host = urlsplit(base_url).hostname or ""
    port = urlsplit(base_url).port or 80
    try:
        infos = socket.getaddrinfo(host, port, proto=socket.IPPROTO_TCP)
    except (socket.gaierror, UnicodeError) as exc:
        raise AIError(
            f"We couldn't find a server called '{host}'. Check the address in Settings.", "unreachable"
        ) from exc
    for info in infos:
        ip = ipaddress.ip_address(info[4][0].split("%")[0])
        if _never_allowed(ip):
            raise AIError("That address points at a protected system address and can't be used.", "unsafe_url")
        if not allow_private and _is_private(ip):
            raise AIError(
                "This server doesn't allow AI addresses on its private network. Use a publicly reachable "
                "address, or ask the person running Creative Roulette to allow private addresses.",
                "unsafe_url",
            )
