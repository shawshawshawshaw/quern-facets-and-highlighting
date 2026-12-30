"""Facet counts."""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from .api import (
    AnyOf,
    Below,
    Bucket,
    Facet,
    Keyword,
    Number,
    QueryError,
    Ranges,
    Request,
    Schema,
    Selection,
    Span,
    Tree,
    Value,
    Values,
    Within,
)
from .validation import check_field

Stored = Mapping[str, Sequence[Value]]


def check(schema: Schema, requests: Mapping[str, Request], selections: Mapping[str, Selection]) -> None:
    for request in requests.values():
        kind = Number if isinstance(request, Ranges) else Keyword
        check_field(schema, request.field, (kind,), type(request).__name__)
        if request.distinct is not None:
            check_field(schema, request.distinct, (Keyword,), "distinct")
        if isinstance(request, Values | Tree) and (request.limit < 1 or request.min_count < 1):
            raise QueryError("limit and min_count must be at least 1")
    for name, selection in selections.items():
        kind = Number if isinstance(selection, Within) else Keyword
        check_field(schema, name, (kind,), type(selection).__name__)


def _inside(number: int, span: Span) -> bool:
    return (span.low is None or span.low <= number) and (span.high is None or number < span.high)


def _nodes(value: str) -> list[str]:
    parts = value.split("/")
    return ["/".join(parts[: depth + 1]) for depth in range(len(parts))]


def passes(selection: Selection, values: Sequence[Value]) -> bool:
    match selection:
        case AnyOf(wanted):
            return any(value in wanted for value in values)
        case Below(nodes):
            return any(node in nodes for value in values for node in _nodes(str(value)))
        case Within(spans):
            return any(_inside(int(value), span) for value in values for span in spans)


def _measure(request: Request, documents: Sequence[Stored]) -> int:
    if request.distinct is None:
        return len(documents)
    return len({value for document in documents for value in document.get(request.distinct, ())})


def _labels(request: Values | Tree, document: Stored) -> set[str]:
    values = [str(value) for value in document.get(request.field, ())]
    if isinstance(request, Values):
        return set(values)
    depth = len(request.under.split("/")) if request.under else 0
    return {
        _nodes(value)[depth] for value in values if not request.under or value.startswith(request.under + "/")
    }


def facet(request: Request, documents: list[Stored]) -> Facet:
    total = _measure(request, documents)
    if isinstance(request, Ranges):
        buckets = []
        for span in request.spans:
            inside = [d for d in documents if any(_inside(int(x), span) for x in d.get(request.field, ()))]
            buckets.append(Bucket(span, _measure(request, inside)))
        outside = [
            d
            for d in documents
            if any(not any(_inside(int(x), s) for s in request.spans) for x in d.get(request.field, ()))
        ]
        empty = [d for d in documents if not d.get(request.field)]
        return Facet(total, tuple(buckets), _measure(request, outside), _measure(request, empty))
    labels = [_labels(request, document) for document in documents]
    counted = []
    for label in set().union(*labels):
        holders = [d for d, found in zip(documents, labels, strict=True) if label in found]
        count = _measure(request, holders)
        if count >= request.min_count:
            counted.append((-count, label))
    best = sorted(counted)[: request.limit]
    returned = {label for _, label in best}
    others = [d for d, found in zip(documents, labels, strict=True) if found and not found & returned]
    missing = [d for d, found in zip(documents, labels, strict=True) if not found]
    return Facet(
        total,
        tuple(Bucket(label, -count) for count, label in best),
        _measure(request, others),
        _measure(request, missing),
    )
