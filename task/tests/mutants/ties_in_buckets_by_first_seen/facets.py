"""Answer facet requests, section 6 of the contract."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence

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
    Tree,
    Values,
    Within,
)
from .spans import Cover, count_distinct
from .validation import check_field

Stored = Mapping[str, Sequence[str | int]]  # the fields of a document


def check(schema: Schema, requests: Iterable[Request], selections: Mapping[str, Selection]) -> None:
    """Raise QueryError if a request or a selection does not fit the schema."""
    for request in requests:
        kind = Number if isinstance(request, Ranges) else Keyword
        check_field(schema, request.field, (kind,), type(request).__name__)
        if request.distinct is not None:
            check_field(schema, request.distinct, (Keyword,), "distinct")
        if not isinstance(request, Ranges) and (request.limit < 1 or request.min_count < 1):
            raise QueryError("limit and min_count must be at least 1")
    for name, selection in selections.items():
        kind = Number if isinstance(selection, Within) else Keyword
        check_field(schema, name, (kind,), type(selection).__name__)


def answer(
    documents: Iterable[Stored], requests: Mapping[str, Request], selections: Mapping[str, Selection]
) -> dict[str, Facet]:
    """The facets of ``documents``, the ones that match the query."""
    tests = [(name, _passes(selection)) for name, selection in selections.items()]
    # A document counts for every request if it passes all selections, and for the requests of
    # one field if it fails only the selection on that field.
    everywhere: list[Stored] = []
    only_for: dict[str, list[Stored]] = {}
    for document in documents:
        failed = None
        for name, passes in tests:
            if not passes(document.get(name, ())):
                if failed is not None:
                    break
                failed = name
        else:
            (everywhere if failed is None else only_for.setdefault(failed, [])).append(document)
    return {
        name: _facet(request, everywhere + only_for.get(request.field, []))
        for name, request in requests.items()
    }


def _nodes(value: str) -> Iterator[str]:
    place = value.find("/")
    while place >= 0:
        yield value[:place]
        place = value.find("/", place + 1)
    yield value


def _passes(selection: Selection) -> Callable[[Sequence[str | int]], bool]:
    match selection:
        case AnyOf(values):
            picked = frozenset(values)
            return lambda found: any(value in picked for value in found)
        case Below(nodes):
            tops = frozenset(nodes)
            return lambda found: any(node in tops for value in found for node in _nodes(str(value)))
        case Within(spans):
            cover = Cover(spans)
            return lambda found: any(int(value) in cover for value in found)


def _falls(request: Values | Tree, values: Sequence[str | int]) -> Iterable[str]:
    """The labels of the buckets that a document with these values falls into."""
    if isinstance(request, Values):
        return dict.fromkeys(map(str, values))
    above = request.under + "/" if request.under else ""
    return dict.fromkeys(
        above + value[len(above) :].split("/", 1)[0] for value in map(str, values) if value.startswith(above)
    )


def _facet(request: Request, documents: list[Stored]) -> Facet:
    # What M counts: the documents themselves, by number, or their values in the distinct field.
    members: list[Sequence[str | int]]
    if request.distinct is None:
        members = [(number,) for number in range(len(documents))]
    else:
        members = [document.get(request.distinct, ()) for document in documents]
    fields = [document.get(request.field, ()) for document in documents]
    if isinstance(request, Ranges):
        return _ranges(request, fields, members)
    falls = [_falls(request, values) for values in fields]
    under: dict[str, list[int]] = {}  # label: its documents
    for index, labels in enumerate(falls):
        for label in labels:
            under.setdefault(label, []).append(index)
    counted = _together(under, members)
    ranked = sorted(
        ((-count, label) for label, count in counted.items() if count >= request.min_count),
        key=lambda entry: entry[0],
    )
    buckets = tuple(Bucket(label, -count) for count, label in ranked[: request.limit])
    returned = {bucket.label for bucket in buckets}
    return Facet(
        _measure(members),
        buckets,
        _measure(
            g for labels, g in zip(falls, members, strict=True) if any(x not in returned for x in labels)
        ),
        _measure(group for labels, group in zip(falls, members, strict=True) if not labels),
    )


def _ranges(request: Ranges, fields: list[Sequence[str | int]], members: list[Sequence[str | int]]) -> Facet:
    counts = count_distinct([[int(value) for value in values] for values in fields], members, request.spans)
    cover = Cover(request.spans)
    return Facet(
        _measure(members),
        tuple(Bucket(span, count) for span, count in zip(request.spans, counts, strict=True)),
        _measure(g for v, g in zip(fields, members, strict=True) if any(int(x) not in cover for x in v)),
        _measure(group for values, group in zip(fields, members, strict=True) if not values),
    )


def _together(under: Mapping[str, list[int]], members: Sequence[Sequence[str | int]]) -> dict[str, int]:
    """For each label, the number of different members of its documents.

    Labels of the same documents are counted once, and of these documents only the members that the largest
    one lacks are gone through. So many labels and many members in one document are not multiplied.
    """
    known: dict[tuple[int, ...], int] = {}
    sets: dict[int, frozenset[str | int]] = {}
    counted: dict[str, int] = {}
    for label, documents in under.items():
        key = tuple(documents)
        if key not in known:
            largest = max(documents, key=lambda index: len(members[index]))
            if largest not in sets:
                sets[largest] = frozenset(members[largest])
            others = set().union(*(members[index] for index in documents if index != largest))
            known[key] = len(sets[largest]) + len(others - sets[largest])
        counted[label] = known[key]
    return counted


def _measure(groups: Iterable[Sequence[str | int]]) -> int:
    different: set[str | int] = set()
    for group in groups:
        different.update(group)
    return len(different)
