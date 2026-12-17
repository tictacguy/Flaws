"""Size-limited downloads for content that comes from third-party sites."""
import requests

MAX_PAGE_BYTES = 5 * 1024 * 1024
MAX_IMAGE_BYTES = 10 * 1024 * 1024


class ResponseTooLarge(Exception):
    pass


def fetch_limited(url: str, max_bytes: int, timeout: float, headers: dict | None = None):
    """GET url and read at most max_bytes of the body.

    Returns (response, body). Raises ResponseTooLarge if the body is bigger,
    so a huge or endless response can't fill memory or disk.
    """
    with requests.get(url, headers=headers, timeout=timeout, stream=True) as r:
        declared = r.headers.get("Content-Length", "")
        if declared.isdigit() and int(declared) > max_bytes:
            raise ResponseTooLarge(f"{url}: {declared} bytes, limit {max_bytes}")
        body = bytearray()
        for chunk in r.iter_content(64 * 1024):
            body += chunk
            if len(body) > max_bytes:
                raise ResponseTooLarge(f"{url}: more than {max_bytes} bytes")
        return r, bytes(body)
