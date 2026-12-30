"""BM25 weights and the counts they need.

All counts are taken over the live documents of a searcher, never over single segments, so that a score does
not depend on how the documents are spread over segments.
"""

from __future__ import annotations

import math
from collections.abc import Sequence

from .segment import SegmentView

K1 = 1.2
B = 0.75


class Statistics:
    """Counts over the documents of one searcher, collected when they are first needed."""

    def __init__(self, views: Sequence[SegmentView]) -> None:
        self._views = views
        self._lengths: dict[str, tuple[int, int]] = {}
        self._frequencies: dict[tuple[str, str], int] = {}

    def field_totals(self, field: str) -> tuple[int, int]:
        """The number of documents in which ``field`` has a length above 0, and the sum of the lengths."""
        totals = self._lengths.get(field)
        if totals is None:
            count = total = 0
            for view in self._views:
                documents = view.segment.documents
                for doc in view.live_docs():
                    length = documents[doc].lengths.get(field, 0)
                    if length:
                        count += 1
                        total += length
            totals = self._lengths[field] = (count, total)
        return totals

    def document_frequency(self, field: str, term: str) -> int:
        """The number of documents that have ``term`` in ``field``."""
        frequency = self._frequencies.get((field, term))
        if frequency is None:
            frequency = sum(
                view.live[doc] for view in self._views for doc, _ in view.segment.postings(field, term)
            )
            self._frequencies[field, term] = frequency
        return frequency

    def idf(self, field: str, term: str) -> float:
        """How rare ``term`` is: ln(1 + (N - df + 0.5) / (df + 0.5))."""
        count, _ = self.field_totals(field)
        frequency = self.document_frequency(field, term)
        return math.log(1 + (count - frequency + 0.5) / (frequency + 0.5))

    def norm(self, field: str, frequency: int, length: int) -> float:
        """The share of a term that a document of ``length`` has ``frequency`` times.

        It grows with the frequency towards ``K1 + 1`` and is lower in documents that are longer than the
        average. Only call it for a document that has the field, so that the average is above 0.
        """
        count, total = self.field_totals(field)
        average = total / count
        return (K1 + 1) * frequency / (frequency + K1 * (1 - B + B * length / average))
