"""Exception hierarchy for OmniParser."""


class OmniParserError(Exception):
    """Base exception for errors raised by OmniParser."""


class FetchError(OmniParserError):
    """Raised when an HTTP resource cannot be fetched."""


class ParseError(OmniParserError):
    """Raised when fetched content cannot be parsed."""


class SubtitlesNotFoundError(ParseError):
    """Raised when a YouTube video has no usable transcript."""

