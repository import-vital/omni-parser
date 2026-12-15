"""Article and full-page text extraction."""

from typing import Any

import trafilatura
from lxml import html as lxml_html

from omni_parser.cleaners.text_cleaner import clean_text
from omni_parser.exceptions import ParseError
from omni_parser.extractors.base import BaseExtractor
from omni_parser.models import ParsedDocument


class TextExtractor(BaseExtractor[ParsedDocument]):
    """Extract reader-mode or full-page text from HTML."""

    def __init__(self, url: str, reader_mode: bool = True) -> None:
        self.url = url
        self.reader_mode = reader_mode

    def extract(self, source: str) -> ParsedDocument:
        """Parse HTML into a cleaned text document.

        Args:
            source: HTML response body.

        Raises:
            ParseError: If the input is malformed or contains no extractable text.
        """
        try:
            document = lxml_html.fromstring(source)
        except (ValueError, lxml_html.etree.ParserError) as exc:
            raise ParseError("The response did not contain valid HTML.") from exc

        metadata = self._metadata(source)
        title = metadata.pop("title", None) or self._html_title(document)

        if self.reader_mode:
            extracted = trafilatura.extract(
                source,
                include_comments=False,
                include_tables=False,
                favor_precision=True,
            )
        else:
            for element in document.xpath("//script|//style|//noscript"):
                element.drop_tree()
            for block in document.xpath(
                "//p | //div | //li | //section | //article | "
                "//h1 | //h2 | //h3 | //h4 | //h5 | //h6 | //br"
            ):
                block.text = f"\n{block.text or ''}"
                block.tail = f"\n{block.tail or ''}"
            for row in document.xpath("//table//tr"):
                row.text = f"\n{row.text or ''}"
                cells = row.xpath("./th | ./td")
                for cell in cells[:-1]:
                    cell.tail = f" | {cell.tail or ''}"
                if cells:
                    cells[-1].tail = f"\n{cells[-1].tail or ''}"
            extracted = " ".join(document.itertext())

        text = clean_text(extracted or "")
        if not text:
            raise ParseError(f"No text content could be extracted from {self.url}.")

        return ParsedDocument(
            url=self.url,
            title=clean_text(title) if title else None,
            text=text,
            metadata=metadata,
        )

    def _metadata(self, source: str) -> dict[str, Any]:
        extracted = trafilatura.extract_metadata(source, default_url=self.url)
        if extracted is None:
            return {}

        fields = (
            "author",
            "date",
            "description",
            "sitename",
            "categories",
            "tags",
            "language",
        )
        metadata: dict[str, Any] = {}
        for field in fields:
            value = getattr(extracted, field, None)
            if value:
                metadata[field] = value
        title = getattr(extracted, "title", None)
        if title:
            metadata["title"] = title
        return metadata

    @staticmethod
    def _html_title(document: lxml_html.HtmlElement) -> str | None:
        title = document.xpath("string((//title)[1])")
        if title.strip():
            return title.strip()
        open_graph_title = document.xpath(
            "string((//meta[translate(@property, "
            "'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz')='og:title']/@content)[1])"
        )
        return open_graph_title.strip() or None

