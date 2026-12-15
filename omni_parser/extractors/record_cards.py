"""Extraction of repeated semantic records from card-based pages."""

import re
from collections import defaultdict
from urllib.parse import quote, urljoin

import pandas as pd
from lxml import html as lxml_html

from omni_parser.cleaners.table_cleaner import clean_table
from omni_parser.cleaners.text_cleaner import clean_text
from omni_parser.extractors.base import BaseExtractor

_FIELD_HINT_PATTERN = re.compile(r"(?:price|cost|amount|itemprop)", re.IGNORECASE)
_CURRENCY_AMOUNT_PATTERN = re.compile(
    r"(?:[$€£¥₹₩₽₺₴₫₪฿]\s*\d[\d\s.,]*|"
    r"\d[\d\s.,]*\s*(?:USD|EUR|GBP|UAH|CAD|AUD|JPY|CNY|INR|грн))",
    re.IGNORECASE,
)


class RecordCardExtractor(BaseExtractor[list[pd.DataFrame]]):
    """Convert repeated headings, links, images, and prices to a table."""

    def __init__(self, base_url: str | None = None) -> None:
        self.base_url = base_url

    def extract(self, source: str) -> list[pd.DataFrame]:
        """Find the most consistent repeated record group on a page."""
        document = lxml_html.fromstring(source)

        groups: dict[tuple[str, ...], list[lxml_html.HtmlElement]] = defaultdict(list)
        for element in document.xpath("//*[@class]"):
            signature = tuple(sorted(set((element.get("class") or "").split())))
            if signature:
                groups[signature].append(element)

        candidates: list[tuple[tuple[int, int, int], pd.DataFrame]] = []
        for elements in groups.values():
            if len(elements) < 3:
                continue
            records = [self._record(element) for element in elements]
            records = [record for record in records if record["Name"]]
            if len(records) < 3:
                continue
            unique_names = len({record["Name"] for record in records})
            populated_fields = sum(
                bool(record[field])
                for record in records
                for field in ("URL", "Image URL", "Price")
            )
            has_item_data = any(
                record["Image URL"] or record["Price"] for record in records
            )
            if unique_names < 3 or not has_item_data:
                continue

            columns = ["Name", "URL", "Price", "Image URL"]
            table = pd.DataFrame(records, columns=columns)
            table = table.loc[:, ~table.isna().all(axis=0)]
            table = clean_table(table)
            average_depth = sum(self._depth(element) for element in elements) // len(
                elements
            )
            score = (len(table), populated_fields, average_depth)
            candidates.append((score, table))

        if not candidates:
            return []
        _, best_table = max(candidates, key=lambda candidate: candidate[0])
        return [best_table]

    def _record(self, element: lxml_html.HtmlElement) -> dict[str, str | None]:
        heading = element.xpath(
            ".//h1 | .//h2 | .//h3 | .//h4 | .//h5 | .//h6"
        )
        links = element.xpath(".//a[@href]")
        title_link = next(
            (
                link
                for link in links
                if clean_text(link.text_content())
                and link.get("href") not in {"", "#"}
            ),
            None,
        )
        name = clean_text(heading[0].text_content()) if heading else ""
        if not name and title_link is not None:
            name = clean_text(title_link.text_content())

        image = next(
            (
                node
                for node in element.xpath(".//img")
                if node.get("alt", "").strip()
            ),
            None,
        )
        image_url = None
        if image is not None:
            image_source = (
                image.get("data-src")
                or image.get("data-original")
                or image.get("src")
            )
            if image_source:
                image_url = self._absolute_url(image_source)
            if not name:
                name = clean_text(image.get("alt", ""))

        price = self._price(element)
        url = (
            self._absolute_url(title_link.get("href"))
            if title_link is not None
            else None
        )
        return {
            "Name": name or None,
            "URL": url,
            "Price": price,
            "Image URL": image_url,
        }

    @staticmethod
    def _price(element: lxml_html.HtmlElement) -> str | None:
        for node in element.xpath(".//*[@class or @id or @itemprop]"):
            descriptor = " ".join(
                (
                    node.get("class", ""),
                    node.get("id", ""),
                    node.get("itemprop", ""),
                )
            )
            if _FIELD_HINT_PATTERN.search(descriptor):
                value = clean_text(node.text_content())
                if value:
                    return value

        match = _CURRENCY_AMOUNT_PATTERN.search(element.text_content())
        return clean_text(match.group(0)) if match else None

    def _absolute_url(self, value: str | None) -> str | None:
        if not value:
            return None
        absolute_url = urljoin(self.base_url or "", value)
        return quote(absolute_url, safe=":/%?#[]@!$&'()*+,;=-._~")

    @staticmethod
    def _depth(element: lxml_html.HtmlElement) -> int:
        return sum(1 for _ in element.iterancestors())
