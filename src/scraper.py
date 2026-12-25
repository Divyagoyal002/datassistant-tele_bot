import ipaddress
import socket
import time

import httpx
import trafilatura

HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; MyDataBot/1.0)"}
MAX_BYTES = 3_000_000
MAX_SECONDS = 20
MAX_REDIRECTS = 5


class BlockedAddress(ValueError):
    """The URL is not a public web page."""


def check_url(url):
    if url.scheme not in ("http", "https") or not url.host:
        raise BlockedAddress("Only http and https links are allowed")
    for info in socket.getaddrinfo(url.host, None, type=socket.SOCK_STREAM):
        if not ipaddress.ip_address(info[4][0]).is_global:
            raise BlockedAddress("Private network address")


def fetch(url):
    if "://" not in url:
        url = "https://" + url
    url = httpx.URL(url)
    deadline = time.monotonic() + MAX_SECONDS

    with httpx.Client(headers=HEADERS, timeout=10, follow_redirects=False) as client:
        for _ in range(MAX_REDIRECTS + 1):
            check_url(url)  # runs again for every redirect
            with client.stream("GET", url) as response:
                if response.has_redirect_location:
                    url = response.url.join(response.headers["location"])
                    continue
                response.raise_for_status()
                body = bytearray()
                for chunk in response.iter_bytes():
                    body += chunk
                    if len(body) > MAX_BYTES:
                        raise ValueError("Page is too large")
                    if time.monotonic() > deadline:
                        raise TimeoutError("Page took too long")
                html = body.decode(response.encoding or "utf-8", errors="replace")
            return html
    raise ValueError("Too many redirects")


def scrape(url):
    return trafilatura.extract(fetch(url))


if __name__ == "__main__":
    text = scrape("https://en.wikipedia.org/wiki/Web_scraping")
    print(text[:1000] if text else "No text found")