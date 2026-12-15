"""Public interface for OmniParser."""

from omni_parser.exceptions import (
    FetchError,
    OmniParserError,
    ParseError,
    SubtitlesNotFoundError,
)
from omni_parser.facade import WebParser
from omni_parser.models import ParsedDocument

__all__ = [
    "FetchError",
    "OmniParserError",
    "ParsedDocument",
    "ParseError",
    "SubtitlesNotFoundError",
    "WebParser",
]

