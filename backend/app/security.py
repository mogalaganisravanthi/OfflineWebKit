import ipaddress
import socket
from urllib.parse import urlsplit, urlunsplit


class UnsafeDestination(ValueError):
    pass


def validate_url(url: str) -> str:
    if not isinstance(url, str) or len(url) > 2048:
        raise UnsafeDestination("Enter a valid website URL.")
    try:
        parsed = urlsplit(url.strip())
        port = parsed.port
    except ValueError as exc:
        raise UnsafeDestination("The website URL is malformed.") from exc

    scheme = parsed.scheme.lower()
    host = (parsed.hostname or "").rstrip(".").lower()
    if scheme not in {"http", "https"}:
        raise UnsafeDestination("Only HTTP and HTTPS websites are supported.")
    if not host or parsed.username or parsed.password:
        raise UnsafeDestination("Enter a URL with a public hostname and no credentials.")
    if port is not None and port != (80 if scheme == "http" else 443):
        raise UnsafeDestination("Custom ports are not supported.")
    if host in {"localhost", "localhost.localdomain", "metadata.google.internal"} or host.endswith(
        (".localhost", ".local", ".internal", ".test")
    ):
        raise UnsafeDestination("Private and local network destinations are blocked.")

    try:
        literal = ipaddress.ip_address(host)
    except ValueError:
        literal = None
    if literal is not None:
        if not literal.is_global:
            raise UnsafeDestination("Private and local network destinations are blocked.")
    else:
        try:
            results = socket.getaddrinfo(host, port or (443 if scheme == "https" else 80))
        except socket.gaierror as exc:
            raise UnsafeDestination("The website hostname could not be resolved.") from exc
        if not results:
            raise UnsafeDestination("The website hostname has no public address.")
        for result in results:
            address = result[4][0].split("%", 1)[0]
            try:
                ip = ipaddress.ip_address(address)
            except ValueError as exc:
                raise UnsafeDestination("The website resolved to an invalid address.") from exc
            if not ip.is_global:
                raise UnsafeDestination("Private and local network destinations are blocked.")

    path = parsed.path or "/"
    return urlunsplit((scheme, parsed.netloc, path, parsed.query, ""))


def same_origin(first: str, second: str) -> bool:
    a, b = urlsplit(first), urlsplit(second)
    try:
        def effective_port(parsed):
            return parsed.port or (443 if parsed.scheme == "https" else 80)
        ports_match = effective_port(a) == effective_port(b)
    except ValueError:
        return False
    return (
        parsed_origin(a) == parsed_origin(b)
        and ports_match
    )


def parsed_origin(parsed):
    return (parsed.scheme.lower(), (parsed.hostname or "").lower())
