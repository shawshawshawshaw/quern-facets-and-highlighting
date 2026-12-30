"""Show why a document matches, section 7 of the contract."""

from __future__ import annotations

import html
from bisect import bisect_left, bisect_right
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, field

from .analysis import phrase_words, tokenize
from .api import Bool, Fragment, Near, Phrase, Prefix, Query, Range, Schema, Term, Text
from .cores import Core, Mark, choose
from .near import witnessed
from .phrases import covered, grouped, occurrences

Stored = Mapping[str, Sequence[str | int]]


@dataclass
class _Field:
    """The tokens of one field of the document, numbered through all its values."""

    values: list[int] = field(default_factory=list)  # for each token: its value, offsets and position
    starts: list[int] = field(default_factory=list)
    ends: list[int] = field(default_factory=list)
    positions: list[int] = field(default_factory=list)
    terms: dict[str, list[int]] = field(default_factory=dict)  # the tokens that have a term, ascending
    vocabulary: list[str] = field(default_factory=list)  # the terms in order

    def starting_with(self, prefix: str) -> Iterator[list[int]]:
        place = bisect_left(self.vocabulary, prefix)
        while place < len(self.vocabulary) and self.vocabulary[place].startswith(prefix):
            yield self.terms[self.vocabulary[place]]
            place += 1


class Explanation:
    """One document, seen by one query."""

    def __init__(self, schema: Schema, stored: Stored) -> None:
        self._schema = schema
        self._stored = stored
        self._fields: dict[str, _Field] = {}
        self._numbers: dict[str, list[int]] = {}
        self._marked: dict[Query, Sequence[int]] = {}
        self._matching: dict[int, bool] = {}

    def field(self, name: str) -> _Field:
        found = self._fields.get(name)
        if found is None:
            found = self._fields[name] = self._read(name)
        return found

    def _read(self, name: str) -> _Field:
        found, kind = _Field(), self._schema.fields[name]
        synonyms, stopwords = self._schema.synonyms, self._schema.stopwords
        position = -1
        for index, value in enumerate(map(str, self._stored.get(name, ()))):
            if not isinstance(kind, Text):
                found.terms.setdefault(value, []).append(index)
                continue
            fresh = position >= 0
            for token in tokenize(value):
                position += 1 + (kind.gap if fresh else 0)
                fresh = False
                number = len(found.positions)
                found.values.append(index)
                found.starts.append(token.start)
                found.ends.append(token.end)
                found.positions.append(position)
                if token.word in stopwords:
                    continue
                found.terms.setdefault(token.word, []).append(number)
                for term in synonyms.get(token.word, ()):
                    places = found.terms.setdefault(term, [])
                    if not places or places[-1] != number:
                        places.append(number)
        found.vocabulary = sorted(found.terms)
        return found

    def _ordered(self, name: str) -> list[int]:
        """The numbers of a Number field, ascending."""
        found = self._numbers.get(name)
        if found is None:
            found = self._numbers[name] = sorted(int(value) for value in self._stored.get(name, ()))
        return found

    def matches(self, query: Query) -> bool:
        # Queries are told apart by identity here, because comparing nested ones can be slow.
        known = self._matching.get(id(query))
        if known is None:
            known = self._matching[id(query)] = self._match(query)
        return known

    def _match(self, query: Query) -> bool:
        match query:
            case Range(name, low, high):
                numbers = self._ordered(name)
                place = 0 if low is None else bisect_left(numbers, low)
                return place < len(numbers) and (high is None or numbers[place] <= high)
            case Bool(must, should, must_not, required):
                return (
                    all(self.matches(part) for part in (*must, *required))
                    and not any(self.matches(part) for part in must_not)
                    and (bool(must or required) or not should or any(self.matches(part) for part in should))
                )
            case _:
                return bool(self.marked(query))

    def marked(self, query: Term | Prefix | Phrase | Near) -> Sequence[int]:
        """The tokens (for a Keyword field, the values) that a query marks."""
        known = self._marked.get(query)
        if known is None:
            known = self._marked[query] = self._mark(query)
        return known

    def _mark(self, query: Term | Prefix | Phrase | Near) -> Sequence[int]:
        found = self.field(query.field)
        match query:
            case Term(_, text):
                return found.terms.get(text, ())
            case Prefix(_, text):
                return sorted({number for places in found.starting_with(text) for number in places})
            case Phrase(_, text):
                return self._phrase(found, text)
            case Near(_, words, distance):
                stands: dict[int, list[int]] = {}
                for index, word in enumerate(words):
                    if word.endswith("*"):
                        numbers = {n for places in found.starting_with(word[:-1]) for n in places}
                    else:
                        numbers = set(found.terms.get(word, ()))
                    for number in numbers:
                        stands.setdefault(number, []).append(index)
                order = sorted(stands)
                positions = [found.positions[number] for number in order]
                serving = [stands[number] for number in order]
                return [order[i] for i in witnessed(positions, serving, len(words), distance)]

    def _phrase(self, found: _Field, text: str) -> Sequence[int]:
        places = grouped(phrase_words(text, self._schema.stopwords))
        if not places or not all(word in found.terms for word in places):
            return ()
        positions = {word: [found.positions[number] for number in found.terms[word]] for word in places}
        first = min(offsets[0] for offsets in places.values())
        last = max(offsets[-1] for offsets in places.values())
        starts = occurrences(places, positions)
        inside = set(found.positions).intersection(covered({text: range(first, last + 1)}, starts))
        return sorted(bisect_left(found.positions, position) for position in inside)

    def clauses(self, query: Query, name: str) -> dict[Term | Prefix | Phrase | Near, None]:
        """The clauses of an active query on the field ``name``."""
        found: dict[Term | Prefix | Phrase | Near, None] = {}
        waiting = [query]
        while waiting:
            active = waiting.pop()
            if isinstance(active, Bool):
                waiting.extend(part for part in (*active.must, *active.should) if self.matches(part))
            elif not isinstance(active, Range) and active.field == name:
                found[active] = None
        return found


