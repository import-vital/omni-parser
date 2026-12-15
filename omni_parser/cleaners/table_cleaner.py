"""Cleaning and type inference for scraped HTML tables."""

import math
import re
from collections.abc import Iterable
from typing import Any

import pandas as pd

_FOOTNOTE_PATTERN = re.compile(r"\s*\[(?:\d+|[A-Za-z]+(?:\s+\d+)?)\]")
_DATE_HINT_PATTERN = re.compile(
    r"(?:\b\d{1,4}[-/.]\d{1,2}[-/.]\d{1,4}\b|"
    r"\b\d{4}[-/.]\d{1,2}\b|"
    r"\b[A-Za-z]{3,}\s+\d{1,2},?\s+\d{2,4}\b)"
)
_CURRENCY_PATTERN = re.compile(r"[\$€£¥₹₩₽₺₴₫₪฿¢]")
_CURRENCY_CODE_PATTERN = re.compile(
    r"\b(?:USD|EUR|GBP|UAH|CAD|AUD|JPY|CNY|INR|CHF|SEK|NOK|DKK|PLN|"
    r"CZK|RUB|BRL|MXN|TRY|ZAR|SGD|HKD|NZD|KRW|THB|IDR|VND|PHP|грн)\.?\b",
    re.IGNORECASE,
)
_NONBREAKING_SPACE_PATTERN = re.compile(r"[\u00a0\u202f]")
_DASHED_MISSING_PATTERN = re.compile(
    r"[-—–−]\s*(?:n\s*/?\s*a|not\s+available)",
    re.IGNORECASE,
)


def _clean_cell(value: Any) -> Any:
    if not isinstance(value, str):
        return value

    cleaned = _FOOTNOTE_PATTERN.sub("", value)
    cleaned = _NONBREAKING_SPACE_PATTERN.sub(" ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned if cleaned else pd.NA


def _clean_column_label(column: Any) -> str:
    parts = column if isinstance(column, tuple) else (column,)
    labels: list[str] = []
    for part in parts:
        label = _FOOTNOTE_PATTERN.sub("", str(part)).strip()
        if not label or label.lower().startswith("unnamed"):
            continue
        if label not in labels:
            labels.append(label)
    return " / ".join(labels) or "Column"


def _parse_numeric(value: Any) -> tuple[bool, float | int | None]:
    if pd.isna(value):
        return True, None
    if isinstance(value, bool):
        return False, None
    if isinstance(value, int):
        return True, value
    if isinstance(value, float):
        if math.isfinite(value) and value.is_integer():
            return True, int(value)
        return True, value
    if not isinstance(value, str):
        return False, None

    text = _CURRENCY_PATTERN.sub("", value).strip()
    text = _CURRENCY_CODE_PATTERN.sub("", text)
    text = _NONBREAKING_SPACE_PATTERN.sub("", text)
    text = re.sub(r"\s+", "", text)
    if not text:
        return True, None
    if (
        text.casefold() in {"-", "—", "–", "n/a", "na", "n.a."}
        or _DASHED_MISSING_PATTERN.fullmatch(text)
    ):
        return True, None

    if text.endswith("%"):
        text = text[:-1]

    negative = text.startswith("(") and text.endswith(")")
    if negative:
        text = text[1:-1]
    text = text.replace("−", "-")

    if "," in text and "." in text:
        if text.rfind(",") > text.rfind("."):
            text = text.replace(".", "").replace(",", ".")
        else:
            text = text.replace(",", "")
    elif "," in text:
        if re.fullmatch(r"[+-]?\d{1,3}(?:,\d{3})+", text):
            text = text.replace(",", "")
        elif text.count(",") == 1:
            text = text.replace(",", ".")
        else:
            return False, None
    elif text.count(".") > 1:
        if re.fullmatch(r"[+-]?\d{1,3}(?:\.\d{3})+", text):
            text = text.replace(".", "")
        else:
            return False, None

    try:
        number = float(text)
    except ValueError:
        return False, None

    if negative:
        number = -abs(number)
    if number.is_integer():
        return True, int(number)
    return True, number


def _coerce_column(values: Iterable[Any]) -> pd.Series:
    series = pd.Series(list(values), dtype="object")
    nonempty_strings = [
        value.strip()
        for value in series
        if isinstance(value, str) and value.strip()
    ]

    if nonempty_strings and any(_DATE_HINT_PATTERN.search(value) for value in nonempty_strings):
        parsed_dates = pd.to_datetime(series, errors="coerce", format="mixed")
        original_nonempty = series.map(
            lambda value: isinstance(value, str) and bool(value.strip())
        )
        if parsed_dates[original_nonempty].notna().all():
            return parsed_dates

    parsed = [_parse_numeric(value) for value in series]
    if all(is_valid for is_valid, _ in parsed):
        converted = [value for _, value in parsed]
        has_int = any(
            isinstance(value, int) and not isinstance(value, bool)
            for value in converted
        )
        all_int_or_none = all(
            value is None or (isinstance(value, int) and not isinstance(value, bool))
            for value in converted
        )
        if has_int and all_int_or_none and any(value is None for value in converted):
            try:
                return pd.Series(converted, dtype="Int64")
            except (OverflowError, TypeError):
                pass
        return pd.to_numeric(pd.Series(converted), errors="coerce")

    return series


def clean_table(table: pd.DataFrame) -> pd.DataFrame:
    """Remove common footnotes and infer sortable column types.

    Args:
        table: A DataFrame parsed from an HTML table.

    Returns:
        A cleaned copy with footnote markers removed and consistently
        interpretable numeric or date-like columns converted.
    """
    cleaned = table.copy()
    used_labels: set[str] = set()
    column_labels: list[str] = []
    for column in cleaned.columns:
        base_label = _clean_column_label(column)
        label = base_label
        suffix = 2
        while label in used_labels:
            label = f"{base_label} ({suffix})"
            suffix += 1
        used_labels.add(label)
        column_labels.append(label)
    cleaned.columns = column_labels

    for column in cleaned.columns:
        values = [_clean_cell(value) for value in cleaned[column].tolist()]
        cleaned[column] = values

    empty_rows = cleaned.isna().all(axis=1)
    for column in cleaned.columns:
        cleaned[column] = _coerce_column(cleaned[column].tolist()).array

    cleaned = cleaned.loc[~empty_rows].reset_index(drop=True)
    return cleaned.loc[:, ~cleaned.isna().all(axis=0)]

