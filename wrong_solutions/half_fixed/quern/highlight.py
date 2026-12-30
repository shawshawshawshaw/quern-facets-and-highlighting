"""Fragments that show why a document matches."""

from __future__ import annotations

import html
from collections.abc import Sequence
from typing import NamedTuple

from .analysis import phrase_words, tokenize
from .api import Bool, Fragment, Near, Phrase, Prefix, Query, Range, Schema, Term, Text


class Word(NamedTuple):
    value: int
    start: int
    end: int
    position: int
    terms: tuple[str, ...]


def _words(schema: Schema, field: str, values: Sequence[str]) -> list[Word]:
    kind = schema.fields[field]
    assert isinstance(kind, Text)
    found: list[Word] = []
    position = -1
    for index, value in enumerate(values):
        tokens = tokenize(value)
        if tokens and found:
            position += kind.gap
        for token in tokens:
            position += 1
            terms: tuple[str, ...] = ()
            if token.word not in schema.stopwords:
                terms = (token.word, *schema.synonyms.get(token.word, ()))
            found.append(Word(index, token.start, token.end, position, terms))
    return found


def _fits(word: Word, wanted: str) -> bool:
    if wanted.endswith("*"):
        return any(term.startswith(wanted[:-1]) for term in word.terms)
    return wanted in word.terms


def _clauses(query: Query, field: str) -> list[Term | Prefix | Phrase | Near]:
    if isinstance(query, Bool):
        parts = (*query.must, *query.should, *query.filter)
        return list(dict.fromkeys(clause for part in parts for clause in _clauses(part, field)))
    if isinstance(query, Range) or query.field != field:
        return []
    return [query]


def _marked(schema: Schema, clause: Term | Prefix | Phrase | Near, words: list[Word]) -> set[int]:
    match clause:
        case Term(_, text):
            return {i for i, word in enumerate(words) if text in word.terms}
        case Prefix(_, text):
            return {i for i, word in enumerate(words) if _fits(word, text + "*")}
        case Phrase(_, text):
            wanted = phrase_words(text, schema.stopwords)
            places = {word.position: i for i, word in enumerate(words)}
            found: set[int] = set()
            for start in sorted({word.position - offset for word in words for offset, _ in wanted}):
                hits = [places.get(start + offset) for offset, _ in wanted]
                if all(
                    i is not None and term in words[i].terms
                    for i, (_, term) in zip(hits, wanted, strict=True)
                ):
                    found.update(i for i in hits if i is not None)
            return found
        case Near(_, wanted_words, distance):
            found = set()
            for first in words:
                window = [
                    i for i, word in enumerate(words) if 0 <= word.position - first.position <= distance
                ]
                if all(any(_fits(words[i], wanted) for i in window) for wanted in wanted_words):
                    found.update(i for i in window if any(_fits(words[i], w) for w in wanted_words))
            return found


def fragments(
    schema: Schema, values: Sequence[str], query: Query, field: str, size: int, count: int
) -> list[Fragment]:
    words = _words(schema, field, values)
    marks = [(clause.boost, _marked(schema, clause, words)) for clause in _clauses(query, field)]
    marked = set().union(*(found for _, found in marks))
    candidates = []
    for first in sorted(marked):
        for last in sorted(marked):
            if last < first or words[last].value != words[first].value:
                continue
            length = words[last].end - words[first].start
            if length <= size:
                score = sum(boost for boost, found in marks if any(first <= i <= last for i in found))
                candidates.append((-score, length, first, last))
    chosen: list[tuple[int, int, int]] = []
    for negated, _, first, last in sorted(candidates):
        if len(chosen) < count and all(last < a or first > b for a, b, _ in chosen):
            chosen.append((first, last, -negated))
    chosen.sort()
    result: list[Fragment] = []
    for place, (first, last, score) in enumerate(chosen):
        value = words[first].value
        same = [word for word in words if word.value == value]
        reach = words[first].start - (size - (words[last].end - words[first].start)) // 2
        if result and result[-1].value == value:
            reach = max(reach, result[-1].end)
        start = min(word.start for word in same if word.start >= reach)
        limit = start + size
        if place + 1 < len(chosen) and words[chosen[place + 1][0]].value == value:
            limit = min(limit, words[chosen[place + 1][0]].start)
        end = max(word.end for word in same if word.end <= limit)
        inside = tuple(
            (words[i].start, words[i].end)
            for i in sorted(marked)
            if words[i].value == value and words[i].start >= start and words[i].end <= end
        )
        result.append(Fragment(value, start, end, inside, score))
    return result


def render(value: str, fragment: Fragment, before: str = "<em>", after: str = "</em>") -> str:
    parts, place = [], fragment.start
    for start, end in fragment.marks:
        parts += [html.escape(value[place:start]), before, html.escape(value[start:end]), after]
        place = end
    parts.append(html.escape(value[place : fragment.end]))
    return "".join(parts)
