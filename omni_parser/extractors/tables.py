"""HTML table extraction."""

import re
from io import StringIO

import pandas as pd
from lxml import etree, html as lxml_html

from omni_parser.cleaners.table_cleaner import clean_table
from omni_parser.cleaners.text_cleaner import clean_text
from omni_parser.exceptions import ParseError
from omni_parser.extractors.base import BaseExtractor
from omni_parser.extractors.record_cards import RecordCardExtractor

_NON_CONTENT_CLASS_NAMES = {
    "ad",
    "ads",
    "advert",
    "advertisement",
    "footer",
    "layout",
    "metadata",
    "nav",
    "navbox",
    "navbox-inner",
    "navigation",
    "reference",
    "sidebar",
    "vertical-navbox",
    "widget",
}
_EMBEDDED_SCRIPT_PATTERN = re.compile(
    r"(?:adsbygoogle\s*=|stlight\.options\s*\(|window\.datalayer\s*=|"
    r"gtag\s*\()",
    re.IGNORECASE,
)


def _direct_rows(element: lxml_html.HtmlElement) -> list[lxml_html.HtmlElement]:
    return element.xpath("./tr | ./thead/tr | ./tbody/tr | ./tfoot/tr")


def _has_tabular_structure(element: lxml_html.HtmlElement) -> bool:
    if element.xpath(".//th"):
        return True
    data_rows = [
        row
        for row in _direct_rows(element)
        if row.xpath("./td")
    ]
    return len(data_rows) > 1


def _is_non_data_table(element: lxml_html.HtmlElement) -> bool:
    class_names = set((element.get("class") or "").lower().split())
    id_names = set((element.get("id") or "").lower().replace("_", "-").split("-"))
    if class_names.intersection(_NON_CONTENT_CLASS_NAMES) or id_names.intersection(
        _NON_CONTENT_CLASS_NAMES
    ):
        return True

    text = element.text_content()
    if _EMBEDDED_SCRIPT_PATTERN.search(text):
        return True

    if element.xpath(".//table"):
        direct_headers = element.xpath("./tr/th | ./thead/tr/th | ./tbody/tr/th")
        if not direct_headers:
            return True

    return not _has_tabular_structure(element)


def _promote_bold_cell_header(
    element: lxml_html.HtmlElement,
    table: pd.DataFrame,
) -> pd.DataFrame:
    columns_are_inferred = all(
        str(column) == str(index)
        for index, column in enumerate(table.columns)
    )
    if not columns_are_inferred:
        return table

    rows = element.xpath(".//tr[td or th][1]")
    if not rows:
        return table
    cells = rows[0].xpath("./td")
    if len(cells) != len(table.columns):
        return table

    in_table_head = bool(rows[0].xpath("ancestor::thead"))
    all_cells_bold = all(
        cell.xpath(".//b | .//strong")
        or "font-weight:bold" in cell.get("style", "").replace(" ", "").lower()
        for cell in cells
    )
    if not in_table_head and not all_cells_bold:
        return table

    if any(cell.get("colspan", "1") != "1" for cell in cells):
        return table

    headers = [clean_text(cell.text_content()) for cell in cells]
    if not all(headers):
        return table

    result = table.iloc[1:].copy()
    result.columns = headers
    return result


class TableExtractor(BaseExtractor[list[pd.DataFrame]]):
    """Extract HTML tables and repeated structured records."""

    def __init__(self, base_url: str | None = None) -> None:
        self.base_url = base_url

    def extract(self, source: str) -> list[pd.DataFrame]:
        """Convert page tables or repeated record cards into DataFrames.

        Pandas' HTML parser expands ``rowspan`` and ``colspan`` cells into the
        corresponding tabular grid. Pages without data tables may expose
        repeated semantic records such as product or article cards instead.

        Args:
            source: HTML response body.

        Raises:
            ParseError: If HTML tables cannot be parsed.
        """
        try:
            document = lxml_html.fromstring(source)
            for non_content in document.xpath("//style | //script | //noscript"):
                non_content.drop_tree()
            for block in document.xpath(
                "//table//br | //table//div | //table//p | //table//li"
            ):
                block.text = f" {block.text or ''}"
                block.tail = f" {block.tail or ''}"
            table_elements = [
                table_element
                for table_element in document.xpath("//table")
                if not _is_non_data_table(table_element)
            ]
            table_pairs: list[tuple[lxml_html.HtmlElement, pd.DataFrame]] = []
            for table_element in table_elements:
                parsed_tables = pd.read_html(
                    StringIO(lxml_html.tostring(table_element, encoding="unicode")),
                    flavor="lxml",
                )
                if parsed_tables:
                    table_pairs.append((table_element, parsed_tables[0]))
        except (ValueError, ImportError, etree.ParserError) as exc:
            if "No tables found" in str(exc):
                table_pairs = []
            else:
                raise ParseError("Could not parse HTML tables.") from exc

        cleaned_tables: list[pd.DataFrame] = []
        table_pairs = [
            (element, _promote_bold_cell_header(element, table))
            for element, table in table_pairs
        ]
        for element, table in table_pairs:
            cleaned = clean_table(table)
            has_header = bool(element.xpath(".//th"))
            if (
                not cleaned.empty
                and len(cleaned.columns)
                and (has_header or len(cleaned) > 1)
            ):
                cleaned_tables.append(cleaned)
        if cleaned_tables:
            return cleaned_tables

        return RecordCardExtractor(base_url=self.base_url).extract(source)

