"""The vocabulary of quern: schemas, queries, requests, results and errors."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field


class QuernError(Exception):
    """Base class of all errors raised on purpose."""


class DocumentError(QuernError):
    """A document does not fit the schema."""


class QueryError(QuernError):
    """A query or a request does not fit the schema, or has a bad parameter."""


class FormatError(QuernError):
    """A file is not a saved index."""


# -- schema -------------------------------------------------------------------


@dataclass(frozen=True)
class Text:
    """Words. ``gap`` positions are left free between two values of a document."""

    gap: int = 100


@dataclass(frozen=True)
class Keyword:
    """Exact strings. A value can be read as a path whose parts are separated by ``/``."""


@dataclass(frozen=True)
class Number:
    """Integers."""


Field = Text | Keyword | Number


@dataclass(frozen=True)
class Schema:
    fields: Mapping[str, Field]
    stopwords: frozenset[str] = frozenset()
    synonyms: Mapping[str, tuple[str, ...]] = field(default_factory=dict)


@dataclass(frozen=True)
class Config:
    buffer_docs: int = 64  # documents that are collected before they become a segment
    merge_factor: int = 8  # segments that are left alone before they are merged


Value = str | int
Fields = Mapping[str, Value | Sequence[Value]]


# -- queries ------------------------------------------------------------------


@dataclass(frozen=True)
class Term:
    field: str
    text: str
    boost: int = 1


@dataclass(frozen=True)
class Prefix:
    field: str
    text: str
    boost: int = 1


@dataclass(frozen=True)
class Phrase:
    field: str
    text: str
    boost: int = 1


@dataclass(frozen=True)
class Near:
    """All ``words`` at different positions, no two further apart than ``distance``."""

    field: str
    words: tuple[str, ...]
    distance: int
    boost: int = 1


@dataclass(frozen=True)
class Range:
    """At least one number between ``low`` and ``high``, both included; None is no limit."""

    field: str
    low: int | None = None
    high: int | None = None


@dataclass(frozen=True)
class Bool:
    must: tuple[Query, ...] = ()
    should: tuple[Query, ...] = ()
    must_not: tuple[Query, ...] = ()
    filter: tuple[Query, ...] = ()


Query = Term | Prefix | Phrase | Near | Range | Bool


@dataclass(frozen=True)
class Hit:
    key: str
    score: float


# -- facets -------------------------------------------------------------------


@dataclass(frozen=True)
class Span:
    """The numbers from ``low``, included, to ``high``, not included; None is no limit."""

    low: int | None = None
    high: int | None = None


@dataclass(frozen=True)
class AnyOf:
    """Selects the documents that have one of ``values`` in a Keyword field."""

    values: tuple[str, ...]


@dataclass(frozen=True)
class Below:
    """Selects the documents with a value at or below one of the path ``nodes``."""

    nodes: tuple[str, ...]


@dataclass(frozen=True)
class Within:
    """Selects the documents with a number in one of ``spans``."""

    spans: tuple[Span, ...]


Selection = AnyOf | Below | Within


@dataclass(frozen=True)
class Values:
    """Ask for the values of a Keyword field."""

    field: str
    limit: int = 10
    min_count: int = 1
    distinct: str | None = None


@dataclass(frozen=True)
class Tree:
    """Ask for the path nodes one level below ``under``; an empty string is the top."""

    field: str
    under: str = ""
    limit: int = 10
    min_count: int = 1
    distinct: str | None = None


@dataclass(frozen=True)
class Ranges:
    """Ask for ranges of a Number field. They may overlap."""

    field: str
    spans: tuple[Span, ...]
    distinct: str | None = None


Request = Values | Tree | Ranges


@dataclass(frozen=True)
class Bucket:
    label: str | Span
    count: int


@dataclass(frozen=True)
class Facet:
    total: int
    buckets: tuple[Bucket, ...]
    others: int
    missing: int


# -- highlights ---------------------------------------------------------------


@dataclass(frozen=True)
class Fragment:
    """A piece of one value; ``start``, ``end`` and ``marks`` are character offsets in it."""

    value: int
    start: int
    end: int
    marks: tuple[tuple[int, int], ...]
    score: int
