"""Polite HTTP client: robots.txt, max 1 request/second per host, raw cache, no bypassing.

* robots.txt is fetched first for every host and obeyed. If it can't be read
  (401/403, a bot challenge, server error) the host is treated as disallowed.
* Requests to one host are spaced at least 1/MAX_REQUESTS_PER_SECOND seconds apart.
* Every response is cached on disk (RawStore); a cached URL is never fetched again
  unless refresh=True. This is what makes runs resumable.
* A Cloudflare/bot challenge stops the run (BlockedError). It is never retried,
  solved or worked around.
"""

import time
import urllib.robotparser
from collections.abc import Callable
from urllib.parse import urlsplit

import httpx

from hena_pipeline import MAX_REQUESTS_PER_SECOND, USER_AGENT
from hena_pipeline.store import CachedFile, RawStore


class FetchError(Exception):
    pass


class RobotsDisallowed(FetchError):
    pass


class BlockedError(FetchError):
    """The site actively refuses automated access (bot challenge / 403)."""


def _is_challenge(resp: httpx.Response) -> bool:
    if resp.headers.get("cf-mitigated", "").lower() == "challenge":
        return True
    return resp.status_code in (403, 503) and "Just a moment" in resp.text[:2000]


class PoliteClient:
    def __init__(
        self,
        store: RawStore,
        *,
        rate: float = MAX_REQUESTS_PER_SECOND,
        user_agent: str = USER_AGENT,
        transport: httpx.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
        max_retries: int = 3,
    ):
        if rate <= 0 or rate > MAX_REQUESTS_PER_SECOND:
            raise ValueError(f"rate must be in (0, {MAX_REQUESTS_PER_SECOND}] requests/second")
        self.store = store
        self.min_interval = 1.0 / rate
        self.user_agent = user_agent
        self.sleep = sleep
        self.clock = clock
        self.max_retries = max_retries
        self._last: dict[str, float] = {}
        self._robots: dict[str, urllib.robotparser.RobotFileParser | None] = {}
        self.requests_made = 0
        self.http = httpx.Client(
            headers={"User-Agent": user_agent},
            timeout=60.0,
            follow_redirects=True,
            transport=transport,
        )

    # ---------------------------------------------------------------- internals

    def _wait_turn(self, host: str) -> None:
        last = self._last.get(host)
        if last is not None:
            wait = self.min_interval - (self.clock() - last)
            if wait > 0:
                self.sleep(wait)
        self._last[host] = self.clock()

    def _request(self, url: str) -> httpx.Response:
        host = urlsplit(url).netloc
        for attempt in range(self.max_retries + 1):
            self._wait_turn(host)
            self.requests_made += 1
            resp = self.http.get(url)
            if _is_challenge(resp):
                raise BlockedError(f"{host} answered with a bot challenge for {url}")
            if resp.status_code in (429, 500, 502, 503, 504) and attempt < self.max_retries:
                retry_after = resp.headers.get("retry-after", "")
                delay = float(retry_after) if retry_after.isdigit() else 5.0 * (2**attempt)
                self.sleep(min(delay, 120.0))
                continue
            return resp
        return resp

    def _robots_for(self, url: str) -> urllib.robotparser.RobotFileParser | None:
        parts = urlsplit(url)
        origin = f"{parts.scheme}://{parts.netloc}"
        if origin not in self._robots:
            try:
                resp = self._request(f"{origin}/robots.txt")
            except BlockedError:
                self._robots[origin] = None  # can't read the rules -> disallowed
            except httpx.HTTPError:
                self._robots[origin] = None
            else:
                rp = urllib.robotparser.RobotFileParser()
                if resp.status_code == 200:
                    rp.parse(resp.text.splitlines())
                elif 400 <= resp.status_code < 500 and resp.status_code not in (401, 403):
                    rp.parse([])  # no robots.txt: everything allowed (RFC 9309)
                else:
                    self._robots[origin] = None
                    return None
                self._robots[origin] = rp
        return self._robots[origin]

    # -------------------------------------------------------------------- API

    def allowed(self, url: str) -> bool:
        rp = self._robots_for(url)
        return bool(rp and rp.can_fetch(self.user_agent, url))

    def get(self, url: str, *, source: str, refresh: bool = False) -> CachedFile:
        """Return the cached response for url, fetching it (politely) if needed."""
        if not refresh and (cached := self.store.lookup(source, url)):
            return cached
        if not self.allowed(url):
            raise RobotsDisallowed(f"robots.txt does not allow fetching {url}")
        resp = self._request(url)
        if resp.status_code != 200:
            raise FetchError(f"HTTP {resp.status_code} for {url}")
        return self.store.save(
            source,
            url,
            resp.content,
            status=resp.status_code,
            content_type=resp.headers.get("content-type"),
        )

    def close(self) -> None:
        self.http.close()
