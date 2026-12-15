import httpx
import respx

from omni_parser.exceptions import FetchError
from omni_parser.fetcher import HTTPFetcher


@respx.mock
def test_fetch_retries_server_errors(monkeypatch) -> None:
    route = respx.get("https://example.com/page").mock(
        side_effect=[
            httpx.Response(503),
            httpx.Response(200, text="ok"),
        ]
    )
    monkeypatch.setattr("omni_parser.fetcher.time.sleep", lambda _: None)

    with HTTPFetcher(retries=1) as fetcher:
        assert fetcher.fetch("https://example.com/page") == "ok"

    assert route.call_count == 2


@respx.mock
def test_fetch_raises_custom_error_for_non_retryable_status() -> None:
    respx.get("https://example.com/missing").mock(return_value=httpx.Response(404))

    with HTTPFetcher(retries=0) as fetcher:
        try:
            fetcher.fetch("https://example.com/missing")
        except FetchError as error:
            assert "HTTP 404" in str(error)
        else:
            raise AssertionError("Expected FetchError")


def test_fetch_wraps_invalid_urls() -> None:
    with HTTPFetcher(retries=0) as fetcher:
        try:
            fetcher.fetch("not a URL")
        except FetchError as error:
            assert "invalid URL" in str(error)
        else:
            raise AssertionError("Expected FetchError")

