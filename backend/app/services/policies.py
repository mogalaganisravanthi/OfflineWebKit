from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser

from ..config import USER_AGENT
from .fetch import FetchError, close_response, fetch, read_limited


def allowed_by_robots(url: str, cache: dict[str, object]) -> bool:
    parsed = urlsplit(url)
    origin = f"{parsed.scheme}://{parsed.netloc}"
    if origin not in cache:
        robots_url = f"{origin}/robots.txt"
        try:
            response = fetch(robots_url, allow_error_status=True)
            if response.status_code == 404:
                close_response(response)
                text = ""
            elif response.status_code >= 400:
                close_response(response)
                cache[origin] = False
                return False
            else:
                text = read_limited(response, 256 * 1024).decode("utf-8", errors="replace")
            parser = RobotFileParser(robots_url)
            parser.parse(text.splitlines())
            cache[origin] = parser
        except FetchError:
            cache[origin] = False
            return False
    parser = cache[origin]
    return bool(parser and parser.can_fetch(USER_AGENT, url))
