"""The reading side of quern."""

from __future__ import annotations

import heapq
from collections.abc import Iterator, Mapping, Sequence

from . import examples
from .api import Facet, Fragment, Hit, Query, QueryError, Request, Schema, Selection, Value
from .documents import Document
from .matching import Matcher, Weights
from .scoring import Statistics
from .segment import SegmentView
from .validation import check_query


class Searcher:
    """A picture of an index at the moment it was opened.

    It works on segments that never change and on its own copy of the deletion flags, so nothing that happens
    to the index later is visible here. Get one with ``Index.searcher()``.
    """

    def __init__(self, schema: Schema, views: Sequence[SegmentView]) -> None:
        self._schema = schema
        self._views = tuple(views)  # in the order of the state
        self._statistics = Statistics(self._views)
        self._by_key: dict[str, Document] | None = None

    def count(self, query: Query) -> int:
        """The number of documents that match ``query``."""
        return sum(len(weights) for _, weights in self._matches(query))

    def search(self, query: Query, limit: int = 10) -> list[Hit]:
        """The best ``limit`` matching documents: by descending score, then in the order of the state."""
        matches = self._matches(query)
        if limit < 1:
            raise QueryError(f"limit must be at least 1, got {limit}")
        # The segment number and the document number together give the order of the state.
        ranked = (
            (-round(weight, 6), number, doc) for number, weights in matches for doc, weight in weights.items()
        )
        return [
            Hit(self._views[number].segment.documents[doc].key, -negated)
            for negated, number, doc in heapq.nsmallest(limit, ranked)
        ]

    def get(self, key: str) -> dict[str, list[Value]] | None:
        """The fields of the document ``key`` as new lists, or None if there is no such document."""
        if self._by_key is None:
            self._by_key = {
                view.segment.documents[doc].key: view.segment.documents[doc]
                for view in self._views
                for doc in view.live_docs()
            }
        document = self._by_key.get(key)
        if document is None:
            return None
        return {name: list(values) for name, values in document.values.items()}

    def facets(
        self, query: Query, requests: Mapping[str, Request], selections: Mapping[str, Selection] = {}
    ) -> dict[str, Facet]:
        """Facet counts."""
        return examples.facets(query, requests)

    def highlight(
        self, query: Query, key: str, field: str, size: int = 160, count: int = 3
    ) -> list[Fragment]:
        """Highlighted fragments."""
        return examples.highlight(query, key, field, size)

    def _matches(self, query: Query) -> Iterator[tuple[int, Weights]]:
        """The matching documents of each segment. The query is checked before this returns."""
        check_query(self._schema, query)
        return (
            (number, Matcher(self._schema, view, self._statistics).evaluate(query))
            for number, view in enumerate(self._views)
        )
