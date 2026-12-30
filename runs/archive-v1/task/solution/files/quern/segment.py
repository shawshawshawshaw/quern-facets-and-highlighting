"""Segments: immutable slices of the index.

A segment holds some documents, numbered from 0 in the order of the state, and their postings. Deleting a
document does not touch the segment. The index keeps one flag per document beside it, and a searcher works on
a ``SegmentView``, which pairs the shared segment with its own copy of those flags.
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from dataclasses import dataclass

from .documents import Analyzed, Document
from .postings import FieldPostings, Posting, concatenate, invert


class Segment:
    """Documents and their inverted index. Nothing in it changes after it was built."""

    __slots__ = ("documents", "fields", "numbers")

    def __init__(self, documents: Sequence[Document], fields: dict[str, FieldPostings]) -> None:
        self.documents = tuple(documents)
        self.numbers = {document.key: number for number, document in enumerate(self.documents)}
        self.fields = fields

    @classmethod
    def build(cls, analyzed: Sequence[Analyzed]) -> Segment:
        """Index documents that are listed in the order of the state."""
        return cls([entry.document for entry in analyzed], invert([entry.terms for entry in analyzed]))

    @classmethod
    def merge(cls, views: Sequence[SegmentView]) -> Segment:
        """One segment with the live documents of ``views``, which are listed in the order of the state.

        The documents are not analysed again: their postings are renumbered and joined.
        """
        documents: list[Document] = []
        parts: list[tuple[dict[str, FieldPostings], dict[int, int]]] = []
        for view in views:
            numbers: dict[int, int] = {}
            for doc in view.live_docs():
                numbers[doc] = len(documents)
                documents.append(view.segment.documents[doc])
            parts.append((view.segment.fields, numbers))
        return cls(documents, concatenate(parts))

    def postings(self, field: str, term: str) -> tuple[Posting, ...]:
        """The postings of a term, deleted documents included."""
        found = self.fields.get(field)
        return () if found is None else found.get(term)

    def expand(self, field: str, prefix: str) -> Iterator[str]:
        """The terms of ``field`` that start with ``prefix``."""
        found = self.fields.get(field)
        if found is not None:
            yield from found.expand(prefix)


@dataclass(frozen=True, slots=True)
class SegmentView:
    """A segment as it was at one moment: ``live`` has a 1 for every document that was not deleted."""

    segment: Segment
    live: bytes

    @classmethod
    def whole(cls, segment: Segment) -> SegmentView:
        """A view of a segment from which nothing was deleted."""
        return cls(segment, b"\x01" * len(segment.documents))

    def live_docs(self) -> Iterator[int]:
        """The numbers of the live documents, ascending."""
        return (doc for doc, alive in enumerate(self.live) if alive)

    def positions(self, field: str, term: str) -> dict[int, tuple[int, ...]]:
        """The live documents that have ``term``, each with the positions of the term."""
        live = self.live
        return {doc: positions for doc, positions in self.segment.postings(field, term) if live[doc]}
