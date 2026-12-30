from pathlib import Path

import pytest

from quern import (
    AnyOf,
    Below,
    Bool,
    Bucket,
    Config,
    Facet,
    Index,
    Keyword,
    Number,
    Query,
    QueryError,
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

SCHEMA = Schema({"body": Text(), "brand": Keyword(), "cat": Keyword(), "color": Keyword(), "price": Number()})
KETTLE = Term("body", "kettle")
SAVED = Path(__file__).parent / "data" / "saved_v1.json"


def build() -> Index:
    index = Index(SCHEMA, Config(buffer_docs=2, merge_factor=2))
    index.add("p1", {"body": "gone", "brand": "Gone", "price": 1})
    index.add("old", {"body": "kettle", "brand": "Gone", "color": "gone"})
    index.add(
        "p1",
        {"body": "kettle", "brand": "Orlo", "cat": "kitchen/kettle/electric", "color": "red", "price": 30},
    )
    index.add(
        "p2",
        {
            "body": "kettle",
            "brand": "Orlo",
            "cat": "kitchen/kettle",
            "color": ["blue", "red"],
            "price": 50,
        },
    )
    index.add(
        "p3",
        {"body": "kettle", "brand": "abel", "cat": ["kitchen/pot", "kitchenware/tools"], "price": [20, 90]},
    )
    index.add("p4", {"body": "kettle", "brand": "Kestrel", "cat": "garden", "color": "green"})
    index.add("p5", {"body": "stove", "brand": "Kestrel", "cat": "kitchen", "color": "red", "price": 30})
    index.add("p6", {"body": "kettle", "color": ["blue", "white"], "price": 49})
    index.delete("old")
    return index


@pytest.fixture
def searcher() -> Searcher:
    return build().searcher()


def facet(total: int, buckets: dict[str, int], others: int = 0, missing: int = 0) -> Facet:
    return Facet(total, tuple(Bucket(label, count) for label, count in buckets.items()), others, missing)


def ranged(total: int, buckets: list[tuple[Span, int]], others: int = 0, missing: int = 0) -> Facet:
    return Facet(total, tuple(Bucket(span, count) for span, count in buckets), others, missing)


def ask(
    searcher: Searcher,
    request: Request,
    selections: dict[str, Selection] | None = None,
    query: Query = KETTLE,
) -> Facet:
    return searcher.facets(query, {"it": request}, selections or {})["it"]


def test_values_are_ordered_by_count_and_then_by_label(searcher: Searcher) -> None:
    assert ask(searcher, Values("brand")) == facet(5, {"Orlo": 2, "Kestrel": 1, "abel": 1}, missing=1)
    colors = {"blue": 2, "red": 2, "green": 1, "white": 1}
    assert ask(searcher, Values("color")) == facet(5, colors, missing=1)


def test_others_are_the_documents_with_a_value_outside_the_returned_buckets(searcher: Searcher) -> None:
    # "p2" and "p6" are blue, but their other colour is not returned.
    assert ask(searcher, Values("color", limit=1)) == facet(5, {"blue": 2}, others=4, missing=1)
    # Buckets below min_count are not returned, so their documents are others.
    assert ask(searcher, Values("color", min_count=2)) == facet(5, {"blue": 2, "red": 2}, 2, 1)
    assert ask(searcher, Values("color", min_count=3)) == facet(5, {}, others=4, missing=1)


def test_distinct_measures_every_number_of_the_facet(searcher: Searcher) -> None:
    # "abel" has no colour, so its bucket counts nothing and is left out.
    assert ask(searcher, Values("brand", distinct="color")) == facet(4, {"Orlo": 2, "Kestrel": 1}, missing=2)
    assert ask(searcher, Values("brand", limit=1, distinct="color")) == facet(4, {"Orlo": 2}, 1, 2)
    assert ask(searcher, Values("color", distinct="brand")) == facet(
        3, {"blue": 1, "green": 1, "red": 1}, missing=1
    )


def test_tree_counts_documents_once_per_node_below(searcher: Searcher) -> None:
    top = {"kitchen": 3, "garden": 1, "kitchenware": 1}
    assert ask(searcher, Tree("cat")) == facet(5, top, missing=1)
    assert ask(searcher, Tree("cat", limit=1)) == facet(5, {"kitchen": 3}, others=2, missing=1)
    # "kitchenware/tools" is not below "kitchen".
    below = {"kitchen/kettle": 2, "kitchen/pot": 1}
    assert ask(searcher, Tree("cat", under="kitchen")) == facet(5, below, missing=2)
    leaf = {"kitchen/kettle/electric": 1}
    assert ask(searcher, Tree("cat", under="kitchen/kettle")) == facet(5, leaf, missing=4)
    assert ask(searcher, Tree("cat", under="kitch")) == facet(5, {}, missing=5)
    assert ask(searcher, Tree("cat", under="kitchen", distinct="color")) == facet(
        4, {"kitchen/kettle": 2}, missing=3
    )


def test_empty_parts_of_a_path_are_parts() -> None:
    index = Index(SCHEMA)
    index.add("a", {"cat": ""})
    index.add("b", {"cat": "/x"})
    index.add("c", {"cat": "y//z"})
    searcher = index.searcher()
    assert ask(searcher, Tree("cat"), query=Bool()) == facet(3, {"": 2, "y": 1})
    assert ask(searcher, Tree("cat", under="y"), query=Bool()) == facet(3, {"y/": 1}, missing=2)
    assert ask(searcher, Values("brand"), {"cat": Below(("",))}, Bool()) == facet(2, {}, missing=2)


def test_spans_include_the_lower_end_only_and_may_overlap(searcher: Searcher) -> None:
    spans = (
        Span(None, 30),
        Span(30, 50),
        Span(50, None),
        Span(),
        Span(20, 50),
        Span(60, 10),
        Span(30, 50),
    )
    counts = [1, 2, 2, 4, 3, 0, 2]
    expected = ranged(5, list(zip(spans, counts, strict=True)), missing=1)
    assert ask(searcher, Ranges("price", spans)) == expected
    # "p3" has 20 in a span and 90 in none.
    low, high = Span(0, 25), Span(49, 50)
    assert ask(searcher, Ranges("price", (low, high))) == ranged(5, [(low, 1), (high, 1)], 3, 1)
    assert ask(searcher, Ranges("price", ())) == ranged(5, [], others=4, missing=1)


def test_ranges_with_distinct(searcher: Searcher) -> None:
    low, high = Span(None, 50), Span(50, None)
    request = Ranges("price", (low, high), distinct="brand")
    assert ask(searcher, request) == ranged(3, [(low, 2), (high, 2)], missing=1)


@pytest.mark.parametrize("order", [("brand", "price"), ("price", "brand")])
def test_a_selection_does_not_restrict_its_own_field(searcher: Searcher, order: tuple[str, str]) -> None:
    low, high = Span(None, 50), Span(50, None)
    chosen: dict[str, Selection] = {"brand": AnyOf(("Orlo",)), "price": Within((low,))}
    requests: dict[str, Request] = {
        "brands": Values("brand"),
        "again": Values("brand", limit=1),
        "prices": Ranges("price", (low, high)),
        "colors": Values("color"),
    }
    # "p4" fails both selections and counts nowhere.
    assert searcher.facets(KETTLE, requests, {name: chosen[name] for name in order}) == {
        "brands": facet(3, {"Orlo": 1, "abel": 1}, missing=1),
        "again": facet(3, {"Orlo": 1}, others=1, missing=1),
        "prices": ranged(2, [(low, 1), (high, 1)]),
        "colors": facet(1, {"red": 1}),
    }


@pytest.mark.parametrize(
    ("field", "selection", "brands", "total"),
    [
        ("color", AnyOf(("green", "white")), {"Kestrel": 1}, 2),
        ("color", AnyOf(()), {}, 0),
        ("cat", Below(("kitchen/kettle",)), {"Orlo": 2}, 2),
        ("cat", Below(("kitchen",)), {"Orlo": 2, "abel": 1}, 3),
        ("cat", Below(("kitch", "kettle")), {}, 0),
        ("cat", Below(("garden", "kitchenware/tools")), {"Kestrel": 1, "abel": 1}, 2),
        ("price", Within((Span(30, 49),)), {"Orlo": 1}, 1),
        ("price", Within((Span(90, None), Span(None, 20))), {"abel": 1}, 1),
        ("price", Within((Span(50, 51), Span(49, 50))), {"Orlo": 1}, 2),
        ("price", Within(()), {}, 0),
    ],
)
def test_each_kind_of_selection(
    searcher: Searcher, field: str, selection: Selection, brands: dict[str, int], total: int
) -> None:
    missing = total - sum(brands.values())
    assert ask(searcher, Values("brand"), {field: selection}) == facet(total, brands, missing=missing)


def test_a_searcher_keeps_its_facets(searcher: Searcher) -> None:
    index = build()
    index.flush()
    opened = index.searcher()
    index.delete("p1")
    index.add("p2", {"body": "kettle", "brand": "New"})
    index.add("p7", {"body": "kettle", "brand": "New"})
    index.flush()
    expected = facet(5, {"Orlo": 2, "Kestrel": 1, "abel": 1}, missing=1)
    assert ask(opened, Values("brand")) == expected == ask(searcher, Values("brand"))
    index.merge()
    assert ask(opened, Values("brand")) == expected


def test_a_file_of_version_1_has_facets(tmp_path: Path) -> None:
    index = Index.load(str(SAVED))
    path = str(tmp_path / "again.json")
    index.save(path)
    span = Span(None, 45)
    for opened in (index, Index.load(path)):
        searcher = opened.searcher()
        assert ask(searcher, Values("brand"), query=Bool()) == facet(
            3, {"Kestrel": 1, "Northwind": 1}, missing=1
        )
        assert ask(searcher, Ranges("price", (span,)), query=Bool()) == ranged(3, [(span, 1)], 2, 1)


@pytest.mark.parametrize(
    ("requests", "selections"),
    [
        ({"a": Values("nope")}, {}),
        ({"a": Values("price")}, {}),
        ({"a": Values("body")}, {}),
        ({"a": Tree("price")}, {}),
        ({"a": Ranges("brand", ())}, {}),
        ({"a": Values("brand", distinct="price")}, {}),
        ({"a": Tree("cat", distinct="nope")}, {}),
        ({"a": Ranges("price", (), distinct="body")}, {}),
        ({"a": Values("brand", limit=0)}, {}),
        ({"a": Values("brand", min_count=0)}, {}),
        ({"a": Tree("cat", limit=-1)}, {}),
        ({"a": Tree("cat", min_count=0)}, {}),
        ({}, {"nope": AnyOf(())}),
        ({}, {"price": AnyOf(())}),
        ({}, {"body": Below(())}),
        ({}, {"brand": Within(())}),
    ],
)
def test_bad_requests_and_selections_are_refused(
    searcher: Searcher, requests: dict[str, Request], selections: dict[str, Selection]
) -> None:
    for query in (KETTLE, Term("body", "absent")):
        with pytest.raises(QueryError):
            searcher.facets(query, requests, selections)


def test_bad_queries_are_refused_by_facets(searcher: Searcher) -> None:
    with pytest.raises(QueryError):
        searcher.facets(Term("price", "1"), {})