def fragments(
    schema: Schema, stored: Stored, query: Query, name: str, size: int, count: int
) -> list[Fragment]:
    seen = Explanation(schema, stored)
    if not seen.matches(query):
        return []
    marked: dict[int, list[int]] = {}
    boosts: list[int] = []
    for clause in seen.clauses(query, name):
        for number in seen.marked(clause):
            marked.setdefault(number, []).append(len(boosts))
        boosts.append(clause.boost)
    tokens, order = seen.field(name), sorted(marked)
    marks = [Mark(tokens.values[n], tokens.starts[n], tokens.ends[n], tuple(marked[n])) for n in order]
    return _extend(tokens, marks, choose(marks, boosts, size, count), size)


def _extend(tokens: _Field, marks: list[Mark], cores: list[Core], size: int) -> list[Fragment]:
    """Fill the fragments up to ``size`` with the tokens around the cores."""
    found: list[Fragment] = []
    ranges: dict[int, tuple[int, int]] = {}  # value: its slice of the tokens
    for place, core in enumerate(cores):
        value, start, end = marks[core.first].value, marks[core.first].start, marks[core.last].end
        if value not in ranges:
            low = bisect_left(tokens.values, value)
            ranges[value] = low, bisect_right(tokens.values, value, low)
        low, high = ranges[value]
        reach = start - (size - (end - start)) // 2
        if found and found[-1].value == value:
            reach = max(reach, found[-1].end)
        start = tokens.starts[bisect_left(tokens.starts, reach, low, high)]
        limit = start + size
        if place + 1 < len(cores) and marks[cores[place + 1].first].value == value:
            limit = min(limit, marks[cores[place + 1].first].start)
        end = tokens.ends[bisect_right(tokens.ends, limit, low, high) - 1]
        behind = bisect_left(marks, (value, start), key=lambda mark: (mark.value, mark.start))
        inside = []
        while behind < len(marks) and marks[behind].value == value and marks[behind].end <= end:
            inside.append((marks[behind].start, marks[behind].end))
            behind += 1
        found.append(Fragment(value, start, end, tuple(inside), core.score))
    return found


def render(value: str, fragment: Fragment, before: str = "<em>", after: str = "</em>") -> str:
    """The text of a fragment of ``value`` as HTML, with ``before`` and ``after`` around its marks."""
    parts, place = [], fragment.start
    for start, end in fragment.marks:
        parts += [html.escape(value[place:start]), before, html.escape(value[start:end]), after]
        place = end
    parts.append(html.escape(value[place : fragment.end]))
    return "".join(parts)
