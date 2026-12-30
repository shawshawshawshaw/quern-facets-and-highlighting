"""Finding the documents of one segment that match a query, with their weights.

Every evaluation returns a dict from document number to weight that holds the live matching documents. The
query must already have passed ``check_query``.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence

from .analysis import phrase_words
from .api import Bool, Near, Phrase, Prefix, Query, Range, Schema, Term
from .scoring import Statistics
from .segment import SegmentView

Weights = dict[int, float]


class Matcher:
    """Evaluates queries against one segment view."""

    def __init__(self, schema: Schema, view: SegmentView, statistics: Statistics) -> None:
        self._schema = schema
        self._view = view
        self._statistics = statistics

    def evaluate(self, query: Query) -> Weights:
        """The documents that match ``query``."""
        match query:
            case Term():
                return self._term(query)
            case Prefix():
                return self._prefix(query)
            case Phrase():
                return self._phrase(query)
            case Near():
                return self._near(query)
            case Range():
                return self._range(query)
            case Bool():
                return self._bool(query)

    def _term(self, query: Term) -> Weights:
        found = self._view.positions(query.field, query.text)
        if not found:
            return {}
        factor = query.boost * self._statistics.idf(query.field, query.text)
        return {
            doc: factor * self._norm(query.field, doc, len(positions)) for doc, positions in found.items()
        }

    def _prefix(self, query: Prefix) -> Weights:
        weight = float(query.boost)
        return {
            doc: weight
            for term in self._view.segment.expand(query.field, query.text)
            for doc in self._view.positions(query.field, term)
        }

    def _phrase(self, query: Phrase) -> Weights:
        words = phrase_words(query.text, self._schema.stopwords)
        if not words:
            return {}
        found = [self._view.positions(query.field, word) for _, word in words]
        first_place = words[0][0]
        frequencies: dict[int, int] = {}
        for doc in _common_docs(found):
            places = [
                (place, set(positions[doc])) for (place, _), positions in zip(words, found, strict=True)
            ]
            # Every occurrence has the first word somewhere, so those positions give all candidate starts.
            occurrences = sum(
                all(position - first_place + place in positions for place, positions in places)
                for position in found[0][doc]
            )
            if occurrences:
                frequencies[doc] = occurrences
        if not frequencies:
            return {}
        factor = query.boost * sum(self._statistics.idf(query.field, word) for _, word in words)
        return {
            doc: factor * self._norm(query.field, doc, frequency) for doc, frequency in frequencies.items()
        }

    def _near(self, query: Near) -> Weights:
        found = [self._word_positions(query.field, word) for word in query.words]
        weight = float(query.boost)
        return {
            doc: weight
            for doc in _common_docs(found)
            if _has_witness([positions[doc] for positions in found], query.distance)
        }

    def _word_positions(self, field: str, word: str) -> dict[int, set[int]]:
        """The positions at which each document has a term that a word of ``Near`` stands for."""
        terms: Iterable[str] = (word,)
        if word.endswith("*"):
            terms = self._view.segment.expand(field, word[:-1])
        found: dict[int, set[int]] = {}
        for term in terms:
            for doc, positions in self._view.positions(field, term).items():
                found.setdefault(doc, set()).update(positions)
        return found

    def _range(self, query: Range) -> Weights:
        documents = self._view.segment.documents
        weights: Weights = {}
        for doc in self._view.live_docs():
            for number in documents[doc].values.get(query.field, ()):
                if (
                    isinstance(number, int)
                    and (query.low is None or query.low <= number)
                    and (query.high is None or number <= query.high)
                ):
                    weights[doc] = 0.0
                    break
        return weights

    def _bool(self, query: Bool) -> Weights:
        must = [self.evaluate(part) for part in query.must]
        should = [self.evaluate(part) for part in query.should]
        excluded = [self.evaluate(part) for part in query.must_not]
        required = must + [self.evaluate(part) for part in query.filter]

        candidates: Iterable[int]
        if required:
            candidates = _common_docs(required)
        elif query.should:
            candidates = set().union(*should)
        else:
            candidates = self._view.live_docs()

        weights: Weights = {}
        for doc in candidates:
            if any(doc in matches for matches in excluded):
                continue
            weight = 0.0
            for matches in (*must, *should):
                weight += matches.get(doc, 0.0)
            weights[doc] = weight
        return weights

    def _norm(self, field: str, doc: int, frequency: int) -> float:
        length = self._view.segment.documents[doc].lengths[field]
        return self._statistics.norm(field, frequency, length)


def _common_docs(found: Sequence[Mapping[int, object]]) -> set[int]:
    """The documents that are in every one of the given dicts, of which there is at least one."""
    smallest, *others = sorted(found, key=len)
    return {doc for doc in smallest if all(doc in other for other in others)}


def _has_witness(choices: Sequence[set[int]], distance: int) -> bool:
    """Whether different positions, one from each set, lie within ``distance`` of each other.

    Each position that a witness could start at is tried with the window that begins there.
    """
    for start in sorted(set().union(*choices)):
        window = [[p for p in positions if start <= p <= start + distance] for positions in choices]
        if _all_distinct(window):
            return True
    return False


def _all_distinct(options: Sequence[Sequence[int]]) -> bool:
    """Whether every word can get a position of its own: bipartite matching by augmenting paths."""
    owner: dict[int, int] = {}  # position -> word that has it

    def place(word: int, visited: set[int]) -> bool:
        for position in options[word]:
            if position in visited:
                continue
            visited.add(position)
            if position not in owner or place(owner[position], visited):
                owner[position] = word
                return True
        return False

    return all(place(word, set()) for word in range(len(options)))
