"""Validated data models returned by OmniParser."""

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class ParsedDocument(BaseModel):
    """Clean textual content and associated metadata for a URL.

    Attributes:
        url: The source URL.
        title: The extracted title, if available.
        text: Cleaned text content.
        metadata: Additional source-specific metadata.
    """

    model_config = ConfigDict(extra="forbid")

    url: str
    title: str | None = None
    text: str
    metadata: dict[str, Any] = Field(default_factory=dict)

