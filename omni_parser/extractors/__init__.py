"""Content extractors used by the WebParser facade."""

from omni_parser.extractors.tables import TableExtractor
from omni_parser.extractors.text import TextExtractor
from omni_parser.extractors.youtube import YouTubeExtractor

__all__ = ["TableExtractor", "TextExtractor", "YouTubeExtractor"]

