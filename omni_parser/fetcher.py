"""Resilient synchronous HTTP fetching."""

from __future__ import annotations

import random
import time
from collections.abc import Sequence

import httpx

from omni_parser.exceptions import FetchError

try:
    from fake_useragent import FakeUserAgentError, UserAgent
except ImportError:
    FakeUserAgentError = RuntimeError
    UserAgent = None

_FALLBACK_USER_AGENTS: Sequence[str] = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 13_6) AppleWebKit/605.1.15 "
    "(KHTML, like Gecko) Version/17.2 Safari/605.1.15",
)


class HTTPFetcher:
    """Fetch web pages with rotating User-Agent headers and retry handling."""

    def __init__(
        self,
        timeout: float = 10.0,
        retries: int = 3,
        backoff_factor: float = 0.5,
    ) -> None:
        if timeout <= 0:
            raise ValueError("timeout must be greater than zero")
        if retries < 0:
            raise ValueError("retries cannot be negative")
        if backoff_factor < 0:
            raise ValueError("backoff_factor cannot be negative")

        self.retries = retries
        self.backoff_factor = backoff_factor
        self._client = httpx.Client(
            timeout=httpx.Timeout(timeout),
            follow_redirects=True,
        )
        self._user_agent = self._create_user_agent()

    @staticmethod
    def _create_user_agent() -> UserAgent | None:
        if UserAgent is None:
            return None
        try:
            return UserAgent()
        except FakeUserAgentError:
            return None

    def _get_user_agent(self) -> str:
        if self._user_agent is not None:
            try:
                value = self._user_agent.random
                if value:
                    return str(value)
            except FakeUserAgentError:
                self._user_agent = None
        return random.choice(_FALLBACK_USER_AGENTS)

    def fetch(self, url: str) -> str:
        """Fetch a URL and return its response body as text.

        Args:
            url: Absolute HTTP or HTTPS URL.

        Raises:
            FetchError: If the request fails after all retry attempts.
        """
        for attempt in range(self.retries + 1):
            try:
                response = self._client.get(
                    url,
                    headers={"User-Agent": self._get_user_agent()},
                )
            except (httpx.InvalidURL, httpx.UnsupportedProtocol) as exc:
                raise FetchError(f"Could not fetch invalid URL {url!r}.") from exc
            except httpx.TransportError as exc:
                if attempt < self.retries:
                    self._wait(attempt)
                    continue
                raise FetchError(f"Could not fetch {url!r}: {exc}") from exc

            if response.status_code == 429 or response.status_code >= 500:
                if attempt < self.retries:
                    self._wait(attempt, response.headers.get("Retry-After"))
                    continue
                raise FetchError(
                    f"Could not fetch {url!r}: server returned HTTP "
                    f"{response.status_code} after {self.retries + 1} attempts."
                )

            try:
                response.raise_for_status()
            except httpx.HTTPStatusError as exc:
                raise FetchError(
                    f"Could not fetch {url!r}: server returned HTTP "
                    f"{response.status_code}."
                ) from exc
            return response.text

        raise FetchError(f"Could not fetch {url!r}.")

    def _wait(self, attempt: int, retry_after: str | None = None) -> None:
        delay = min(self.backoff_factor * (2**attempt), 30.0)
        if retry_after is not None:
            try:
                delay = min(max(float(retry_after), 0.0), 30.0)
            except ValueError:
                pass
        if delay:
            time.sleep(delay)

    def close(self) -> None:
        """Close the underlying HTTP connection pool."""
        self._client.close()

    def __enter__(self) -> "HTTPFetcher":
        return self

    def __exit__(self, exc_type: object, exc: object, traceback: object) -> None:
        self.close()

