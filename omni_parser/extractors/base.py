"""Abstract extractor interface."""

from abc import ABC, abstractmethod
from typing import Generic, TypeVar

ResultT = TypeVar("ResultT")


class BaseExtractor(ABC, Generic[ResultT]):
    """Base class for extractors that consume a string source."""

    @abstractmethod
    def extract(self, source: str) -> ResultT:
        """Extract a typed result from a source string."""

