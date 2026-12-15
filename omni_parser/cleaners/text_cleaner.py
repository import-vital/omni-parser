"""Text normalization helpers."""

import html
import re

_TAG_PATTERN = re.compile(r"<[^>]*>")
_CONTROL_PATTERN = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_HORIZONTAL_SPACE_PATTERN = re.compile(r"[^\S\n]+")
_EXCESS_NEWLINES_PATTERN = re.compile(r"\n{3,}")
_SPACE_BEFORE_PUNCTUATION_PATTERN = re.compile(r"\s+([,.;:!?])")


def clean_text(text: str) -> str:
    """Normalize whitespace and remove residual markup and control characters.

    Args:
        text: Source text that may contain HTML fragments or entities.

    Returns:
        Cleaned text with at most one blank line between paragraphs.
    """
    text = html.unescape(text)
    text = _TAG_PATTERN.sub(" ", text)
    text = _CONTROL_PATTERN.sub("", text)
    text = text.replace("\r\n", "\n").replace("\r", "\n")

    lines = [_HORIZONTAL_SPACE_PATTERN.sub(" ", line).strip() for line in text.split("\n")]
    normalized = "\n".join(lines)
    normalized = _EXCESS_NEWLINES_PATTERN.sub("\n\n", normalized)
    normalized = _SPACE_BEFORE_PUNCTUATION_PATTERN.sub(r"\1", normalized)
    return normalized.strip()

