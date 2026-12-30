"""Checking documents against a schema and analysing them."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from .analysis import tokenize
from .api import DocumentError, Fields, Keyword, Number, Schema, Text, Value


@dataclass(frozen=True, slots=True)
class Document:
    """A stored document: the values as given and the length of each field.

    The length is the number of tokens of a Text field and the number of values of a Keyword field. Fields
    without a value are absent from both mappings, and Number fields have no length.
    """

    key: str
    values: Mapping[str, tuple[Value, ...]]
    lengths: Mapping[str, int]


@dataclass(frozen=True, slots=True)
class Analyzed:
    """A document that is ready to be indexed.

    ``terms`` maps a field to its terms, and each term to the ascending positions at which the document has
    it. In a Keyword field the positions are the indices of the values.
    """

    document: Document
    terms: Mapping[str, Mapping[str, tuple[int, ...]]]


def copy_schema(schema: Schema) -> Schema:
    """A schema that shares no mutable object with ``schema``."""
    return Schema(
        fields=dict(schema.fields),
        stopwords=frozenset(schema.stopwords),
        synonyms={word: tuple(entries) for word, entries in schema.synonyms.items()},
    )


def check_fields(schema: Schema, fields: Fields) -> dict[str, tuple[Value, ...]]:
    """The values of each field as a tuple of its own.

    Raises ``DocumentError`` for a field that is not in the schema or a value of the wrong type. A field with
    an empty sequence is left out of the result.
    """
    checked: dict[str, tuple[Value, ...]] = {}
    for name, given in fields.items():
        kind = schema.fields.get(name)
        if kind is None:
            raise DocumentError(f"unknown field: {name!r}")
        values: tuple[object, ...]
        if isinstance(given, str | int):
            values = (given,)
        elif isinstance(given, Sequence):
            values = tuple(given)
        else:
            raise DocumentError(f"field {name!r}: expected a value or a sequence, got {type(given).__name__}")
        wanted: type[int] | type[str] = int if isinstance(kind, Number) else str
        for value in values:
            # bool is a subclass of int, but it is not a number here.
            if not isinstance(value, wanted) or isinstance(value, bool):
                raise DocumentError(f"field {name!r}: expected {wanted.__name__}, got {type(value).__name__}")
        if values:
            checked[name] = values  # type: ignore[assignment]
    return checked


def _text_terms(schema: Schema, field: Text, values: Sequence[str]) -> tuple[dict[str, list[int]], int]:
    """The terms of the values of a Text field and the number of tokens in them."""
    terms: dict[str, list[int]] = {}
    position = -1  # position of the last token so far
    length = 0
    for value in values:
        tokens = tokenize(value)
        if not tokens:
            continue
        if length:
            position += field.gap
        for token in tokens:
            position += 1
            if token.word in schema.stopwords:
                continue
            # A synonym may repeat the word or another synonym; the position still counts once.
            for term in dict.fromkeys((token.word, *schema.synonyms.get(token.word, ()))):
                terms.setdefault(term, []).append(position)
        length += len(tokens)
    return terms, length


def _keyword_terms(values: Sequence[str]) -> dict[str, list[int]]:
    """The values of a Keyword field as terms, each at the indices where it occurs."""
    terms: dict[str, list[int]] = {}
    for index, value in enumerate(values):
        terms.setdefault(value, []).append(index)
    return terms


def analyze(schema: Schema, key: str, fields: Fields) -> Analyzed:
    """Check ``fields`` and analyse them. Nothing is changed if this raises."""
    values = check_fields(schema, fields)
    terms: dict[str, dict[str, tuple[int, ...]]] = {}
    lengths: dict[str, int] = {}
    for name, stored in values.items():
        kind = schema.fields[name]
        strings = [value for value in stored if isinstance(value, str)]
        if isinstance(kind, Text):
            found, length = _text_terms(schema, kind, strings)
        elif isinstance(kind, Keyword):
            found, length = _keyword_terms(strings), len(strings)
        else:
            continue
        if found:
            terms[name] = {term: tuple(positions) for term, positions in found.items()}
        if length:
            lengths[name] = length
    return Analyzed(Document(key, values, lengths), terms)
