from urllib.parse import urljoin

import requests

from ..config import MAX_REDIRECTS, REQUEST_TIMEOUT, USER_AGENT
from ..security import UnsafeDestination, validate_url


class FetchError(RuntimeError):
    pass


def close_response(response):
    session = getattr(response, "_offlinewebkit_session", None)
    response.close()
    if session is not None:
        session.close()


def fetch(url: str, *, allow_error_status: bool = False):
    current = validate_url(url)
    session = requests.Session()
    session.trust_env = False
    headers = {"User-Agent": USER_AGENT}
    try:
        for _ in range(MAX_REDIRECTS + 1):
            current = validate_url(current)
            response = None
            try:
                response = session.get(
                    current,
                    headers=headers,
                    timeout=REQUEST_TIMEOUT,
                    allow_redirects=False,
                    stream=True,
                )
            except requests.RequestException as exc:
                raise FetchError(f"Unable to retrieve the website: {exc}") from exc
            if response.is_redirect or response.is_permanent_redirect:
                location = response.headers.get("Location")
                response.close()
                if not location:
                    raise FetchError("The website returned an invalid redirect.")
                current = urljoin(current, location)
                validate_url(current)
                continue
            response.url = current
            if not allow_error_status:
                response.raise_for_status()
            response._offlinewebkit_session = session
            return response
        raise FetchError("The website redirected too many times.")
    except (FetchError, UnsafeDestination, requests.HTTPError) as exc:
        if response is not None:
            response.close()
        session.close()
        if isinstance(exc, UnsafeDestination):
            raise
        if isinstance(exc, FetchError):
            raise
        raise FetchError(f"The website returned an HTTP error: {exc}") from exc


def read_limited(response, limit: int):
    chunks = []
    total = 0
    try:
        for chunk in response.iter_content(chunk_size=64 * 1024):
            if not chunk:
                continue
            total += len(chunk)
            if total > limit:
                raise FetchError("The resource exceeded the configured size limit.")
            chunks.append(chunk)
        return b"".join(chunks)
    except requests.RequestException as exc:
        raise FetchError(f"Unable to read the website resource: {exc}") from exc
    finally:
        close_response(response)
