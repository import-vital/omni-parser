"""YouTube transcript retrieval."""

import os
import re
from urllib.parse import parse_qs, urlparse

from youtube_transcript_api import YouTubeTranscriptApi
from youtube_transcript_api._errors import (
    NoTranscriptFound,
    RequestBlocked,
    TranscriptsDisabled,
    YouTubeTranscriptApiException,
    VideoUnavailable,
)
from youtube_transcript_api.proxies import GenericProxyConfig

from omni_parser.cleaners.text_cleaner import clean_text
from omni_parser.exceptions import ParseError, SubtitlesNotFoundError
from omni_parser.extractors.base import BaseExtractor
from omni_parser.models import ParsedDocument

_VIDEO_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{11}$")
_NO_TRANSCRIPT_ERRORS = (
    NoTranscriptFound,
    TranscriptsDisabled,
    VideoUnavailable,
)


def extract_video_id(url: str) -> str:
    """Extract an 11-character video ID from a supported YouTube URL.

    Args:
        url: A YouTube watch, short, embed, or shorts URL.

    Raises:
        ParseError: If the URL is not a supported YouTube URL.
    """
    parsed = urlparse(url)
    host = parsed.netloc.lower().split(":", maxsplit=1)[0]
    path_parts = [part for part in parsed.path.split("/") if part]
    video_id: str | None = None

    if parsed.scheme not in {"http", "https"}:
        raise ParseError(f"Could not extract a valid YouTube video ID from {url!r}.")
    if host in {"youtu.be", "www.youtu.be"}:
        video_id = path_parts[0] if path_parts else None
    elif host in {
        "youtube.com",
        "www.youtube.com",
        "m.youtube.com",
        "music.youtube.com",
        "youtube-nocookie.com",
        "www.youtube-nocookie.com",
    }:
        if parsed.path == "/watch":
            video_id = parse_qs(parsed.query).get("v", [None])[0]
        elif len(path_parts) >= 2 and path_parts[0] in {"shorts", "embed", "live", "v"}:
            video_id = path_parts[1]

    if not video_id or not _VIDEO_ID_PATTERN.fullmatch(video_id):
        raise ParseError(f"Could not extract a valid YouTube video ID from {url!r}.")
    return video_id


class YouTubeExtractor(BaseExtractor[ParsedDocument]):
    """Retrieve a YouTube transcript in the requested language order."""

    def __init__(
        self,
        url: str,
        languages: list[str] | None = None,
        proxy_url: str | None = None,
    ) -> None:
        self.url = url
        self.languages = languages or ["en"]
        self.proxy_url = proxy_url or os.getenv("OMNI_PARSER_YOUTUBE_PROXY_URL")

    def extract(self, source: str) -> ParsedDocument:
        """Fetch and concatenate transcript snippets without timestamps.

        Args:
            source: The YouTube URL to retrieve.

        Raises:
            ParseError: If the URL is invalid or the transcript API fails.
            SubtitlesNotFoundError: If no transcript is available.
        """
        video_id = extract_video_id(source)
        proxy_config = (
            GenericProxyConfig(http_url=self.proxy_url, https_url=self.proxy_url)
            if self.proxy_url
            else None
        )
        try:
            api = YouTubeTranscriptApi(proxy_config=proxy_config)
            transcript = api.fetch(video_id, languages=self.languages)
        except _NO_TRANSCRIPT_ERRORS as exc:
            raise SubtitlesNotFoundError(
                f"No transcript is available for YouTube video {video_id}."
            ) from exc
        except RequestBlocked as exc:
            raise ParseError(
                "YouTube blocked transcript requests from this network. "
                "Configure a working proxy with youtube_proxy or the "
                "OMNI_PARSER_YOUTUBE_PROXY_URL environment variable, or run "
                "the request from a network YouTube allows. Rotating the "
                "User-Agent or retrying cannot resolve an IP-level block."
            ) from exc
        except YouTubeTranscriptApiException as exc:
            raise ParseError(f"Could not retrieve transcript for video {video_id}.") from exc
        except (OSError, ValueError, RuntimeError) as exc:
            raise ParseError(f"Could not retrieve transcript for video {video_id}.") from exc

        snippets = [
            snippet.text if hasattr(snippet, "text") else str(snippet.get("text", ""))
            for snippet in transcript
        ]
        text = clean_text(" ".join(snippets))
        if not text:
            raise SubtitlesNotFoundError(
                f"The transcript for YouTube video {video_id} was empty."
            )

        return ParsedDocument(
            url=self.url,
            title=None,
            text=text,
            metadata={"video_id": video_id, "languages": self.languages},
        )

