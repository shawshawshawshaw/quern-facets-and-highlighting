"""The limits on work of section 8 of the contract, on inputs that separate growth rates."""

import math
import sys
from collections.abc import Callable
from pathlib import Path
from types import CodeType

import pytest

import quern
from quern import (
    AnyOf,
    Bool,
    Index,
    Keyword,
    Near,
    Number,
    Query,
    Ranges,
    Request,
    Schema,
    Searcher,
    Selection,
    Span,
    Term,
    Text,
    Tree,
    Values,
    Within,
)


class OverLimit(BaseException):
    """Ends a call that is past its limit, so that a slow one fails at once."""


def work(call: Callable[[], object], stop: float = math.inf) -> int:
    """The measure of section 8. It gives up once the count is above ``stop``."""
    package = str(Path(quern.__file__).parent)
    count, monitoring = 0, sys.monitoring

    def step(code: CodeType, offset: int) -> object:
        nonlocal count
        if not code.co_filename.startswith(package):
            return monitoring.DISABLE
        count += 1
        if count > stop:
            monitoring.set_events(4, 0)
            raise OverLimit
        return None

    monitoring.use_tool_id(4, "work")
    monitoring.register_callback(4, monitoring.events.INSTRUCTION, step)
    monitoring.set_events(4, monitoring.events.INSTRUCTION)
    try:
        call()
    except OverLimit:
        pass
    finally:
        monitoring.set_events(4, 0)
        monitoring.register_callback(4, monitoring.events.INSTRUCTION, None)
        monitoring.free_tool_id(4)
    return count


def opened(index: Index) -> Searcher:
    index.merge()  # one segment, nothing in the buffer
    return index.searcher()


def check_facets(
    searcher: Searcher,
    query: Query,
    requests: dict[str, Request],
    selections: dict[str, Selection],
    n: int,
    w: int,
    y: int = 0,
) -> None:
    before = work(lambda: searcher.count(query))
    q = len(requests) + len(selections)
    limit = 2 * before + 30_000 + 2_000 + 100 * n * (1 + q) + 100 * w + 80 * y * math.log2(y + 2)
    assert work(lambda: searcher.facets(query, requests, selections), limit) <= limit


def test_requests_and_selections_do_not_multiply() -> None:
    n, asked, chosen = 50, 60, 40
    names = [f"f{number}" for number in range(chosen)]
    index = Index(Schema({name: Keyword() for name in names}))
    for number in range(n):
        index.add(str(number), {name: "v" for name in names})
    requests: dict[str, Request] = {f"r{number}": Values("f0") for number in range(asked)}
    selections: dict[str, Selection] = {name: AnyOf(("v",)) for name in names}
    w = asked * n + chosen * n + chosen
    check_facets(opened(index), Bool(), requests, selections, n, w)


@pytest.mark.parametrize("request_", [Values("tag", limit=10**9), Tree("tag", limit=10**9)])
def test_many_buckets(request_: Request) -> None:
    n = 3_000
    index = Index(Schema({"tag": Keyword()}))
    for number in range(n):
        index.add(str(number), {"tag": f"t{number}"})
    check_facets(opened(index), Bool(), {"a": request_}, {}, n, n)


def priced(n: int) -> Searcher:
    index = Index(Schema({"price": Number(), "brand": Keyword()}))
    for number in range(n):
        index.add(str(number), {"price": number, "brand": f"b{number % 7}"})
    return opened(index)


@pytest.mark.parametrize("distinct", [None, "brand"])
def test_thousands_of_overlapping_spans(distinct: str | None) -> None:
    n, k = 1_000, 2_000
    spans = tuple(Span(number // 4, number // 4 + 500) for number in range(k))
    w = n + k + (2 * n if distinct else 0)
    check_facets(priced(n), Bool(), {"a": Ranges("price", spans, distinct)}, {}, n, w, y=w)


def test_thousands_of_spans_in_a_selection() -> None:
    n, k = 1_000, 2_000
    spans = (*(Span(-number - 1, -number) for number in range(1, k)), Span(0, None))
    selections: dict[str, Selection] = {"price": Within(spans)}
    w = n + k + n
    check_facets(priced(n), Bool(), {"a": Values("brand")}, selections, n, w, y=n + k)


@pytest.fixture(scope="module")
def large() -> Searcher:
    index = Index(Schema({"body": Text(), "brand": Keyword()}))
    for number in range(20_000):
        rare = " rare" if number % 8_000 == 0 else ""
        index.add(str(number), {"body": f"common{rare}", "brand": f"b{number}"})
    return opened(index)


def test_facets_do_not_look_at_documents_that_do_not_match(large: Searcher) -> None:
    n = 3
    selections: dict[str, Selection] = {"brand": AnyOf(("b0",))}
    check_facets(large, Term("body", "rare"), {"a": Values("brand")}, selections, n, 2 * n + 1)


def test_highlight_does_not_look_at_other_documents(large: Searcher) -> None:
    # t = 3 tokens and values, u = 1, g = 1, m = 1, c = 1
    limit = 30_000 + 2_000 + 400 * 5 + 4_000
    assert work(lambda: large.highlight(Term("body", "rare"), "16000", "body"), limit) <= limit


@pytest.mark.parametrize(
    ("size", "count", "distance"),
    [
        (1, 10**9, None),  # as many cores as there are marks
        (1, 300, None),
        (10**9, 10**9, None),
        (10**9, 1, None),
        (1, 1, 10**12),  # every pair of positions is near enough
        (10**9, 3, 10**12),
    ],
)
def test_highlight_work_grows_with_the_marks_only(size: int, count: int, distance: int | None) -> None:
    m = 900
    index = Index(Schema({"body": Text()}))
    index.add("d", {"body": "a " * m})
    searcher = opened(index)
    query: Query = Term("body", "a") if distance is None else Near("body", ("a",), distance)
    u = 1 if distance is None else 2
    limit = 30_000 + 2_000 + 400 * (m + u + m) + 4_000 * m
    assert work(lambda: searcher.highlight(query, "d", "body", size, count), limit) <= limit
