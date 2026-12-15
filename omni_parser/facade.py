"""Public WebParser facade."""

import pandas as pd

from omni_parser.exceptions import FetchError, ParseError
from omni_parser.extractors.tables import TableExtractor
from omni_parser.extractors.text import TextExtractor
from omni_parser.extractors.youtube import YouTubeExtractor
from omni_parser.fetcher import HTTPFetcher
from omni_parser.models import ParsedDocument


class WebParser:
    """Fetch and extract text, HTML tables, and YouTube transcripts.

    Args:
        timeout: Per-request timeout in seconds.
        retries: Number of retries for transient network and server errors.
        youtube_proxy: Optional HTTP, HTTPS, or SOCKS proxy URL used only for
            YouTube transcript requests. Defaults to the
            ``OMNI_PARSER_YOUTUBE_PROXY_URL`` environment variable.
    """

    def __init__(
        self,
        timeout: float = 10.0,
        retries: int = 3,
        youtube_proxy: str | None = None,
    ) -> None:
        self._fetcher = HTTPFetcher(timeout=timeout, retries=retries)
        self._youtube_proxy = youtube_proxy
        self._closed = False

    def parse_text(self, url: str, reader_mode: bool = True) -> ParsedDocument:
        """Fetch and extract page text.

        Args:
            url: Page URL.
            reader_mode: Extract article content if true, all visible page text
                otherwise.

        Raises:
            FetchError: If the URL cannot be fetched.
            ParseError: If no usable text can be extracted.
        """
        html = self._fetcher.fetch(url)
        return TextExtractor(url=url, reader_mode=reader_mode).extract(html)

    def parse_and_show_text(self, url: str, reader_mode: bool = True) -> ParsedDocument:
        """Print extracted text and return its ParsedDocument.

        Use :meth:`parse_text` when the caller should control output formatting
        or process the returned text without printing it.

        Args:
            url: Page URL.
            reader_mode: Extract article content if true, all visible page text
                otherwise.

        Raises:
            FetchError: If the URL cannot be fetched.
            ParseError: If no usable text can be extracted.
        """
        page = self.parse_text(url, reader_mode=reader_mode)
        print(page.text)
        return page

    def parse_tables(self, url: str) -> list[pd.DataFrame]:
        """Fetch a page and return all of its cleaned HTML tables.

        Args:
            url: Page URL.

        Raises:
            FetchError: If the URL cannot be fetched.
            ParseError: If the tables cannot be parsed.
        """
        html = self._fetcher.fetch(url)
        return TableExtractor(base_url=url).extract(html)

    def show_tables(self, url: str) -> list[pd.DataFrame]:
        """Print every extracted table as full tab-separated output.

        Tables are printed without a pandas index, with ``N/A`` for missing
        values and a newline after each row. The DataFrames are also returned
        for further analysis.

        Args:
            url: Page URL.

        Returns:
            Every extracted table.

        Raises:
            FetchError: If the page cannot be fetched.
            ParseError: If the tables cannot be parsed.
        """
        tables = self.parse_tables(url)
        if not tables:
            print("No structured data found.")
            return tables

        for number, table in enumerate(tables, start=1):
            print(f"\nTable {number} ({len(table)} rows):")
            print(
                table.to_csv(
                    index=False,
                    sep="\t",
                    na_rep="N/A",
                    lineterminator="\n",
                ),
                end="",
            )
        return tables

    def parse_youtube(
        self,
        url: str,
        languages: list[str] | None = None,
    ) -> ParsedDocument:
        """Retrieve a YouTube transcript in the preferred language order.

        Args:
            url: YouTube video URL.
            languages: Transcript languages in preference order.

        Raises:
            ParseError: If the URL is invalid or retrieval fails.
            SubtitlesNotFoundError: If a transcript is not available.
        """
        return YouTubeExtractor(
            url=url,
            languages=languages,
            proxy_url=self._youtube_proxy,
        ).extract(url)

    def close(self) -> None:
        """Close the underlying HTTP client."""
        if not self._closed:
            self._fetcher.close()
            self._closed = True

    def __enter__(self) -> "WebParser":
        if self._closed:
            raise RuntimeError("A closed WebParser cannot be reopened.")
        return self

    def __exit__(self, exc_type: object, exc: object, traceback: object) -> None:
        self.close()

