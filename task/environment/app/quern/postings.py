"""The inverted index of one field: which documents have a term, and where."""

from __future__ import annotations

from bisect import bisect_left
from collections.abc import Iterator, Mapping, Sequence

# One document that has a term: its number in the segment and the positions of the term in it. A plain tuple,
# because an index holds very many of them.
Posting = tuple[int, tuple[int, ...]]


class FieldPostings:
    """The terms of one field in one segment. It does not change after it was built.

    The postings of a term are ordered by document number. The terms themselves are kept sorted as well, so
    that the terms with a given prefix can be found without looking at the others.
    """

    __slots__ = ("_postings", "_terms")

    def __init__(self, postings: Mapping[str, Sequence[Posting]]) -> None:
        self._postings = {term: tuple(entries) for term, entries in postings.items()}
        self._terms = tuple(sorted(self._postings))

    def get(self, term: str) -> tuple[Posting, ...]:
        """The postings of ``term``, empty if no document has it."""
        return self._postings.get(term, ())

    def expand(self, prefix: str) -> Iterator[str]:
        """The terms that start with ``prefix``, in ascending order."""
        for index in range(bisect_left(self._terms, prefix), len(self._terms)):
            term = self._terms[index]
            if not term.startswith(prefix):
                return
            yield term

    def items(self) -> Iterator[tuple[str, tuple[Posting, ...]]]:
        """All terms with their postings."""
        yield from self._postings.items()


def invert(documents: Sequence[Mapping[str, Mapping[str, tuple[int, ...]]]]) -> dict[str, FieldPostings]:
    """Turn the terms of each document, listed in document order, into postings for each field."""
    fields: dict[str, dict[str, list[Posting]]] = {}
    for doc, terms_by_field in enumerate(documents):
        for name, terms in terms_by_field.items():
            postings = fields.setdefault(name, {})
            for term, positions in terms.items():
                postings.setdefault(term, []).append((doc, positions))
    return {name: FieldPostings(postings) for name, postings in fields.items()}


def concatenate(
    parts: Sequence[tuple[Mapping[str, FieldPostings], Mapping[int, int]]],
) -> dict[str, FieldPostings]:
    """Join the postings of several segments.

    Each part comes with a mapping from its old document numbers to the new ones; a document that is not in
    the mapping is dropped, and so is a term that no remaining document has. The new numbers must ascend
    within a part and from one part to the next.
    """
    fields: dict[str, dict[str, list[Posting]]] = {}
    for source, numbers in parts:
        for name, field_postings in source.items():
            merged = fields.setdefault(name, {})
            for term, entries in field_postings.items():
                kept = [(numbers[doc], positions) for doc, positions in entries if doc in numbers]
                if kept:
                    merged.setdefault(term, []).extend(kept)
    return {name: FieldPostings(postings) for name, postings in fields.items() if postings}
